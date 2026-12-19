"""FFmpeg/ffprobe access and the reproducible pixel pipelines (stdlib only).

Used by encode.py to write derivatives and by check.py --media to verify them.
Nothing here reads or executes a process recipe stored in a manifest.

Pipeline 2 is what encode.py writes. It selects frames by timestamp, never by a filter's frame
counter, confirms each selected frame against a separate sequential decode, fixes the decoder and
scaler options that otherwise vary with the CPU or the FFmpeg release, and applies each frame's
display matrix after colour conversion. Pipeline 1 is kept as it was, so that packages written by
the first encoder can still be checked.
"""

from __future__ import annotations

from fractions import Fraction
import functools
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zlib

PIPELINE = "2"
PIPELINES = ("1", "2")
PREVIEW_PROCESS = "roamv-encode preview"
SHEET_PROCESS = "roamv-encode sheet"
# Sample extension written by pipeline 2: SHA-256 of the frame as the decoder returns it.
FRAME_HASH = "roamv-encode.frame-hash.v1"
MINIMUM = "5.1"
TIMEOUT = 600
MAX_PIXELS = 64_000_000
# Changes of frame size or pixel format handled within one stream; each costs a pass over the file.
MAX_RUNS = 32
# Frames, beyond the selected ones, that may share a selected frame's timestamp.
MAX_SHARED = 64
# Self-contained containers only: playlist/concat demuxers can open other files.
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg,ogg,wav,flac,mp3,flv,png_pipe"
# Scaler flags under which every FFmpeg build tried gives the same bytes.
SWS = "accurate_rnd+full_chroma_int+bitexact"
IDENTITY = (1, 0, 0, 1)


class MediaError(ValueError):
    pass


class MediaUnavailable(MediaError):
    pass


class Unhandled(MediaError):
    """An input this pipeline declines. It says nothing against the input or a package made from it."""


class Inconsistent(Unhandled):
    """Two readings of the same bytes by this FFmpeg disagree, so frames cannot be selected reliably."""


def note(log: list, stderr: bytes) -> None:
    """Keep what a tool said on a run that succeeded: bounded, without addresses or local paths."""
    for line in stderr.decode("utf-8", "replace").splitlines():
        line = re.sub(r" @ 0x[0-9a-fA-F]+", "", line)
        line = re.sub(r"file:\S+", "source", line)
        line = "".join(c for c in line if c.isprintable()).strip()
        if line and not line.startswith("Last message repeated") and line not in log and len(log) < 8:
            log.append(line[:160])


def run(args, data=None, timeout=None, log=None, stdout=None) -> bytes:
    if not shutil.which(args[0]):
        raise MediaUnavailable(f"{args[0]} is not installed")
    limit = TIMEOUT if timeout is None else timeout
    try:
        done = subprocess.run(args, input=data, stdout=stdout or subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=limit)
    except subprocess.TimeoutExpired as error:
        raise MediaError(f"{args[0]} exceeded {limit}s") from error
    if done.returncode:
        raise MediaError(f"{args[0]}: {done.stderr.decode('utf-8', 'replace').strip()[-400:]}")
    if log is not None:
        note(log, done.stderr)
    return done.stdout or b""


def version() -> str:
    return run(["ffmpeg", "-version"]).decode().split()[2]


@functools.lru_cache(maxsize=None)
def features() -> frozenset:
    """Options this FFmpeg has. Asked of the program itself; version strings are not parsed."""
    cli = run(["ffmpeg", "-hide_banner", "-h", "long"]).decode("utf-8", "replace")
    scale = run(["ffmpeg", "-hide_banner", "-h", "filter=scale"]).decode("utf-8", "replace")
    found = {name for name in ("fps_mode", "apply_cropping") if f"-{name}" in cli}
    if "in_chroma_loc" in scale:
        found.add("in_chroma_loc")
    return frozenset(found)


def supported() -> None:
    if "fps_mode" not in features():
        raise MediaUnavailable(f"ffmpeg {version()} is too old: version {MINIMUM} or later is needed")


@functools.lru_cache(maxsize=None)
def pixel_formats() -> dict:
    """Pixel format name -> (number of components, most bits in a component), from this FFmpeg."""
    found = {}
    for line in run(["ffmpeg", "-hide_banner", "-pix_fmts"]).decode("utf-8", "replace").splitlines():
        parts = line.split()
        if len(parts) == 5 and parts[2].isdigit() and re.fullmatch(r"\d+(-\d+)*", parts[4]):
            found[parts[1]] = (int(parts[2]), max(map(int, parts[4].split("-"))))
    return found


def bit_depth(pix_fmt):
    """Most bits per component of a pixel format, or None when this FFmpeg does not list it."""
    return pixel_formats().get(pix_fmt, (None, None))[1]


def has_alpha(pix_fmt) -> bool:
    """Formats with two or four components are grey or colour with alpha; padded formats list three."""
    return pixel_formats().get(pix_fmt, (None, None))[0] in (2, 4)


def budget(info: dict) -> int:
    """Seconds allowed for one pass over the whole input: the fixed limit plus eight times its length."""
    try:
        seconds = float(info.get("format", {}).get("duration") or 0)
    except ValueError:
        seconds = 0.0
    return TIMEOUT + int(8 * max(seconds, 0.0))


def guarded(path) -> list[str]:
    return ["-protocol_whitelist", "file,pipe", "-format_whitelist", FORMATS,
            "-i", "file:" + os.path.abspath(path)]


def probe(path) -> dict:
    args = guarded(path)
    args.remove("-i")
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                           "-of", "json", *args]))


def frames(path, index: int, log=None, timeout=None) -> list[dict]:
    """Decoded frames of one stream, in presentation order, each with its own raster and shape.

    `log` receives what ffprobe reported while it decoded every frame. Nothing is written by this
    pass, so the messages concern the source alone.
    """
    args = guarded(path)
    args.remove("-i")
    return json.loads(run(["ffprobe", "-v", "error", "-select_streams", str(index),
                           "-show_frames", "-show_entries",
                           "frame=pts,pkt_duration,duration,nb_samples,width,height,pix_fmt,sample_aspect_ratio"
                           ":frame_side_data=side_data_type,displaymatrix", "-of", "json",
                           *args], timeout=timeout, log=log)).get("frames", [])


def runs(table: list[dict]) -> list[tuple[int, int, tuple]]:
    """Maximal runs of frames with one raster: (first ordinal, end ordinal, (width, height, pix_fmt))."""
    out = []
    for n, frame in enumerate(table):
        shape = (frame["width"], frame["height"], frame["pix_fmt"])
        if out and out[-1][2] == shape:
            out[-1][1] = n + 1
        else:
            out.append([n, n + 1, shape])
    return [tuple(item) for item in out]


class Store:
    """A temporary file read at offsets. Decoded pictures are kept here, not in memory."""

    def __init__(self):
        self.handle = tempfile.TemporaryFile()

    def __del__(self):
        handle = getattr(self, "handle", None)
        if handle is not None:
            handle.close()

    def size(self) -> int:
        return os.fstat(self.handle.fileno()).st_size

    def read(self, offset: int, length: int) -> bytes:
        pread = getattr(os, "pread", None)
        if pread is not None:
            return pread(self.handle.fileno(), length, offset)
        self.handle.seek(offset)  # platforms without pread
        return self.handle.read(length)


class Shot:
    """One decoded frame: its raster size, what the decoder returned, and where its RGB24 pixels are."""

    __slots__ = ("size", "sha256", "pix_fmt", "_store", "_offset")

    def __init__(self, store: Store, offset: int, size: tuple[int, int], sha256: str, pix_fmt: str):
        self.size, self.sha256, self.pix_fmt, self._store, self._offset = size, sha256, pix_fmt, store, offset

    @property
    def pixels(self) -> bytes:
        """Read on each use, so that holding many shots holds no pixels."""
        length = self.size[0] * self.size[1] * 3
        data = self._store.read(self._offset, length)
        if len(data) != length:
            raise Inconsistent("a decoded frame is shorter than its raster")
        return data


# --- pipeline 2 -------------------------------------------------------------------------------------

def source(path) -> list[str]:
    """Input options of pipeline 2. Autorotation is off: display matrices are applied by orient()."""
    args = ["-noautorotate", "-idct", "simple"]
    if "apply_cropping" in features():
        args += ["-apply_cropping", "codec"]
    return [*args, *guarded(path)]


def conversion(extra: str = "") -> str:
    """Options of the scale filter that converts to RGB."""
    flags = f"flags={extra}{SWS}"
    if "in_chroma_loc" in features():
        flags += ":in_chroma_loc=center"  # what every release did before 9.1 changed the default
    return flags


def _hashes(text: bytes) -> list[str]:
    return [line.rsplit(",", 1)[1].strip() for line in text.decode("utf-8", "replace").splitlines()
            if line.strip() and not line.startswith("#")]


def _stamps(table: list[dict], ordinals) -> set:
    keys = {table[n].get("pts") for n in ordinals}
    if None in keys or any(abs(key) >= 2 ** 53 for key in keys):
        raise Unhandled("a frame has no timestamp, or one too large to select exactly")
    return keys


def _spans(table: list[dict]) -> list:
    spans = runs(table)
    if len(spans) > MAX_RUNS:
        raise Unhandled(f"the stream changes frame size or pixel format {len(spans) - 1} times; "
                        f"at most {MAX_RUNS - 1} changes are handled")
    return spans


def frame_crcs(path, index: int, table: list[dict], timeout=None) -> list[str]:
    """CRC of every frame as the decoder returns it, in order, from passes that select nothing by count.

    A stream of one raster takes one pass with no filter at all. FFmpeg keeps an output in the pixel
    format it started with, so a stream that changes raster takes one pass per run, limited to the
    run's timestamps and held to the run's own format.
    """
    hashed = ["-noautoscale", "-fps_mode", "passthrough", "-fflags", "+bitexact",
              "-f", "framehash", "-hash", "CRC32", "pipe:1"]
    head = ["ffmpeg", "-v", "error", "-nostdin", "-copyts", *source(path), "-map", f"0:{index}"]
    spans = _spans(table)
    if len(spans) < 2:
        return _hashes(run([*head, *hashed], timeout=timeout))
    found = []
    for first, end, (_, _, pix_fmt) in spans:
        keys = _stamps(table, (first, end - 1))
        low, high = min(keys), max(keys)
        found += _hashes(run([*head, "-vf", f"select='between(pts\\,{low}\\,{high})',format={pix_fmt}", *hashed],
                             timeout=timeout))
    return found


def decode(path, index: int, table: list[dict], ordinals: list[int], crcs: list[str], timeout=None) -> list[Shot]:
    """The given presentation ordinals as shots: RGB24 pixels, raster size, decoder-output SHA-256.

    Frames are selected by timestamp. Each one is then required to have the CRC that the frame at
    the same position has in the sequential pass, so a selection that returned some other frame
    stops here instead of being stored. Frames keep their own size and pixel format when the stream
    changes either. Pixels go to a temporary file and are read one frame at a time.
    """
    if len(crcs) != len(table):
        raise Inconsistent(f"a sequential decode gives {len(crcs)} frames, ffprobe lists {len(table)}")
    stamps = [frame.get("pts") for frame in table]
    out = {}
    for first, end, (width, height, pix_fmt) in _spans(table):
        wanted = sorted({n for n in ordinals if first <= n < end})
        if not wanted:
            continue
        keys = _stamps(table, wanted)
        # Frames that share a timestamp all come back; their order is presentation order.
        candidates = [n for n, stamp in enumerate(stamps) if stamp in keys]
        if any(not first <= n < end for n in candidates):
            raise Unhandled("frames of different size or pixel format share a timestamp")
        if len(candidates) > len(wanted) + MAX_SHARED:
            raise Unhandled(f"{len(candidates)} frames share the timestamps of {len(wanted)} selected frames; "
                            f"at most {MAX_SHARED} more than those selected are handled")
        choose = "+".join(f"eq(pts\\,{key})" for key in sorted(keys))
        graph = (f"[0:{index}]select='{choose}',split=3[c][a][b];[c]scale={conversion()},format=rgb24[rgb];"
                 f"[a]format={pix_fmt}[sha];[b]format={pix_fmt}[crc]")  # hashes of the run's own format
        store = Store()
        with tempfile.TemporaryDirectory() as scratch:
            sha, crc = os.path.join(scratch, "sha"), os.path.join(scratch, "crc")
            plain = ["-noautoscale", "-fps_mode", "passthrough"]
            hashed = [*plain, "-fflags", "+bitexact", "-f", "framehash", "-hash"]
            run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-copyts", *source(path),
                 "-filter_complex", graph,
                 "-map", "[rgb]", *plain, "-f", "rawvideo", "pipe:1",
                 "-map", "[sha]", *hashed, "sha256", sha,
                 "-map", "[crc]", *hashed, "CRC32", crc], timeout=timeout, stdout=store.handle)
            with open(sha, "rb") as handle:
                shas = _hashes(handle.read())
            with open(crc, "rb") as handle:
                seen = _hashes(handle.read())
        length = width * height * 3
        if store.size() != length * len(candidates) or len(shas) != len(candidates) or len(seen) != len(candidates):
            raise Inconsistent(f"expected {len(candidates)} frames of {width}x{height}, "
                               f"got {store.size()} bytes and {len(shas)} hashes")
        for at, n in enumerate(candidates):
            if n in wanted:
                if seen[at] != crcs[n]:
                    raise Inconsistent(f"frame {n}: the selected frame is not the frame at that position "
                                       "in a sequential decode")
                out[n] = Shot(store, at * length, (width, height), shas[at], pix_fmt)
    return [out[n] for n in ordinals]


class Thumbnails:
    """Small rasters of every frame, kept in a temporary file and read on demand."""

    def __init__(self, store: Store, length: int):
        self._store, self._length = store, length
        if store.size() % length:
            raise MediaError("truncated thumbnail stream")
        self._count = store.size() // length

    def __len__(self) -> int:
        return self._count

    def __getitem__(self, n: int) -> bytes:
        if n < 0:
            n += self._count
        if not 0 <= n < self._count:
            raise IndexError(n)
        return self._store.read(n * self._length, self._length)

    def __iter__(self):
        step = 256
        for first in range(0, self._count, step):
            block = self._store.read(first * self._length, self._length * step)
            for at in range(0, len(block), self._length):
                yield block[at:at + self._length]


def thumbnails(path, index: int, size: tuple[int, int], timeout=None) -> Thumbnails:
    """Every decoded frame of one video stream as a small RGB raster, unrotated."""
    store = Store()
    run(["ffmpeg", "-v", "error", "-nostdin", *source(path), "-map", f"0:{index}", "-vf",
         f"scale={size[0]}:{size[1]}:{conversion('area+')},format=rgb24",
         "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"], timeout=timeout, stdout=store.handle)
    return Thumbnails(store, size[0] * size[1] * 3)


def _matrix(record: dict):
    """The display matrix in a stream's or a frame's side data as ((a, b, c, d), exact), or None.

    The matrix sends a source point (p, q) to (a*p + c*q, b*p + d*q). Only the eight matrices that
    keep pixels on the grid can be applied; any other comes back as the identity with False.
    """
    for side in record.get("side_data_list", []):
        text = side.get("displaymatrix")
        if text is None:
            continue
        try:
            rows = [[int(value) for value in line.split(":")[1].split()] for line in text.strip().splitlines()]
            cells = (rows[0][0], rows[0][1], rows[1][0], rows[1][1])
        except (IndexError, ValueError):
            return IDENTITY, False
        if any(cell not in (-65536, 0, 65536) for cell in cells):
            return IDENTITY, False
        a, b, c, d = (cell // 65536 for cell in cells)
        if (a and d and not b and not c) or (b and c and not a and not d):
            return (a, b, c, d), True
        return IDENTITY, False
    return None


def orientation(stream: dict, frame: dict | None = None) -> tuple[tuple[int, int, int, int], bool]:
    """What turns a frame upright, and whether it can be applied: the frame's own display matrix
    when it carries one, as with an H.264 display orientation message, else the stream's."""
    for record in (frame, stream):
        found = _matrix(record) if record else None
        if found is not None:
            return found
    return IDENTITY, True


def pixel_aspect(stream: dict, frame: dict | None = None) -> Fraction:
    """Width of a pixel over its height: the frame's own value when it has one, else the stream's."""
    for record in (frame, stream):
        a, _, b = ((record or {}).get("sample_aspect_ratio") or "").partition(":")
        if a.isdigit() and b.isdigit() and int(a) and int(b):
            return Fraction(int(a), int(b))
    return Fraction(1)


def oriented(size: tuple[int, int], transform) -> tuple[int, int]:
    return size if transform[0] else (size[1], size[0])


def upright(stream: dict, frame: dict) -> tuple[tuple[int, int], Fraction]:
    """A frame's raster as displayed: its size after its display matrix, and its pixel aspect then."""
    transform, _ = orientation(stream, frame)
    aspect = pixel_aspect(stream, frame)
    return oriented((frame["width"], frame["height"]), transform), aspect if transform[0] else 1 / aspect


def fit(size, aspect: Fraction, limit_w: int, limit_h: int | None = None) -> tuple[int, int]:
    """Raster with the display shape of `size`, no wider than limit_w, no taller than limit_h, never enlarged."""
    shown = size[0] * aspect
    width = max(1, min(limit_w, round(shown)))
    height = max(1, round(Fraction(size[1]) * width / shown))
    if limit_h is not None and height > limit_h:
        height = limit_h
        width = max(1, min(limit_w, round(shown * height / size[1])))
    return width, height


def placed(stream: dict, frame: dict, cell: tuple[int, int]) -> list[int]:
    """Content rectangle of a frame in a cell: its own display shape, centred, never enlarged."""
    width, height = fit(*upright(stream, frame), cell[0], cell[1])
    return [(cell[0] - width) // 2, (cell[1] - height) // 2, width, height]


def orient(pixels: bytes, size: tuple[int, int], transform) -> tuple[bytes, tuple[int, int]]:
    """Apply a display matrix from orientation() to RGB24 pixels. Pixels are moved, never resampled."""
    if tuple(transform) == IDENTITY:
        return pixels, size
    a, b, c, d = transform
    width, height = size
    out = bytearray(len(pixels))
    for channel in range(3):
        plane = pixels[channel::3]
        if a:  # no transposition: a mirrors columns, d mirrors rows
            rows = [plane[y * width:(y + 1) * width] for y in range(height)]
            if a < 0:
                rows = [row[::-1] for row in rows]
            if d < 0:
                rows.reverse()
        else:  # transposed: source column p becomes a row (order by b), read along q (order by c)
            rows = [plane[x::width] for x in range(width)]
            if c < 0:
                rows = [row[::-1] for row in rows]
            if b < 0:
                rows.reverse()
        out[channel::3] = b"".join(rows)
    return bytes(out), oriented(size, transform)


# --- pipeline 1, unchanged: needed to check packages written by the first encoder -----------------------

def decoded_size(stream: dict) -> tuple[int, int]:
    """Raster size after FFmpeg's default autorotation."""
    width, height = stream["width"], stream["height"]
    turn = next((d["rotation"] for d in stream.get("side_data_list", []) if "rotation" in d), 0)
    return (height, width) if round(float(turn)) % 180 == 90 else (width, height)


def decode_rgb_v1(path, index: int, ordinals: list[int], size: tuple[int, int]) -> list[bytes]:
    """RGB24 pixels of the given presentation ordinals, selected by the filter's frame counter."""
    wanted = sorted(set(ordinals))
    select = "+".join(f"eq(n\\,{n})" for n in wanted)
    raw = run(["ffmpeg", "-v", "error", "-nostdin", *guarded(path), "-map", f"0:{index}",
               "-vf", f"select={select},format=rgb24", "-fps_mode", "passthrough",
               "-f", "rawvideo", "pipe:1"])
    length = size[0] * size[1] * 3
    if len(raw) != length * len(wanted):
        raise MediaError(f"expected {len(wanted)} frames of {size[0]}x{size[1]}, got {len(raw)} bytes")
    found = {n: raw[i * length:(i + 1) * length] for i, n in enumerate(wanted)}
    return [found[n] for n in ordinals]


def thumbnails_v1(path, index: int, size: tuple[int, int]) -> list[bytes]:
    raw = run(["ffmpeg", "-v", "error", "-nostdin", *guarded(path), "-map", f"0:{index}",
               "-vf", f"scale={size[0]}:{size[1]}:flags=area,format=rgb24",
               "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"])
    length = size[0] * size[1] * 3
    if len(raw) % length:
        raise MediaError("truncated thumbnail stream")
    return [raw[i:i + length] for i in range(0, len(raw), length)]


# --- shared by both pipelines: RGB in, RGB out -----------------------------------------------------------

def scale_rgb(pixels: bytes, size: tuple[int, int], target: tuple[int, int]) -> bytes:
    if size == target:
        return pixels
    return run(["ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", f"{size[0]}x{size[1]}", "-i", "pipe:0", "-vf",
                f"scale={target[0]}:{target[1]}:flags=area,format=rgb24",
                "-f", "rawvideo", "pipe:1"], pixels)


def sheet_size(layout: dict) -> tuple[int, int]:
    cols, rows, gap = (int(layout[k]) for k in ("columns", "rows", "gap"))
    return (cols * int(layout["tile_width"]) + (cols - 1) * gap,
            rows * int(layout["tile_height"]) + (rows - 1) * gap)


def compose(layout: dict, tiles) -> tuple[int, int, bytes]:
    """tiles: (cell, content_rect, rgb pixels already at content size)."""
    cols, gap = int(layout["columns"]), int(layout["gap"])
    tw, th = int(layout["tile_width"]), int(layout["tile_height"])
    width, height = sheet_size(layout)
    if width * height > MAX_PIXELS:
        raise MediaError("sheet exceeds 64 megapixels")
    canvas = bytearray(bytes(int(c) for c in layout["background"]) * (width * height))
    for cell, rect, pixels in tiles:
        x, y, w, h = (int(v) for v in rect)
        left = (int(cell) % cols) * (tw + gap) + x
        top = (int(cell) // cols) * (th + gap) + y
        for row in range(h):
            start = ((top + row) * width + left) * 3
            canvas[start:start + w * 3] = pixels[row * w * 3:(row + 1) * w * 3]
    return width, height, bytes(canvas)


def png(width: int, height: int, rgb: bytes) -> bytes:
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    rows = b"".join(b"\0" + rgb[y * width * 3:(y + 1) * width * 3] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def png_rgb(path, size: tuple[int, int]) -> bytes:
    raw = run(["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-f", "png_pipe", *guarded(path),
               "-vf", "format=rgb24", "-f", "rawvideo", "pipe:1"])
    if len(raw) != size[0] * size[1] * 3:
        raise MediaError(f"{path}: decoded size does not match {size[0]}x{size[1]}")
    return raw

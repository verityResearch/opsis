"""FFmpeg/ffprobe access and the one reproducible pipeline (stdlib only).

Used by encode.py to write derivatives and by check.py --media to verify them.
Nothing here reads or executes a process recipe stored in a manifest.
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import zlib

PIPELINE = "1"
PREVIEW_PROCESS = "roamv-encode preview"
SHEET_PROCESS = "roamv-encode sheet"
TIMEOUT = 600
# Self-contained containers only: playlist/concat demuxers can open other files.
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg,ogg,wav,flac,mp3,flv,png_pipe"


class MediaError(ValueError):
    pass


class MediaUnavailable(MediaError):
    pass


def run(args, data=None) -> bytes:
    if not shutil.which(args[0]):
        raise MediaUnavailable(f"{args[0]} is not installed")
    try:
        done = subprocess.run(args, input=data, capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as error:
        raise MediaError(f"{args[0]} exceeded {TIMEOUT}s") from error
    if done.returncode:
        raise MediaError(f"{args[0]}: {done.stderr.decode('utf-8', 'replace').strip()[-400:]}")
    return done.stdout


def version() -> str:
    return run(["ffmpeg", "-version"]).decode().split()[2]


def guarded(path) -> list[str]:
    return ["-protocol_whitelist", "file,pipe", "-format_whitelist", FORMATS,
            "-i", "file:" + os.path.abspath(path)]


def probe(path) -> dict:
    args = guarded(path)
    args.remove("-i")
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                           "-of", "json", *args]))


def frames(path, index: int) -> list[dict]:
    """Decoded frames of one stream, in presentation order."""
    args = guarded(path)
    args.remove("-i")
    return json.loads(run(["ffprobe", "-v", "error", "-select_streams", str(index),
                           "-show_frames", "-show_entries",
                           "frame=pts,pkt_duration,duration,nb_samples", "-of", "json",
                           *args])).get("frames", [])


def decoded_size(stream: dict) -> tuple[int, int]:
    """Raster size after FFmpeg's default autorotation."""
    width, height = stream["width"], stream["height"]
    turn = next((d["rotation"] for d in stream.get("side_data_list", []) if "rotation" in d), 0)
    return (height, width) if round(float(turn)) % 180 == 90 else (width, height)


def decode_rgb(path, index: int, ordinals: list[int], size: tuple[int, int]) -> list[bytes]:
    """RGB24 pixels of the given presentation ordinals of one video stream."""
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


def thumbnails(path, index: int, size: tuple[int, int]) -> list[bytes]:
    """Every decoded frame of one video stream as a small RGB raster."""
    raw = run(["ffmpeg", "-v", "error", "-nostdin", *guarded(path), "-map", f"0:{index}",
               "-vf", f"scale={size[0]}:{size[1]}:flags=area,format=rgb24",
               "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"])
    length = size[0] * size[1] * 3
    if len(raw) % length:
        raise MediaError("truncated thumbnail stream")
    return [raw[i:i + length] for i in range(0, len(raw), length)]


def scale_rgb(pixels: bytes, size: tuple[int, int], target: tuple[int, int]) -> bytes:
    if size == target:
        return pixels
    return run(["ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", f"{size[0]}x{size[1]}", "-i", "pipe:0", "-vf",
                f"scale={target[0]}:{target[1]}:flags=area,format=rgb24",
                "-f", "rawvideo", "pipe:1"], pixels)


def compose(layout: dict, tiles) -> tuple[int, int, bytes]:
    """tiles: (cell, content_rect, rgb pixels already at content size)."""
    cols, rows, gap = (int(layout[k]) for k in ("columns", "rows", "gap"))
    tw, th = int(layout["tile_width"]), int(layout["tile_height"])
    width, height = cols * tw + (cols - 1) * gap, rows * th + (rows - 1) * gap
    if width * height > 64_000_000:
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

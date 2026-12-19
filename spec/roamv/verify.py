"""Source resolution and derivative reproduction (needs FFmpeg).

Call only on a manifest that already passed schema, semantic, and integrity checks.
"""

from __future__ import annotations

from fractions import Fraction
from operator import sub
import platform

import media
import selection

# Largest channel difference between FFmpeg code paths that was measured for pipeline 1 was 3.
V1_TOLERANCE = 4


class Unsupported(ValueError):
    pass


def require(condition, detail):
    if not condition:
        raise media.MediaError(detail)


def fraction(value):
    return Fraction(int(value["n"]), int(value["d"]))


class Sources(dict):
    """Stream id -> (path, ffprobe stream), with what was decoded along the way."""

    def __init__(self):
        super().__init__()
        self.limits, self._tables, self._crcs, self._shots = {}, {}, {}, {}

    def table(self, stream_id) -> list[dict]:
        if stream_id not in self._tables:
            path, actual = self[stream_id]
            self._tables[stream_id] = media.frames(path, actual["index"], timeout=self.limits.get(path))
        return self._tables[stream_id]

    def shots(self, stream_id, ordinals) -> list[media.Shot]:
        """Pipeline 2 decode of the given ordinals, each checked against a sequential pass.

        A shot holds no pixels; they are read from a temporary file each time they are asked for.
        """
        path, actual = self[stream_id]
        limit = self.limits.get(path)
        cache = self._shots.setdefault(stream_id, {})
        missing = sorted({n for n in ordinals if n not in cache})
        if missing:
            table = self.table(stream_id)
            require(all(n < len(table) for n in missing), f"{stream_id}: ordinal beyond {len(table)} frames")
            for n in missing:  # before anything of that size is decoded
                _bounded(f"{stream_id} frame {n}", table[n]["width"], table[n]["height"])
            try:
                if stream_id not in self._crcs:
                    self._crcs[stream_id] = media.frame_crcs(path, actual["index"], table, timeout=limit)
                found = media.decode(path, actual["index"], table, missing, self._crcs[stream_id], timeout=limit)
            except media.Unhandled as error:  # a limit of this pipeline or this FFmpeg, not a fault in the package
                raise Unsupported(f"{stream_id}: {error}") from error
            cache.update(zip(missing, found))
        return [cache[n] for n in ordinals]


def resolve_sources(manifest: dict, local: dict) -> Sources:
    """Match every stream and sample against decoded media. Returns what was found."""
    media.supported()
    found, probes = Sources(), {}
    for stream_id, stream in manifest["streams"].items():
        if stream["kind"] == "data":
            raise Unsupported(f"{stream_id}: data streams are not decoded")
        if stream["asset"] not in local:
            raise media.MediaUnavailable(f"{stream_id}: asset bytes are not available")
        path = local[stream["asset"]]
        if stream["kind"] == "image":
            if manifest["assets"][stream["asset"]]["media_type"] != "image/png":
                raise Unsupported(f"{stream_id}: only PNG image streams are decoded")
            size = stream["dimensions"]
            _bounded(stream_id, int(size["width"]), int(size["height"]))
            media.png_rgb(path, (int(size["width"]), int(size["height"])))
            continue
        if path not in probes:
            probes[path] = media.probe(path)
            found.limits[path] = media.budget(probes[path])
        index = int(stream["locator"].get("index", -1))
        actual = next((s for s in probes[path]["streams"] if s["index"] == index), None)
        require(actual is not None and actual["codec_type"] == stream["kind"],
                f"{stream_id}: no {stream['kind']} track at index {index}")
        require(stream["locator"].get("track_id") in (None, actual.get("id")), f"{stream_id}: track id")
        require(stream.get("codec") in (None, actual.get("codec_name")), f"{stream_id}: codec")
        if stream["time_base"] is not None:
            require(fraction(stream["time_base"]) == Fraction(actual["time_base"]), f"{stream_id}: time_base")
        found[stream_id] = (path, actual)
        if stream["kind"] == "video":
            # The first presented frame decides. A record written before FORMAT.md said so may give
            # the container's own figure instead; this encoder's pipeline 2 may not.
            size = (stream["dimensions"]["width"], stream["dimensions"]["height"])
            table = found.table(stream_id)
            require(bool(table), f"{stream_id}: no decoded frames")
            strict = _ours(manifest["processes"][stream["process"]])
            allowed = {(table[0]["width"], table[0]["height"])}
            if not strict:
                allowed.add((actual["width"], actual["height"]))
            require(size in allowed, f"{stream_id}: dimensions")
        else:
            require(int(stream["sample_rate"]) == int(actual["sample_rate"])
                    and stream["channels"] == actual["channels"], f"{stream_id}: audio layout")

    hashed = {}
    for sample_id, sample in manifest.get("samples", {}).items():
        stream_id, native = sample["stream"], sample["native"]
        if stream_id not in found:
            continue
        frames = found.table(stream_id)
        require(native["epoch"] == "0" or _has_epoch(manifest, stream_id, native["epoch"]),
                f"{sample_id}: unknown epoch")
        pts = None if native["pts"] is None else int(native["pts"])
        if native["kind"] == "frame":
            ordinal = int(native["ordinal"])
            require(ordinal < len(frames), f"{sample_id}: ordinal beyond {len(frames)} frames")
            require(pts is None or frames[ordinal].get("pts") == pts, f"{sample_id}: pts mismatch")
            if media.FRAME_HASH in sample.get("extensions", {}):
                hashed.setdefault(stream_id, []).append((sample_id, ordinal, sample["extensions"][media.FRAME_HASH]))
            continue
        def heard(condition, detail):
            # Which samples a decoder presents at the ends of an audio stream changed between FFmpeg
            # releases, so under another release than the index names a mismatch decides nothing.
            if condition:
                return
            stated = _release(manifest["processes"][sample["process"]])
            if stated is not None and not media.version().startswith(stated):
                raise Unsupported(f"{sample_id}: {detail} under FFmpeg {media.version()}; the index names "
                                  f"{stated}, and decoded audio extents differ between releases")
            raise media.MediaError(f"{sample_id}: {detail}")

        start, count, position = int(native["index"]), int(native["count"]), 0
        heard(start + count <= sum(f["nb_samples"] for f in frames), "audio range too long")
        for frame in frames:
            if start < position + frame["nb_samples"]:
                break
            position += frame["nb_samples"]
        if pts is not None:
            actual = found[stream_id][1]
            ticks = Fraction(start - position, int(actual["sample_rate"])) / Fraction(actual["time_base"])
            heard(frame.get("pts") is not None and frame["pts"] + ticks == pts, "pts mismatch")

    # Where the encoder recorded what the decoder returned for a frame, the same frame must decode
    # to the same bytes here. This holds on every FFmpeg build that was tried.
    for stream_id, items in hashed.items():
        shots = found.shots(stream_id, [ordinal for _, ordinal, _ in items])
        for (sample_id, _, recorded), shot in zip(items, shots):
            require(isinstance(recorded, dict), f"{sample_id}: frame hash record is not an object")
            actual = {"sha256": shot.sha256, "pix_fmt": shot.pix_fmt,
                      "width": shot.size[0], "height": shot.size[1]}
            if recorded == actual:
                continue
            process = manifest["processes"][manifest["samples"][sample_id]["process"]]
            wrote = process["parameters"].get("ffmpeg_version")
            if wrote is not None and wrote != media.version():
                raise Unsupported(f"{sample_id}: the frame decodes to other bytes under another FFmpeg "
                                  f"than {wrote}")
            raise media.MediaError(f"{sample_id}: the source frame is not the frame that was recorded")
    return found


def _ours(process) -> bool:
    """Whether a process record names this encoder's current pipeline."""
    return process["name"].startswith("roamv-encode ") and process["version"] == media.PIPELINE


def _release(process):
    """The FFmpeg release an indexing process says it used, when it says."""
    stated = process["parameters"].get("ffmpeg_version")
    if stated is None and process["name"] in ("ffmpeg", "ffprobe"):
        stated = process["version"]
    return stated if isinstance(stated, str) and stated else None


def _has_epoch(manifest, stream_id, epoch):
    return any(m["stream"] == stream_id and m["epoch"] == epoch
               for m in manifest.get("time_maps", {}).values())


def _bounded(label, width: int, height: int) -> None:
    if width * height > media.MAX_PIXELS:
        raise Unsupported(f"{label}: {width}x{height} is beyond the checker's limit of 64 megapixels")


def _constant(stream_id, table) -> None:
    if len(media.runs(table)) > 1:
        raise Unsupported(f"{stream_id}: the source changes frame size and pipeline 1 selects frames by a "
                          "counter that restarts there, so its previews cannot be verified")


def _elsewhere() -> bool:
    return platform.machine().lower() not in ("x86_64", "amd64")


def reselect(manifest: dict, found: Sources) -> None:
    """Repeat the declared frame selection and require the same tiles."""
    samples = manifest.get("samples", {})
    for sheet_id, sheet in manifest.get("sheets", {}).items():
        declared = sheet["selection"]
        process = manifest["processes"][declared["process"]]
        method = declared["method"]
        pipeline = process["version"]
        if selection.PROCESSES.get(method) != process["name"] or pipeline not in media.PIPELINES:
            raise Unsupported(f"{sheet_id}: unknown selection {method!r} by {process['name']!r}")
        if pipeline == "1" and method not in ("uniform_time", "farthest_frame"):
            raise Unsupported(f"{sheet_id}: pipeline 1 has no selection {method!r}")
        tiles = [samples[t["sample"]] for t in sheet["tiles"]]
        streams = {s["stream"] for s in tiles}
        if len(streams) != 1 or not streams <= set(found) or any(s["native"]["kind"] != "frame" for s in tiles):
            raise Unsupported(f"{sheet_id}: only single-video-stream selections are repeated")
        stream_id = streams.pop()
        path, actual = found[stream_id]
        table = found.table(stream_id)
        budget = declared["tile_budget"]
        if method == "uniform_time" or method == "binned_farthest":
            stamps = [f.get("pts") for f in table]
            require(None not in stamps, f"{sheet_id}: frames without timestamps")
            times = [Fraction(p) for p in stamps]
        if method == "uniform_time":
            expected = selection.uniform(times, budget)
        else:
            if pipeline == "1":
                _constant(stream_id, table)
                thumbs = media.thumbnails_v1(path, actual["index"], selection.THUMBNAIL)
            else:
                thumbs = media.thumbnails(path, actual["index"], selection.THUMBNAIL,
                                          timeout=found.limits.get(path))
            require(len(thumbs) == len(table), f"{sheet_id}: frame count differs between ffmpeg and ffprobe")
            if method == "farthest_frame":
                expected = selection.farthest(thumbs, budget)
            elif method == "binned_farthest":
                expected = selection.binned(times, thumbs, budget)
            else:
                expected = selection.segments(thumbs, budget)[0]
        chosen = [int(s["native"]["ordinal"]) for s in tiles]
        if chosen != expected:
            recorded = process["parameters"].get("ffmpeg_version")
            if recorded is not None and recorded != media.version():
                raise Unsupported(f"{sheet_id}: selection differs under another FFmpeg than {recorded}")
            if pipeline == "1" and method != "uniform_time" and _elsewhere():
                raise Unsupported(f"{sheet_id}: selection differs, and pipeline 1 thumbnails are known to "
                                  "depend on the CPU architecture")
            raise media.MediaError(f"{sheet_id}: {method} selects frames {expected}, tiles show {chosen}")


def reproduce(manifest: dict, local: dict, found: Sources) -> bool:
    """Re-run the encoder pipeline and compare exact RGB. False if nothing to compare."""
    assets, processes = manifest["assets"], manifest["processes"]
    samples = manifest.get("samples", {})

    def recipe(asset_id, name):
        process = processes[assets[asset_id]["process"]]
        if process["name"] != name or process["version"] not in media.PIPELINES:
            raise Unsupported(f"{asset_id}: unknown pipeline {process['name']!r} {process['version']!r}")
        return process

    def size(asset_id):
        value = assets[asset_id]["dimensions"]
        width, height = int(value["width"]), int(value["height"])
        _bounded(asset_id, width, height)
        return width, height

    doubts = []

    def compare(expected, actual, process, label, lenient=False):
        if expected == actual:
            return
        recorded = process["parameters"].get("ffmpeg_version")
        if recorded != media.version():
            raise Unsupported(f"{label}: pixels differ and FFmpeg is not the recorded version {recorded}")
        if lenient and _elsewhere():
            raise Unsupported(f"{label}: pixels differ, and pipeline 1 is known not to reproduce on this "
                              "CPU architecture")
        if lenient and max(map(abs, map(sub, expected, actual))) <= V1_TOLERANCE:
            # Not decided yet: a larger difference in another image is still a failure.
            doubts.append(f"{label}: pixels differ by at most {V1_TOLERANCE} levels, which another FFmpeg "
                          "code path explains; pipeline 1 cannot tell that from an edit")
            return
        raise media.MediaError(f"{label}: pixels differ from reproduction")

    reselect(manifest, found)

    explained = {sheet[key] for sheet in manifest.get("sheets", {}).values() for key in ("image", "text")}
    compared = False
    for stream_id, (path, actual) in found.items():
        mine = [s for s in samples.values() if s["stream"] == stream_id and "image" in s
                and s["native"]["kind"] == "frame"
                and s["image"] != manifest["streams"][stream_id]["asset"]]
        if not mine:
            continue
        used = [recipe(s["image"], media.PREVIEW_PROCESS) for s in mine]
        ordinals = [int(s["native"]["ordinal"]) for s in mine]
        first = [n for n, process in enumerate(used) if process["version"] == "1"]
        second = [n for n, process in enumerate(used) if process["version"] != "1"]
        pixels = {}
        if first:
            _constant(stream_id, found.table(stream_id))
            whole = media.decoded_size(actual)
            _bounded(stream_id, *whole)
            decoded = media.decode_rgb_v1(path, actual["index"], [ordinals[n] for n in first], whole)
            pixels.update((n, (data, whole)) for n, data in zip(first, decoded))
        if second:
            table = found.table(stream_id)
            shots = found.shots(stream_id, [ordinals[n] for n in second])
            pixels.update(zip(second, shots))
        for n, (sample, process) in enumerate(zip(mine, used)):
            image = sample["image"]
            if process["version"] == "1":
                expected, shape = pixels[n]
            else:  # one frame at a time: read, turn upright by its own display matrix, compare, forget
                transform = media.orientation(actual, table[ordinals[n]])[0]
                expected, shape = media.orient(pixels[n].pixels, pixels[n].size, transform)
            require(size(image) == shape, f"{image}: preview dimensions")
            compare(expected, media.png_rgb(local[image], shape), process, image,
                    lenient=process["version"] == "1")
            explained.add(image)
            compared = True

    for sheet_id, sheet in manifest.get("sheets", {}).items():
        process = recipe(sheet["image"], media.SHEET_PROCESS)
        width, height = media.sheet_size(sheet["layout"])
        _bounded(sheet["image"], width, height)
        tiles = []
        for tile in sheet["tiles"]:
            preview = samples[tile["sample"]].get("image")
            if preview is None or tile["source_rect"] is not None:
                raise Unsupported(f"{sheet_id}: tiles without a preview, or cropped, are not reproduced")
            rect = [int(v) for v in tile["content_rect"]]
            if process["version"] != "1":  # pipeline 2 also decides where a frame sits in its cell
                sample = samples[tile["sample"]]
                actual, table = found[sample["stream"]][1], found.table(sample["stream"])
                cell = (int(sheet["layout"]["tile_width"]), int(sheet["layout"]["tile_height"]))
                require(media.fit(*media.upright(actual, table[0]), cell[0]) == cell,
                        f"{sheet_id}: the cell does not have the display shape of the stream's first frame")
                expected = media.placed(actual, table[int(sample["native"]["ordinal"])], cell)
                require(rect == expected, f"{sheet_id}: tile {tile['cell']} is placed at {rect}; its frame's "
                                          f"display shape gives {expected}")
            pixels = media.png_rgb(local[preview], size(preview))
            tiles.append((tile["cell"], rect, media.scale_rgb(pixels, size(preview), (rect[2], rect[3]))))
        width, height, expected = media.compose(sheet["layout"], tiles)
        compare(expected, media.png_rgb(local[sheet["image"]], (width, height)), process, sheet["image"])
        compared = True

    others = [key for key, asset in assets.items() if asset["role"] == "derived" and key not in explained]
    if others:
        raise Unsupported(f"derived assets with no known pipeline: {', '.join(others)}")
    if doubts:
        raise Unsupported(doubts[0])
    return compared

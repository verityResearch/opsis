"""Source resolution and derivative reproduction (needs FFmpeg).

Call only on a manifest that already passed schema, semantic, and integrity checks.
"""

from __future__ import annotations

from fractions import Fraction

import media
import selection


class Unsupported(ValueError):
    pass


def require(condition, detail):
    if not condition:
        raise media.MediaError(detail)


def fraction(value):
    return Fraction(int(value["n"]), int(value["d"]))


def resolve_sources(manifest: dict, local: dict) -> dict:
    """Match every stream and sample against decoded media. Returns probe results."""
    found, probes = {}, {}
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
            media.png_rgb(path, (int(size["width"]), int(size["height"])))
            continue
        if path not in probes:
            probes[path] = media.probe(path)
        index = int(stream["locator"].get("index", -1))
        actual = next((s for s in probes[path]["streams"] if s["index"] == index), None)
        require(actual is not None and actual["codec_type"] == stream["kind"],
                f"{stream_id}: no {stream['kind']} track at index {index}")
        require(stream["locator"].get("track_id") in (None, actual.get("id")), f"{stream_id}: track id")
        require(stream.get("codec") in (None, actual.get("codec_name")), f"{stream_id}: codec")
        if stream["time_base"] is not None:
            require(fraction(stream["time_base"]) == Fraction(actual["time_base"]), f"{stream_id}: time_base")
        if stream["kind"] == "video":
            size = stream["dimensions"]
            require((size["width"], size["height"]) == (actual["width"], actual["height"]),
                    f"{stream_id}: dimensions")
        else:
            require(int(stream["sample_rate"]) == int(actual["sample_rate"])
                    and stream["channels"] == actual["channels"], f"{stream_id}: audio layout")
        found[stream_id] = (path, actual)

    decoded = {}
    for sample_id, sample in manifest.get("samples", {}).items():
        stream_id, native = sample["stream"], sample["native"]
        if stream_id not in found:
            continue
        if stream_id not in decoded:
            path, actual = found[stream_id]
            decoded[stream_id] = media.frames(path, actual["index"])
        frames = decoded[stream_id]
        require(native["epoch"] == "0" or _has_epoch(manifest, stream_id, native["epoch"]),
                f"{sample_id}: unknown epoch")
        pts = None if native["pts"] is None else int(native["pts"])
        if native["kind"] == "frame":
            ordinal = int(native["ordinal"])
            require(ordinal < len(frames), f"{sample_id}: ordinal beyond {len(frames)} frames")
            require(pts is None or frames[ordinal].get("pts") == pts, f"{sample_id}: pts mismatch")
            continue
        start, count, position = int(native["index"]), int(native["count"]), 0
        require(start + count <= sum(f["nb_samples"] for f in frames), f"{sample_id}: audio range too long")
        for frame in frames:
            if start < position + frame["nb_samples"]:
                break
            position += frame["nb_samples"]
        if pts is not None:
            actual = found[stream_id][1]
            ticks = Fraction(start - position, int(actual["sample_rate"])) / Fraction(actual["time_base"])
            require(frame.get("pts") is not None and frame["pts"] + ticks == pts, f"{sample_id}: pts mismatch")
    return found


def _has_epoch(manifest, stream_id, epoch):
    return any(m["stream"] == stream_id and m["epoch"] == epoch
               for m in manifest.get("time_maps", {}).values())


def reselect(manifest: dict, found: dict) -> None:
    """Repeat the declared frame selection and require the same tiles."""
    samples = manifest.get("samples", {})
    for sheet_id, sheet in manifest.get("sheets", {}).items():
        declared = sheet["selection"]
        process = manifest["processes"][declared["process"]]
        method = declared["method"]
        if (selection.PROCESSES.get(method) != process["name"]
                or process["version"] != media.PIPELINE):
            raise Unsupported(f"{sheet_id}: unknown selection {method!r} by {process['name']!r}")
        tiles = [samples[t["sample"]] for t in sheet["tiles"]]
        streams = {s["stream"] for s in tiles}
        if len(streams) != 1 or not streams <= set(found) or any(s["native"]["kind"] != "frame" for s in tiles):
            raise Unsupported(f"{sheet_id}: only single-video-stream selections are repeated")
        path, actual = found[streams.pop()]
        budget = declared["tile_budget"]
        if method == "farthest_frame":
            thumbs = media.thumbnails(path, actual["index"], selection.THUMBNAIL)
            expected = selection.farthest(thumbs, budget)
        else:
            stamps = [f.get("pts") for f in media.frames(path, actual["index"])]
            require(None not in stamps, f"{sheet_id}: frames without timestamps")
            expected = selection.uniform([Fraction(p) for p in stamps], budget)
        chosen = [int(s["native"]["ordinal"]) for s in tiles]
        if chosen != expected:
            recorded = process["parameters"].get("ffmpeg_version")
            if recorded is not None and recorded != media.version():
                raise Unsupported(f"{sheet_id}: selection differs under another FFmpeg than {recorded}")
            raise media.MediaError(f"{sheet_id}: {method} selects frames {expected}, tiles show {chosen}")


def reproduce(manifest: dict, local: dict, found: dict) -> bool:
    """Re-run the encoder pipeline and compare exact RGB. False if nothing to compare."""
    assets, processes = manifest["assets"], manifest["processes"]
    samples = manifest.get("samples", {})

    def recipe(asset_id, name):
        process = processes[assets[asset_id]["process"]]
        if process["name"] != name or process["version"] != media.PIPELINE:
            raise Unsupported(f"{asset_id}: unknown pipeline {process['name']!r} {process['version']!r}")
        return process

    def size(asset_id):
        value = assets[asset_id]["dimensions"]
        return int(value["width"]), int(value["height"])

    def compare(expected, actual, process, label):
        if expected == actual:
            return
        recorded = process["parameters"].get("ffmpeg_version")
        if recorded != media.version():
            raise Unsupported(f"{label}: pixels differ and FFmpeg is not the recorded version {recorded}")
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
        processes_used = [recipe(s["image"], media.PREVIEW_PROCESS) for s in mine]
        expected = media.decode_rgb(path, actual["index"], [int(s["native"]["ordinal"]) for s in mine],
                                    media.decoded_size(actual))
        for sample, pixels, process in zip(mine, expected, processes_used):
            image = sample["image"]
            require(size(image) == media.decoded_size(actual), f"{image}: preview dimensions")
            compare(pixels, media.png_rgb(local[image], size(image)), process, image)
            explained.add(image)
            compared = True

    for sheet_id, sheet in manifest.get("sheets", {}).items():
        process = recipe(sheet["image"], media.SHEET_PROCESS)
        tiles = []
        for tile in sheet["tiles"]:
            preview = samples[tile["sample"]].get("image")
            if preview is None or tile["source_rect"] is not None:
                raise Unsupported(f"{sheet_id}: tiles without a preview, or cropped, are not reproduced")
            rect = [int(v) for v in tile["content_rect"]]
            pixels = media.png_rgb(local[preview], size(preview))
            tiles.append((tile["cell"], rect, media.scale_rgb(pixels, size(preview), (rect[2], rect[3]))))
        width, height, expected = media.compose(sheet["layout"], tiles)
        compare(expected, media.png_rgb(local[sheet["image"]], (width, height)), process, sheet["image"])
        compared = True

    others = [key for key, asset in assets.items() if asset["role"] == "derived" and key not in explained]
    if others:
        raise Unsupported(f"derived assets with no known pipeline: {', '.join(others)}")
    return compared

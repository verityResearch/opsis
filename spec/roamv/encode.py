#!/usr/bin/env python3
"""Encode one video file into a sealed ROAMV 0.1.0-draft.1 package.

Standard library plus an installed FFmpeg/ffprobe.
"""

from __future__ import annotations

from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import tempfile

import media
import selection
from check import sheet_text

MEDIA_TYPES = {
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".mkv": "video/x-matroska",
    ".webm": "video/webm", ".avi": "video/x-msvideo", ".ts": "video/mp2t", ".mpg": "video/mpeg",
    ".ogv": "video/ogg", ".flv": "video/x-flv",
}
BACKGROUND = [90, 90, 96]
GAP = 2


def q(value: Fraction) -> dict:
    return {"n": str(value.numerator), "d": str(value.denominator)}


def encode(source, output, tiles: int = 4, tile_width: int = 320, package_id: str | None = None,
           revision: str = "r1", origin: str = "unknown", select: str = "uniform") -> Path:
    source, output = Path(source), Path(output)
    if not source.is_file():
        raise media.MediaError(f"{source}: not a file")
    if not 2 <= tiles <= 64 or not 1 <= tile_width <= 4096:
        raise media.MediaError("tiles must be 2..64 and tile width 1..4096")
    for name, value in (("id", package_id), ("revision", revision)):
        if value is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value):
            raise media.MediaError(f"invalid package {name}: {value!r}")
    if select not in ("uniform", "change"):
        raise media.MediaError(f"unknown selection: {select!r}")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise media.MediaError(f"{output}: exists and is not an empty directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".roamv-") as temporary:
        root = Path(temporary) / "package"
        root.mkdir()
        _write(source, root, tiles, tile_width,
               package_id or re.sub(r"[^A-Za-z0-9_.-]+", "-", source.stem).strip("-._")[:128] or "video",
               revision, origin, select)
        if output.exists():
            output.rmdir()
        root.rename(output)
    return output


def _write(source, root, budget, tile_width, package_id, revision, origin, how):
    assets, streams, time_maps, samples, spans, sheets, coverage, processes = ({} for _ in range(8))
    ffmpeg = media.version()
    suffix = source.suffix.lower() if source.suffix.lower() in MEDIA_TYPES else ".bin"

    def asset(key, path, data=None, **fields):
        target = root / path
        target.parent.mkdir(exist_ok=True)
        if data is None:
            shutil.copyfile(source, target)
        else:
            target.write_bytes(data)
        digest = hashlib.sha256()
        with target.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        assets[key] = {**fields, "bytes": str(target.stat().st_size),
                       "sha256": digest.hexdigest(), "location": {"path": path}}
        return target

    def process(key, name, inputs, **parameters):
        processes[key] = {"name": name, "version": media.PIPELINE, "inputs": inputs,
                          "parameters": parameters}

    copy = asset("source", f"media/source{suffix}", role="source", origin=origin,
                 media_type=MEDIA_TYPES.get(suffix, "application/octet-stream"))
    # Everything below reads the packaged copy, so records describe the sealed bytes.
    info = media.probe(copy)
    process("index", "roamv-encode index", ["source"], ffmpeg_version=ffmpeg,
            video_order="decoded presentation order", time_origin="source presentation timestamp zero",
            decoder_error_policy="FFmpeg default")
    process("describe", "roamv-encode describe", ["source"], scope="whole source")

    starts, ends, videos = [], [], []
    counts = {"video": 0, "audio": 0}
    for track in info["streams"]:
        kind = track["codec_type"]
        if kind not in counts or track.get("disposition", {}).get("attached_pic"):
            continue
        stream_id = kind if not counts[kind] else f"{kind}-{counts[kind] + 1}"
        counts[kind] += 1
        base = Fraction(track["time_base"])
        record = {"asset": "source", "kind": kind, "codec": track.get("codec_name", "unknown"),
                  "locator": {"kind": "container_track", "index": track["index"],
                              "track_id": track.get("id")},
                  "time_base": q(base), "acquisition": "continuous", "process": "index"}
        if kind == "video":
            record["dimensions"] = {"width": track["width"], "height": track["height"]}
        else:
            record["sample_rate"], record["channels"] = int(track["sample_rate"]), track["channels"]
        streams[stream_id] = record
        time_maps[f"{stream_id}-time"] = {
            "stream": stream_id, "epoch": "0", "start_pts": None, "end_pts": None,
            "rate": q(Fraction(1)), "offset": q(Fraction(0)), "uncertainty": q(Fraction(0)),
            "process": "index"}

        frames = media.frames(copy, track["index"])
        stamps = [f.get("pts") for f in frames]
        if not frames or (kind == "video" and None in stamps):
            raise media.MediaError(f"{stream_id}: no decoded frames, or frames without timestamps")
        known = [p for p in stamps if p is not None]
        if any(b < a for a, b in zip(known, known[1:])):
            raise media.MediaError(f"{stream_id}: timestamps go backwards (multiple epochs unsupported)")
        if not known:
            continue
        last = frames[stamps.index(known[-1])]
        if kind == "video":
            length = last.get("duration") or last.get("pkt_duration") or (
                known[-1] - known[-2] if len(known) > 1 else 1)
            videos.append((stream_id, track, [p * base for p in known], known))
        else:
            length = Fraction(last["nb_samples"], int(track["sample_rate"])) / base
        starts.append(known[0] * base)
        ends.append((known[-1] + max(length, 1)) * base)
    if not videos:
        raise media.MediaError(f"{source}: no decodable video stream")

    start, end = min(starts), max(ends)
    bounds = {"start": q(start), "end": q(end)}
    spans["whole"] = {"kind": "segment", **bounds, "streams": list(streams), "process": "describe"}

    for stream_id, track, times, stamps in videos:
        if how == "change":
            method = "farthest_frame"
            thumbs = media.thumbnails(copy, track["index"], selection.THUMBNAIL)
            if len(thumbs) != len(times):
                raise media.MediaError(f"{stream_id}: frame count differs between ffmpeg and ffprobe")
            ordinals = selection.farthest(thumbs, budget)
            chosen_by = {"requested_tiles": budget, "thumbnail": list(selection.THUMBNAIL),
                         "noise_floor": selection.NOISE_FLOOR}
        else:
            method = "uniform_time"
            ordinals = selection.uniform(times, budget)
            chosen_by = {"requested_tiles": budget}
        size = media.decoded_size(track)
        pixels = media.decode_rgb(copy, track["index"], ordinals, size)
        process("preview", media.PREVIEW_PROCESS, ["source"], ffmpeg_version=ffmpeg,
                pixel_format="rgb24", resize="none", orientation="FFmpeg autorotate",
                color_policy="decoder default")
        ids, images = [], []
        for ordinal, frame in zip(ordinals, pixels):
            sample_id = f"{stream_id}-f{ordinal}"
            image_id = f"{sample_id}-image"
            asset(image_id, f"images/{sample_id}.png", media.png(*size, frame), role="derived",
                  media_type="image/png", process="preview", color_space="unspecified",
                  dimensions={"width": size[0], "height": size[1]})
            samples[sample_id] = {
                "stream": stream_id,
                "native": {"kind": "frame", "epoch": "0", "ordinal": str(ordinal), "pts": str(stamps[ordinal])},
                "time": q(times[ordinal]), "time_basis": "mapped", "time_map": f"{stream_id}-time",
                "uncertainty": q(Fraction(0)), "process": "index", "image": image_id}
            ids.append(sample_id)
            images.append(image_id)
        if len(ids) < 2:
            continue  # a single frame is delivered as a still, never as a sheet

        sheet_id = "overview" if stream_id == "video" else f"overview-{stream_id}"
        # Display size: apply sample aspect ratio, never upscale.
        sar = track.get("sample_aspect_ratio", "1:1")
        a, b = (int(v) for v in sar.split(":"))
        aspect = Fraction(a, b) if a and b else Fraction(1)
        if size != (track["width"], track["height"]):
            aspect = 1 / aspect
        shown = size[0] * aspect
        width = max(1, min(tile_width, round(shown)))
        height = max(1, round(Fraction(size[1]) * width / shown))
        columns = math.ceil(math.sqrt(len(ids)))
        layout = {"columns": columns, "rows": math.ceil(len(ids) / columns), "tile_width": width,
                  "tile_height": height, "gap": GAP, "background": BACKGROUND}
        rect = [0, 0, width, height]
        sheet_w, sheet_h, canvas = media.compose(layout, [
            (cell, rect, media.scale_rgb(frame, size, (width, height)))
            for cell, frame in enumerate(pixels)])
        render, select, text = f"{sheet_id}-render", f"{sheet_id}-select", f"{sheet_id}-text"
        process(render, media.SHEET_PROCESS, images, ffmpeg_version=ffmpeg,
                steps=["scale each preview to its content rectangle (swscale area)",
                       "place row-major on the background", "encode RGB8 PNG"])
        process(select, selection.PROCESSES[method], ["source"], ffmpeg_version=ffmpeg, **chosen_by)
        process(f"{text}-projection", "ROAMV sheet text projection", [], sheet=sheet_id)
        asset(f"{sheet_id}-image", f"images/{sheet_id}.png", media.png(sheet_w, sheet_h, canvas),
              role="derived", media_type="image/png", process=render, color_space="unspecified",
              dimensions={"width": sheet_w, "height": sheet_h})
        shown_times = [times[n] for n in ordinals]
        points = [start, *shown_times, end]
        coverage[f"{sheet_id}-coverage"] = {
            "span": "whole", "stream": stream_id,
            "analysis": "all_samples" if how == "change" else "not_run",
            "analysis_process": select if how == "change" else None,
            "analyzed_samples": [], "analyzed_intervals": [bounds] if how == "change" else [],
            "selected_samples": ids,
            "max_selected_gap": q(max(y - x for x, y in zip(points, points[1:]))),
            "issues": [{"code": "appearance_only", "interval": bounds,
                        "detail": "Frames were chosen by gray thumbnail difference; this is not event "
                                  "detection, and repeated or very small changes can be omitted."}
                       if how == "change" else
                       {"code": "not_analyzed", "interval": bounds,
                        "detail": "No activity detector was run; frames were selected by uniform time."}]}
        issues = [{"code": "color_unspecified", "detail": "PNG color conversion used the decoder default."}]
        if counts["audio"] or any(t["codec_type"] == "audio" for t in info["streams"]):
            issues.append({"code": "audio_not_shown",
                           "detail": "The source contains audio; this sheet presents video frames only."})
        unmet = [] if len(ids) == budget else [f"{budget} distinct frames requested, {len(ids)} available"]
        sheets[sheet_id] = {
            "span": "whole", "image": f"{sheet_id}-image", "text": text, "role": "overview",
            "layout": layout,
            "tiles": [{"cell": c, "sample": s, "content_rect": rect, "source_rect": None}
                      for c, s in enumerate(ids)],
            "selection": {"method": method, "parameters": chosen_by,
                          "process": select, "tile_budget": budget,
                          "status": "insufficient" if unmet else "satisfied", "unmet": unmet,
                          "coverage": [f"{sheet_id}-coverage"]},
            "render_process": render, "issues": issues}

    manifest = {
        "format": "ROAMV", "version": "0.1.0-draft.1", "id": package_id, "revision": revision,
        "time_unit": "second", "source_mode": "embedded", "required_extensions": [],
        "entrypoints": ["whole"], "assets": assets, "streams": streams, "time_maps": time_maps,
        "samples": samples, "spans": spans, "sheets": sheets, "coverage": coverage,
        "processes": processes}
    for sheet_id, sheet in sheets.items():
        asset(sheet["text"], f"text/{sheet_id}.txt", sheet_text(manifest, sheet_id).encode(),
              role="derived", media_type="text/plain", process=f"{sheet['text']}-projection")
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

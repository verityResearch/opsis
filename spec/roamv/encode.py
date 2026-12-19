#!/usr/bin/env python3
"""Encode one video file, or one PNG image, into a sealed ROAMV 0.1.0-draft.1 package.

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

OCTETS = ("application/octet-stream", ".bin")
# ffprobe's name for a demuxer, then the media type and the file suffixes that go with it. The
# first suffix is used unless the input already has one of the others.
PLAIN = {
    "avi": ("video/x-msvideo", (".avi",)),
    "mpegts": ("video/mp2t", (".ts",)),
    "mpeg": ("video/mpeg", (".mpg", ".mpeg", ".vob")),
    "ogg": ("video/ogg", (".ogv", ".ogg")),
    "flv": ("video/x-flv", (".flv",)),
    "png_pipe": ("image/png", (".png",)),
}
# One demuxer reads several ISO base media formats; the file's major brand says which it is.
BRANDS = (
    (("qt",), "video/quicktime", (".mov",)),
    (("3g2",), "video/3gpp2", (".3g2",)),
    (("3gp", "3gr", "3gs"), "video/3gpp", (".3gp",)),
    (("M4V",), "video/mp4", (".m4v", ".mp4")),
    (("iso", "mp4", "avc", "dash", "cmf"), "video/mp4", (".mp4", ".m4v")),
)
DOCTYPES = {"matroska": ("video/x-matroska", (".mkv",)), "webm": ("video/webm", (".webm",))}
BACKGROUND = [90, 90, 96]
GAP = 2
HDR = ("smpte2084", "arib-std-b67")
SELECTIONS = {"uniform": "uniform_time", "change": "farthest_frame", "binned": "binned_farthest",
              "segments": "change_segments"}
# How much is written out in full; anything beyond is counted and said to be left out.
LISTED_GAPS = 8
LISTED_INTERVALS = 1024
LISTED_SHAPES = 64


def q(value: Fraction) -> dict:
    return {"n": str(value.numerator), "d": str(value.denominator)}


def interval(start: Fraction, end: Fraction) -> dict:
    return {"start": q(start), "end": q(end)}


def doctype(path: Path) -> str:
    """The DocType of an EBML file, the field that tells WebM from Matroska; empty when not found."""
    with path.open("rb") as handle:
        head = handle.read(4096)
    at = head.find(b"\x42\x82")
    if not head.startswith(b"\x1a\x45\xdf\xa3") or at < 0 or at + 3 > len(head) or not head[at + 2] & 0x80:
        return ""
    return head[at + 3:at + 3 + (head[at + 2] & 0x7F)].decode("ascii", "replace")


def container(info: dict, path: Path, suffix: str) -> tuple[str, str]:
    """Media type and file suffix for the packaged copy, from what the file says it is.

    The name the input came with decides nothing about the type. It is kept only when it is one of
    the usual suffixes for the type that was found. A file of a family whose member cannot be told
    is recorded as plain bytes.
    """
    family = info.get("format", {}).get("format_name", "")
    found = PLAIN.get(family)
    if family == "mov,mp4,m4a,3gp,3g2,mj2":
        brand = ((info["format"].get("tags") or {}).get("major_brand") or "").strip()
        found = next(((kind, names) for starts, kind, names in BRANDS if brand.startswith(starts)), None)
    elif family == "matroska,webm":
        found = DOCTYPES.get(doctype(path))
    if found is None:
        return OCTETS
    media_type, suffixes = found
    return media_type, suffix if suffix in suffixes else suffixes[0]


def depth(track: dict, formats) -> int | None:
    """Most bits per sample among the given pixel formats of a track, or None when it cannot be told."""
    raw = str(track.get("bits_per_raw_sample", ""))
    stated = [int(raw)] if raw.isdigit() and int(raw) else []
    listed = [media.bit_depth(pix_fmt) for pix_fmt in formats]
    if None in listed and not stated:
        return None
    return max([*stated, *(value for value in listed if value)], default=None)


def gaps(table: list[dict], base: Fraction) -> list[tuple[Fraction, Fraction]]:
    """Stretches between consecutive frames that no frame covers, by the frames' own durations.

    One tick of the stream's time base is allowed for, since timestamps and durations are each
    rounded to it. A frame without a duration is taken to last until the next frame.
    """
    out = []
    for frame, following in zip(table, table[1:]):
        length = frame.get("duration") or frame.get("pkt_duration")
        if length and following["pts"] - (frame["pts"] + length) > 1:
            out.append(((frame["pts"] + length) * base, following["pts"] * base))
    return out


def shapes(track: dict, table: list[dict]) -> list[dict]:
    """Runs of frames with one raster, pixel format, pixel aspect ratio and display matrix."""
    out, last = [], None
    for n, frame in enumerate(table):
        transform, exact = media.orientation(track, frame)
        aspect = media.pixel_aspect(track, frame)
        now = (frame["width"], frame["height"], frame["pix_fmt"], aspect, transform, exact)
        if now != last:
            out.append({"from_ordinal": str(n), "width": frame["width"], "height": frame["height"],
                        "pix_fmt": frame["pix_fmt"],
                        "sample_aspect_ratio": f"{aspect.numerator}:{aspect.denominator}",
                        "display_matrix": [[transform[0], transform[1]], [transform[2], transform[3]]],
                        "display_matrix_applied": exact})
            last = now
    return out


def describe(track: dict, runs: list[dict]) -> dict:
    """Facts about a video track that the stream record has no field for."""
    out = {key: track.get(key) or "unknown" for key in (
        "field_order", "color_range", "color_space", "color_transfer", "color_primaries")}
    out.update({key: runs[0][key] for key in ("pix_fmt", "sample_aspect_ratio", "display_matrix",
                                              "display_matrix_applied")})
    bits = depth(track, {run["pix_fmt"] for run in runs})
    out["bits_per_sample"] = "unknown" if bits is None else bits
    if len(runs) > 1:
        out["frame_shapes"] = runs[:LISTED_SHAPES]
        out["frame_shape_runs"] = len(runs)
    return out


def source_issues(track: dict, frames: list[dict], runs: list[dict]) -> list[dict]:
    """What the conversion of these frames to upright 8-bit RGB did not carry over, or cannot vouch for."""
    out = []
    formats = {frame["pix_fmt"] for frame in frames}
    if not all(media.orientation(track, frame)[1] for frame in frames):
        out.append({"code": "orientation_not_applied",
                    "detail": "The source carries a display matrix that is not a quarter turn or a mirror; "
                              "frames are shown as decoded."})
    if len({json.dumps(run["display_matrix"]) for run in runs}) > 1:
        out.append({"code": "orientation_varies",
                    "detail": "Frames of this stream carry different display matrices, or only some carry one. "
                              "Each frame is turned by the one FFmpeg reports for it, which may differ from "
                              "how a player shows the stream."})
    if any(media.has_alpha(pix_fmt) for pix_fmt in formats):
        out.append({"code": "alpha_dropped",
                    "detail": "The source has an alpha channel; previews and tiles show colour only."})
    if track.get("field_order") in ("tt", "bb", "tb", "bt"):
        out.append({"code": "interlaced_source",
                    "detail": f"The source is interlaced (field order {track['field_order']}); "
                              "frames are shown as decoded, without deinterlacing."})
    bits = depth(track, formats)
    if track.get("color_transfer") in HDR:
        out.append({"code": "hdr_not_tone_mapped",
                    "detail": f"The source uses the {track['color_transfer']} transfer characteristic; "
                              "conversion to 8-bit RGB applied no tone mapping."})
    elif bits is not None and bits > 8:
        out.append({"code": "bit_depth_reduced",
                    "detail": f"The source has {bits} bits per sample; previews and tiles have 8."})
    return out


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
    if select not in SELECTIONS:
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
    media.supported()
    assets, streams, time_maps, samples, spans, sheets, coverage, processes = ({} for _ in range(8))
    ffmpeg = media.version()

    def register(key, path, **fields):
        target = root / path
        digest = hashlib.sha256()
        with target.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        assets[key] = {**fields, "bytes": str(target.stat().st_size),
                       "sha256": digest.hexdigest(), "location": {"path": path}}
        return target

    def asset(key, path, data, **fields):
        target = root / path
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(data)
        return register(key, path, **fields)

    def process(key, name, inputs, **parameters):
        processes[key] = {"name": name, "version": media.PIPELINE, "inputs": inputs,
                          "parameters": parameters}

    def finish(entrypoints):
        manifest = {
            "format": "ROAMV", "version": "0.1.0-draft.1", "id": package_id, "revision": revision,
            "time_unit": "second", "source_mode": "embedded", "required_extensions": [],
            "entrypoints": entrypoints, "assets": assets, "streams": streams, "time_maps": time_maps,
            "samples": samples, "spans": spans, "sheets": sheets, "coverage": coverage,
            "processes": processes}
        for sheet_id, sheet in sheets.items():
            asset(sheet["text"], f"text/{sheet_id}.txt", sheet_text(manifest, sheet_id).encode(),
                  role="derived", media_type="text/plain", process=f"{sheet['text']}-projection")
        (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    (root / "media").mkdir()
    staged = root / "media" / "source"
    shutil.copyfile(source, staged)
    # Everything below reads the packaged copy, so records describe the sealed bytes.
    try:
        info = media.probe(staged)
    except media.MediaUnavailable:
        raise
    except media.MediaError as error:  # ffprobe's own words name the temporary copy, not the input
        raise media.MediaError(f"{source}: ffprobe cannot read this as one of the containers "
                               "the encoder accepts") from error
    media_type, suffix = container(info, staged, source.suffix.lower())
    copy = staged.rename(staged.with_name(f"source{suffix}"))
    limit = media.budget(info)

    if media_type == "image/png":
        track = next((t for t in info["streams"] if t.get("codec_type") == "video"), None)
        if track is None:
            raise media.MediaError(f"{source}: no image")
        # One complete picture of the stated size, or no package: a header alone proves neither.
        try:
            media.png_rgb(copy, (track["width"], track["height"]))
        except media.MediaError as error:
            raise media.MediaError(f"{source}: not one complete PNG image of "
                                   f"{track['width']}x{track['height']}") from error
        size = {"width": track["width"], "height": track["height"]}
        register("source", f"media/source{suffix}", role="source", origin=origin, media_type=media_type,
                 dimensions=size, color_space="unspecified")
        process("index", "roamv-encode index", ["source"], ffmpeg_version=ffmpeg,
                scope="the whole asset as one still image")
        streams["image"] = {"asset": "source", "kind": "image", "codec": track.get("codec_name", "unknown"),
                            "locator": {"kind": "whole_asset"}, "time_base": None, "dimensions": size,
                            "acquisition": "sparse", "process": "index"}
        # A single image is delivered as a still: no clock, no span, never a sheet.
        samples["image"] = {"stream": "image", "native": {"kind": "image"}, "time": None,
                            "time_basis": "unknown", "uncertainty": None, "process": "index", "image": "source"}
        return finish([])

    register("source", f"media/source{suffix}", role="source", origin=origin, media_type=media_type)
    process("index", "roamv-encode index", ["source"], ffmpeg_version=ffmpeg,
            video_order="decoded presentation order", time_origin="source presentation timestamp zero",
            decoder_error_policy="FFmpeg default; what ffprobe reported while decoding every frame is "
                                 "kept in decoder_messages")
    process("describe", "roamv-encode describe", ["source"], scope="whole source")

    starts, ends, videos = [], [], []
    counts = {"video": 0, "audio": 0}
    facts, messages = {}, {}
    for track in info["streams"]:
        kind = track["codec_type"]
        if kind not in counts or track.get("disposition", {}).get("attached_pic"):
            continue
        stream_id = kind if not counts[kind] else f"{kind}-{counts[kind] + 1}"
        counts[kind] += 1
        base = Fraction(track["time_base"])
        table = media.frames(copy, track["index"], messages.setdefault(stream_id, []), limit)
        stamps = [f.get("pts") for f in table]
        if not table or (kind == "video" and None in stamps):
            raise media.MediaError(f"{stream_id}: no decoded frames, or frames without timestamps")
        record = {"asset": "source", "kind": kind, "codec": track.get("codec_name", "unknown"),
                  "locator": {"kind": "container_track", "index": track["index"],
                              "track_id": track.get("id")},
                  "time_base": q(base), "acquisition": "continuous", "process": "index"}
        if kind == "video":  # the first presented frame, which the container's own record need not match
            record["dimensions"] = {"width": table[0]["width"], "height": table[0]["height"]}
        else:
            record["sample_rate"], record["channels"] = int(track["sample_rate"]), track["channels"]
        streams[stream_id] = record
        time_maps[f"{stream_id}-time"] = {
            "stream": stream_id, "epoch": "0", "start_pts": None, "end_pts": None,
            "rate": q(Fraction(1)), "offset": q(Fraction(0)), "uncertainty": q(Fraction(0)),
            "process": "index"}

        known = [p for p in stamps if p is not None]
        if any(b < a for a, b in zip(known, known[1:])):
            raise media.MediaError(f"{stream_id}: timestamps go backwards (multiple epochs unsupported)")
        if not known:
            continue
        last = table[stamps.index(known[-1])]
        if kind == "video":
            length = last.get("duration") or last.get("pkt_duration") or (
                known[-1] - known[-2] if len(known) > 1 else 1)
        else:
            length = Fraction(last["nb_samples"], int(track["sample_rate"])) / base
        extent = (known[0] * base, (known[-1] + max(length, 1)) * base)
        if kind == "video":
            videos.append((stream_id, track, base, table, extent))
        starts.append(extent[0])
        ends.append(extent[1])
    if not videos:
        raise media.MediaError(f"{source}: no decodable video stream")

    start, end = min(starts), max(ends)
    bounds = interval(start, end)
    spans["whole"] = {"kind": "segment", **bounds, "streams": list(streams), "process": "describe"}

    for stream_id, track, base, table, extent in videos:
        log, index, total = messages[stream_id], track["index"], len(table)
        stamps = [frame["pts"] for frame in table]
        times = [pts * base for pts in stamps]
        method = SELECTIONS[how]
        analysed = method != "uniform_time"
        counted = None
        if analysed:
            thumbs = media.thumbnails(copy, index, selection.THUMBNAIL, limit)
            if len(thumbs) != total:
                raise media.MediaError(f"{stream_id}: frame count differs between ffmpeg and ffprobe")
            chosen_by = {"requested_tiles": budget, "thumbnail": list(selection.THUMBNAIL),
                         "noise_floor": selection.NOISE_FLOOR}
            if method == "farthest_frame":
                ordinals = selection.farthest(thumbs, budget)
            elif method == "binned_farthest":
                ordinals = selection.binned(times, thumbs, budget)
            else:
                ordinals, counted = selection.segments(thumbs, budget)
        else:
            ordinals = selection.uniform(times, budget)
            chosen_by = {"requested_tiles": budget}

        crcs = media.frame_crcs(copy, index, table, limit)
        shots = media.decode(copy, index, table, ordinals, crcs, limit)
        runs = shapes(track, table)
        facts[stream_id] = describe(track, runs)
        nominal = (table[0]["width"], table[0]["height"])
        process("preview", media.PREVIEW_PROCESS, ["source"], ffmpeg_version=ffmpeg,
                pixel_format="rgb24", resize="none",
                frame_selection="by timestamp; each frame is checked against a sequential decode",
                decoder="-idct simple",
                conversion=f"swscale {media.SWS}, chroma taken as centred",
                orientation="each frame's display matrix, or the stream's, applied after conversion",
                color_policy="decoder default")
        # The cell has the display shape of the first presented frame, never enlarged.
        cell = media.fit(*media.upright(track, table[0]), tile_width)
        ids, images, rects, tiles = [], [], [], []
        for ordinal, shot in zip(ordinals, shots):
            frame = table[ordinal]
            pixels, size = media.orient(shot.pixels, shot.size, media.orientation(track, frame)[0])
            sample_id = f"{stream_id}-f{ordinal}"
            image_id = f"{sample_id}-image"
            asset(image_id, f"images/{sample_id}.png", media.png(*size, pixels), role="derived",
                  media_type="image/png", process="preview", color_space="unspecified",
                  dimensions={"width": size[0], "height": size[1]})
            samples[sample_id] = {
                "stream": stream_id,
                "native": {"kind": "frame", "epoch": "0", "ordinal": str(ordinal), "pts": str(stamps[ordinal])},
                "time": q(times[ordinal]), "time_basis": "mapped", "time_map": f"{stream_id}-time",
                "uncertainty": q(Fraction(0)), "process": "index", "image": image_id,
                "extensions": {media.FRAME_HASH: {
                    "sha256": shot.sha256, "pix_fmt": shot.pix_fmt,
                    "width": shot.size[0], "height": shot.size[1]}}}
            if shot.size != nominal:
                samples[sample_id]["issues"] = [{
                    "code": "frame_size",
                    "detail": f"This frame is {shot.size[0]}x{shot.size[1]}; "
                              f"the stream record gives {nominal[0]}x{nominal[1]}."}]
            rect = media.placed(track, frame, cell)
            ids.append(sample_id)
            images.append(image_id)
            rects.append(rect)
            # Only the tile is kept: the full picture is on disk and is not needed again.
            tiles.append(media.scale_rgb(pixels, size, (rect[2], rect[3])))
        lost = source_issues(track, [table[n] for n in ordinals], runs)
        said = [{"code": "decode_failure",
                 "detail": "ffprobe reported while decoding this stream: " + "; ".join(log)}] if log else []
        if len(ids) < 2:  # a single frame is delivered as a still, never as a sheet
            if said or lost:
                samples[ids[0]].setdefault("issues", []).extend([*said, *lost])
            continue

        sheet_id = "overview" if stream_id == "video" else f"overview-{stream_id}"
        columns = math.ceil(math.sqrt(len(ids)))
        layout = {"columns": columns, "rows": math.ceil(len(ids) / columns), "tile_width": cell[0],
                  "tile_height": cell[1], "gap": GAP, "background": BACKGROUND}
        sheet_w, sheet_h, canvas = media.compose(layout, list(zip(range(len(ids)), rects, tiles)))
        render, select, text = f"{sheet_id}-render", f"{sheet_id}-select", f"{sheet_id}-text"
        process(render, media.SHEET_PROCESS, images, ffmpeg_version=ffmpeg,
                steps=["give each preview its frame's display shape inside the cell, never enlarged",
                       "scale each preview to that rectangle (swscale area)",
                       "place row-major on the background", "encode RGB8 PNG"])
        process(select, selection.PROCESSES[method], ["source"], ffmpeg_version=ffmpeg, **chosen_by)
        process(f"{text}-projection", "ROAMV sheet text projection", [], sheet=sheet_id)
        asset(f"{sheet_id}-image", f"images/{sheet_id}.png", media.png(sheet_w, sheet_h, canvas),
              role="derived", media_type="image/png", process=render, color_space="unspecified",
              dimensions={"width": sheet_w, "height": sheet_h})
        shown_times = [times[n] for n in ordinals]
        points = [start, *shown_times, end]
        if analysed:
            found = [{"code": "appearance_only", "interval": bounds,
                      "detail": "Frames were chosen by RGB thumbnail difference; this is not event "
                                "detection, and repeated or very small changes can be omitted."}]
        else:
            found = [{"code": "not_analyzed", "interval": bounds,
                      "detail": "No activity detector was run; frames were selected by uniform time."}]
        if counted is not None:
            found.append({"code": "appearance_segments", "interval": bounds,
                          "detail": f"{counted} runs of frames whose RGB thumbnails stay within the noise "
                                    f"floor of the run's first frame; {len(ids)} frames are shown."})
        # Where the stream has frames: its own extent without the stretches that no frame covers.
        holes = gaps(table, base)
        edges = [extent[0], *(edge for hole in holes for edge in hole), extent[1]]
        covered = [interval(a, b) for a, b in zip(edges[::2], edges[1::2])]
        longest = sorted(sorted(holes, key=lambda hole: hole[0] - hole[1])[:LISTED_GAPS])
        for a, b in longest:
            found.append({"code": "source_gap", "interval": interval(a, b),
                          "detail": "No frame of this stream is presented in this interval, going by the "
                                    "durations FFmpeg reports for its frames."})
        if len(holes) > len(longest):
            together = sum(b - a for a, b in holes)
            found.append({"code": "source_gap",
                          "detail": f"{len(holes)} intervals without a frame in all, "
                                    f"{together.numerator}/{together.denominator} seconds together; "
                                    f"the {len(longest)} longest are listed."})
        if analysed and len(covered) > LISTED_INTERVALS:
            found.append({"code": "analysis_intervals_truncated",
                          "detail": f"Frames were inspected in {len(covered)} separate intervals; "
                                    f"the first {LISTED_INTERVALS} are listed as analysed."})
        found.extend(said)
        coverage[f"{sheet_id}-coverage"] = {
            "span": "whole", "stream": stream_id,
            "analysis": "all_samples" if analysed else "not_run",
            "analysis_process": select if analysed else None,
            "analyzed_samples": [], "analyzed_intervals": covered[:LISTED_INTERVALS] if analysed else [],
            "selected_samples": ids,
            "max_selected_gap": q(max(y - x for x, y in zip(points, points[1:]))),
            "issues": found}
        issues = [{"code": "color_unspecified", "detail": "PNG color conversion used the decoder default."}]
        if counts["audio"] or any(t["codec_type"] == "audio" for t in info["streams"]):
            issues.append({"code": "audio_not_shown",
                           "detail": "The source contains audio; this sheet presents video frames only."})
        if any(rect != [0, 0, cell[0], cell[1]] for rect in rects):
            issues.append({"code": "frame_shape_varies",
                           "detail": "Frames of this stream differ in size, pixel aspect ratio or orientation; "
                                     "each tile keeps its own frame's display shape inside the cell."})
        issues.extend(lost)
        if counted is not None and counted > budget:
            unmet = [f"{counted} appearance segments found; {budget} tiles requested"]
        elif len(ids) == budget:
            unmet = []
        elif method == "binned_farthest":
            unmet = [f"{budget} tiles requested; {len(ids)} of the {budget} equal stretches of time hold a frame"]
        elif total < budget:
            unmet = [f"{budget} tiles requested; the stream has {total} frames"]
        elif method == "uniform_time":
            unmet = [f"{budget} tiles requested; the {budget} uniform instants fall on {len(ids)} "
                     f"distinct frames of {total}"]
        else:
            unmet = [f"{budget} tiles requested; {len(ids)} frames were selected of {total}"]
        sheets[sheet_id] = {
            "span": "whole", "image": f"{sheet_id}-image", "text": text, "role": "overview",
            "layout": layout,
            "tiles": [{"cell": c, "sample": s, "content_rect": rect, "source_rect": None}
                      for c, (s, rect) in enumerate(zip(ids, rects))],
            "selection": {"method": method, "parameters": chosen_by,
                          "process": select, "tile_budget": budget,
                          "status": "insufficient" if unmet else "satisfied", "unmet": unmet,
                          "coverage": [f"{sheet_id}-coverage"]},
            "render_process": render, "issues": issues}

    processes["index"]["parameters"]["streams"] = facts
    heard = {stream_id: log for stream_id, log in messages.items() if log}
    if heard:
        processes["index"]["parameters"]["decoder_messages"] = heard
    finish(["whole"])

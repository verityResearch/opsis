#!/usr/bin/env python3
"""Read a package without decoding media: inspect it, find a sample's still, describe a clip.

Standard library plus `jsonschema`. A manifest is used only after it passes the JSON, schema and
semantic levels, and a file is handed out only after its length and hash match. Every reply names
the package, the revision and the SHA-256 of the manifest it came from.
"""

from __future__ import annotations

from fractions import Fraction
import hashlib
from pathlib import Path

import check


class NotFound(ValueError):
    """The request names something the package does not hold. The package itself may be fine."""


def text(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def up(value: Fraction) -> int:
    """The smallest integer not below value."""
    return -(-value.numerator // value.denominator)


def load(package) -> tuple[dict, Path, dict]:
    """The manifest of a valid package, its directory, and the head every reply starts with."""
    path = Path(package)
    path = path / "manifest.json" if path.is_dir() else path
    check.require(path.name == "manifest.json", "manifest_name", str(path))
    if path.stat().st_size > check.MAX_MANIFEST_BYTES:
        raise check.Unsupported("manifest_bytes", f"limit {check.MAX_MANIFEST_BYTES}")
    raw = path.read_bytes()  # read once: the digest below is of the bytes that were validated
    manifest = check.strict_loads(raw, str(path))
    check.within_limits(manifest)
    check.validate_schema(manifest)
    check.validate_semantics(manifest)
    head = {"package": manifest["id"], "revision": manifest["revision"],
            "manifest_sha256": hashlib.sha256(raw).hexdigest()}
    return manifest, path.parent.resolve(), head


def where(asset: dict) -> dict:
    """An asset's location as a reader can use it: a path inside the package, or why there is none."""
    location = asset["location"]
    if "path" in location:
        return {"path": location["path"]}
    if "uri" in location:
        return {"unavailable": "linked source; this reader fetches nothing", "uri": location["uri"]}
    return {"unavailable": location["unavailable"]}


def inspect(package) -> dict:
    """What the package holds: streams, spans, sheets with their selection status and issues."""
    manifest, _, head = load(package)
    sheets = {}
    for sheet_id, sheet in manifest.get("sheets", {}).items():
        selection = sheet["selection"]
        sheets[sheet_id] = {
            "span": sheet["span"], "role": sheet["role"],
            "image": manifest["assets"][sheet["image"]]["location"]["path"],
            "text": manifest["assets"][sheet["text"]]["location"]["path"],
            "tiles": [tile["sample"] for tile in sheet["tiles"]],
            "selection": {key: selection[key] for key in ("method", "status", "unmet", "tile_budget")},
            "issues": [issue["code"] for issue in sheet["issues"]]
            + [issue["code"] for name in selection["coverage"] for issue in manifest["coverage"][name]["issues"]]}
    return {
        **head,
        "source_mode": manifest["source_mode"],
        "streams": {stream_id: {key: stream[key] for key in ("kind", "codec", "dimensions", "sample_rate", "channels")
                                if key in stream} for stream_id, stream in manifest["streams"].items()},
        "entrypoints": manifest.get("entrypoints", []),
        "spans": {span_id: {"kind": span["kind"], "start": text(check.rational(span["start"])),
                            "end": text(check.rational(span["end"])), "streams": span["streams"],
                            **({"label": span["label"]} if "label" in span else {})}
                  for span_id, span in manifest.get("spans", {}).items()},
        "sheets": sheets,
        "samples": len(manifest.get("samples", {})),
        "annotations": len(manifest.get("annotations", {})),
        "unavailable_assets": sorted(asset_id for asset_id, asset in manifest["assets"].items()
                                     if "path" not in asset["location"]),
    }


def frame(package, sample_id: str) -> dict:
    """A sample's identity and, when the package holds one, the checked path of its still."""
    manifest, root, head = load(package)
    samples = manifest.get("samples", {})
    if sample_id not in samples:
        raise NotFound(f"no sample {sample_id!r} in this package")
    sample = samples[sample_id]
    reply = {**head, "sample": sample_id, "stream": sample["stream"], "native": sample["native"],
             "time": None if sample["time"] is None else text(check.rational(sample["time"])),
             "time_basis": sample["time_basis"], "issues": sample.get("issues", [])}
    asset_id = sample.get("image")
    if asset_id is None and sample["native"]["kind"] == "image":
        asset_id = manifest["streams"][sample["stream"]]["asset"]  # the sample is the stream's whole image
    if asset_id is None:
        return {**reply, "result": "unavailable",
                "reason": "the package holds no still for this sample, and this reader does not decode the source"}
    asset = manifest["assets"][asset_id]
    if "path" not in asset["location"]:
        return {**reply, "result": "unavailable", "reason": "the still's bytes are not in the package",
                "location": where(asset)}
    path = check.local_asset(root, asset_id, asset)
    return {**reply, "result": "available", "asset": asset_id, "path": str(path),
            "media_type": asset["media_type"], "dimensions": asset.get("dimensions"), "sha256": asset["sha256"]}


def clip(package, span_id: str, streams=None) -> dict:
    """Where a span lies in each of its streams: the asset and the native timestamp range.

    Nothing is cut. The boundaries are the ones asked for, mapped exactly; what a decoder or a
    stream copy would return around them is for whoever extracts the media to record.
    """
    manifest, _, head = load(package)
    spans = manifest.get("spans", {})
    if span_id not in spans:
        raise NotFound(f"no span {span_id!r} in this package")
    span = spans[span_id]
    start, end = check.interval(span)
    wanted = span["streams"] if not streams else list(streams)
    for stream_id in wanted:
        if stream_id not in span["streams"]:
            raise NotFound(f"span {span_id!r} does not cover a stream {stream_id!r}")
    out = {}
    for stream_id in wanted:
        stream = manifest["streams"][stream_id]
        asset = manifest["assets"][stream["asset"]]
        entry = {"asset": stream["asset"], "location": where(asset), "sha256": asset["sha256"],
                 "locator": stream["locator"], "ranges": []}
        if stream["time_base"] is None:
            entry["unmapped"] = "the stream has no time base"
        else:
            base = check.rational(stream["time_base"])
            entry["time_base"] = text(base)
            for map_id, mapping in manifest.get("time_maps", {}).items():
                if mapping["stream"] != stream_id:
                    continue
                scale = check.rational(mapping["rate"]) * base
                offset = check.rational(mapping["offset"])
                first, stop = up((start - offset) / scale), up((end - offset) / scale)
                if mapping["start_pts"] is not None:
                    first = max(first, int(mapping["start_pts"]))
                if mapping["end_pts"] is not None:
                    stop = min(stop, int(mapping["end_pts"]))
                if first < stop:  # timestamps p with first <= p < stop lie inside the span
                    entry["ranges"].append({"time_map": map_id, "epoch": mapping["epoch"],
                                            "first_pts": str(first), "end_pts": str(stop)})
            if not entry["ranges"]:
                entry["unmapped"] = "no time map of this stream reaches the span"
        out[stream_id] = entry
    return {**head, "span": span_id, "kind": span["kind"],
            "requested": {"start": text(start), "end": text(end)},
            "actual": None, "streams": out}

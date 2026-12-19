#!/usr/bin/env python3
"""Change one value of a manifest at a time and see that the checker and the reader answer, never crash.

A slow check, not part of `unittest discover`. An answer is a pass, a refusal with a code, or
`unsupported`; a crash is any other exception. Exit status 1 when a crash was seen.

    python3 -B tests/slow_mutations.py              manifests: schema and semantic levels
    python3 -B tests/slow_mutations.py --packages   also integrity, text and the reader, on copies
    python3 -B tests/slow_mutations.py --media      also the two media levels, on encoder output
    python3 -B tests/slow_mutations.py --all ...    every identifier in every string field (much slower)
"""

from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import traceback

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import check
import read

ROOT = Path(__file__).resolve().parents[1]
VALUES = [None, True, False, 0, 1, -1, 2, 3, 2147483647, 1.5, "", "0", "1", "-1", "x", "00", "1/2",
          [], {}, [0, 0, 1, 1], {"n": "0", "d": "1"}, {"n": "1", "d": "1"}, {"n": "-1", "d": "3"},
          {"start": {"n": "0", "d": "1"}, "end": {"n": "1", "d": "2"}}]
MEDIA_LIMIT = 800  # mutants taken to the media levels; each one decodes the source


def paths(value, prefix=()):
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for key, item in items:
        yield (*prefix, key)
        yield from paths(item, (*prefix, key))


def strings(value, found):
    if isinstance(value, str):
        found.add(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            found.add(key)
            strings(item, found)
    elif isinstance(value, list):
        for item in value:
            strings(item, found)


def mutants(manifest, every):
    """(path, operation) for each single change: delete the value, or set it to one of a pool."""
    names = set()
    strings(manifest, names)
    names = sorted(name for name in names if len(name) < 40)
    if not every:
        names = names[::max(1, len(names) // 8)]
    for path in paths(manifest):
        target = manifest
        for key in path[:-1]:
            target = target[key]
        old = target[path[-1]]
        yield path, ("delete",)
        pool = list(VALUES)
        if isinstance(old, str):
            pool += names
        if isinstance(old, list) and old:
            pool += [old + old[:1], old[::-1], old[:1]]
        if isinstance(old, int) and not isinstance(old, bool):
            pool += [old + 1, old - 1, old * 2]
        for value in pool:
            if value != old or type(value) is not type(old):
                yield path, ("set", value)


def changed(manifest, path, operation):
    out = copy.deepcopy(manifest)
    target = out
    for key in path[:-1]:
        target = target[key]
    if operation[0] == "delete":
        del target[path[-1]]
    else:
        target[path[-1]] = copy.deepcopy(operation[1])
    return out


def refresh_text(manifest, folder):
    """Rewrite each sheet's text and its recorded identity, so that a mutant reaches the later levels."""
    for sheet_id, sheet in manifest.get("sheets", {}).items():
        data = check.sheet_text(manifest, sheet_id).encode("utf-8")
        asset = manifest["assets"][sheet["text"]]
        if "path" in asset["location"]:
            try:
                (folder / asset["location"]["path"]).write_bytes(data)
            except OSError:
                continue  # the change moved the text to a place that does not exist; the checker will say so
            asset.update(bytes=str(len(data)), sha256=hashlib.sha256(data).hexdigest())


def main(argv) -> int:
    every, packages, with_media = "--all" in argv, "--packages" in argv or "--media" in argv, "--media" in argv
    outcomes, crashes, first, taken = Counter(), Counter(), {}, 0

    def crash(where, name, path, operation, error):
        last = traceback.extract_tb(error.__traceback__)[-1]
        key = (where, type(error).__name__, Path(last.filename).name, last.lineno)
        crashes[key] += 1
        first.setdefault(key, f"{name} {'/'.join(map(str, path))} {operation}: {error}")

    with tempfile.TemporaryDirectory() as scratch:
        scratch = Path(scratch)
        sources = {name: ROOT / "examples" / name for name in ("summary", "minimal", "linked")}
        if with_media:
            import clips
            from encode import encode
            video = clips.make(scratch / "clip.mp4", *clips.pattern(), *clips.tone(), *clips.X264)
            sources = {how: encode(video, scratch / f"{how}.roamv", tile_width=64, select=how)
                       for how in ("uniform", "change", "segments")}
        for name, folder in sources.items():
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            for path, operation in mutants(manifest, every):
                mutant = changed(manifest, path, operation)
                try:
                    check.within_limits(mutant)
                    check.validate_schema(mutant)
                    check.validate_semantics(mutant)
                except check.InvalidManifest as refused:
                    outcomes["refused: " + ("schema" if refused.code == "schema" else "semantics or limits")] += 1
                    continue
                except Exception as error:  # noqa: BLE001 - finding these is the purpose
                    crash("validate", name, path, operation, error)
                    continue
                if not packages:
                    outcomes["accepted"] += 1
                    continue
                if with_media:
                    huge = operation[0] == "set" and isinstance(operation[1], int) and abs(operation[1]) > 100000
                    if huge or taken >= MEDIA_LIMIT:
                        outcomes["accepted, not taken to the media levels"] += 1
                        continue
                    taken += 1
                work = scratch / "work"
                if work.exists():
                    shutil.rmtree(work)
                shutil.copytree(folder, work)
                try:
                    refresh_text(mutant, work)
                    (work / "manifest.json").write_text(json.dumps(mutant), encoding="utf-8")
                    report = check.check_package(work, media_checks=with_media)
                    level, result = [item for item in report["levels"].items() if item[1] != "not_checked"][-1]
                    outcomes[f"{level}: {result}"] += 1
                except Exception as error:  # noqa: BLE001
                    crash("check", name, path, operation, error)
                    continue
                try:
                    read.inspect(work)
                    for span_id in mutant.get("spans", {}):
                        read.clip(work, span_id)
                    for sample_id in mutant.get("samples", {}):
                        try:
                            read.frame(work, sample_id)
                        except (check.InvalidManifest, OSError):
                            pass  # a still that fails its identity check is refused; that is an answer
                except Exception as error:  # noqa: BLE001
                    crash("read", name, path, operation, error)

    total = sum(outcomes.values()) + sum(crashes.values())
    print(f"{total} mutants")
    for label, count in sorted(outcomes.items()):
        print(f"  {count:7}  {label}")
    print(f"{len(crashes)} kinds of crash")
    for key, count in crashes.most_common():
        print(f"  {count:7}  {key}: first seen with {first[key]}")
    return 1 if crashes else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

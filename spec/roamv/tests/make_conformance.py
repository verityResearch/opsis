#!/usr/bin/env python3
"""Write the files under conformance/ from the case tables in cases.py.

    python3 -B tests/make_conformance.py            rewrite conformance/
    python3 -B tests/make_conformance.py --check    exit 1 if the files on disk differ

Run it after changing cases.py, an example manifest, or the text projection.
"""

from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import cases
from check import sheet_text, strict_loads

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "conformance"
KEEP = {"README.md"}


def example(name) -> dict:
    return json.loads((ROOT / "examples" / name / "manifest.json").read_text(encoding="utf-8"))


def dump(value) -> bytes:
    return (json.dumps(value, indent=1) + "\n").encode("ascii")


def build() -> dict:
    """Relative path -> bytes for every generated file."""
    files, index, counts, valid = {}, [], {}, {}

    def numbered(folder, code):
        counts[folder, code] = counts.get((folder, code), 0) + 1
        return f"{folder}/{code}.{counts[folder, code]}.json"

    def invalid(code, data, about):
        level = "schema" if code == "schema" else "semantics"
        path = numbered(f"invalid/{level}", code)
        files[path] = data
        index.append({"file": path, "level": level, "result": "fail", "code": code, "about": about})

    # New cases go at the end of their table: a file keeps the number it was published with.
    for name, base, edit in cases.VALID:
        manifest = example(base)
        if edit:
            edit(manifest)
        data = cases.unquoted(dump(manifest)) if name in cases.RAW else dump(manifest)
        valid[name] = strict_loads(data)  # what a reader of the published file holds
        files[f"valid/{name}.json"] = data
        index.append({"file": f"valid/{name}.json", "result": "pass"})
    for name, raw, code in cases.JSON:
        path = numbered("invalid/json", code)
        files[path] = raw
        index.append({"file": path, "level": "json", "result": "fail", "code": code})
    for keys, value, code in cases.FIELD:
        manifest = example("summary")
        cases.set_field(manifest, keys, deepcopy(value))
        invalid(code, dump(manifest), "/".join(map(str, keys)) + " = " + json.dumps(value))
    for code, edit in cases.edits():
        manifest = example("summary")
        edit(manifest)
        invalid(code, dump(manifest), edit.__name__.replace("_", " "))
    for keys, text, code in cases.LITERAL:
        manifest = example("summary")
        cases.set_field(manifest, keys, f"__{text}__")
        invalid(code, cases.unquoted(dump(manifest)), "/".join(map(str, keys)) + " = " + text)
    for raw, what in cases.FILES:
        invalid("schema", raw, f"the file holds {what}, not an object")
    for edit in cases.UNSUPPORTED:
        manifest = example("summary")
        edit(manifest)
        path = numbered("unsupported/semantics", "unsupported_extension")
        files[path] = dump(manifest)
        index.append({"file": path, "level": "semantics", "result": "unsupported",
                      "code": "unsupported_extension", "about": edit.__name__.replace("_", " ")})
    for name in cases.TEXT:
        for sheet_id in valid[name].get("sheets", {}):
            files[f"text/{name}.{sheet_id}.txt"] = sheet_text(valid[name], sheet_id).encode("utf-8")
    files["cases.json"] = dump(index)
    return files


def on_disk() -> dict:
    return {path.relative_to(TARGET).as_posix(): path.read_bytes() for path in sorted(TARGET.rglob("*"))
            if path.is_file() and path.name not in KEEP}


def main() -> int:
    files = build()
    if sys.argv[1:] == ["--check"]:
        return 0 if files == on_disk() else 1
    for child in TARGET.iterdir() if TARGET.exists() else ():
        if child.name not in KEEP:
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    for path, data in files.items():
        (TARGET / path).parent.mkdir(parents=True, exist_ok=True)
        (TARGET / path).write_bytes(data)
    print(f"wrote {len(files)} files under {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

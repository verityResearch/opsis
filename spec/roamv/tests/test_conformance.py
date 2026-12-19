"""The files under conformance/ say what they claim, and match the case tables they come from."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from check import (InvalidManifest, Unsupported, sheet_text, strict_load, validate_schema,
                   validate_semantics)
import make_conformance

FOLDER = make_conformance.TARGET


class Conformance(unittest.TestCase):
    def test_files_on_disk_are_what_the_tables_generate(self):
        built, stored = make_conformance.build(), make_conformance.on_disk()
        self.assertEqual(sorted(built), sorted(stored), "run tests/make_conformance.py")
        for path in built:
            self.assertEqual(built[path], stored[path], f"{path}: run tests/make_conformance.py")

    def test_every_case_gives_its_recorded_result(self):
        index = json.loads((FOLDER / "cases.json").read_text())
        self.assertGreater(len(index), 150)
        for case in index:
            with self.subTest(file=case["file"]):
                steps = {"json": lambda: strict_load(FOLDER / case["file"])}
                if case.get("level") != "json":
                    steps["schema"] = lambda: validate_schema(strict_load(FOLDER / case["file"]))
                    steps["semantics"] = lambda: validate_semantics(strict_load(FOLDER / case["file"]))
                for level, step in steps.items():
                    if level != case.get("level"):
                        step()  # every level before the named one passes; a valid case passes all three
                        continue
                    wanted = Unsupported if case["result"] == "unsupported" else InvalidManifest
                    with self.assertRaises(wanted) as raised:
                        step()
                    self.assertEqual(raised.exception.code, case["code"])
                    self.assertEqual(isinstance(raised.exception, Unsupported), case["result"] == "unsupported")
                    break

    def test_published_text_is_the_projection_of_its_manifest(self):
        texts = sorted(FOLDER.glob("text/*.txt"))
        self.assertGreaterEqual(len(texts), 5)
        for path in texts:
            name, sheet_id = path.name[:-4].rsplit(".", 1)
            manifest = strict_load(FOLDER / "valid" / f"{name}.json")
            self.assertEqual(sheet_text(manifest, sheet_id).encode("utf-8"), path.read_bytes(), path.name)
        self.assertEqual((FOLDER / "text" / "integers-written-as-decimals.overview.txt").read_bytes(),
                         (FOLDER / "text" / "summary.overview.txt").read_bytes())
        awkward = (FOLDER / "text" / "awkward-text.overview.txt").read_text(encoding="utf-8")
        self.assertIn('\\"text\\", a back\\\\slash and\\na newline.', awkward)
        self.assertIn("tab\\there, bell\\u0007, delete\x7f, caf\u00e9, line\u2028separator, \U0001f3ac", awkward)


    @unittest.skipUnless(shutil.which("node"), "Node.js not installed")
    def test_the_second_reader_agrees_on_every_file(self):
        """An implementation written from FORMAT.md and the schema, without sight of check.py."""
        runner = make_conformance.ROOT / "second-reader" / "run-conformance.mjs"
        done = subprocess.run(["node", str(runner)], capture_output=True, text=True, timeout=600)
        self.assertEqual(done.returncode, 0, done.stdout[-3000:] + done.stderr[-1000:])
        self.assertRegex(done.stdout, r"cases: (\d+) of \1 agree")


if __name__ == "__main__":
    unittest.main()

"""End-to-end encoder tests on small synthetic videos. Needs FFmpeg."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import media
import roamv
import selection
from check import check_package, exit_code, sheet_text
from encode import encode

LEVELS = ("json", "schema", "semantics", "integrity", "text", "source_resolution",
          "derivative_reproduction")


def synthesize(path, rate=8, duration=2, audio=True, extra=()):
    args = ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
            f"testsrc2=size=96x54:rate={rate}:duration={duration}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={duration}"]
    subprocess.run([*args, *extra, str(path)], check=True, timeout=60)
    return path


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg not installed")
class Encoder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temporary.name)
        cls.video = synthesize(cls.root / "clip.mp4")
        cls.package = encode(cls.video, cls.root / "clip.roamv", tile_width=64)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(self.scratch.cleanup)
        self.copy = Path(self.scratch.name) / "p"
        shutil.copytree(self.package, self.copy)
        self.manifest = json.loads((self.copy / "manifest.json").read_text())

    def assert_all_pass(self, package, derived=True):
        report = check_package(package, media_checks=True)
        self.assertEqual(report["errors"], [])
        for level in LEVELS[:-1]:
            self.assertEqual(report["levels"][level], "pass", level)
        self.assertEqual(report["levels"]["derivative_reproduction"], "pass" if derived else "not_checked")

    def save(self):
        (self.copy / "manifest.json").write_text(json.dumps(self.manifest))

    def replace(self, asset_id, data):
        """Tamper with an asset and repair its identity, so only deeper checks can notice."""
        asset = self.manifest["assets"][asset_id]
        (self.copy / asset["location"]["path"]).write_bytes(data)
        asset.update(bytes=str(len(data)), sha256=hashlib.sha256(data).hexdigest())

    def assert_fails(self, level):
        self.save()
        report = check_package(self.copy, media_checks=True)
        self.assertEqual(report["levels"][level], "fail", report)
        self.assertEqual(exit_code(report), 1)

    def test_output_passes_every_level(self):
        self.assert_all_pass(self.package)
        self.assertEqual((self.package / "media/source.mp4").read_bytes(), self.video.read_bytes())
        sheet = self.manifest["sheets"]["overview"]
        self.assertEqual([t["sample"] for t in sheet["tiles"]],
                         ["video-f0", "video-f5", "video-f10", "video-f15"])
        self.assertEqual(self.manifest["spans"]["whole"]["streams"], ["video", "audio"])
        self.assertEqual(sheet["selection"]["status"], "satisfied")

    def test_variants(self):
        cases = {
            "silent.mkv": dict(audio=False),
            "ntsc.mp4": dict(rate="30000/1001"),
            "vfr.mkv": dict(audio=False, extra=("-vf", "select='not(mod(n,3))+lt(n,4)'", "-fps_mode", "vfr")),
            "anamorphic.mp4": dict(extra=("-vf", "setsar=2")),
            "offset.ts": dict(),
        }
        for name, options in cases.items():
            with self.subTest(name=name):
                video = synthesize(self.root / name, **options)
                self.assert_all_pass(encode(video, self.root / f"{name}.roamv"))

    def test_single_frame_has_still_and_no_sheet(self):
        video = synthesize(self.root / "one.mp4", rate=1, duration=1, audio=False)
        package = encode(video, self.root / "one.roamv")
        manifest = json.loads((package / "manifest.json").read_text())
        self.assertEqual((manifest["sheets"], len(manifest["samples"])), ({}, 1))
        self.assert_all_pass(package)

    def test_too_few_frames_is_declared_insufficient(self):
        video = synthesize(self.root / "two.mp4", rate=2, duration=1, audio=False)
        package = encode(video, self.root / "two.roamv")
        manifest = json.loads((package / "manifest.json").read_text())
        self.assertEqual(manifest["sheets"]["overview"]["selection"]["status"], "insufficient")
        self.assert_all_pass(package)

    def test_changed_source_bytes_fail_integrity(self):
        path = self.copy / "media/source.mp4"
        path.write_bytes(path.read_bytes() + b"x")
        self.assert_fails("integrity")

    def test_missing_file_fails_integrity(self):
        (self.copy / "images/overview.png").unlink()
        self.assert_fails("integrity")

    def test_wrong_time_fails_semantics(self):
        self.manifest["samples"]["video-f5"]["time"] = {"n": "1", "d": "2"}
        self.assert_fails("semantics")

    def test_extra_field_fails_schema(self):
        self.manifest["unexpected"] = 1
        self.assert_fails("schema")

    def test_edited_text_fails_projection(self):
        text = (self.copy / "text/overview.txt").read_bytes().replace(b"not_run", b"all_samples")
        self.replace("overview-text", text)
        self.assert_fails("text")

    def test_unreadable_source_fails_resolution(self):
        self.replace("source", b"not a video")
        self.assert_fails("source_resolution")

    def test_false_pts_fails_resolution(self):
        # Keep records self-consistent so that only decoding can expose the lie.
        sample = self.manifest["samples"]["video-f0"]
        sample["native"]["pts"] = "1"
        base = self.manifest["streams"]["video"]["time_base"]
        sample["time"] = {"n": "1", "d": base["d"]}
        sample["time_basis"], sample["time_map"] = "provided", None
        coverage = self.manifest["coverage"]["overview-coverage"]
        # Refresh the dependent gap and text; every earlier level must still pass.
        from fractions import Fraction
        span = self.manifest["spans"]["whole"]
        points = [Fraction(int(v["n"]), int(v["d"])) for v in
                  [span["start"], *(self.manifest["samples"][s]["time"] for s in coverage["selected_samples"]),
                   span["end"]]]
        gap = max(b - a for a, b in zip(points, points[1:]))
        coverage["max_selected_gap"] = {"n": str(gap.numerator), "d": str(gap.denominator)}
        self.replace("overview-text", sheet_text(self.manifest, "overview").encode())
        self.assert_fails("source_resolution")

    def test_substituted_preview_or_sheet_fails_reproduction(self):
        for asset_id, size in (("video-f5-image", (96, 54)), ("overview-image", (130, 74))):
            with self.subTest(asset=asset_id):
                original = self.manifest["assets"][asset_id]["dimensions"]
                self.assertEqual((original["width"], original["height"]), size)
                saved = dict(self.manifest["assets"][asset_id])
                data = (self.copy / saved["location"]["path"]).read_bytes()
                self.replace(asset_id, media.png(*size, bytes(size[0] * size[1] * 3)))
                self.assert_fails("derivative_reproduction")
                self.replace(asset_id, data)

    def test_deleted_fields_never_crash_the_checker(self):
        def paths(value, prefix=()):
            items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
            for key, item in items:
                yield (*prefix, key)
                yield from paths(item, (*prefix, key))

        original = json.dumps(self.manifest)
        for path in paths(self.manifest):
            self.manifest = json.loads(original)
            target = self.manifest
            for key in path[:-1]:
                target = target[key]
            del target[path[-1]]
            self.save()
            check_package(self.copy)

    def test_playlist_source_is_refused(self):
        playlist = self.root / "list.mp4"
        playlist.write_text(f"ffconcat version 1.0\nfile '{self.video}'\n")
        with self.assertRaises(media.MediaError):
            encode(playlist, self.root / "list.roamv")
        self.assertFalse((self.root / "list.roamv").exists())

    def test_change_selection_finds_a_brief_event_uniform_misses(self):
        video = self.root / "flash.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                        "color=black:size=96x54:rate=10:duration=4", "-vf",
                        "drawbox=x=20:y=10:w=30:h=30:color=white:t=fill:enable='between(n,6,7)'",
                        str(video)], check=True, timeout=60)
        ordinals = {}
        for how in ("uniform", "change"):
            package = encode(video, self.root / f"flash-{how}.roamv", select=how)
            self.assert_all_pass(package)
            manifest = json.loads((package / "manifest.json").read_text())
            ordinals[how] = [int(manifest["samples"][t["sample"]]["native"]["ordinal"])
                             for t in manifest["sheets"]["overview"]["tiles"]]
        self.assertFalse({6, 7} & set(ordinals["uniform"]))
        self.assertIn(6, ordinals["change"])
        self.assertEqual(len(ordinals["change"]), 4)
        again = encode(video, self.root / "flash-again.roamv", select="change")
        self.assertEqual((again / "manifest.json").read_bytes(),
                         (self.root / "flash-change.roamv/manifest.json").read_bytes()
                         .replace(b'"flash-change', b'"flash-again'))

    def test_change_selection_sees_color_at_equal_brightness(self):
        video = self.root / "isoluminant.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                        "color=0x5a5a60:size=96x54:rate=10:duration=4", "-vf",
                        "drawbox=x=20:y=10:w=30:h=30:color=0xdc2828:t=fill:enable='between(n,6,7)'",
                        str(video)], check=True, timeout=60)
        package = encode(video, self.root / "isoluminant.roamv", select="change")
        manifest = json.loads((package / "manifest.json").read_text())
        self.assertTrue({"video-f6", "video-f7"} & set(manifest["samples"]), "the 2-frame event")

    def test_selection_is_pure_and_fills_the_budget(self):
        flat, lit = bytes(6912), bytes([255]) * 6912
        self.assertEqual(selection.farthest([flat] * 9, 4), [0, 2, 4, 8])
        self.assertEqual(selection.farthest([flat, flat, lit, flat, flat], 3), [0, 2, 4])
        self.assertEqual(selection.farthest([flat, lit], 4), [0, 1])

    def test_false_selection_claim_fails_reproduction(self):
        sheet = self.manifest["sheets"]["overview"]
        sheet["selection"]["method"] = "farthest_frame"
        self.manifest["processes"][sheet["selection"]["process"]]["name"] = "roamv-encode farthest-frame"
        self.replace("overview-text", sheet_text(self.manifest, "overview").encode())
        self.assert_fails("derivative_reproduction")

    def test_command_line(self):
        output = self.root / "cli.roamv"
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(roamv.main(["encode", str(self.video), str(output)]), 0)
            self.assertEqual(roamv.main(["check", str(output), "--media"]), 0)
            self.assertEqual(roamv.main(["encode", str(self.video), str(output)]), 1)
            self.assertEqual(roamv.main(["encode", "/nonexistent", str(self.root / "no")]), 1)


if __name__ == "__main__":
    unittest.main()

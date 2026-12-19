"""The reader operations: inspect, frame and clip. No FFmpeg needed."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import cases
import check
from check import InvalidManifest
import read
import roamv

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "examples" / "summary"


def command(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        status = roamv.main(list(map(str, args)))
    return status, out.getvalue(), err.getvalue()


class Reader(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.package = Path(self.temporary.name) / "package"
        shutil.copytree(SUMMARY, self.package)

    def edit(self, change):
        path = self.package / "manifest.json"
        manifest = json.loads(path.read_text())
        change(manifest)
        path.write_text(json.dumps(manifest))
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def test_every_reply_names_the_manifest_it_came_from(self):
        digest = hashlib.sha256((SUMMARY / "manifest.json").read_bytes()).hexdigest()
        for reply in (read.inspect(SUMMARY), read.frame(SUMMARY, "first"), read.clip(SUMMARY, "whole"),
                      read.inspect(SUMMARY / "manifest.json")):
            self.assertEqual((reply["package"], reply["revision"], reply["manifest_sha256"]),
                             ("reference-summary", "r2", digest))

    def test_inspect_lists_what_the_package_holds(self):
        reply = read.inspect(SUMMARY)
        self.assertEqual(reply["streams"]["video"], {"kind": "video", "codec": "h264",
                                                      "dimensions": {"width": 160, "height": 90}})
        self.assertEqual(reply["spans"]["whole"]["start"], "0/1")
        self.assertEqual(reply["spans"]["whole"]["end"], "1/1")
        sheet = reply["sheets"]["overview"]
        self.assertEqual(sheet["tiles"], ["first", "last"])
        self.assertEqual(sheet["selection"], {"method": "explicit", "status": "satisfied", "unmet": [],
                                              "tile_budget": 2})
        self.assertEqual(sheet["issues"], ["color_unspecified", "audio_not_shown", "not_analyzed"])
        self.assertEqual((sheet["image"], sheet["text"]), ("images/overview.png", "text/overview.txt"))
        self.assertEqual((reply["samples"], reply["annotations"], reply["unavailable_assets"]), (3, 1, []))
        linked = read.inspect(ROOT / "examples" / "linked")
        self.assertEqual((linked["source_mode"], linked["unavailable_assets"], linked["sheets"]),
                         ("linked", ["source"], {}))

    def test_frame_hands_out_a_still_only_after_checking_it(self):
        reply = read.frame(self.package, "first")
        self.assertEqual(reply["result"], "available")
        self.assertEqual(reply["native"], {"kind": "frame", "epoch": "0", "ordinal": "0", "pts": "0"})
        self.assertEqual((reply["time"], reply["time_basis"], reply["dimensions"]),
                         ("0/1", "mapped", {"width": 160, "height": 90}))
        self.assertEqual(hashlib.sha256(Path(reply["path"]).read_bytes()).hexdigest(), reply["sha256"])
        self.assertEqual(read.frame(self.package, "last")["time"], "3/4")
        (self.package / "images" / "frame-1.png").write_bytes(b"something else")
        with self.assertRaises(InvalidManifest) as changed:
            read.frame(self.package, "first")
        self.assertEqual(changed.exception.code, "asset_size")
        self.assertEqual(read.frame(self.package, "last")["result"], "available", "other stills are unaffected")

    def test_frame_without_a_still_is_unavailable_not_invented(self):
        reply = read.frame(SUMMARY, "tone-window")
        self.assertEqual(reply["result"], "unavailable")
        self.assertNotIn("path", reply)
        self.assertEqual(reply["native"]["count"], "48000")
        with self.assertRaisesRegex(read.NotFound, "no sample 'absent'"):
            read.frame(SUMMARY, "absent")

    def test_clip_maps_a_span_to_exact_native_ranges(self):
        reply = read.clip(SUMMARY, "whole")
        self.assertEqual(reply["requested"], {"start": "0/1", "end": "1/1"})
        self.assertIsNone(reply["actual"], "nothing was cut, so no actual boundaries exist")
        video, audio = reply["streams"]["video"], reply["streams"]["audio"]
        self.assertEqual(video["ranges"], [{"time_map": "video-time", "epoch": "0",
                                            "first_pts": "0", "end_pts": "16384"}])
        self.assertEqual(audio["ranges"][0]["end_pts"], "48000")
        self.assertEqual((video["location"], video["time_base"]), ({"path": "media/source.mp4"}, "1/16384"))
        self.assertEqual(list(read.clip(SUMMARY, "whole", ["audio"])["streams"]), ["audio"])
        with self.assertRaisesRegex(read.NotFound, "no span 'absent'"):
            read.clip(SUMMARY, "absent")
        with self.assertRaisesRegex(read.NotFound, "does not cover a stream 'other'"):
            read.clip(SUMMARY, "whole", ["other"])

    def test_clip_boundaries_between_ticks_round_inward_and_half_open(self):
        def spans(manifest):
            for name, (a, b, c, d) in {"ticks": ("1", "4", "3", "4"), "between": ("1", "3", "2", "3")}.items():
                manifest["spans"][name] = {"kind": "event", "start": {"n": a, "d": b}, "end": {"n": c, "d": d},
                                           "streams": ["video"], "process": "describe"}
        self.edit(spans)
        on_ticks = read.clip(self.package, "ticks")["streams"]["video"]["ranges"][0]
        self.assertEqual((on_ticks["first_pts"], on_ticks["end_pts"]), ("4096", "12288"))
        between = read.clip(self.package, "between")["streams"]["video"]["ranges"][0]
        # 16384/3 = 5461.33 and 32768/3 = 10922.67: timestamps 5462 to 10922 lie inside [1/3, 2/3)
        self.assertEqual((between["first_pts"], between["end_pts"]), ("5462", "10923"))

    def test_clip_respects_the_time_map_and_its_domain(self):
        def shifted(manifest):  # the video clock runs at half speed from an offset, over part of the stream
            manifest["time_maps"]["video-time"].update(
                rate={"n": "1", "d": "2"}, offset={"n": "1", "d": "4"}, start_pts="0", end_pts="8192")
            del manifest["sheets"], manifest["coverage"]
            manifest["samples"]["first"]["time"] = {"n": "1", "d": "4"}
            del manifest["samples"]["last"]
        self.edit(shifted)
        video = read.clip(self.package, "whole")["streams"]["video"]
        # time = 1/4 + pts / 32768, so [0, 1) holds timestamps up to 24576; the map itself ends at 8192
        self.assertEqual(video["ranges"], [{"time_map": "video-time", "epoch": "0",
                                            "first_pts": "0", "end_pts": "8192"}])

        def unmapped(manifest):
            del manifest["time_maps"]["video-time"]
            manifest["samples"]["first"].update(time_basis="provided", time_map=None)
        self.edit(unmapped)
        video = read.clip(self.package, "whole")["streams"]["video"]
        self.assertEqual((video["ranges"], video["unmapped"]), ([], "no time map of this stream reaches the span"))

    def test_an_invalid_manifest_is_never_read(self):
        self.edit(lambda manifest: manifest["samples"]["first"].update(stream="absent"))
        for call in (lambda: read.inspect(self.package), lambda: read.frame(self.package, "first"),
                     lambda: read.clip(self.package, "whole")):
            with self.assertRaises(InvalidManifest) as refused:
                call()
            self.assertEqual(refused.exception.code, "dangling_reference")

    def test_an_image_sample_is_the_whole_image_asset_with_or_without_a_preview_reference(self):
        def still(manifest):
            cases.image_only(manifest)
            manifest["assets"]["still"]["location"] = {"path": "images/frame-1.png"}
        self.edit(still)
        with_reference = read.frame(self.package, "one")
        self.assertEqual((with_reference["result"], with_reference["asset"]), ("available", "still"))
        self.edit(lambda manifest: manifest["samples"]["one"].pop("image"))
        without = read.frame(self.package, "one")
        self.assertEqual({key: without[key] for key in ("result", "asset", "path", "sha256", "dimensions")},
                         {key: with_reference[key] for key in ("result", "asset", "path", "sha256", "dimensions")})
        (self.package / "images" / "frame-1.png").write_bytes(b"something else")
        with self.assertRaises(InvalidManifest):  # the same identity check as for a preview
            read.frame(self.package, "one")

    def test_the_digest_is_of_the_bytes_that_were_validated(self):
        path = self.package / "manifest.json"
        first = path.read_bytes()
        honest = check.validate_semantics

        def replaced_meanwhile(manifest, *args, **kwargs):  # another revision lands while this one is checked
            later = json.loads(first)
            later["revision"] = "r3"
            path.write_text(json.dumps(later))
            return honest(manifest, *args, **kwargs)

        with mock.patch.object(check, "validate_semantics", replaced_meanwhile):
            reply = read.inspect(self.package)
        self.assertEqual((reply["revision"], reply["manifest_sha256"]), ("r2", hashlib.sha256(first).hexdigest()))
        self.assertNotEqual(hashlib.sha256(path.read_bytes()).hexdigest(), reply["manifest_sha256"])

    def test_a_manifest_beyond_the_readers_size_is_unsupported_not_invalid(self):
        with mock.patch.object(check, "MAX_MANIFEST_BYTES", 100):
            for args in (("inspect",), ("frame", "first"), ("clip", "whole")):
                status, out, err = command(args[0], self.package, *args[1:])
                self.assertEqual((status, out), (2, ""), args)
                self.assertTrue(err.startswith("unsupported: manifest_bytes"), err)
            self.assertEqual(check.exit_code(check.check_package(self.package)), 2)

    def test_command_line(self):
        status, out, _ = command("inspect", SUMMARY)
        self.assertEqual((status, json.loads(out)["package"]), (0, "reference-summary"))
        status, out, _ = command("frame", SUMMARY, "first")
        self.assertEqual((status, json.loads(out)["result"]), (0, "available"))
        status, out, _ = command("frame", SUMMARY, "tone-window")
        self.assertEqual((status, json.loads(out)["result"]), (2, "unavailable"))
        status, out, _ = command("clip", SUMMARY, "whole", "--stream", "video")
        self.assertEqual((status, list(json.loads(out)["streams"])), (0, ["video"]))
        status, out, err = command("frame", SUMMARY, "absent")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("no sample 'absent'", err)
        self.edit(lambda manifest: manifest.update(
            extensions={"org.example.test.v1": {}}, required_extensions=["org.example.test.v1"]))
        status, _, err = command("inspect", self.package)
        self.assertEqual(status, 2)
        self.assertTrue(err.startswith("unsupported: unsupported_extension"), err)

    def test_command_line_output_is_ascii(self):
        self.edit(lambda manifest: manifest["spans"]["whole"].update(label="caf\u00e9 \u202e hidden"))
        status, out, _ = command("inspect", self.package)
        self.assertEqual(status, 0)
        self.assertTrue(out.isascii())
        self.assertIn("\\u202e", out)
        self.assertEqual(json.loads(out)["spans"]["whole"]["label"], "caf\u00e9 \u202e hidden")


if __name__ == "__main__":
    unittest.main()

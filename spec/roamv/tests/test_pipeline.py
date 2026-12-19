"""Does each stored preview show the frame its record names, and does that hold on other code paths?

Ground truth never comes from the encoder: it is a plain sequential decode of every frame, or a
separate decode of the files a clip was joined from. Needs FFmpeg.
"""

import hashlib
import json
from pathlib import Path
import platform
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import clips
import media
import selection
from check import check_package, exit_code, sheet_text
from encode import encode

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
MEDIA_LEVELS = ("source_resolution", "derivative_reproduction")


def load(package):
    return json.loads((Path(package) / "manifest.json").read_text())


def preview(package, manifest, sample):
    asset = manifest["assets"][sample["image"]]
    size = (asset["dimensions"]["width"], asset["dimensions"]["height"])
    return media.png_rgb(Path(package) / asset["location"]["path"], size), size


@unittest.skipUnless(clips.HAVE, "FFmpeg not installed")
class Workspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temporary.name)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def clip(self, name, *args):
        try:
            return clips.make(self.root / name, *args)
        except clips.Unavailable as reason:
            self.skipTest(f"{name}: {reason}")

    def assert_verified(self, package):
        report = check_package(package, media_checks=True)
        self.assertEqual(report["errors"], [], package)
        self.assertEqual([report["levels"][k] for k in MEDIA_LEVELS], ["pass", "pass"], package)


class FrameIdentity(Workspace):
    def assert_previews_are(self, video, frames, select="uniform", tiles=6):
        self.assertEqual(len(set(frames)), len(frames), "the clip must not repeat a frame")
        package = encode(video, self.root / f"{video.name}-{select}.roamv", tiles=tiles, select=select)
        manifest = load(package)
        self.assertGreaterEqual(len(manifest["samples"]), 2)
        for sample_id, sample in manifest["samples"].items():
            shown, _ = preview(package, manifest, sample)
            self.assertEqual(shown, frames[int(sample["native"]["ordinal"])], f"{video.name} {sample_id}")
        self.assert_verified(package)
        return manifest

    def test_containers_frame_orders_and_cuts(self):
        base = self.clip("numbered.mp4", *clips.numbered(), *clips.X264, "-bf", "3", "-g", "20")
        whole = (self.root / "numbered.ts")
        clips.make(whole, *clips.numbered(), *clips.X264, "-bf", "3", "-g", "20", "-f", "mpegts")
        raw = whole.read_bytes()
        (self.root / "midgop.ts").write_bytes(raw[(len(raw) * 45 // 100 // 188) * 188:])
        cases = {
            "numbered.mp4": base,
            "numbered.mkv": self.clip("numbered.mkv", *clips.numbered(), *clips.X264, "-bf", "3", "-g", "20"),
            "numbered.ts": whole,
            "midgop.ts": self.root / "midgop.ts",
            "editlist.mp4": self.clip("editlist.mp4", "-ss", "1.25", "-i", base, "-c", "copy"),
            "vfr.mkv": self.clip("vfr.mkv", *clips.numbered(), "-vf", "select='not(mod(n,7))+lt(n,9)+gt(n,33)'",
                                 "-fps_mode", "vfr", *clips.X264),
            "repeated-pts.mkv": self.clip("repeated-pts.mkv", *clips.numbered(rate=30, frames=40),
                                          "-vf", "setpts=floor(N/2)*2/(30*TB)", "-fps_mode", "passthrough",
                                          "-c:v", "ffv1"),
        }
        for name, video in cases.items():
            for select in ("uniform", "change"):
                with self.subTest(clip=name, select=select):
                    self.assert_previews_are(video, clips.split(clips.sequential(video), (96, 54)), select)

    def test_other_decoders(self):
        for name, codec in (("numbered.webm", ("-c:v", "libvpx-vp9", "-b:v", "200k")),
                            ("mpeg2.mkv", ("-c:v", "mpeg2video", "-q:v", "3")),
                            ("numbered.avi", ("-c:v", "mpeg4", "-q:v", "3"))):
            with self.subTest(clip=name):
                try:  # MPEG-2 has no frame rate below 23.976; in Matroska every frame keeps a timestamp
                    video = clips.make(self.root / name, *clips.numbered(rate=25), *codec)
                except clips.Unavailable:
                    continue
                self.assert_previews_are(video, clips.split(clips.sequential(video), (96, 54)))

    def test_frame_size_changes_mid_stream(self):
        """The first encoder stored other frames here; see FirstPipeline for the package it wrote."""
        first = self.clip("a.ts", *clips.numbered("96x54", 10, 20, 10), *clips.X264, "-bf", "0", "-g", "10",
                          "-f", "mpegts")
        second = self.clip("b.ts", *clips.numbered("48x28", 10, 125, 10), *clips.X264, "-bf", "0", "-g", "10",
                           "-output_ts_offset", "1", "-f", "mpegts")
        joined = self.root / "size-change.ts"
        joined.write_bytes(first.read_bytes() + second.read_bytes())
        frames = clips.split(clips.sequential(first), (96, 54)) + clips.split(clips.sequential(second), (48, 28))
        for select, tiles in (("uniform", 4), ("uniform", 8), ("change", 8)):
            with self.subTest(select=select, tiles=tiles):
                package = encode(joined, self.root / f"size-{select}-{tiles}.roamv", tiles=tiles, select=select)
                manifest = load(package)
                sizes = set()
                for sample in manifest["samples"].values():
                    shown, size = preview(package, manifest, sample)
                    ordinal = int(sample["native"]["ordinal"])
                    self.assertEqual(shown, frames[ordinal], ordinal)
                    self.assertEqual(size, (96, 54) if ordinal < 10 else (48, 28))
                    self.assertEqual("issues" in sample, ordinal >= 10)
                    sizes.add(size)
                self.assertEqual(len(sizes), 2)
                sheet = manifest["sheets"]["overview"]
                self.assertIn("frame_shape_varies", [issue["code"] for issue in sheet["issues"]])
                self.assertIn([24, 13, 48, 28], [tile["content_rect"] for tile in sheet["tiles"]])
                facts = manifest["processes"]["index"]["parameters"]["streams"]["video"]
                self.assertEqual([(run["from_ordinal"], run["width"]) for run in facts["frame_shapes"]],
                                 [("0", 96), ("10", 48)])
                self.assert_verified(package)

    def test_display_matrix_is_applied_as_ffmpeg_applies_it(self):
        """Two references on a 4:4:4 source, where moving pixels and converting commute: FFmpeg's own
        autorotation, and explicit FFmpeg filters for the matrix that was asked for."""
        plain = self.clip("plain444.mp4", *clips.pattern(rate=5, duration=1), "-c:v", "libx264",
                          "-pix_fmt", "yuv444p")
        cases = {  # options that write the matrix, the filters that do the same to RGB, and the upright size
            "turn90": (("-display_rotation", "90"), ",transpose=cclock", (54, 96)),
            "turn180": (("-display_rotation", "180"), ",hflip,vflip", (96, 54)),
            "turn270": (("-display_rotation", "270"), ",transpose=clock", (54, 96)),
            "mirror": (("-display_hflip",), ",hflip", (96, 54)),
            "upside": (("-display_vflip",), ",vflip", (96, 54)),
            "turn90mirror": (("-display_rotation", "90", "-display_hflip"), ",transpose=clock_flip", (54, 96)),
            "turn90upside": (("-display_rotation", "90", "-display_vflip"), ",transpose=cclock_flip", (54, 96)),
        }
        made = 0
        for name, (options, filters, size) in cases.items():
            with self.subTest(matrix=name):
                try:
                    video = clips.make(self.root / f"{name}.mp4", *options, "-i", plain, "-c", "copy")
                except clips.Unavailable:  # before FFmpeg 6.0 a quarter turn was written from a metadata tag
                    if not name[4:].isdigit():
                        continue
                    video = clips.make(self.root / f"{name}.mp4", "-i", plain, "-c", "copy",
                                       "-metadata:s:v:0", f"rotate={name[4:]}")
                    filters = None
                if media.orientation(media.probe(video)["streams"][0])[0] == media.IDENTITY:
                    continue  # this FFmpeg wrote no display matrix
                made += 1
                frames = clips.split(clips.sequential(video, autorotate=True), size)
                if filters:
                    self.assertEqual(frames, clips.split(clips.sequential(video, filters), size))
                package = encode(video, self.root / f"{name}.roamv")
                manifest = load(package)
                for sample in manifest["samples"].values():
                    shown, shape = preview(package, manifest, sample)
                    self.assertEqual(shape, size)
                    self.assertEqual(shown, frames[int(sample["native"]["ordinal"])])
                facts = manifest["processes"]["index"]["parameters"]["streams"]["video"]
                self.assertTrue(facts["display_matrix_applied"])
                self.assertNotEqual(facts["display_matrix"], [[1, 0], [0, 1]])
                self.assertEqual(manifest["streams"]["video"]["dimensions"], {"width": 96, "height": 54})
                self.assert_verified(package)
        if not made:
            self.skipTest("this FFmpeg cannot write a display matrix")

    def test_orient_moves_pixels_without_changing_them(self):
        pixels = bytes(range(2 * 3 * 3))  # 2 wide, 3 high
        for transform in ((1, 0, 0, 1), (-1, 0, 0, -1), (-1, 0, 0, 1), (1, 0, 0, -1),
                          (0, 1, -1, 0), (0, -1, 1, 0), (0, 1, 1, 0), (0, -1, -1, 0)):
            turned, size = media.orient(pixels, (2, 3), transform)
            self.assertEqual(sorted(turned[n:n + 3] for n in range(0, 18, 3)),
                             sorted(pixels[n:n + 3] for n in range(0, 18, 3)))
            self.assertEqual(size, (2, 3) if transform[0] else (3, 2))
        quarter, _ = media.orient(pixels, (2, 3), (0, -1, 1, 0))  # point (p, q) goes to (q, -p)
        self.assertEqual(quarter[:3], pixels[3:6])  # the top-right pixel ends at the top-left


class ChangingStreams(Workspace):
    """Streams whose frames differ in format, size, shape or orientation part-way through.

    References come from decoding each joined piece on its own, never from the encoder.
    """

    def pieces(self, name, *specs):
        parts = []
        for at, spec in enumerate(specs):
            try:
                parts.append(clips.segment(self.root / f"{name}-{at}.ts", **spec))
            except clips.Unavailable as reason:
                self.skipTest(f"{name}: {reason}")
        return clips.joined(self.root / f"{name}.ts", *parts), parts

    def test_pixel_format_changes_keep_each_frame_as_decoded(self):
        for other in ("yuv444p", "yuv420p10le"):
            with self.subTest(format=other):
                video, parts = self.pieces(f"mixed-{other}", dict(), dict(offset=1, pix_fmt=other))
                native = [(digest, "yuv420p") for digest in clips.native_hashes(parts[0])]
                native += [(digest, other) for digest in clips.native_hashes(parts[1])]
                frames = clips.split(clips.sequential(parts[0]) + clips.sequential(parts[1]), (96, 54))
                self.assertEqual((len(native), len(frames)), (20, 20))
                package = encode(video, self.root / f"mixed-{other}.roamv", tiles=8)
                manifest = load(package)
                seen = set()
                for sample in manifest["samples"].values():
                    ordinal = int(sample["native"]["ordinal"])
                    record = sample["extensions"][media.FRAME_HASH]
                    self.assertEqual((record["sha256"], record["pix_fmt"]), native[ordinal], ordinal)
                    self.assertEqual(preview(package, manifest, sample)[0], frames[ordinal], ordinal)
                    seen.add(record["pix_fmt"])
                self.assertEqual(seen, {"yuv420p", other})
                self.assert_verified(package)

    def test_stream_dimensions_are_those_of_the_first_presented_frame(self):
        video, _ = self.pieces("early", dict(frames=3), dict(size="48x28", frames=10, offset=0.3))
        package = encode(video, self.root / "early.roamv")
        manifest = load(package)
        self.assertEqual(manifest["streams"]["video"]["dimensions"], {"width": 96, "height": 54})
        flagged = {name: "issues" in sample for name, sample in manifest["samples"].items()}
        self.assertEqual(flagged.pop("video-f0"), False)
        self.assertEqual(set(flagged.values()), {True})
        sheet = manifest["sheets"]["overview"]
        self.assertEqual((sheet["layout"]["tile_width"], sheet["layout"]["tile_height"]), (96, 54))
        self.assertEqual(sheet["tiles"][0]["content_rect"], [0, 0, 96, 54])
        self.assert_verified(package)
        manifest["streams"]["video"]["dimensions"] = {"width": 48, "height": 28}  # not the first frame's
        (package / "manifest.json").write_text(json.dumps(manifest))
        report = check_package(package, media_checks=True)
        self.assertEqual(report["levels"]["source_resolution"], "fail", report)
        self.assertIn("dimensions", report["errors"][0]["message"])

    def test_each_tile_keeps_its_own_frames_display_shape(self):
        cases = {  # a later piece with pixels twice as wide as high, at the same raster and at a smaller one
            "aspect": (dict(offset=1, sar="2"), [0, 13, 96, 27]),
            "aspect-size": (dict(size="48x28", offset=1, sar="2"), [0, 13, 96, 28]),
        }
        for name, (later, expected) in cases.items():
            with self.subTest(clip=name):
                video, _ = self.pieces(name, dict(), later)
                package = encode(video, self.root / f"{name}.roamv", tiles=8)
                manifest = load(package)
                sheet = manifest["sheets"]["overview"]
                for tile in sheet["tiles"]:
                    ordinal = int(manifest["samples"][tile["sample"]]["native"]["ordinal"])
                    self.assertEqual(tile["content_rect"], [0, 0, 96, 54] if ordinal < 10 else expected, ordinal)
                self.assertIn("frame_shape_varies", [issue["code"] for issue in sheet["issues"]])
                facts = manifest["processes"]["index"]["parameters"]["streams"]["video"]
                self.assertEqual([run["sample_aspect_ratio"] for run in facts["frame_shapes"]], ["1:1", "2:1"])
                self.assert_verified(package)
                # a package that squeezes a tile into another shape is not what the pipeline produces
                sheet["tiles"][-1]["content_rect"] = [0, 0, 96, 54]
                text = sheet_text(manifest, "overview").encode()
                asset = manifest["assets"][sheet["text"]]
                (package / asset["location"]["path"]).write_bytes(text)
                asset.update(bytes=str(len(text)), sha256=hashlib.sha256(text).hexdigest())
                (package / "manifest.json").write_text(json.dumps(manifest))
                report = check_package(package, media_checks=True)
                self.assertEqual(report["levels"]["derivative_reproduction"], "fail", report)
                self.assertIn("display shape", report["errors"][0]["message"])

    def test_display_matrix_carried_by_the_frames_is_applied(self):
        """An H.264 display orientation message: ffprobe shows a matrix on frames and none on the track.

        FFmpeg reports the matrix only on the frames that hold the message, so the reference turns
        exactly those frames, by explicit filters on a 4:4:4 source.
        """
        for angle, filters, size in ((90, ",transpose=cclock", (54, 96)), (180, ",hflip,vflip", (96, 54))):
            with self.subTest(angle=angle):
                try:
                    video = clips.make(self.root / f"message{angle}.mp4", *clips.pattern(rate=10, duration=1),
                                       "-c:v", "libx264", "-pix_fmt", "yuv444p", "-bf", "0", "-g", "5", "-bsf:v",
                                       f"h264_metadata=display_orientation=insert:rotate={angle}")
                except clips.Unavailable:
                    continue
                track = media.probe(video)["streams"][0]
                self.assertNotIn("displaymatrix", json.dumps(track), "the track itself carries no matrix")
                carries = ["displaymatrix" in json.dumps(frame) for frame in media.frames(video, track["index"])]
                if not any(carries):
                    continue  # this FFmpeg did not write the message
                turned = clips.split(clips.sequential(video, filters), size)
                plain = clips.split(clips.sequential(video), (96, 54))
                package = encode(video, self.root / f"message{angle}.roamv", tiles=10)
                manifest = load(package)
                for sample in manifest["samples"].values():
                    n = int(sample["native"]["ordinal"])
                    self.assertEqual(preview(package, manifest, sample),
                                     (turned[n], size) if carries[n] else (plain[n], (96, 54)), n)
                facts = manifest["processes"]["index"]["parameters"]["streams"]["video"]
                self.assertTrue(facts["display_matrix_applied"])
                self.assertNotEqual(facts["display_matrix"], [[1, 0], [0, 1]])
                codes = [issue["code"] for issue in manifest["sheets"]["overview"]["issues"]]
                self.assertEqual("orientation_varies" in codes, not all(carries))
                self.assert_verified(package)

    def test_timestamps_near_and_across_the_wrap_of_a_33_bit_clock(self):
        for name, offset, crosses in (("near", 95436, False), ("across", 95442, True)):
            with self.subTest(clip=name):
                video = self.clip(f"{name}.ts", *clips.pattern("96x54", 10, 2), *clips.X264, "-bf", "2", "-g", "10",
                                  "-output_ts_offset", offset, "-f", "mpegts")
                frames = clips.split(clips.sequential(video), (96, 54))
                for select in ("uniform", "change"):
                    package = encode(video, self.root / f"{name}-{select}.roamv", tiles=6, select=select)
                    manifest = load(package)
                    stamps = []
                    for sample in manifest["samples"].values():
                        self.assertEqual(preview(package, manifest, sample)[0],
                                         frames[int(sample["native"]["ordinal"])])
                        stamps.append(int(sample["native"]["pts"]))
                    self.assertLess(min(stamps), 0, "the clock is read as running up to the wrap")
                    self.assertEqual(max(stamps) > 0, crosses)
                    self.assert_verified(package)


class Coverage(Workspace):
    def record(self, manifest):
        coverage = manifest["coverage"]["overview-coverage"]
        gaps = [(issue["interval"]["start"], issue["interval"]["end"]) for issue in coverage["issues"]
                if issue["code"] == "source_gap" and "interval" in issue]
        return coverage, gaps

    def test_a_stretch_no_frame_covers_is_reported_by_every_selection(self):
        one, three = {"n": "1", "d": "1"}, {"n": "3", "d": "1"}
        gap = self.clip("gap.mkv", *clips.pattern("96x54", 10, 4), "-vf", "select='lt(n,10)+gte(n,30)'",
                        "-fps_mode", "vfr", "-c:v", "ffv1")
        for select in ("uniform", "change", "binned", "segments"):
            with self.subTest(select=select):
                package = encode(gap, self.root / f"gap-{select}.roamv", select=select)
                coverage, gaps = self.record(load(package))
                self.assertEqual(gaps, [(one, three)])
                if select == "uniform":
                    self.assertEqual(coverage["analyzed_intervals"], [])
                else:  # analysis is claimed only where the stream has frames
                    self.assertEqual([(i["start"]["n"], i["end"]["n"]) for i in coverage["analyzed_intervals"]],
                                     [("0", "1"), ("3", "4")])
                self.assertIn("issue source_gap", (package / "text/overview.txt").read_text())
                self.assert_verified(package)

    def test_one_long_frame_over_the_same_stretch_is_not_a_gap(self):
        held = self.clip("held.mp4", *clips.pattern("96x54", 10, 4), "-vf", "select='lt(n,10)+gte(n,30)'",
                         "-fps_mode", "vfr", *clips.X264, "-bf", "0")  # MP4 gives the tenth frame all 2.1 seconds
        steady = self.clip("steady.mkv", *clips.pattern("96x54", 30000 / 1001, 2), "-c:v", "ffv1")
        for video in (held, steady):  # the second has millisecond timestamps that round one tick apart
            for select in ("uniform", "change"):
                with self.subTest(clip=video.name, select=select):
                    manifest = load(encode(video, self.root / f"{video.name}-{select}.roamv", select=select))
                    coverage, gaps = self.record(manifest)
                    self.assertEqual(gaps, [])
                    self.assertLessEqual(len(coverage["analyzed_intervals"]), 1)

    def test_many_gaps_are_counted_and_the_longest_listed(self):
        sparse = self.clip("sparse.mkv", *clips.pattern("96x54", 10, 12),
                           "-vf", "select='not(mod(n,3))*lt(n,60)+not(mod(n,6))*gte(n,60)'", "-fps_mode", "vfr",
                           "-c:v", "ffv1")
        package = encode(sparse, self.root / "sparse.roamv", select="change")
        coverage, gaps = self.record(load(package))
        summary = [issue for issue in coverage["issues"] if issue["code"] == "source_gap" and "interval" not in issue]
        self.assertEqual(len(gaps), 8)
        self.assertEqual(len(summary), 1)
        self.assertRegex(summary[0]["detail"], r"^29 intervals without a frame in all, \d+/\d+ seconds together")
        self.assertEqual(len(coverage["analyzed_intervals"]), 30)
        self.assertEqual({(int(b["n"]) * int(a["d"]) - int(a["n"]) * int(b["d"])) * 10 // (int(a["d"]) * int(b["d"]))
                          for a, b in gaps}, {5}, "the eight longest are the half-second ones")
        self.assert_verified(package)


class OtherCodePaths(Workspace):
    """One machine, two code paths: a stand-in for another CPU architecture."""

    def test_new_packages_verify_on_the_plain_c_path_and_back(self):
        video = self.clip("clip.mp4", *clips.pattern(), *clips.tone(), *clips.X264)
        for select in ("uniform", "change"):
            with self.subTest(select=select):
                here = encode(video, self.root / f"here-{select}.roamv", tile_width=64, select=select)
                with clips.plain_c_path():
                    self.assert_verified(here)
                    there = encode(video, self.root / f"there-{select}.roamv", tile_width=64, select=select)
                self.assert_verified(there)
                same = [name for name in load(here)["assets"]
                        if load(here)["assets"][name]["sha256"] == load(there)["assets"][name]["sha256"]]
                self.assertEqual(sorted(same), sorted(load(here)["assets"]))

    def test_too_old_ffmpeg_is_named_as_the_reason(self):
        video = self.clip("clip2.mp4", *clips.pattern(), *clips.X264)
        package = encode(video, self.root / "old.roamv")
        with mock.patch.object(media, "features", return_value=frozenset()):
            with self.assertRaisesRegex(media.MediaUnavailable, "5.1 or later"):
                encode(video, self.root / "never.roamv")
            report = check_package(package, media_checks=True)
        self.assertEqual(report["levels"]["source_resolution"], "unavailable")
        self.assertEqual(exit_code(report), 2)


class FirstPipeline(Workspace):
    """Packages written by the first encoder, kept as fixtures."""

    def same_build(self, manifest):
        recorded = manifest["processes"]["preview"]["parameters"]["ffmpeg_version"]
        return platform.machine().lower() in ("x86_64", "amd64") and media.version() == recorded

    def reference(self, manifest, package):
        """The build that wrote the fixtures, on the code path it wrote them with."""
        return self.same_build(manifest) and clips.code_paths_differ(
            package / manifest["assets"]["source"]["location"]["path"])

    def test_its_packages_still_verify_or_say_they_cannot(self):
        for name in ("pipeline1-uniform", "pipeline1-change"):
            with self.subTest(package=name):
                manifest = load(FIXTURES / name)
                self.assertEqual(manifest["processes"]["preview"]["version"], "1")
                report = check_package(FIXTURES / name, media_checks=True)
                self.assertEqual(report["levels"]["source_resolution"], "pass")
                outcome = report["levels"]["derivative_reproduction"]  # an untouched package never fails
                exact = self.reference(manifest, FIXTURES / name)
                self.assertIn(outcome, ("pass",) if exact else ("pass", "unsupported"), report)

    def test_its_size_change_package_is_no_longer_called_verified(self):
        package = FIXTURES / "pipeline1-size-change"
        manifest = load(package)
        shown, _ = preview(package, manifest, manifest["samples"]["video-f12"])
        self.assertLess(sum(shown) / len(shown), 135, "the record says frame 12; the pixels are frame 10")
        report = check_package(package, media_checks=True)
        self.assertEqual(report["levels"]["derivative_reproduction"], "unsupported")
        self.assertIn("changes frame size", report["errors"][0]["message"])
        self.assertEqual(exit_code(report), 2)

    def test_another_code_path_is_unsupported_and_a_substitute_still_fails(self):
        package = FIXTURES / "pipeline1-uniform"
        manifest = load(package)
        if self.reference(manifest, package):
            with clips.plain_c_path():
                report = check_package(package, media_checks=True)
            self.assertEqual(report["levels"]["derivative_reproduction"], "unsupported", report)
            self.assertEqual(exit_code(report), 2)
        copy = self.root / "substituted"
        shutil.copytree(package, copy)
        asset = manifest["assets"]["video-f5-image"]
        data = media.png(96, 54, bytes(96 * 54 * 3))
        (copy / asset["location"]["path"]).write_bytes(data)
        asset.update(bytes=str(len(data)), sha256=hashlib.sha256(data).hexdigest())
        (copy / "manifest.json").write_text(json.dumps(manifest))
        report = check_package(copy, media_checks=True)  # found on either code path of the build that wrote it
        self.assertEqual(report["levels"]["derivative_reproduction"],
                         "fail" if self.same_build(manifest) else "unsupported", report)
        if self.same_build(manifest):
            with clips.plain_c_path():
                report = check_package(copy, media_checks=True)
            self.assertEqual(report["levels"]["derivative_reproduction"], "fail", report)


class Declarations(Workspace):
    def issues(self, manifest, sheet="overview"):
        coverage = manifest["coverage"][f"{sheet}-coverage"]
        return ([issue["code"] for issue in manifest["sheets"][sheet]["issues"]],
                [issue["code"] for issue in coverage["issues"]])

    def test_collided_instants_are_stated_as_such(self):
        video = self.clip("clustered.mkv", *clips.pattern(rate=30, duration=4),
                          "-vf", "select='lt(n,10)+eq(n,100)'", "-fps_mode", "vfr", *clips.X264)
        manifest = load(encode(video, self.root / "clustered.roamv"))
        selection_record = manifest["sheets"]["overview"]["selection"]
        self.assertEqual(selection_record["status"], "insufficient")
        self.assertEqual(selection_record["unmet"],
                         ["4 tiles requested; the 4 uniform instants fall on 3 distinct frames of 11"])
        filled = load(encode(video, self.root / "clustered-change.roamv", select="change"))
        self.assertEqual(filled["sheets"]["overview"]["selection"]["status"], "satisfied")

    def test_truncated_source_carries_what_ffmpeg_reported(self):
        whole = self.clip("whole.mkv", *clips.pattern(rate=30, duration=4), *clips.tone(4), *clips.X264)
        cut = self.root / "cut.mkv"
        cut.write_bytes(whole.read_bytes()[:whole.stat().st_size * 6 // 10])
        package = encode(cut, self.root / "cut.roamv")
        manifest = load(package)
        sheet, coverage = self.issues(manifest)
        self.assertIn("decode_failure", coverage)
        said = manifest["processes"]["index"]["parameters"]["decoder_messages"]
        self.assertTrue(any("ended prematurely" in line for lines in said.values() for line in lines), said)
        self.assertNotIn(str(self.root), json.dumps(manifest), "no local path may leak into the package")
        self.assertIn("issue decode_failure", (package / "text/overview.txt").read_text())
        self.assert_verified(package)
        clean = load(encode(whole, self.root / "whole.roamv"))
        self.assertNotIn("decode_failure", self.issues(clean)[1])
        self.assertNotIn("decoder_messages", clean["processes"]["index"]["parameters"])

    def test_what_conversion_dropped_is_declared(self):
        cases = {
            "alpha_dropped": (("-f", "lavfi", "-i", "color=red@0.5:size=96x54:rate=5:duration=1,format=bgra"),
                              ("-c:v", "ffv1", "-pix_fmt", "bgra"), "alpha.mkv"),
            "interlaced_source": (clips.pattern(rate=25, duration=1), ("-c:v", "mpeg2video", "-flags",
                                                                       "+ilme+ildct", "-top", "1", "-q:v", "3"),
                                  "fields.mkv"),
            "bit_depth_reduced": (clips.pattern(), ("-c:v", "ffv1", "-pix_fmt", "yuv420p10le"), "deep.mkv"),
            "hdr_not_tone_mapped": (clips.pattern(), ("-vf", "setparams=color_trc=smpte2084", "-c:v", "ffv1",
                                                      "-pix_fmt", "yuv420p10le"), "pq.mkv"),
        }
        for code, (source, codec, name) in cases.items():
            with self.subTest(issue=code):
                try:
                    video = clips.make(self.root / name, *source, *codec)
                except clips.Unavailable:
                    continue
                package = encode(video, self.root / f"{name}.roamv")
                self.assertIn(code, self.issues(load(package))[0])
                self.assert_verified(package)
        plain = load(encode(self.clip("plain.mp4", *clips.pattern(), *clips.X264), self.root / "plain.roamv"))
        self.assertEqual(self.issues(plain)[0], ["color_unspecified"])

    def test_media_type_comes_from_the_content(self):
        """The file says what it is: a brand in ISO media files, a DocType in Matroska and WebM."""
        cases = (  # what the file is, the name it arrives under, then the packaged path and type
            ("mp4", "noext", "media/source.mp4", "video/mp4"),
            ("mp4", "wrong.mkv", "media/source.mp4", "video/mp4"),
            ("mp4", "fake.mov", "media/source.mp4", "video/mp4"),
            ("mp4", "right.m4v", "media/source.m4v", "video/mp4"),
            ("mov", "quicktime-noext", "media/source.mov", "video/quicktime"),
            ("mov", "quicktime.mp4", "media/source.mov", "video/quicktime"),
            ("mkv", "matroska-noext", "media/source.mkv", "video/x-matroska"),
            ("mkv", "renamed.webm", "media/source.mkv", "video/x-matroska"),
            ("webm", "renamed.mkv", "media/source.webm", "video/webm"),
        )
        made = {}
        for kind, name, path, media_type in cases:
            with self.subTest(name=name):
                try:
                    made[kind] = made.get(kind) or clips.make(*self._recipe(kind))
                except clips.Unavailable:
                    continue
                shutil.copyfile(made[kind], self.root / name)
                package = encode(self.root / name, self.root / f"{name}.roamv")
                source = load(package)["assets"]["source"]
                self.assertEqual((source["location"]["path"], source["media_type"]), (path, media_type))
                self.assertEqual((package / path).read_bytes(), made[kind].read_bytes())

    def _recipe(self, kind):
        codec = {"mp4": clips.X264, "mov": clips.X264, "mkv": ("-c:v", "ffv1"),
                 "webm": ("-c:v", "libvpx-vp9", "-b:v", "200k")}[kind]
        return (self.root / f"typed.{kind}", *clips.pattern(), *codec)

    def test_a_family_member_that_cannot_be_told_is_plain_bytes(self):
        video = self.clip("brand.mp4", *clips.pattern(), *clips.X264, "-brand", "zzzz")
        if (media.probe(video)["format"].get("tags") or {}).get("major_brand") != "zzzz":
            self.skipTest("this FFmpeg does not write the brand asked for")
        source = load(encode(video, self.root / "brand.roamv"))["assets"]["source"]
        self.assertEqual((source["location"]["path"], source["media_type"]),
                         ("media/source.bin", "application/octet-stream"))

    def test_messages_of_ffmpegs_own_outputs_are_not_decode_failures(self):
        """Repeated timestamps make FFmpeg's raw outputs warn; nothing is wrong with the source."""
        video = self.clip("pairs.mkv", *clips.numbered(rate=30, frames=40), "-vf", "setpts=floor(N/2)*2/(30*TB)",
                          "-fps_mode", "passthrough", "-c:v", "ffv1")
        package = encode(video, self.root / "pairs.roamv", tiles=6)
        manifest = load(package)
        self.assertNotIn("decode_failure", json.dumps(manifest))
        self.assertNotIn("decoder_messages", manifest["processes"]["index"]["parameters"])
        self.assert_verified(package)

    def test_high_bit_depth_in_packed_and_grey_formats(self):
        for pix_fmt, bits, alpha in (("rgb48be", 16, False), ("gray16be", 16, False), ("rgba64be", 16, True),
                                     ("rgb24", 8, False)):
            with self.subTest(format=pix_fmt):
                try:
                    video = clips.make(self.root / f"{pix_fmt}.mkv", *clips.pattern(), "-c:v", "png",
                                       "-pix_fmt", pix_fmt)
                except clips.Unavailable:
                    continue
                package = encode(video, self.root / f"{pix_fmt}.roamv")
                manifest = load(package)
                facts = manifest["processes"]["index"]["parameters"]["streams"]["video"]
                self.assertEqual((facts["pix_fmt"], facts["bits_per_sample"]), (pix_fmt, bits))
                codes = self.issues(manifest)[0]
                self.assertEqual("bit_depth_reduced" in codes, bits > 8)
                self.assertEqual("alpha_dropped" in codes, alpha)
                self.assert_verified(package)
        self.assertIsNone(media.bit_depth("no-such-format"))

    def test_a_single_frame_carries_the_same_warnings_as_a_sheet(self):
        cases = {"alpha_dropped": (("-f", "lavfi", "-i", "color=red@0.5:size=96x54:rate=5:duration=1,format=bgra"),
                                   ("-c:v", "ffv1", "-pix_fmt", "bgra")),
                 "bit_depth_reduced": (clips.pattern(), ("-c:v", "ffv1", "-pix_fmt", "yuv420p10le")),
                 "hdr_not_tone_mapped": (clips.pattern(), ("-vf", "setparams=color_trc=smpte2084", "-c:v", "ffv1",
                                                           "-pix_fmt", "yuv420p10le"))}
        for code, (source, codec) in cases.items():
            for count in (1, 2):
                with self.subTest(issue=code, frames=count):
                    video = self.clip(f"{code}-{count}.mkv", *source, *codec, "-frames:v", count)
                    package = encode(video, self.root / f"{code}-{count}.roamv")
                    manifest = load(package)
                    if count == 1:
                        self.assertEqual(manifest["sheets"], {})
                        (sample,) = manifest["samples"].values()
                        self.assertIn(code, [issue["code"] for issue in sample.get("issues", [])])
                    else:
                        self.assertIn(code, self.issues(manifest)[0])
                    self.assert_verified(package)

    def test_a_png_is_a_still_image_stream(self):
        still = self.clip("still.png", "-f", "lavfi", "-i", "color=red:size=64x48:duration=1", "-frames:v", "1")
        package = encode(still, self.root / "still.roamv")
        manifest = load(package)
        self.assertEqual(manifest["assets"]["source"]["media_type"], "image/png")
        self.assertEqual((package / "media/source.png").read_bytes(), still.read_bytes())
        self.assertEqual(manifest["streams"]["image"]["locator"], {"kind": "whole_asset"})
        self.assertEqual((manifest["sheets"], manifest["spans"], list(manifest["samples"])), ({}, {}, ["image"]))
        report = check_package(package, media_checks=True)
        self.assertEqual((report["errors"], report["levels"]["source_resolution"]), ([], "pass"))
        self.assertEqual(report["levels"]["derivative_reproduction"], "not_checked")

    def test_a_png_that_is_not_one_whole_picture_is_refused(self):
        whole = (ROOT / "examples" / "summary" / "images" / "frame-1.png").read_bytes()
        other = (ROOT / "examples" / "summary" / "images" / "frame-2.png").read_bytes()
        for name, data in (("cut.png", whole[:len(whole) * 6 // 10]), ("two.png", whole + other)):
            with self.subTest(name=name):
                (self.root / name).write_bytes(data)
                with self.assertRaisesRegex(media.MediaError, "not one complete PNG image of 160x90"):
                    encode(self.root / name, self.root / f"{name}.roamv")
                self.assertFalse((self.root / f"{name}.roamv").exists())

    def test_inputs_that_are_refused_or_need_care(self):
        video = self.clip("named.mp4", *clips.pattern(), *clips.X264)
        for name in ("-dash name.mp4", "sp ace üñí.mp4", "100%d.mp4", "a:b.mp4"):
            with self.subTest(name=name):
                shutil.copyfile(video, self.root / name)
                self.assert_verified(encode(self.root / name, self.root / f"out-{abs(hash(name))}.roamv"))
        sound = self.clip("sound.wav", *clips.tone())
        with self.assertRaisesRegex(media.MediaError, "no decodable video stream"):
            encode(sound, self.root / "sound.roamv")
        (self.root / "words.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nnot a video\n")
        (self.root / "list.ffconcat").write_text("ffconcat version 1.0\nfile named.mp4\n")
        for name in ("words.srt", "list.ffconcat"):  # a format outside the accepted list; a playlist
            with self.assertRaises(media.MediaError) as refused:
                encode(self.root / name, self.root / f"{name}.roamv")
            self.assertIn(name, str(refused.exception))
            self.assertNotIn(".roamv-", str(refused.exception), "the message names the input, not a temporary copy")
            self.assertFalse((self.root / f"{name}.roamv").exists())
        two = self.clip("two.mkv", *clips.pattern(), "-f", "lavfi", "-i", "testsrc=size=64x48:rate=5:duration=2",
                        "-map", "0:v", "-map", "1:v", *clips.X264)
        package = encode(two, self.root / "two.roamv")
        self.assertEqual(sorted(load(package)["sheets"]), ["overview", "overview-video-2"])
        self.assert_verified(package)
        for name, pix_fmt in (("odd.mkv", "bgr0"), ("odd420.mkv", "yuv420p")):  # testsrc2 would round 97x55 down
            odd = self.clip(name, "-f", "lavfi", "-i", "testsrc=size=97x55:rate=5:duration=1",
                            "-c:v", "ffv1", "-pix_fmt", pix_fmt)
            track = media.probe(odd)["streams"][0]
            self.assertEqual((track["width"], track["height"]), (97, 55))
            package = encode(odd, self.root / f"{name}.roamv")
            manifest = load(package)
            frames = clips.split(clips.sequential(odd), (97, 55))
            for sample in manifest["samples"].values():
                self.assertEqual(preview(package, manifest, sample),
                                 (frames[int(sample["native"]["ordinal"])], (97, 55)))
            self.assert_verified(package)


class FrameHashes(Workspace):
    def test_recorded_hash_must_be_the_frame(self):
        video = self.clip("hashed.mp4", *clips.pattern(), *clips.X264)
        package = encode(video, self.root / "hashed.roamv", tile_width=64)
        manifest = load(package)
        sample = manifest["samples"]["video-f0"]
        record = sample["extensions"][media.FRAME_HASH]
        self.assertEqual(sorted(record), ["height", "pix_fmt", "sha256", "width"])
        whole = clips.native_hashes(video)
        for item in manifest["samples"].values():  # the recorded hash is the decoder's own output for that frame
            self.assertEqual(item["extensions"][media.FRAME_HASH]["sha256"], whole[int(item["native"]["ordinal"])])
        record["sha256"] = "0" * 64
        (package / "manifest.json").write_text(json.dumps(manifest))
        report = check_package(package, media_checks=True)
        self.assertEqual(report["levels"]["source_resolution"], "fail", report)
        self.assertIn("not the frame that was recorded", report["errors"][0]["message"])
        with mock.patch.object(media, "version", return_value="0.0-other"):
            report = check_package(package, media_checks=True)
        self.assertEqual(report["levels"]["source_resolution"], "unsupported", report)

    def test_disagreeing_decodes_are_a_limit_of_the_tool(self):
        video = self.clip("hashed2.mp4", *clips.pattern(), *clips.X264)
        package = encode(video, self.root / "hashed2.roamv", tile_width=64)
        honest = media.frame_crcs

        def shifted(*args, **kwargs):  # as if this FFmpeg's sequential pass saw the frames in another order
            crcs = honest(*args, **kwargs)
            return crcs[1:] + crcs[:1]

        with mock.patch.object(media, "frame_crcs", side_effect=shifted):
            with self.assertRaisesRegex(media.Inconsistent, "not the frame at that position"):
                encode(video, self.root / "never2.roamv")
            self.assertFalse((self.root / "never2.roamv").exists())
            report = check_package(package, media_checks=True)
        self.assertEqual(report["levels"]["source_resolution"], "unsupported", report)
        self.assertEqual(exit_code(report), 2)


class AudioLocators(Workspace):
    def test_a_false_audio_locator_fails_only_under_the_release_the_index_names(self):
        package = self.root / "summary"
        shutil.copytree(ROOT / "examples" / "summary", package)
        manifest = load(package)
        self.assertEqual(manifest["processes"]["index"]["version"], "6.1.1")
        self.assertEqual(check_package(package, media_checks=True)["levels"]["source_resolution"], "pass")
        manifest["samples"]["tone-window"]["native"]["index"] = "1024"  # that sample is not at PTS 0
        (package / "manifest.json").write_text(json.dumps(manifest))
        for release, expected in (("6.1.1-anything", "fail"), ("9.1", "unsupported")):
            with mock.patch.object(media, "version", return_value=release):
                report = check_package(package, media_checks=True)
            self.assertEqual(report["levels"]["source_resolution"], expected, report)


class Limits(Workspace):
    def test_declared_sizes_are_bounded_before_any_scaling(self):
        video = self.clip("small.mp4", *clips.pattern(), *clips.X264)
        package = encode(video, self.root / "huge.roamv", tile_width=64)
        manifest = load(package)
        sheet = manifest["sheets"]["overview"]
        sheet["layout"].update(tile_width=6000, tile_height=6000)
        for tile in sheet["tiles"]:
            tile["content_rect"] = [0, 0, 6000, 6000]
        width, height = media.sheet_size(sheet["layout"])
        fake = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", width, height) + b"not a picture"
        for key, data in ((sheet["image"], fake), (sheet["text"], sheet_text(manifest, "overview").encode())):
            asset = manifest["assets"][key]
            (package / asset["location"]["path"]).write_bytes(data)
            asset.update(bytes=str(len(data)), sha256=hashlib.sha256(data).hexdigest())
        manifest["assets"][sheet["image"]]["dimensions"] = {"width": width, "height": height}
        (package / "manifest.json").write_text(json.dumps(manifest))
        with mock.patch.object(media, "scale_rgb", side_effect=AssertionError("scaled before the size check")):
            report = check_package(package, media_checks=True)
        self.assertEqual(report["levels"]["integrity"], "pass", "the integrity level reads PNG headers only")
        self.assertEqual(report["levels"]["derivative_reproduction"], "unsupported", report)
        self.assertEqual(exit_code(report), 2)


class Bounds(Workspace):
    def test_frames_that_share_a_timestamp_are_not_all_held_in_memory(self):
        video = self.clip("same.mkv", *clips.numbered(rate=10, frames=20), "-vf", "setpts=0",
                          "-fps_mode", "passthrough", "-c:v", "ffv1")
        frames = clips.split(clips.sequential(video), (96, 54))
        read = []
        honest = media.Store.read

        def counted(store, offset, length):
            read.append(length)
            return honest(store, offset, length)

        with mock.patch.object(media.Store, "read", counted):
            package = encode(video, self.root / "same.roamv", tiles=2)
        self.assertEqual(read, [96 * 54 * 3] * 2, "only the two selected frames were read back")
        manifest = load(package)
        self.assertEqual(sorted(manifest["samples"]), ["video-f0", "video-f19"])
        for sample in manifest["samples"].values():
            self.assertEqual(preview(package, manifest, sample)[0], frames[int(sample["native"]["ordinal"])])
        self.assert_verified(package)
        with mock.patch.object(media, "MAX_SHARED", 4):  # 18 unwanted frames share the timestamp
            with self.assertRaisesRegex(media.Unhandled, "20 frames share the timestamps of 2 selected"):
                encode(video, self.root / "never-same.roamv", tiles=2)
            report = check_package(package, media_checks=True)
        self.assertEqual(report["levels"]["source_resolution"], "unsupported", report)

    def test_the_pixel_limit_applies_before_a_frame_is_decoded(self):
        video = self.clip("limit.mp4", *clips.pattern(), *clips.X264)
        package = encode(video, self.root / "limit.roamv", tile_width=32)
        bare = self.root / "limit-bare.roamv"  # frame hashes and no previews: only source resolution decodes
        shutil.copytree(package, bare)
        manifest = load(bare)
        for sample in manifest["samples"].values():
            del sample["image"]
        for name in ("sheets", "coverage"):
            manifest[name] = {}
        manifest["assets"] = {"source": manifest["assets"]["source"]}
        manifest["processes"] = {key: value for key, value in manifest["processes"].items()
                                 if key in ("index", "describe")}
        (bare / "manifest.json").write_text(json.dumps(manifest))
        self.assertEqual(check_package(bare, media_checks=True)["levels"]["source_resolution"], "pass")
        for folder in (package, bare):
            with self.subTest(package=folder.name), mock.patch.object(media, "MAX_PIXELS", 5000), \
                    mock.patch.object(media, "decode", side_effect=AssertionError("decoded before the limit")), \
                    mock.patch.object(media, "frame_crcs", side_effect=AssertionError("decoded before the limit")):
                report = check_package(folder, media_checks=True)
                self.assertEqual(report["levels"]["source_resolution"], "unsupported", report)
                self.assertIn("64 megapixels", report["errors"][0]["message"])

    def test_too_many_changes_of_raster_are_declined(self):
        video = self.clip("limit2.mp4", *clips.pattern(), *clips.X264)
        package = encode(video, self.root / "limit2.roamv")
        honest = media.frames

        def alternating(*args, **kwargs):  # as if every frame had another size than the one before
            table = honest(*args, **kwargs)
            for n, frame in enumerate(table):
                if "width" in frame and n % 2:
                    frame["width"] += 2
            return table

        with mock.patch.object(media, "frames", alternating), mock.patch.object(media, "MAX_RUNS", 4):
            with self.assertRaisesRegex(media.Unhandled, "changes frame size or pixel format 15 times"):
                encode(video, self.root / "never-limit2.roamv")
            report = check_package(package, media_checks=True)
        self.assertEqual(report["levels"]["source_resolution"], "unsupported", report)

    def test_reading_at_offsets_works_without_pread(self):
        video = self.clip("portable.mp4", *clips.pattern(), *clips.X264)
        usual = encode(video, self.root / "portable.roamv", select="change")
        with mock.patch.object(media.os, "pread", None, create=True):
            other = encode(video, self.root / "portable-other.roamv", select="change")
            self.assert_verified(usual)
        self.assertEqual(load(usual), load(other))


class Selections(Workspace):
    flat, lit = bytes(6912), bytes([255]) * 6912

    def test_binned_takes_one_frame_per_stretch_of_time(self):
        times = list(range(12))
        thumbs = [self.flat] * 12
        self.assertEqual(selection.binned(times, thumbs, 4), [0, 4, 7, 11])
        thumbs[5] = self.lit
        self.assertEqual(selection.binned(times, thumbs, 4), [0, 5, 7, 11])
        self.assertEqual(selection.binned([0, 1, 2, 3, 100], [self.flat] * 5, 4), [0, 4], "empty stretches give nothing")
        self.assertEqual(selection.binned([0, 1], [self.flat] * 2, 4), [0, 1])
        # no more frames than tiles is no exception: two of these four stretches hold no frame
        self.assertEqual(selection.binned([0, 1, 2, 39], [self.flat] * 4, 4), [0, 3])
        self.assertEqual(selection.binned([0, 10, 20, 30], [self.flat] * 4, 4), [0, 1, 2, 3])
        self.assertEqual(selection.binned([5], [self.flat], 4), [0])
        self.assertEqual(selection.binned([], [], 4), [])

    def test_binned_states_the_stretches_it_could_not_fill(self):
        video = self.clip("clumped.mkv", *clips.pattern("96x54", 10, 4), "-vf", "select='lt(n,3)+eq(n,39)'",
                          "-fps_mode", "vfr", "-c:v", "ffv1")
        package = encode(video, self.root / "clumped.roamv", select="binned")
        chosen = load(package)["sheets"]["overview"]["selection"]
        self.assertEqual((chosen["status"], chosen["unmet"]),
                         ("insufficient", ["4 tiles requested; 2 of the 4 equal stretches of time hold a frame"]))
        self.assert_verified(package)

    def test_segments_counts_runs_and_shows_what_fits(self):
        flash = [self.flat] * 4 + [self.lit] * 2 + [self.flat] * 4 + [self.lit] * 2 + [self.flat] * 4
        self.assertEqual(selection.segments(flash, 8), ([0, 2, 4, 5, 7, 10, 12, 15], 5))
        self.assertEqual(selection.segments(flash, 5), ([0, 4, 7, 10, 15], 5))
        chosen, found = selection.segments(flash, 3)
        self.assertEqual((len(chosen), found, chosen[0], chosen[-1]), (3, 5, 0, 15))
        self.assertEqual(selection.segments([self.flat] * 9, 4), ([0, 2, 4, 8], 1))

    def test_new_selections_are_repeated_by_the_checker(self):
        video = self.clip("flashes.mp4", "-f", "lavfi", "-i", "color=black:size=96x54:rate=10:duration=6", "-vf",
                          "drawbox=x=20:y=10:w=30:h=30:color=white:t=fill:"
                          "enable='between(n,10,12)+between(n,30,32)+between(n,50,52)'", *clips.X264)
        for select in ("binned", "segments"):
            with self.subTest(select=select):
                package = encode(video, self.root / f"{select}.roamv", select=select)
                self.assert_verified(package)
                manifest = load(package)
                sheet = manifest["sheets"]["overview"]
                if select == "segments":
                    self.assertEqual(sheet["selection"]["unmet"], ["7 appearance segments found; 4 tiles requested"])
                    self.assertIn("issue appearance_segments \"7 runs", (package / "text/overview.txt").read_text())
                # a package that names this selection but shows other frames must not pass
                other = self.root / f"{select}-false.roamv"
                shutil.copytree(encode(video, self.root / f"{select}-uniform.roamv"), other)
                false = load(other)
                claim = false["sheets"]["overview"]["selection"]
                claim["method"] = sheet["selection"]["method"]
                false["processes"][claim["process"]]["name"] = manifest["processes"][sheet["selection"]["process"]]["name"]
                text = sheet_text(false, "overview").encode()
                asset = false["assets"][false["sheets"]["overview"]["text"]]
                (other / asset["location"]["path"]).write_bytes(text)
                asset.update(bytes=str(len(text)), sha256=hashlib.sha256(text).hexdigest())
                (other / "manifest.json").write_text(json.dumps(false))
                report = check_package(other, media_checks=True)
                self.assertEqual(report["levels"]["derivative_reproduction"], "fail", report)


class CrossBuildRunner(unittest.TestCase):
    """The helper pieces of tests/cross_build.py that decide what is run and where it is written."""

    def test_builds_get_distinct_labels(self):
        import cross_build
        self.assertEqual(cross_build.labels([Path("/opt/a/bin"), Path("/opt/b/bin"), Path("/x/ffmpeg-6")]),
                         ["a-bin", "b-bin", "x-ffmpeg-6"])
        self.assertEqual(cross_build.labels([Path("one"), Path("two")]), ["one", "two"])
        self.assertEqual(len(set(cross_build.labels([Path("/a/bin"), Path("/a/bin")]))), 2)

    def test_jobs_are_planned_only_for_clips_that_exist(self):
        import cross_build
        self.assertEqual(cross_build.plan({}), [])
        self.assertEqual(cross_build.plan({"vp9.webm": Path("x")}), [("vp9.webm", "uniform"), ("vp9.webm", "change")])
        self.assertIn(("h264-420.mp4", "segments"), cross_build.plan({"h264-420.mp4": Path("x")}))


if __name__ == "__main__":
    unittest.main()

"""Tests of the second study's harness. No model is involved.

    python3 -B -m unittest discover -s . -v        (from eval/; the last class needs FFmpeg)
"""

import hashlib
import json
from pathlib import Path
import random
import shutil
import tempfile
import unittest

import confirm
import environment
import evaluate as E


class Statistics(unittest.TestCase):
    def test_mid_p_mcnemar(self):
        self.assertEqual(confirm.midp(0, 0), 1.0)
        self.assertEqual(confirm.midp(5, 5), 1.0)
        self.assertAlmostEqual(confirm.midp(4, 0), 0.0625)       # exact test gives 0.125
        self.assertAlmostEqual(confirm.midp(0, 4), 0.0625)
        self.assertAlmostEqual(confirm.midp(8, 3), 0.1460, places=4)
        self.assertAlmostEqual(confirm.midp(5, 0), 0.03125)
        self.assertLess(confirm.midp(15, 3), 0.01)

    def test_holm_adjustment(self):
        self.assertEqual(confirm.holm([0.01, 0.04]), [0.02, 0.04])
        self.assertEqual(confirm.holm([0.04, 0.01]), [0.04, 0.02])
        self.assertEqual(confirm.holm([0.03, 0.02]), [0.04, 0.04], "a later value is never below an earlier one")
        self.assertEqual(confirm.holm([0.6, 0.9]), [1.0, 1.0])
        self.assertEqual(confirm.holm([]), [])

    def test_wilson_interval(self):
        low, high = confirm.wilson(27, 48)
        self.assertEqual((round(low, 2), round(high, 2)), (0.42, 0.69))
        self.assertEqual(confirm.wilson(0, 0), (0.0, 1.0))
        low, high = confirm.wilson(48, 48)
        self.assertEqual(high, 1.0)
        self.assertGreater(low, 0.9)

    def test_outcome_of_an_answer(self):
        item = {"answer": "B", "abstain": "C", "options": 2}
        for answer, expected in (("B", "right"), (" b) no", "unparsed"), ("B) yes", "right"), ("(B)", "right"),
                                 ("A", "wrong"), ("C", "abstain"), ("D", "unparsed"), ("", "unparsed"),
                                 ("Because", "unparsed")):
            self.assertEqual(confirm.outcome(answer, item), expected, answer)


class Evidence(unittest.TestCase):
    """The reading rules that say what a set of frames can support."""

    def clip(self, kind, i):
        return E.clip(kind, i, random.Random(confirm.seed(kind, i)))

    def supported(self, kind, i, shown):
        background, boxes, _, options, right = self.clip(kind, i)
        return confirm.supported(kind, background, boxes, options, shown), right

    def test_every_frame_supports_the_truth_where_frames_can(self):
        everything = list(range(E.FRAMES))
        for kind in E.KINDS:
            for i in range(100, 108):
                with self.subTest(kind=kind, i=i):
                    found, right = self.supported(kind, i, everything)
                    if kind == "brief" and right == 1:
                        self.assertIsNone(found, "absence is never shown")
                    else:
                        self.assertEqual(found, right)

    def test_one_frame_supports_no_change_over_time(self):
        for kind in ("direction", "size", "return", "flash_order"):
            self.assertIsNone(self.supported(kind, 100, [E.FRAMES // 2])[0], kind)

    def test_counts_are_what_is_shown_not_what_happened(self):
        background, boxes, _, options, right = self.clip("flash_count", 101)   # 1 + 101 % 3 = 3 flashes
        self.assertEqual(right, 2)
        lit = [n for n in range(E.FRAMES) if boxes(n)]
        self.assertEqual(confirm.supported("flash_count", background, boxes, options, lit[:1]), 0)
        self.assertIsNone(confirm.supported("flash_count", background, boxes, options, [0]))
        background, boxes, _, options, right = self.clip("backgrounds", 103)   # 2 + 103 % 4 = 5 colours
        self.assertEqual(right, 3)
        self.assertIsNone(confirm.supported("backgrounds", background, boxes, options, [0]))

    def test_names_shown_to_a_model_say_nothing_about_the_clip(self):
        names = {confirm.opaque(kind, i) for kind in E.KINDS for i in range(100, 120)}
        self.assertEqual(len(names), 160)
        for name in names:
            self.assertRegex(name, r"^c[0-9a-f]{10}$")


class Environment(unittest.TestCase):
    def test_record_names_files_by_hash_and_loads_no_model(self):
        with tempfile.NamedTemporaryFile() as handle:
            handle.write(b"weights")
            handle.flush()
            found = environment.record([handle.name])
            self.assertEqual(found["files"][handle.name], hashlib.sha256(b"weights").hexdigest())
        self.assertIn("torch", found["packages"])
        self.assertRegex(found["recorded"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg not installed")
class Material(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.work = Path(cls.temporary.name) / "work"
        confirm.prepare(cls.work, 2)
        cls.requests = json.loads((cls.work / "requests.json").read_text())
        cls.truth = json.loads((cls.work / "truth.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_shape_of_the_material(self):
        self.assertEqual(len(self.truth), 2 * len(E.KINDS))
        self.assertEqual(len(self.requests), len(self.truth) * len(confirm.CONDITIONS))
        self.assertEqual({r["id"].split("/")[0] for r in self.requests}, set(confirm.CONDITIONS))
        for request in self.requests:
            condition = request["id"].split("/")[0]
            for image in request["images"]:
                self.assertTrue((self.work / image).is_file(), image)
            self.assertEqual(len(request["images"]),
                             0 if condition in ("blind", "text_change") else
                             1 if condition.startswith(("single", "sheet")) else 4, request["id"])
        self.assertFalse(list(self.work.glob("*/*/media")), "no package keeps its source for the model run")

    def test_no_prompt_or_path_carries_the_clip_type_index_or_seed(self):
        for request in self.requests:
            shown = request["prompt"] + " ".join(request["images"])
            for kind in E.KINDS:  # the first study's sheets carried names such as brief-0
                self.assertNotRegex(shown, rf"{kind}[-_ ]?\d", request["id"])
            self.assertNotRegex(shown, r"confirm|\b10[01]\b")
        for name, item in self.truth.items():
            sheet = next(r for r in self.requests if r["id"] == f"sheet_change/{name}")
            self.assertIn(f"package {name} revision r1", sheet["prompt"])

    def test_options_are_shuffled_and_offer_a_way_to_decline(self):
        for name, item in self.truth.items():
            prompt = next(r for r in self.requests if r["id"] == f"blind/{name}")["prompt"]
            lines = [line for line in prompt.splitlines() if line[1:2] == ")"]
            self.assertEqual(len(lines), item["options"] + 1)
            self.assertEqual(lines[-1], f"{item['abstain']}) {confirm.ABSTAIN}")
            self.assertEqual(sorted(item["option_order"]), list(range(item["options"])))
            self.assertNotEqual(item["answer"], item["abstain"])

    def test_frame_arms_show_the_frames_the_records_name(self):
        for name, item in self.truth.items():
            self.assertEqual(item["frames"]["single"], [E.FRAMES // 2])
            self.assertEqual(len(item["frames"]["random"]), 4)
            in_order = next(r for r in self.requests if r["id"] == f"frames_change/{name}")["images"]
            mixed = next(r for r in self.requests if r["id"] == f"frames_change_shuffled/{name}")["images"]
            self.assertEqual(sorted(in_order), sorted(mixed))
            self.assertNotEqual(in_order, mixed)
            self.assertEqual([int(Path(p).stem.split("-f")[1]) for p in in_order], item["frames"]["change"])

    def test_prepare_is_repeatable(self):
        again = Path(self.temporary.name) / "again"
        confirm.prepare(again, 2)
        for name in ("requests.json", "truth.json"):
            self.assertEqual((again / name).read_bytes(), (self.work / name).read_bytes())
        for request in self.requests:
            for image in request["images"]:
                self.assertEqual((again / image).read_bytes(), (self.work / image).read_bytes(), image)

    def test_scoring_with_made_up_answers(self):
        def answers(rule):
            return {r["id"]: rule(r["id"].split("/")[0], self.truth[r["id"].split("/")[1]]) for r in self.requests}

        path = self.work / "answers.json"
        path.write_text(json.dumps(answers(lambda condition, item: item["answer"])))
        results = confirm.score(self.work, path)
        self.assertEqual({c: t["right"] for c, t in results["totals"].items()},
                         {c: len(self.truth) for c in confirm.CONDITIONS})
        self.assertEqual([row["mid_p"] for row in results["registered"]], [1.0, 1.0])

        def reads_only_what_is_shown(condition, item):  # right where the frames support it, declines otherwise
            which = confirm.SHOWS.get(condition)
            return item["answer"] if which and item["shown"][which] else item["abstain"]

        path.write_text(json.dumps(answers(reads_only_what_is_shown)))
        results = confirm.score(self.work, path)
        for condition, which in confirm.SHOWS.items():
            supported = sum(item["shown"][which] for item in self.truth.values())
            self.assertEqual(results["totals"][condition]["right"], supported, condition)
            self.assertEqual(results["evidence"][condition]["supported"], supported)
            self.assertEqual(results["evidence"][condition]["False"]["abstain"], len(self.truth) - supported)
        self.assertEqual(results["totals"]["blind"]["abstain"], len(self.truth))
        self.assertEqual(results["totals"]["single"]["right"], sum(i["shown"]["single"] for i in self.truth.values()))
        stored = json.loads((self.work / "results.json").read_text())
        self.assertEqual(set(stored["items"]), set(self.truth))
        self.assertEqual(len(next(iter(stored["items"].values()))["answers"]), len(confirm.CONDITIONS))

        path.write_text(json.dumps(answers(lambda condition, item: "I think it is unclear")))
        results = confirm.score(self.work, path)
        self.assertEqual(results["totals"]["frames_change"]["unparsed"], len(self.truth))


if __name__ == "__main__":
    unittest.main()

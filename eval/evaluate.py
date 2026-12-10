#!/usr/bin/env python3
"""Change-over-time questions on generated clips: opsis sheet vs one frame vs loose frames.

    python3 evaluate.py prepare WORKDIR [R,G,B]  # clips, packages, requests.json, truth.json
    (answer WORKDIR/requests.json with a model, e.g. vlm_comfy.py)
    python3 evaluate.py score WORKDIR ANSWERS.json

Standard library plus FFmpeg. Everything is seeded, so `prepare` is repeatable.
"""

import json
from math import comb
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "spec" / "roamv"))
from encode import encode  # noqa: E402

W, H, RATE, FRAMES = 320, 180, 10, 80
PER_TYPE = 6
CONDITIONS = ("single", "frames_uniform", "sheet_uniform", "frames_change", "sheet_change")
COLORS = {"red": (220, 40, 40), "green": (40, 190, 60), "blue": (50, 80, 220),
          "yellow": (230, 210, 40), "white": (235, 235, 235), "purple": (150, 60, 190)}
GRAY = (90, 90, 96)


def render(path, background, boxes):
    """background(n) -> rgb; boxes(n) -> [(x, y, size, rgb)]."""
    data = bytearray()
    for n in range(FRAMES):
        frame = bytearray(bytes(background(n)) * (W * H))
        for x, y, size, rgb in boxes(n):
            for row in range(max(y, 0), min(y + size, H)):
                a, b = max(x, 0), min(x + size, W)
                if b > a:
                    frame[(row * W + a) * 3:(row * W + b) * 3] = bytes(rgb) * (b - a)
        data += frame
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                    "-s", f"{W}x{H}", "-r", str(RATE), "-i", "pipe:0", "-c:v", "libx264rgb",
                    "-crf", "0", str(path)], input=bytes(data), check=True)


def clip(kind, i, rng):
    """Returns background, boxes, question, options, index of the right option."""
    plain = lambda n: GRAY
    y = rng.randrange(30, 110)
    if kind == "direction":
        right = i % 2 == 0
        def boxes(n):
            x = 20 + 240 * n // (FRAMES - 1)
            return [(x if right else 260 + 20 - x, y, 40, COLORS["yellow"])]
        return plain, boxes, "In which direction did the square move?", ["left to right", "right to left"], 0 if right else 1
    if kind == "size":
        grow = i % 2 == 0
        def boxes(n):
            s = 20 + 80 * (n if grow else FRAMES - 1 - n) // (FRAMES - 1)
            return [(160 - s // 2, 90 - s // 2, s, COLORS["green"])]
        return plain, boxes, "How did the square's size change over time?", ["it grew", "it shrank"], 0 if grow else 1
    if kind == "order":
        first, second = rng.sample(["red", "blue", "yellow", "white"], 2)
        a, b = sorted(rng.sample(range(5, 75), 2))
        place = {first: 50, second: 220}
        if i % 2:
            place = {first: 220, second: 50}
        def boxes(n):
            return [(place[c], 70, 40, COLORS[c]) for c, t in ((first, a), (second, b)) if n >= t]
        names = sorted([first, second])
        return plain, boxes, "Two squares appear during the video. Which color appeared first?", names, names.index(first)
    if kind == "brief":
        there = i % 2 == 0
        t = rng.randrange(8, 70)
        def boxes(n):
            out = [(20 + 240 * n // (FRAMES - 1), 130, 30, COLORS["blue"])]
            if there and t <= n < t + 3:
                out.append((140, 40, 40, COLORS["red"]))
            return out
        return plain, boxes, "Did a red square appear at any moment of the video?", ["yes", "no"], 0 if there else 1
    if kind == "flash_order":
        first, second = rng.sample(["red", "green", "white"], 2)
        a = rng.randrange(6, 30)
        b = rng.randrange(a + 12, 72)
        def boxes(n):
            return [(x, 70, 40, COLORS[c]) for c, t, x in ((first, a, 140), (second, b, 140)) if t <= n < t + 3]
        names = sorted([first, second])
        return plain, boxes, "Two colored squares flash briefly, one after the other. Which color flashed first?", names, names.index(first)
    if kind == "backgrounds":
        total = 2 + i % 4
        colors = rng.sample(["red", "green", "blue", "yellow", "purple"], total)
        cuts = [0]
        while len(cuts) < total or min(b - a for a, b in zip(cuts, [*cuts[1:], FRAMES])) < 6:
            cuts = [0, *sorted(rng.sample(range(6, 74), total - 1))]
        background = lambda n: COLORS[colors[sum(n >= c for c in cuts) - 1]]
        return background, lambda n: [], "How many different background colors were shown during the video?", ["2", "3", "4", "5"], total - 2
    if kind == "return":
        back = i % 2 == 0
        peak = rng.randrange(30, 50)
        def boxes(n):
            if back:
                x = 30 + 220 * (n / peak if n <= peak else (FRAMES - 1 - n) / (FRAMES - 1 - peak))
            else:
                x = 30 + 220 * min(n / peak, 1)
            return [(int(x), y, 40, COLORS["white"])]
        return plain, boxes, "Did the square end the video back where it started?", ["yes", "no"], 0 if back else 1
    if kind == "flash_count":
        total = 1 + i % 3
        starts = [rng.randrange(8 + 24 * k, 22 + 24 * k) for k in range(total)]
        def boxes(n):
            return [(140, 70, 40, COLORS["white"])] if any(s <= n < s + 3 for s in starts) else []
        return plain, boxes, "How many separate times did a white square flash?", ["1", "2", "3"], total - 1
    raise ValueError(kind)


KINDS = ("direction", "size", "order", "brief", "flash_order", "backgrounds", "return", "flash_count")


def prepare(work, background=None):
    """background "r,g,b" replaces the clips' gray (added after the pre-registered run)."""
    global GRAY
    if background:
        GRAY = tuple(int(v) for v in background.split(","))
    work = Path(work)
    work.mkdir(parents=True)
    requests, truth = [], {}
    for kind in KINDS:
        for i in range(PER_TYPE):
            name = f"{kind}-{i}"
            background, boxes, question, options, right = clip(kind, i, random.Random(name))
            video = work / f"{name}.mp4"
            render(video, background, boxes)
            ask = (question + "\n" + "\n".join(f"{'ABCD'[k]}) {o}" for k, o in enumerate(options))
                   + "\nAnswer with the letter only.")
            truth[name] = {"kind": kind, "answer": "ABCD"[right], "options": len(options)}
            still = work / "single" / f"{name}.png"
            still.parent.mkdir(exist_ok=True)
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-vf",
                            f"select=eq(n\\,{FRAMES // 2})", "-frames:v", "1", str(still)], check=True)
            requests.append({"id": f"single/{name}", "images": [f"single/{name}.png"],
                             "prompt": "This image is one frame taken from the middle of an 8 second video.\n" + ask})
            for how in ("uniform", "change"):
                package = encode(video, work / how / name, select=how, origin="generated", package_id=name)
                manifest = json.loads((package / "manifest.json").read_text())
                tiles = manifest["sheets"]["overview"]["tiles"]
                shutil.rmtree(package / "media")  # the model never sees the source
                frames = [f"{how}/{name}/images/{t['sample']}.png" for t in tiles]
                requests.append({"id": f"frames_{how}/{name}", "images": frames,
                                 "prompt": f"These {len(frames)} images are frames from an 8 second video, in time order.\n" + ask})
                requests.append({"id": f"sheet_{how}/{name}", "images": [f"{how}/{name}/images/overview.png"],
                                 "prompt": "This image is a contact sheet of frames from an 8 second video, read left to "
                                           "right, then top to bottom. Its manifest:\n"
                                           + (package / "text/overview.txt").read_text() + "\n" + ask})
    (work / "requests.json").write_text(json.dumps(requests, indent=1) + "\n")
    (work / "truth.json").write_text(json.dumps(truth, indent=1) + "\n")
    print(f"{len(truth)} clips, {len(requests)} requests in {work}")


def sign_test(a, b):
    """Exact two-sided McNemar test on paired right/wrong lists."""
    plus = sum(x and not y for x, y in zip(a, b))
    minus = sum(y and not x for x, y in zip(a, b))
    n = plus + minus
    p = min(1.0, 2 * sum(comb(n, k) for k in range(min(plus, minus) + 1)) / 2 ** n) if n else 1.0
    return plus, minus, p


def score(work, answers_path):
    truth = json.loads((Path(work) / "truth.json").read_text())
    answers = json.loads(Path(answers_path).read_text())
    right, unparsed = {}, 0
    for condition in CONDITIONS:
        right[condition] = []
        for name, item in truth.items():
            found = re.match(r"\W*([ABCD])\b", answers[f"{condition}/{name}"])
            unparsed += not found
            right[condition].append(bool(found) and found[1] == item["answer"])
    names = list(truth)
    chance = sum(1 / t["options"] for t in truth.values()) / len(truth)
    print(f"questions {len(names)}, chance {chance:.3f}, unparsed answers {unparsed}")
    print(f"{'type':14}" + "".join(f"{c:>16}" for c in CONDITIONS))
    for kind in (*KINDS, "ALL"):
        rows = [i for i, n in enumerate(names) if kind in ("ALL", truth[n]["kind"])]
        print(f"{kind:14}" + "".join(f"{sum(right[c][i] for i in rows):>13}/{len(rows):<2}" for c in CONDITIONS))
    for a, b in (("sheet_change", "single"), ("sheet_change", "frames_change"),
                 ("sheet_uniform", "frames_uniform"), ("sheet_change", "sheet_uniform"),
                 ("frames_change", "frames_uniform")):
        plus, minus, p = sign_test(right[a], right[b])
        print(f"{a} vs {b}: only first right {plus}, only second right {minus}, p={p:.4f}")


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    {"prepare": prepare, "score": score}[command](*args)

#!/usr/bin/env python3
"""Text-depth study (PREREG-stage01.md).
python3 -B stage01.py prepare WORK [SUPPORT] | sheet WORK | score WORK answers.json

SUPPORT is the matcher's colour support: 0 for the plain census matcher that the reported study
used, absent for the current default in stereo.py. The value used is written into truth.json."""
import json
import random
import re
import sys
from multiprocessing import Pool
from pathlib import Path

import evaluate as E
import render as R
import stereo as S
from evaluate import write_png

SETS = {"s0": range(8, 16), "s1": range(16, 24)}  # new seeds; prototype used 0-7
CLOSER = " Which point is closer to the camera? Answer with the letter A or B only."
PROMPTS = {
    "s0": {
        "tile": ("This is a depth map: brighter means closer to the camera, red means unknown. Two points are marked"
                 " with rings, labelled A and B; read the depth inside each ring." + CLOSER),
        "text_true": "Two points are labelled A and B. Distance from the camera: {true}." + CLOSER,
        "text_matched": "Two points are labelled A and B. Distance from the camera: {matched}." + CLOSER,
    },
    "s1": {
        "image": ("This is a rendered 3D scene. Two points are marked with rings, labelled A and B." + CLOSER),
        "image_true": ("This is a rendered 3D scene. Two points are marked with rings, labelled A and B. Distance from"
                       " the camera: {true}." + CLOSER),
        "image_matched": ("This is a rendered 3D scene. Two points are marked with rings, labelled A and B. Distance from"
                          " the camera: {matched}." + CLOSER),
    },
}


def ring(rgb, points):
    """Ring only: nothing is drawn within 7 px of the point. The letter sits in a box beside the ring."""
    out = bytearray(rgb)
    def put(x, y, c):
        if 0 <= x < R.W and 0 <= y < R.H:
            out[(y * R.W + x) * 3:(y * R.W + x) * 3 + 3] = bytes(c)
    for letter, (px, py) in points.items():
        for dy in range(-12, 13):
            for dx in range(-12, 13):
                d = dx * dx + dy * dy
                if 64 <= d <= 144:
                    put(px + dx, py + dy, (0, 0, 0) if d > 100 else (255, 255, 255))
        cy = py - 23 if py >= 33 else py + 23
        for dy in range(-9, 10):
            for dx in range(-7, 8):
                put(px + dx, cy + dy, (255, 255, 255))
        for j, row in enumerate(E.FONT[letter]):
            for i, bit in enumerate(row):
                if bit == "1":
                    for a in (0, 1):
                        for b in (0, 1):
                            put(px - 5 + 2 * i + a, cy - 7 + 2 * j + b, (0, 0, 0))
    return bytes(out)


def metres(z):
    return "unknown" if z is None else f"{z:.1f} m" if z < 9.95 else f"{z:.0f} m"


def item(job):
    work, stage, kind, index, twin, support = job
    ident = f"{stage}-{kind}-{index}-{twin}"
    objects, marks = R.scene(kind, index, twin)
    if random.Random(f"ab-{kind}-{index}").random() < 0.5:  # same for both twins
        marks = {"A": marks["B"], "B": marks["A"]}
    left, zl, ids = R.render(objects, 0.0)
    right, _, _ = R.render(objects, R.BASELINE)
    disp = S.match(left, right, R.W, R.H, support)
    points = {k: E.pick(ids, marks[k]) for k in "AB"}
    true = {k: E.window(zl, *points[k]) for k in "AB"}
    matched = {}
    for k in "AB":
        d = E.window(disp, *points[k])
        matched[k] = None if d is None else R.F * R.BASELINE / max(d, 0.5)
    (work / f"{ident}-image.png").write_bytes(write_png(R.W, R.H, ring(left, points), 9))
    tile = ring(S.depth_tile(disp), points)
    (work / f"{ident}-tile.png").write_bytes(write_png(R.W, R.H, tile, 9))
    (work / f"{ident}-tile.rgb").write_bytes(tile)
    text = {n: ", ".join(f"{k}: {metres(v[k])}" for k in "AB") for n, v in (("true", true), ("matched", matched))}
    # what the numbers in the text support on their own (None: a tie or an unknown)
    numeric = {}
    for n, v in (("true", true), ("matched", matched)):
        a, b = (None if v[k] is None else float(metres(v[k])[:-2]) for k in "AB")
        numeric[n] = None if a is None or b is None or a == b else ("A" if a < b else "B")
    return ident, dict(stage=stage, kind=kind, answer=min("AB", key=true.get), text=text, numeric=numeric,
                       matcher_support=support)


def prepare(work, support=S.SUPPORT):
    work.mkdir(parents=True, exist_ok=True)
    jobs = [(work, s, k, i, t, support) for s in SETS for k in R.KINDS for i in SETS[s] for t in (0, 1)]
    with Pool() as pool:
        truth = dict(pool.map(item, jobs, chunksize=1))
    (work / "truth.json").write_text(json.dumps(truth, indent=1))
    for stage, conditions in PROMPTS.items():
        reqs = []
        for ident, v in truth.items():
            if v["stage"] != stage:
                continue
            for c, p in conditions.items():
                images = [f"{ident}-tile.png"] if c == "tile" else [f"{ident}-image.png"] if stage == "s1" else []
                reqs.append(dict(id=f"{ident}|{c}", prompt=p.format(**v["text"]), images=images))
        (work / f"requests-{stage}.json").write_text(json.dumps(reqs))


def sheet(work):
    """16 stage-0 depth tiles (4 per kind, one twin per layout) in a 4x4 sheet, for a blind reading.
    Prints nothing that identifies the answers; the order is saved to sheet.json."""
    rng = random.Random("sheet")
    ids = [f"s0-{k}-{i}-{rng.randrange(2)}" for k in R.KINDS for i in rng.sample(list(SETS["s0"]), 4)]
    rng.shuffle(ids)
    tiles = [(work / f"{i}-tile.rgb").read_bytes() for i in ids]
    gap = 8
    w, h = 4 * R.W + 3 * gap, 4 * R.H + 3 * gap
    out = bytearray(bytes((0, 0, 255)) * (w * h))
    for n, rgb in enumerate(tiles):
        ox, oy = (n % 4) * (R.W + gap), (n // 4) * (R.H + gap)
        for y in range(R.H):
            at = ((oy + y) * w + ox) * 3
            out[at:at + R.W * 3] = rgb[y * R.W * 3:(y + 1) * R.W * 3]
    (work / "sheet.png").write_bytes(write_png(w, h, bytes(out), 9))
    (work / "sheet.json").write_text(json.dumps(ids))


def score(work, answers_path):
    truth = json.loads((work / "truth.json").read_text())
    answers = json.loads(Path(answers_path).read_text())
    stage = next(iter(answers)).split("-")[0]
    items = {i: v for i, v in truth.items() if v["stage"] == stage}
    right = {}
    for c in PROMPTS[stage]:
        got = {}
        for i in items:
            m = re.match(r"\W*([AB])\b", answers[f"{i}|{c}"])
            got[i] = m.group(1) if m else "other"
        right[c] = {i: got[i] == v["answer"] for i, v in items.items()}
        dist = {k: sum(g == k for g in got.values()) for k in ("A", "B", "other")}
        by = "  ".join(f"{k} {sum(right[c][i] for i, v in items.items() if v['kind'] == k)}/16" for k in R.KINDS)
        print(f"{stage} {c:14} {sum(right[c].values()):2}/64  answered {dist}  | {by}")
    for n in ("true", "matched"):
        print(f"{stage} numbers alone, {n}: {sum(v['numeric'][n] == v['answer'] for v in items.values())}/64")
    if stage == "s1":
        for c in ("image_true", "image_matched"):
            a = sum(right[c][i] and not right["image"][i] for i in items)
            b = sum(right["image"][i] and not right[c][i] for i in items)
            print(f"{c} vs image: {a}/{b}  p={E.mcnemar(a, b):.3g}")
    print(f"truth balance: A correct {sum(v['answer'] == 'A' for v in items.values())}/64")


if __name__ == "__main__":
    work = Path(sys.argv[2]).resolve()
    {"prepare": lambda: prepare(work, *map(float, sys.argv[3:4])), "sheet": lambda: sheet(work), "score": lambda: score(work, sys.argv[3])}[sys.argv[1]]()

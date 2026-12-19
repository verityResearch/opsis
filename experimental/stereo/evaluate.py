#!/usr/bin/env python3
"""python3 -B evaluate.py prepare WORK [SUPPORT] | score WORK answers.json

SUPPORT is the matcher's colour support: 0 for the plain census matcher that the reported model
study used, absent for the current default in stereo.py. The value used is written to stereo.json."""
import array
import json
import re
import sys
import zlib
from math import comb
from multiprocessing import Pool
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from opsis import write_png  # noqa: E402
import render as R  # noqa: E402
import stereo as S  # noqa: E402

BASES = 8
CONDITIONS = ("single", "pair", "diff", "depth", "depth_unmarked")
ASK = (" Two points are marked A and B in the first image. Which point is on the surface that is"
       " closer to the camera? Answer with the letter A or B only.")
PROMPTS = {
    "single": "This is a rendered 3D scene.",
    "pair": "These two images are the left-eye view and then the right-eye view of the same 3D scene at the same instant.",
    "diff": ("The first image is a view of a rendered 3D scene. The second is the pixel-wise difference between it and a"
             " view taken from slightly to the right: nearer surfaces shift more between the two views."),
    "depth": ("The first image is a view of a rendered 3D scene. The second is its depth map, pixel for pixel, with the"
              " same two points marked: brighter means closer to the camera, red means unknown."),
    "depth_unmarked": ("The first image is a view of a rendered 3D scene. The second is its depth map, pixel for pixel:"
                       " brighter means closer to the camera, red means unknown."),
}
FONT = {"A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
        "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110")}


def mark(rgb, points):
    out = bytearray(rgb)
    def put(x, y, c):
        if 0 <= x < R.W and 0 <= y < R.H:
            out[(y * R.W + x) * 3:(y * R.W + x) * 3 + 3] = bytes(c)
    for letter, (px, py) in points.items():
        for dy in range(-11, 12):
            for dx in range(-11, 12):
                d = dx * dx + dy * dy
                if d <= 121:
                    put(px + dx, py + dy, (0, 0, 0) if d > 81 else (255, 255, 255))
        for j, row in enumerate(FONT[letter]):
            for i, bit in enumerate(row):
                if bit == "1":
                    for a in (0, 1):
                        for b in (0, 1):
                            put(px - 5 + 2 * i + a, py - 7 + 2 * j + b, (0, 0, 0))
    return bytes(out)


def pick(ids, name):
    """Visible pixel of `name`, 4 px clear of anything else, nearest the visible centroid."""
    pts = [(p % R.W, p // R.W) for p, n in enumerate(ids) if n == name]
    cx, cy = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
    for x, y in sorted(pts, key=lambda q: (q[0] - cx) ** 2 + (q[1] - cy) ** 2):
        if 12 <= x < R.W - 12 and 12 <= y < R.H - 12 and all(
                ids[(y + j) * R.W + x + i] == name for j in range(-4, 5) for i in range(-4, 5)):
            return x, y
    raise ValueError(f"no clear pixel on {name}")


def window(values, x, y):
    v = [values[(y + j) * R.W + x + i] for j in range(-4, 5) for i in range(-4, 5)]
    v = [a for a in v if a is not None]
    return median(v) if v else None


def item(job):
    work, kind, index, twin, support = job
    ident = f"{kind}-{index}-{twin}"
    objects, marks = R.scene(kind, index, twin)
    left, zl, ids = R.render(objects, 0.0)
    right, zr, _ = R.render(objects, R.BASELINE)
    disp = S.match(left, right, R.W, R.H, support)
    points = {k: pick(ids, v) for k, v in marks.items()}
    answer = min(points, key=lambda k: zl[points[k][1] * R.W + points[k][0]])

    fb = R.F * R.BASELINE
    stats = dict(visible=0, known=0, bad1=0, bad2=0, occluded=0, occluded_unknown=0, known_occluded=0, total=R.W * R.H)
    rel = []
    for p, z in enumerate(zl):
        x, y = p % R.W, p // R.W
        true = fb / z
        xr = round(x - true)
        hidden = xr < 0 or zr[y * R.W + xr] < z * 0.97
        d = disp[p]
        if hidden:
            stats["occluded"] += 1
            stats["occluded_unknown"] += d is None
            stats["known_occluded"] += d is not None
            continue
        stats["visible"] += 1
        if d is None:
            continue
        stats["known"] += 1
        stats["bad1"] += abs(d - true) > 1
        stats["bad2"] += abs(d - true) > 2
        rel.append(abs(fb / max(d, 0.5) - z) / z)
    stats["median_rel_depth_error"] = median(rel)

    da, db = window(disp, *points["A"]), window(disp, *points["B"])
    algo = None if da is None or db is None else ("A" if da > db else "B")

    tile = S.depth_tile(disp)
    diff = bytes(abs(a - b) for a, b in zip(left, right))
    for name, data in (("left", left), ("marked", mark(left, points)), ("right", right), ("diff", diff),
                       ("depth", mark(tile, points)), ("depthplain", tile)):
        (work / f"{ident}-{name}.png").write_bytes(write_png(R.W, R.H, data, 9))
    raw = array.array("H", (0 if d is None else max(1, round(d * 256)) for d in disp))
    (work / f"{ident}-disparity.u16z").write_bytes(zlib.compress(raw.tobytes(), 9))
    return ident, dict(kind=kind, base=f"{kind}-{index}", twin=twin, points=points, answer=answer,
                       algorithm=algo, stats=stats, left_crc=zlib.crc32(left))


def prepare(work, support=S.SUPPORT):
    work.mkdir(parents=True, exist_ok=True)
    jobs = [(work, k, i, t, support) for k in R.KINDS for i in range(BASES) for t in (0, 1)]
    with Pool() as pool:
        truth = dict(pool.map(item, jobs, chunksize=1))
    requests = []
    for ident in truth:
        for c in CONDITIONS:
            second = {"single": [], "pair": ["right"], "diff": ["diff"], "depth": ["depth"],
                      "depth_unmarked": ["depthplain"]}[c]
            requests.append(dict(id=f"{ident}|{c}", prompt=PROMPTS[c] + ASK,
                                 images=[f"{ident}-{n}.png" for n in ["marked"] + second]))
    (work / "requests.json").write_text(json.dumps(requests))
    sidecar = dict(format="opsis-stereo-sidecar/0", width=R.W, height=R.H, focal_px=R.F, baseline=R.BASELINE,
                   dominant_eye="left", matcher_support=support, disparity_file="<id>-disparity.u16z: zlib, uint16 LE, pixels*256, 0 = unknown",
                   depth_tile="gray = disparity*255/%d, red = unknown" % S.MAXD, items=truth)
    (work / "stereo.json").write_text(json.dumps(sidecar, indent=1))


def mcnemar(a, b):
    n, k = a + b, min(a, b)
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def score(work, answers_path):
    items = json.loads((work / "stereo.json").read_text())["items"]
    answers = json.loads(Path(answers_path).read_text())
    print("DEPTH vs truth (non-occluded pixels unless said)")
    for kind in R.KINDS + (None,):
        rows = [v["stats"] for v in items.values() if kind in (None, v["kind"])]
        s = {k: sum(r[k] for r in rows) for k in rows[0]}
        print(f"  {kind or 'ALL':7} coverage {s['known']/s['visible']:.1%}  bad>1px {s['bad1']/s['known']:.1%}"
              f"  bad>2px {s['bad2']/s['known']:.1%}  median rel depth err {median(r['median_rel_depth_error'] for r in rows):.2%}"
              f"  occluded {s['occluded']/s['total']:.1%} of image, marked unknown {s['occluded_unknown']/max(1,s['occluded']):.1%}")
    right = {}
    for c in CONDITIONS:
        right[c] = {}
        for ident, v in items.items():
            m = re.match(r"\W*([AB])\b", answers[f"{ident}|{c}"])
            right[c][ident] = bool(m) and m.group(1) == v["answer"]
    right["algorithm (no VLM)"] = {i: v["algorithm"] == v["answer"] for i, v in items.items()}
    print(f"QUESTIONS correct of {len(items)} (chance {len(items)//2})")
    for c, r in right.items():
        by = "  ".join(f"{k} {sum(r[i] for i in r if items[i]['kind'] == k)}/{2*BASES}" for k in R.KINDS)
        extra = ""
        if c in CONDITIONS:
            said_a = sum(answers[f"{i}|{c}"].strip().startswith("A") for i in items)
            extra = f"  (said A {said_a})"
        print(f"  {c:20} {sum(r.values()):3}  | {by}{extra}")
    print("PAIRED exact McNemar (x only right / y only right)")
    for x, y in (("depth", "single"), ("depth", "pair"), ("pair", "single"), ("diff", "single"),
                 ("diff", "pair"), ("depth_unmarked", "single"), ("depth_unmarked", "depth")):
        a = sum(right[x][i] and not right[y][i] for i in items)
        b = sum(right[y][i] and not right[x][i] for i in items)
        print(f"  {x} vs {y}: {a}/{b}  p={mcnemar(a, b):.3g}")
    crc = {}
    for v in items.values():
        crc.setdefault(v["base"], set()).add(v["left_crc"])
    print(f"twin left images byte-identical: {sum(len(s) == 1 for s in crc.values())}/{len(crc)}")


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare(Path(sys.argv[2]).resolve(), *map(float, sys.argv[3:4]))
    else:
        score(Path(sys.argv[2]), sys.argv[3])

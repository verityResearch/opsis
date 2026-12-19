#!/usr/bin/env python3
"""See-through matching, plain census against the colour-masked window (PREREG-seethrough.md).
python3 -B seethrough.py [FIRST_SEED [COUNT]]"""
import sys
from collections import Counter
from multiprocessing import Pool

import evaluate as E
import render as R
import stereo as S

FB = R.F * R.BASELINE


def picks(ids, marks):
    try:
        return {k: E.pick(ids, v) for k, v in marks.items()}
    except (ValueError, ZeroDivisionError):  # no clear pixel, or the object is not seen at all
        return None


def points(disp, depth, pts):
    """Per marked point: right (within 1 px of disparity), wrong or unknown; and whether the pair is ordered."""
    out, found, true = Counter(), {}, {}
    for k, (x, y) in pts.items():
        d, z = E.window(disp, x, y), E.window(depth, x, y)
        found[k], true[k] = d, z
        out["unknown" if d is None else "right" if abs(d - FB / z) <= 1 else "wrong"] += 1
    out["pairs"] = 1
    # Equal measured disparities order nothing: a tie is not credited whichever point is nearer.
    out["ordered"] = (None not in found.values() and found["A"] != found["B"]
                      and (found["A"] > found["B"]) == (true["A"] < true["B"]))
    return out


def item(job):
    kind, index, twin = job
    objects, marks = R.scene(kind, index, twin)
    left, depth, ids = R.render(objects, 0.0)
    right, depth_r, ids_r = R.render(objects, R.BASELINE)
    shift = [p % R.W - round(FB / z) for p, z in enumerate(depth)]
    row = [p - p % R.W for p in range(len(depth))]
    both = [n if x >= 0 and ids_r[row[p] + x] == n else None for p, (n, x) in enumerate(zip(ids, shift))]
    left_only, both_eyes = picks(ids, marks), picks(both, marks)
    results = []
    for support in (0, S.SUPPORT):
        disp = S.match(left, right, R.W, R.H, support)
        s = Counter()
        for p, (z, x, d) in enumerate(zip(depth, shift, disp)):
            if x < 0 or depth_r[row[p] + x] < z * 0.97:  # hidden from the right eye
                s["hidden"] += 1
                s["hidden_unknown"] += d is None
                continue
            behind = kind == "sheet" and ids[p] != "sheet"
            bad = d is not None and abs(d - FB / z) > 1
            s["visible"] += 1
            s["known"] += d is not None
            s["bad"] += bad
            s["behind"] += behind
            s["behind_known"] += behind and d is not None
            s["behind_bad"] += behind and bad
        results.append((s, points(disp, depth, left_only) if left_only else Counter(),
                        points(disp, depth, both_eyes) if both_eyes else Counter()))
    return kind, results


def main(first=200, count=16):
    jobs = [(k, i, t) for k in R.KINDS for i in range(first, first + count) for t in (0, 1)]
    with Pool() as pool:
        rows = pool.map(item, jobs, chunksize=1)
    print(f"layouts {first}-{first + count - 1}, {len(jobs)} pairs")
    for n, name in enumerate(("plain census", f"colour-masked (support {S.SUPPORT})")):
        print(name)
        for kind in R.KINDS:
            mine = [r[n] for k, r in rows if k == kind]
            s, one, two = (sum((m[i] for m in mine), Counter()) for i in range(3))
            line = (f"  {kind:7} visible: known {s['known'] / s['visible']:.1%}, >1px {s['bad'] / s['known']:.2%}"
                    f" | hidden marked unknown {s['hidden_unknown'] / s['hidden']:.1%}")
            if s["behind"]:
                line += (f" | seen through sheet: known {s['behind_known'] / s['behind']:.1%},"
                         f" >1px {s['behind_bad'] / s['behind_known']:.2%}")
            for label, c in (("picked in left eye", one), ("visible to both", two)):
                line += (f"\n          points {label}: right {c['right']}, wrong {c['wrong']},"
                         f" unknown {c['unknown']}; pairs ordered {c['ordered']}/{c['pairs']}")
            print(line)


if __name__ == "__main__":
    main(*map(int, sys.argv[1:3]))

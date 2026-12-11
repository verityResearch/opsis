#!/usr/bin/env python3
"""Post-hoc diagnostic (not pre-registered): the depth tile ALONE. python3 -B posthoc.py WORK [answers.json]"""
import json
import sys
from pathlib import Path

PROMPTS = {
    "tile_closer": ("This is a depth map: brighter means closer to the camera, red means unknown. Two points are marked"
                    " A and B. Which point is closer to the camera? Answer with the letter A or B only."),
    "tile_brighter": ("Two points are marked A and B. Is the gray area around point A or around point B brighter?"
                      " Answer with the letter A or B only."),
}
work = Path(sys.argv[1])
items = json.loads((work / "stereo.json").read_text())["items"]
if len(sys.argv) == 2:
    (work / "posthoc.json").write_text(json.dumps(
        [dict(id=f"{i}|{c}", prompt=p, images=[f"{i}-depth.png"]) for i in items for c, p in PROMPTS.items()]))
else:
    answers = json.loads(Path(sys.argv[2]).read_text())
    for c in PROMPTS:
        got = {i: answers[f"{i}|{c}"].strip()[:1] for i in items}
        print(f"{c}: {sum(got[i] == v['answer'] for i, v in items.items())}/{len(items)}"
              f"  (said A {sum(g == 'A' for g in got.values())})")

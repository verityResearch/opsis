#!/usr/bin/env python3
"""Second study of sheets and frame selection (PREREG-confirm.md): new clips, controls, per-item results.

    python3 -B confirm.py prepare WORKDIR [CLIPS_PER_TYPE]   # clips, packages, requests.json, truth.json
    (answer WORKDIR/requests.json with a model; some requests have no image)
    python3 -B confirm.py score WORKDIR ANSWERS.json [ENVIRONMENT.json]   # prints tables, writes results.json

Standard library plus FFmpeg. Everything is seeded, so `prepare` is repeatable. The clips come from
the generator of the first study (evaluate.py) under new seeds; nothing in that file is changed.
"""

import hashlib
import json
from math import comb, sqrt
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys

import evaluate as E

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "spec" / "roamv"))
from encode import encode  # noqa: E402

PER_TYPE = 20
FIRST = 100                      # clip indexes 100, 101, ...; the first study used 0 to 5
BACKGROUND = (20, 20, 24)        # not the sheet's own gap colour, so tile edges can be seen
ABSTAIN = "cannot be determined from what is shown"
SELECTIONS = ("uniform", "change", "binned", "segments")
CONDITIONS = (
    "blind", "single", "frames_random",
    "frames_uniform", "frames_change", "frames_binned", "frames_segments", "frames_change_shuffled",
    "sheet_uniform", "sheet_change", "sheet_segments", "sheet_change_notext", "text_change",
)
PRIMARY = (("frames_change", "frames_uniform"), ("sheet_change", "frames_change"))
SECONDARY = (
    ("sheet_uniform", "frames_uniform"), ("frames_uniform", "single"), ("frames_change", "frames_random"),
    ("frames_binned", "frames_uniform"), ("frames_segments", "frames_uniform"),
    ("frames_change", "frames_change_shuffled"), ("sheet_change", "sheet_change_notext"),
    ("sheet_change", "text_change"), ("sheet_segments", "frames_segments"), ("single", "blind"),
)
# Which frames each condition shows, for the count of what those frames can support.
SHOWS = {"single": "single", "frames_random": "random", "frames_uniform": "uniform", "frames_change": "change",
         "frames_binned": "binned", "frames_segments": "segments", "sheet_uniform": "uniform",
         "sheet_change": "change", "sheet_segments": "segments", "sheet_change_notext": "change"}
LETTERS = "ABCDE"


def seed(kind, i):
    return f"confirm-{kind}-{i}"


def opaque(kind, i):
    """A clip's name as the model may see it: nothing of its type, index or answer."""
    return "c" + hashlib.sha256(seed(kind, i).encode()).hexdigest()[:10]


def supported(kind, background, boxes, options, shown):
    """The option that the frames `shown` (ordinals, in time order) give positive evidence for, or None.

    The reading rules are fixed here, before any model run: a direction or size from the first and
    last frame shown; an order from a frame that shows one square alone, or both flashes in turn; a
    count from the distinct backgrounds or separate flashes shown; a brief square only when shown.
    """
    name = {rgb: colour for colour, rgb in E.COLORS.items()}
    if kind in ("direction", "size"):
        column = 0 if kind == "direction" else 2
        a, b = boxes(shown[0])[0][column], boxes(shown[-1])[0][column]
        return None if a == b else (0 if b > a else 1)
    if kind == "order":
        for n in shown:
            visible = [name[box[3]] for box in boxes(n)]
            if len(visible) == 1:
                return options.index(visible[0])
        return None
    if kind == "brief":
        return 0 if any(box[3] == E.COLORS["red"] for n in shown for box in boxes(n)) else None
    if kind == "flash_order":
        seen = []
        for n in shown:
            seen += [name[box[3]] for box in boxes(n) if name[box[3]] not in seen]
        return options.index(seen[0]) if len(seen) == 2 else None
    if kind == "backgrounds":
        distinct = len({background(n) for n in shown})
        return distinct - 2 if distinct >= 2 else None
    if kind == "return":
        a, b = boxes(shown[0])[0][0], boxes(shown[-1])[0][0]
        return None if len(shown) < 2 else (0 if abs(a - b) < 3 else 1)
    if kind == "flash_count":
        flashes, lit = 0, False
        for n in shown:
            now = bool(boxes(n))
            flashes += now and not lit
            lit = now
        return flashes - 1 if flashes else None
    raise ValueError(kind)


def stills(video, ordinals, pattern):
    """Write the given frames of a constant-size clip as PNG files; returns their paths in order."""
    pattern.parent.mkdir(parents=True, exist_ok=True)
    choose = "+".join(f"eq(n\\,{n})" for n in ordinals)
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-vf", f"select='{choose}'",
                    "-fps_mode", "passthrough", str(pattern)], check=True)
    return [Path(str(pattern) % (at + 1)) for at in range(len(ordinals))]


def prepare(work, per_type=PER_TYPE):
    work = Path(work)
    work.mkdir(parents=True)
    E.GRAY = BACKGROUND
    requests, truth = [], {}

    def ask_for(question, shown_options):
        return (question + "\n" + "\n".join(f"{LETTERS[k]}) {o}" for k, o in enumerate(shown_options))
                + "\nAnswer with the letter only.")

    def add(condition, name, prompt, images=()):
        requests.append({"id": f"{condition}/{name}", "images": [str(Path(p).relative_to(work)) for p in images],
                         "prompt": prompt})

    for kind in E.KINDS:
        for i in range(FIRST, FIRST + int(per_type)):
            name = opaque(kind, i)
            background, boxes, question, options, right = E.clip(kind, i, random.Random(seed(kind, i)))
            order = list(range(len(options)))
            random.Random("options-" + seed(kind, i)).shuffle(order)
            shown_options = [options[k] for k in order] + [ABSTAIN]
            ask = ask_for(question, shown_options)
            video = work / "clips" / f"{name}.mp4"
            video.parent.mkdir(exist_ok=True)
            E.render(video, background, boxes)

            frames = {"single": [E.FRAMES // 2],
                      "random": sorted(random.Random("random-" + seed(kind, i)).sample(range(E.FRAMES), 4))}
            (single,) = stills(video, frames["single"], work / "single" / f"{name}-%d.png")
            add("blind", name, "A question about an 8 second video. The video is not shown.\n" + ask)
            add("single", name, "This image is one frame taken from the middle of an 8 second video.\n" + ask, [single])
            loose = stills(video, frames["random"], work / "random" / f"{name}-%d.png")
            add("frames_random", name,
                f"These {len(loose)} images are frames from an 8 second video, in time order.\n" + ask, loose)
            for how in SELECTIONS:
                package = encode(video, work / how / name, select=how, origin="generated", package_id=name)
                manifest = json.loads((package / "manifest.json").read_text())
                tiles = manifest["sheets"]["overview"]["tiles"]
                frames[how] = [int(manifest["samples"][t["sample"]]["native"]["ordinal"]) for t in tiles]
                shutil.rmtree(package / "media")  # the model never sees the source through a package
                loose = [package / "images" / f"{t['sample']}.png" for t in tiles]
                told = f"These {len(loose)} images are frames from an 8 second video, in time order.\n" + ask
                add(f"frames_{how}", name, told, loose)
                if how in ("uniform", "change", "segments"):
                    sheet = ("This image is a contact sheet of frames from an 8 second video, read left to "
                             "right, then top to bottom.")
                    text = (package / "text" / "overview.txt").read_text()
                    add(f"sheet_{how}", name, sheet + " Its manifest:\n" + text + "\n" + ask,
                        [package / "images" / "overview.png"])
                if how == "change":
                    add("sheet_change_notext", name, sheet + "\n" + ask, [package / "images" / "overview.png"])
                    add("text_change", name, "A contact sheet was made of frames from an 8 second video. The "
                        "image is not shown. Its manifest:\n" + text + "\n" + ask)
                    mixed = list(loose)
                    shuffler = random.Random("shuffle-" + seed(kind, i))
                    while mixed == loose and len(set(loose)) > 1:
                        shuffler.shuffle(mixed)
                    add("frames_change_shuffled", name, told, mixed)
            truth[name] = {
                "kind": kind, "index": i, "answer": LETTERS[order.index(right)],
                "abstain": LETTERS[len(options)], "options": len(options), "option_order": order,
                "frames": frames,
                "shown": {which: supported(kind, background, boxes, options, ordinals) == right
                          for which, ordinals in frames.items()}}
    (work / "requests.json").write_text(json.dumps(requests, indent=1) + "\n")
    (work / "truth.json").write_text(json.dumps(truth, indent=1) + "\n")
    print(f"{len(truth)} clips, {len(requests)} requests in {work}")


def midp(first_only, second_only):
    """Two-sided mid-p McNemar test on the two discordant counts."""
    n, k = first_only + second_only, min(first_only, second_only)
    if not n:
        return 1.0
    tail = sum(comb(n, j) for j in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail - comb(n, k) / 2 ** n)


def holm(pvalues):
    """Holm's step-down adjustment, in the order the p-values were given."""
    adjusted, largest = [0.0] * len(pvalues), 0.0
    for rank, at in enumerate(sorted(range(len(pvalues)), key=pvalues.__getitem__)):
        largest = max(largest, min(1.0, (len(pvalues) - rank) * pvalues[at]))
        adjusted[at] = largest
    return adjusted


def wilson(right, total, z=1.959964):
    """95% Wilson score interval for a proportion."""
    if not total:
        return 0.0, 1.0
    p, spread = right / total, z * z / total
    centre = (p + spread / 2) / (1 + spread)
    half = z * sqrt(p * (1 - p) / total + spread / (4 * total)) / (1 + spread)
    return max(0.0, centre - half), min(1.0, centre + half)


def outcome(answer, item):
    """right, abstain, wrong or unparsed for one model answer."""
    found = re.match(r"\W*([A-E])\b", answer)
    if not found or LETTERS.index(found[1]) > item["options"]:
        return "unparsed"
    return "right" if found[1] == item["answer"] else "abstain" if found[1] == item["abstain"] else "wrong"


def score(work, answers_path, environment_path=None):
    work = Path(work)
    truth = json.loads((work / "truth.json").read_text())
    answers = json.loads(Path(answers_path).read_text())
    names = list(truth)
    got = {c: {n: outcome(answers[f"{c}/{n}"], truth[n]) for n in names} for c in CONDITIONS}
    right = {c: [got[c][n] == "right" for n in names] for c in CONDITIONS}
    chance = sum(1 / (t["options"] + 1) for t in truth.values()) / len(truth)
    letters = {letter: sum(t["answer"] == letter for t in truth.values()) for letter in LETTERS}
    print(f"clips {len(names)}; chance with the extra option {chance:.3f}; "
          f"always answering the commonest right letter scores {max(letters.values())}")

    print(f"\n{'condition':24}{'right':>6}{'95% interval':>16}{'abstain':>9}{'wrong':>7}{'unparsed':>10}")
    totals = {}
    for c in CONDITIONS:
        count = {kind: sum(v == kind for v in got[c].values()) for kind in ("right", "abstain", "wrong", "unparsed")}
        low, high = wilson(count["right"], len(names))
        totals[c] = {**count, "interval": [round(low, 4), round(high, 4)]}
        print(f"{c:24}{count['right']:>6}{f'{low:.0%} to {high:.0%}':>16}{count['abstain']:>9}"
              f"{count['wrong']:>7}{count['unparsed']:>10}")

    kinds = list(E.KINDS)
    print("\nright by type\n" + f"{'condition':24}" + "".join(f"{k[:11]:>12}" for k in kinds))
    by_kind = {}
    for c in CONDITIONS:
        by_kind[c] = {k: sum(got[c][n] == "right" for n in names if truth[n]["kind"] == k) for k in kinds}
        print(f"{c:24}" + "".join(f"{by_kind[c][k]:>12}" for k in kinds))

    print("\nwhat the frames can support, and what the model did with it (no model in the first column)")
    print(f"{'condition':24}{'supported':>10}{'right':>8}{'abstain':>9}{'wrong':>7}  |  not supported:"
          f"{'right':>7}{'abstain':>9}{'wrong':>7}")
    evidence = {}
    for c, which in SHOWS.items():
        rows = {flag: [got[c][n] for n in names if truth[n]["shown"][which] is flag] for flag in (True, False)}
        cell = {str(flag): {kind: sum(v == kind or (kind == "wrong" and v == "unparsed") for v in values)
                            for kind in ("right", "abstain", "wrong")} for flag, values in rows.items()}
        evidence[c] = {"supported": len(rows[True]), **cell}
        print(f"{c:24}{len(rows[True]):>10}{cell['True']['right']:>8}{cell['True']['abstain']:>9}"
              f"{cell['True']['wrong']:>7}  |{'':16}{cell['False']['right']:>7}{cell['False']['abstain']:>9}"
              f"{cell['False']['wrong']:>7}")

    def paired(pairs):
        rows = []
        for a, b in pairs:
            only_a = sum(x and not y for x, y in zip(right[a], right[b]))
            only_b = sum(y and not x for x, y in zip(right[a], right[b]))
            rows.append({"first": a, "second": b, "only_first_right": only_a, "only_second_right": only_b,
                         "mid_p": midp(only_a, only_b)})
        return rows

    primary, secondary = paired(PRIMARY), paired(SECONDARY)
    for row, adjusted in zip(primary, holm([row["mid_p"] for row in primary])):
        row["holm"] = adjusted
    print("\nregistered comparisons (mid-p McNemar, two-sided; Holm over the two)")
    for row in primary:
        print(f"  {row['first']} vs {row['second']}: only first right {row['only_first_right']}, only second "
              f"right {row['only_second_right']}, p={row['mid_p']:.4f}, adjusted {row['holm']:.4f}")
    print("other comparisons (not adjusted; exploratory)")
    for row in secondary:
        print(f"  {row['first']} vs {row['second']}: {row['only_first_right']} / {row['only_second_right']}, "
              f"p={row['mid_p']:.4f}")

    results = {
        "clips": len(names), "chance": chance, "right_letters": letters, "totals": totals, "by_type": by_kind,
        "evidence": evidence, "registered": primary, "other": secondary,
        "environment": json.loads(Path(environment_path).read_text()) if environment_path else None,
        "items": {n: {"kind": truth[n]["kind"], "index": truth[n]["index"], "answer": truth[n]["answer"],
                      "answers": {c: answers[f"{c}/{n}"] for c in CONDITIONS},
                      "outcomes": {c: got[c][n] for c in CONDITIONS}} for n in names}}
    (work / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    print(f"\nper-item answers and these tables are in {work / 'results.json'}")
    return results


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    {"prepare": prepare, "score": score}[command](*args)

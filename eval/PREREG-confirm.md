# Second study: protocol (written 2026-12-19, before any model saw the material; not yet run)

**Status.** This file becomes the registration when it is committed. Two things have to be filled in
before a model run, and nothing else below may change after one except under a section headed
Deviations: the second model (see Models), and the commit that holds this file.

## Question

The [first study](PREREG.md) left two things open on generated clips with one 7B model:

1. Frames chosen by visual change did better than frames at uniform times only in reruns made after
   fixes, on clips the fixes were made on (35 and 33 of 48, against 27 and 28). Does that hold on
   new clips?
2. A sheet with its text scored 23 where the same frames sent separately scored 28. Does a sheet
   with its text differ from the same frames sent separately?

## Material

- 160 generated clips, 320x180, 10 fps, 8 s: the 8 question types of the first study, 20 clips each.
  The generator is `evaluate.clip`, unchanged. Clip indexes are 100 to 119 and every seed begins
  with `confirm-`; the first study used indexes 0 to 5 and other seeds. No clip of the first study
  is reused.
- The clips' background is 20,20,24 from the start. The first study found that its original grey
  was the sheet's own gap colour, which hid tile edges.
- A clip's name, as it appears in a package id and so in sheet text, is a hash of its seed. It says
  nothing of the type, the index or the answer. The same name is used in every condition.
- The answer options of each question are in a seeded random order. A last option, "cannot be
  determined from what is shown", is added to every question in every condition.
- No real footage. None with known answers was available when this was written. That is the
  largest limit of this study: every clip comes from one generator with eight templates.

`python3 -B confirm.py prepare WORKDIR` writes the material. Two runs of it gave the same 5,442
files.

## Conditions

Thirteen requests per clip, 2,080 in all. Prompts keep the wording of the first study.

| Condition | What the model is given |
| --- | --- |
| `blind` | The question only |
| `single` | The middle frame |
| `frames_random` | 4 frames at seeded random positions, in time order |
| `frames_uniform`, `frames_change` | The 4 frames of that selection as separate images, told they are in time order |
| `frames_binned`, `frames_segments` | The same for the two newer selections |
| `frames_change_shuffled` | The `frames_change` images in a seeded order that is not time order, with the same words |
| `sheet_uniform`, `sheet_change`, `sheet_segments` | The 2x2 sheet and its full text |
| `sheet_change_notext` | The `sheet_change` image without its text |
| `text_change` | The `sheet_change` text without its image |

The frames of a selection are the ones the encoder chose with `--tiles 4`; frame conditions send
the package's own previews.

## Models

1. Qwen2.5-VL-7B, the fp8 checkpoint of the first study, run by
   `experimental/stereo/vlm_any.py`: the first study's runner with support for requests that have
   no image. Greedy decoding, the same system prompt, one run.
2. A second model: **to be named here before any run.** One model is one reader; the first study's
   results may be properties of that reader.

No condition sends the clip as video. The bundled runner sends stills only. The clips stay in
`WORKDIR/clips`, so a runner that accepts video can add that condition; it would be reported as an
addition, outside the registered comparisons.

Before each run, `python -B environment.py CHECKPOINT > environment.json` records package versions,
the GPU and the SHA-256 of the checkpoint. `score` stores it with the results.

## Measure

An answer is right when its letter is the option that is true of the whole clip. The extra option,
any other letter, and an answer with no leading letter are all not right. `score` prints, for every
condition: the number right with a 95% Wilson interval, the numbers that declined, were wrong and
could not be read, and the number right by type.

`python3 -B confirm.py score WORKDIR ANSWERS.json environment.json` also writes `results.json`,
which holds every answer of every request. That file is published with the results.

## Registered comparisons

Paired on the 160 clips, two-sided mid-p McNemar test, Holm's adjustment over the two, 0.05:

1. `frames_change` against `frames_uniform`.
2. `sheet_change` against `frames_change`.

For each model separately. Every other pair that `score` prints is exploratory and is not adjusted.

Power, computed for 160 pairs before the adjustment (and at the stricter of the two adjusted
levels): for 60% against 75% right, 0.82 to 1.00 (0.73 to 0.99) as the share of clips on which the
two conditions disagree goes from 0.45 down to 0.20. For 60% against 70%, 0.47 to 0.82 (0.36 to
0.75). So a difference of 15 points is likely to be found and one of 10 points may well be missed.
A comparison that is not significant here does not show that the conditions are equal.

## What the frames can support, counted without a model

For each clip and each set of frames, `confirm.supported` applies fixed reading rules to what the
generator drew in exactly those frames: a direction or a size from the first and last frame shown,
an order from a frame that shows one square alone or from both flashes in turn, a count from the
distinct backgrounds or separate flashes shown, a brief square only when it is shown. The table
counts the clips, of 20 per type, on which the frames give that positive evidence for the right
answer. No guess is credited.

| Type | single | random | uniform | change | binned | segments |
| --- | --- | --- | --- | --- | --- | --- |
| direction | 0 | 20 | 20 | 20 | 20 | 20 |
| size | 0 | 20 | 20 | 20 | 20 | 20 |
| order | 10 | 11 | 13 | 20 | 19 | 20 |
| brief | 0 | 0 | 0 | 10 | 6 | 10 |
| flash_order | 0 | 1 | 0 | 20 | 7 | 20 |
| backgrounds | 0 | 3 | 11 | 15 | 12 | 15 |
| return | 0 | 10 | 20 | 20 | 20 | 20 |
| flash_count | 0 | 2 | 0 | 6 | 1 | 6 |
| All 160 | 10 | 67 | 84 | 131 | 105 | 131 |

`score` prints, beside each condition, how the model's answers fall on the clips its frames support
and on those they do not: right, declined, wrong. Declining where the frames do not support the
answer, and being right where they do, are what a careful reader would do. This table is
descriptive and no test is registered on it.

Ten `brief` clips have "no" as the right answer, which no set of frames can show. Fourteen
`flash_count` clips have more than one flash and four frames of the two change-based selections
show only one.

## Expectations

- `frames_change` above `frames_uniform`: its frames support 131 answers against 84. If the
  adjusted p is 0.05 or more, the gain seen in the first study's reruns is not confirmed.
- `sheet_change` no better than `frames_change`, as in every run of the first study.
- `frames_change_shuffled` close to `frames_change` on the types that do not depend on order, and
  below it on `direction`, `size`, `order`, `flash_order` and `return` if the model uses the order.
- `text_change` and `blind` near what guessing gives. The text names no colours and no events. With
  the extra option, guessing evenly gives 0.31 of the answers; always giving the commonest right
  letter gives 79 of 160.
- `sheet_segments` above `frames_segments` on `flash_count` only if the model uses the count of
  runs that the text states. On clips with steady motion that count is the number of frames and
  says nothing about events.

## Limits known in advance

- The clips are synthetic and come from eight templates, so clips of one type are not independent
  in the way 160 unrelated videos would be. The test treats them as 160 pairs.
- Most questions have two real options, so the right letter is A or B on 148 of 160 clips.
- The extra option changes the task from the first study's. Totals here are not comparable with
  its totals; the comparisons within this study are.
- One run per model with greedy decoding. There is no measure of run-to-run variation because
  there is none to measure, and none of variation between prompts.
- The harness has tests (`python3 -B -m unittest discover -s . -v` in this directory) and no model
  has answered any of this material.

## Deviations

None. Anything changed after a model run is listed here with its date and reason.

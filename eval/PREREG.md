# Pre-registration (committed before any model answered an evaluation question)

Question: on short clips, does a vision-language model answer change-over-time
questions better from an opsis sheet plus its manifest text than from one frame, or
from the same frames sent as separate images?

- Material: 48 generated 320x180, 10 fps, 8 s clips; 8 question types, 6 each.
  Defined and seeded in `evaluate.py`. No third-party footage.
- Model: Qwen2.5-VL-7B, a locally installed fp8 checkpoint (the ComfyUI one)
  (nothing downloaded), run with transformers' model code (`vlm_run.py`), greedy,
  system prompt "You are a helpful assistant.". One run.
- Before the run: smoke tests on images that are not evaluation items. Left/right,
  arithmetic, and a render description were right; a flat pure-red image was called
  "pink". Questions were written before those tests and were not changed.
- Conditions: `single` (middle frame); `frames_uniform` and `frames_change` (4 PNGs,
  told they are in time order); `sheet_uniform` and `sheet_change` (the 2x2 sheet,
  tiles at native size, plus the full text projection, which includes tile times).
- Metric: exact accuracy on the forced-choice letter; an unparsed answer is wrong.
  Reported per condition and per type, with chance.
- Primary comparisons (exact paired McNemar, two-sided): sheet_change vs single, and
  sheet_change vs frames_change. The other pairs printed by `score` are secondary.
- Reported whatever the outcome. No question, prompt, or clip is changed after the run.

Known asymmetry: the sheet condition carries timestamps and the loose-frames
condition does not. That is the comparison asked for; it does not isolate layout.

Expectations: change selection helps the brief-event types; it should not help
`flash_count` much, since identical flashes look alike; sheet and loose frames
should be close.

## Reproduce

    python3 -B evaluate.py prepare /tmp/opsis-eval/work
    python -B vlm_run.py CHECKPOINT TOKENIZER_DIR /tmp/opsis-eval/work/requests.json answers.json
    python3 -B evaluate.py score /tmp/opsis-eval/work answers.json

## Deviations, added after run 1 (post-hoc, not pre-registered)

Per-item model answers are not published; the counts are below.

- Run 1: exactly as above.
- Run 2: change selection compared gray thumbnails and could
  not see red on a gray of equal brightness. It now compares RGB. Only the two
  `*_change` conditions were rerun; the other three are copied from run 1.
- Run 3: the clips' gray was the same as the sheet's
  gap colour, so tile boundaries were invisible. All conditions rerun with
  `prepare WORKDIR 20,20,24`.

Both fixes were made after seeing results, on the same clips. Treat runs 2 and 3 as
exploratory; a fair confirmation needs new clips.

| Correct of 48 (chance 21.5) | single | frames_uniform | sheet_uniform | frames_change | sheet_change |
| --- | --- | --- | --- | --- | --- |
| run 1 (pre-registered) | 23 | 27 | 27 | 28 | 23 |
| run 2 (post-hoc) | 23 | 27 | 27 | 35 | 24 |
| run 3 (post-hoc) | 23 | 28 | 27 | 33 | 28 |

Run 1 compared with one frame: `sheet_change` 23 against `single` 23, `sheet_uniform` 27 against 23.
The history of this directory was tidied before publication, so the commit order here is not
independent proof that the protocol preceded the run.

## What was not kept, and what was found later (added 2026-12-19)

Nothing in this section changes a clip, a prompt, a seed or a number above.

- **The answer files of runs 1 to 3 no longer exist.** The protocol promised results per type and
  named two primary McNemar comparisons. Neither the per-type table nor the discordant counts and
  p-values were recorded, and without the answers they cannot be recomputed. The totals in the
  table are all that survives.
- From those totals alone, for run 1: `sheet_change` and `single` both scored 23, so the two
  discordant counts are equal and the exact two-sided p is 1. `sheet_change` 23 against
  `frames_change` 28 differs by 5 items; the smallest p any split allows is 0.0625 (five discordant
  items, all one way), so that comparison cannot be below 0.05 either.
- **The sheet conditions carried the clip's name and the frame conditions did not.** `prepare`
  gives each package the clip's name as its id (`brief-0`), and the sheet text prints the package
  id. All 96 sheet prompts contain the name; none of the 96 frame prompts do. For four question
  types the parity of the index is the answer. A 7B model is unlikely to have used this. It is an
  uncontrolled difference between the conditions compared, and it cannot be undone for these runs.
- **What four frames can show**, counted without a model: take the frames the encoder selected for
  each clip, look up what the generator drew in those frames, and score a reader who answers from
  that and guesses evenly otherwise. That reader's expected score is 36 of 48 with uniform
  selection and 43 with change selection. Change selection shows one flash per `flash_count` clip
  whatever the true count,
  because identical flashes are one picture. Five items have a right answer that four frames
  support under neither selection, and the forced choice offered no way to say so.
- No file records the versions of torch, transformers or Pillow, the GPU, or a hash of the
  checkpoint used.
- `prepare` still writes the inputs of these runs. With the encoder as of 2026-12-19, which makes
  previews by another pipeline than the one of the runs, the 240 prompts and the 528 images a model
  is shown are byte for byte what the encoder of commit `e6784ea` wrote. The clips are lossless RGB,
  so the change of colour conversion does not reach them.

A second study that addresses these points is written up in [PREREG-confirm.md](PREREG-confirm.md).
It uses new clips. It has not been run.

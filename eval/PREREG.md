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

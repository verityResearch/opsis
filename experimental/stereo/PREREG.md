# Pre-registration (committed before any model saw any of these images)

Question: does a vision-language model judge which of two marked surfaces is nearer better
from one view, the raw stereo pair, view + difference image, or view + matched depth tile?

- Material: 64 rendered pairs, 448x252 (`render.py`, seeded): shapes, jagged see-through
  sheet in front of trunks, floating slab above a cliff, thin poles; 16 each.
- Items come in 32 twins. The two twins have the same dominant-eye image (the nearer object
  is scaled about that eye) and opposite answers, so one view is at 32/64 by construction
  if the model is deterministic. A is the correct answer 32 times.
- Model: Qwen2.5-VL-7B fp8, already installed locally, `opsis/eval/vlm_run.py` unchanged, greedy, one run.
- Conditions and prompts: `PROMPTS` in `evaluate.py`. Markers are on the first image;
  `depth` also marks the depth tile at the same pixels, `depth_unmarked` does not.
- Metric: exact accuracy on the first letter; anything else is wrong. Chance 32.
- Primary (exact McNemar, two-sided): depth vs single, depth vs pair. Others secondary.
  Twins are not independent items, so p-values are rough.
- Reported whatever the outcome. Nothing is changed after the run.

Expectations: single 32. Pair and diff near chance. Depth tile marked well above chance, at
most the non-VLM algorithm's 59/64 (it already fails on 5 sheet items, where the sheet's
disparity bleeds onto the trunk). Unmarked lower than marked.

Seen before this commit: the rendered images, matcher error figures and the no-VLM baseline.
The matcher was written once and not tuned.

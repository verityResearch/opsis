# Pre-registration, stages 0 and 1 (committed before any reader saw any of these images or texts)

New seeds (layouts 8-15 for stage 0, 16-23 for stage 1), 64 items each, 16 per scene kind, in twins
with opposite answers. A/B is assigned at random per layout, shared by the twins, so A is correct
32 times and a constant answer scores 32. Ring-only markers: nothing drawn within 7 px of the point.
Prompts: `PROMPTS` in `stage01.py`. Primary reader: the same Qwen2.5-VL-7B fp8, greedy, one run.
Metric: first letter equals the truly closer point (median true depth in a 9x9 window); else wrong.
The A/B/other answer distribution is reported for every condition.

Stage 0, forms: `tile` (matched depth tile alone), `text_true`, `text_matched` (no image).
Gate per form: >= 56/64. A form that fails does not go further.

Stage 1 (run only for text forms that pass stage 0): `image` against `image_true` / `image_matched`.
Gate ("beats one view by a clear margin"): at least 12 more correct than `image`, exact McNemar
p < 0.01, and >= 56/64.

Known in advance: `image` is 32 by construction for a deterministic reader (twin images are
byte-identical), and the stage 1 question can be answered from the text alone. So passing stage 1
shows the number is used when an image is also present, not that it is tied to anything seen.

Blind sample: the author model (Claude) reads 16 stage-0 tiles from `sheet.png` and records
answers before opening `truth.json`. Not gated: small sample, and the author knows the generator.
No stronger local vision model was available. Nothing downloaded or sent out.

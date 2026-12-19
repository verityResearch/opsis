# Held-out protocol for the see-through change (committed before any held-out layout was rendered)

Change under test: `SUPPORT = 0.15` in `stereo.py` (census window pixels of a different colour ratio
are left out of the cost). Everything else is unchanged.

Development used layouts 100-115 only. Candidates tried there: window radius 1 and 3, second
smoothness penalty 10 and 48, no median filter, support 0.08/0.15/0.3, support with a larger penalty,
smaller window or stricter left/right check. Chosen: support 0.15, for fewer wrong pixels with no
loss of coverage; results were nearly the same from 0.08 to 0.3.

Also found on development layouts: in the sheet scene the original point picker, which only required
a point to be visible to the left eye, nearly always put at least one of the two points where the
right eye sees the sheet instead. Two views cannot measure depth there.

Held out: layouts 200-215, all four scene kinds, 128 pairs, one run of `python3 -B seethrough.py`.
Reported whatever the outcome: error and coverage on non-hidden pixels, the same on pixels seen
through the sheet, share of hidden pixels marked unknown, and the two-point results for points
picked as before and for points visible to both eyes. No parameter changes after this run.

Expected: less error through the sheet; points visible to both eyes already right with either
matcher; points hidden from the right eye not fixed.

## Deviations

- 2026-12-19: `seethrough.points` counted a pair as ordered when the two measured disparities were
  equal and point B was the nearer one. A tie orders nothing, so it is now never counted. No pair
  was tied in the held-out run: `python3 -B seethrough.py` printed the same output, byte for byte,
  before and after the change. The reported figures stand.

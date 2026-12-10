"""Frame selection (stdlib only). Used by encode.py and re-run by verify.py.

Both methods are pure functions of integer inputs, so a checker can repeat them.
"""

from __future__ import annotations

from bisect import bisect_right
from operator import sub

THUMBNAIL = (64, 36)
# RGB, not gray: red on a gray of the same brightness is invisible in a gray thumbnail.
CHANNELS = 3
# A frame counts as different only above a mean absolute difference of 0.5 levels.
NOISE_FLOOR = THUMBNAIL[0] * THUMBNAIL[1] * CHANNELS // 2
PROCESSES = {"uniform_time": "roamv-encode uniform-time",
             "farthest_frame": "roamv-encode farthest-frame"}


def uniform(times, count: int) -> list[int]:
    """Ordinals shown at `count` uniform instants from the first to the last frame."""
    if len(times) <= count:
        return list(range(len(times)))
    first, last = times[0], times[-1]
    chosen = {0, len(times) - 1}
    for i in range(1, count - 1):
        chosen.add(bisect_right(times, first + (last - first) * i / (count - 1)) - 1)
    return sorted(chosen)


def distance(a: bytes, b: bytes) -> int:
    return sum(map(abs, map(sub, a, b)))


def farthest(thumbnails: list[bytes], count: int) -> list[int]:
    """First and last frame, then repeatedly the frame least like anything already chosen.

    Ties go to the earliest frame. When no frame differs from the chosen ones by more
    than NOISE_FLOOR, the rest of the budget halves the widest gaps in frame number.
    """
    total = len(thumbnails)
    if total <= count:
        return list(range(total))
    chosen = [0, total - 1]
    nearest = [min(distance(t, thumbnails[0]), distance(t, thumbnails[-1])) for t in thumbnails]
    while len(chosen) < count:
        best = max(range(total), key=nearest.__getitem__)
        if nearest[best] <= NOISE_FLOOR:
            break
        chosen.append(best)
        nearest = [min(d, distance(t, thumbnails[best])) for d, t in zip(nearest, thumbnails)]
    chosen.sort()
    while len(chosen) < count:
        width, left = max((b - a, -a) for a, b in zip(chosen, chosen[1:]))
        chosen = sorted([*chosen, -left + width // 2])
    return chosen

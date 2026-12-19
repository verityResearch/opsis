"""Frame selection (stdlib only). Used by encode.py and re-run by verify.py.

Every method is a pure function of exact inputs, so a checker can repeat it: frame times as
integers or fractions, and thumbnails as byte strings. `thumbnails` may be any sequence that has a
length, can be indexed and can be read through more than once.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from fractions import Fraction
from operator import sub

THUMBNAIL = (64, 36)
# RGB, not gray: red on a gray of the same brightness is invisible in a gray thumbnail.
CHANNELS = 3
# A frame counts as different only above a mean absolute difference of 0.5 levels.
NOISE_FLOOR = THUMBNAIL[0] * THUMBNAIL[1] * CHANNELS // 2
PROCESSES = {"uniform_time": "roamv-encode uniform-time",
             "farthest_frame": "roamv-encode farthest-frame",
             "binned_farthest": "roamv-encode binned-farthest",
             "change_segments": "roamv-encode change-segments"}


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


def _fill(chosen: list[int], count: int) -> list[int]:
    """Spend what is left of the budget by halving the widest gaps in frame number."""
    chosen = sorted(chosen)
    while len(chosen) < count:
        width, left = max((b - a, -a) for a, b in zip(chosen, chosen[1:]))
        chosen = sorted([*chosen, -left + width // 2])
    return chosen


def farthest(thumbnails, count: int) -> list[int]:
    """First and last frame, then repeatedly the frame least like anything already chosen.

    Ties go to the earliest frame. When no frame differs from the chosen ones by more
    than NOISE_FLOOR, the rest of the budget halves the widest gaps in frame number.
    """
    total = len(thumbnails)
    if total <= count:
        return list(range(total))
    chosen = [0, total - 1]
    first, last = thumbnails[0], thumbnails[-1]
    nearest = [min(distance(t, first), distance(t, last)) for t in thumbnails]
    while len(chosen) < count:
        best = max(range(total), key=nearest.__getitem__)
        if nearest[best] <= NOISE_FLOOR:
            break
        chosen.append(best)
        picked = thumbnails[best]
        nearest = [min(d, distance(t, picked)) for d, t in zip(nearest, thumbnails)]
    return _fill(chosen, count)


def binned(times, thumbnails, count: int) -> list[int]:
    """One frame from each of `count` equal stretches of time.

    The first stretch gives the first frame and the last stretch the last frame. Each stretch
    between them gives the frame least like the frames already taken, the earliest on a tie, or its
    middle frame when none differs from them by more than NOISE_FLOOR. A stretch that holds no frame
    gives none, so fewer than `count` ordinals can come back, also when the stream has no more
    frames than `count`.
    """
    total = len(times)
    if not total:
        return []
    first, length = Fraction(times[0]), Fraction(times[-1]) - Fraction(times[0])
    edges = [0, *(bisect_left(times, first + length * k / count) for k in range(1, count)), total]
    chosen = [0, total - 1]
    taken = [thumbnails[0], thumbnails[-1]]
    for low, high in zip(edges[1:-1], edges[2:-1]):
        members = [n for n in range(low, high) if 0 < n < total - 1]
        if not members:
            continue
        scores = [min(distance(thumbnails[n], other) for other in taken) for n in members]
        best = max(range(len(members)), key=scores.__getitem__)
        pick = members[best] if scores[best] > NOISE_FLOOR else members[len(members) // 2]
        chosen.append(pick)
        taken.append(thumbnails[pick])
    return sorted(set(chosen))


class _Subset:
    """Some items of a sequence, without copying them."""

    def __init__(self, items, indexes):
        self._items, self._indexes = items, indexes

    def __len__(self):
        return len(self._indexes)

    def __getitem__(self, n):
        return self._items[self._indexes[n]]

    def __iter__(self):
        return (self._items[index] for index in self._indexes)


def segments(thumbnails, count: int) -> tuple[list[int], int]:
    """Runs of similar frames, one frame from each run that the budget allows, and the number of runs.

    A new run starts at the first frame that differs by more than NOISE_FLOOR from the frame that
    started the current run. A run is shown by its middle frame, except that the first run is shown
    by the first frame and the last run by the last frame. With more runs than `count`, runs are
    chosen by `farthest` over the frames that started them. With fewer, the rest of the budget halves
    the widest gaps in frame number. Steady motion makes many short runs; the count says how often
    the picture moved away from where a run began, not how many events there were.
    """
    total = len(thumbnails)
    starts, anchor = [], None
    for n, thumbnail in enumerate(thumbnails):
        if anchor is None or distance(thumbnail, anchor) > NOISE_FLOOR:
            starts.append(n)
            anchor = thumbnail
    found = len(starts)
    if total <= count:
        return list(range(total)), found
    shown = [(low + high - 1) // 2 for low, high in zip(starts, [*starts[1:], total])]
    shown[0] = 0
    if found > 1:
        shown[-1] = total - 1
    if found > count:
        return sorted(shown[n] for n in farthest(_Subset(thumbnails, starts), count)), found
    return _fill(sorted({*shown, total - 1}), count), found

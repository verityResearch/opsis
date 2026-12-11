"""Census cost + 4-path semi-global matching + left/right check. Standard library only.
The fused view is the left (dominant) eye, untouched; the right eye only yields depth."""
from statistics import median

MAXD, P1, P2 = 56, 3, 20
# Window pixels whose colour ratios differ from the centre's by this much (summed over r, g, b) are
# left out of the matching cost, so a surface in front does not bleed into what is seen through it.
# 0 gives the plain census matcher used for the model results in README.md.
SUPPORT = 0.15


def census(rgb, w, h):
    g = [(rgb[i] * 3 + rgb[i + 1] * 6 + rgb[i + 2]) // 10 for i in range(0, len(rgb), 3)]
    out = []
    for y in range(h):
        rows = [min(max(y + dy, 0), h - 1) * w for dy in range(-2, 3)]
        for x in range(w):
            c, bits = g[y * w + x], 0
            xs = [min(max(x + dx, 0), w - 1) for dx in range(-2, 3)]
            for r in rows:
                for u in xs:
                    bits = bits << 1 | (g[r + u] > c)
            out.append(bits)
    return out


def similar(rgb, w, h, support):
    """Per pixel, a bit mask over its 5x5 census window: 1 where the colour ratios match the centre."""
    sums = [rgb[i] + rgb[i + 1] + rgb[i + 2] + 1 for i in range(0, len(rgb), 3)]
    out = []
    for y in range(h):
        rows = [min(max(y + dy, 0), h - 1) * w for dy in range(-2, 3)]
        for x in range(w):
            p, mask = y * w + x, 0
            cr, cg, cb = rgb[3 * p:3 * p + 3]
            t = sums[p]
            xs = [min(max(x + dx, 0), w - 1) for dx in range(-2, 3)]
            for r in rows:
                for u in xs:
                    q = r + u
                    a, b, c = rgb[3 * q:3 * q + 3]
                    s = sums[q]
                    mask = mask << 1 | (abs(a * t - cr * s) + abs(b * t - cg * s) + abs(c * t - cb * s)
                                        < support * s * t)
            out.append(mask)
    return out


def costs(left, right, w, h, support):
    """Matching cost per left pixel and disparity, on the scale of the full 25-bit census."""
    cl, cr = census(left, w, h), census(right, w, h)
    masks = similar(left, w, h, support) if support else [(1 << 25) - 1] * (w * h)
    out = []
    for y in range(h):
        for x in range(w):
            p = y * w + x
            c, m = cl[p], masks[p]
            n = m.bit_count()  # at least 1: the centre matches itself
            out.append([((c ^ cr[p - d]) & m).bit_count() * 25 // n if x >= d else 12 for d in range(MAXD)])
    return out


def _sweep(cost, total, line):
    prev = None
    for p in line:
        c = cost[p]
        if prev is None:
            cur = c[:]
        else:
            m = min(prev)
            jump = m + P2
            cur = []
            left = 1000000
            for v, here, right in zip(c, prev, prev[1:] + [1000000]):
                best = here if here < jump else jump
                if left + P1 < best:
                    best = left + P1
                if right + P1 < best:
                    best = right + P1
                cur.append(v + best - m)
                left = here
        total[p] = [a + b for a, b in zip(total[p], cur)]
        prev = cur


def match(left, right, w, h, support=SUPPORT):
    """Disparity per left pixel (float), or None where unknown."""
    cost = costs(left, right, w, h, support)
    total = [[0] * MAXD for _ in cost]
    for y in range(h):
        line = range(y * w, (y + 1) * w)
        _sweep(cost, total, line)
        _sweep(cost, total, line[::-1])
    for x in range(w):
        line = range(x, w * h, w)
        _sweep(cost, total, line)
        _sweep(cost, total, line[::-1])
    best = [s.index(min(s)) for s in total]
    out = [None] * (w * h)
    for y in range(h):
        row = y * w
        other = [min(range(min(MAXD, w - x)), key=lambda d: total[row + x + d][d]) for x in range(w)]
        for x in range(w):
            d, s = best[row + x], total[row + x]
            if x < d or abs(other[x - d] - d) > 1:
                continue
            sub = float(d)
            if 0 < d < MAXD - 1:
                den = s[d - 1] - 2 * s[d] + s[d + 1]
                if den > 0:
                    sub += (s[d - 1] - s[d + 1]) / (2 * den)
            out[row + x] = sub
    # 3x3 median over known neighbours; never fills an unknown pixel
    smooth = out[:]
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            p = y * w + x
            if out[p] is not None:
                smooth[p] = median(v for q in (p - w, p, p + w) for v in out[q - 1:q + 2] if v is not None)
    return smooth


def depth_tile(disp):
    """Brighter is nearer; pure red is unknown."""
    out = bytearray()
    for d in disp:
        if d is None:
            out += b"\xff\x00\x00"
        else:
            v = max(0, min(255, round(d * 255 / MAXD)))
            out += bytes((v, v, v))
    return bytes(out)

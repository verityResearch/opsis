"""Tiny raycaster: textured planes, boxes, spheres, vertical cylinders. Camera at (eye,0,0)
looking down +z, y up. The ray direction has dz=1, so the hit parameter is the depth Z."""
import math
import random

W, H, F, BASELINE = 448, 252, 400.0, 0.4
LIGHT = (-0.4, 0.7, -0.6)


def _hash(x, y, z):
    n = (x * 374761393 + y * 668265263 + z * 1274126177) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1103515245) & 0xffffffff
    return ((n >> 16) & 255) / 255


def noise(x, y, z):
    xi, yi, zi = math.floor(x), math.floor(y), math.floor(z)
    u, v, w = x - xi, y - yi, z - zi
    def lerp(a, b, t):
        return a + (b - a) * t
    def row(j, k):
        return lerp(_hash(xi, j, k), _hash(xi + 1, j, k), u)
    return lerp(lerp(row(yi, zi), row(yi + 1, zi), v), lerp(row(yi, zi + 1), row(yi + 1, zi + 1), v), w)


class Obj:
    """k scales the object about the LEFT eye: the left image is unchanged, depth is not."""
    def __init__(self, name, color, cell, k=1.0):
        self.name, self.color, self.cell, self.k = name, color, cell, k

    def shade(self, p, n):
        s = self.cell * self.k
        t = 0.6 * noise(p[0] / s + 31.7, p[1] / s + 17.3, p[2] / s + 5.1) \
            + 0.4 * noise(p[0] / s / 3 + 3.3, p[1] / s / 3, p[2] / s / 3 + 9.9)
        light = 0.65 + 0.35 * max(0.0, sum(a * b for a, b in zip(n, LIGHT)))
        g = (0.3 + 1.2 * t) * light
        return tuple(min(255, int(c * g)) for c in self.color)


class Plane(Obj):
    def __init__(self, name, color, cell, z, mask=None):
        super().__init__(name, color, cell)
        self.z, self.mask = z, mask

    def hit(self, ox, dx, dy):
        z = self.z
        if self.mask and not self.mask(ox + dx * z, dy * z):
            return None
        return z, (0, 0, -1)


class Box(Obj):
    def __init__(self, name, color, cell, lo, hi, k=1.0):
        super().__init__(name, color, cell, k)
        self.lo, self.hi = [a * k for a in lo], [a * k for a in hi]

    def hit(self, ox, dx, dy):
        near, far, axis, sign = 1e-6, 1e9, 2, -1
        for i, (o, d) in enumerate(((ox, dx), (0.0, dy), (0.0, 1.0))):
            if abs(d) < 1e-12:
                if not self.lo[i] <= o <= self.hi[i]:
                    return None
                continue
            a, b = (self.lo[i] - o) / d, (self.hi[i] - o) / d
            if a > b:
                a, b = b, a
            if a > near:
                near, axis, sign = a, i, -1 if d > 0 else 1
            far = min(far, b)
        if near > far or near <= 1e-6:
            return None
        n = [0, 0, 0]
        n[axis] = sign
        return near, n


class Round(Obj):
    """Sphere, or with vertical=True an endless vertical cylinder."""
    def __init__(self, name, color, cell, center, radius, k=1.0, vertical=False):
        super().__init__(name, color, cell, k)
        self.c, self.r, self.vertical = [a * k for a in center], radius * k, vertical

    def hit(self, ox, dx, dy):
        cx, cy, cz = self.c
        o = (ox - cx, 0.0 if self.vertical else -cy, -cz)
        d = (dx, 0.0 if self.vertical else dy, 1.0)
        a = sum(v * v for v in d)
        b = sum(u * v for u, v in zip(o, d))
        disc = b * b - a * (sum(u * u for u in o) - self.r ** 2)
        if disc < 0:
            return None
        t = (-b - math.sqrt(disc)) / a
        if t <= 0:
            return None
        return t, [(u + t * v) / self.r for u, v in zip(o, d)]


def render(objects, eye):
    """Returns rgb bytes, depth list, object-name list (top row first)."""
    rgb, depth, ids = bytearray(), [], []
    for y in range(H):
        dy = (H / 2 - y - 0.5) / F
        for x in range(W):
            dx = (x + 0.5 - W / 2) / F
            best = None
            for obj in objects:
                h = obj.hit(eye, dx, dy)
                if h and (best is None or h[0] < best[0]):
                    best = (h[0], h[1], obj)
            if best is None:
                rgb += bytes((0, 0, 0)); depth.append(1e9); ids.append(None)
                continue
            z, n, obj = best
            rgb += bytes(obj.shade((eye + dx * z, dy * z, z), n))
            depth.append(z); ids.append(obj.name)
    return bytes(rgb), depth, ids


def _tri(v):
    return abs(v % 1.0 * 2 - 1)


def jagged(phase):
    """See-through sheet: saw-toothed horizontal and vertical bars."""
    def mask(x, y):
        return ((y + 0.22 * _tri(x * 2.6 + phase)) % 0.85 < 0.17 or
                (x + 0.2 * _tri(y * 3.1 + phase) + phase) % 1.15 < 0.12)
    return mask


COLORS = [(200, 80, 60), (70, 140, 200), (210, 180, 60), (150, 90, 180), (70, 170, 110), (190, 190, 190)]
KINDS = ("shapes", "sheet", "slab", "poles")


def scene(kind, index, twin):
    """index picks the layout; twin 0/1 swaps which marked object is nearer.
    Returns (objects, {"A": name, "B": name})."""
    rng = random.Random(f"{kind}-{index}")
    ca, cb = rng.sample(COLORS, 2)
    backdrop = Plane("backdrop", (80, 115, 95), 0.35, 30.0)
    near, far = rng.uniform(5.5, 7.0), rng.uniform(9.5, 13.0)
    za, zb = (near, far) if twin == 0 else (far, near)
    xa, xb = rng.uniform(-2.7, -1.5), rng.uniform(1.5, 2.7)
    if kind == "slab":
        cliff_z = rng.uniform(7.0, 8.5)
        cliff = Box("cliff", (150, 115, 85), 0.09, (-9, -7, cliff_z), (-0.3, rng.uniform(-0.9, -0.4), cliff_z + 4))
        k = (cliff_z * (0.68 if twin == 0 else 1.45)) / 8.0
        cx, cy = rng.uniform(0.7, 1.5), rng.uniform(0.4, 1.2)
        slab = Box("slab", (125, 125, 140), 0.08, (cx, cy, 8.0), (cx + rng.uniform(1.6, 2.2), cy + 0.55, 8.6), k)
        marks = {"A": "slab", "B": "cliff"} if index % 2 == 0 else {"A": "cliff", "B": "slab"}
        return [backdrop, cliff, slab], marks
    marks = {"A": "obj-a", "B": "obj-b"}
    if kind == "shapes":
        objs = []
        for name, color, x, z in (("obj-a", ca, xa, za), ("obj-b", cb, xb, zb)):
            y, k = rng.uniform(-1.0, 1.0), z / 8.0
            if rng.random() < 0.5:
                objs.append(Round(name, color, 0.08, (x, y, 8.0), rng.uniform(0.55, 0.95), k))
            else:
                s = rng.uniform(0.5, 0.85)
                objs.append(Box(name, color, 0.08, (x - s, y - s, 8.0), (x + s, y + s, 8.8), k))
        return [backdrop] + objs, marks
    radius = (0.35, 0.6) if kind == "sheet" else (0.09, 0.14)
    trunk = [(135, 95, 65), (165, 145, 120)]
    rng.shuffle(trunk)
    objs = [Round(name, color, 0.07 if kind == "sheet" else 0.05, (x, 0, 8.0), rng.uniform(*radius),
                  z / 8.0, vertical=True)
            for name, color, x, z in (("obj-a", trunk[0], xa, za), ("obj-b", trunk[1], xb, zb))]
    if kind == "sheet":
        objs.append(Plane("sheet", (60, 150, 50), 0.035, 3.5, jagged(rng.random())))
    return [backdrop] + objs, marks

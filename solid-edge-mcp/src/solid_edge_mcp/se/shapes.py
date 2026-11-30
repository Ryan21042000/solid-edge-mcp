"""Pure 2D geometry for the shape-building tools (no COM, no third-party packages).

Profiles are given as SHARP CORNERS + RADIUS each - [[a, b, r], ...] in a plane's sketch coordinates - the way a
designer traces a side view; rounded_outline() turns them into points for a smooth closed spline. cushion_sections()
makes the side-to-side loft sections of a tight cushion (the seating skill's accepted recipe, MODEL 2026-11-28):
the profile at the centre, a small crown across the width and a SMOOTH 1" end closure toward a hidden reference
face (the cushion's underside / rear), so the sides touch the end frames with soft edges and no flat strip.
All lengths here are in the caller's unit (the tools pass mm)."""
from __future__ import annotations

import math

PILLOW_FR = (0.3, 0.55, 0.75, 0.88, 0.95, 0.985)      # end-closure fractions over the closure length


# ---- outlines -----------------------------------------------------------------------------------------------
def _line(p, q, step: float) -> list[tuple[float, float]]:
    n = max(1, int(math.hypot(q[0] - p[0], q[1] - p[1]) / step))
    return [(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n) for i in range(n)]


def rounded_outline(corners, step: float, arc_step: float) -> list[tuple[float, float]]:
    """Closed outline from sharp corners [[a, b, r], ...] (r = 0: sharp). Arcs sampled every ~arc_step, straights
    every ~step. Radii are clamped so tangent points stay within half of each edge."""
    n = len(corners)
    if n < 3:
        raise ValueError("A profile needs at least 3 corners [a, b, r].")
    P = [(float(c[0]), float(c[1])) for c in corners]
    arcs = []
    for i in range(n):
        v, r = P[i], float(corners[i][2]) if len(corners[i]) > 2 else 0.0
        a, b = P[i - 1], P[(i + 1) % n]
        u = (a[0] - v[0], a[1] - v[1])
        w = (b[0] - v[0], b[1] - v[1])
        lu, lw = math.hypot(*u), math.hypot(*w)
        if lu < 1e-9 or lw < 1e-9:
            raise ValueError(f"Corner {i} repeats its neighbour.")
        u, w = (u[0] / lu, u[1] / lu), (w[0] / lw, w[1] / lw)
        th = math.acos(max(-1.0, min(1.0, u[0] * w[0] + u[1] * w[1])))
        if r <= 0 or th < 1e-3 or abs(th - math.pi) < 1e-4:
            arcs.append([v])
            continue
        d = min(r / math.tan(th / 2), 0.5 * lu, 0.5 * lw)
        r = d * math.tan(th / 2)
        t1 = (v[0] + u[0] * d, v[1] + u[1] * d)
        t2 = (v[0] + w[0] * d, v[1] + w[1] * d)
        bx, by = u[0] + w[0], u[1] + w[1]
        lb = math.hypot(bx, by)
        c = (v[0] + bx / lb * r / math.sin(th / 2), v[1] + by / lb * r / math.sin(th / 2))
        a1 = math.atan2(t1[1] - c[1], t1[0] - c[0])
        a2 = math.atan2(t2[1] - c[1], t2[0] - c[0])
        sweep = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
        m = max(2, int(abs(sweep) * r / arc_step) + 1)
        arcs.append([(c[0] + r * math.cos(a1 + sweep * k / m), c[1] + r * math.sin(a1 + sweep * k / m))
                     for k in range(m + 1)])
    pts: list[tuple[float, float]] = []
    for i in range(n):
        pts += arcs[i]
        pts += _line(arcs[i][-1], arcs[(i + 1) % n][0], step)[1:]
    out = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > step * 0.05:
            out.append(p)
    if math.hypot(out[-1][0] - out[0][0], out[-1][1] - out[0][1]) < step * 0.05:
        out.pop()
    return out


def signed_area(pts) -> float:
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                     for i in range(len(pts)))


# ---- loft-ready sections --------------------------------------------------------------------------------------
def _resample(path, m: int, l0: float):
    """m points along an open path (start included, end excluded), denser where it turns."""
    w = [0.0]
    for i in range(1, len(path)):
        seg = math.dist(path[i - 1], path[i])
        turn = 0.0
        if 0 < i < len(path) - 1:
            a = (path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1])
            b = (path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
            la, lb = math.hypot(*a), math.hypot(*b)
            if la > 1e-9 and lb > 1e-9:
                turn = math.acos(max(-1.0, min(1.0, (a[0] * b[0] + a[1] * b[1]) / (la * lb))))
        w.append(w[-1] + seg + l0 * turn)
    total, out, k = w[-1], [], 0
    for i in range(m):
        s = total * i / m
        while w[k + 1] < s:
            k += 1
        t = (s - w[k]) / (w[k + 1] - w[k]) if w[k + 1] > w[k] else 0.0
        out.append(tuple(a + (b - a) * t for a, b in zip(path[k], path[k + 1])))
    return out


def front_back_points(outline, m: int = 36, l0: float = 12.0) -> tuple[list[list[float]], int]:
    """2m points CCW starting at the front-most point (min a), split index m at the back-most point (max a): every
    section of a side-to-side loft gets the same structure (no twist). Near-duplicates spread apart."""
    loop = list(outline)
    if signed_area(loop) < 0:
        loop.reverse()
    n = len(loop)
    i0 = min(range(n), key=lambda i: loop[i][0])
    loop = loop[i0:] + loop[:i0]
    j = max(range(n), key=lambda i: loop[i][0])
    pts = [list(p) for p in _resample(loop[:j + 1], m, l0) + _resample(loop[j:] + [loop[0]], m, l0)]
    for _ in range(4):
        moved = False
        for i in range(len(pts)):
            if math.dist(pts[i], pts[i - 1]) < 0.05:
                nxt = pts[(i + 1) % len(pts)]
                pts[i] = [(pts[i - 1][0] + nxt[0]) / 2, (pts[i - 1][1] + nxt[1]) / 2]
                moved = True
        if not moved:
            break
    return pts, m


def _affine(pts, p0, p1, k: float, ls: float) -> list[list[float]]:
    """Thickness x k toward the straight reference face p0-p1, length x ls about the middle of that face."""
    ux, uy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(ux, uy)
    ux, uy = ux / L, uy / L
    vx, vy = -uy, ux
    us = [(x - p0[0]) * ux + (y - p0[1]) * uy for x, y in pts]
    uc = (min(us) + max(us)) / 2
    out = []
    for (x, y), u in zip(pts, us):
        v = (x - p0[0]) * vx + (y - p0[1]) * vy
        u2, v2 = uc + (u - uc) * ls, v * k
        out.append([round(p0[0] + u2 * ux + v2 * vx, 3), round(p0[1] + u2 * uy + v2 * vy, 3)])
    return out


def graded_stations(x_core: float) -> list[float]:
    """Core stations from -x_core to +x_core: 0.5 / 1 / 1.5 ... spacing growing from each end to <= 3 (inches
    scaled by the caller), so a dense end closure never sits next to a big gap (that made a wave, MODEL)."""
    side, x, step = [], x_core, 0.5
    while x > 1e-9:
        side.append(x)
        x -= step
        step = min(step * 1.6, 3.0)
    side = [s for s in side if s > 0.35 * min(3.0, x_core)] or [x_core]
    return sorted([-s for s in side] + [0.0] + side)


def cushion_sections(corners, ref_face, center: float, width: float, closure: float, crown: float,
                     k_min: float, corner: float, unit: float, step: float, arc_step: float) -> list[dict]:
    """Sections {c (station along the width), points, split} for a side-to-side cushion loft. unit = length of
    one inch in the caller's units (spacing rules are in inches)."""
    outline = rounded_outline(corners, step, arc_step)
    base, split = front_back_points(outline)
    p0, p1 = ref_face
    us = [((x - p0[0]) * (p1[0] - p0[0]) + (y - p0[1]) * (p1[1] - p0[1])) / math.dist(p0, p1) for x, y in base]
    length = max(us) - min(us)
    half = width / 2.0
    x_core = half - closure
    if x_core <= 0:
        raise ValueError("closure must be smaller than half the width.")
    stations = [s * unit for s in graded_stations(x_core / unit)]
    k_core = 1.0 - crown
    out = []
    for x in stations:
        out.append({"c": center + x, "k": round(1.0 - crown * (x / x_core) ** 2, 4),
                    "points": _affine(base, p0, p1, 1.0 - crown * (x / x_core) ** 2, 1.0), "split": split})
    ends = []
    for sgn in (-1, 1):
        run = []
        for f in PILLOW_FR:
            e = math.sqrt(max(0.0, 1 - f * f))
            k = k_core * (k_min + (1 - k_min) * e)              # SMOOTH: no plateau (a plateau showed as a trench)
            ls = max(0.05, 1 - 2 * corner * (1 - e) / length)
            run.append({"c": center + sgn * (x_core + f * closure), "k": round(k, 4),
                        "points": _affine(base, p0, p1, k, ls), "split": split})
        ends.append(run)
    return list(reversed(ends[0])) + out + ends[1]

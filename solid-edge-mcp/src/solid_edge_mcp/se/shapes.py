"""Pure 2D geometry for the shape-building tools (no COM, no third-party packages).

Profiles are given as SHARP CORNERS + RADIUS each - [[a, b, r], ...] in a plane's sketch coordinates - the way a
profile is traced from a drawing view; rounded_outline() turns them into points for a smooth closed spline.
scaled_sections() makes loft-ready copies of one profile, each scaled toward a straight anchor line (and optionally
stretched along it), all with the same point structure so the loft does not twist.
All lengths here are in the caller's unit (the tools pass mm)."""
from __future__ import annotations

import math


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


def min_max_points(outline, m: int = 36, l0: float = 12.0) -> tuple[list[list[float]], int]:
    """2m points CCW starting at the min-a point, split index m at the max-a point: every section of a loft gets
    the same structure (no twist). Near-duplicates spread apart."""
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
    """Distance from the anchor line p0-p1 x k, position along that line x ls about the profile's middle."""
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


def scaled_sections(corners, anchor, stations, step: float, arc_step: float) -> list[dict]:
    """Loft sections {offset, points, split} of ONE traced profile: per station {"offset", "scale", "stretch"}
    the profile is scaled toward the straight anchor line ([[a0, b0], [a1, b1]], scale 1 = unchanged, 0 = flat on
    the line) and stretched along it about its middle (stretch, default 1). Offsets must strictly increase or
    decrease (loft order)."""
    if len(stations) < 2:
        raise ValueError("A loft needs at least 2 stations.")
    if len(anchor) != 2 or any(len(p) != 2 for p in anchor) or math.dist(anchor[0], anchor[1]) < 1e-9:
        raise ValueError("anchor must be two different points [[a0, b0], [a1, b1]].")
    offs = [float(s["offset"]) for s in stations]
    steps = [b - a for a, b in zip(offs, offs[1:])]
    if not (all(d > 1e-9 for d in steps) or all(d < -1e-9 for d in steps)):
        raise ValueError("Station offsets must strictly increase (or strictly decrease).")
    base, split = min_max_points(rounded_outline(corners, step, arc_step))
    p0, p1 = anchor
    out = []
    for s, off in zip(stations, offs):
        k = float(s.get("scale", 1.0))
        ls = float(s.get("stretch", 1.0))
        if k <= 0 or ls <= 0:
            raise ValueError("scale and stretch must be > 0.")
        out.append({"offset": off, "points": _affine(base, p0, p1, k, ls), "split": split})
    return out

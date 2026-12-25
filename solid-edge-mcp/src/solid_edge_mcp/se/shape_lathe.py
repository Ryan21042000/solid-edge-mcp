"""A piece turned all over, as on a lathe (pure geometry, no Solid Edge, unit tested; mm).

shape_geom reads turned pieces level by level: one outer profile, bores as holes. A shaped inside next to a shaped outside
(a cup, a ring with a groove, an upholstered round seat with its recess) is beyond that. Here every face gives one line or
arc of the half section [r, t, bulge]; joined end to end they are the outline of a single revolve."""
from __future__ import annotations

import math
from typing import Any

from . import shape_geom as G
from .shape_geom import FULL, REVOLVED, TOL, parallel

NEAR = 0.005        # mm: the same ring


def _rings(f: dict, es: dict[int, dict], axis: Any) -> tuple[list, float] | None:
    """The rings [(r, t)] a face ends at and how far round the axis it runs (rad). None = one of its edges is neither a
    ring nor a seam along the section."""
    ends: list[tuple[float, float]] = []
    turn = 0.0
    for e in (es[k] for k in f["edges"]):
        x, y = zip(*((p[0] - axis[0], p[1] - axis[1]) for p in e["pts"]))
        r = [math.hypot(a, b) for a, b in zip(x, y)]
        t = [p[2] for p in e["pts"]]
        if max(r) - min(r) < NEAR and max(t) - min(t) < NEAR:
            ends += [] if any(math.dist((r[0], t[0]), q) < NEAR for q in ends) else [(r[0], t[0])]
            a = [math.atan2(q, p) for p, q in zip(x, y)]
            turn = max(turn, sum(abs((q - p + math.pi) % (2 * math.pi) - math.pi) for p, q in zip(a, a[1:])))
        else:
            k = r.index(max(r))
            if any(abs(x[k] * b - y[k] * a) > NEAR * r[k] for a, b in zip(x, y)):
                return None
    return ends, turn


def _tip(f: dict, end: tuple[float, float], mid: list) -> float | None:
    """The height where a face with one ring closes over the axis."""
    if f["kind"] == "plane":
        return end[1]
    if f["kind"] == "sphere":
        return f["base"][2] + math.copysign(f["r"], sum(p[1] for p in mid) / len(mid) - end[1])
    if f["kind"] == "cone":
        r, t = max(mid, key=lambda q: math.dist(q, end))
        return end[1] + (t - end[1]) * end[0] / (end[0] - r) if end[0] - r > TOL else None
    return None


def outline(piece: list[dict], edges: dict[int, dict], fr: tuple) -> tuple[list, list] | None:
    """(center [u, v], closed half section [r, t, bulge]) about the frame's normal; None = not turned all over."""
    faces, es = G.to_frame(piece, edges, fr)
    axis = next((f["base"][:2] for f in faces if f["kind"] in ("cylinder", "cone", "torus") and parallel(f["axis"], (0, 0, 1))), None)
    if axis is None:
        return None
    segs: list[list] = []                                    # [start, end, a point between | None, turn covered]
    for f in faces:
        if f["kind"] == "plane":
            fits = parallel(f["n"], (0, 0, 1))
        else:
            fits = f["kind"] in REVOLVED and math.dist(f["base"][:2], axis) < TOL and (
                f["kind"] == "sphere" or parallel(f["axis"], (0, 0, 1)))
        got = _rings(f, es, axis) if fits else None
        if not got:
            return None
        ends, turn = got
        mid = [(math.dist(p[:2], axis), p[2]) for p, _ in (G.on_face(f) or [(f["pt"], None)])]
        if len(ends) == 1:
            tip = _tip(f, ends[0], mid)
            ends += [(0.0, tip)] if tip is not None else []
        if len(ends) != 2:
            return None
        m = max(mid, key=lambda q: min(math.dist(q, p) for p in ends)) if f["kind"] in ("torus", "sphere") else None
        twin = next((s for s in segs if (s[2] is None) == (m is None) and any(
            math.dist(s[i], ends[0]) < NEAR and math.dist(s[1 - i], ends[1]) < NEAR for i in (0, 1))), None)
        if twin:                                             # a face split along the axis: its other half
            twin[3] += turn
        else:
            segs.append([*ends, m, turn])
    if any(s[3] < FULL for s in segs):
        return None
    first = next((s for s in segs if min(s[0][0], s[1][0]) < TOL), segs[0])          # from the axis, if it gets there
    segs.remove(first)
    chain = [first[:3] if first[0][0] <= first[1][0] else [first[1], first[0], first[2]]]
    while segs:
        hit = next(((s, j) for s in segs for j in (0, 1) if math.dist(s[j], chain[-1][1]) < NEAR), None)
        if hit is None:
            return None
        s, j = hit
        segs.remove(s)
        chain.append([s[j], s[1 - j], s[2]])
    end = chain[-1][1]
    closed = math.dist(chain[0][0], end) < NEAR
    if not closed and (chain[0][0][0] > TOL or end[0] > TOL):
        return None
    pts = [[*p, G.bulge_through(p, m, q) if m else 0.0] for p, q, m in chain]
    return list(axis), G.simplify(pts + ([] if closed else [[*end, 0.0]]))


def read(piece: list[dict], edges: dict[int, dict], plane: str | None, fr: tuple, volume: float | None) -> dict | None:
    """The piece as one turned layer, in the form of shape_geom's readings."""
    got = outline(piece, edges, fr)
    if got is None:
        return None
    center, pts = got
    t = [p[1] for p in G.outline_points(pts)]
    layer = {"type": "turned", "center": center, "outline": pts, "from": min(t), "to": max(t)}
    v = G._volume(layer)
    pct = 100 * v / volume if volume else None
    return {"layers": [layer], "holes": [], "unresolved": [], "volume": v, "approx": False, "steps": 1, "plane": plane, "frame": fr,
            "explained_pct": pct, "complete": pct is None or abs(pct - 100) < 0.1}

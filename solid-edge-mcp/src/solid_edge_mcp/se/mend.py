"""Holes in a smooth skin: a patch that Solid Edge refuses (it folds over itself) is replaced by a surface through the edges of its neighbours
(gotchas G103). Patches are the surfaces of mesh_grid.skin_of, places are mm."""
from __future__ import annotations

from typing import Any

import numpy as np

from . import dome, skin
from ..core.util import safe

SAME = 0.004                   # mm: an edge lies on the border of a patch
MEET = 0.01                    # mm: two edges end in the same point
FEW = 50                       # one patch in so many may be missing (always one; up to 4 of a skin with 60), else the skin is no good


def allowed(n: int) -> int:
    """How many of n patches may be missing."""
    return max(1, n // FEW, min(4, n // 15))


def sides(s: dict) -> list[np.ndarray]:
    """The borders of a patch as lines of points; a border that is only a point is left out."""
    w, ends = np.linspace(0, 1, 201), np.array([0.0, 1.0])
    u0, u1, v0, v1 = s["ku"][s["ou"] - 1], s["ku"][s["nu"]], s["kv"][s["ov"] - 1], s["kv"][s["nv"]]
    a = skin.sampled(s, u0 + w * (u1 - u0), v0 + ends * (v1 - v0))
    b = skin.sampled(s, u0 + ends * (u1 - u0), v0 + w * (v1 - v0))
    return [x for x in (a[0], b[:, 1], a[1], b[:, 0]) if np.linalg.norm(np.diff(x, axis=0), axis=1).sum() > SAME]


def on_line(points: Any, line: np.ndarray, near: float = SAME) -> bool:
    """All points lie on a line of points."""
    p, a, d = np.asarray(points, float)[:, None], line[:-1], np.diff(line, axis=0)
    t = np.clip(((p - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-30), 0, 1)
    return bool((np.linalg.norm(a + t[..., None] * d - p, axis=2).min(1) < near).all())


def beside(surfaces: list[dict], group: list[int]) -> list[int]:
    """The patches that share a border with the group."""
    box = [(p.min(0) - MEET, p.max(0) + MEET) for p in (np.asarray(s["poles"], float) for s in surfaces)]
    lines = [x for g in group for x in sides(surfaces[g])]
    lo, hi = np.min([box[g][0] for g in group], 0), np.max([box[g][1] for g in group], 0)
    out = []
    for k, s in enumerate(surfaces):
        if k not in group and (box[k][1] >= lo).all() and (box[k][0] <= hi).all():
            if any(on_line(x[::100], y) or on_line(y[::100], x) for x in sides(s) for y in lines):
                out.append(k)
    return out


def groups(surfaces: list[dict], missing: list[int]) -> list[list[int]]:
    """Missing patches side by side are one hole."""
    out, left = [], list(missing)
    while left:
        g, new = [left.pop(0)], True
        while new:
            new = [k for k in beside(surfaces, g) if k in left]
            g += new
            left = [k for k in left if k not in new]
        out.append(sorted(g))
    return out


def closed(rim: list) -> bool:
    """The edges (start, middle, end) make one or more closed loops: every end is met by exactly one other end."""
    ends = np.array([p for three in rim for p in (three[0], three[2])], float)
    return len(ends) > 0 and all((np.linalg.norm(ends - p, axis=1) < MEET).sum() == 2 for p in ends)


def opening(doc: Any, surfaces: list[dict], at: dict[int, int], group: list[int]) -> tuple[list, list, list[int]]:
    """The edges round a hole: (Solid Edge edges, their start / middle / end, the patches they belong to)."""
    lines = [x for g in group for x in sides(surfaces[g])]
    edges, threes, whose = [], [], []
    for k in beside(surfaces, group):
        if k not in at:
            continue
        es = doc.Constructions.Item(at[k]).Body.Edges(1)     # by number: a handle from before the last feature can fail
        for e in (es.Item(j) for j in range(1, es.Count + 1)):
            three = dome._three(e)
            if any(on_line(three, x) for x in lines) and not any(np.linalg.norm(np.subtract(three[1], t[1])) < MEET for t in threes):
                edges.append(e)
                threes.append(three)
                whose.append(k)
    return edges, threes, whose


def fill(doc: Any, surfaces: list[dict], at: dict[int, int], missing: list[int]) -> tuple[dict, list[str]]:
    """Close the holes that the missing patches leave. at: patch -> its number in Constructions; a patch that gives way leaves it, the new surfaces
    come in with negative keys. Returns their features by these keys, and notes. [LIVE 2026-12-26] A hole that is a sliver is refused (E_NOINTERFACE): then one or two
    neighbours give way and the larger opening is filled. With DelayCompute on every call fails."""
    cons, made, notes = doc.Constructions, {}, []
    for hole in groups(surfaces, missing):
        near = [k for k in beside(surfaces, hole) if k in at]
        why = "its neighbours don't make a closed opening"
        for more in [[]] + [[k] for k in near] + [[a, b] for i, a in enumerate(near) for b in near[i + 1:]]:
            edges, threes, _ = opening(doc, surfaces, at, hole + more)
            if not closed(threes):
                continue
            n = cons.Count
            try:
                feat = cons.SurfaceByBoundaries.Add(len(edges), edges)
            except Exception as e:  # noqa: BLE001 - the next larger opening
                why = f"{e}"[:120]
                continue
            if cons.Count == n + 1 and safe(lambda: cons.Item(cons.Count).Body.Faces(1).Count):
                made[-cons.Count] = feat[0] if isinstance(feat, tuple) else feat
                at[-cons.Count] = cons.Count
                for k in more:
                    del at[k]
                p = np.concatenate([sides(surfaces[k])[0] for k in hole + more]).mean(0)
                notes.append(f"{len(hole + more)} surface(s) near {[round(float(x), 1) for x in p]} would fold over themselves: replaced by one smooth surface "
                             "between the neighbours")
                break
        else:
            p = np.asarray(surfaces[hole[0]]["poles"], float).mean(0)
            raise RuntimeError(f"the surface near {[round(float(x), 1) for x in p]} folds over itself and the hole can't be filled: {why}")
    return made, notes

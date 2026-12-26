"""section_outlines: the outlines where planes cut through a body (mesh or exact), as lines, arcs and circles for the sketch tools or as
even points for section_body. Works on triangles (numpy only, mm); reads the body once however many cuts are asked for.

A mesh has its corners ON the shape it was made from, its flat facets dip inside it: a round outline takes its radius from the corners."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from ..trace.measure import as_arcs

AXES = {"top": (2, 0, 1), "front": (1, 0, 2), "right": (0, 1, 2)}      # normal, a, b
SHARP = math.radians(28)     # the facets of a rounding turn less than this from each other
MOST = 40                       # outlines in one answer
MOST_CORNERS = 60               # corners written out for one outline: more = ask for points


def frame(plane: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(origin, normal, a, b) of top / front / right or {"point": [...], "normal": [...]}."""
    if isinstance(plane, dict):
        try:
            o, n = np.array(plane["point"], float), np.array(plane["normal"], float)
        except (KeyError, TypeError, ValueError):
            raise ValueError('a tilted plane is {"point": [x, y, z], "normal": [x, y, z]}') from None
        if o.shape != (3,) or n.shape != (3,) or np.linalg.norm(n) < 1e-9:
            raise ValueError('a tilted plane is {"point": [x, y, z], "normal": [x, y, z]}, the normal not zero')
        n /= np.linalg.norm(n)
        a = np.cross([0.0, 0.0, 1.0], n)
        a = a / np.linalg.norm(a) if np.linalg.norm(a) > 1e-6 else np.array([1.0, 0.0, 0.0])
        return o, n, a, np.cross(n, a)
    k = AXES.get(str(plane).strip().lower())
    if k is None:
        raise ValueError('plane must be top, front, right or {"point": [x, y, z], "normal": [x, y, z]}')
    e = np.eye(3)
    return np.zeros(3), e[k[0]], e[k[1]], e[k[2]]


def weld(t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    v, inv = np.unique(np.round(t.reshape(-1, 3), 5), axis=0, return_inverse=True)
    return v, inv.reshape(-1, 3)


def cut(v: np.ndarray, f: np.ndarray, o: np.ndarray, n: np.ndarray) -> list[tuple[np.ndarray, bool]]:
    """[(points on the plane in order, closed)] of the welded triangles; a plane through corners is taken a hair beside them."""
    d = (v - o) @ n
    while (np.abs(d) < 1e-7).any():
        d = d + 1.37e-6
    up = d[f] > 0
    hit = f[up.any(1) & ~up.all(1)]
    ends: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for tri in hit:
        ks = [(int(min(i, j)), int(max(i, j))) for i, j in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])) if (d[i] > 0) != (d[j] > 0)]
        if len(ks) == 2 and ks[0] != ks[1]:
            ends.setdefault(ks[0], []).append(ks[1])
            ends.setdefault(ks[1], []).append(ks[0])
    out = []
    while ends:
        start = next((k for k, x in ends.items() if len(x) == 1), None) or next(iter(ends))
        line, k, closed = [start], start, False
        while ends.get(k):
            m = ends[k].pop()
            ends[m].remove(k)
            for x in (k, m):
                if not ends[x]:
                    del ends[x]
            if m == start:
                closed = True
                break
            line.append(m)
            k = m
        i, j = np.array(line).T
        w = (d[i] / (d[i] - d[j]))[:, None]
        out.append((v[i] * (1 - w) + v[j] * w, closed))
    return out


def joined(lines: list[tuple[np.ndarray, bool]], near: float) -> list[tuple[np.ndarray, bool]]:
    """Open runs whose ends lie within `near` of each other become one, closest ends first: the faces of an exact body are cut into
    facets one by one, so that two neighbours don't share the corners along a curved edge."""
    done, runs = [x for x in lines if x[1]], [p for p, closed in lines if not closed]
    pairs = []
    for i, p in enumerate(runs):
        for j, q in enumerate(runs[i:], i):
            for a in (0, -1):
                for b in (0, -1):
                    if (i, a) < (j, b) and (d := float(np.linalg.norm(p[a] - q[b]))) <= near:
                        pairs.append((d, i, a, j, b))
    mate: dict[tuple[int, int], tuple[int, int]] = {}
    for _, i, a, j, b in sorted(pairs):
        if (i, a) not in mate and (j, b) not in mate:
            mate[i, a], mate[j, b] = (j, b), (i, a)
    left = set(range(len(runs)))
    while left:
        ends = [(i, a) for i in sorted(left) for a in (0, -1) if (i, a) not in mate]
        k, start = ends[0] if ends else (min(left), 0)       # begin at a free end, else anywhere in a ring
        first, line, closed = (k, start), [], False
        while k in left:
            left.discard(k)
            nxt = mate.get((k, -1 - start))
            closed = nxt == first
            p = runs[k] if start == 0 else runs[k][::-1]
            line.append(p[:-1] if nxt and len(p) > 2 else p)      # the next run starts at the same place
            if nxt is None or closed:
                break
            k, start = nxt
        done.append((np.concatenate(line), closed))
    return done


def area(p: np.ndarray) -> float:
    x, y = p[:, 0], p[:, 1]
    return float((x * np.roll(y, -1) - y * np.roll(x, -1)).sum() / 2)


def plain(p: np.ndarray, closed: bool, tol: float = 1e-3) -> np.ndarray:
    """Without double points and the points in the middle of a straight stretch (the diagonals of flat cells)."""
    keep = np.linalg.norm(p - np.roll(p, 1, 0), axis=1) > 1e-5
    keep[0] |= not closed
    p = p[keep]
    if len(p) < 4:
        return p
    a, b = np.roll(p, 1, 0), np.roll(p, -1, 0)
    u, w = b - a, p - a
    off = np.abs(u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]) / np.maximum(np.linalg.norm(u, axis=1), 1e-12)
    drop = (off < tol) & ((u * w).sum(1) > 0)
    if not closed:
        drop[[0, -1]] = False
    drop[1:] &= ~drop[:-1]                                   # two in a row: look again without the first
    return plain(p[~drop], closed, tol) if drop.any() and (~drop).sum() >= 3 else p


def round_of(p: np.ndarray, tol: float) -> tuple[np.ndarray, float] | None:
    """(centre, radius) when the closed outline is a circle: the corners on it, everything else no deeper than a facet dips."""
    if len(p) < 8:
        return None
    m = p.mean(0)
    q = p - m
    s = np.linalg.lstsq(np.c_[2 * q, np.ones(len(q))], (q ** 2).sum(1), rcond=None)[0]
    r = np.linalg.norm(q - s[:2], axis=1)
    top = float(r.max())
    t = np.sort(np.arctan2(*(p - m - s[:2]).T[::-1]))
    step = float(np.diff(np.r_[t, t[0] + 2 * math.pi]).max())
    dip = 1.5 * top * (1 - math.cos(min(step, 1.0)))         # the points may show the facets cut in halves (diagonals)
    return (m + s[:2], top) if step < 0.8 and np.ptp(r) <= min(max(dip, 1e-3), max(tol, 0.035 * top)) else None


def breaks(p: np.ndarray, closed: bool, tol: float) -> list[int]:
    """Where a line of points bends sharply, and where a long straight side meets the short facets of a rounding: an arc must never bridge
    those (the corners of a rectangle lie on a circle, too). closed: p without the first point again. The sharpest place comes first."""
    s = np.roll(p, -1, 0) - p
    n = np.linalg.norm(s, axis=1)
    back = np.roll(s, 1, 0)
    turn = np.abs(np.arctan2(back[:, 0] * s[:, 1] - back[:, 1] * s[:, 0], (back * s).sum(1)))
    a, b = np.roll(n, 1), n                                  # the side before and after each point; one short side alone is only the
    long = np.maximum(a, b)                                  # diagonal of a cell close to its corner
    next_short = np.where(a > b, np.roll(n, -1), np.roll(n, 2)) * 4 < long
    hit = (turn > SHARP) | ((long > 4 * np.minimum(a, b)) & (long > 10 * tol) & next_short)
    if not closed:
        hit[[0, -1]] = False
    k = np.flatnonzero(hit)
    return k[np.argsort(-turn[k], kind="stable")].tolist() or ([int(np.argmax(turn))] if closed else [])


def corners(p: np.ndarray, at: list[int], tol: float) -> tuple[list[list[float]], float]:
    """An open run of points, cut at the places `at`, as [a, b, bulge] corners."""
    at = sorted({0, len(p) - 1, *at})
    out, miss = [], 0.0
    for i, j in zip(at, at[1:]):
        if j == i + 1:
            out.append([float(p[i, 0]), float(p[i, 1]), 0.0])
            continue
        part, m = as_arcs(p[i:j + 1], tol, j - i < 400)
        out += part[:-1]
        miss = max(miss, m)
    return out + [[float(p[-1, 0]), float(p[-1, 1])]], miss


def inside(p: np.ndarray, q: np.ndarray) -> bool:
    a, b = q, np.roll(q, -1, 0)
    c = (a[:, 1] > p[1]) != (b[:, 1] > p[1])
    a, b = a[c], b[c]
    return bool((p[0] < a[:, 0] + (p[1] - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])).sum() % 2)


def spaced(p: np.ndarray, closed: bool, n: int) -> np.ndarray:
    """n points at even distances; a closed outline starts where a ray from its middle to +a leaves it, so that cuts line up."""
    if closed:
        lo, hi = p.min(0), p.max(0)
        m = (lo + hi) / 2
        a, b = p, np.roll(p, -1, 0)
        c = np.flatnonzero((a[:, 1] > m[1]) != (b[:, 1] > m[1]))
        x = a[c, 0] + (m[1] - a[c, 1]) * (b[c, 0] - a[c, 0]) / (b[c, 1] - a[c, 1])
        k = int(np.argmax(x))
        p = np.vstack([[x[k], m[1]], p[(np.arange(len(p)) + c[k] + 1) % len(p)], [x[k], m[1]]])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, s[-1], n + 1)[:-1] if closed else np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, p[:, k]) for k in (0, 1)], 1)


def describe(p: np.ndarray, closed: bool, tol: float, points: int | None, at3: Any) -> dict:
    """One outline: size, circle or corners, or even points."""
    lo, hi = p.min(0), p.max(0)
    out: dict[str, Any] = {"closed": closed, "min": lo, "max": hi}
    if closed and area(p) < 0:
        p = p[::-1]
    c = round_of(p, tol) if closed else None
    if c:
        out["circle"] = {"center": c[0], "center_3d": at3(c[0][None])[0], "diameter": 2 * c[1]}
    if points:
        q = spaced(p, closed, points)
        if c:                                                # facets dip inside the circle: the points go onto it
            q = c[0] + (q - c[0]) * (c[1] / np.linalg.norm(q - c[0], axis=1))[:, None]
        out["points_3d"] = at3(q)
    elif not c:
        q = plain(p, closed)
        if closed:
            q = np.roll(q, -breaks(q, True, tol)[0], 0)
            at = breaks(q, True, tol)
            q = np.vstack([q, q[:1]])
        else:
            at = breaks(q, False, tol) if len(q) > 3 else []
        arcs, miss = corners(q, at, tol)
        out["off"] = miss
        arcs = arcs[:-1] if closed else arcs
        if len(arcs) <= MOST_CORNERS:
            out["outline"] = arcs
        else:
            out["note"] = f"free-form: {len(arcs)} corners within the tolerance. Ask for points (e.g. 24), or a larger tolerance."
    return out


def sections(t: np.ndarray, plane: Any, at: list[float], tol: float = 0.1, points: int | None = None) -> list[dict]:
    """[{at, outlines}] of the triangles t; everything in mm."""
    o, n, a, b = frame(plane)
    v, f = weld(t)
    lo, hi = float(((v - o) @ n).min()), float(((v - o) @ n).max())
    out = []
    for z in at:
        base = o + n * z

        def at3(q: np.ndarray, base: np.ndarray = base) -> np.ndarray:
            return base + q[:, :1] * a + q[:, 1:2] * b
        flat = [(np.stack([(p - base) @ a, (p - base) @ b], 1), closed) for p, closed in joined(cut(v, f, base, n), tol)]
        flat = [(p, c) for p, c in flat if np.ptp(p, axis=0).max() > max(1e-3, tol / 10)]
        flat.sort(key=lambda x: -abs(area(x[0])) if x[1] else 0.0)
        rows = []
        for i, (p, closed) in enumerate(flat):
            d = describe(p, closed, tol, points, at3)
            around = sum(inside(p[0], q) for j, (q, c) in enumerate(flat) if c and j != i)
            if around % 2:
                d["opening"] = True                          # empty inside: a hole or the inner side of a wall
            rows.append(d)
        out.append({"at": z, "outlines": rows, **({} if rows else {"note": f"no cut here: the body runs from {lo:.3f} to {hi:.3f} mm"})})
    return out


def _out(x: Any, f: float, key: str = "") -> Any:
    """mm -> the units asked for, rounded; a bulge stays."""
    if isinstance(x, dict):
        return {k: _out(y, f, k) for k, y in x.items()}
    if isinstance(x, np.ndarray):
        return [_out(y, f, key) for y in x] if x.ndim > 1 else [round(float(y) / f, 4) for y in x]
    if isinstance(x, list):
        if key == "outline":
            return [[round(p[0] / f, 4), round(p[1] / f, 4), *([round(p[2], 5)] if len(p) > 2 and abs(p[2]) > 1e-6 else [])] for p in x]
        return [_out(y, f, key) for y in x]
    return round(x / f, 4) if isinstance(x, float) else x


def section_outlines(doc: Any, body: str | None, plane: Any, at: list[float], points: int | None, tolerance: float | None, units: str) -> dict:
    from . import design, mesh_copy, shape_read
    f = design._factor(units)
    if points is not None and not 3 <= points <= 200:
        raise ValueError("points must be 3 to 200 per outline")
    if not at or len(at) > 30:
        raise ValueError("at: 1 to 30 places along the plane's normal")
    tol = 0.1 if tolerance is None else float(tolerance) * f
    if not tol > 0:
        raise ValueError("tolerance must be more than 0")
    if isinstance(plane, dict) and isinstance(plane.get("point"), list):
        plane = {**plane, "point": [float(c) * f for c in plane["point"]]}
    frame(plane)
    name, b = shape_read.find_body(doc, body)
    mesh = mesh_copy.is_mesh(b)
    res = sections(mesh_copy.triangles(b, min(tol / 4, 0.05)), plane, [float(z) * f for z in at], tol, points)
    left = MOST
    for s in res:
        if len(s["outlines"]) > left:
            s["left_out"] = len(s["outlines"]) - max(left, 0)
            s["outlines"] = s["outlines"][:max(left, 0)]
        left -= len(s["outlines"])
    return {"document": doc.FullName, "body": name, "units": units, "plane": plane if isinstance(plane, str) else "own", "mesh": mesh,
            "sections": _out(res, f)}

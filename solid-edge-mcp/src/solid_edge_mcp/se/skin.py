"""Smooth skins through cross-sections, as exact B-spline surfaces (numpy only, mm).

A body through any number of sections: every section is a closed outline of the same number of points, some of them corners.
Between two corners runs one side, and body() lays one surface through that side of all sections. Neighbours share the curve
through their common corners exactly, so the sides and the two end faces close to a solid without gaps."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from .nurbs import _many_basis, clamp

FLAT = 1e-3                 # mm: a section this flat gets a flat end face
NEAR = 0.05                 # mm: an end section this close to a plane is one with rounded coordinates: it is put into the plane


def params(points: np.ndarray, power: float = 1.0) -> np.ndarray:
    """Chord length parameters 0..1 along axis 0, averaged over axis 1: points (n, m, 3) or (n, 3). power 0.5: steps by the root
    of the chords, for curves with tight places between long stretches."""
    p = points.reshape(len(points), -1, 3)
    if not np.isfinite(p).all():
        raise ValueError("every coordinate must be a finite number")
    d = np.linalg.norm(np.diff(p, axis=0), axis=2) ** power
    total = d.sum(0)
    use = total > 1e-9
    if not use.any():
        raise ValueError("points lie on top of each other")
    t = np.concatenate([[0.0], np.cumsum((d[:, use] / total[use]).mean(1))])
    if (np.diff(t) < 1e-9).any():
        raise ValueError("two neighbouring points or sections are the same")
    return t / t[-1]


def knots(t: np.ndarray, order: int) -> np.ndarray:
    """Knots for a curve of this order through points at t (averaging): as many poles as points."""
    n = len(t)
    inner = [t[i:i + order - 1].mean() for i in range(1, n - order + 1)]
    return np.concatenate([[0.0] * order, inner, [1.0] * order])


def basis(k: np.ndarray, order: int, t: Any, d: int = 0) -> np.ndarray:
    """(len(t), poles): value (or first, second derivative) of every B-spline at t."""
    t = np.asarray(t, float)
    first, *b = _many_basis(k, order, t)
    out = np.zeros((len(t), len(k) - order))
    np.put_along_axis(out, first[:, None] + np.arange(order), b[d], 1)
    return out


def greville(k: np.ndarray, order: int) -> np.ndarray:
    return np.array([k[i + 1:i + order].mean() for i in range(len(k) - order)])


def through(grid: np.ndarray, tu: np.ndarray, tv: np.ndarray, loop_u: bool = False, loop_v: bool = False) -> dict:
    """The surface through a grid of points (nv, nu, 3) at the parameters tu, tv. loop: runs back into its start there (the
    parameters without the last one, 1)."""
    kv, ov, p = _solved(grid, tv, loop_v)
    ku, ou, p = _solved(p.transpose(1, 0, 2), tu, loop_u)
    s = surface(p.transpose(1, 0, 2), ku, kv, ou, ov)
    return clamp(s) if loop_u or loop_v else s


def _solved(points: np.ndarray, t: np.ndarray, loop: bool) -> tuple[np.ndarray, int, np.ndarray]:
    """(knots, order, poles) of the smooth curve through points (n, ...) at t."""
    if loop:
        k, c = _loop_curve(t, points)
        return k, 4, c
    order = min(4, len(t))
    k = knots(t, order)
    return k, order, np.linalg.solve(basis(k, order, t), points.reshape(len(t), -1)).reshape(points.shape)


def surface(poles: np.ndarray, ku: Any, kv: Any, ou: int, ov: int) -> dict:
    """poles (nv, nu, 3) -> the surface as nurbs.py has it, u running fastest."""
    nv, nu = poles.shape[:2]
    return {"ou": ou, "ov": ov, "nu": nu, "nv": nv, "ku": [float(x) for x in ku], "kv": [float(x) for x in kv], "w": None,
            "poles": poles.reshape(-1, 3).tolist()}


def sides_of(sections: Any, corners: list[int]) -> list[np.ndarray]:
    """[(sections, points of the side, 3)]: side j runs from corner j to corner j + 1."""
    p = np.asarray(sections, float)
    n, c = p.shape[1], sorted(corners)
    return [p[:, [i % n for i in range(a, b + 1)]] for a, b in zip(c, c[1:] + [c[0] + n])]


def body(sections: Any, corners: list[int], loop: bool = False, at: Any = None) -> dict:
    """{"sides": [surface], "caps": [end face at the first section, at the last]} for sections (s, n, 3), 2 or more.
    corners: the points where an edge runs along the body (none = one round smooth side). A cap of None is flat: Solid Edge
    closes it. loop: the last section runs back into the first, no ends. at: the parameters of the sections (0 ... 1)."""
    p = np.array(sections, float)
    if len(p) < (3 if loop else 2):
        raise ValueError(f"a body needs at least {3 if loop else 2} sections")
    if len(corners) == 1:
        raise ValueError("one corner makes no side: give 2 or more corners, or none for a smooth outline")
    for i in () if loop else (0, -1):
        if FLAT <= flat(p[i]) < NEAR:
            p[i] = _flattened(p[i])
    ends = [] if loop else [flat(p[0]) < FLAT, flat(p[-1]) < FLAT]
    if not all(ends) and len(corners) != 4:
        raise ValueError("an end section that doesn't lie in one plane needs exactly 4 corners")
    if at is None:
        at = params(np.concatenate([p, p[:1]]))[:-1] if loop else params(p)
    if not corners:
        t = params(np.concatenate([p, p[:, :1]], 1).transpose(1, 0, 2))[:-1]
        return {"sides": [through(p, t, at, True, loop)], "caps": [None] * len(ends), "at": at, "tu": [t]}
    parts = sides_of(p, corners)
    tu = [params(s.transpose(1, 0, 2)) for s in parts]
    if not all(ends):
        _face_to_face(parts, tu)
    skins = [through(s, u, at, False, loop) for s, u in zip(parts, tu)]
    return {"sides": skins, "caps": [None if e else _cap(skins, i) for i, e in zip((0, -1), ends)], "at": at, "tu": tu}


def _face_to_face(parts: list[np.ndarray], tu: list[np.ndarray]) -> None:
    """Opposite sides get the same knots, so that the Coons patch at the end is exact."""
    for a, b in ((0, 2), (1, 3)):
        if len(tu[a]) == len(tu[b]):
            tu[a] = (tu[a] + 1 - tu[b][::-1]) / 2
            tu[b] = 1 - tu[a][::-1]
        elif min(len(tu[a]), len(tu[b])) == 2:               # a straight side across from a curved one: a point for each of its points
            few, many = (a, b) if len(tu[a]) == 2 else (b, a)
            tu[few] = 1 - tu[many][::-1]
            p = parts[few]
            parts[few] = p[:, :1] + (p[:, -1:] - p[:, :1]) * tu[few][None, :, None]
        else:
            raise ValueError(f"an end section that doesn't lie in one plane: sides {a} and {b} need the same number of points, or one of "
                             "them only its two ends")


def _cap(skins: list[dict], end: int) -> dict:
    """The end face: the Coons patch between the four end curves, flat when they lie in one plane."""
    c = [np.asarray(s["poles"], float).reshape(s["nv"], s["nu"], 3)[end] for s in skins]
    bottom, right, top, left = c[0], c[1], c[2][::-1], c[3][::-1]
    (ku, ou), (kv, ov) = (skins[0]["ku"], skins[0]["ou"]), (skins[1]["ku"], skins[1]["ou"])
    gu, gv = greville(np.asarray(ku), ou)[None, :, None], greville(np.asarray(kv), ov)[:, None, None]
    ruled = (1 - gv) * bottom[None] + gv * top[None] + (1 - gu) * left[:, None] + gu * right[:, None]
    both = (1 - gv) * ((1 - gu) * bottom[0] + gu * bottom[-1]) + gv * ((1 - gu) * top[0] + gu * top[-1])
    return surface(ruled - both, ku, kv, ou, ov)


def flat(points: Any) -> float:
    """How far the points lie off their best plane."""
    p = np.asarray(points, float)
    q = p - p.mean(0)
    return float(np.abs(q @ np.linalg.svd(q, full_matrices=False)[2][2]).max())


def _flattened(p: np.ndarray) -> np.ndarray:
    """The points moved into their best plane."""
    q = p - p.mean(0)
    n = np.linalg.svd(q, full_matrices=False)[2][2]
    return p - (q @ n)[:, None] * n


def normal(points: Any) -> np.ndarray:
    """The normal of a closed outline, right-handed to the way its points go round."""
    p = np.asarray(points, float)
    n = np.cross(p, np.roll(p, -1, 0)).sum(0)
    return n / max(math.sqrt(float(n @ n)), 1e-12)


# ---- one skin through any number of curves ----------------------------------------
def _loop_curve(t: np.ndarray, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(knots, poles) of the closed smooth curve through points at t (t[0] = 0, the period is 1): points (n, ...)."""
    n = len(t)
    k = np.concatenate([t - 1, t, t + 1, t + 2])[n - 3:2 * n + 4]
    b = basis(k, 4, t)
    m = b[:, 3:].copy()
    m[:, n - 3:] += b[:, :3]
    c = np.linalg.solve(m, points.reshape(n, -1)).reshape(points.shape)
    return k, np.concatenate([c[-3:], c])


def resampled(points: Any, n: int, closed: bool) -> np.ndarray:
    """n points at even steps of length along the smooth curve through the given ones (a closed one: without the last point)."""
    p = np.asarray(points, float)
    if closed:
        t = params(np.concatenate([p, p[:1]]))[:-1]
        k, c = _loop_curve(t, p)
        order = 4
    else:
        t, order = params(p), min(4, len(p))
        k = knots(t, order)
        c = np.linalg.solve(basis(k, order, t), p)
    fine = np.linspace(0, 1, 40 * len(p) + 1)
    q = basis(k, order, np.minimum(fine, 1 - 1e-12) if closed else fine) @ c
    run = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    want = np.interp(np.linspace(0, run[-1], n + 1 if closed else n), run, fine)
    out = basis(k, order, np.minimum(want, 1 - 1e-12) if closed else want) @ c
    return out[:-1] if closed else out


def _lined_up(curves: list[np.ndarray], closed: bool) -> np.ndarray:
    """Every curve turned (and, when closed, started) so that it runs along the one before it with the least twist."""
    out = [curves[0]]
    for c in curves[1:]:
        a, ways = out[-1] - out[-1].mean(0), []
        for d in (c, c[::-1]):
            q = d - d.mean(0) if closed else d - (d.mean(0) if len(curves) else 0)
            for k in range(len(c)) if closed else (0,):
                ways.append((float(((np.roll(q, -k, 0) - a) ** 2).sum()), len(ways), np.roll(d, -k, 0)))
        out.append(min(ways, key=lambda w: w[:2])[2])
    return np.array(out)


def skin(curves: list, closed: bool = False) -> dict:
    """The smooth surface through 2 or more curves (each a list of points, 2 or more; closed: loops without their last point,
    3 or more). u runs along the curves, v from the first to the last."""
    cs = [np.asarray(c, float) for c in curves]
    if len(cs) < 2:
        raise ValueError("a skin needs at least 2 curves")
    if closed:
        cs = [c[:-1] if len(c) > 1 and np.linalg.norm(c[0] - c[-1]) < 1e-6 else c for c in cs]
    if min(len(c) for c in cs) < (3 if closed else 2):
        raise ValueError(f"every curve needs at least {3 if closed else 2} points")
    if len({len(c) for c in cs}) > 1:                        # as given when the counts agree: the skin meets the points exactly
        n = max(len(c) for c in cs)
        cs = [c if len(c) == n else resampled(c, n, closed) for c in cs]
    grid = _lined_up(cs, closed)
    tv = params(grid)
    if not closed:
        return through(grid, params(grid.transpose(1, 0, 2)), tv)
    t = params(np.concatenate([grid, grid[:, :1]], 1).transpose(1, 0, 2))[:-1]
    return through(grid, t, tv, True)


# ---- looking at a finished set of sides -------------------------------------------
def spans(s: dict) -> tuple[np.ndarray, np.ndarray]:
    """The parameters where the pieces of the surface meet, along u and along v."""
    ku, kv = np.asarray(s["ku"]), np.asarray(s["kv"])
    return np.unique(ku[s["ou"] - 1:s["nu"] + 1]), np.unique(kv[s["ov"] - 1:s["nv"] + 1])


def sampled(s: dict, u: Any, v: Any, du: int = 0, dv: int = 0) -> np.ndarray:
    """(len(v), len(u), 3): points of the surface (or its derivatives) on a grid of parameters."""
    p = np.asarray(s["poles"], float).reshape(s["nv"], s["nu"], 3)
    return np.einsum("vj,jik,ui->vuk", basis(np.asarray(s["kv"]), s["ov"], v, dv), p, basis(np.asarray(s["ku"]), s["ou"], u, du),
                     optimize=True)


def _gauss(t: np.ndarray, n: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Nodes and weights of an exact sum over the pieces between the parameters t."""
    x, w = np.polynomial.legendre.leggauss(n)
    h = np.diff(t) / 2
    return ((t[:-1] + t[1:])[:, None] / 2 + h[:, None] * x).ravel(), (h[:, None] * w).ravel()


def _flux(s: dict) -> float:
    """The volume between the surface and the origin."""
    us, vs = spans(s)
    (u, wu), (v, wv) = _gauss(us), _gauss(vs)
    n = np.cross(sampled(s, u, v, du=1), sampled(s, u, v, dv=1))
    return float(np.einsum("vu,v,u->", (sampled(s, u, v) * n).sum(2), wv, wu) / 3)


def volume(b: dict) -> float:
    """The volume that the sides and end faces of body() enclose (mm3), exact for these surfaces."""
    total = sum(_flux(s) for s in b["sides"])
    for cap, end, sign in zip(b["caps"], (0, -1), (-1, 1)):
        if cap is not None:                                  # u along side 0, v along side 1: its normal looks along the body
            total += sign * _flux(cap)
            continue
        area, some = np.zeros(3), None
        for s in b["sides"]:
            us, vs = spans(s)
            u, w = _gauss(us)
            p, d = sampled(s, u, vs[[end]])[0], sampled(s, u, vs[[end]], du=1)[0]
            some = p[0] if some is None else some
            area += (np.cross(p, d) * w[:, None]).sum(0) / 2
        total += sign * float(some @ area) / 3
    return abs(total)


def folds(b: dict) -> list[float] | None:
    """A point where a side folds back over itself, or None."""
    for s in b["sides"]:
        us, vs = spans(s)
        u = np.unique(np.concatenate([np.linspace(us[i], us[i + 1], 5) for i in range(len(us) - 1)]))
        v = np.unique(np.concatenate([np.linspace(vs[i], vs[i + 1], 5) for i in range(len(vs) - 1)]))
        n = np.cross(sampled(s, u, v, du=1), sampled(s, u, v, dv=1))
        size = np.linalg.norm(n, axis=2)
        bad = np.zeros(size.shape, bool)
        for ax in (0, 1):
            a, c = (n[:-1], n[1:]) if ax == 0 else (n[:, :-1], n[:, 1:])
            hit = (a * c).sum(2) <= 0
            bad[(slice(None, -1), slice(None))[::1] if ax == 0 else (slice(None), slice(None, -1))] |= hit
        bad |= size < 1e-9 * size.max()
        if bad.any():
            j, i = np.argwhere(bad)[0]
            return [round(float(x), 2) for x in sampled(s, u[[i]], v[[j]])[0, 0]]
    return None


def halves(s: dict) -> list[dict]:
    """The surface cut in two at a knot near the middle of v, exactly: a surface closed both ways has no edge to join at."""
    k, o = np.asarray(s["kv"]), s["ov"]
    p = np.asarray(s["poles"], float).reshape(s["nv"], s["nu"], 3)
    inner = spans(s)[1][1:-1]
    m = float(inner[np.argmin(abs(inner - (k[0] + k[-1]) / 2))]) if len(inner) else float(k[0] + k[-1]) / 2
    out = []
    for a, b in ((k[0], m), (m, k[-1])):
        kn = np.concatenate([[a] * o, k[(k > a) & (k < b)], [b] * o])
        g = greville(kn, o)
        c = np.linalg.solve(basis(kn, o, g), (basis(k, o, g) @ p.reshape(s["nv"], -1))).reshape(-1, s["nu"], 3)
        out.append(surface(c, s["ku"], kn, s["ou"], o))
    return out

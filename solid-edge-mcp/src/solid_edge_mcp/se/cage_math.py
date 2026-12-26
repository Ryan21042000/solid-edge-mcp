"""Catmull-Clark arithmetic for subdivision cages (numpy, no Solid Edge).

A cage = points (n x 3) + faces (lists of point numbers). The smooth body does not pass through the cage points; its place at
each of them (the LIMIT point) is a weighted sum of the points around it, so it can be computed, and turned round: which cage
gives a surface that passes through these places? Sharp edges (creases) and open borders are followed exactly.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable

import numpy as np

Edge = tuple[int, int]


def key(a: int, b: int) -> Edge:
    return (a, b) if a < b else (b, a)


def edge_faces(faces: list[list[int]]) -> dict[Edge, list[int]]:
    out: dict[Edge, list[int]] = defaultdict(list)
    for i, f in enumerate(faces):
        for a, b in zip(f, f[1:] + f[:1]):
            out[key(a, b)].append(i)
    return dict(out)


def check(n: int, faces: list[list[int]]) -> None:
    """A cage Solid Edge can hold: every edge on one or two faces, no loose points, no face that names a point twice."""
    for i, f in enumerate(faces):
        if len(f) < 3 or len(set(f)) != len(f):
            raise ValueError(f"face {i} {f}: at least 3 different points")
        if min(f) < 0 or max(f) >= n:
            raise ValueError(f"face {i} {f}: the points are numbered 0 to {n - 1}")
    many = [e for e, fs in edge_faces(faces).items() if len(fs) > 2]
    if many:
        raise ValueError(f"more than two faces meet on the edge(s) {many[:4]}")
    loose = sorted(set(range(n)) - {p for f in faces for p in f})
    if loose:
        raise ValueError(f"point(s) {loose[:8]} are on no face")


ALWAYS = 99            # a crease that stays sharp however far it is subdivided


def levels(faces: list[list[int]], creases: Iterable[Edge] | dict[Edge, int]) -> tuple[dict[Edge, list[int]], dict[Edge, int]]:
    """(faces at each edge, how many steps each crease stays sharp). Open borders are always sharp."""
    ef = edge_faces(faces)
    out = {key(*e): int(s) for e, s in creases.items()} if isinstance(creases, dict) else {key(*e): ALWAYS for e in creases}
    out.update({e: ALWAYS for e, fs in ef.items() if len(fs) == 1})
    return ef, {e: s for e, s in out.items() if s > 0}


def subdivide(points: np.ndarray, faces: list[list[int]], creases: Iterable[Edge] | dict[Edge, int] = ()
              ) -> tuple[np.ndarray, list[list[int]], dict[Edge, int]]:
    """One Catmull-Clark step: (points, quads, creases). The old points come first, then one per edge, then one per face."""
    p = np.asarray(points, float)
    ef, sharp = levels(faces, creases)
    n, edges = len(p), list(ef)
    e_no = {e: n + i for i, e in enumerate(edges)}
    f_pt = np.array([p[f].mean(0) for f in faces])
    e_pt = np.array([(p[a] + p[b]) / 2 if (a, b) in sharp else (p[a] + p[b] + f_pt[ef[(a, b)][0]] + f_pt[ef[(a, b)][1]]) / 4
                     for a, b in edges])
    at_f: dict[int, list[int]] = defaultdict(list)
    at_e: dict[int, list[Edge]] = defaultdict(list)
    for i, f in enumerate(faces):
        for v in f:
            at_f[v].append(i)
    for e in edges:
        at_e[e[0]].append(e)
        at_e[e[1]].append(e)
    v_pt = p.copy()
    for v in range(n):
        s = [e for e in at_e[v] if e in sharp]
        if len(s) == 2:
            v_pt[v] = p[v] * .75 + sum(p[e[0] + e[1] - v] for e in s) * .125
        elif len(s) < 2:
            k = len(at_e[v])
            mids = np.mean([(p[a] + p[b]) / 2 for a, b in at_e[v]], axis=0)
            v_pt[v] = (f_pt[at_f[v]].mean(0) + 2 * mids + (k - 3) * p[v]) / k
    quads, m = [], n + len(edges)
    for i, f in enumerate(faces):
        for j, v in enumerate(f):
            quads.append([v, e_no[key(v, f[(j + 1) % len(f)])], m + i, e_no[key(f[j - 1], v)]])
    new = {key(v, e_no[e]): (s if s >= ALWAYS else s - 1) for e, s in sharp.items() for v in e}
    return np.vstack([v_pt, e_pt, f_pt]), quads, {e: s for e, s in new.items() if s > 0}


def surface_matrix(n: int, faces: list[list[int]], creases: Iterable[Edge] | dict[Edge, int] = (), steps: int = 2) -> np.ndarray:
    """S with  S @ points = places on the smooth surface: first the one at each cage point, then those between them. The
    surface is linear in the cage, so it is worked out once on unit vectors."""
    return surface(np.eye(n), faces, creases, steps)[0]


def limit_matrix(n: int, faces: list[list[int]], creases: Iterable[Edge] | dict[Edge, int] = ()) -> np.ndarray:
    """M with  M @ points = where the smooth surface lies at each cage point."""
    half = max((s for s in levels(faces, creases)[1].values() if s < ALWAYS), default=0)
    return surface_matrix(n, faces, creases, max(1, half))[:n]


def cage_through(targets: np.ndarray, faces: list[list[int]], creases: Iterable[Edge] | dict[Edge, int] = (),
                 fixed: dict[int, list[float]] | None = None, smooth: float = 0.0) -> np.ndarray:
    """The cage whose smooth surface passes through `targets` (one place per cage point). fixed = cage points that stay where
    they are given. smooth > 0 trades a little accuracy for an even cage (a cage pushed too hard gets waves)."""
    t = np.asarray(targets, float)
    n = len(t)
    m = limit_matrix(n, faces, creases)
    a, b = [m], [t]
    if smooth:
        lap = np.eye(n)
        near: dict[int, set[int]] = defaultdict(set)
        for x, y in edge_faces(faces):
            near[x].add(y)
            near[y].add(x)
        for v in range(n):
            lap[v, list(near[v])] = -1 / len(near[v])
        a.append(lap * smooth)
        b.append(lap @ t * smooth)
    if fixed:
        rows = np.zeros((len(fixed), n))
        for i, v in enumerate(fixed):
            rows[i, v] = 1000.0
        a.append(rows)
        b.append(np.array([fixed[v] for v in fixed], float) * 1000.0)
    return np.linalg.lstsq(np.vstack(a), np.vstack(b), rcond=None)[0]


def surface(points: np.ndarray, faces: list[list[int]], creases: Iterable[Edge] | dict[Edge, int] = (), steps: int = 3
            ) -> tuple[np.ndarray, list[list[int]]]:
    """Points ON the smooth surface and the quads between them, `steps` halvings fine."""
    p, f, c = np.asarray(points, float), faces, creases
    for _ in range(steps):
        p, f, c = subdivide(p, f, c)
    return _limit(p, f, c), f


def _limit(p: np.ndarray, faces: list[list[int]], creases: dict[Edge, int]) -> np.ndarray:
    """Where the surface lies at each point of a cage that has only quads (one step at least)."""
    _, sharp = levels(faces, creases)
    around_e: dict[int, set[int]] = defaultdict(set)
    diag = np.zeros_like(p)
    for f in faces:
        for j, v in enumerate(f):
            around_e[v] |= {f[j - 1], f[(j + 1) % 4]}
            diag[v] += p[f[(j + 2) % 4]]
    s_near: dict[int, list[int]] = defaultdict(list)
    for a, b in sharp:
        s_near[a].append(b)
        s_near[b].append(a)
    out = p.copy()
    for v, near in around_e.items():
        s = s_near.get(v, [])
        if len(s) == 2:
            out[v] = (4 * p[v] + p[s[0]] + p[s[1]]) / 6
        elif len(s) < 2:
            k = len(near)
            out[v] = (k * k * p[v] + 4 * p[list(near)].sum(0) + diag[v]) / (k * (k + 5))
    return out


# ---------- wrapping a cage onto a shape ----------
def even(n: int, faces: list[list[int]]) -> np.ndarray:
    """L with  L @ points = how far each point lies from the middle of its neighbours."""
    near: dict[int, set[int]] = defaultdict(set)
    for a, b in edge_faces(faces):
        near[a].add(b)
        near[b].add(a)
    m = np.eye(n)
    for v in range(n):
        m[v, list(near[v])] = -1 / len(near[v])
    return m


def on_triangles(q: np.ndarray, t: np.ndarray) -> np.ndarray:
    """For each q the nearest point of ITS triangle t (n x 3 x 3)."""
    a, u, v = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    w = q - a
    uu, uv, vv, wu, wv = [(x * y).sum(1) for x, y in ((u, u), (u, v), (v, v), (w, u), (w, v))]
    d = np.maximum(uu * vv - uv * uv, 1e-18)
    s, r = (vv * wu - uv * wv) / d, (uu * wv - uv * wu) / d
    inside = (s >= 0) & (r >= 0) & (s + r <= 1)
    out, best = a + s[:, None] * u + r[:, None] * v, np.where(inside, 0.0, np.inf)
    for i in range(3):                                              # else: on one of the sides
        o, e = t[:, i], t[:, (i + 1) % 3] - t[:, i]
        k = (((q - o) * e).sum(1) / np.maximum((e * e).sum(1), 1e-18)).clip(0, 1)
        c = o + k[:, None] * e
        far = np.linalg.norm(q - c, axis=1)
        take = far < best
        out[take], best[take] = c[take], far[take]
    return out


def nearest(q: np.ndarray, places: np.ndarray, owners: np.ndarray, tries: int = 4) -> tuple[np.ndarray, np.ndarray]:
    """(the point of the shape nearest to each q, its distance), over the triangles that own the nearest places."""
    out, dist = np.empty_like(q), np.full(len(q), np.inf)
    for i in range(0, len(q), 400):
        a = q[i:i + 400]
        d2 = (a ** 2).sum(1)[:, None] + (places ** 2).sum(1)[None] - 2 * a @ places.T
        for j in np.argpartition(d2, tries, axis=1)[:, :tries].T:
            c = on_triangles(a, owners[j])
            d = np.linalg.norm(a - c, axis=1)
            take = d < dist[i:i + 400]
            out[i:i + 400][take], dist[i:i + 400][take] = c[take], d[take]
    return out, dist


def sample(tris: np.ndarray, count: int = 6000) -> tuple[np.ndarray, np.ndarray]:
    """Evenly spread places on triangles (n x 3 x 3), each with the triangle it lies on. The same ones every time."""
    c = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    area = np.linalg.norm(c, axis=1)
    tris, area = tris[area > 1e-12], area[area > 1e-12]
    at = np.searchsorted(np.cumsum(area), (np.arange(count) + .5) / count * area.sum()).clip(0, len(tris) - 1)
    r = np.random.default_rng(0).random((count, 2))
    r = np.where(r.sum(1)[:, None] > 1, 1 - r, r)
    t = tris[at]
    return t[:, 0] + r[:, :1] * (t[:, 1] - t[:, 0]) + r[:, 1:] * (t[:, 2] - t[:, 0]), t


def wrap(points: np.ndarray, faces: list[list[int]], creases: Iterable[Edge] | dict[Edge, int], tris: np.ndarray,
         rounds: int = 40, smooth: float = .003) -> tuple[np.ndarray, dict]:
    """The cage whose smooth surface lies on the shape `tris`, starting from `points` (same faces). The surface is pulled to the
    nearest places again and again; places of the shape that the surface doesn't reach pull it too (tips, corners)."""
    p, n = np.asarray(points, float), len(points)
    s, lap = surface_matrix(n, faces, creases, 2), even(n, faces)
    places, owners = sample(tris)
    few = places[::6]
    for k in range(rounds):
        q = s @ p
        goal, _ = nearest(q, places, owners)
        d2 = (few ** 2).sum(1)[:, None] + (q ** 2).sum(1)[None] - 2 * few @ q.T
        back, gap = d2.argmin(1), np.sqrt(np.maximum(d2.min(1), 0))
        pull = (.5 * (gap / (2 * np.median(gap) + 1e-9) - 1).clip(0, 1))[:, None]   # only places the surface really misses
        w = np.sqrt(len(q) / n) * max(.05, 1 - k / (rounds * .6))    # stiff at first, then closer and closer
        fair = np.sqrt(len(q) / n) * smooth
        a = np.vstack([s, s[back] * pull, lap * w, lap * fair])        # the CHANGE stays even; the cage itself only a little
        b = np.vstack([goal, few * pull, lap @ p * w, np.zeros((n, 3))])
        p = np.linalg.lstsq(a, b, rcond=None)[0]
    q = s @ p
    off = nearest(q, places, owners, 20)[1]
    fine, quads = surface(p, faces, creases, 3)
    f = np.array(quads)
    skin = np.concatenate([fine[f[:, [0, 1, 2]]], fine[f[:, [0, 2, 3]]]])
    left = nearest(places[::6], *sample(skin), 20)[1]                   # the other way round: places the surface doesn't reach
    return p, {"largest": float(max(off.max(), left.max())), "typical": float(np.median(np.concatenate([off, left])))}


# ---------- few Solid Edge calls for many points ----------
def plan_moves(now: np.ndarray, to: np.ndarray, tol: float = 1e-4) -> list[dict]:
    """Calls that bring the points from `now` to `to`. Every call costs Solid Edge the same however many points it moves, so
    each one takes as many as it can: a plain move of all that go the same way, or a stretch (own factor along three axes from
    a centre), which can bring any two points to any two places and all others that fit the same stretch."""
    now, to, calls = np.asarray(now, float).copy(), np.asarray(to, float), []
    bases = [np.eye(3)] + [np.linalg.qr(np.random.default_rng(k).normal(size=(3, 3)))[0] for k in (1, 2, 3)]
    while True:
        left = np.flatnonzero(np.linalg.norm(to - now, axis=1) > tol)
        if not len(left):
            return calls
        by, v = np.unique(np.round((to - now)[left] / tol), axis=0, return_inverse=True)[1:][0], None
        big = np.bincount(by.ravel()).argmax()
        same = left[by.ravel() == big]
        best = {"kind": "move", "points": same.tolist(), "by": (to - now)[same].mean(0).tolist()}
        for basis in bases:
            v = _stretch(now @ basis, to @ basis, left, tol)
            if v and len(v[0]) > len(best["points"]):
                pts, factors, centre = v
                best = {"kind": "stretch", "points": pts.tolist(), "centre": (basis @ centre).tolist(), "axes": basis.T.tolist(),
                        "factors": factors.tolist()}
        pts = best["points"]
        now[pts] = to[pts]
        calls.append(best)


def _stretch(a: np.ndarray, b: np.ndarray, left: np.ndarray, tol: float) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """The stretch  b = c + f * (a - c)  (axis by axis) that fits most of the points `left`, found from pairs of them."""
    x, y, best = a[left], b[left], None
    n = len(left)
    pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
    if len(pairs) > 3000:
        pairs = [pairs[k] for k in np.random.default_rng(0).choice(len(pairs), 3000, replace=False)]
    for i, j in pairs:
        dx, dy = x[i] - x[j], y[i] - y[j]
        f, c = np.ones(3), np.zeros(3)
        for k in range(3):
            if abs(dx[k]) < tol:
                if abs(dy[k]) > tol:
                    break
                if abs(y[i, k] - x[i, k]) > tol:                    # both at one place along this axis: any factor will do
                    f[k] = 1.5
            else:
                f[k] = dy[k] / dx[k]
            if not .1 < f[k] < 10:
                break
            shift = y[i, k] - f[k] * x[i, k]
            if abs(f[k] - 1) < 1e-3:                                # a stretch can't push along an axis
                if abs(y[i, k] - x[i, k]) > tol or abs(y[j, k] - x[j, k]) > tol:
                    break
                f[k] = 1.0
            else:
                c[k] = shift / (1 - f[k])
        else:
            fit = np.abs(c + f * (x - c) - y).max(1) < tol
            if best is None or fit.sum() > len(best[0]):
                best = left[fit], f, c
    return best

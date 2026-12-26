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
        if len(at_f[v]) == 1:
            continue                                                # the free corner of an open cage stays where it is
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
    diag, count = np.zeros_like(p), np.zeros(len(p), int)
    for f in faces:
        for j, v in enumerate(f):
            count[v] += 1
            around_e[v] |= {f[j - 1], f[(j + 1) % 4]}
            diag[v] += p[f[(j + 2) % 4]]
    s_near: dict[int, list[int]] = defaultdict(list)
    for a, b in sharp:
        s_near[a].append(b)
        s_near[b].append(a)
    out = p.copy()
    for v, near in around_e.items():
        s = s_near.get(v, [])
        if count[v] == 1:
            continue
        if len(s) == 2:
            out[v] = (4 * p[v] + p[s[0]] + p[s[1]]) / 6
        elif len(s) < 2:
            k = len(near)
            out[v] = (k * k * p[v] + 4 * p[list(near)].sum(0) + diag[v]) / (k * (k + 5))
    return out


def along(local: np.ndarray, path: np.ndarray, sizes: np.ndarray, up: np.ndarray) -> np.ndarray:
    """A straight block bent along a path: local = (row number, -.5 .. .5 across, -.5 .. .5 up) of each point, path = one place per row,
    sizes = (width, height) per row. Every row stands square to the path across, its height along `up` (one direction, or one per row)
    as far as the path allows."""
    t = np.gradient(path, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    up = np.broadcast_to(np.asarray(up, float), path.shape)
    side = np.cross(t, up)
    ln = np.linalg.norm(side, axis=1)
    if ln.min() < .05:
        raise ValueError("the path runs along the up direction somewhere: give another up_dir")
    side /= ln[:, None]
    top = up / np.linalg.norm(up, axis=1)[:, None]                    # not square to a path that climbs: rows then stay upright
    row = np.round(local[:, 0]).astype(int)
    return path[row] + side[row] * (local[:, 1] * sizes[row, 0])[:, None] + top[row] * (local[:, 2] * sizes[row, 1])[:, None]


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


def wrap(points: np.ndarray, faces: list[list[int]], creases: Iterable[Edge] | dict[Edge, int], tris: np.ndarray,
         rounds: int = 40, smooth: float = .003) -> tuple[np.ndarray, dict]:
    """The cage whose smooth surface lies on the shape `tris`, starting from `points` (same faces). The surface is pulled to the
    nearest places again and again; places of the shape that the surface doesn't reach pull it too (tips, corners)."""
    from .mesh_copy import closest, distances, spread
    p, n = np.asarray(points, float), len(points)
    s, lap = surface_matrix(n, faces, creases, 2), even(n, faces)
    few, on = spread(tris, 1000), None
    for k in range(rounds):
        q = s @ p
        goal, on = closest(q, tris, on)
        d2 = (few ** 2).sum(1)[:, None] + (q ** 2).sum(1)[None] - 2 * few @ q.T
        back, gap = d2.argmin(1), np.sqrt(np.maximum(d2.min(1), 0))
        pull = (.5 * (gap / (2 * np.median(gap) + 1e-9) - 1).clip(0, 1))[:, None]   # only places the surface really misses
        w = np.sqrt(len(q) / n) * max(.05, 1 - k / (rounds * .6))    # stiff at first, then closer and closer
        fair = np.sqrt(len(q) / n) * smooth
        a = np.vstack([s, s[back] * pull, lap * w, lap * fair])        # the CHANGE stays even; the cage itself only a little
        b = np.vstack([goal, few * pull, lap @ p * w, np.zeros((n, 3))])
        p = np.linalg.solve(a.T @ a, a.T @ b)
    fine, quads = surface(p, faces, creases, 3)
    f = np.array(quads)
    skin = np.concatenate([fine[f[:, [0, 1, 2]]], fine[f[:, [0, 2, 3]]]])
    both = np.concatenate([distances(s @ p, tris), distances(few, skin)])     # and the other way round: places the surface doesn't reach
    return p, {"largest": float(both.max()), "typical": float(np.median(both)), "within_1mm": float((both < 1).mean())}


# ---------- few Solid Edge calls for many points ----------
def plan_moves(now: np.ndarray, to: np.ndarray, tol: float = 1e-4, group: int = 4) -> tuple[list[tuple[list[int], list[float]]], list[int]]:
    """How to bring the points from `now` to `to`: groups of at least `group` points that all go the same way (one call each,
    its cost does not depend on the number of points), and the points that go on their own."""
    by = np.asarray(to, float) - np.asarray(now, float)
    left = np.flatnonzero(np.linalg.norm(by, axis=1) > tol)
    if not len(left):
        return [], []
    _, which = np.unique(np.round(by[left] / tol), axis=0, return_inverse=True)
    groups, single = [], []
    for k in range(which.max() + 1):
        pts = left[which.ravel() == k]
        if len(pts) >= group:
            groups.append((pts.tolist(), by[pts].mean(0).tolist()))
        else:
            single += pts.tolist()
    return groups, sorted(single)

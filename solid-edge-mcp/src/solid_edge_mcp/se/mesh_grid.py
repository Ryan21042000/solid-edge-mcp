"""Smooth skins for sculpted pieces (numpy only, mm): the triangle mesh of a body that was modelled as four-sided cells, often a
subdivision surface -> few bicubic B-spline patches that share their borders exactly, so that they stitch to a solid.

How it goes: weld the corners, find the cells again (_Pairs), close damaged places and flat fans with regular cells (_mended),
cut the grid of cells along its sharp edges and along the lines that start where the grid is irregular (_borders), take smooth
curves along all grid lines for the slopes (_Shape), and lay one patch through every rectangle of cells."""
from __future__ import annotations

import heapq
import math
from typing import Any

import numpy as np

from . import nurbs, skin

MOST = 240                  # poles in one direction: Solid Edge refuses more than about 250
MOST_ALL = 12000            # poles in one patch
SHARP = 20.0                # deg: a smaller bend is never a sharp edge
TURN = 62.0                 # deg a smooth surface may turn within one cell
THIN = 0.5                  # mm between two opposite corners of a cell without room for a patch
FLAT_CORNER = 172.0         # deg: a patch whose corner is wider has no clear normal there
BAD = 1e9


def skin_of(tris: Any, most: int = MOST, cells: Any = None) -> dict:
    """The closed triangle mesh (n, 3, 3) in mm as smooth patches: {"surfaces": [B-spline surfaces, normals out], "flats": [flat
    faces that are left open: {"plane": {"point", "normal"}, "outline": [border curves in order: {"patch", "side" ("bottom",
    "right", "top", "left"), "order", "knots", "poles"}]}], "patches", "poles", "cells", "irregular" (corners of the grid without
    four lines), "off" (mm, largest distance of a mesh corner from the patches), "off_facets" and "off_facets_median" (mm, middle of
    the cells to the flat facets), "gap" (mm between neighbours along their border), "kink" (deg, largest angle between
    neighbours where no sharp edge is), "folds" (points where a patch folds over itself: should be empty),
    "volume" and "mesh_volume" (mm3), "notes", "filled" (places where the skin leaves the mesh on purpose: [{"what": "cut" or
    "groove", "center", "size", "cells", "off" (mm)}]; "off" of the whole skin leaves them out)}. ValueError when the mesh is no
    grid of cells.
    cells: the four-sided cells (n, 4, 3) the triangles were cut from, when a file lists them. They are used where finding them again takes
    a tight sewn seam for a cut."""
    t = np.asarray(tris, float)
    if t.ndim != 3 or t.shape[1:] != (3, 3) or len(t) < 8:
        raise ValueError("a mesh is a list of 8 or more triangles, three points each")
    out = why = None
    try:
        out = _skin(t, most, None)
    except ValueError as e:
        why = e
    if cells is not None and (out is None or any(x["what"] == "cut" for x in out["filled"])):
        try:
            known = _skin(t, most, np.asarray(cells, float))
            if out is None or len(known["folds"]) <= len(out["folds"]) or max(x["off"] for x in out["filled"]) > 1:
                return known
        except ValueError:
            pass
    if out is None:
        raise why
    return out


def _skin(t: np.ndarray, most: int, cells: np.ndarray | None) -> dict:
    notes: list[str] = []
    v, f = _welded(t)
    f = _outward(v, f, notes)
    if cells is None:
        q, left, lost = _cells_of(v, f, _flat_faces(v, f))
        v2, q, cut = _mended(v, q, left, lost, notes)
    else:
        v2, q, cut = v, _listed(v, cells), np.empty(0, int)
    v2, q, thin = _unzipped(v2, q)
    shape, patches = _laid(v2, q, most)
    for _ in range(2):
        tries = []
        for graded, square in ((False, False), (False, True), (True, False), (True, True)):
            again = _rounded_corners(shape, patches, graded, square) if not tries or tries[-1][0] else None
            if again is None:
                break
            v3, q3, more = again
            laid = _laid(v3, q3, most)
            tries.append((len(_folds(laid[1])), len(tries), q3, more, laid))
        if not tries:
            break
        best = min(tries, key=lambda x: x[:2])
        if best[0] > len(_folds(patches)):                   # the belts do more harm than good
            break
        _, _, q, more, (shape, patches) = best
        notes.append(f"{more} faces with a smooth outline are covered by a ring of patches around a middle one")
    changed = np.union1d(cut, thin[thin < len(v)])
    out = _checked(v, f, shape, patches, notes, changed)
    out["filled"] = [{"what": what, **x} for what, ids in (("cut", cut), ("groove", np.setdiff1d(changed, cut)))
                     for x in _places(v, f, ids, out["surfaces"])]
    for x in out["filled"]:
        notes.append(f"a {x['what']} near {x['center']} is closed, up to {x['off']:.2f} mm from the mesh" + (
            ": the shape there is a guess, cut it again where another body belongs" if x["what"] == "cut" else ""))
    out["cells"], out["irregular"] = len(q), int((~shape.g.regular & (shape.g.count > 0)).sum())
    return out


# ---- the triangles -----------------------------------------------------------------
def _welded(t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(corners, triangles as numbers of corners): points closer than about 1e-4 mm are one; triangles without area side go."""
    p = t.reshape(-1, 3)
    tol = max(1e-4, 3e-7 * float(np.ptp(p, axis=0).max()))
    groups = [np.unique(np.floor(p / tol + s), axis=0, return_inverse=True)[1].ravel() for s in (0.0, 0.5)]
    lab = np.arange(len(p))
    while True:                                              # points in one box of either raster hang together
        old = lab
        for g in groups:
            low = np.full(g.max() + 1, len(p))
            np.minimum.at(low, g, lab)
            lab = low[g]
        if (lab == old).all():
            break
    first, f = np.unique(lab, return_inverse=True)
    f = f.reshape(-1, 3)
    return p[first], f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]


def _listed(v: np.ndarray, cells: np.ndarray) -> np.ndarray:
    """Listed cells as numbers of the corners v, normals out. ValueError when they make no closed grid."""
    tol = 1e-3
    box = {tuple(k): i for i, k in enumerate(np.round(v / tol).astype(np.int64).tolist())}
    steps = [(x, y, z) for x in (0, -1, 1) for y in (0, -1, 1) for z in (0, -1, 1)]
    at, name = np.unique(np.round(cells.reshape(-1, 3) / tol).astype(np.int64), axis=0, return_inverse=True)
    ids = [next((box[k] for s in steps if (k := (p[0] + s[0], p[1] + s[1], p[2] + s[2])) in box), -1) for p in at.tolist()]
    q = np.array(ids)[name.ravel()].reshape(-1, 4)
    a, b = q.ravel(), np.roll(q, -1, 1).ravel()
    key = a * len(v) + b
    if (q < 0).any() or (a == b).any() or len(np.unique(key)) < len(key) or (_twins(a, b, len(v)) < 0).any():
        raise ValueError("the listed cells make no closed grid")
    return q[:, ::-1] if _mesh_volume(v, np.concatenate([q[:, :3], q[:, [0, 2, 3]]])) < 0 else q


def _twins(a: np.ndarray, b: np.ndarray, n: int) -> np.ndarray:
    """For every directed edge a -> b the number of the edge b -> a, or -1."""
    key, rev = a * n + b, b * n + a
    o = np.argsort(key, kind="stable")
    pos = np.minimum(np.searchsorted(key[o], rev), len(o) - 1)
    return np.where(key[o][pos] == rev, o[pos], -1)


def _outward(v: np.ndarray, f: np.ndarray, notes: list[str]) -> np.ndarray:
    """The triangles all turned so that their normals point out of the body."""
    a, b = f.ravel(), f[:, [1, 2, 0]].ravel()
    key = a * len(v) + b
    if len(np.unique(key)) < len(key):                       # neighbours that run the same way: turn them one after the other
        und = np.minimum(a, b) * len(v) + np.maximum(a, b)
        sides: dict[int, list[int]] = {}
        for e, k in enumerate(und.tolist()):
            sides.setdefault(k, []).append(e)
        if max(map(len, sides.values())) > 2:
            raise ValueError("more than two triangles meet at one edge: the mesh is no clean body")
        turned = np.full(len(f), -1)
        for s in range(len(f)):
            if turned[s] >= 0:
                continue
            turned[s], todo = 0, [s]
            while todo:
                i = todo.pop()
                for e in range(3 * i, 3 * i + 3):
                    for g in sides[int(und[e])]:
                        if g != e and turned[g // 3] < 0:
                            turned[g // 3] = turned[i] ^ int(a[g] == a[e])
                            todo.append(g // 3)
        f = np.where(turned[:, None] == 1, f[:, ::-1], f)
        notes.append(f"{int((turned == 1).sum())} triangles faced the wrong way")
    return f[:, ::-1] if _mesh_volume(v, f) < 0 else f


def _mesh_volume(v: np.ndarray, f: np.ndarray) -> float:
    p = v[f] - v.mean(0)
    return float(np.einsum("ij,ij->", p[:, 0], np.cross(p[:, 1], p[:, 2])) / 6)


def _flat_faces(v: np.ndarray, f: np.ndarray) -> np.ndarray:
    """For every triangle the number of the flat face it belongs to, when sharp edges run all around that face, else -1."""
    p = v[f]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    size = np.linalg.norm(n, axis=1)
    n = n / np.maximum(size, 1e-300)[:, None]
    tw = _twins(f.ravel(), f[:, [1, 2, 0]].ravel(), len(v)).reshape(-1, 3)
    near = np.where(tw >= 0, tw // 3, -1)
    out, seen, count = np.full(len(f), -1), np.zeros(len(f), bool), 0
    for s in np.argsort(-size).tolist():
        if seen[s]:
            continue
        seen[s], face, todo, sharp = True, [s], [s], True
        while todo:
            i = todo.pop()
            for j in near[i].tolist():
                if j < 0:
                    sharp = False
                elif not seen[j] and (abs((v[f[j]] - p[s, 0]) @ n[s]) < 5e-3).all() and (n[j] @ n[s] > 0.99 or size[j] < 1e-3):
                    seen[j] = True
                    face.append(j)
                    todo.append(j)
        inside = set(face)
        rim = [j for i in face for j in near[i].tolist() if j not in inside]
        if sharp and len(face) > 1 and all(n[j] @ n[s] < math.cos(math.radians(SHARP)) or size[j] < 1e-9 for j in rim):
            out[face] = count
            count += 1
    return out


# ---- triangles -> cells -------------------------------------------------------------
class _Pairs:
    """Finds the two triangles of every cell. mate[i] = the side of triangle i across which its other half lies, -1 = none yet.
    Starts at the safest cell and grows from there: beside a finished cell the straight run of the grid lines decides."""

    def __init__(self, v: np.ndarray, f: np.ndarray, face: np.ndarray) -> None:
        self.v, m = v, len(f)
        self.log: dict[int, int] | None = None              # what join() changes, while a turned diagonal is on trial
        nb = _twins(f.ravel(), f[:, [1, 2, 0]].ravel(), len(v))
        across = (nb >= 0) & (np.repeat(face, 3) != np.where(nb >= 0, face[nb // 3], -1))
        self.f, self.nb, self.mate = f.tolist(), nb.reshape(-1, 3).tolist(), [-1] * m
        self.never = set(np.flatnonzero(across).tolist())    # sides on the rim of a flat face are real edges
        self.ang = [[0.0] * 3 for _ in range(m)]
        self.n = [(0.0, 0.0, 1.0)] * m
        self.shape = [[BAD] * 3 for _ in range(m)]
        self._measure(np.arange(m))
        self.todo = np.bincount(f.ravel(), minlength=len(v)).tolist()       # triangles without a mate at every corner
        self.made = [0] * len(v)                                            # finished cells at every corner

    def _measure(self, which: np.ndarray) -> None:
        """Angles and normals of these triangles, then how badly each of their sides would do as the diagonal of a cell."""
        p = self.v[np.array([self.f[i] for i in which])]
        e = p[:, [1, 2, 0]] - p
        u = e / np.maximum(np.linalg.norm(e, axis=2), 1e-300)[..., None]
        ang = np.degrees(np.arccos(np.clip(-(u * u[:, [2, 0, 1]]).sum(2), -1, 1))).tolist()
        n = np.cross(e[:, 0], e[:, 1])
        n = (n / np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]).tolist()
        for i, a, b in zip(which.tolist(), ang, n):
            self.ang[i], self.n[i] = a, b
        for i in which.tolist():
            for s in range(3):
                h = self.nb[i][s]
                if h < 0:
                    self.shape[i][s] = BAD
                    continue
                j, t = divmod(h, 3)
                a, b = self.ang[i], self.ang[j]
                ca, cb, cc, cd = a[s] + b[(t + 1) % 3], a[(s + 1) % 3] + b[t], a[(s + 2) % 3], b[(t + 2) % 3]
                dot = sum(x * y for x, y in zip(self.n[i], self.n[j]))
                bend = min(math.degrees(math.acos(max(-1.0, min(1.0, dot)))), 60.0)
                off = math.sqrt(sum((x - 90) ** 2 for x in (ca, cb, cc, cd)) / 4) + bend
                self.shape[i][s] = self.shape[j][t] = BAD if max(ca, cb) > 215 or 3 * i + s in self.never else off

    def join(self, i: int, s: int, on: bool = True) -> None:
        j, t = divmod(self.nb[i][s], 3)
        k = 1 if on else -1
        if self.log is not None:
            self.log.setdefault(i, self.mate[i])
            self.log.setdefault(j, self.mate[j])
        self.mate[i], self.mate[j] = (s, t) if on else (-1, -1)
        f = self.f[i]
        for x, y in ((f[s], 2), (f[(s + 1) % 3], 2), (f[(s + 2) % 3], 1), (self.f[j][(t + 2) % 3], 1)):
            self.todo[x] -= k * y
            self.made[x] += k

    def _corner(self, i: int, k: int, s: int) -> float:
        """The angle at corner k of triangle i within the cell over side s."""
        a = self.ang[i][k]
        if s < 0 or k == (s + 2) % 3:
            return a
        j, t = divmod(self.nb[i][s], 3)
        return a + self.ang[j][(t + 1) % 3 if k == s else t]

    def _bends(self, i: int, s: int, z: int) -> float | None:
        """How far the grid lines bend at both ends of side z, from the cell over (i, s) into the finished cell beyond."""
        h = self.nb[i][z]
        if h < 0:
            return None
        a, b = divmod(h, 3)
        q, c = self.mate[a], self._corner
        if q < 0 or q == b:
            return None
        return min(60.0, abs(c(i, z, s) + c(a, (b + 1) % 3, q) - 180)) + min(60.0, abs(c(i, (z + 1) % 3, s) + c(a, b, q) - 180))

    def _odd_lines(self, i: int, s: int) -> int:
        """Grid lines too many or too few that the cell over (i, s) means at its corners, as far as that is certain."""
        j, t = divmod(self.nb[i][s], 3)
        f, n = self.f[i], 0
        for x, y in ((f[s], 2), (f[(s + 1) % 3], 2), (f[(s + 2) % 3], 1), (self.f[j][(t + 2) % 3], 1)):
            r, m = self.todo[x] - y, self.made[x] + 1
            n += max(m + (r + 1) // 2 - 4, 4 - m - r, 0)
        return n

    def cost(self, i: int, s: int) -> tuple[float, int]:
        """(how badly this cell fits, number of finished neighbours)"""
        c = self.shape[i][s]
        if c >= BAD:
            return c, 0
        j, t = divmod(self.nb[i][s], 3)
        got = [self._bends(x, y, (y + z) % 3) for x, y in ((i, s), (j, t)) for z in (1, 2)]
        got = [x for x in got if x is not None]
        if got:
            c = 0.15 * c + sum(got) / (2 * len(got))
        return c + (12.0 * self._odd_lines(i, s) if self.mate[i] < 0 else 0), len(got)

    def _free(self, i: int, s: int) -> bool:
        return self.shape[i][s] < BAD and self.mate[self.nb[i][s] // 3] < 0

    def _rank(self, i: int) -> tuple | None:
        """The best cell for triangle i, the surest ones first: what counts is how much worse the next best is."""
        o = sorted((*self.cost(i, s), s) for s in range(3) if self._free(i, s))
        if not o:
            return None
        c, k, s = o[0]
        j, t = divmod(self.nb[i][s], 3)
        other = [x[0] for x in o[1:]] + [self.cost(j, z)[0] for z in range(3) if z != t and self._free(j, z)]
        c2 = min(other) if other else max(60.0, c)
        return -((c2 - c) / (c + c2 + 2.0) - 0.004 * c + 0.1 * min(k, 2) + (10.0 if k else 0)), i, s

    def grow(self) -> None:
        heap = [r for r in map(self._rank, range(len(self.mate))) if r]
        heapq.heapify(heap)
        while heap:
            r = heapq.heappop(heap)
            now = self._rank(r[1]) if self.mate[r[1]] < 0 else None
            if now is None:
                continue
            if now[0] > r[0] + 1e-9:
                heapq.heappush(heap, now)
                continue
            _, i, s = now
            self.join(i, s)
            touched = set()
            for x in (i, self.nb[i][s] // 3):
                for h in self.nb[x]:
                    if h >= 0 and self.mate[h // 3] < 0:
                        touched.add(h // 3)
                        touched.update(g // 3 for g in self.nb[h // 3] if g >= 0 and self.mate[g // 3] < 0)
            for a in touched:
                q = self._rank(a)
                if q:
                    heapq.heappush(heap, q)

    def _energy(self, tris: set[int]) -> float:
        e = sum(40.0 * abs(self.made[x] + self.todo[x] - 4) for x in {x for i in tris for x in self.f[i]})
        for i in tris:
            s = self.mate[i]
            if s < 0:
                e += 60.0
            elif i < self.nb[i][s] // 3 or self.nb[i][s] // 3 not in tris:
                e += self.cost(i, s)[0]
        return e

    def _chains(self, a: int, limit: int, ends: int = 6) -> list[list[tuple[int, int]]]:
        """Ways from the left-over triangle a to other left-over ones, along which the cells could be paired the other way."""
        best, came, heap, done = {a: 0.0}, {}, [(0.0, a)], set()
        out: list = []
        hit = set()
        while heap and len(done) < limit and len(out) < ends:
            d, x = heapq.heappop(heap)
            if x in done:
                continue
            done.add(x)
            for s in range(3):
                if self.shape[x][s] >= BAD or s == self.mate[x]:
                    continue
                b, c = self.nb[x][s] // 3, d + self.shape[x][s]
                if self.mate[b] < 0:
                    if b != a and b not in hit:
                        hit.add(b)
                        p, y = [(x, s)], x
                        while y in came:
                            y, z = came[y]
                            p.append((y, z))
                        out.append(p)
                    continue
                y = self.nb[b][self.mate[b]] // 3
                c = max(c - 0.98 * self.shape[b][self.mate[b]], d + 0.01)
                if y not in done and y != a and c < best.get(y, 1e18):
                    best[y], came[y] = c, (x, s)
                    heapq.heappush(heap, (c, y))
        return out

    def _put(self, new: dict[int, int]) -> None:
        for x in new:
            if self.mate[x] >= 0:
                self.join(x, self.mate[x], False)
        for x, s in new.items():
            if s >= 0 and self.mate[x] < 0:
                self.join(x, s)

    def _swap(self, chain: list[tuple[int, int]]) -> tuple[float, dict[int, int]] | None:
        """Pairs along the chain; (what it gains, the state before), or None when the chain meets itself."""
        new: dict[int, int] = {}
        for x, s in chain:
            j, t = divmod(self.nb[x][s], 3)
            if x in new or j in new:
                return None
            new[x], new[j] = s, t
        tris = set(new) | {h // 3 for x in new for h in self.nb[x] if h >= 0}
        tris |= {self.nb[x][self.mate[x]] // 3 for x in tris if self.mate[x] >= 0}
        old, before = {x: self.mate[x] for x in new}, self._energy(tris)
        self._put(new)
        return before - self._energy(tris), old

    def _settle(self, a: int, limit: int) -> bool:
        """Pairs the left-over triangle a along the best chain, if that is a gain."""
        best = None
        for c in self._chains(a, limit):
            r = self._swap(c)
            if r is None:
                continue
            self._put(r[1])
            if r[0] > 1e-6 and (best is None or r[0] > best[0]):
                best = r[0], c
        if best:
            self._swap(best[1])
        return best is not None

    def mend(self) -> None:
        for _ in range(4):
            if not sum([self._settle(a, 4000) for a, s in enumerate(self.mate) if s < 0 and self.mate[a] < 0]):
                break

    def _flip(self, i: int, s: int) -> None:
        """The other diagonal for two triangles without mates."""
        j, t = divmod(self.nb[i][s], 3)
        a, b, c, d = self.f[i][s], self.f[i][(s + 1) % 3], self.f[i][(s + 2) % 3], self.f[j][(t + 2) % 3]
        outer = [(self.nb[x][y % 3], 3 * x + y % 3 in self.never) for x, y in ((i, s + 1), (i, s + 2), (j, t + 1), (j, t + 2))]
        self.never -= {3 * x + k for x in (i, j) for k in range(3)}
        self.f[i], self.f[j] = [c, d, b], [d, c, a]          # sides: c-d, d-b, b-c and d-c, c-a, a-d
        self.nb[i], self.nb[j] = [3 * j, outer[3][0], outer[0][0]], [3 * i, outer[1][0], outer[2][0]]
        for (h, no), g in zip(outer, (3 * i + 2, 3 * j + 1, 3 * j + 2, 3 * i + 1)):
            if h >= 0:
                self.nb[h // 3][h % 3] = g
            if no:
                self.never.add(g)
        for x, y in ((a, -1), (b, -1), (c, 1), (d, 1)):
            self.todo[x] += y
        self._measure(np.array([i, j]))

    def turn_diagonals(self) -> int:
        """A thin triangle turned the wrong way leaves two halves over that never meet: tries the other diagonal near every one."""
        turned = 0
        for a in [i for i, s in enumerate(self.mate) if s < 0][:400]:
            if self.mate[a] >= 0:
                continue
            near, ring = {a}, {a}
            for _ in range(3):
                ring = {h // 3 for x in ring for h in self.nb[x] if h >= 0} - near
                near |= ring
            if sum(self.mate[x] < 0 for x in near) > 6:      # a damaged place, no single thin triangle
                continue
            sides = [(i, s) for i in sorted(near) for s in range(3) if i < self.nb[i][s] // 3 and 3 * i + s not in self.never]
            turned += any(self._better_turned(a, i, s, near) for i, s in sides)
        return turned

    def _better_turned(self, a: int, i: int, s: int, near: set[int]) -> bool:
        """Turns the diagonal over side s of triangle i and pairs again; undone unless fewer triangles are left over."""
        j = self.nb[i][s] // 3
        wide = near | {h // 3 for x in near for h in self.nb[x] if h >= 0}
        was = sum(self.mate[x] < 0 for x in wide), self._energy(wide)
        self.log = {}
        loose = [x for x in (i, j) if self.mate[x] >= 0]
        loose += [self.nb[x][self.mate[x]] // 3 for x in loose]
        for x in (i, j):
            if self.mate[x] >= 0:
                self.join(x, self.mate[x], False)
        old = [(x, self.f[x], self.nb[x], [3 * x + k in self.never for k in range(3)]) for x in (i, j)]
        self._flip(i, s)
        for x in dict.fromkeys([i, j, a, *loose]):
            if self.mate[x] < 0:
                self._settle(x, 40)
        log, self.log = self.log, None
        if sum(self.mate[x] < 0 for x in wide) < was[0] and self._energy(wide) < was[1]:
            return True
        for x in log:
            if self.mate[x] >= 0:
                self.join(x, self.mate[x], False)
        for x, f, _, _ in old:
            for y, z in zip(self.f[x], f):
                self.todo[y] -= 1
                self.todo[z] += 1
            self.f[x] = f
        self.never -= {3 * x + k for x in (i, j) for k in range(3)}
        for x, _, nb, flags in old:
            self.nb[x] = nb
            self.never |= {3 * x + k for k in range(3) if flags[k]}
        for x in (i, j):
            for k, h in enumerate(self.nb[x]):
                if h >= 0:
                    self.nb[h // 3][h % 3] = 3 * x + k
        self._measure(np.array([i, j]))
        self._put({x: m for x, m in log.items() if m >= 0})
        return False


def _cells_of(v: np.ndarray, f: np.ndarray, face: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(cells (n, 4), left-over triangles, corners on the rim of flat faces that are no grid: these faces stay open)."""
    p = _Pairs(v, f, face)
    p.grow()
    p.mend()
    if p.turn_diagonals():
        p.mend()
    mate, tri, near = np.array(p.mate), np.array(p.f), np.array(p.nb)
    i = np.flatnonzero(mate >= 0)
    h = near[i, mate[i]]
    keep = i < h // 3
    i, h, s = i[keep], h[keep], mate[i][keep]
    q = np.stack([tri[i, s], tri[h // 3, (h % 3 + 2) % 3], tri[i, (s + 1) % 3], tri[i, (s + 2) % 3]], 1)
    home, left = face[i], np.flatnonzero(mate < 0)
    rims, gone = [], []
    for k in range(face.max() + 1):
        mine = home == k
        if (face[left] == k).any() or not _is_rectangle(q[mine]):
            gone.append(k)
            rims.append(np.unique(tri[face == k]))
    q, left = q[~np.isin(home, gone)], left[~np.isin(face[left], gone)]
    share = len(left) / max(len(left) + 2 * len(q), 1)
    used = np.bincount(q.ravel(), minlength=len(v))
    odd = float(((used != 4) & (used > 0)).sum() / max((used > 0).sum(), 1))
    if share > 0.12 or odd > 0.35 or not len(q):
        raise ValueError(f"this mesh is no grid of four-sided cells: {share:.0%} of the triangles found no partner and {odd:.0%} of the "
                         "corners don't have four grid lines")
    return q, tri[left], np.concatenate(rims) if rims else np.empty(0, int)


def _is_rectangle(q: np.ndarray) -> bool:
    """Whether these cells of a flat face are one regular grid with four corners."""
    if not len(q):
        return False
    x, at = np.unique(q, return_inverse=True)
    a = at.reshape(-1, 4)
    count = np.bincount(a.ravel())
    tw = _twins(a.ravel(), np.roll(a, -1, 1).ravel(), len(x))
    rim = np.zeros(len(x), bool)
    rim[a.ravel()[tw < 0]] = True
    return bool((count[~rim] == 4).all() and (count[rim] == 1).sum() == 4 and (count[rim] <= 2).all())


# ---- the grid of cells ----------------------------------------------------------------
def _nxt(h: Any) -> Any:
    """The next side of the same cell: side 4 * c + k runs from corner k of cell c to corner k + 1."""
    return (h & ~3) | ((h + 1) & 3)


def _prv(h: Any) -> Any:
    return (h & ~3) | ((h + 3) & 3)


class _Grid:
    """Cells and how they hang together. Everything per side h of a cell: org, dst = its corners, twin = the same side seen from
    the neighbour (-1: open border), ahead / back = the next / last side on the same grid line (-1: the line ends)."""

    def __init__(self, v: np.ndarray, q: np.ndarray, creases: bool = True) -> None:
        self.v, self.q = v, q
        self.org, self.dst = q.ravel(), np.roll(q, -1, 1).ravel()
        self.all = np.arange(len(self.org))
        self.twin = _twins(self.org, self.dst, len(v))
        self.count = np.bincount(self.org, minlength=len(v))
        rim = np.bincount(self.org[self.twin < 0], minlength=len(v))
        self.open = rim > 0
        self.regular = (self.count == 4) & (rim == 0) | (self.count == 2) & (rim == 1)
        self.sharp = self._sharp() if creases else np.zeros(len(self.all), bool)
        self.sharp |= self.twin < 0
        if creases:
            self._no_turning_creases()
        n = _nxt(self.all)
        self.ahead = np.where((self.twin[n] >= 0) & self.regular[self.dst], _nxt(self.twin[n]), -1)
        self.back = np.full(len(self.all), -1)
        self.back[self.ahead[self.ahead >= 0]] = self.all[self.ahead >= 0]

    def _sharp(self) -> np.ndarray:
        """Sides that bend more than the bends beside them explain, or more than a smooth surface turns within one cell."""
        p = self.v[self.q]
        n = np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 1])
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]
        c, tw = self.all // 4, self.twin
        dot = (n[c] * n[np.where(tw >= 0, tw // 4, c)]).sum(1)
        bend = np.degrees(np.arccos(np.clip(dot, -1, 1)))
        over = _nxt(_nxt(self.all))                          # the far side of the cell
        far = bend[over]
        other = np.where(tw >= 0, far[tw], 0.0)              # the far side of the neighbour
        mine = bend * far / np.maximum(far + other, 1e-9)    # the part of the bend that this cell takes
        mine = np.where(far + other < 1e-9, bend / 2, mine)
        explained = mine[over] + np.where(tw >= 0, mine[over[tw]], 0.0)
        turn = mine + mine[over]
        turn = np.maximum(turn, np.where(tw >= 0, turn[tw], 0.0))
        s = (bend > SHARP) & (bend > 2.2 * explained) | (bend > 25) & (turn > TURN) | (bend > 57)
        for _ in range(3):                                   # a crease doesn't stop for a single side
            n = _nxt(self.all)
            on = np.where((tw[n] >= 0) & self.regular[self.dst], _nxt(tw[n]), -1)
            back = np.full(len(s), -1)
            back[on[on >= 0]] = self.all[on >= 0]
            a, b = np.where(on >= 0, s[on], False), np.where(back >= 0, s[back], False)
            s = s & (a | b | (on < 0) | (back < 0)) | a & b & (bend > SHARP / 2)
        return s & self._long(s, on, back)

    def _long(self, s: np.ndarray, on: np.ndarray, back: np.ndarray) -> np.ndarray:
        """Which sides belong to a sharp run of four or more, or to one that fills its line."""
        n, m = np.zeros(len(s), int), np.zeros(len(s), int)
        a, b = np.where(s, on, -2), np.where(s, back, -2)
        for _ in range(4):                                   # sharp sides ahead and behind, counted up to four
            n = np.where(s & (a >= 0), np.where(s[a], n[a] + 1, 0), np.where(a == -1, 4, 0))
            m = np.where(s & (b >= 0), np.where(s[b], m[b] + 1, 0), np.where(b == -1, 4, 0))
        return n + m >= 3

    def _no_turning_creases(self) -> None:
        """Where a crease turns a corner of the grid no line runs through smoothly: such a corner counts as irregular."""
        full = self.regular & ~self.open
        h = self.all[full[self.org]]
        a = [h]
        for _ in range(3):
            a.append(self.twin[_prv(a[-1])])
        s = [self.sharp[x] for x in a]
        self.regular[self.org[h[s[0] & s[1] & ~s[2] & ~s[3]]]] = False

    def fan(self, first: int) -> list[int]:
        """All sides that leave the corner where side `first` starts, counter-clockwise, one per cell."""
        h = first
        while self.twin[h] >= 0:                             # back to the open border, if there is one
            h = int(_nxt(self.twin[h]))
            if h == first:
                break
        out, start = [h], h
        while True:
            h = int(self.twin[_prv(h)])
            if h < 0 or h == start:
                return out
            out.append(h)

    def chains(self) -> list[tuple[np.ndarray, bool]]:
        """All grid lines, each in both directions: (sides one after the other, closed)."""
        ahead, seen, out = self.ahead.tolist(), np.zeros(len(self.all), bool), []
        for starts in (np.flatnonzero(self.back < 0).tolist(), self.all.tolist()):
            for s in starts:
                if seen[s]:
                    continue
                run, h = [], s
                while h >= 0 and not seen[h]:
                    seen[h] = True
                    run.append(h)
                    h = ahead[h]
                out.append((np.array(run), h == s))
        return out


# ---- damaged places and flat fans ------------------------------------------------------
def _loops(g: _Grid) -> list[np.ndarray]:
    """The open borders of the grid, each as its last sides before every corner of the hole, going round the hole
    counter-clockwise as seen from outside."""
    rim = np.flatnonzero(g.twin < 0)
    start = {}
    for h in rim.tolist():
        start.setdefault(int(g.dst[h]), []).append(h)
    out, seen = [], set()
    for h in rim.tolist():
        run = []
        while h not in seen:
            seen.add(h)
            run.append(h)
            on = [x for x in start.get(int(g.org[h]), []) if x not in seen]
            if not on:
                break
            h = on[0]
        if run:
            out.append(np.array(run))
    return out


def _main_part(q: np.ndarray, n: int) -> np.ndarray:
    """The cells without small islands that have come loose."""
    lab = np.arange(n)
    while True:
        low = lab[q].min(1)
        new = lab.copy()
        np.minimum.at(new, q.ravel(), np.repeat(low, 4))
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    part = lab[q[:, 0]]
    kinds, size = np.unique(part, return_counts=True)
    return q[np.isin(part, kinds[size > 0.2 * size.max()])]


def _mended(v: np.ndarray, q: np.ndarray, left: np.ndarray, lost: np.ndarray, notes: list[str]) \
        -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(corners, cells, corners of the mesh that found no place) of the grid without damage: torn and cut places are closed with
    regular cells; flat ends whose lines all run to one corner
    become open flat faces. The borders of open flat faces (their corners in `lost`) stay."""
    wanted = set(lost.tolist())
    total, count = len(q), len(v)
    q, fans = _without_fans(v, q)
    g = _Grid(v, q, creases=False)
    torn = np.zeros(len(v), bool)
    torn[left.ravel()] = True
    inside = np.zeros(len(v), bool)
    inside[fans] = True
    rim = g.twin < 0
    hurt = rim & ~np.isin(g.org, lost) & ~inside[g.org]
    torn[g.org[hurt]] = True
    if not torn.any() and not len(fans):
        return v, q, np.empty(0, int)
    odd = (~g.regular & (g.count > 0) & ~_designed(g)) | torn
    odd[lost] = False
    odd[g.open & ~torn] = False
    keep = _designed(g)[q].any(1)                            # cells round an irregular corner of the design
    dirty, hit, first = odd[q].any(1), torn[q].any(1), None
    for deep, more_rows, guess in ((False, 0, False), *((True, k, False) for k in range(4)), *((True, k, True) for k in range(4))):
        if first is not None and not guess and more_rows:    # good enough without
            break
        while deep:                                          # all of the disorder that hangs together with a torn place goes
            reach = np.zeros(len(v), bool)
            reach[q[hit].ravel()] = True
            more = dirty & (reach & odd)[q].any(1) | hit
            if (more == hit).all():
                break
            hit = more
        gone = hit
        for _ in range(more_rows):                           # rows beside a cut that only look regular
            reach = np.zeros(len(v), bool)
            reach[q[gone].ravel()] = True
            gone = hit | reach[q].any(1) & ~keep
        rest = q[~gone] if deep else _tidied(v, q[~hit], lost)
        try:
            v2, q2, rims, ends, holes, new = _closed_holes(v, rest, wanted, total, set(fans.tolist()), guess)
        except ValueError:
            if more_rows == 3 and guess and first is None:
                raise
            continue
        if len(new):
            v2 = _recovered(v2, q2, q, new)
        g = _Grid(v2, q2, creases=False)
        rough = int((~g.regular & (g.count > 0) & ~_designed(g)).sum())
        if first is None or rough < first[0]:
            first = rough, v2, q2, ends, holes, rims
        if not rough:
            break
    _, v, q, ends, holes, _ = first
    if ends:
        notes.append(f"{ends} flat ends whose lines all ran to one corner are flat faces now")
    if not holes:
        return v, q, np.empty(0, int)
    notes.append(f"{holes} damaged or cut places are closed as if nothing had been there")
    old = np.setdiff1d(np.arange(count), fans if ends else [])
    return v, q, old[~np.isin(_key(v[old]), _key(v[np.unique(q)]))]


def _key(p: np.ndarray) -> np.ndarray:
    """One comparable item per point."""
    return np.round(p, 6).view([("", float)] * 3).ravel()


def _unzipped(v: np.ndarray, q: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(corners, cells, corners that moved or went): cells so thin that two opposite corners touch are pulled together. That closes a
    V groove a few tenths of a millimetre wide from its end on, cell by cell; no smooth patch fits into its tip."""
    v, q, changed = v.copy(), q.copy(), []

    def diagonals(c: np.ndarray) -> np.ndarray:
        return np.stack([np.linalg.norm(v[c[:, 0]] - v[c[:, 2]], axis=1), np.linalg.norm(v[c[:, 1]] - v[c[:, 3]], axis=1)], 1)

    while len(q) > 8:
        d = diagonals(q)
        thin = np.flatnonzero((d.min(1) < THIN) & (d.min(1) < 0.1 * d.max(1)))
        if not len(thin):
            break
        k = int(thin[0])
        side = int(d[k].argmin())
        a, b = int(q[k, side]), int(q[k, side + 2])
        v[a] = (v[a] + v[b]) / 2
        q = np.delete(q, k, 0)
        q[q == b] = a
        changed += [a, b]
        while True:                                          # a corner between two cells only: these are one cell now
            lone = np.flatnonzero(np.bincount(q.ravel(), minlength=len(v)) == 2)
            if not len(lone):
                break
            x = int(lone[0])
            i, j = np.flatnonzero((q == x).any(1))
            c, e = (np.roll(q[n], -int(np.flatnonzero(q[n] == x)[0])) for n in (i, j))
            q = np.concatenate([np.delete(q, [i, j], 0), [[c[1], c[2], c[3], e[2]]]])
            changed.append(x)
    return v, q, np.unique(np.array(changed, int))


def _places(v: np.ndarray, f: np.ndarray, ids: np.ndarray, surfaces: list[dict]) -> list[dict]:
    """Where the corners `ids` of the mesh are, one entry per place that hangs together: {"center", "size" (mm), "cells" (of the mesh,
    about), "off" (mm, their largest distance from the surfaces)}."""
    on = np.zeros(len(v), bool)
    on[ids] = True
    t = f[on[f].any(1)]
    lab = np.arange(len(v))
    while len(t):
        low = np.where(on[t], lab[t], len(v)).min(1)
        new = lab.copy()
        np.minimum.at(new, t[on[t]], np.repeat(low, on[t].sum(1)))
        if (new == lab).all():
            break
        lab = new
    out = []
    for k in np.unique(lab[ids]).tolist():
        p = v[ids[lab[ids] == k]]
        cells = int((on[t] & (lab[t] == k)).any(1).sum() + 1) // 2
        if cells:
            middle, size = (p.min(0) + p.max(0)) / 2, np.ptp(p, axis=0)
            out.append({"center": [round(float(x), 1) for x in middle], "size": [round(float(x), 1) for x in size], "cells": cells,
                        "off": round(_far(p, p[:0], surfaces, []), 3)})
    return out


def _recovered(v: np.ndarray, q: np.ndarray, old: np.ndarray, new: np.ndarray) -> np.ndarray:
    """The corners v of the filled grid q: those of the corners `new` that stand for a sound corner of the mesh, whose cells
    (`old`) only went because they were near the damage, take its place again; the others follow."""
    v, name = v.copy(), np.arange(len(v))                    # name: the corner of the mesh that a corner of q stands for
    name[new], count = -1, int(old.max()) + 1
    side = {(a, b): (c[(k + 2) % 4], c[(k + 3) % 4]) for c in old.tolist() for k, (a, b) in enumerate(zip(c, c[1:] + c[:1]))}
    lines, lines_new = np.bincount(old.ravel(), minlength=count), np.bincount(q.ravel(), minlength=len(v))
    taken = np.zeros(count, bool)
    taken[q[q < count]] = True
    name[count:] = -1
    for _ in range(40):
        want: dict[int, set[int]] = {}
        open_ = np.isin(name, -1) & np.isin(np.arange(len(v)), new)
        for c in q[(name[q] < 0).any(1) & ((name[q] >= 0).sum(1) >= 2)].tolist():
            for k in range(4):
                on = side.get((int(name[c[k]]), int(name[c[(k + 1) % 4]])))
                for at, mate in zip((c[(k + 2) % 4], c[(k + 3) % 4]), on or ()):
                    if open_[at] and lines[mate] == lines_new[at] and not taken[mate]:
                        want.setdefault(at, set()).add(mate)
        found = False
        for at, mates in want.items():
            mate = min(mates)
            around = q[(q == at).any(1)]
            size = np.linalg.norm(v[around] - v[np.roll(around, 1, 1)], axis=2).mean()
            if len(mates) == 1 and not taken[mate] and np.linalg.norm(v[mate] - v[at]) < 0.25 * size:
                v[at], name[at], taken[mate], found = v[mate], mate, True, True
        free = new[name[new] < 0]
        if not found or not len(free):
            break
        v = _faired(v, q, free)
    return v


def _tidied(v: np.ndarray, q: np.ndarray, lost: np.ndarray) -> np.ndarray:
    """The cells without the odd ones right beside a hole."""
    for _ in range(3):
        g = _Grid(v, q, creases=False)
        hole = g.open.copy()
        hole[lost] = False
        near = np.zeros(len(v), bool)
        near[q[hole[q].any(1)].ravel()] = True
        odd = near & ~hole & ~g.regular & (g.count > 0) & ~_designed(g, False)
        if not odd.any():
            break
        q = q[~odd[q].any(1)]
    return q


def _designed(g: _Grid, alone: bool = True) -> np.ndarray:
    """Irregular corners with well-shaped cells (alone: and regular neighbours): made by the designer, no leftovers of a cut."""
    p, a, b = g.v[g.org], g.v[g.dst], g.v[g.org[_prv(g.all)]]
    size = np.linalg.norm(a - p, axis=1) * np.linalg.norm(b - p, axis=1)
    angle = np.degrees(np.arccos(np.clip(((a - p) * (b - p)).sum(1) / np.maximum(size, 1e-300), -1, 1)))
    odd = ~g.regular & (g.count > 0)
    crowd = odd[g.q].sum(1) > 1
    bad = np.zeros(len(g.v), bool)
    if alone:
        bad[g.q[crowd].ravel()] = True
    bad[g.org[(angle < np.where(g.count[g.org] == 3, 80, 40)) | (angle > 165)]] = True
    return odd & np.isin(g.count, (3, 5) if alone else (3,)) & ~g.open & ~bad


def _without_fans(v: np.ndarray, q: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(cells without the flat many-sided faces whose lines all run to one corner, all corners of these faces)"""
    gone = []
    for x in np.flatnonzero(np.bincount(q.ravel()) > 6).tolist():
        g = _Grid(v, q, creases=False)
        if not (g.org == x).any():
            continue
        steps = []
        for h in np.flatnonzero(g.org == x).tolist():        # over the diagonal to the far corner of the many-sided face
            for k in range(1, 65):
                far = int(g.dst[_nxt(h)])
                if not g.regular[far]:
                    steps.append(k)
                    break
                h = int(g.twin[_prv(g.twin[_prv(_nxt(_nxt(h)))])])
        if not steps:
            continue
        ring = v[np.unique(q[(q == x).any(1)])]
        n = np.linalg.svd(ring - ring.mean(0), full_matrices=False)[2][2]
        level = np.abs((v - v[x]) @ n) < 0.02
        hole, rest = np.array([x]), q
        for _ in range(int(np.median(steps))):
            touch = np.isin(rest, hole).any(1)
            hit = touch & level[rest].all(1)
            if (touch & ~hit).sum() > 0.2 * touch.sum():     # not flat: these cells stay as they are
                rest = q
                break
            hole, rest = np.unique(rest[hit]), rest[~hit]
        while len(rest) < len(q):                            # further out as long as it is flat: the lines run smoother there
            touch = np.isin(rest, hole).any(1)
            if not (np.abs((v[rest[touch]] - v[x]) @ n) < 0.005).all() or len(rest) - touch.sum() < 0.8 * len(q):
                break
            hole, rest = np.unique(rest[touch]), rest[~touch]
        if len(rest) < len(q):
            gone.append(np.unique(q[~_rows_in(q, rest)]))
            q = rest
    return q, np.concatenate(gone) if gone else np.empty(0, int)


def _spread(v: np.ndarray, x: np.ndarray, o: np.ndarray) -> np.ndarray:
    """The corners along the outline of a flat end, slid along it where their steps jump."""
    v, turn = v.copy(), np.flatnonzero(o == 3)
    if len(turn):
        for i, j in zip(turn, np.append(turn[1:], turn[0] + len(x))):
            run = x[np.arange(i, j + 1) % len(x)]
            p = _even(v[run])
            for _ in range(6):                               # no dents, where lines of the old cells ran out of the face
                e = np.diff(p, axis=0)
                e /= np.maximum(np.linalg.norm(e, axis=1), 1e-300)[:, None]
                turn_ = np.degrees(np.arccos(np.clip((e[1:] * e[:-1]).sum(1), -1, 1)))
                if len(p) < 6 or turn_.max() < 3 * np.median(turn_) + 3:
                    break
                for _ in range(4):
                    p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
            v[run] = p
    return v


def _closed_holes(v: np.ndarray, q: np.ndarray, wanted: set[int], total: int, level: set[int], guessing: bool) \
        -> tuple[np.ndarray, np.ndarray, set[int], int, int, np.ndarray]:
    """(corners, cells, corners around faces that stay open, flat ends, filled holes, new corners whose place is a guess): every
    hole is filled with regular cells, it
    grows until its outline allows it. Holes in flat faces (their corners in `level`) stay open."""
    wanted = set(wanted)
    ends = made = 0
    guess = np.empty(0, int)
    loose = np.empty(0, int)                                 # corners of filled rows that wait for their place
    for _ in range(400):
        q = _main_part(q, len(v))
        g = _Grid(v, q, creases=False)
        holes = [h for h in _loops(g) if not set(g.org[h].tolist()) <= wanted]
        if not holes:
            return v, q, wanted, ends, made, guess
        if len(q) < 0.4 * total:
            break
        loop = holes[0]
        x = g.dst[loop]
        o = g.count[x]
        twice = np.bincount(x, minlength=len(v))[x] > 1
        fresh = None
        if not twice.any():
            fresh = _row(g, loop)
            if fresh is None and ((o == 2) | (o == 3)).all():
                if (o == 3).sum() != 4 and set(x.tolist()) & level and skin.flat(v[x]) < 0.02:
                    v, ends = _spread(v, x, o), ends + 1     # a flat end: stays open, as one flat face
                    wanted |= set(x.tolist())
                    continue
                fresh = _block(g, loop)
                if fresh is None:
                    fresh = _plausible(g, loop, guessing)
                    if fresh is not None:
                        guess = np.concatenate([guess, loose, np.arange(len(v), len(fresh[0]))])
                made += fresh is not None
        if fresh is not None:
            count = len(v)
            v, more = fresh
            q = np.concatenate([q, more])
            if len(loose) and ((o == 2) | (o == 3)).all():
                v, loose = _faired(v, q, np.concatenate([loose, np.arange(count, len(v))])), loose[:0]
            continue
        bad = np.zeros(len(v), bool)
        bad[x[(o == 1) | twice] if ((o == 1) | twice).any() else x] = True
        gone = bad[q].any(1)
        if not twice.any() and (o == 1).any() and (~g.regular & ~g.open)[q[gone]].any():      # a corner of the design is not to go
            fresh = _long_row(g, loop)
            if fresh is not None:
                loose = np.concatenate([loose, np.arange(len(v), len(fresh[0]))])
                v, q = fresh[0], np.concatenate([q, fresh[1]])
                continue
        q = q[~gone]
    raise ValueError("a damaged place in the mesh can't be closed with regular cells: too much of the grid around it is missing")


def _row(g: _Grid, loop: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """(corners, new cells): one row of cells at the bottom of a narrow notch in the outline of a hole, or None without a notch."""
    x = g.dst[loop]
    o, n = g.count[x], len(x)
    for i in np.flatnonzero(o == 3).tolist():
        k = next((k for k in range(1, 5) if o[(i + k) % n] != 2), None)
        if k is None or o[(i + k) % n] != 3 or n < 2 * k + 8:
            continue
        up = [next((d for d in range(1, 4) if o[(j + s * d) % n] != 2), 0) for j, s in ((i, -1), (i + k, 1))]
        if not all(up) or o[(i - up[0]) % n] != 1 or o[(i + k + up[1]) % n] != 1:
            continue
        a, b = (i - 1) % n, (i + k + 1) % n
        p, r = g.v[x[a]], g.v[x[b]]
        s0 = p - g.v[x[a - 1]] if o[a] == 1 else _inward(g, int(loop[a]))
        s1 = g.v[x[(b + 1) % n]] - r if o[b] == 1 else -_inward(g, int(loop[b]))
        size = float(np.linalg.norm(r - p))
        s0, s1 = s0 * size / max(np.linalg.norm(s0), 1e-9), s1 * size / max(np.linalg.norm(s1), 1e-9)
        t = np.arange(1, k)[:, None] / k
        new = (1 - 3 * t ** 2 + 2 * t ** 3) * p + (3 * t ** 2 - 2 * t ** 3) * r + t * (1 - t) ** 2 * s0 - t ** 2 * (1 - t) * s1
        low = x[[(i + j) % n for j in range(k + 1)]]
        top = np.concatenate([[x[a]], len(g.v) + np.arange(k - 1), [x[b]]])
        return np.concatenate([g.v, new]), _cells(np.stack([low, top]))
    return None


def _long_row(g: _Grid, loop: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """(corners, new cells): the shortest row of cells between two corners of a hole that takes a jog out of its outline. The new
    corners have no good place yet."""
    x = g.dst[loop]
    o, n = g.count[x], len(x)
    turn = np.flatnonzero(o != 2)
    best = None
    for a, i in enumerate(turn.tolist()):
        j = int(turn[(a + 1) % len(turn)])
        k = (j - i) % n
        if o[i] != 3 or o[j] != 3 or not k or 1 not in (o[i - 1], o[(j + 1) % n]) or best and best[1] <= k:
            continue
        best = i, k
    if best is None:
        return None
    i, k = best
    low = x[(i + np.arange(k + 1)) % n]
    p, r = g.v[x[i - 1]], g.v[x[(i + k + 1) % n]]
    t = np.arange(1, k)[:, None] / k
    top = np.concatenate([[x[i - 1]], len(g.v) + np.arange(k - 1), [x[(i + k + 1) % n]]])
    return np.concatenate([g.v, p + (r - p) * t]), _cells(np.stack([low, top]))


def _inward(g: _Grid, h: int) -> np.ndarray:
    """How the grid line that ends at the open border, at the end of side h, would run on into the hole (mm per cell)."""
    a = int(_nxt(h))
    x, y, b = g.v[g.org[a]], g.v[g.dst[a]], int(g.ahead[a])
    return x - y if b < 0 else (3 * x - 4 * y + g.v[g.dst[b]]) / 2


def _block(g: _Grid, loop: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """(corners, new cells) for a hole with four corners and equal opposite sides, or None. The lines of the grid run on through the
    hole in the direction in which it is shorter."""
    x = g.dst[loop]
    turn = np.flatnonzero(g.count[x] == 3)
    if len(turn) != 4 or (g.count[x] > 3).any():
        return None
    a, b, c, d = np.diff(np.append(turn, turn[0] + len(x)))
    if a != c or b != d:
        return None
    loop = np.roll(loop, -turn[0] if a <= b else -turn[1])
    m, n = min(a, b), max(a, b)
    at = g.dst[loop]
    u, w = np.arange(m + 1), np.arange(n + 1)
    size = m + n
    bottom, right, top, side = u, m + w, (2 * m + n - u), (2 * size - w) % (2 * size)
    p = np.zeros((n + 1, m + 1, 3))
    p[0], p[n], p[:, 0], p[:, m] = g.v[at[bottom]], g.v[at[top]], g.v[at[side]], g.v[at[right]]
    slope = [_inward(g, int(h)) if g.count[g.dst[h]] == 2 else np.zeros(3) for h in loop]

    def hermite(k: np.ndarray, n: int) -> tuple[np.ndarray, ...]:
        t = (k / n)[:, None]
        return 1 - 3 * t ** 2 + 2 * t ** 3, 3 * t ** 2 - 2 * t ** 3, n * t * (1 - t) ** 2, -n * t ** 2 * (1 - t)

    f0, f1, f2, f3 = hermite(u, m)
    for j in range(1, n):
        p[j] = f0 * p[j, 0] + f1 * p[j, m] + f2 * slope[side[j]] - f3 * slope[right[j]]
    if n > 2:
        _, _, k2, k3 = hermite(w, n)
        for i in range(1, m):
            low = slope[bottom[i]] - (4 * p[1, i] - 3 * p[0, i] - p[2, i]) / 2
            up = slope[top[i]] - (4 * p[n - 1, i] - 3 * p[n, i] - p[n - 2, i]) / 2
            p[1:n, i] += (k2 * low - k3 * up)[1:n]
    ids = np.zeros((n + 1, m + 1), int)
    ids[0], ids[n], ids[:, 0], ids[:, m] = at[bottom], at[top], at[side], at[right]
    ids[1:n, 1:m] = len(g.v) + np.arange((n - 1) * (m - 1)).reshape(n - 1, m - 1)
    return np.concatenate([g.v, p[1:n, 1:m].reshape(-1, 3)]), _cells(ids)


def _plausible(g: _Grid, loop: np.ndarray, guessing: bool) -> tuple[np.ndarray, np.ndarray] | None:
    """(corners, new cells) for a hole with two or three corners, or None. Three sides that fit: three blocks round one corner with
    three lines. Else a few more irregular corners: the grid closes, but it need not be the one that was there."""
    x = g.dst[loop]
    turn = np.flatnonzero(g.count[x] == 3)
    if len(turn) not in (2, 3) or (g.count[x] > 3).any() or len(x) % 2:
        return None
    x = np.append(np.roll(x, -turn[0]), x[turn[0]]).tolist()
    at = [*(turn - turn[0]).tolist(), len(x) - 1]
    if not guessing and (len(turn) == 2 or min(_parts(*np.diff(at).tolist())) < 1):
        return None
    fill = _Fill(len(g.v), _hot(g) if len(turn) == 2 else set())
    if not fill.around([x[i:j + 1] for i, j in zip(at, at[1:])]):
        return None
    new, fresh = np.concatenate(fill.cells), np.arange(len(g.v), fill.count)
    v = np.concatenate([g.v, np.repeat(g.v[x].mean(0)[None], len(fresh), 0)])
    return _faired(v, np.concatenate([g.q, new]), fresh), new


class _Fill:
    """Cells for a hole, from the numbers of the corners along its sides (counter-clockwise, both ends included). `count` is the
    next free number; `hot`: corners on the outline where a line from an irregular corner outside arrives, it likely led to another
    one inside."""

    def __init__(self, count: int, hot: set[int]) -> None:
        self.count, self.hot = count, hot
        self.cells: list[np.ndarray] = []

    def line(self, a: int, b: int, n: int) -> list[int]:
        """n new sides from corner a to corner b."""
        self.count += n - 1
        return [a, *range(self.count - n + 1, self.count), b]

    def four(self, bottom: list[int], right: list[int], top: list[int], left: list[int]) -> None:
        """A regular block; bottom and top run left to right, left and right run up."""
        m, n = len(bottom) - 1, len(left) - 1
        ids = np.zeros((n + 1, m + 1), int)
        ids[0], ids[n], ids[:, 0], ids[:, m] = bottom, top, left, right
        ids[1:n, 1:m] = self.count + np.arange((n - 1) * (m - 1)).reshape(n - 1, m - 1)
        self.count += (n - 1) * (m - 1)
        self.cells.append(_cells(ids))

    def around(self, sides: list[list[int]]) -> bool:
        """Fills a hole with two or three sides; False when its sides are too short for that."""
        n = [len(x) - 1 for x in sides]
        if len(sides) == 3 and min(_parts(*n)) >= 1:
            k, self.count = _parts(*n), self.count + 1
            mid = self.count - 1
            spokes = [self.line(sides[i][k[i]], mid, k[(i + 1) % 3]) for i in range(3)]
            for i in range(3):
                before = sides[i - 1][::-1]
                self.four(sides[i][:k[i] + 1], spokes[i], spokes[i - 1], before[:k[(i + 1) % 3] + 1])
            return True
        if len(sides) == 3:                                  # one side longer than the two others: a block along the short one
            i = int(np.argmax(n))
            a, b, c = sides[i], sides[(i + 1) % 3], sides[(i + 2) % 3]
            cuts = [(_halves(len(a) - 1 - t + len(b) - 1, len(c) - 1 - t), t) for t in range(1, len(c) - 2)]
            cuts = [x for x in cuts if x[0]]
            if not cuts:
                return False
            t = max(cuts, key=lambda x: x[0][0])[1]
            over = self.line(a[-1 - t], c[t], len(b) - 1)
            self.four(a[-1 - t:], b, c[:t + 1][::-1], over)
            return self.around([a[:len(a) - t] + over[1:], c[t:]])
        best = _halves(*n, *([x in self.hot for x in y] for y in (sides[0], sides[1][::-1])))
        if not best:
            return False
        _, i, j, k = best
        a, c = sides[0], sides[1][::-1]
        over = self.line(a[i], c[j], k)
        return self.around([a[:i + 1], over, c[:j + 1][::-1]]) and self.around([a[i:], c[j:][::-1], over[::-1]])


def _parts(a: int, b: int, c: int) -> list[int]:
    """Sides of the three blocks that fill a hole with three sides; all are at least 1 when it can be done."""
    return [0] if (a + b + c) % 2 else [(a + b - c) // 2, (b + c - a) // 2, (c + a - b) // 2]


def _halves(m: int, n: int, hot0: list[bool] = (), hot1: list[bool] = ()) -> tuple[tuple[int, int], int, int, int] | None:
    """How to cut a hole with two sides of m and n steps into two holes with three sides, an irregular corner in each: ((how well it
    fits, smallest block), step on the first side, step on the second, both counted from the same corner, steps of the cut). It fits
    when the lines of the two corners meet the `hot` places of the sides and each other."""
    best = None
    at0, at1 = {i for i, x in enumerate(hot0) if x}, {i for i, x in enumerate(hot1) if x}
    for i in range(1, m):
        for j in range(1, n):
            for k in range(abs(i - j) + 2, i + j - 1, 2):
                r, t = m - i, n - j
                low = min(*_parts(i, k, j), *_parts(r, t, k))
                if low < 1:
                    continue
                fit = ((i + k - j) // 2 in at0) + ((j + k - i) // 2 in at1) + (i + (r + k - t) // 2 in at0) \
                    + (j + (t + k - r) // 2 in at1) + ((k + j - i) // 2 == (k + t - r) // 2)
                if best is None or (fit, low) > best[0]:
                    best = (fit, low), i, j, k
    return best


def _hot(g: _Grid) -> set[int]:
    """The corners on the open border of the grid where a line arrives that starts at an irregular corner."""
    out = set()
    for h in np.flatnonzero((~g.regular & ~g.open)[g.org]).tolist():
        while g.ahead[h] >= 0:
            h = int(g.ahead[h])
        if g.open[g.dst[h]]:
            out.add(int(g.dst[h]))
    return out


def _faired(v: np.ndarray, q: np.ndarray, fresh: np.ndarray) -> np.ndarray:
    """The corners v with those in `fresh` (at most about a thousand) placed so that the grid lines through them bend evenly, with
    rows as wide as they are elsewhere."""
    g = _Grid(v, q, creases=False)
    no, n = np.full(len(v), -1), len(fresh)
    no[fresh] = np.arange(n)
    known = (no[g.org] < 0) & (no[g.dst] < 0)
    size, strip = np.linalg.norm(v[g.dst] - v[g.org], axis=1), _strips(g)
    step = np.full(int(strip.max()) + 1, float(np.median(size[known] if known.any() else size)))
    for k in np.unique(strip[(no[g.org] >= 0) | (no[g.dst] >= 0)]).tolist():
        if known[strip == k].any():
            step[k] = np.median(size[known & (strip == k)])
    step = np.maximum(step[strip], 1e-6)
    h, b = g.all, g.ahead
    c = np.where(b >= 0, g.ahead[b], -1)
    h = h[(c >= 0) & (h < np.where(c >= 0, g.twin[c], -1))]
    line = np.stack([g.org[h], g.dst[h], g.dst[b[h]], g.dst[c[h]]], 1)
    h = h[(no[line] >= 0).any(1)]
    line = line[(no[line] >= 0).any(1)]
    s = np.stack([step[h], step[b[h]], step[c[h]]], 1)
    s[s.max(1) < 1.8 * s.min(1)] = 1.0                       # about even: even steps are the exact ones on a subdivision surface
    t = np.concatenate([np.zeros((len(h), 1)), np.cumsum(s, 1)], 1)
    w = np.stack([np.prod([t[:, i] - t[:, j] for j in range(4) if j != i], axis=0) for i in range(4)], 1)
    w = (s.prod(1) * 2)[:, None] / w                         # the third difference, 1 3 3 1 for even steps
    a, r = np.zeros((len(h), n)), np.zeros((len(h), 3))
    for k in range(4):
        new = no[line[:, k]] >= 0
        np.add.at(a, (np.flatnonzero(new), no[line[new, k]]), w[new, k])
        r[~new] -= w[~new, k, None] * v[line[~new, k]]
    more, goal = [], []
    for x in fresh[~g.regular[fresh]].tolist():              # an irregular corner lies in the middle of its neighbours
        row, right = np.zeros(n), np.zeros(3)
        out = np.flatnonzero(g.org == x)
        near = step[out] if step[out].max() > 1.8 * step[out].min() else np.ones(len(out))
        for y, weight in zip(g.dst[out], near.mean() / near):
            row[no[x]] -= weight
            if no[y] >= 0:
                row[no[y]] += weight
            else:
                right -= weight * v[y]
        more.append(row)
        goal.append(right)
    if more:
        a, r = np.concatenate([a, np.array(more)]), np.concatenate([r, np.array(goal)])
    v = v.copy()
    v[fresh] = np.linalg.solve(a.T @ a, a.T @ r)
    return v


def _cells(ids: np.ndarray) -> np.ndarray:
    return np.stack([ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1]], -1).reshape(-1, 4)


def _rows_in(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    key = lambda q: q[:, 0].astype(np.int64) * 2 ** 40 + q[:, 1] * 2 ** 20 + q[:, 2]                                  # noqa: E731
    return np.isin(key(a), key(b))


def _even(p: np.ndarray) -> np.ndarray:
    """The points of a line, slid along it where their steps jump."""
    step = np.linalg.norm(np.diff(p, axis=0), axis=1)
    if len(p) < 5 or (np.maximum(step[1:], step[:-1]) < 1.6 * np.minimum(step[1:], step[:-1])).all():
        return p
    s = np.concatenate([[0.0], np.cumsum(step)])
    e = np.concatenate([[step[:2].mean()], step, [step[-2:].mean()]])
    for _ in range(40):
        e[1:-1] = (e[:-2] + 2 * e[1:-1] + e[2:]) / 4
        e[0], e[-1] = e[1], e[-2]
    new = np.concatenate([[0.0], np.cumsum(e[1:-1])]) * s[-1] / e[1:-1].sum()
    keep = np.concatenate([[True], step > 0.4 * np.median(step)])
    keep[-1] = True
    k = skin.knots(s[keep] / s[-1], min(4, int(keep.sum())))
    o = min(4, int(keep.sum()))
    c = np.linalg.solve(skin.basis(k, o, s[keep] / s[-1]), p[keep])
    out = skin.basis(k, o, new / s[-1]) @ c
    out[0], out[-1] = p[0], p[-1]
    return out


# ---- smooth curves along the grid lines ------------------------------------------------
def _strips(g: _Grid) -> np.ndarray:
    """Sides that lie across from each other, cell after cell, share one parameter step: their number."""
    out, count = np.full(len(g.all), -1), 0
    twin, over = g.twin.tolist(), _nxt(_nxt(g.all)).tolist()
    lab = out.tolist()
    for s in range(len(lab)):
        if lab[s] >= 0:
            continue
        for h in (s, twin[s]):                               # both ways from here
            while h >= 0 and lab[over[h]] < 0:
                lab[h] = lab[over[h]] = count
                h = twin[over[h]]
            if h >= 0:
                lab[h] = count
        count += 1
    return np.array(lab)


class _Shape:
    """Slopes and twists of the smooth surface at every corner of every cell, from cubic curves along whole grid lines.

    out[h], into[h]: the slope at the start and at the end of side h, along it, on the side's own part of the line (mm per unit of
    the parameter). twist[h]: the mixed derivative at the start of h, along h and along the next side counter-clockwise."""

    def __init__(self, g: _Grid) -> None:
        self.g = g
        self.lines = g.chains()
        self.line = np.empty(len(g.all), int)
        for k, (run, _) in enumerate(self.lines):
            self.line[run] = k
        n = _nxt(g.all)
        far = np.where(g.twin >= 0, _prv(np.maximum(g.twin, 0)), 0)
        self.kink = g.sharp[n] & ((g.twin < 0) | g.sharp[far])             # at the end of h another edge crosses the line
        self.strip = _strips(g)
        self.soft = np.zeros(len(g.all), bool)                               # lines where a flat part meets a tight one
        self.gives = np.zeros(len(g.all), bool)                              # the cell of h is on the flatter side of such a line
        self.step = self._steps()[self.strip]
        self.saved: dict = {}
        self._solve()
        if self._breaks():
            self._solve()

    def _steps(self) -> np.ndarray:
        """One parameter step per strip: equal steps where the corners sit on a subdivision surface (its smooth curve then is the
        exact one), steps as long as the cells where the spacing jumps."""
        g, v, count = self.g, self.g.v, int(self.strip.max()) + 1
        h = g.all[(g.ahead >= 0) & ~self.kink]
        k = g.ahead[h]
        two = (g.back[h] >= 0) & (g.ahead[k] >= 0)
        c0, c1 = (np.linalg.norm(v[g.dst[x]] - v[g.org[x]], axis=1) for x in (h, k))
        even, long_ = np.full(len(h), np.nan), np.full(len(h), np.nan)
        p0, p1, p2, p3, p4 = (v[x][two] for x in (g.org[g.back[h]], g.org[h], g.dst[h], g.dst[k], g.dst[g.ahead[k]]))
        ca, cb, a, b = np.linalg.norm(p1 - p0, axis=1), np.linalg.norm(p4 - p3, axis=1), c0[two], c1[two]
        even[two] = np.linalg.norm(p2 - (4 * p1 + 4 * p3 - p0 - p4) / 6, axis=1)
        t = np.stack([-a - ca, -a, b, b + cb])               # the corner guessed from the four around it, by their distances
        w = np.stack([np.prod([t[j] / (t[j] - t[i]) for j in range(4) if j != i], axis=0) for i in range(4)])
        long_[two] = np.linalg.norm(p2 - (w[0, :, None] * p0 + w[1, :, None] * p1 + w[2, :, None] * p3 + w[3, :, None] * p4), axis=1)
        a, b = self.strip[h], self.strip[k]
        self.ratio = {}
        rows, rhs = [np.eye(count) * 1e-3], [np.zeros(count)]
        key = a * count + b
        o = np.argsort(key, kind="stable")
        for part in np.split(o, np.flatnonzero(np.diff(key[o])) + 1):
            i, j = int(a[part[0]]), int(b[part[0]])
            r = float(np.median(np.log(c1[part] / c0[part])))
            if not two[part].any():
                same = abs(r) < math.log(1.7)
            else:
                e, c = np.nanmedian(even[part]), np.nanmedian(long_[part])
                same = e <= max(2 * c, 0.002 * float(np.median(c0[part])))
            self.ratio[i, j] = 0.0 if same else r
            if i < j:
                row = np.zeros((1, count))
                weight = math.sqrt(len(part)) * (30 if same else 1)
                row[0, i], row[0, j] = -weight, weight
                rows.append(row)
                rhs.append(np.array([0.0 if same else r * weight]))
        m = np.concatenate(rows)
        x = np.linalg.lstsq(m, np.concatenate(rhs), rcond=None)[0]
        x = x - np.median(x)
        return np.exp(np.where(abs(x) < 2e-3, 0.0, x))

    def _breaks(self) -> bool:
        """Lines where the spacing jumps and a smooth curve would swing out: the slope there comes from the flatter side alone."""
        g, v = self.g, self.g.v
        h = g.all[(g.ahead >= 0) & ~self.kink]
        k = g.ahead[h]
        jump = np.array([abs(self.ratio.get((int(i), int(j)), 0.0)) > math.log(1.5) for i, j in zip(self.strip[h], self.strip[k])], bool)
        h, k = h[jump], k[jump]
        two = (g.back[h] >= 0) & (g.ahead[k] >= 0)
        h, k = h[two], k[two]
        if not len(h):
            return False

        def turn(a: np.ndarray, b: np.ndarray) -> np.ndarray:
            c = (a * b).sum(1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-300)
            return np.degrees(np.arccos(np.clip(c, -1, 1)))

        d0, d1, d2, d3 = (v[g.dst[x]] - v[g.org[x]] for x in (g.back[h], h, k, g.ahead[k]))
        l0, l1, l2, l3 = (np.linalg.norm(d, axis=1) for d in (d0, d1, d2, d3))
        rate0, rate1 = turn(d0, d1) / (l0 + l1), turn(d2, d3) / (l2 + l3)
        left = rate0 <= rate1
        t0 = d1 / l1[:, None] + (d1 / l1[:, None] - d0 / l0[:, None]) * (l1 / (l0 + l1))[:, None]
        t1 = d2 / l2[:, None] - (d3 / l3[:, None] - d2 / l2[:, None]) * (l2 / (l2 + l3))[:, None]
        off = turn(np.where(left[:, None], t0, t1), self.into[h])
        swing = np.radians(off) * np.where(left, l1, l2) * 0.15
        line, found = self.line[_nxt(h)], False              # the crossing line, seen from the cell of h
        for n in np.unique(line).tolist():
            m = line == n
            if np.median(off[m]) > 1.5 and np.median(swing[m]) > 0.01 or np.median(swing[m]) > 0.03:
                run = self.lines[n][0]
                other = g.twin[run]
                self.soft[run] = True
                self.soft[other[other >= 0]] = True
                flat = np.median(rate0[m]) <= np.median(rate1[m])
                self.gives[run] = flat
                self.gives[other[other >= 0]] = not flat
                found = True
        return found

    def _solve(self) -> None:
        """All slopes, then all twists; around irregular corners both are fitted so that neighbours meet in one tangent plane."""
        g = self.g
        n = len(g.all)
        x, self.start = g.v[g.org], np.full((n, 3), np.nan)
        self.end = self.start.copy()
        y = g.v[g.dst]
        self.out, self.into = self._along(x, y)
        fans = self._fans()
        for spokes, closed in fans:
            self._one_plane(spokes, closed)
        self._into_flats()
        self.out, self.into = self._along(x, y)
        self.start[:], self.end[:] = np.nan, np.nan
        up0, up1 = -self.into[_prv(g.all)], self.out[_nxt(g.all)]            # the slope across the line, at both ends of h
        self.twist = self._corners(*self._along(up0, up1))
        for spokes, closed in fans:
            self._fair_twists(spokes, closed)
        self.twist = np.where(np.isnan(self.start), self._corners(*self._along(up0, up1)), self.start)

    def _corners(self, out: np.ndarray, into: np.ndarray) -> np.ndarray:
        """Twists: the mean of what the two lines through a corner say, the same for all cells that meet smoothly there."""
        g = self.g
        w = (out - into[_prv(g.all)]) / 2
        full = g.regular & ~g.open
        rough = np.zeros(len(g.v), bool)
        rough[g.org[g.sharp | self.soft]] = True
        h = g.all[(full & ~rough)[g.org]]
        a = g.twin[_prv(h)]
        b = g.twin[_prv(a)]
        w[h] = (w[h] - w[a] + w[b] - w[g.twin[_prv(b)]]) / 4
        return w

    def _along(self, first: np.ndarray, last: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The derivative along every line of values that sit on its corners (at the start and at the end of every side)."""
        out, into = np.zeros_like(first), np.zeros_like(first)
        for run, loop in self.lines:
            stop = self.kink[run] | self.soft[_nxt(run)]
            val = np.concatenate([first[run], last[run[-1:]]])
            h = self.step[run]
            if loop:
                cuts = np.flatnonzero(stop)
                if not len(cuts):
                    d = self._matrix(h, "loop") @ first[run]
                    out[run], into[run] = d, np.roll(d, -1, 0)
                    continue
                run = np.roll(run, -cuts[0] - 1)
                stop, h = np.roll(stop, -cuts[0] - 1), np.roll(h, -cuts[0] - 1)
                val = np.concatenate([first[run], last[run[-1:]]])
            inner = np.flatnonzero(stop[:-1])
            edges = [0, *(inner + 1).tolist(), len(run)]
            parts = list(zip(edges, edges[1:]))
            tied = [None if self.kink[run[b - 1]] or not self.soft[_nxt(run[b - 1])] else bool(self.gives[_nxt(run[b - 1])])
                    for _, b in parts]                       # at the end of a part: free, or does it hand its slope on (True)?
            if not loop:
                tied[-1] = None
            todo, done = list(range(len(parts))), {}
            while todo:
                ready = [i for i in todo if not (tied[i] is False and (i + 1) % len(parts) in todo and len(parts) > 1)
                         and not (tied[i - 1] is True and (i - 1) % len(parts) in todo and len(parts) > 1)] or todo[:1]
                for i in ready:
                    a, b = parts[i]
                    s = self.start[run[a]] if a == 0 and not loop else None
                    e = self.end[run[b - 1]] if b == len(run) and not loop else None
                    s = None if s is None or np.isnan(s[0]) else s
                    e = None if e is None or np.isnan(e[0]) else e
                    if tied[i - 1] is True and (i > 0 or loop) and (i - 1) % len(parts) in done:
                        s = done[(i - 1) % len(parts)][-1]
                    if tied[i] is False and (i + 1) % len(parts) in done:
                        e = done[(i + 1) % len(parts)][0]
                    m = self._matrix(h[a:b], (s is not None, e is not None))
                    ends = np.stack([np.zeros(3) if x is None else x for x in (s, e)])
                    d = m @ np.concatenate([val[a:b + 1], ends])
                    done[i] = d
                    out[run[a:b]], into[run[a:b]] = d[:-1], d[1:]
                    todo.remove(i)
        return out, into

    def _matrix(self, h: np.ndarray, kind: Any) -> np.ndarray:
        """Takes the values at the corners (and the given slopes at both ends) to the slopes of the smooth cubic curve."""
        key = (kind, h.tobytes())
        if key in self.saved:
            return self.saved[key]
        n = len(h)
        if kind == "loop":
            a, b = np.zeros((n, n)), np.zeros((n, n))
            i = np.arange(n)
            l, r = h[i - 1], h
            np.add.at(a, (i, i - 1), r)
            np.add.at(a, (i, i), 2 * (l + r))
            np.add.at(a, (i, (i + 1) % n), l)
            np.add.at(b, (i, i - 1), -3 * r / l)
            np.add.at(b, (i, i), 3 * r / l - 3 * l / r)
            np.add.at(b, (i, (i + 1) % n), 3 * l / r)
        else:
            a, b = np.zeros((n + 1, n + 1)), np.zeros((n + 1, n + 3))
            for i in range(1, n):
                l, r = h[i - 1], h[i]
                a[i, i - 1:i + 2] = r, 2 * (l + r), l
                b[i, i - 1:i + 2] = -3 * r / l, 3 * r / l - 3 * l / r, 3 * l / r
            cubic = n > 2 or n == 2 and any(kind)
            for given, i, s in ((kind[0], 0, 1), (kind[1], n, -1)):
                p, q = i + s, i + 2 * s
                h0 = h[0] if s > 0 else h[-1]
                if given:
                    a[i, i], b[i, n + 1 if s > 0 else n + 2] = 1, 1
                elif cubic:                                  # no jump in the third derivative at the next corner
                    h1 = h[1] if s > 0 else h[-2]
                    d = h0 + h1
                    a[i, i], a[i, p] = h1, d
                    k0, k1 = (h0 + 2 * d) * h1 / d / h0 * s, h0 ** 2 / d / h1 * s
                    b[i, i], b[i, p], b[i, q] = -k0, k0 - k1, k1
                elif n == 1 and not any(kind):
                    a[i, i], b[i, 0], b[i, 1] = 1, -1 / h0, 1 / h0
                else:                                        # a parabola
                    a[i, i] = a[i, p] = 1
                    b[i, i], b[i, p] = -2 * s / h0, 2 * s / h0
        m = np.linalg.solve(a, b)
        self.saved[key] = m
        return m

    # -- irregular corners ------------------------------------------------------------
    def _fans(self) -> list[tuple[list[int], bool]]:
        """Round every irregular corner the smooth groups of cells between sharp edges: (the sides that leave it, all around)."""
        g, first, out = self.g, {}, []
        odd = ~g.regular & (g.count > 0)
        for h in np.flatnonzero(odd[g.org]).tolist():
            first.setdefault(int(g.org[h]), h)
        for h in first.values():
            fan = g.fan(h)
            sharp = [bool(g.sharp[k]) for k in fan]
            if not any(sharp):
                out.append((fan, True))
                continue
            i = sharp.index(True)
            fan, sharp = fan[i:] + fan[:i], sharp[i:] + sharp[:i]
            group = [fan[0]]
            for k, s in zip(fan[1:], sharp[1:]):
                if s:
                    out.append((group, False))
                    group = []
                group.append(k)
            out.append((group, False))
        return out

    def _into_flats(self) -> None:
        """Where the skin runs smoothly into an open flat face its slopes at the border lie in that plane."""
        g = self.g
        self.level = np.zeros(len(g.all), bool)              # sides on the border of an open face that the skin meets smoothly
        for loop in _loops(g):
            x = g.dst[loop]
            n = skin.normal(g.v[x])
            c = g.v[g.q[loop // 4]]
            m = np.cross(c[:, 2] - c[:, 0], c[:, 3] - c[:, 1])
            m /= np.maximum(np.linalg.norm(m, axis=1), 1e-300)[:, None]
            smooth = m @ n > math.cos(math.radians(SHARP))
            if smooth.mean() < 0.9:                          # the straight side of a flat end may be smooth when its rim is sharp
                a = np.flatnonzero(g.count[x] == 3)
                smooth = smooth if len(a) else np.zeros(len(x), bool)
            self.level[loop[smooth]] = True
            soft = set(x[smooth].tolist()) | set(g.org[loop[smooth]].tolist())
            for y in soft:
                fan = g.fan(int(np.flatnonzero(g.org == y)[0]))
                both = all(self.level[h] for h in (fan[0], int(_prv(fan[-1]))))
                for i, h in enumerate(fan):
                    if i == 0 or not both and len(fan) == 2:
                        continue
                    t = self.out[h] if np.isnan(self.start[h][0]) else self.start[h]
                    flat = t - (t @ n) * n
                    self.start[h] = flat * np.linalg.norm(t) / max(np.linalg.norm(flat), 1e-300)
                    self.end[g.twin[h]] = -self.start[h]

    def _spokes(self, fan: list[int], closed: bool) -> list[np.ndarray]:
        t = [self.out[h] for h in fan]
        return t if closed else [*t, -self.into[int(_prv(fan[-1]))]]

    def _one_plane(self, fan: list[int], closed: bool) -> None:
        """Turns the slopes of the lines that meet here into one plane."""
        g, t = self.g, self._spokes(fan, closed)
        k = len(fan)
        if k < 2:
            return
        n = sum(np.cross(t[i], t[(i + 1) % len(t)]) for i in range(k))
        n = n / max(np.linalg.norm(n), 1e-300)
        if not closed:                                       # the two sharp edges keep their direction
            a, b = t[0] / np.linalg.norm(t[0]), t[-1] / np.linalg.norm(t[-1])
            c = np.cross(a, b)
            n = np.sign(c @ n) * c / np.linalg.norm(c) if np.linalg.norm(c) > 0.3 else n - (n @ a) * a
            n = n / max(np.linalg.norm(n), 1e-300)
        for i, h in enumerate(fan):
            if not closed and i == 0:
                continue
            flat = t[i] - (t[i] @ n) * n
            flat = flat * np.linalg.norm(t[i]) / max(np.linalg.norm(flat), 1e-300)
            self.start[h] = flat
            if g.twin[h] >= 0:
                self.end[g.twin[h]] = -flat

    def _fair_twists(self, fan: list[int], closed: bool) -> None:
        """Twists for the cells round an irregular corner: the slopes across every line out of it then agree from the next corner on."""
        t = self._spokes(fan, closed)
        k = len(fan)
        rows, rhs = [np.eye(k) * 1e-3], [np.array([self.twist[h] for h in fan]) * 1e-3]
        for i in range(k) if closed else range(1, k):
            row = np.zeros((1, k))
            row[0, i] += 1
            row[0, i - 1] += 1
            rows.append(row)
            rhs.append((-3 * (t[(i + 1) % len(t)] + t[i - 1]) / self.step[fan[i]])[None])
        w = np.linalg.lstsq(np.concatenate(rows), np.concatenate(rhs), rcond=None)[0]
        for h, x in zip(fan, w):
            self.start[h] = x
            self.end[int(_prv(h))] = -x


# ---- patches ------------------------------------------------------------------------------
class _Patch:
    """A rectangle of cells: low[j, i] = the lower side of the cell in row j, column i; ring = its last column meets the first."""

    def __init__(self, low: np.ndarray, ring: bool) -> None:
        self.low, self.ring = low, ring
        self.rows, self.cols = low.shape


def _laid(v: np.ndarray, q: np.ndarray, most: int) -> tuple[_Shape, list]:
    """(the shape, [(patch, its surface)])"""
    shape = _Shape(_Grid(v, q))
    cut = _borders(shape)
    _four_sides(shape, cut)
    apart = False
    for _ in range(60):
        patches = _rectangles(shape, cut)
        long_ = next((p for p in patches if max(p.rows, p.cols) + 3 > most or (p.rows + 3) * (p.cols + 3) > MOST_ALL), None)
        if long_ is None:
            out = [(p, _surface(shape, p)) for p in patches]
            bad = [] if apart else [p for p, s in out if skin.folds({"sides": [s]}) is not None]
            starts = _corner_sides(shape, cut, bad)
            if not starts:
                return shape, out
            apart = True                                     # mend.py closes a hole with the whole edges of its neighbours
            _run_on(shape, cut, starts)
            continue
        p = long_
        across = p.cols >= p.rows
        k = max(1, math.ceil(max(p.rows, p.cols) / (most - 3)))
        at = [round(i * max(p.rows, p.cols) / max(k, 2)) for i in range(1, max(k, 2))]
        for i in at + [0] * p.ring:                          # only through this patch: its neighbours stay whole
            _both(shape, cut, _prv(p.low[:, i]) if across else p.low[i])
    raise ValueError("the mesh is too fine: its patches would need more poles than Solid Edge takes")


def _corner_sides(shape: _Shape, cut: np.ndarray, patches: list) -> list[int]:
    """The sides that leave the corners of these patches, where no border runs yet."""
    g = shape.g
    ids = {int(x) for p in patches if not p.ring for x in _points(g, p)[[0, 0, -1, -1], [0, -1, 0, -1]]}
    return [int(h) for h in np.flatnonzero(np.isin(g.org, list(ids)) & ~cut)] if ids else []


def _four_sides(shape: _Shape, cut: np.ndarray) -> None:
    """Lines away from every open face with corners until four borders or more run around it: Solid Edge closes four."""
    g = shape.g
    for loop in _loops(g):
        n = len(loop)
        for _ in range(4):
            x = [int(_nxt(h)) for h in loop]                 # the side that leaves the rim at the end of every rim side
            stop = np.flatnonzero([g.count[g.org[k]] != 2 or cut[k] for k in x])
            if not 0 < len(stop) < 4:
                break
            size = np.concatenate([[0.0], np.cumsum(np.linalg.norm(g.v[g.org[loop]] - g.v[g.dst[loop]], axis=1))])
            runs = [(a, b if b > a else b + n) for a, b in zip(stop, np.roll(stop, -1))]
            length = [(size[b] - size[a]) if b <= n else size[n] - size[a] + size[b - n] for a, b in runs]
            k = int(np.argmax(length))
            a, b = runs[k]
            part = 3 if len(stop) == 2 else 2                # two sides: the long one becomes three
            at = np.array([(size[i] if i <= n else size[n] + size[i - n]) - size[a] for i in range(a, b + 1)])
            _run_on(shape, cut, [x[(a + int(np.argmin(abs(at - length[k] / part)))) % n]])


def _both(shape: _Shape, cut: np.ndarray, h: np.ndarray) -> None:
    cut[h] = True
    tw = shape.g.twin[h]
    cut[tw[tw >= 0]] = True


def _mark(shape: _Shape, cut: np.ndarray, h: int) -> None:
    """A border along the whole grid line through side h."""
    _both(shape, cut, shape.lines[shape.line[h]][0])


def _run_on(shape: _Shape, cut: np.ndarray, starts: list[int]) -> None:
    """Borders that start with these sides and run straight on, all at the same pace, each until it meets another one: the slopes come
    from the whole grid lines, so the one side of a large patch fits exactly to the several small ones beyond."""
    g = shape.g
    size = np.linalg.norm(g.v[g.dst] - g.v[g.org], axis=1)
    todo = [(float(size[h]), int(h)) for h in starts if not cut[h]]
    heapq.heapify(todo)
    while todo:
        way, h = heapq.heappop(todo)
        if cut[h]:                                           # one came from the other end
            continue
        _both(shape, cut, np.array([h]))
        across = [int(_nxt(h))] + ([int(_prv(g.twin[h]))] if g.twin[h] >= 0 else [])
        k = int(g.ahead[h])
        if k >= 0 and not cut[across].any():
            heapq.heappush(todo, (way + float(size[k]), k))


def _borders(shape: _Shape) -> np.ndarray:
    """Which sides are borders of patches: the sharp edges, and the grid lines from their ends and from the irregular corners on."""
    g, cut = shape.g, np.zeros(len(shape.g.all), bool)
    _both(shape, cut, np.flatnonzero(g.sharp | shape.soft | (g.twin < 0)))
    starts = []
    for run, loop in shape.lines:
        way = [run] + ([g.twin[run[::-1]]] if (g.twin[run] >= 0).all() else [])
        for w in way:
            if not loop and not g.regular[g.org[w[0]]]:
                starts.append(int(w[0]))
            on = cut[w]
            for i in np.flatnonzero(on[:-1] & ~on[1:]).tolist() + ([len(w) - 1] if loop and on[-1] and not on[0] else []):
                starts.append(int(w[(i + 1) % len(w)]))      # a sharp edge ends here
    _run_on(shape, cut, starts)
    return cut


def _rectangles(shape: _Shape, cut: np.ndarray) -> list[_Patch]:
    g, seen, out = shape.g, np.zeros(len(shape.g.q), bool), []
    corner = g.all[cut & cut[_prv(g.all)]]
    edge = g.all[cut]
    for starts in (corner, edge, g.all[::4]):
        for h in starts.tolist():
            if seen[h // 4]:
                continue
            row, k = [], h
            while True:
                row.append(k)
                n = int(_nxt(k))
                if cut[n]:
                    ring = False
                    break
                k = int(_nxt(g.twin[n]))
                if k == h:
                    ring = True
                    break
            if starts is g.all[::4] or not cut[h]:           # no border at all: closed both ways. Two halves make a solid
                up = [h]
                while True:
                    k = int(g.twin[_nxt(_nxt(up[-1]))])
                    if k == h:
                        break
                    up.append(k)
                _mark(shape, cut, h)
                _mark(shape, cut, up[len(up) // 2])
                return _rectangles(shape, cut)
            rows, low = [], np.array(row)
            while True:
                rows.append(low)
                top = _nxt(_nxt(low))
                if cut[top].any():
                    break
                low = g.twin[top]
            low = np.array(rows)
            if not cut[top].all() or seen[low // 4].any() or not ring and not cut[_prv(low[:, 0])].all():
                raise ValueError("the grid of cells doesn't fall apart into rectangles")
            seen[low // 4] = True
            out.append(_Patch(low, ring))
    return out


def _params(shape: _Shape, p: _Patch) -> tuple[np.ndarray, np.ndarray]:
    a, b = shape.step[p.low[0]], shape.step[_prv(p.low[:, 0])]
    return np.concatenate([[0.0], np.cumsum(a)]), np.concatenate([[0.0], np.cumsum(b)])


def _points(g: _Grid, p: _Patch) -> np.ndarray:
    """Numbers of the corners (rows + 1, cols + 1)."""
    top = _nxt(_nxt(p.low[-1]))
    low = np.concatenate([g.org[p.low], g.dst[p.low[:, -1:]]], 1)
    return np.concatenate([low, np.append(g.dst[top], g.org[top[-1]])[None]])


def _surface(shape: _Shape, p: _Patch) -> dict:
    """The bicubic patch through its corners with the slopes of the grid lines along its border."""
    g, low = shape.g, p.low
    m, n = p.cols, p.rows
    left, right, top = _prv(low[:, 0]), _nxt(low[:, -1]), _nxt(_nxt(low[-1]))
    d = np.zeros((n + 3, m + 3, 3))
    d[:n + 1, :m + 1] = g.v[_points(g, p)]
    d[:n, m + 1], d[n, m + 1] = shape.out[low[:, 0]], -shape.into[top[0]]
    d[:n, m + 2], d[n, m + 2] = shape.into[low[:, -1]], -shape.out[top[-1]]
    d[n + 1, :m], d[n + 1, m] = -shape.into[_prv(low[0])], shape.out[right[0]]
    d[n + 2, :m], d[n + 2, m] = -shape.out[_prv(low[-1])], shape.into[right[-1]]
    w = shape.twist
    d[n + 1, m + 1], d[n + 1, m + 2], d[n + 2, m + 2], d[n + 2, m + 1] = w[low[0, 0]], -w[right[0]], w[top[-1]], -w[left[-1]]
    tu, tv = _params(shape, p)
    (ku, au), (kv, av) = _clamped(tu), _clamped(tv)
    d[:, m + 1:] *= tu[-1]
    d[n + 1:] *= tv[-1]
    c = np.linalg.solve(av, d.reshape(n + 3, -1)).reshape(n + 3, m + 3, 3)
    c = np.linalg.solve(au, c.transpose(1, 0, 2).reshape(m + 3, -1)).reshape(m + 3, n + 3, 3).transpose(1, 0, 2)
    return skin.surface(c, ku, kv, 4, 4)


def _clamped(t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(knots 0..1, matrix poles -> values at t and slopes at both ends)"""
    s = t / t[-1]
    k = np.concatenate([[0.0] * 4, s[1:-1], [1.0] * 4])
    return k, np.concatenate([skin.basis(k, 4, s), skin.basis(k, 4, s[[0, -1]], 1)])


def _slid(points: np.ndarray, targets: np.ndarray) -> np.ndarray:
    """How far (in steps) every point of a closed row has to move along it to face its target; zeros when they would pass each
    other."""
    n = len(points)
    wave = np.fft.fft(3 * (np.roll(points, -1, 0) - np.roll(points, 1, 0)), axis=0)
    slope = np.fft.ifft(wave / (4 + 2 * np.cos(2 * np.pi * np.arange(n) / n))[:, None], axis=0).real
    fine = np.arange(-40, 41) / 20                           # two steps to both sides
    k = np.floor(fine).astype(int)
    t = (fine - k)[None, :, None]
    i = (np.arange(n)[:, None] + k) % n
    curve = (2 * t**3 - 3 * t**2 + 1) * points[i] + (3 * t**2 - 2 * t**3) * points[(i + 1) % n] \
        + (t**3 - 2 * t**2 + t) * slope[i] + (t**3 - t**2) * slope[(i + 1) % n]
    d = np.linalg.norm(curve - targets[:, None], axis=2)
    best = d.argmin(1)
    slide = fine[best]
    if (1 + np.roll(slide, -1) - slide < 0.2).any():
        return np.zeros(n)
    points[:] = curve[np.arange(n), best]
    return slide


def _beyond(g: _Grid, own: np.ndarray, rim: np.ndarray) -> np.ndarray:
    """For every corner of the rim the next one outside the corners `own` (-1: none)."""
    a, b = g.q.reshape(-1), g.q[:, [1, 2, 3, 0]].reshape(-1)
    inside, out = np.zeros(len(g.v), bool), np.full(len(g.v), -1)
    inside[own] = True
    for x, y in ((a, b), (b, a)):
        ok = inside[x] & ~inside[y]
        out[x[ok]] = y[ok]
    return out[rim]


def _square_on(g: _Grid, points: np.ndarray, own: np.ndarray, rim: np.ndarray) -> np.ndarray:
    """Slides the corners of the rim of a patch (`own` = all its corners) and of the next row outside it along their rows, until
    the lines across run square to them (changes `points`). Returns how far the rim corners went, in steps along the rim."""
    rows = [rim]
    for _ in range(2):
        rows.append(_beyond(g, np.concatenate([own.ravel(), *rows[1:]]), rows[-1]))
        if (rows[-1] < 0).any() or len(np.unique(rows[-1])) < len(rim):
            return np.zeros(len(rim))
    slide = np.zeros(len(rim))
    for row, target in ((rows[1], rows[2]), (rows[0], rows[1])):
        at = points[row]
        slide = _slid(at, points[target])
        points[row] = at
    return slide


def _angle(p: np.ndarray, j: int, i: int) -> float:
    """The angle (0 to 360 deg) inside a net of points at one of its corners (j, i: 0 = first, 1 = last row and column)."""
    d = (p[::-1] if j else p)[:, ::-1 if i else 1]
    x, y, n = d[0, 1] - d[0, 0], d[1, 0] - d[0, 0], np.cross(d[2, 3] - d[3, 2], d[3, 3] - d[2, 2])
    return math.degrees(math.atan2(float(np.cross(x, y) @ n) / max(float(np.linalg.norm(n)), 1e-300), float(x @ y))) % 360


def _rounded_corners(shape: _Shape, patches: list, graded: bool, square: bool) -> tuple[np.ndarray, np.ndarray, int] | None:
    """(corners, cells, faces) with a belt of cells around every patch whose outline runs smoothly through all four corners: such
    a patch has no clear normal there; graded: the rows of the belt widen from the rim on; square: the corners
    of the rim slide along it first, see _square_on. None when there is no such patch."""
    g, drop, made = shape.g, np.zeros(len(shape.g.q), bool), 0
    points = g.v.copy()
    new, count, cells = [points], len(points), []
    for p, s in patches:
        if p.ring or min(p.rows, p.cols) < 8:
            continue
        c = np.asarray(s["poles"]).reshape(s["nv"], s["nu"], 3)
        at, wide = g.v[_points(g, p)], False
        for j, i in ((0, 0), (0, 1), (1, 0), (1, 1)):        # the four corners, each turned to the start of the patch
            wide |= _angle(at, j, i) > 120 and _angle(c, j, i) > FLAT_CORNER
        if not wide:
            continue
        ids, d = _points(g, p), 3
        m, n = p.cols, p.rows
        tu, tv = _params(shape, p)
        i, j = np.arange(m + 1), np.arange(n + 1)
        x, y = d + i * (m - 2 * d) / m, d + j * (n - 2 * d) / n
        inner = np.stack(np.meshgrid(x, y), -1)              # the middle block, in cells of the old grid
        ring_new = np.concatenate([inner[0, :-1], inner[:-1, -1], inner[-1, :0:-1], inner[:0:-1, 0]])
        grid = np.stack(np.meshgrid(i, j), -1).astype(float)
        ring_old = np.concatenate([grid[0, :-1], grid[:-1, -1], grid[-1, :0:-1], grid[:0:-1, 0]])
        rim = np.concatenate([ids[0, :-1], ids[:-1, -1], ids[-1, :0:-1], ids[:0:-1, 0]])

        def on(at: np.ndarray, s: dict = s, c: np.ndarray = c, i: np.ndarray = i, j: np.ndarray = j, tu: np.ndarray = tu,
               tv: np.ndarray = tv) -> np.ndarray:
            u, w = np.interp(at[:, 0], i, tu / tu[-1]), np.interp(at[:, 1], j, tv / tv[-1])
            bu, bv = skin.basis(np.asarray(s["ku"]), 4, u), skin.basis(np.asarray(s["kv"]), 4, w)
            return np.einsum("pj,jix,pi->px", bv, c, bu, optimize=True)

        t = np.arange(len(rim)) + (_square_on(g, points, ids, rim) if square else 0.0)
        ring_old = np.stack([np.interp(t % len(rim), np.arange(len(rim) + 1), np.append(x, x[0])) for x in ring_old.T], -1)
        fine = np.linspace(0, 1, 25)                         # steps of even length across the belt
        way = np.array([on(ring_old + (ring_new - ring_old) * x) for x in fine])
        run = np.concatenate([np.zeros((1, len(rim))), np.cumsum(np.linalg.norm(np.diff(way, axis=0), axis=2), 0)])
        share = [k / d for k in range(1, d)]
        if graded:                                           # rows that start as narrow as the one outside and widen
            wide_ = np.linalg.norm(points[_beyond(g, ids, rim)] - points[rim], axis=1)
            most = float(np.median(run[-1])) / max(float(np.median(wide_)), 1e-6)
            k = next((k for k in range(2, 12) if sum(1.7 ** i for i in range(1, k + 1)) > most), 12)
            row = np.cumsum(1.7 ** np.arange(k))
            share = (row[:-1] / row[-1]).tolist()
        part = np.array([[np.interp(k * run[-1, a], run[:, a], fine) for a in range(len(rim))] for k in share])
        belt = [ring_old + (ring_new - ring_old) * x[:, None] for x in part]
        at = np.concatenate([*belt, inner.reshape(-1, 2)])
        new.append(on(at))
        r = len(rim)
        mid = count + len(share) * r + np.arange((m + 1) * (n + 1)).reshape(n + 1, m + 1)
        rings = [rim, *(count + k * r + np.arange(r) for k in range(len(share))),
                 np.concatenate([mid[0, :-1], mid[:-1, -1], mid[-1, :0:-1], mid[:0:-1, 0]])]
        cells += [_cells(mid), _cells(np.stack([np.append(a, a[0]) for a in rings]))]
        count += len(at)
        drop[p.low // 4] = True
        made += 1
    if not made:
        return None
    return np.concatenate(new), np.concatenate([g.q[~drop], *cells]), made


# ---- looking at the result -------------------------------------------------------------------
def _checked(v: np.ndarray, f: np.ndarray, shape: _Shape, patches: list, notes: list[str], changed: np.ndarray) -> dict:
    """The numbers that tell how good the skin is, together with the surfaces."""
    g, surfaces = shape.g, [s for _, s in patches]
    where = {}
    for k, (p, _) in enumerate(patches):
        for name, h in (("bottom", p.low[0]), ("top", _nxt(_nxt(p.low[-1]))),
                        *(() if p.ring else (("right", _nxt(p.low[:, -1])), ("left", _prv(p.low[:, 0]))))):
            where.update({int(x): (k, name, i) for i, x in enumerate(h)})
    gap = kink = 0.0
    worst = None
    done = set()
    five = np.array([0.0, 0.25, 0.5, 0.75, 1.0])
    fine = {(k, name): _side(shape, patches[k], name, five) for k, name in {(k, name) for k, name, _ in where.values()}}
    for h, (k, name, i) in where.items():
        t = int(g.twin[h])
        if t < 0 or t in done:
            continue
        done.add(h)
        k2, name2, i2 = where[t]
        a, na = (x[_run(name, i)] for x in fine[k, name])
        b, nb = (x[_run(name2, i2)][::-1] for x in fine[k2, name2])
        gap = max(gap, float(np.linalg.norm(a - b, axis=1).max()))
        if not g.sharp[h]:
            e = float(np.degrees(np.arccos(np.clip((na * nb).sum(1).min(), -1, 1))))
            if e > kink:
                kink, worst = e, a[2]
    used = np.zeros(len(g.v), bool)
    used[g.q.ravel()] = True
    flats = _open_faces(shape, patches)
    off = _far(v[np.setdiff1d(f, changed)], g.v[used], surfaces, flats)
    middle = []
    for p, s in patches:
        tu, tv = (t / t[-1] for t in _params(shape, p))
        mu, mv = (tu[1:] + tu[:-1]) / 2, (tv[1:] + tv[:-1]) / 2
        x = skin.sampled(s, mu, mv)
        c = g.v[_points(g, p)]
        c0, c1, c2, c3 = c[:-1, :-1], c[:-1, 1:], c[1:, 1:], c[1:, :-1]
        n = np.cross(c2 - c0, c3 - c1)
        n /= np.maximum(np.linalg.norm(n, axis=2), 1e-300)[..., None]
        middle.append(np.abs(((x - (c0 + c1 + c2 + c3) / 4) * n).sum(2)).ravel())
    middle = np.concatenate(middle)
    folds = _folds(patches)
    if folds:
        notes.append(f"{len(folds)} patches fold over themselves, the first one near {folds[0]}")
    if worst is not None and kink > 2:
        notes.append(f"the largest angle between neighbours ({kink:.1f} deg) is near {[round(float(x), 1) for x in worst]}")
    volume = sum(skin._flux(s) for s in surfaces)
    for face in flats:
        volume += _flat_flux(face)
    return {"surfaces": surfaces, "flats": flats, "patches": len(surfaces), "poles": sum(s["nu"] * s["nv"] for s in surfaces),
            "off": off, "off_facets": float(middle.max()), "off_facets_median": float(np.median(middle)), "gap": gap, "kink": kink,
            "folds": folds, "volume": float(volume), "mesh_volume": _mesh_volume(v, f), "notes": notes}


def _folds(patches: list) -> list[list[float]]:
    """A point of every patch that folds over itself."""
    return [x for x in (skin.folds({"sides": [s]}) for _, s in patches) if x is not None]


def _run(name: str, i: int) -> slice:
    """The five points of side piece i, in the direction in which its cell runs round."""
    return slice(5 * i, 5 * i + 5) if name in ("bottom", "right") else slice(5 * i + 4, None if i == 0 else 5 * i - 1, -1)


def _side(shape: _Shape, patch: tuple, name: str, at: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(points, normals) along one side of a patch, at the same places in every cell."""
    p, s = patch
    tu, tv = (t / t[-1] for t in _params(shape, p))
    t = tu if name in ("bottom", "top") else tv
    r = (t[:-1, None] + np.diff(t)[:, None] * at).ravel()
    end = np.array([0.0 if name in ("bottom", "left") else 1.0])
    u, w = (r, end) if name in ("bottom", "top") else (end, r)
    x, du, dv = (skin.sampled(s, u, w, *d).reshape(-1, 3) for d in ((0, 0), (1, 0), (0, 1)))
    n = np.cross(du, dv)
    return x, n / np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]


def _far(points: np.ndarray, nodes: np.ndarray, surfaces: list[dict], flats: list[dict]) -> float:
    """The largest distance of the mesh corners from the skin. Corners that are nodes of the grid lie on it."""
    rest = points[~np.isin(_key(points), _key(nodes))]
    for face in flats:                                       # corners in an open flat face have no patch
        rim = np.concatenate([np.asarray(c["poles"]) for c in face["outline"]])
        level = np.abs((rest - rim[0]) @ np.asarray(face["plane"]["normal"])) < 0.02
        rest = rest[~(level & (rest > rim.min(0) - 0.1).all(1) & (rest < rim.max(0) + 0.1).all(1))]
    if not len(rest):
        return 0.0
    best = np.full(len(rest), np.inf)
    boxes = [(x.min(0), x.max(0)) for x in (np.asarray(s["poles"], float).reshape(-1, 3) for s in surfaces)]
    for sure in (False, True):                               # a quick look at the patches around, then a careful one
        for s, (low, high) in zip(surfaces, boxes):
            away = np.linalg.norm(np.maximum(np.maximum(low - rest, rest - high), 0), axis=1)
            k = np.flatnonzero((away < best) & ((away < 1) & (best > 1e-3) if not sure else best > 0.02))
            if len(k):
                best[k] = np.minimum(best[k], nurbs.project(s, rest[k], 0.02 if sure else np.inf)[2])
    return float(best.max())


def _open_faces(shape: _Shape, patches: list) -> list[dict]:
    """The flat faces that are left open, each with the border curves around it."""
    g, out = shape.g, []
    sides = {}
    for k, (p, s) in enumerate(patches):
        c = np.asarray(s["poles"]).reshape(s["nv"], s["nu"], 3)
        for name, h, poles, knots in (("bottom", p.low[0], c[0], s["ku"]), ("top", _nxt(_nxt(p.low[-1]))[::-1], c[-1][::-1], s["ku"]),
                                      ("right", _nxt(p.low[:, -1]), c[:, -1], s["kv"]),
                                      ("left", _prv(p.low[:, 0])[::-1], c[::-1, 0], s["kv"])):
            if not (p.ring and name in ("left", "right")) and g.twin[h[0]] < 0:
                k2 = knots if name in ("bottom", "right") else [1 - x for x in knots[::-1]]
                sides[int(h[-1])] = {"patch": k, "side": name, "order": 4, "knots": k2, "poles": poles.tolist()}, int(h[0])
    for loop in _loops(g):                                   # runs against the sides: the outline is counter-clockwise from outside
        curves = []
        for h in loop.tolist():
            if h in sides:
                c = sides[h][0]
                curves.append({**c, "knots": [1 - x for x in c["knots"][::-1]], "poles": c["poles"][::-1]})
        p = g.v[g.dst[loop]]
        out.append({"plane": {"point": p.mean(0).tolist(), "normal": skin.normal(p).tolist()}, "outline": curves})
    return out


def _flat_flux(face: dict) -> float:
    """The volume between a flat face and the origin."""
    n, some, area = np.asarray(face["plane"]["normal"]), np.asarray(face["outline"][0]["poles"][0]), 0.0
    for c in face["outline"]:
        k = np.asarray(c["knots"])
        t, w = skin._gauss(np.unique(k))
        poles = np.asarray(c["poles"])
        area += float((np.cross(skin.basis(k, 4, t) @ poles - some, skin.basis(k, 4, t, 1) @ poles) @ n * w).sum() / 2)
    return area * float(some @ n) / 3

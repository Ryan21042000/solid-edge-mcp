"""Polygon meshes from a Wavefront .obj file (numpy only): read with their four-sided cells, taken apart into pieces, halves and quarters
mirrored to whole pieces, ready for mesh_grid.skin_of.

The order of work:
1. read_obj(path), then placed(mesh, up, factor): z up, mm. guess_units() helps when nobody knows the unit.
2. pieces(mesh): one Piece per connected surface, each with a `state` in plain words.
3. mirror_planes(piece): is it half or a quarter of a piece? When `ambiguous` is set, ask; then mirrored(piece, planes).
4. coarse_or_dense(piece): a coarse cage is smoothed first (smoothed; always AFTER mirroring, an open border would stay a sharp edge).
5. placed([all pieces], origin="bottom_center") if wanted, AFTER mirroring: the move takes the mirror plane away from 0.
6. mesh_grid.skin_of(triangles(piece)) for every closed piece."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import chain
from pathlib import Path
from typing import Any

import numpy as np

from . import cage_math

MOST_MB = 200                  # a larger file is refused
MOST_FACES = 2_000_000
MOST_SMOOTHED = 100_000        # cells smoothed() may make
WELD = 1e-5                    # points on open edges about this close (part of the object's size) are one
FLAT = 2e-3                    # an open edge this near to a plane (part of the size) lies in it
SQUARE = 20.0                  # deg: a mirrored half crosses its plane at a right angle, give or take this
NEVER = 45.0                   # deg: further off, the plane is only where an opening lies
CAGE, DENSE = 1.5, 0.7         # % of the size smoothing would still move the surface: more = a cage, less = smoothed before
FEW = 150                      # faces: a mesh with fewer may be a cage in any case
MANY = 8                       # corners: a flat face with so many and sharp edges all round is no part of a cage
ROUND, BULGE = 0.6, 0.28       # a corner rounded by subdivision: reach (part of the size), depth (part of the reach; a fillet has 0.29)
UNITS = {"mm": 1.0, "cm": 10.0, "in": 25.4, "m": 1000.0}
AXES = "xyz"


@dataclass(frozen=True)
class Mesh:
    """Polygons as they stand in the file: face i has the corners corners[start[i]:start[i + 1]] (numbers of points)."""
    points: np.ndarray
    corners: np.ndarray
    start: np.ndarray
    owner: np.ndarray          # number of the object (or group) of every face
    names: list[str]
    by_object: bool            # the names are objects, which never share a surface; groups may be parts of one


@dataclass(frozen=True)
class Piece:
    """One connected surface, its faces turned to agree with each other (normals out when it is closed)."""
    name: str
    points: np.ndarray
    corners: np.ndarray
    start: np.ndarray
    open_edges: np.ndarray     # (n, 2) numbers of points, in the direction of the face beside them
    open_faces: np.ndarray     # that face
    rims: list[np.ndarray]     # the open edges in order: numbers of points, one array per opening
    flipped: int               # faces that faced the wrong way in the file; they are turned here
    crowded: int               # edges where more than two faces meet
    one_sided: bool            # no way to turn the faces so that all agree
    doubled: int = 0           # faces that were there twice; one of each is left out
    moved: float = 0.0         # how far mirrored() had to pull the rounded corner of a quarter onto the planes, at most
    state: str = field(default="", compare=False)

    @property
    def faces(self) -> int:
        return len(self.start) - 1

    @property
    def quads(self) -> int:
        return int((np.diff(self.start) == 4).sum())

    @property
    def closed(self) -> bool:
        return not len(self.open_edges) and not self.crowded and not self.one_sided

    @property
    def size(self) -> tuple[float, float, float]:
        """The sides of the box around it."""
        x, y, z = np.ptp(self.points, axis=0).tolist()
        return x, y, z

    @property
    def volume(self) -> float:
        """Only a true volume when the piece is closed."""
        return _volume(self.points, self.corners, self.start)

    def polygons(self) -> list[list[int]]:
        c, s = self.corners.tolist(), self.start.tolist()
        return [c[a:b] for a, b in zip(s, s[1:])]


# ---- the file ----------------------------------------------------------------------
def read_obj(path: str | Path) -> Mesh:
    """The points and faces of an .obj file, as they are there (its units, its up direction). Lines, curves, normals, texture places and
    materials are passed over. ValueError when it holds no faces or can't be understood."""
    path = Path(path)
    size = path.stat().st_size / 1e6
    if size > MOST_MB:
        raise ValueError(f"the file has {size:.0f} MB, more than {MOST_MB} MB: export only the pieces you need")
    points, faces, lines, owner, owner_g = [], [], [], [], []
    objects, groups = _Names(), _Names()
    in_object = in_group = 0
    with path.open(encoding="utf-8-sig", errors="replace") as f:
        numbered = enumerate(f, 1)
        for no, line in numbered:
            while line.endswith("\\\n"):                     # a long face that goes on in the next line
                line = line[:-2] + " " + next(numbered, (0, ""))[1]
            word = line.split(None, 1)
            if not word:
                continue
            kind = word[0]
            if kind == "v":
                points.append((word[1] if len(word) > 1 else "").split()[:3])
                if len(points[-1]) < 3:
                    raise ValueError(f"line {no}: a point needs three numbers")
            elif kind == "f":
                rest = word[1].split("#", 1)[0] if len(word) > 1 else ""
                try:
                    face = [int(x.split("/", 1)[0]) for x in rest.split()]
                except ValueError:
                    raise ValueError(f"line {no}: a face is a list of point numbers, not '{rest.strip()[:40]}'") from None
                if len(face) < 3:
                    raise ValueError(f"line {no}: a face needs three corners or more")
                if min(face) < 0:                            # counted back from the last point so far
                    face = [x if x >= 0 else max(len(points) + 1 + x, 0) for x in face]
                faces.append(face)
                lines.append(no)
                owner.append(in_object)
                owner_g.append(in_group)
            elif kind == "o":
                in_object = objects.number(word)
            elif kind == "g":
                in_group = groups.number(word)
    if not faces:
        raise ValueError("the file holds no faces: export the piece as a mesh, not as curves or NURBS surfaces")
    if len(faces) > MOST_FACES:
        raise ValueError(f"the file holds {len(faces):,} faces, more than {MOST_FACES:,}: export it with fewer subdivision steps")
    start = np.concatenate([[0], np.cumsum([len(x) for x in faces])])
    corners = np.fromiter(chain.from_iterable(faces), np.int64, start[-1]) - 1
    bad = np.flatnonzero((corners < 0) | (corners >= len(points)))
    if len(bad):
        k = int(np.searchsorted(start, bad[0], side="right")) - 1
        raise ValueError(f"line {lines[k]}: a face names a point that isn't there (the file has {len(points)} points)")
    v = _numbers(points)
    by_object = len(objects.names) > 1
    return Mesh(v, corners, start, np.array(owner if by_object else owner_g), (objects if by_object else groups).names, by_object)


class _Names:
    """Numbers for the names of objects or groups; 0 = the faces before the first name."""

    def __init__(self) -> None:
        self.names, self.at = [""], {"": 0}

    def number(self, word: list[str]) -> int:
        name = word[1].strip() if len(word) > 1 else ""
        if name not in self.at:
            self.at[name] = len(self.names)
            self.names.append(name)
        return self.at[name]


def _numbers(points: list[list[str]]) -> np.ndarray:
    try:
        v = np.array(list(map(float, chain.from_iterable(points)))).reshape(-1, 3)
    except ValueError as e:
        raise ValueError(f"a point of the file is no number: {e}") from None
    bad = np.flatnonzero(~np.isfinite(v).all(1))
    if len(bad):
        raise ValueError(f"point {bad[0] + 1} of the file is not finite: {' '.join(points[bad[0]])}")
    return v


# ---- polygons ----------------------------------------------------------------------
def _after(start: np.ndarray) -> np.ndarray:
    """For every corner the place of the next one of the same face."""
    out = np.arange(1, start[-1] + 1)
    out[start[1:] - 1] = start[:-1]
    return out


def _face_of(start: np.ndarray) -> np.ndarray:
    return np.repeat(np.arange(len(start) - 1), np.diff(start))


class _Edges:
    """The edges of polygons: every corner c starts the side a[c] -> b[c] of face[c]; times[c] = how many faces have that edge;
    one, two = the sides of all edges between exactly two faces; beside = pairs of faces that share an edge."""

    def __init__(self, corners: np.ndarray, start: np.ndarray) -> None:
        self.a, self.b, self.face = corners, corners[_after(start)], _face_of(start)
        key = np.minimum(self.a, self.b) * (int(corners.max()) + 1) + np.maximum(self.a, self.b)
        o = np.argsort(key, kind="stable")
        new = np.concatenate([[True], np.diff(key[o]) != 0])
        first, same = np.flatnonzero(new), np.flatnonzero(~new)
        n = np.diff(np.append(first, len(o)))
        self.times = np.empty(len(o), int)
        self.times[o] = np.repeat(n, n)
        self.crowded = int((n > 2).sum())
        self.one, self.two = o[first[n == 2]], o[first[n == 2] + 1]
        self.beside = self.face[o[same - 1]], self.face[o[same]]


def _groups(n: int, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """For each of n things the lowest number among all that hang together with it through the pairs (a, b)."""
    lab = np.arange(n)
    while True:
        x, y = lab[a], lab[b]
        if (x == y).all():
            return lab
        np.minimum.at(lab, np.maximum(x, y), np.minimum(x, y))
        while True:
            up = lab[lab]
            if (up == lab).all():
                break
            lab = up


def _cleaned(corners: np.ndarray, start: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(corners, start, which faces are left) without corners that are there twice in a row and faces that shrink to a line."""
    keep, face = corners != corners[_after(start)], _face_of(start)
    size = np.bincount(face[keep], minlength=len(start) - 1)
    ok = size > 2
    return corners[keep & ok[face]], np.concatenate([[0], np.cumsum(size[ok])]), ok


def _chosen(corners: np.ndarray, start: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(corners, start) of only these faces (their numbers), in this order."""
    size = np.diff(start)[faces]
    begin = np.concatenate([[0], np.cumsum(size)])
    return corners[np.repeat(start[faces] - begin[:-1], size) + np.arange(begin[-1])], begin


def _reversed(corners: np.ndarray, start: np.ndarray, which: np.ndarray) -> np.ndarray:
    """The corners with the faces where `which` is True running the other way round; the first corner stays the first."""
    f = _face_of(start)
    at = np.arange(len(corners))
    return corners[np.where(which[f], start[f] + (start[f] - at) % np.diff(start)[f], at)]


def _areas(points: np.ndarray, corners: np.ndarray, start: np.ndarray) -> np.ndarray:
    """The normal of every face, as long as its area."""
    first = points[corners[start[:-1]]][_face_of(start)]
    return np.add.reduceat(np.cross(points[corners] - first, points[corners[_after(start)]] - first), start[:-1]) / 2


def _unit(n: np.ndarray) -> np.ndarray:
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]


def _volume(points: np.ndarray, corners: np.ndarray, start: np.ndarray) -> float:
    p = points - points.mean(0)
    return float((p[corners[start[:-1]]] * _areas(p, corners, start)).sum() / 3)


# ---- pieces ------------------------------------------------------------------------
def pieces(mesh: Mesh, up: str = "z") -> list[Piece]:
    """Every connected surface of the mesh as a Piece, in the order of the file. Points of one object that lie on each other are one where
    the surface is open there (files often store the points of every seam twice); closed surfaces that only touch stay apart. Pieces of
    one name are numbered. up: only for the words of `state`; "z" after placed()."""
    corners, start, owner = mesh.corners, mesh.start, mesh.owner
    home = owner if mesh.by_object else np.zeros(len(owner), int)
    n = int(home.max()) + 1
    ids, corners = np.unique(corners * n + home[_face_of(start)], return_inverse=True)     # objects share no points
    points, of = mesh.points[ids // n], ids % n
    corners, start, ok = _cleaned(corners, start)
    owner = owner[ok]
    if len(owner):
        corners, start, ok = _cleaned(_stitched(points, of, corners, start), start)
        owner = owner[ok]
    if not len(owner):
        raise ValueError("no face of the mesh has an area")
    lab, again = _groups(len(owner), *_Edges(corners, start).beside), _again(corners, start)
    twice = np.bincount(lab[again], minlength=len(lab))
    faces = np.flatnonzero(~again)
    faces = faces[np.argsort(lab[faces], kind="stable")]
    parts = np.split(faces, np.flatnonzero(np.diff(lab[faces])) + 1)
    names = [mesh.names[int(np.bincount(owner[x]).argmax())] or "piece" for x in parts]
    many, had, out = Counter(names), Counter(), []
    for name, part in zip(names, parts):
        had[name] += 1
        out.append(_piece(f"{name} {had[name]}" if many[name] > 1 else name, points, *_chosen(corners, start, part), up,
                          int(twice[lab[part[0]]])))
    return out


def _stitched(points: np.ndarray, of: np.ndarray, corners: np.ndarray, start: np.ndarray) -> np.ndarray:
    """The corners where points on open edges that lie on each other, in the same object, are one."""
    e = _Edges(corners, start)
    rim = np.unique(np.concatenate([e.a[e.times == 1], e.b[e.times == 1]]))
    if not len(rim):
        return corners
    many = int(of.max()) + 1
    low, high = (np.full((many, 3), x) for x in (np.inf, -np.inf))
    np.minimum.at(low, of, points)
    np.maximum.at(high, of, points)
    size = np.maximum((high - low).max(1), 1e-12)[of[rim]]
    at = (points[rim] - low[of[rim]]) / (2 * WELD * size)[:, None]
    a, b = [], []
    for shift in np.ndindex(2, 2, 2):                        # points that are near enough share a box in one of the eight rasters
        k = np.floor(at + np.array(shift) / 2).astype(np.int64)
        k = np.unique((k[:, 0] * 200_003 + k[:, 1]) * 200_003 + k[:, 2], return_inverse=True)[1] * many + of[rim]
        o = np.argsort(k, kind="stable")
        same = np.flatnonzero(np.diff(k[o]) == 0)
        a.append(o[same])
        b.append(o[same + 1])
    new = np.arange(len(points))
    new[rim] = rim[_groups(len(rim), np.concatenate(a), np.concatenate(b))]
    return new[corners]


def _again(corners: np.ndarray, start: np.ndarray) -> np.ndarray:
    """True for every face whose corners another face before it has too."""
    size = np.diff(start)
    out = np.zeros(len(size), bool)
    for n in np.unique(size).tolist():
        which = np.flatnonzero(size == n)
        rows = np.sort(corners[start[which][:, None] + np.arange(n)], axis=1)
        o = np.lexsort(rows.T[::-1])
        out[which[o[1:][(rows[o[1:]] == rows[o[:-1]]).all(1)]]] = True
    return out


def _piece(name: str, points: np.ndarray, corners: np.ndarray, start: np.ndarray, up: str = "z", doubled: int = 0) -> Piece:
    """A Piece with everything that is told about it, from the faces of one connected surface."""
    used, corners = np.unique(corners, return_inverse=True)
    points = points[used]
    e = _Edges(corners, start)
    turn, one_sided = _turned(e, len(start) - 1)
    corners = _reversed(corners, start, turn)
    if not (e.times == 1).any() and _volume(points, corners, start) < 0:
        corners, turn = _reversed(corners, start, np.ones(len(turn), bool)), ~turn
    e = _Edges(corners, start)
    rim = np.flatnonzero(e.times == 1)
    edges = np.stack([e.a[rim], e.b[rim]], 1)
    p = Piece(name, points, corners, start, edges, e.face[rim], _loops(edges), int(turn.sum()), e.crowded, one_sided, doubled)
    return replace(p, state=_state(p, up))


def _turned(e: _Edges, n: int) -> tuple[np.ndarray, bool]:
    """(which of the n faces to turn so that neighbours agree, as few as possible; whether that can't be done)"""
    clash = e.a[e.one] == e.a[e.two]                         # both faces run along the edge the same way
    a, b = e.face[e.one], e.face[e.two]
    if not clash.any():
        return np.zeros(n, bool), False
    lab = _groups(n, a[~clash], b[~clash])                   # areas that agree within themselves
    near: dict[int, list[int]] = {}
    for x, y in np.unique(np.stack([lab[a[clash]], lab[b[clash]]], 1), axis=0).tolist():
        near.setdefault(x, []).append(y)
        near.setdefault(y, []).append(x)
    size, side, one_sided = np.bincount(lab, minlength=n).tolist(), {}, False
    for s in near:
        if s in side:
            continue
        side[s], todo, mine = False, [s], [s]
        while todo:
            x = todo.pop()
            for y in near[x]:
                if y not in side:
                    side[y] = not side[x]
                    todo.append(y)
                    mine.append(y)
                one_sided |= side[y] == side[x]
        if sum(size[x] if side[x] else -size[x] for x in mine) > 0:
            side.update({x: not side[x] for x in mine})
    turn = np.zeros(n, bool)
    turn[[x for x, t in side.items() if t]] = True
    return turn[lab], one_sided


def _loops(edges: np.ndarray) -> list[np.ndarray]:
    """The open edges one after the other, one array of points per opening, the longest first."""
    after: dict[int, list[int]] = {}
    for a, b in edges.tolist():
        after.setdefault(a, []).append(b)
    out = []
    for first in edges[:, 0].tolist():
        if not after[first]:
            continue
        run, place = [first], {first: 0}
        while after.get(run[-1]):
            x = after[run[-1]].pop()
            if x in place:                                   # round: where openings touch in a point each one is taken for itself
                k = place[x]
                out.append(np.array(run[k:]))
                for y in run[k + 1:]:
                    del place[y]
                del run[k + 1:]
            else:
                place[x] = len(run)
                run.append(x)
        if len(run) > 1:                                     # not round: only where the faces are not clean
            out.append(np.array(run))
    return sorted(out, key=len, reverse=True)


def _state(p: Piece, up: str) -> str:
    """What a designer has to know about the piece."""
    if len(p.open_edges):
        text = mirror_planes(p, up)["why"]
    elif p.closed:
        text = "closed: a whole piece"
    else:
        text = "no open edges, but not a clean body"
    if p.crowded:
        text += f"; not clean: more than two faces meet at {p.crowded} edges (inner walls, or bodies grown together)"
    if p.one_sided:
        text += "; the surface has no inside and outside (it is twisted like a band)"
    if p.flipped:
        text += f"; {p.flipped} of {p.faces} faces faced the wrong way and are turned"
    if p.doubled:
        text += f"; {p.doubled} faces were there twice"
    if p.moved:
        text += f"; the rounded corner of the quarter was pulled straight, by up to {p.moved:.3g}: look at the middle"
    return text


# ---- halves and quarters -----------------------------------------------------------
def _near_plane(p: Piece) -> float:
    """How far a point may lie from a plane and still belong to it."""
    a = p.points[p.corners]
    step = float(np.median(np.linalg.norm(a[_after(p.start)] - a, axis=1)))
    return min(FLAT * max(p.size), 0.2 * step)


def mirror_planes(piece: Piece, up: str = "z") -> dict:
    """Is the piece a half or a quarter whose other part was never exported? {"planes": [{"axis", "at", "sure", "angle" (deg between the
    surface there and a square crossing), "share" (of the open edges), "why"}], "kind": "half", "quarter", "eighth" (what it is if all
    these planes are mirror planes) or None, "ambiguous": True = don't mirror without asking, "rounded": how far mirrored() would have to
    move the points of a corner that the subdivision rounded (0 = none), "why": one sentence}. A plane is sure when it stands upright
    at 0, the surface crosses it squarely, the opposite side is closed, and the openings that touch it lie in such planes altogether."""
    p, e = piece.points, piece.open_edges
    if not len(e):
        return {"planes": [], "kind": None, "ambiguous": False, "rounded": 0.0, "why": "no open edges"}
    length = np.linalg.norm(p[e[:, 1]] - p[e[:, 0]], axis=1)
    at = {k: i for i, loop in enumerate(piece.rims) for k in zip(loop.tolist(), np.roll(loop, -1).tolist())}
    rim = np.array([at[tuple(x)] for x in e.tolist()])       # the opening of every open edge
    found = _planes(piece, length, rim)
    left = np.ones(len(e), bool)                             # open edges in none of these planes
    for x in found:
        left &= ~x["edges"]
    corner = _rounded(piece, [(x["k"], x["at"]) for x in found])
    out = []
    for x in found:
        axis, mid = AXES[x["k"]], x["at"]
        doubt = []
        if axis == up:
            doubt.append(("open underneath" if x["low"] else "open at the top") + ", or half a piece")
        if mid != 0:
            doubt.append("the plane is not at 0, where a mirror plane usually is")
        if x["angle"] > SQUARE:
            doubt.append(f"the surface meets it {x['angle']:.0f} deg off square, mirroring would leave a ridge")
        if any(y["k"] == x["k"] and y is not x for y in found):
            doubt.append("the opposite side is open too")
        if np.isin(rim[left], rim[x["edges"]]).any():
            doubt.append("the opening leaves this plane near the corner" if corner else "the opening goes on outside this plane")
        out.append({"axis": axis, "at": mid, "sure": not doubt, "angle": round(x["angle"], 1),
                    "share": round(float(length[x["edges"]].sum() / length.sum()), 3),
                    "why": "; ".join(doubt) or "upright at 0 and crossed squarely"})
    touched = {i for x in found for i in rim[x["edges"]].tolist()}
    whole = out and len({x["axis"] for x in out}) == len(out) and (corner or not touched & set(rim[left].tolist()))
    kind = ("half", "quarter", "eighth")[len(out) - 1] if whole else None
    unsure, many = any(not x["sure"] for x in out), len(piece.rims)
    text = f"open: {many} opening{'s' if many > 1 else ''}"
    if not out:
        why = text + ", not in a mirror plane"
    elif corner and kind and up not in {x["axis"] for x in out}:
        why = (f"{text}; a {kind} whose corner was rounded by the subdivision: export it with the mirror on or without the subdivision "
               f"(mirrored here as it is, points near the middle would move by up to {corner[2]:.3g})")
    elif unsure:
        why = text + "; " + "; ".join(f"in {x['axis']} = {x['at']:g}: {x['why']}" for x in out)
    else:
        why = f"{kind} of a piece: mirror it at " + " and ".join(f"{x['axis']} = {x['at']:g}" for x in out)
        why += f"; {many - len(touched)} other openings stay" if many > len(touched) else ""
    return {"planes": out, "kind": kind, "ambiguous": unsure, "rounded": corner[2] if corner else 0.0, "why": why}


def _rounded(piece: Piece, planes: list[tuple[int, float]]) -> tuple[np.ndarray, np.ndarray, float] | None:
    """Subdivision rounds the corner that the open edge of a quarter has where two mirror planes (axis, place) cross. (the points of that
    edge which lie in none of the planes, their places when the corner is pulled straight again, how far the farthest one moves), or
    None when there are no such points or the edge leaves the planes in another way."""
    p, tol, ids, new = piece.points, _near_plane(piece), [], []
    if len({k for k, _ in planes}) < max(len(planes), 2):
        return None
    axes, at = [k for k, _ in planes], np.array([x for _, x in planes])
    away = np.abs(p[:, axes] - at)
    room = ROUND * float(np.ptp(p, axis=0)[axes].min())
    for loop in piece.rims:
        near = away[loop] <= tol
        inside = (near & np.roll(near, -1, 0)).any(1)        # the open edge from this point to the next lies in a plane
        if inside.all() or not inside.any():
            continue
        first = int(np.flatnonzero(inside)[0])
        loop, inside = np.roll(loop, -first), np.roll(inside, -first)
        begin = np.flatnonzero(inside & ~np.roll(inside, -1)) + 1
        end = np.flatnonzero(~inside & np.roll(inside, -1)) + 1
        for a, b in zip(begin.tolist(), end.tolist()):       # points a and b are the last ones in a plane, on either side
            run = np.append(loop, loop[0])[a:b + 1]
            i, j = int(away[run[0]].argmin()), int(away[run[-1]].argmin())
            d = away[run][:, [i, j]]
            if i == j or len(run) < 3 or d.max() > room or d.min(1).max() > BULGE * d.max():
                return None
            mid = 1 + int(np.abs(d[1:-1, 0] - d[1:-1, 1]).argmin())
            place = p[run].copy()
            place[:mid + 1, axes[i]], place[mid:, axes[j]] = at[i], at[j]
            ids.append(run)
            new.append(place)
    if not ids:
        return None
    where, to = np.concatenate(ids), np.concatenate(new)
    return where, to, float(np.linalg.norm(to - p[where], axis=1).max())


def _planes(piece: Piece, length: np.ndarray, rim: np.ndarray) -> list[dict]:
    """The sides of the box around the piece in which its open edges lie, the one with the longest edges first; an edge in two of them
    counts for the first. {"k" (axis), "low" (lower side), "at", "angle", "edges" (which open edges)}"""
    p, e = piece.points, piece.open_edges
    tol, low, high = _near_plane(piece), p.min(0), p.max(0)
    normal = _unit(_areas(p, piece.corners, piece.start))[piece.open_faces]
    flat = {(k, end is low): (np.abs(p[e][:, :, k] - end[k]) <= tol).all(1) for k in range(3) for end in (low, high)}
    free, out = np.ones(len(e), bool), []
    while flat:
        best = max(flat, key=lambda x: length[flat[x] & free].sum())
        inside = flat.pop(best)
        mine = inside & free
        if not mine.any():
            break
        round_ = any(inside[rim == i].all() for i in np.unique(rim[mine]))
        if not round_ and length[mine].sum() < 0.1 * length.sum():       # a few edges that happen to touch the box
            continue
        angle = np.degrees(np.arcsin(np.clip(np.abs(normal[mine, best[0]]), 0, 1)))
        o = np.argsort(angle)
        half = np.searchsorted(np.cumsum(length[mine][o]), length[mine].sum() / 2)
        middle = float(angle[o][min(half, len(o) - 1)])
        if middle > NEVER:                                   # the surface runs along the plane there: a hole in it, no cut
            continue
        free &= ~inside
        mid = float(np.median(p[e[mine], best[0]]))
        out.append({"k": best[0], "low": best[1], "at": 0.0 if abs(mid) <= tol else mid, "angle": middle, "edges": mine})
    return out


def mirrored(piece: Piece, planes: list[dict], up: str = "z") -> Piece:
    """The piece with its mirror image at every plane ({"axis", "at"}, as mirror_planes gives them). The points of the seam lie exactly in
    the plane and belong to both sides; walls that lie in the plane go. The corner of a quarter that the subdivision rounded is pulled
    straight first; `moved` and `state` tell how far."""
    where = [(AXES.index(x["axis"]), float(x["at"])) for x in planes]
    corner, out = _rounded(piece, where), piece
    if corner:
        points = piece.points.copy()
        points[corner[0]] = corner[1]
        out = replace(piece, points=points)
    for k, at in where:
        out = _with_image(out, k, at, up)
    if corner:
        out = replace(out, moved=corner[2])
        out = replace(out, state=_state(out, up))
    return out


def _with_image(p: Piece, k: int, at: float, up: str) -> Piece:
    tol, place = _near_plane(p), f"{AXES[k]} = {at:g}"
    d = p.points[:, k] - at
    if d.min() < -tol and d.max() > tol:
        raise ValueError(f"{p.name} lies on both sides of {place}: it can't be half a piece there")
    near = np.abs(d) <= tol
    wall = np.logical_and.reduceat(near[p.corners], p.start[:-1])
    if wall.all():
        raise ValueError(f"{p.name} lies flat in the plane {place}")
    seam = np.zeros(len(d), bool)
    seam[p.open_edges[near[p.open_edges].all(1)]] = True
    seam[p.corners[wall[_face_of(p.start)]]] = True
    if not seam.any():
        raise ValueError(f"{p.name} has no open edge in the plane {place}")
    a = p.points.copy()
    a[seam, k] = at
    b = a.copy()
    b[:, k] = 2 * at - b[:, k]
    corners, start = _chosen(p.corners, p.start, np.flatnonzero(~wall))
    other = np.where(seam, np.arange(len(d)), np.arange(len(d)) + len(d))[_reversed(corners, start, np.ones(len(start) - 1, bool))]
    return _piece(p.name, np.concatenate([a, b]), np.concatenate([corners, other]), np.concatenate([start, start[1:] + start[-1]]), up)


# ---- place and size ----------------------------------------------------------------
def placed(thing: Any, up: str = "z", factor: float = 1.0, origin: str = "keep") -> Any:
    """A Mesh, a Piece or a list of pieces (moved together) with z up and in mm. up: the axis that points up now; factor: mm per unit,
    see UNITS; origin "bottom_center": the middle of the box at x = y = 0, its bottom at z = 0. Halves: mirror them first."""
    if up not in ("y", "z"):
        raise ValueError("up is 'y' or 'z'")
    if not (math.isfinite(factor) and factor > 0):
        raise ValueError("factor is the length of one unit in mm, more than 0")
    if origin not in ("keep", "bottom_center"):
        raise ValueError("origin is 'keep' or 'bottom_center'")
    many = thing if isinstance(thing, list) else [thing]
    new = [(x.points if up == "z" else x.points[:, [0, 2, 1]] * [1.0, -1.0, 1.0]) * factor for x in many]
    if origin == "bottom_center" and new:
        used = np.concatenate([p[x.corners] for p, x in zip(new, many)])
        low, high = used.min(0), used.max(0)
        new = [p - [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]] for p in new]
    out = [replace(x, points=p + 0.0) for x, p in zip(many, new)]
    out = [replace(x, moved=x.moved * factor) if isinstance(x, Piece) else x for x in out]
    out = [replace(x, state=_state(x, "z")) if isinstance(x, Piece) else x for x in out]
    return out if isinstance(thing, list) else out[0]


def guess_units(size: Any) -> list[dict]:
    """In which units a box of this size (three sides, or the longest) would be a piece of furniture or a part of one, the likeliest
    first: [{"unit", "factor" (mm per unit), "longest_mm"}]. A hint only: several often fit, and small parts fit none."""
    longest = float(np.max(size))
    fits = [(abs(math.log(longest * f / 700)), u, f) for u, f in UNITS.items() if 150 <= longest * f <= 3000]
    return [{"unit": u, "factor": f, "longest_mm": round(longest * f, 1)} for _, u, f in sorted(fits)]


# ---- triangles ---------------------------------------------------------------------
def triangles(piece: Piece) -> np.ndarray:
    """The faces as triangles (n, 3, 3), for skin_of only when the piece is closed: it takes an opening for damage. Four-sided faces are cut
    over the shorter diagonal (the first corner's when both are the same), unless that one runs outside the cell; those with more
    corners by cutting off one ear after the other."""
    p, size, first = piece.points, np.diff(piece.start), piece.start[:-1]
    three = piece.corners[first[size == 3][:, None] + np.arange(3)]
    q = piece.corners[first[size == 4][:, None] + np.arange(4)]
    a, b, c, d = (p[q[:, k]] for k in range(4))
    one, two = np.linalg.norm(c - a, axis=1), np.linalg.norm(d - b, axis=1)
    ok1 = (np.cross(b - a, c - a) * np.cross(c - a, d - a)).sum(1) > 0
    ok2 = (np.cross(c - b, d - b) * np.cross(d - b, a - b)).sum(1) > 0
    q = np.where(((ok1 | ~ok2) & ((one <= two * (1 + 1e-6)) | ~ok2))[:, None], q, np.roll(q, -1, 1))
    more = [piece.corners[s:s + n] for s, n in zip(first[size > 4].tolist(), size[size > 4].tolist())]
    return p[np.concatenate([three, q[:, [0, 1, 2]], q[:, [0, 2, 3]], *(x[_ears(p[x])] for x in more)])]


def cells(piece: Piece) -> np.ndarray | None:
    """The four-sided faces (n, 4, 3) when the piece has no others, else None."""
    return piece.points[piece.corners.reshape(-1, 4)] if piece.quads == piece.faces else None


def _ears(p: np.ndarray) -> np.ndarray:
    """A polygon (its corners in order) as triangles: always the ear with the shortest cut that lies inside."""
    n = np.cross(p - p[0], np.roll(p, -1, 0) - p[0]).sum(0)
    n = n / max(float(np.linalg.norm(n)), 1e-300)
    left, out, least = np.arange(len(p)), [], 1e-9 * float(np.ptp(p, axis=0).max()) ** 2
    while len(left) > 3:
        b = p[left]
        a, c = np.roll(b, 1, 0), np.roll(b, -1, 0)
        good = np.cross(b - a, c - a) @ n > least
        if not good.all():                                   # corners in a dent or on a straight side: none may lie inside an ear
            within = np.ones((len(left), len(left)), bool)
            for x, y in ((a, b), (b, c), (c, a)):
                within &= np.cross((y - x)[:, None], b[None] - x[:, None]) @ n > -least
            i = np.arange(len(left))
            for k in (-1, 0, 1):
                within[i, (i + k) % len(left)] = False
            good &= ~within.any(1)
        cut = np.linalg.norm(c - a, axis=1)
        k = int(np.where(good, cut, cut + 1e6 * cut.max()).argmin())
        out.append([left[k - 1], left[k], left[(k + 1) % len(left)]])
        left = np.delete(left, k)
    return np.array([*out, left])


# ---- coarse cages ------------------------------------------------------------------
def coarse_or_dense(piece: Piece) -> dict:
    """Is the mesh a coarse cage that still has to be smoothed, or was it smoothed before the export? {"kind": "cage", "dense" or "sharp" (a
    sawn or turned part: flat faces with many corners and sharp edges all round; smoothing would ruin it, so never sure), "sure",
    "faces", "bend" (deg, typical angle between neighbours where the surface is not flat), "shift_pct" (how far smoothing would still move
    the surface in or out at its tightest tenth, in % of the size), "why"}."""
    n = _unit(_areas(piece.points, piece.corners, piece.start))
    e = _Edges(piece.corners, piece.start)
    bend = np.degrees(np.arccos(np.clip((n[e.face[e.one]] * n[e.face[e.two]]).sum(1), -1, 1)))
    bent = bend[bend > 0.5]
    typical = float(np.median(bent)) if len(bent) else 0.0
    shift = 100 * float(np.quantile(_shift(piece, e, n), 0.9)) / max(piece.size)
    cage = shift > (CAGE + DENSE) / 2
    many = _many_sided(piece, e, bend) if cage else 0
    sure, why = True, (f"{piece.faces} faces, neighbours bend by {typical:.0f} deg, smoothing would still move the surface "
                       f"by {shift:.2g} % of the size")
    if many:
        sure, why = False, why + f"; but a flat face with {many} corners has sharp edges all round: a turned or sawn part, no cage"
    elif cage and len(bent) and (np.abs(bent - 90) < 2).all():
        sure, why = False, why + "; all faces are flat and stand square to each other: it may be a plain block with sharp edges"
    elif DENSE < shift < CAGE:
        sure, why = False, why + "; that is in between: look at it before you decide"
    elif not cage and piece.faces < FEW:
        sure, why = False, why + "; but it has so few faces that it may be a cage of a nearly flat shape"
    return {"kind": "sharp" if many else "cage" if cage else "dense", "sure": sure, "faces": piece.faces, "bend": round(typical, 1),
            "shift_pct": round(shift, 2), "why": why}


def _many_sided(piece: Piece, e: _Edges, bend: np.ndarray) -> int:
    """The most corners a flat face with sharp edges all round has, 0 when none has MANY. It may be one polygon or cut into triangles or
    cells, but without a grid of points inside, as a cage has it."""
    lab = _groups(piece.faces, e.face[e.one[bend < 0.5]], e.face[e.two[bend < 0.5]])
    out, sharp = 0, np.zeros(len(e.a), bool)
    sharp[e.one[bend > 30]] = sharp[e.two[bend > 30]] = True
    other = np.arange(piece.faces)[lab[e.face]]              # the flat face of every side, and that of its neighbour
    beyond = np.full(len(e.a), -1)
    beyond[e.one], beyond[e.two] = other[e.two], other[e.one]
    for k in np.unique(lab).tolist():
        mine = other == k
        rim = mine & (beyond != k)
        border = np.unique(e.a[rim])
        if len(border) < MANY or not sharp[rim].all() or len(np.setdiff1d(e.a[mine], border)) > 1:
            continue
        corners = 0
        for loop in _loops(np.stack([e.a[rim], e.b[rim]], 1)):
            step = _unit(np.roll(piece.points[loop], -1, 0) - piece.points[loop])
            corners += int(((step * np.roll(step, 1, 0)).sum(1) < math.cos(math.radians(3))).sum())
        out = max(out, corners if corners >= MANY else 0)
    return out


def _shift(piece: Piece, e: _Edges, normal: np.ndarray) -> np.ndarray:
    """How far every point with faces all around would go in or out to its place on the smooth (Catmull-Clark) surface."""
    p, n = piece.points, len(piece.points)
    middle = np.add.reduceat(p[piece.corners], piece.start[:-1]) / np.diff(piece.start)[:, None]
    face, edge, out, count = np.zeros_like(p), np.zeros_like(p), np.zeros_like(p), np.bincount(piece.corners, minlength=n)
    np.add.at(face, e.a, middle[e.face])
    np.add.at(edge, e.a, p[e.b])
    np.add.at(edge, e.b, p[e.a])                             # every neighbour comes twice, once from either side
    np.add.at(out, e.a, normal[e.face])
    inside = np.ones(n, bool)
    inside[piece.open_edges] = False
    if not inside.any():
        return np.zeros(1)
    k = count[inside, None]
    goal = (4 * face[inside] / k + edge[inside] / k + (k - 1) * p[inside]) / (k + 5)
    return np.abs(((goal - p[inside]) * _unit(out[inside])).sum(1))


def smoothed(piece: Piece, steps: int = 3, up: str = "z") -> Piece:
    """The smooth surface of a cage as a dense mesh: every point lies on the Catmull-Clark limit surface, each step cuts a cell in four.
    Open borders stay: mirror a half before you smooth it."""
    if not 1 <= steps <= 6:
        raise ValueError("steps is 1 to 6")
    count = len(piece.corners) * 4 ** (steps - 1)
    if count > MOST_SMOOTHED:
        raise ValueError(f"{steps} steps would make {count:,} cells, more than {MOST_SMOOTHED:,}: take fewer steps")
    faces = piece.polygons()
    cage_math.check(len(piece.points), faces)
    p, q = cage_math.surface(piece.points, faces, (), steps)
    return _piece(piece.name, p, np.array(q, int).ravel(), np.arange(len(q) + 1) * 4, up)


def coarser(piece: Piece) -> Piece | None:
    """The mesh one smoothing step earlier, its points left where they are: a subdivision step puts a new point into every face and on every edge, so
    every other grid line can go. None when the mesh is open, has other than four-sided faces or was not made by such a step."""
    if not piece.closed or piece.faces % 4 or piece.quads != piece.faces:
        return None
    q, n = piece.corners.reshape(-1, 4), len(piece.points)
    cells = np.bincount(q.ravel(), minlength=n)
    order = np.argsort(q.ravel(), kind="stable")             # the cells around every point: order[first[p]:first[p + 1]] // 4
    first = np.concatenate([[0], np.cumsum(cells)])
    kind = np.zeros(n, np.int8)                              # 1 = an old corner, 2 = the middle of an old face
    new = np.flatnonzero((cells != 4) & (cells > 0))         # points where other than four cells meet are old corners
    if not len(new):
        new = q[0, :1]                                       # a ring has no such point: any corner will do
    kind[new] = 1
    while len(new):
        ends = np.cumsum(cells[new])                         # the cells around all of them, one after the other
        at = order[np.arange(ends[-1]) + np.repeat(first[new] - ends + cells[new], cells[new])]
        far = q[at // 4, (at % 4 + 2) % 4]
        want = 3 - kind[q[at // 4, at % 4]]
        new = np.unique(far[kind[far] == 0])
        kind[far] = np.where(kind[far] == 0, want, kind[far])
        if (kind[far] != want).any():                        # old and new at once: these lines were not made by halving
            return None
    k = kind[q]
    if ((k == 1).sum(1) != 1).any() or ((k == 2).sum(1) != 1).any() or (cells[kind == 2] != 4).any() or (cells[(kind == 0) & (cells > 0)] != 4).any():
        return None
    turn = (k == 1).argmax(1)
    q = q[np.arange(len(q))[:, None], (turn[:, None] + np.arange(4)) % 4]     # old corner, edge, middle, edge
    by_out, by_in = np.lexsort((q[:, 1], q[:, 2])), np.lexsort((q[:, 3], q[:, 2]))
    if (q[by_out][:, [1, 2]] != q[by_in][:, [3, 2]]).any():
        return None
    after = np.empty(len(q), int)
    after[by_out] = by_in                                    # the next cell round the same middle
    start = by_out[::4]
    ring = [start]
    for _ in range(3):
        ring.append(after[ring[-1]])
    used, corners = np.unique(np.stack([q[r, 0] for r in ring], 1), return_inverse=True)
    corners = corners.ravel()
    return replace(piece, points=piece.points[used], corners=corners, start=np.arange(len(corners) // 4 + 1) * 4)

"""Subdivision (cage) modeling - generic operations (verified API: dev/docs/gotchas.md G31).

A subdivision feature = a coarse CAGE (control polyhedron, planar faces) + the smooth Catmull-Clark body computed
from it. Workflow: start a smooth cube cage -> cut edge LOOPS (exact positions) -> move cage faces / edges (TIP =
plain move, LIFT = extrude with new side faces) -> optional creases -> finish = turn the smooth body into a NAMED
design body (the cage stays as a hidden construction).

Rules learned (G31, G100): cut LOOPS around the whole body, never a single face (n-gons on the neighbours); points, edges and
faces are taken from the CAGE BODIES (ten times faster than from the feature) and fetched again after every operation (the cage
is rebuilt); live rules (Design Intent) off before cage moves; several loop positions in ONE split can fail -> cut one
position at a time when more than two. A move costs 0.65 s however many points it takes; everything else 0.05 - 0.2 s.
All lengths here are METERS (the tools convert from mm / in).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from . import cage_math, part
from ..core.util import safe

TIP, LIFT = 1, 2              # SyncLinearMove MoveConnectedFaceType
EPS = 1e-6
TOL = 1e-5                    # 0.01 mm: "on" a plane / bound


# ---------- small vector helpers ----------
def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def unit(v) -> list[float]:
    n = math.sqrt(_dot(v, v))
    if n < 1e-12:
        raise ValueError("direction vector is zero")
    return [x / n for x in v]


AXES = {"x": [1.0, 0.0, 0.0], "y": [0.0, 1.0, 0.0], "z": [0.0, 0.0, 1.0],
        "-x": [-1.0, 0.0, 0.0], "-y": [0.0, -1.0, 0.0], "-z": [0.0, 0.0, -1.0]}


def direction(d: Any) -> list[float]:
    """'x' / '-z' / [dx, dy, dz] -> unit vector."""
    if isinstance(d, str):
        key = d.strip().lower().lstrip("+")
        if key not in AXES:
            raise ValueError(f"direction must be x, y, z, -x, -y, -z or [dx, dy, dz], got {d!r}")
        return list(AXES[key])
    if isinstance(d, (list, tuple)) and len(d) == 3:
        return unit([float(x) for x in d])
    raise ValueError(f"direction must be x, y, z, -x, -y, -z or [dx, dy, dz], got {d!r}")


def square(u: Any, v: Any) -> tuple[list[float], list[float], list[float]]:
    """(u, v, w), square to each other. Directions given with a few digits are never exactly square: v gives way, by 1 degree at most."""
    u, v = unit(u), unit(v)
    k = _dot(u, v)
    if abs(k) > .0175:
        raise ValueError(f"u_dir and v_dir must be perpendicular; the angle between them is {math.degrees(math.acos(k)):.1f} degrees")
    v = unit([b - k * a for a, b in zip(u, v)])
    return u, v, _cross(u, v)


def mm(v) -> list[float]:
    return [round(x * 1000, 2) for x in v]


# ---------- cage access ----------
def rng(o: Any) -> tuple[list[float], list[float]]:
    r = o.GetRange([0.0] * 3, [0.0] * 3)
    return list(r[0]), list(r[1])


def ends(e: Any) -> tuple[list[float], list[float]]:
    """True end points of a (straight) cage edge (m). GetRange is loose; end points are exact."""
    s, t = e.GetEndPoints([0.0] * 3, [0.0] * 3)[:2]
    return list(s), list(t)


def mid(e: Any) -> list[float]:
    return [(x + y) / 2 for x, y in zip(*ends(e))]


def _all(feat: Any, kind: str) -> list:
    """Every point / edge / face of the feature's cages (a feature can hold several)."""
    out = []
    for c in feat.GetSubdivisionBodies()[1]:
        col = c.Vertices if kind == "points" else c.Edges(1) if kind == "edges" else c.Faces(1)
        out += [col.Item(i) for i in range(1, col.Count + 1)]
    return out


def cage_points(feat: Any) -> list:
    return _all(feat, "points")


def cage_point(feat: Any, i: int) -> Any:
    """Point i of cage_points(feat), without fetching the others."""
    for c in feat.GetSubdivisionBodies()[1]:
        col = c.Vertices
        if i < col.Count:
            return col.Item(i + 1)
        i -= col.Count
    raise IndexError(i)


def cage_faces(feat: Any) -> list:
    return _all(feat, "faces")


def cage_edges(feat: Any) -> list:
    return _all(feat, "edges")


def where(v: Any) -> list[float]:
    return list(v.GetPointData([0.0] * 3))


SHARP_STEPS = {0: cage_math.ALWAYS, 1: 2, 2: 1, 3: 0}     # Solid Edge's edge value -> subdivision steps the edge stays sharp (G100)


@dataclass
class Cage:
    """A cage in numbers (mm): points, faces as lists of point numbers, how sharp the edges are."""
    points: np.ndarray
    faces: list[list[int]]
    creases: dict[tuple[int, int], int]

    def surface(self) -> np.ndarray:
        """Where the smooth body lies at each cage point."""
        return cage_math.limit_matrix(len(self.points), self.faces, self.creases) @ self.points

    def smooth_box(self, unit_mm: float = 1.0) -> list[list[float]]:
        """The box of the smooth body, the swelling between the points included (to about 1 % of a cage face)."""
        p, _ = cage_math.surface(self.points, self.faces, self.creases)
        return [[round(float(x) / unit_mm, 3) for x in q] for q in (p.min(0), p.max(0))]


def _spot(p: Any) -> tuple[int, int, int]:
    return tuple(int(round(x * 1e6)) for x in p)


def _loop(pairs: list[tuple[int, int]]) -> list[int]:
    """Edges of one face, in any order -> its corners in order."""
    out, rest = list(pairs[0]), list(pairs[1:])
    while rest:
        k = next((k for k, e in enumerate(rest) if out[-1] in e), None)
        if k is None:
            raise RuntimeError("a cage face has more than one outline")
        a, b = rest.pop(k)
        out.append(b if a == out[-1] else a)
    return out[:-1]


def read(feat: Any) -> Cage:
    pts = [where(v) for v in cage_points(feat)]
    no = {}
    for i, p in enumerate(pts):
        no.setdefault(_spot(p), i)
    if len(no) != len(pts):
        raise ValueError("two cage points lie on the same spot: move them apart first (subd_move)")

    def pair(e: Any) -> tuple[int, int]:
        a, b = ends(e)
        return no[_spot(a)], no[_spot(b)]
    faces = []
    for f in cage_faces(feat):
        fe = f.Edges
        faces.append(_loop([pair(fe.Item(i)) for i in range(1, fe.Count + 1)]))
    creases = {}
    for e in cage_edges(feat):
        v = feat.GetBlendValue(e)
        steps = SHARP_STEPS.get(int(round(v[-1] if isinstance(v, tuple) else v)), 0)
        if steps:
            creases[cage_math.key(*pair(e))] = steps
    return Cage(np.array(pts) * 1000, faces, creases)


def face_points(face: Any) -> list[list[float]]:
    fe = face.Edges
    return [p for e in (fe.Item(i) for i in range(1, fe.Count + 1)) for p in ends(e)]


def features(doc: Any) -> list:
    sf = doc.Constructions.SubdivisionFeatures
    return [sf.Item(i) for i in range(1, sf.Count + 1)]


def find_feature(doc: Any, name: str | None) -> Any:
    feats = features(doc)
    if not feats:
        raise ValueError("This part has no subdivision feature. Start one with subd_start.")
    if not name:
        return feats[-1]
    for f in feats:
        if (safe(lambda f=f: f.Name) or "").lower() == name.strip().lower():
            return f
    raise ValueError(f"No subdivision feature named {name!r}. Have: {[safe(lambda f=f: f.Name) for f in feats]}")


def stats(feat: Any) -> dict:
    _, cages, subds = feat.GetSubdivisionBodies()
    lo, hi = rng(cages[0])
    for c in cages[1:]:
        a, b = rng(c)
        lo, hi = [min(x) for x in zip(lo, a)], [max(x) for x in zip(hi, b)]
    out = {"feature": feat.Name, "cage_faces": sum(c.Faces(1).Count for c in cages), "cage_box_mm": [mm(lo), mm(hi)]}
    if len(cages) > 1:
        out["cages"] = len(cages)
    v = safe(lambda: subds[0].Volume)
    if v is not None:
        out["volume_mm3"] = round(v * 1e9, 1)
    return out


# ---------- selection by region ----------
def _inside(p: list[float], region: dict) -> bool:
    """region = {"x": [lo, hi], "y": [...], "z": [...]} in m (None = open bound); missing axis = any."""
    for k, i in (("x", 0), ("y", 1), ("z", 2)):
        b = region.get(k)
        if b is None:
            continue
        lo, hi = b
        if lo is not None and p[i] < lo - TOL:
            return False
        if hi is not None and p[i] > hi + TOL:
            return False
    return True


def select(feat: Any, kind: str, regions: list[dict]) -> list:
    """Cage FACES or EDGES whose points (all corners) lie inside ANY of the regions."""
    if kind == "faces":
        elems = [(f, face_points(f)) for f in cage_faces(feat)]
    elif kind == "edges":
        elems = [(e, list(ends(e))) for e in cage_edges(feat)]
    elif kind == "points":
        elems = [(v, [where(v)]) for v in cage_points(feat)]
    else:
        raise ValueError("kind must be faces, edges or points")
    return [el for el, pts in elems if any(all(_inside(p, r) for p in pts) for r in regions)]


def describe(elems: list, kind: str) -> list[list[float]]:
    """Centres (mm) of selected elements, for dry runs."""
    out = []
    for el in elems:
        pts = face_points(el) if kind == "faces" else list(ends(el)) if kind == "edges" else [where(el)]
        out.append(mm([sum(p[i] for p in pts) / len(pts) for i in range(3)]))
    return out


def _around(radius: float, n: int) -> float:
    """The radius of the n-cornered cage whose smooth body has this radius at the corners."""
    return radius * 3 / (2 + math.cos(2 * math.pi / n))


def start_cage(doc: Any, center: list[float], size: list[float], u: list[float], v: list[float], shape: str = "cube",
               segments: list[int] | None = None) -> Any:
    """A smooth cage of size (U, V, W) along u, v, w = u x v, centred at `center` (m). cube: AddSphere level 1 = 6 faces, all edges
    smooth, then even loops (segments per direction). sheet: one open layer. cylinder, torus: Solid Edge's own.
    Live rules (Design Intent) are suspended first."""
    u, v, w = square(u, v)
    seg = [int(s) for s in (segments or [])]
    if any(not 1 <= s <= 40 for s in seg):
        raise ValueError("segments: 1 to 40 per direction")
    safe(lambda: doc.SuspendLiveRules(True))
    sf, c = doc.Constructions.SubdivisionFeatures, list(center)
    if shape == "torus":
        if size[2] >= size[0] / 2:
            raise ValueError("torus: size = [outer diameter, the same, thickness], thickness below half the diameter")
        rad, circ = (seg + [6, 12][len(seg):])[:2]
        rad, circ = max(3, rad), max(3, circ)
        return sf.AddTorus(c, u, v, w, 0.0, _around(size[2] / 2, rad), _around(size[0] / 2 - size[2] / 2, circ), circ, rad)
    if shape == "cylinder":
        rad, high = (seg + [8, 2][len(seg):])[:2]
        rad = max(3, rad)
        return sf.AddCylinder(c, u, v, w, _around(size[0] / 2, rad), size[2], rad, high)
    if shape not in ("cube", "sheet"):
        raise ValueError("shape must be cube, sheet, cylinder or torus")
    if shape == "sheet":
        size = [size[0], size[1], max(size[0], size[1])]
        c = [a - b * size[2] / 2 for a, b in zip(c, w)]            # its top face becomes the sheet
    feat = sf.AddSphere(c, u, v, w, size[0], size[1], size[2], 1)
    if shape == "sheet":
        top = max(cage_faces(feat), key=lambda f: sum(_dot(p, w) for p in face_points(f)))
        spot = _spot(np.mean(face_points(top), axis=0))
        rest = [f for f in cage_faces(feat) if _spot(np.mean(face_points(f), axis=0)) != spot]
        feat.DeleteCageElements(len(rest), rest)
    for d, s, length in zip((u, v, w), seg, size[:2] if shape == "sheet" else size):
        if s > 1:
            m = _dot(c, d)
            loop_cuts(feat, d, [m - length / 2 + length * i / s for i in range(1, s)])
    return feat


def start_bar(doc: Any, path: list[list[float]], across: int, up: int, fit_to: np.ndarray | None = None) -> tuple[Any, dict]:
    """A block bent along a path (mm): rows [x, y, z, width, height] or with their own up direction [..., ux, uy, uz]. fit_to =
    triangles the smooth body is wrapped onto before the points are placed (they move once instead of twice)."""
    rows = np.array([[*r, 0, 0, 1][:8] if len(r) == 5 else r for r in path], float)
    n = len(rows) - 1
    if not 1 <= n <= 40 or rows.shape[1] != 8 or (rows[:, 3:5] <= 0).any():
        raise ValueError("path: 2 to 41 rows [x, y, z, width, height] or [x, y, z, width, height, ux, uy, uz]")
    o = rows[0, :3] / 1000
    feat = start_cage(doc, [float(a) for a in o], [n / 10, .1, .1], AXES["x"], AXES["y"], "cube", [n, across, up])
    c = read(feat)
    local = (c.points / 1000 - o) * 10
    local[:, 0] += n / 2
    to, out = cage_math.along(local, rows[:, :3], rows[:, 3:5], rows[:, 5:]), {}
    if fit_to is not None:
        to, out = cage_math.wrap(to, c.faces, c.creases, fit_to)
    place(feat, to)
    return feat, out


# ---------- operations ----------
def loop_cut(feat: Any, d: list[float], cuts: list[float]) -> dict:
    """Edge loops on the planes {P : P . d = c} for c in cuts (d = unit vector, c in m): every cage face the planes cross is
    split, chain by chain (each face with the edge the loop enters by and leaves by). A chain closes round the body or, on an
    open cage, runs from border to border."""
    def c(p):
        return _dot(p, d)

    def crossed(face):
        fe, out = face.Edges, []
        for e in (fe.Item(i) for i in range(1, fe.Count + 1)):
            ca, cb = (c(p) for p in ends(e))
            if min(ca, cb) < cuts[0] - EPS and max(ca, cb) > cuts[0] + EPS:
                out.append(e)
        return out

    def spans(face):
        cs = [c(p) for p in face_points(face)]
        return all(min(cs) < x - EPS and max(cs) > x + EPS for x in cuts)

    def pts(edge):
        a, b = ends(edge)
        ca, cb, out = c(a), c(b), []
        for x in cuts:
            t = (x - ca) / (cb - ca)
            out.extend(a[i] + t * (b[i] - a[i]) for i in range(3))
        return out

    done = 0
    for _ in range(50):
        data = [(f, crossed(f)) for f in cage_faces(feat) if spans(f)]
        if not data:
            break
        if any(len(es) != 2 for _, es in data):
            raise ValueError("a crossed cage face is not a quad crossed by exactly 2 edges (cut nearer the middle of "
                             "a face, or cut the other direction first)")
        chain = _chain([[mid(e) for e in es] for _, es in data])
        fs = [data[j][0] for j, _ in chain]
        ins, outs = [data[j][1][q] for j, q in chain], [data[j][1][1 - q] for j, q in chain]
        feat.SplitFacesNonUniform(len(chain), fs, ins, outs, len(cuts), pts(ins[0]), pts(outs[0]))
        done += len(chain)
    if not done:
        raise ValueError(f"no cage face spans the cut position(s) {mm(cuts)} mm along {d}")
    return {"loop_faces": done}


def _chain(mids: list[list[list[float]]]) -> list[tuple[int, int]]:
    """The faces of ONE cut in order: (face, which of its two crossed edges the cut enters by). From a border if there is one."""
    def same(a, b):
        return math.dist(a, b) < 1e-5
    start = (0, 0)
    for j, m in enumerate(mids):
        for q in (0, 1):
            if not any(same(m[q], o) for k, n in enumerate(mids) if k != j for o in n):
                start = (j, q)
                break
        else:
            continue
        break
    chain, used = [start], {start[0]}
    while True:
        j, q = chain[-1]
        nxt = next(((k, w) for k, n in enumerate(mids) if k not in used for w in (0, 1) if same(n[w], mids[j][1 - q])), None)
        if nxt is None:
            return chain
        chain.append(nxt)
        used.add(nxt[0])


def loop_cuts(feat: Any, d: list[float], cuts: list[float]) -> list[dict]:
    """Several positions: two in one call, more one at a time ([LIVE] 6 in one call raised E_FAIL)."""
    cuts = sorted(cuts)
    if len(cuts) <= 2:
        return [loop_cut(feat, d, cuts)]
    return [loop_cut(feat, d, [x]) for x in cuts]


def move(feat: Any, elems: list, d: list[float], dist: float, mode: int = TIP) -> None:
    """Move cage FACES (TIP plain / LIFT extrude) or EDGES (TIP) along unit d by dist (m)."""
    if dist < 0:
        d, dist = [-x for x in d], -dist
    feat.Parent.SyncLinearMove(len(elems), elems, mode, 0, None, 0.0, 0.0, 0.0, d[0], d[1], d[2], None, dist,
                               False, False)


def set_lift_segments(feat: Any, n: int) -> None:
    feat.Parent.SetSubdivisionLiftSegmentCount(1, max(1, int(n)))


def crease(feat: Any, regions: list[dict], value: float) -> int:
    """Blend value on the selected cage edges: 0 sharp ... 3 smooth (integers). Edges re-fetched after each."""
    v = float(int(round(value)))
    if not 0 <= v <= 3:
        raise ValueError("crease value must be 0 (sharp), 1, 2 or 3 (smooth)")
    spots = [_spot(mid(e)) for e in select(feat, "edges", regions)]
    for s in spots:
        feat.SetBlendValue(next(e for e in cage_edges(feat) if _spot(mid(e)) == s), v)
    return len(spots)


def place(feat: Any, to_mm: np.ndarray) -> dict:
    """Bring every cage point to its place (mm, in the order of read()). Points that go the same way go together (a plain move,
    0.65 s); every other point slides straight to its place on its own (0.2 s, exact): AlignCageVerticesToCurve moves a point along a
    direction until, seen along a second one, it meets a curve. Five long helper lines serve all points; they are deleted again."""
    now = np.array([where(v) for v in cage_points(feat)]) * 1000
    to = np.asarray(to_mm, float)
    if to.shape != now.shape:
        raise RuntimeError(f"{len(to)} places for {len(now)} cage points")
    groups, single = cage_math.plan_moves(now, to)

    def points(idx: list[int]) -> list:
        vs = cage_points(feat)
        if any(math.dist(where(vs[i]), now[i] / 1000) > 1e-6 for i in idx):
            order = _match(np.array([where(v) for v in vs]) * 1000, now)
            return [vs[order[i]] for i in idx]
        return [vs[i] for i in idx]
    for idx, by in groups:
        n = math.hypot(*by)
        move(feat, points(idx), [x / n for x in by], n / 1000)
        now[idx] = to[idx]
    if single:
        both = np.vstack([now, to]) / 1000
        size = max(float(np.ptp(both, axis=0).max()), .1)
        lines = _helper_lines(feat.Parent.Parent, (both.min(0) + both.max(0)) / 2, size)
        try:
            for i in single:
                v = cage_point(feat, i)
                if math.dist(where(v), now[i] / 1000) > 1e-6:
                    v = points([i])[0]
                _slide(feat, v, now[i] / 1000, to[i] / 1000, lines)
                now[i] = to[i]
        finally:
            for ln in lines:
                safe(ln[2].Delete)
    vs = np.array([where(v) for v in cage_points(feat)]) * 1000
    off = float(np.linalg.norm(vs[_match(vs, now)] - to, axis=1).max())
    if off > .01:
        raise RuntimeError(f"Solid Edge left a cage point {off:.2f} mm from its place")
    return {"moved": sum(len(g[0]) for g in groups) + len(single)}


# Five lines (direction, a point of it in box sizes from the middle), found by a search: whatever way a point of the box goes, one of them
# crosses that way at a clear angle (sine over 0.2). Fewer lines, or lines through one point, leave ways that none crosses.
SLANTS = [((-.73, .396, -.557), (-2.91, 3.15, 1.38)), ((.583, -.176, .793), (-1.6, -1.05, .81)), ((.961, .255, .105), (1.79, -2.36, -2.21)),
          ((-.654, .598, -.464), (2.55, -1.75, -.26)), ((-.853, -.406, .328), (-1.56, .65, -2.1))]
REACH = 20                    # half their length, in box sizes


def slants(middle: np.ndarray, size: float) -> list[tuple[np.ndarray, np.ndarray]]:
    return [(middle + size * np.array(o), np.array(ax) / np.linalg.norm(ax)) for ax, o in SLANTS]


def _helper_lines(doc: Any, middle: np.ndarray, size: float) -> list[tuple[np.ndarray, np.ndarray, Any, float]]:
    out = []
    for through, ax in slants(middle, size):
        ends_ = [*map(float, through - ax * size * REACH), *map(float, through + ax * size * REACH)]
        r = doc.Constructions.KeyPointCurves.AddEx(2, [0] * 2, [None] * 2, [0] * 2, ends_, 1, 1)
        out.append((through, ax, r[0] if isinstance(r, tuple) else r, size * REACH))
    return out


def sight(at: np.ndarray, d: np.ndarray, lines: list) -> tuple[np.ndarray, Any]:
    """A viewing direction, square to d, in which one of the lines crosses the way d right at the place `at`, and that line (the one
    that crosses at the widest angle: a line along d itself would touch the way everywhere)."""
    found = []
    for through, ax, curve, reach in lines:
        k = float(ax @ d)
        if abs(k) < .05:
            continue
        s = float((at - through) @ d) / k                            # the line's point level with `at` along d
        n = through + ax * s - at
        if abs(s) < reach * .95 and np.linalg.norm(n) > 1e-3:
            n = n / np.linalg.norm(n)
            found.append((abs(float(ax @ np.cross(d, n))), n, curve))
    wide, n, curve = max(found, key=lambda x: x[0], default=(0, None, None))
    if wide < .1:
        raise RuntimeError("no helper line crosses the way of this point")
    return n, curve


def _slide(feat: Any, vertex: Any, a: np.ndarray, b: np.ndarray, lines: list) -> None:
    d = (b - a) / np.linalg.norm(b - a)
    n, curve = sight(b, d, lines)
    feat.AlignCageVerticesToCurve(1, [vertex], *map(float, d), *map(float, b), *map(float, n), 1, [curve.Edges(1).Item(1)])


def _match(have: np.ndarray, want: np.ndarray) -> list[int]:
    """The number in `have` of each point of `want`: the same order as a rule, else looked up."""
    if have.shape == want.shape and np.abs(have - want).max() < 1e-3:
        return list(range(len(want)))
    out = [int(np.linalg.norm(have - p, axis=1).argmin()) for p in want]
    if len(set(out)) != len(out) or np.linalg.norm(have[out] - want, axis=1).max() > .01:
        raise RuntimeError("the cage is not as it was left: read it again (subd_points)")
    return out


# ---------- whole-cage work by numbers ----------
def solve(cage: Cage, want: dict[int, np.ndarray], on: str = "surface") -> np.ndarray:
    """The cage points (mm) that put the given ones on their places: "cage" = the points themselves, "surface" = the smooth body passes
    through the places (the other cage points stay where they are)."""
    to = cage.points.copy()
    if on == "cage":
        for i, p in want.items():
            to[i] = p
        return to
    m = cage_math.limit_matrix(len(to), cage.faces, cage.creases)
    idx = sorted(want)
    rest = np.setdiff1d(np.arange(len(to)), idx)
    goal = np.array([want[i] for i in idx]) - m[np.ix_(idx, rest)] @ to[rest]
    got, _, rank, _ = np.linalg.lstsq(m[np.ix_(idx, idx)], goal, rcond=None)
    if rank < len(idx):
        raise ValueError("these places don't give one shape: name fewer points, or on=\"cage\"")
    to[idx] = got
    return to


def twins(points: np.ndarray, axis: int, at: float, tol: float = .5) -> list[int]:
    """The number of each point's mirror image about the plane axis = at (mm); -1 = it has none."""
    q = points.copy()
    q[:, axis] = 2 * at - q[:, axis]
    d = np.linalg.norm(points[None] - q[:, None], axis=2)
    near = d.argmin(1)
    return [int(j) if d[i, j] < tol else -1 for i, j in enumerate(near)]


def turned(p: np.ndarray, about: np.ndarray, axis: np.ndarray, degrees: float) -> np.ndarray:
    k, a, q = np.asarray(axis, float), math.radians(degrees), p - about
    return about + q * math.cos(a) + np.cross(k, q) * math.sin(a) + np.outer(q @ k, k) * (1 - math.cos(a))


def borders(cage: Cage) -> list[list[tuple[int, int]]]:
    """The open rims of a cage, each as its edges."""
    left = {e for e, fs in cage_math.edge_faces(cage.faces).items() if len(fs) == 1}
    rims = []
    while left:
        rim = [left.pop()]
        ends_ = set(rim[0])
        while more := [e for e in left if ends_ & set(e)]:
            rim += more
            left -= set(more)
            ends_ |= {v for e in more for v in e}
        rims.append(rim)
    return rims


def fill(feat: Any, regions: list[dict]) -> int:
    """Close open rims: every rim with an edge inside the regions gets its cap (one face per rim)."""
    cage, done = read(feat), 0
    spots = {_spot(mid(e)) for e in select(feat, "edges", regions)}
    for rim in borders(cage):
        keys = {_spot((cage.points[a] + cage.points[b]) / 2000) for a, b in rim}
        if keys & spots:
            es = [e for e in cage_edges(feat) if _spot(mid(e)) in keys]
            feat.FillCage(es)
            done += 1
    if not done:
        raise ValueError("no open rim in the selection")
    return done


def bridge(feat: Any, a: list[dict], b: list[dict], segments: int = 1) -> None:
    """A tube of new faces between two faces (they disappear); joins two cages of the feature, or makes a hole through one."""
    fa, fb = select(feat, "faces", a), select(feat, "faces", b)
    if len(fa) != 1 or len(fb) != 1:
        raise ValueError(f"bridge joins ONE face to ONE face; the selections have {len(fa)} and {len(fb)}")
    pa, pb = (_ring(f) for f in (fa[0], fb[0]))
    if len(pa) != len(pb):
        raise ValueError(f"the two faces need the same number of corners ({len(pa)} and {len(pb)})")
    va, vb = pair_up(pa, pb)
    vs = cage_points(feat)

    def at(p):
        return min(vs, key=lambda v: math.dist(where(v), p))
    feat.CreateBridge(1, [fa[0]], at(va), 1, [fb[0]], at(vb), 0, None, max(1, int(segments)))


def _ring(face: Any) -> np.ndarray:
    seen = {}
    for p in face_points(face):
        seen.setdefault(_spot(p), p)
    return np.array(list(seen.values()))


def need_rim(feat: Any, edges: list) -> None:
    """Only the edges of an open rim can grow new faces."""
    c = read(feat)
    rim = {_spot((c.points[a] + c.points[b]) / 2000) for r in borders(c) for a, b in r}
    if any(_spot(mid(e)) not in rim for e in edges):
        raise ValueError("lift works on faces, and on the edges of an open rim; the selection has edges inside the cage")


def pair_up(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The corner of face a and the corner of face b that belong together: seen from the middle they lie the same way."""
    qa, qb = a - a.mean(0), b - b.mean(0)
    n = b.mean(0) - a.mean(0)
    n = n / (np.linalg.norm(n) or 1)
    qa, qb = (q - np.outer(q @ n, n) for q in (qa, qb))
    i, j = np.unravel_index((qa @ qb.T).argmax(), (len(a), len(b)))
    return a[i], b[j]


def offset(feat: Any, elems: list, dist: float, lift: bool, segments: int = 1) -> None:
    feat.Parent.CageOffset(len(elems), elems, dist, LIFT if lift else TIP, max(1, int(segments)))


def fit(feat: Any, tris: np.ndarray, smooth: float = .003) -> tuple[np.ndarray, dict]:
    """The cage of the feature, wrapped onto triangles (mm): (new points, how far the smooth body lies off)."""
    c = read(feat)
    return cage_math.wrap(c.points, c.faces, c.creases, tris, smooth=smooth)


def to_design_body(doc: Any, feat: Any, name: str, thickness: float | None = None) -> dict:
    """The smooth body -> a named DESIGN body (ToggleToDesigns moves it; the cage stays hidden).
    thickness (m, open cages only): the sheet is thickened to its outer side, negative = the other side."""
    _, _cages, subds = feat.GetSubdivisionBodies()
    if borders(read(feat)):
        if not thickness:
            raise ValueError("the cage is open, so its smooth body is a sheet, not a solid: give subd_finish a thickness, or close the rim "
                             "(subd_edit action=\"fill\")")
        return _thick(doc, feat, name, thickness)
    if thickness:
        raise ValueError("thickness is for open cages (sheets); this one is closed (hollow a solid with thin_wall)")

    def body_name(i):
        return safe(lambda: doc.Models.Item(i).BodyName)
    before = {body_name(i) for i in range(1, doc.Models.Count + 1)}
    try:
        doc.Models.ToggleToDesigns.Add(1, [subds[0]])
    except Exception as e:  # noqa: BLE001
        raise RuntimeError("Solid Edge makes no solid of this shape; as a rule it crosses itself somewhere: a row of cage points that lies "
                           f"beyond the next one (look with capture_view, correct with subd_place). Solid Edge: {e}") from e
    new = [doc.Models.Item(i) for i in range(1, doc.Models.Count + 1) if body_name(i) not in before]
    if len(new) != 1:
        raise RuntimeError(f"expected one new design body after the toggle, got {len(new)}")
    part.give_name(doc, new[0], name)
    lo, hi = part.body_range(new[0].Body)
    from .part import body_volume
    return {"name": name, "volume_mm3": round(body_volume(new[0].Body) * 1e9, 1), "box_mm": [mm(lo), mm(hi)]}


def _thick(doc: Any, feat: Any, name: str, thickness: float) -> dict:
    """An open smooth sheet -> a solid of even thickness. Thicken needs a body in the part to hang on (G100): a helper if there is none."""
    from . import surfacing
    if name in {m.BodyName for m in part._design_models(doc, every=True)}:
        raise ValueError(f"A body named '{name}' already exists.")
    if not part._design_models(doc, every=True):
        part.tiny_block(doc, surfacing.KEY)
    host = part._design_models(doc, every=True)[0]
    fs = feat.GetSubdivisionBodies()[2][0].Faces(1)
    faces = [fs.Item(i) for i in range(1, fs.Count + 1)]
    doc.Models.AddBody(part.igPartType, name)
    host.Thickens.Add(2 if thickness > 0 else 1, abs(thickness), len(faces), faces)
    surfacing.drop_key(doc)
    for group in feat.GetSubdivisionBodies()[1:]:                    # the sheet and its cage have done their work
        for b in group:
            safe(lambda b=b: setattr(b, "Visible", False))
    made = next((m for m in part._design_models(doc, every=True) if m.BodyName == name), None)
    if made is None:
        raise RuntimeError("Solid Edge could not thicken this sheet: try less thickness (it folds where the sheet bends tighter than that)")
    lo, hi = part.body_range(made.Body)
    return {"name": name, "volume_mm3": round(part.body_volume(made.Body) * 1e9, 1), "box_mm": [mm(lo), mm(hi)]}

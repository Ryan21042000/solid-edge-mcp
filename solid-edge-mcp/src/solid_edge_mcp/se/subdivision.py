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


def start_cage(doc: Any, center: list[float], size: list[float], u: list[float], v: list[float], shape: str = "cube",
               segments: list[int] | None = None) -> Any:
    """A smooth cage of size (U, V, W) along u, v, w = u x v, centred at `center` (m). cube: AddSphere level 1 = 6 faces, all edges
    smooth, then even loops (segments per direction). sheet: one open layer. cylinder, torus: Solid Edge's own.
    Live rules (Design Intent) are suspended first."""
    u, v = unit(u), unit(v)
    if abs(_dot(u, v)) > 1e-6:
        raise ValueError("u_dir and v_dir must be perpendicular")
    w = _cross(u, v)
    seg = [int(s) for s in (segments or [])]
    if any(not 1 <= s <= 24 for s in seg):
        raise ValueError("segments: 1 to 24 per direction")
    safe(lambda: doc.SuspendLiveRules(True))
    sf, c = doc.Constructions.SubdivisionFeatures, list(center)
    if shape == "torus":
        if size[2] >= size[0] / 2:
            raise ValueError("torus: size = [outer diameter, the same, thickness], thickness below half the diameter")
        rad, circ = (seg + [6, 12][len(seg):])[:2]
        return sf.AddTorus(c, u, v, w, 0.0, size[2] / 2, size[0] / 2 - size[2] / 2, max(3, rad), max(3, circ))
    if shape == "cylinder":
        rad, high = (seg + [8, 2][len(seg):])[:2]
        return sf.AddCylinder(c, u, v, w, size[0] / 2, size[2], max(3, rad), high)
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
    direction until, seen along a second one, it meets a curve. Three long helper lines serve all points; they are deleted again."""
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
        lines = _helper_lines(feat.Parent.Parent, both.mean(0) + size * np.array([.87, .67, 1.03]), 20 * size)
        try:
            for i in single:
                _slide(feat, points([i])[0], now[i] / 1000, to[i] / 1000, lines)
                now[i] = to[i]
        finally:
            for ln in lines:
                safe(ln[2].Delete)
    vs = np.array([where(v) for v in cage_points(feat)]) * 1000
    off = float(np.linalg.norm(vs[_match(vs, now)] - to, axis=1).max())
    if off > .01:
        raise RuntimeError(f"Solid Edge left a cage point {off:.2f} mm from its place")
    return {"moved": sum(len(g[0]) for g in groups) + len(single)}


def _helper_lines(doc: Any, through: np.ndarray, reach: float) -> list[tuple[np.ndarray, np.ndarray, Any]]:
    """Three straight curves through one point, along x, y and z."""
    out = []
    for ax in np.eye(3):
        ends_ = [*map(float, through - ax * reach), *map(float, through + ax * reach)]
        r = doc.Constructions.KeyPointCurves.AddEx(2, [0] * 2, [None] * 2, [0] * 2, ends_, 1, 1)
        out.append((through, ax, r[0] if isinstance(r, tuple) else r))
    return out


def sight(at: np.ndarray, d: np.ndarray, lines: list) -> tuple[np.ndarray, Any]:
    """A viewing direction, square to d, in which one of the lines passes over the place `at`, and that line."""
    found = []
    for through, ax, curve in lines:
        k = float(ax @ d)
        if abs(k) > .3:                                              # the line's point level with `at` along d
            n = through + ax * float((at - through) @ d) / k - at
            if np.linalg.norm(n) > 1e-3:
                found.append((abs(k), n / np.linalg.norm(n), curve))
    if not found:
        raise RuntimeError("no helper line for this point")
    _, n, curve = max(found, key=lambda x: x[0])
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


def to_design_body(doc: Any, feat: Any, name: str) -> dict:
    """The smooth body -> a named DESIGN body (ToggleToDesigns moves it; the cage stays hidden)."""
    _, _cages, subds = feat.GetSubdivisionBodies()

    def body_name(i):
        return safe(lambda: doc.Models.Item(i).BodyName)
    before = {body_name(i) for i in range(1, doc.Models.Count + 1)}
    doc.Models.ToggleToDesigns.Add(1, [subds[0]])
    new = [doc.Models.Item(i) for i in range(1, doc.Models.Count + 1) if body_name(i) not in before]
    if len(new) != 1:
        raise RuntimeError(f"expected one new design body after the toggle, got {len(new)}")
    part.give_name(doc, new[0], name)
    lo, hi = part.body_range(new[0].Body)
    from .part import body_volume
    return {"name": name, "volume_mm3": round(body_volume(new[0].Body) * 1e9, 1), "box_mm": [mm(lo), mm(hi)]}

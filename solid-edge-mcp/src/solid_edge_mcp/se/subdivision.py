"""Subdivision (cage) modeling - generic operations (verified API: dev/docs/gotchas.md G31).

A subdivision feature = a coarse CAGE (control polyhedron, planar faces) + the smooth Catmull-Clark body computed
from it. Workflow: start a smooth cube cage -> cut edge LOOPS (exact positions) -> move cage faces / edges (TIP =
plain move, LIFT = extrude with new side faces) -> optional creases -> finish = turn the smooth body into a NAMED
design body (the cage stays as a hidden construction).

Rules learned (G31): cut LOOPS around the whole body, never a single face (n-gons on the neighbours); faces and
edges must come from the FEATURE (feature.Faces(1) planar = cage faces, feature.Edges(1)) and must be re-fetched
after every operation (the cage is rebuilt); live rules (Design Intent) off before cage moves; several loop
positions in ONE split can fail -> cut one position at a time when more than two.
All lengths here are METERS (the tools convert from mm / in).
"""
from __future__ import annotations

import math
from typing import Any

from ..core.util import safe

PLANAR = -1909484335          # Geometry.Type of planar faces (= cage faces)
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


def _straight(e: Any) -> bool:
    try:
        a, b = ends(e)
        lo, hi = rng(e)
    except Exception:  # noqa: BLE001
        return False
    return abs(math.dist(lo, hi) - math.dist(a, b)) < 1e-6   # straight: range diagonal == chord


def cage_faces(feat: Any) -> list:
    """Cage faces of the feature (feature.Faces(1) = cage + smooth body faces). Planar faces are cage faces; after
    moves some cage quads are TWISTED (non-planar), so a face whose edges are all straight counts too (the smooth
    body's faces have curved edges)."""
    ff = feat.Faces(1)
    out = []
    for f in (ff.Item(i) for i in range(1, ff.Count + 1)):
        if safe(lambda f=f: f.Geometry.Type) == PLANAR:
            out.append(f)
            continue
        fe = f.Edges
        if fe.Count == 4 and all(_straight(fe.Item(i)) for i in range(1, 5)):
            out.append(f)
    return out


def cage_edges(feat: Any) -> list:
    """Straight cage edges (feature.Edges(1) = cage + body edges; body edges are curved)."""
    fe = feat.Edges(1)
    return [e for e in (fe.Item(i) for i in range(1, fe.Count + 1)) if _straight(e)]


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
    out = {"feature": feat.Name, "cage_faces": cages[0].Faces(1).Count, "cage_box_mm": [mm(lo), mm(hi)]}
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
    else:
        raise ValueError("kind must be faces or edges")
    return [el for el, pts in elems if any(all(_inside(p, r) for p in pts) for r in regions)]


def describe(elems: list, kind: str) -> list[list[float]]:
    """Centres (mm) of selected elements, for dry runs."""
    out = []
    for el in elems:
        pts = face_points(el) if kind == "faces" else list(ends(el))
        out.append(mm([sum(p[i] for p in pts) / len(pts) for i in range(3)]))
    return out


# ---------- operations ----------
def start_cage(doc: Any, center: list[float], size: list[float], u: list[float], v: list[float]) -> Any:
    """Smooth cube cage (AddSphere level 1: 6 faces, all edges smooth) of size (U, V, W) along u, v, w = u x v,
    centred at `center` (m). Live rules (Design Intent) are suspended first."""
    u, v = unit(u), unit(v)
    if abs(_dot(u, v)) > 1e-6:
        raise ValueError("u_dir and v_dir must be perpendicular")
    w = _cross(u, v)
    safe(lambda: doc.SuspendLiveRules(True))
    return doc.Constructions.SubdivisionFeatures.AddSphere(list(center), u, v, w, size[0], size[1], size[2], 1)


def loop_cut(feat: Any, d: list[float], cuts: list[float]) -> dict:
    """Edge loops on the planes {P : P . d = c} for c in cuts (d = unit vector, c in m): every cage face the planes
    cross is split, as ONE chain around the body (each face with the edge the loop enters by and leaves by)."""
    def c(p):
        return _dot(p, d)

    def crd(e):
        a, b = ends(e)
        return c(a), c(b), a, b

    def crossed(face):
        fe = face.Edges
        out = []
        for e in (fe.Item(i) for i in range(1, fe.Count + 1)):
            ca, cb, _, _ = crd(e)
            if min(ca, cb) < cuts[0] - EPS and max(ca, cb) > cuts[0] + EPS:
                out.append(e)
        return out

    def spans(face):
        cs = [c(p) for p in face_points(face)]
        return all(min(cs) < x - EPS and max(cs) > x + EPS for x in cuts)

    data = [(f, crossed(f)) for f in cage_faces(feat) if spans(f)]
    if not data:
        raise ValueError(f"no cage face spans the cut position(s) {mm(cuts)} mm along {d}")
    if any(len(es) != 2 for _, es in data):
        raise ValueError("a crossed cage face is not a quad crossed by exactly 2 edges (cut nearer the middle of "
                         "a face, or cut the other direction first)")
    chain, used = [(data[0][0], data[0][1][0], data[0][1][1])], {0}
    while True:
        end_c, nxt = mid(chain[-1][2]), None
        for j, (f, es) in enumerate(data):
            if j in used:
                continue
            for q in (0, 1):
                if sum((a - b) ** 2 for a, b in zip(mid(es[q]), end_c)) < 1e-7:
                    nxt = (j, f, es[q], es[1 - q])
                    break
            if nxt:
                break
        if nxt is None:
            break
        used.add(nxt[0])
        chain.append(nxt[1:])
    if len(chain) != len(data):
        raise ValueError(f"the cut does not form one closed loop ({len(chain)} of {len(data)} faces chained)")

    def pts(edge):
        ca, cb, a, b = crd(edge)
        out = []
        for x in cuts:
            t = (x - ca) / (cb - ca)
            out.extend(a[i] + t * (b[i] - a[i]) for i in range(3))
        return out

    fs, ss, es_ = [x[0] for x in chain], [x[1] for x in chain], [x[2] for x in chain]
    feat.SplitFacesNonUniform(len(chain), fs, ss, es_, len(cuts), pts(ss[0]), pts(es_[0]))
    return {"loop_faces": len(chain)}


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
    n = len(select(feat, "edges", regions))
    for i in range(n):
        es = select(feat, "edges", regions)
        if i >= len(es):
            break
        feat.SetBlendValue(es[i], v)
    return n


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
    new[0].BodyName = name
    lo, hi = new[0].Body.GetExactRange([0.0] * 3, [0.0] * 3)[:2]
    from .part import body_volume
    return {"name": name, "volume_mm3": round(body_volume(new[0].Body) * 1e9, 1), "box_mm": [mm(lo), mm(hi)]}


# ---------- builder: soft block (rounded box with domed top, bulged sides, optional taper) ----------
class Frame:
    """Box frame: origin = the box's MIN corner, unit axes u, v, w (right-handed, w = u x v; the dome is on +w)."""

    def __init__(self, o, u, v):
        self.o = list(o)
        u, v = unit(u), unit(v)
        self.ax = [u, v, _cross(u, v)]

    def c(self, p, k: int) -> float:
        return _dot(_sub(p, self.o), self.ax[k])

    def world(self, a: float, b: float, c: float) -> list[float]:
        return [self.o[i] + a * self.ax[0][i] + b * self.ax[1][i] + c * self.ax[2][i] for i in range(3)]

    def plane_value(self, k: int, x: float) -> float:
        """Frame coordinate k = x as a model-space plane value P . ax[k]."""
        return _dot(self.o, self.ax[k]) + x


def soft_block(doc: Any, name: str, fr: Frame, size: list[float], loops: list[float], dome: float,
               dome_extra_v0: float = 0.0, bulge_u: float = 0.0, bulge_v0: float = 0.0, bulge_v1: float = 0.0,
               taper: float = 0.0, taper_side: str = "max") -> dict:
    """Soft block from one smooth cube cage (all m). size = (U, V, W) along the frame axes from fr.o.
    loops = (s_u, s_v0, s_v1, s_w_base, s_w_top): support-loop distances from the edges (smaller = tighter edge;
    s_v0 = the v = 0 side, s_v1 = the v = V side). The +w face keeps its centre at W while its perimeter ring of
    edges drops by `dome` (+ dome_extra_v0 more along v = 0) -> a domed top. bulge_*: the CENTRE cell of the side
    faces pushed out (u = 0 and U; v = 0; v = V). taper: the side at u = U ("max") or u = 0 ("min") moves inward
    by taper * (1 - v / V). Ends as a design body `name`."""
    U, V, W = size
    su, sv0, sv1, sb, st = loops
    log: dict = {"name": name}
    feat = start_cage(doc, fr.world(U / 2, V / 2, W / 2), [U, V, W], fr.ax[0], fr.ax[1])
    loop_cuts(feat, fr.ax[0], [fr.plane_value(0, su), fr.plane_value(0, U - su)])
    loop_cuts(feat, fr.ax[1], [fr.plane_value(1, sv0), fr.plane_value(1, V - sv1)])
    wl = W - dome - st
    if wl <= sb + 1e-4:
        raise ValueError("soft_block: height too small for the base / top loops + dome")
    loop_cuts(feat, fr.ax[2], [fr.plane_value(2, sb), fr.plane_value(2, wl)])
    inner = {0: (su, U - su), 1: (sv0, V - sv1), 2: (sb, wl)}
    bulged = {}
    for k, side, amount, sign in ((0, 0.0, bulge_u, -1), (0, U, bulge_u, 1), (1, 0.0, bulge_v0, -1),
                                  (1, V, bulge_v1, 1)):
        if not amount:
            continue
        others = [j for j in (0, 1, 2) if j != k]
        cells = [f for f in cage_faces(feat)
                 if all(abs(fr.c(p, k) - side) < TOL and all(inner[j][0] - TOL <= fr.c(p, j) <= inner[j][1] + TOL
                                                            for j in others) for p in face_points(f))]
        move(feat, cells, [sign * x for x in fr.ax[k]], amount)
        bulged[f"{'uv'[k]}={round(side * 1000, 1)}"] = len(cells)
    if bulged:
        log["bulged_cells"] = bulged
    down = [-x for x in fr.ax[2]]
    if dome:
        ring = []
        for e in cage_edges(feat):
            a, b = ends(e)
            if not all(abs(fr.c(p, 2) - W) < TOL for p in (a, b)):
                continue
            on = [any(abs(fr.c(p, k) - x) < TOL for k, x in ((0, 0.0), (0, U), (1, 0.0), (1, V))) for p in (a, b)]
            if all(on) and (len({round(fr.c(p, 0), 5) for p in (a, b)}) == 1
                            or len({round(fr.c(p, 1), 5) for p in (a, b)}) == 1):
                ring.append(e)
        move(feat, ring, down, dome)
        log["dome_ring_edges"] = len(ring)
        if dome_extra_v0:
            r0 = [e for e in cage_edges(feat) if all(abs(fr.c(p, 2) - (W - dome)) < TOL and abs(fr.c(p, 1)) < TOL
                                                     for p in ends(e))]
            move(feat, r0, down, dome_extra_v0)
            log["dome_extra_v0_edges"] = len(r0)
    if taper:
        side_u = U if taper_side == "max" else 0.0
        inward = [(-1 if taper_side == "max" else 1) * x for x in fr.ax[0]]
        rows = sorted({round(fr.c(ends(e)[0], 1), 5) for e in cage_edges(feat)
                       if all(abs(fr.c(p, 0) - side_u) <= su + TOL for p in ends(e))
                       and abs(fr.c(ends(e)[0], 1) - fr.c(ends(e)[1], 1)) < TOL})
        moved = {}
        for vk in rows:
            dd = taper * (1 - vk / V)
            if dd > 1e-6:
                es = [e for e in cage_edges(feat) if all(abs(fr.c(p, 0) - side_u) <= su + TOL for p in ends(e))
                      and all(abs(fr.c(p, 1) - vk) < TOL for p in ends(e))]
                move(feat, es, inward, dd)
                moved[round(vk * 1000, 1)] = [len(es), round(dd * 1000, 1)]
        log["taper_rows_mm"] = moved
    log["cage"] = stats(feat)
    log["design_body"] = to_design_body(doc, feat, name)
    return log

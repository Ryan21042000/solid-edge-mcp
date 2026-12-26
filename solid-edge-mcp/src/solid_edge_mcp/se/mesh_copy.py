"""recreate_shape for a body that is a triangle mesh (from Blender, a scan, an .stl): native geometry again, proven by distances.

The order of work (tools/shape3d.py drives it):
1. triangles(): the facets of the body, mm.
2. mesh_faces.plan_mesh(): a sawn, turned or drilled piece -> steps for build_steps with exact planes, cylinders, cones.
3. mesh_grid.skin_of(): else a sculpted piece -> smooth B-spline patches that share their borders -> one solid (sew()).
4. gaps(): the corners of the mesh lie on the shape it was made from: their distance to the new body is the proof."""
from __future__ import annotations

from typing import Any

import numpy as np
import pythoncom

from . import dome, mend, part, shape_read, skin, spline_surface as sp, surfacing as sf
from ..core.safety import compute_delayed, screen_paused
from ..core.util import safe

SAG = 0.02                     # mm the facets of the new body may dip inside it, for the comparison
CLOSE = 0.25                   # mm: a native rebuild has every corner of the mesh this close, else the smooth skin is tried
LOOSE = 1.0                    # mm: a smooth skin further away than this is no copy
POINTS = 6000                  # corners and spread points a comparison takes
FULL = 400                     # points measured at a time
GROUP = 12                      # points that share one list of near triangles


# ---- the triangles ---------------------------------------------------------------
def is_mesh(body: Any) -> bool:
    return safe(lambda: body.Faces(1).Item(1).Geometry.Type) == shape_read.MESH_FACE


def triangles(body: Any, sag: float = SAG) -> np.ndarray:
    """All facets of a body as (n, 3, 3) corners in mm. sag: how fine an exact body is cut up (a mesh has the triangles it has)."""
    fs, out = body.Faces(1), []
    for i in range(1, fs.Count + 1):
        f = fs.Item(i)
        p = f._oleobj_.InvokeTypes(f._oleobj_.GetIDsOfNames("GetFacetData"), 0, 1, (24, 0), ((5, 1), (16387, 2), (24581, 3)),
                                   sag / 1000, pythoncom.Missing, [0.0])[1]
        out.append(np.asarray(p, float).reshape(-1, 3, 3))
    return np.concatenate(out) * 1000


def mesh_of(doc: Any, name: str) -> np.ndarray | None:
    """The triangles of a body that is a mesh; None = it has exact faces."""
    b = shape_read.find_body(doc, name)[1]
    return triangles(b) if is_mesh(b) else None


def depth(t: np.ndarray) -> float:
    """How far a flat facet of this mesh may lie inside the round shape it stands for (mm): from the angle between neighbours."""
    v, inv = np.unique(np.round(t.reshape(-1, 3), 4), axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    own = np.tile(np.arange(len(f)), 3)
    o = np.lexsort((e[:, 1], e[:, 0]))
    e, own = e[o], own[o]
    k = np.flatnonzero((e[1:] == e[:-1]).all(1))
    a, b = own[k], own[k + 1]
    turn = np.arccos(np.clip((n[a] * n[b]).sum(1), -1, 1))
    third = [np.abs(((t[i] - v[e[k, 0]][:, None]) * d[:, None]).sum(2)).max(1) for i, d in ((b, n[a]), (a, n[b]))]
    ok = (turn > 1e-3) & (turn < np.radians(33))
    return float(np.maximum(*third)[ok].max() / 4) if ok.any() else 0.0


def volume(t: np.ndarray) -> float:
    c = t.reshape(-1, 3).mean(0)
    a, b, d = (t[:, k] - c for k in range(3))
    return float(np.einsum("ij,ij->i", a, np.cross(b, d)).sum() / 6)


def without_chips(t: np.ndarray, small: float = 0.005) -> tuple[np.ndarray, list[str]]:
    """The mesh without loose crumbs that a cut left behind (pieces under 0.5 % of the body), and what went."""
    inv = np.unique(np.round(t.reshape(-1, 3), 4), axis=0, return_inverse=True)[1].reshape(-1, 3)
    lab = np.arange(inv.max() + 1)
    while True:                                              # corners of one triangle belong together
        low = lab[inv].min(1)
        new = lab.copy()
        for k in range(3):
            np.minimum.at(new, inv[:, k], low)
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    own = lab[inv[:, 0]]
    parts = [(p, abs(volume(t[own == p]))) for p in np.unique(own)]
    total = sum(v for _, v in parts)
    gone = [(p, v) for p, v in parts if v < small * total]
    notes = [f"a loose chip of {v:.0f} mm3 near {[round(float(x), 1) for x in t[own == p].reshape(-1, 3).mean(0)]} is left out" for p, v in gone]
    return (t[~np.isin(own, [p for p, _ in gone])] if gone else t), notes


def capped(t: np.ndarray, flat: float = 0.05) -> tuple[np.ndarray, list[str]]:
    """An open mesh (a shell without its end faces) closed with flat ends, where every open rim lies in one plane (mm)."""
    v, inv = np.unique(np.round(t.reshape(-1, 3), 4), axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    way = {(int(a), int(b)) for tri in f for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])) if a != b}
    after: dict[int, list[int]] = {}
    for a, b in way:
        if (b, a) not in way:
            after.setdefault(b, []).append(a)                # the cap runs against the triangle beside it
    more, notes = [], []
    while after:
        first = next(iter(after))
        loop = [first]
        while loop[-1] in after:
            nxt = after[loop[-1]].pop()
            if not after[loop[-1]]:
                del after[loop[-1]]
            if nxt == first:
                break
            loop.append(nxt)
        else:
            raise ValueError("the mesh has an open rim that is no closed line")
        p = v[loop]
        c = p.mean(0)
        off = float(np.abs((p - c) @ np.linalg.svd(p - c, full_matrices=False)[2][2]).max()) if len(p) > 3 else 0.0
        if off > max(flat, 1e-3 * float(np.ptp(p, axis=0).max())):
            raise ValueError(f"the mesh is open near {[round(float(x), 1) for x in c]} and the rim there is not flat ({off:.2f} mm)")
        more += [(a, b, c) for a, b in zip(p, np.roll(p, -1, 0))]
        notes.append(f"the open end near {[round(float(x), 1) for x in c]} is closed flat")
    return (np.concatenate([t, np.asarray(more)]) if more else t), notes


# ---- distances -------------------------------------------------------------------
def _on(p: np.ndarray, t: np.ndarray) -> np.ndarray:
    """The place on its triangle nearest to each point (Ericson, Real-Time Collision Detection)."""
    def dot(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        return np.einsum("...i,...i", x, y)
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    ab, ac, ap, bp, cp = b - a, c - a, p - a, p - b, p - c
    d1, d2, d3, d4, d5, d6 = dot(ab, ap), dot(ac, ap), dot(ab, bp), dot(ac, bp), dot(ab, cp), dot(ac, cp)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    with np.errstate(divide="ignore", invalid="ignore"):
        den = 1 / (va + vb + vc)
        q = a + ab * (vb * den)[..., None] + ac * (vc * den)[..., None]
        for where, x in (((va <= 0) & (d4 >= d3) & (d5 >= d6), b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)))[..., None]),
                         ((vb <= 0) & (d2 >= 0) & (d6 <= 0), a + ac * (d2 / (d2 - d6))[..., None]),
                         ((vc <= 0) & (d1 >= 0) & (d3 <= 0), a + ab * (d1 / (d1 - d3))[..., None]),
                         ((d6 >= 0) & (d5 <= d6), c), ((d3 >= 0) & (d4 <= d3), b), ((d1 <= 0) & (d2 <= 0), a)):
            q = np.where(where[..., None], x, q)
    return np.where(np.isfinite(q), q, a)                    # a triangle without area


def distances(points: Any, tris: np.ndarray) -> np.ndarray:
    """Distance of every point to the nearest triangle."""
    p = np.asarray(points, float)
    return np.linalg.norm(p - closest(p, tris)[0], axis=1)


def closest(points: Any, tris: np.ndarray, guess: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """The nearest place on the triangles for every point, and the number of the triangle it lies on. The points are halved again and again into
    small groups; every group passes on only the triangles that can still hold a nearest place. guess = a triangle per point that is probably
    near (the answer from before, when the points have moved a little since): then hardly any others need a look."""
    p, every = np.asarray(points, float), np.asarray(tris, float)
    top, bottom, middle = every.max(1), every.min(1), every.mean(1)
    place, which = np.empty((len(p), 3)), np.empty(len(p), int)
    far = np.full(len(p), np.inf) if guess is None else np.linalg.norm(p - _on(p, every[guess]), axis=1)
    todo = [(np.arange(len(p)), np.arange(len(every)))] if len(p) else []
    while todo:
        at, can = todo.pop()
        q = p[at]
        lo, hi = q.min(0), q.max(0)
        sure = min(far[at].max(), np.linalg.norm(np.maximum(np.abs(middle[can] - lo), np.abs(middle[can] - hi)), axis=1).min())
        can = can[np.linalg.norm(np.maximum(np.maximum(lo - top[can], bottom[can] - hi), 0), axis=1) <= sure + 1e-9]
        if len(at) > GROUP and (hi > lo).any():
            order = np.argsort(q[:, int((hi - lo).argmax())], kind="stable")
            todo += [(at[order[:len(at) // 2]], can), (at[order[len(at) // 2:]], can)]
            continue
        for k in range(0, len(at), FULL):
            w = at[k:k + FULL]
            q = p[w]
            low = np.linalg.norm(np.maximum(np.maximum(bottom[can] - q[:, None], q[:, None] - top[can]), 0), axis=2)   # to each triangle's box
            first = can[((q[:, None] - middle[can]) ** 2).sum(2).argmin(1)]
            up = np.minimum(far[w], np.linalg.norm(q - _on(q, every[first]), axis=1))                                  # no farther than this
            i, j = np.nonzero(low <= up[:, None] + 1e-9)
            on = _on(q[i], every[can[j]])
            best = np.lexsort((np.linalg.norm(q[i] - on, axis=1), i))[np.searchsorted(i, np.arange(len(q)))]
            place[w], which[w] = on[best], can[j[best]]
    return place, which


def spread(tris: np.ndarray, n: int) -> np.ndarray:
    """n points spread evenly over a mesh (always the same ones)."""
    a = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
    g = np.random.default_rng(1)
    t = tris[g.choice(len(tris), n, p=a / a.sum())]
    u, v = g.random((2, n))
    u, v = np.where(u + v > 1, 1 - u, u), np.where(u + v > 1, 1 - v, v)
    return t[:, 0] + u[:, None] * (t[:, 1] - t[:, 0]) + v[:, None] * (t[:, 2] - t[:, 0])


def gaps(mesh: np.ndarray, made: np.ndarray) -> dict:
    """How far the new body is from the mesh, mm. corners: the mesh's corners (they lie on the true shape) to the new body.
    back: points of the new body to the mesh; the flat facets cut across every curve, so this one is never 0 on round shapes."""
    c = np.unique(np.round(mesh.reshape(-1, 3), 4), axis=0)
    if len(c) > POINTS:
        c = c[np.random.default_rng(1).choice(len(c), POINTS, replace=False)]
    a, b = distances(c, made), distances(spread(made, POINTS // 2), mesh)
    va, vb = volume(mesh), volume(made)
    return {"corners_max": float(a.max()), "corners_median": float(np.median(a)), "corners_95": float(np.quantile(a, 0.95)),
            "at": [round(float(x), 3) for x in c[a.argmax()]], "back_max": float(b.max()), "back_median": float(np.median(b)),
            "volume_mesh": va, "volume_made": vb, "volume_pct": 100 * vb / va}


# ---- smooth patches -> one solid -------------------------------------------------
def _line(c: dict) -> np.ndarray:
    """Points along a border curve of an open flat face."""
    p, k, o = np.asarray(c["poles"], float), np.asarray(c["knots"], float), int(c["order"])
    t = np.unique(np.concatenate([np.linspace(a, b, 21) for a, b in zip(k[o - 1:-o], k[o:len(k) - o + 1]) if b > a]))
    return skin.basis(k, o, t) @ p


def _rim(face: dict, edges: list[tuple[Any, list]]) -> list[Any]:
    """The edges of the patches round an open flat face, one per place."""
    out, had = [], []
    for c in face["outline"]:
        line = _line(c).tolist()
        for e, three in edges:
            if all(dome._on(p, line) for p in three) and not any(np.linalg.norm(np.subtract(three[1], h)) < 0.05 for h in had):
                out.append(e)
                had.append(three[1])
    return out


def _drop(feats: list) -> int:
    """Delete surfaces, the last one first; how many stayed. Only the feature can be deleted, Constructions.Item(i) can't (G103)."""
    left = 0
    for f in reversed(feats):
        try:
            f.Delete()
        except Exception:  # noqa: BLE001
            left += 1
    return left


def _patches(doc: Any, surfaces: list[dict], feats: dict) -> tuple[dict[int, int], list[int]]:
    """Make the patches: {patch: its number in Constructions}, and those Solid Edge refuses. feats: gets their features, by patch."""
    at, missing = {}, []
    for k, s in enumerate(surfaces):
        try:
            feats[k] = sp.make(doc, s)
        except Exception:  # noqa: BLE001 - a patch that folds over itself: E_FAIL
            missing.append(k)
            if len(missing) > mend.allowed(len(surfaces)):
                raise
            continue
        at[k] = doc.Constructions.Count
    return at, missing


def sew(doc: Any, name: str, sk: dict) -> list[str]:
    """The patches (and flat faces) of mesh_grid.skin_of as one named design body. Returns notes about places that had to be mended."""
    cons, feats, notes = doc.Constructions, {}, []
    solids = {i for i, _ in sf._solids(doc)}
    try:
        app = doc.Application
        with compute_delayed(app), screen_paused(app):       # 5 times as fast, the same surfaces ([LIVE 2026-12-26], G102)
            at, missing = _patches(doc, sk["surfaces"], feats)
        if missing:                                          # not while computing is delayed: every filling fails then (G103)
            more, notes = mend.fill(doc, sk["surfaces"], at, missing)
            feats.update(more)
        if sk["flats"]:
            es = [cons.Item(i).Body.Edges(1) for i in at.values()]
            edges = [(e, dome._three(e)) for c in es for e in (c.Item(i) for i in range(1, c.Count + 1))]
            for face in sk["flats"]:
                rim = _rim(face, edges)
                made = sf._first(cons.SurfaceByBoundaries.Add(len(rim), rim))
                at[-cons.Count] = cons.Count
                feats[-cons.Count] = made
        bodies = [cons.Item(i).Body for i in at.values()]
        if len(bodies) > 1:
            cons.StitchSurfaces.Add(len(bodies), bodies, True, 1e-5)
        new = [x for i, x in sf._solids(doc) if i not in solids]
        if not new:
            raise RuntimeError(f"the {len(bodies)} smooth patches don't close to a solid")
        names = {m.BodyName for m in part._design_models(doc)}
        doc.Models.ToggleToDesigns.Add(1, [new[-1]])
        made = [m for m in part._design_models(doc) if m.BodyName not in names]
        if len(made) != 1:
            raise RuntimeError(f"expected one new body, found {len(made)}")
        part.give_name(doc, made[0], name)
        _drop([f for k, f in feats.items() if k not in at])  # the neighbours that gave way
        return notes
    except Exception:
        with screen_paused(doc.Application):
            _drop(list(feats.values()))
        raise
    finally:
        safe(lambda: sf.drop_key(doc))

"""Surfacing - curve / surface network -> solid (verified API: dev/docs/gotchas.md G29, G35, G36, G37).

Workflow (the SolidWorks-style network): view outlines -> 3D curves (curve_3d / cross_curve) -> surfaces
(surface_patch from boundary curves + guide wires, extrude_surface, skin_surface through sections + guides) ->
a solid: surfaces_to_solid (intersect = mutual auto-trim of OVERSIZED crossing surfaces, or stitch of a CLOSED set)
or cut_with_surface (remove one side of a design body). All synchronous; nothing here calls Recompute.

Curves and surfaces get ids (C1, S1) kept in this server process (like profile_id / plane_id): they are gone
after a server restart. Lengths in METERS inside (tools convert).
"""
from __future__ import annotations

import itertools
import math
from typing import Any

from . import part
from ..core.util import safe

igNatural = 113
KEY = "SURFACE KEY"         # the helper body of spline_surface in a part that has no body yet

_CURVES: dict[str, tuple[str, Any, str, list]] = {}    # C id -> (doc FullName, feature, kind, end points m)
_SURFACES: dict[str, tuple[str, Any, int, str]] = {}   # S id -> (doc FullName, feature, construction index, kind)
_cids = itertools.count(1)
_sids = itertools.count(1)


def _first(res: Any) -> Any:
    return res[0] if isinstance(res, tuple) else res


def mm(v) -> list[float]:
    return [round(x * 1000, 2) for x in v]


# ---------- registry ----------
def _reg_curve(doc: Any, feat: Any, kind: str) -> dict:
    e = feat.Edges(1).Item(1)
    a, b = e.GetEndPoints([0.0] * 3, [0.0] * 3)[:2]
    cid = f"C{next(_cids)}"
    _CURVES[cid] = (doc.FullName, feat, kind, [list(a), list(b)])
    lo, hi = e.GetRange([0.0] * 3, [0.0] * 3)[:2]
    return {"curve_id": cid, "kind": kind, "start_mm": mm(a), "end_mm": mm(b), "range_mm": [mm(lo), mm(hi)]}


def curve(doc: Any, cid: str) -> tuple[Any, str, list]:
    entry = _CURVES.get((cid or "").strip().upper())
    if entry is None:
        raise ValueError(f"Unknown curve_id {cid!r}. Curves: {list(_CURVES)}")
    owner, feat, kind, ends = entry
    if owner.lower() != doc.FullName.lower():
        raise ValueError(f"Curve {cid} belongs to {owner}, not {doc.FullName}.")
    return feat, kind, ends


def _reg_surface(doc: Any, feat: Any, n_before: int, kind: str) -> dict:
    cons = doc.Constructions
    idx = cons.Count if cons.Count > n_before else 0
    sid = f"S{next(_sids)}"
    _SURFACES[sid] = (doc.FullName, feat, idx, kind)
    return {"surface_id": sid, "kind": kind, **surface_info(feat)}


def surface(doc: Any, sid: str) -> tuple[Any, Any, str]:
    """(feature, construction model re-fetched by index, kind). Handles held across other operations go stale
    (G36): the construction model is fetched fresh here."""
    entry = _SURFACES.get((sid or "").strip().upper())
    if entry is None:
        raise ValueError(f"Unknown surface_id {sid!r}. Surfaces: {list(_SURFACES)}")
    owner, feat, idx, kind = entry
    if owner.lower() != doc.FullName.lower():
        raise ValueError(f"Surface {sid} belongs to {owner}, not {doc.FullName}.")
    cm = doc.Constructions.Item(idx) if idx else None
    return feat, cm, kind


def registry(doc: Any) -> dict:
    out = {"curves": [], "surfaces": []}
    for cid, (owner, feat, kind, ends) in _CURVES.items():
        if owner.lower() == doc.FullName.lower():
            out["curves"].append({"curve_id": cid, "kind": kind, "start_mm": mm(ends[0]), "end_mm": mm(ends[1])})
    for sid, (owner, feat, idx, kind) in _SURFACES.items():
        if owner.lower() == doc.FullName.lower():
            out["surfaces"].append({"surface_id": sid, "kind": kind, **(safe(lambda: surface_info(feat)) or {})})
    return out


# ---------- geometry read ----------
def surface_info(feat: Any) -> dict:
    fs = feat.Faces(1)
    faces = [fs.Item(i) for i in range(1, fs.Count + 1)]
    out: dict = {"faces": len(faces), "area_mm2": round(sum(f.Area for f in faces) * 1e6, 1)}
    n = safe(lambda: normal_at_middle(faces[0]))
    if n:
        out["point_mm"], out["normal"] = n
    lo = hi = None
    for f in faces:
        r = safe(lambda f=f: f.GetRange([0.0] * 3, [0.0] * 3))
        if r:
            lo = [min(a, b) for a, b in zip(lo, r[0])] if lo else list(r[0])
            hi = [max(a, b) for a, b in zip(hi, r[1])] if hi else list(r[1])
    if lo:
        out["range_mm"] = [mm(lo), mm(hi)]
    return out


def normal_at_middle(face: Any) -> tuple[list[float], list[float]]:
    """(point mm, unit normal) at the middle of the face's parameter range (G36: the Subtract side reference)."""
    lo, hi = face.GetParamRange([0.0] * 2, [0.0] * 2)[:2]
    mid = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2]
    pt = face.GetPointAtParam(1, mid, [0.0] * 3)
    pt = pt[-1] if isinstance(pt[0], (tuple, list)) else pt
    nm = face.GetNormal(1, mid, [0.0] * 3)
    nm = nm[-1] if isinstance(nm[0], (tuple, list)) else nm
    return mm(pt), [round(float(v), 4) for v in nm]


# ---------- curves ----------
def curve_3d(doc: Any, pts_m: list[list[float]]) -> dict:
    """Smooth 3D curve through points (KeyPointCurve, G35/G37)."""
    n = len(pts_m)
    if n < 2:
        raise ValueError("a 3D curve needs at least 2 points")
    res = doc.Constructions.KeyPointCurves.AddEx(n, [0] * n, [None] * n, [0] * n, [c for p in pts_m for c in p], 1, 1)
    return _reg_curve(doc, _first(res), "curve_3d")


VIEW_AXES = {"top": (0, 1), "front": (0, 2), "right": (1, 2)}   # 2D points per view = these model axes


def view_spline(doc: Any, view: str, pts2_m: list[list[float]]) -> Any:
    """Open smooth spline on a base plane (offset 0) through points given in the view's MODEL axes
    (top: x, y; front: x, z; right: y, z). Returns the validated profile."""
    key = (view or "").strip().lower()
    if key not in VIEW_AXES:
        raise ValueError("view must be top, front or right")
    rp, _ = part.resolve_plane(doc, key, 0.0)
    fr = part.plane_frame(doc, rp)
    o, sx, sy = [c / 1000 for c in fr["origin_mm"]], fr["sketch_x"], fr["sketch_y"]
    ia, ib = VIEW_AXES[key]
    uv = []
    for a, b in pts2_m:
        p = list(o)
        p[ia], p[ib] = a, b
        uv.append((sum((p[i] - o[i]) * sx[i] for i in range(3)), sum((p[i] - o[i]) * sy[i] for i in range(3))))
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    prof.BSplineCurves2d.AddByPoints(4, len(uv), [v for q in uv for v in q])
    if prof.End(0) != 0:
        raise RuntimeError(f"the {key}-view spline did not validate")
    safe(lambda: setattr(prof, "Visible", False))
    return prof


def cross_curve(doc: Any, view1: str, pts1_m: list, view2: str, pts2_m: list) -> dict:
    """3D curve from two views of it (G37: = SolidWorks projected curve): the view-1 outline lifted onto the
    view-2 outline. The two outlines must overlap along their shared axis."""
    if view1 == view2:
        raise ValueError("cross_curve needs two different views")
    p1, p2 = view_spline(doc, view1, pts1_m), view_spline(doc, view2, pts2_m)
    cc = _first(doc.Constructions.CrossCurves.Add(1, [p1], 1, [p2]))
    if safe(lambda: cc.Edges(1).Count, 0) < 1:
        raise RuntimeError("cross curve made no geometry: do the two outlines overlap along their shared axis?")
    return _reg_curve(doc, cc, "cross_curve")


def _edge(feat: Any) -> Any:
    return feat.Edges(1).Item(1)


# ---------- surfaces ----------
def surface_patch(doc: Any, boundary: list[str], guides: list[str] | None = None) -> dict:
    """Bounded surface (Surface by Boundaries) from 3+ curves forming a closed loop (corners must meet), optional
    guide wires steering the inside (a crown through a middle curve). Natural edges = 1 face (G37)."""
    if len(boundary) < 3:
        raise ValueError("a patch needs at least 3 boundary curves (a closed loop)")
    feats = [curve(doc, c) for c in boundary]
    # the loop must close: every curve shares an end with the next one (0.01 mm)
    gaps = []
    for i, (_, _, e1) in enumerate(feats):
        _, _, e2 = feats[(i + 1) % len(feats)]
        d = min(math.dist(p, q) for p in e1 for q in e2)
        if d > 1e-5:
            gaps.append(f"{boundary[i]} -> {boundary[(i + 1) % len(feats)]}: {d * 1000:.3f} mm")
    if gaps:
        raise ValueError("boundary curves do not meet at their ends (give corner points exactly the same): "
                         + "; ".join(gaps))
    edges = [_edge(f) for f, _, _ in feats]
    cons = doc.Constructions
    n0 = cons.Count
    if guides:
        gedges = [_edge(curve(doc, g)[0]) for g in guides]
        f = _first(cons.SurfaceByBoundaries.Add3(len(edges), edges, 0, [], [], 0, [], len(gedges), gedges, False, 0))
    else:
        f = _first(cons.SurfaceByBoundaries.Add(len(edges), edges))
    return _reg_surface(doc, f, n0, "patch")


def extrude_surface(doc: Any, profile_id: str, distance_m: float, direction: str = "normal") -> dict:
    """Surface swept straight from a sketch profile (outline walls, a tube around a plan outline)."""
    entry = part._PROFILES.get(profile_id)
    if entry is None:
        raise ValueError(f"Unknown profile_id {profile_id!r}. Open profiles: {list(part._PROFILES)}")
    owner, prof = entry
    if owner.lower() != doc.FullName.lower():
        raise ValueError(f"Profile {profile_id} belongs to {owner}, not {doc.FullName}.")
    side = {"normal": part.igRight, "reverse": part.igLeft, "symmetric": part.igSymmetric}.get(direction)
    if side is None:
        raise ValueError("direction must be normal, reverse or symmetric")
    cons = doc.Constructions
    n0 = cons.Count
    f = _first(cons.ExtrudedSurfaces.AddFinite(1, [prof], side, distance_m, False))
    del part._PROFILES[profile_id]
    return _reg_surface(doc, f, n0, "extruded")


def _plane_through(doc: Any, base: str, axis: int, value_m: float):
    v = value_m * 1000
    for off in (v, -v):
        rp, _ = part.resolve_plane(doc, base, off)
        fr = part.plane_frame(doc, rp)
        if abs(fr["origin_mm"][axis] - v) < 1e-3:
            return rp, fr
    raise RuntimeError(f"no {base} plane through {v:.3f} mm")


_PLANE_NORMAL_AXIS = {"right": 0, "front": 1, "top": 2}


def _section(doc: Any, pts_m: list, base: str, split_m: list) -> tuple[Any, Any]:
    """Open spline through 3D points lying in a base-parallel plane, split at the guide ends (G35: in order along
    the curve, snapped to the fitted points) -> (Curves, origin vertex) taken immediately."""
    axis = _PLANE_NORMAL_AXIS[base]
    vals = {round(p[axis], 6) for p in pts_m}
    if len(vals) != 1:
        raise ValueError(f"a {base} section's points must share coordinate {'xyz'[axis]} (got {sorted(vals)})")
    rp, fr = _plane_through(doc, base, axis, pts_m[0][axis])
    o, sx, sy = fr["origin_mm"], fr["sketch_x"], fr["sketch_y"]

    def to_uv(p):
        return (sum((p[i] * 1000 - o[i]) * sx[i] for i in range(3)) / 1000,
                sum((p[i] * 1000 - o[i]) * sy[i] for i in range(3)) / 1000)
    uv = [to_uv(p) for p in pts_m]
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    curves = prof.BSplineCurves2d
    curves.AddByPoints(4, len(uv), [v for q in uv for v in q])

    def snapped(q):
        i = min(range(len(uv)), key=lambda j: (uv[j][0] - q[0]) ** 2 + (uv[j][1] - q[1]) ** 2)
        return (i, uv[i]) if math.dist(uv[i], q) < 1e-5 else (i, q)
    for u, v in [q for _, q in sorted(snapped(to_uv(sp)) for sp in split_m)]:
        if min((u - a) ** 2 + (v - b) ** 2 for a, b in (uv[0], uv[-1])) < 1e-10:
            continue
        for k in range(curves.Count, 0, -1):
            try:
                curves.Item(k).SplitAtPoint(u, v)
                break
            except Exception:  # noqa: BLE001 - the point is not on this piece
                continue
    if prof.End(0) != 0:
        raise RuntimeError("section profile did not validate")
    return prof.CurveBody.Curves, prof.CurveBody.CurveVertices.Item(1)


def skin_surface(doc: Any, sections: list[tuple[str, list]], guides_m: list[list]) -> dict:
    """BlueSurf through 2 sections + 3D guide curves (G35: guides FIRST, then fresh sections, then the surface;
    each guide must start on section 1 and end on section 2 at exactly one of the section points)."""
    if len(sections) != 2:
        raise ValueError("guides work with exactly 2 sections; leave them out for a skin through more")
    for base, pts in sections:                               # everything is looked at before anything is drawn
        axis = _PLANE_NORMAL_AXIS[base]
        if len({round(p[axis], 6) for p in pts}) != 1:
            raise ValueError(f"a {base} section's points must share coordinate {'xyz'[axis]} (got {sorted({round(p[axis] * 1000, 3) for p in pts})} mm)")
    for k, g in enumerate(guides_m):
        for q, (_, pts), n in ((g[:1], sections[0], 1), (g[-1:], sections[1], 2)):
            if len(g) < 2 or min(math.dist(q[0], p) for p in pts) > 1e-5:
                raise ValueError(f"guide {k}: it must run from a point of section 1 to a point of section 2; its {'start' if n == 1 else 'end'} "
                                 f"is no point of section {n}")
    cons = doc.Constructions
    n0 = cons.Count
    guides = [_first(cons.KeyPointCurves.AddEx(len(g), [0] * len(g), [None] * len(g), [0] * len(g),
                                              [c for p in g for c in p], 1, 1)).Edges(1) for g in guides_m]
    ends = [[g[0] for g in guides_m], [g[-1] for g in guides_m]]
    secs = [_section(doc, pts, base, ends[k]) for k, (base, pts) in enumerate(sections)]
    res = cons.BlueSurfs.Add(2, [s[0] for s in secs], [s[1] for s in secs], igNatural, 0.0, igNatural, 0.0,
                             len(guides), guides if guides else [None] * 2, igNatural, 0.0, igNatural, 0.0,
                             False, False)
    return _reg_surface(doc, _first(res), n0, "skin")


def hide_curves(doc: Any) -> int:
    """Hide this part's registered curves (their outlines clutter the finished solid)."""
    n = 0
    for owner, feat, _, _ in _CURVES.values():
        if owner.lower() == doc.FullName.lower() and safe(lambda feat=feat: setattr(feat, "Visible", False)
                                                          or True):
            n += 1
    return n


# ---------- to a solid ----------
def _solids(doc: Any) -> list[tuple[int, Any]]:
    cons = doc.Constructions
    out = []
    for i in range(1, cons.Count + 1):
        b = safe(lambda i=i: cons.Item(i).Body)
        if b is not None and safe(lambda b=b: b.IsSolid):
            out.append((i, b))
    return out


def surfaces_to_solid(doc: Any, sids: list[str], name: str, method: str = "intersect") -> dict:
    """intersect: OVERSIZED crossing surfaces trimmed against each other into one closed solid (G37 auto trim);
    stitch: a CLOSED set of surfaces sharing their edges exactly. The solid becomes a named design body."""
    items = [surface(doc, s) for s in sids]
    if any(cm is None for _, cm, _ in items):
        raise ValueError("a surface has no construction body to use")
    bodies = [cm.Body for _, cm, _ in items]
    before = {i for i, _ in _solids(doc)}
    cons = doc.Constructions
    if method == "intersect":
        _first(items[-1][1].IntersectSurfaces.AddByAutoTrim(len(bodies), bodies, False, True, True, 1e-5))
    elif method == "stitch":
        _first(cons.StitchSurfaces.Add(len(bodies), bodies, True, 1e-5))
    else:
        raise ValueError("method must be intersect or stitch")
    new = [(i, b) for i, b in _solids(doc) if i not in before]
    if not new:
        raise RuntimeError(f"{method} made no closed solid: the surfaces must enclose a volume "
                           + ("(each crossing the others completely)" if method == "intersect"
                              else "(edges meeting exactly, no gaps)"))
    names_before = {safe(lambda i=i: doc.Models.Item(i).BodyName) for i in range(1, doc.Models.Count + 1)}
    doc.Models.ToggleToDesigns.Add(1, [new[-1][1]])
    models = [doc.Models.Item(i) for i in range(1, doc.Models.Count + 1)
              if safe(lambda i=i: doc.Models.Item(i).BodyName) not in names_before]
    if len(models) != 1:
        raise RuntimeError(f"expected one new design body, got {len(models)}")
    m = models[0]
    m.BodyName = name
    drop_key(doc)
    m = part._model_named(doc, name)
    for feat, _, _ in items:
        safe(lambda feat=feat: setattr(feat, "Visible", False))
    hide_curves(doc)
    lo, hi = part.body_range(m.Body)
    return {"design_body": {"name": name, "volume_mm3": round(part.body_volume(m.Body) * 1e9, 1), "box_mm": [mm(lo), mm(hi)],
                            "faces": safe(lambda: m.Body.Faces(1).Count)}, "method": method}


def drop_key(doc: Any) -> None:
    """The helper body of spline_surface goes as soon as there is another one."""
    names = [m.BodyName for m in part._design_models(doc, every=True)]
    if KEY in names and len(names) > 1:
        from .design import delete_body
        n = doc.Models.Count
        delete_body(doc, KEY, False)
        part.models_gone(doc, n - doc.Models.Count)


def cut_with_surface(doc: Any, body: str, sid: str, remove_toward: list[float]) -> dict:
    """Remove the part of a design body on one side of a surface (G36: Subtract with a surface tool; the surface
    must cross the body completely). remove_toward = a direction: the side the surface normal points to is removed
    when the normal leans that way."""
    m = part._model_named(doc, body)
    feat, cm, _ = surface(doc, sid)
    if cm is None:
        raise ValueError(f"surface {sid} has no construction body")
    _, nrm = normal_at_middle(feat.Faces(1).Item(1))
    dot = sum(a * b for a, b in zip(nrm, remove_toward))
    if abs(dot) < 1e-3:
        raise ValueError(f"remove_toward is parallel to the surface (normal {nrm}): give a direction across it")
    side = 1 if dot > 0 else 2
    vol0 = part.body_volume(m.Body)
    m.Subtracts.Add(1, [m.Body], 1, [cm.Body], [side], 0, 0)
    m2 = part._model_named(doc, body)
    vol1 = part.body_volume(m2.Body)
    safe(lambda: setattr(feat, "Visible", False))
    hide_curves(doc)
    return {"body": body, "removed_mm3": round((vol0 - vol1) * 1e9, 1), "volume_after_mm3": round(vol1 * 1e9, 1),
            "surface_normal": nrm, "removed_side": "normal" if side == 1 else "opposite"}


# ---------- revolved / copied surfaces (2026-12-13, explore/surf2_spike.py, G73) ----------
# Constructions.RevolvedSurfaces.AddFinite(1, [open profile with SetAxisOfRevolution], axis, 2, angle rad, False):
# exact (a 50 mm cone line: area 10995.6 mm2). AddFiniteSync -> E_NOINTERFACE, nothing. CopySurfaces.Add(n, [faces],
# False, False) copies body faces as a surface. OffsetSurfaces.Add -> E_INVALIDARG with every form tried (not offered).
def revolve_surface(doc: Any, plane: str, pts_mm: list[list[float]], axis_mm: list[list[float]], angle_deg: float,
                    offset_mm: float = 0.0) -> dict:
    if len(pts_mm or []) < 2:
        raise ValueError("points needs at least 2 [a, b] points (an open polyline).")
    if len(axis_mm or []) != 2:
        raise ValueError("axis needs two [a, b] points.")
    if not 0 < float(angle_deg) <= 360:
        raise ValueError("angle_deg must be in (0, 360].")
    rp, _ = part.resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    k = 1 / 1000
    lines = [prof.Lines2d.AddBy2Points(a[0] * k, a[1] * k, b[0] * k, b[1] * k) for a, b in zip(pts_mm, pts_mm[1:])]
    for a, b in zip(lines, lines[1:]):
        prof.Relations2d.AddKeypoint(a, part.igLineEnd, b, part.igLineStart)
    (a0, a1) = axis_mm
    ax = prof.SetAxisOfRevolution(prof.Lines2d.AddBy2Points(a0[0] * k, a0[1] * k, a1[0] * k, a1[1] * k))
    if prof.End(0) != 0:
        safe(lambda: setattr(prof, "Visible", False))
        raise RuntimeError("The revolve profile is not a valid open path.")
    n0 = doc.Constructions.Count
    import math
    feat = _first(doc.Constructions.RevolvedSurfaces.AddFinite(1, [prof], ax, 2, math.radians(float(angle_deg)), False))
    safe(lambda: setattr(prof, "Visible", False))
    return _reg_surface(doc, feat, n0, "revolved")


def copy_surface(doc: Any, faces: list[Any]) -> dict:
    n0 = doc.Constructions.Count
    feat = _first(doc.Constructions.CopySurfaces.Add(len(faces), faces, False, False))
    return _reg_surface(doc, feat, n0, "copy")

"""Surfacing helpers proven in explore/surf_skin_spike1..3 (gotchas G29 / G35). Run inside the COM worker.
NEVER Recompute. Callers must check the document is a scratch part first (require_scratch)."""
from __future__ import annotations

from typing import Any

from solid_edge_mcp.se import part
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.core.util import safe

igNatural = 113
DIAG: list = []          # per-call diagnostics (section pieces after splitting ...)


def plane_through(doc: Any, base: str, axis: int, value_mm: float):
    """A base plane offset so that it passes through model coordinate `axis` = value_mm."""
    for off in (value_mm, -value_mm):
        rp, _ = part.resolve_plane(doc, base, off)
        fr = part.plane_frame(doc, rp)
        if abs(fr["origin_mm"][axis] - value_mm) < 1e-3:
            return rp, fr
    raise RuntimeError(f"no {base} plane through {value_mm} mm")


def section_curve(doc: Any, pts_mm: list, plane: list, split_mm: list | None = None):
    """Open B-spline through 3D points lying in a base plane [base, axis, value_mm] -> (Curves, origin vertex),
    taken IMMEDIATELY (later curve creation makes profile handles stale). split_mm: 3D points ON the curve (the
    guide ends) where it is split -> guides meet the section at exact VERTICES (off-centre guide ends that merely
    lay on the spline failed BlueSurf intermittently; the centre one worked by symmetry)."""
    base, axis, value = plane
    rp, fr = plane_through(doc, base, axis, value)
    o, sx, sy = fr["origin_mm"], fr["sketch_x"], fr["sketch_y"]

    def to_uv(p):
        return (sum((p[i] - o[i]) * sx[i] for i in range(3)) / 1000, sum((p[i] - o[i]) * sy[i] for i in range(3)) / 1000)
    uv = [to_uv(p) for p in pts_mm]
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    curves = prof.BSplineCurves2d
    curves.AddByPoints(4, len(uv), [v for q in uv for v in q])
    # split IN ORDER ALONG THE CURVE (nearest section point index): in arbitrary order a split point sometimes
    # fails on EVERY piece although it is exactly a fitted point (V15 rear section); in order each split lands on
    # the last piece and all succeed
    # SNAP each split point onto the nearest fitted point when within 0.01 mm: SplitAtPoint's tolerance is below
    # 0.001 mm (guide ends computed separately and rounded to 0.001 mm failed on every piece)
    def snapped(q):
        i = min(range(len(uv)), key=lambda j: (uv[j][0] - q[0]) ** 2 + (uv[j][1] - q[1]) ** 2)
        return (i, uv[i]) if ((uv[i][0] - q[0]) ** 2 + (uv[i][1] - q[1]) ** 2) ** 0.5 < 1e-5 else (i, q)
    order = [q for _, q in sorted(snapped(to_uv(sp)) for sp in split_mm or [])]
    failed = 0
    for u, v in order:
        if min((u - a) ** 2 + (v - b) ** 2 for a, b in (uv[0], uv[-1])) < 1e-10:
            continue                                   # a curve end is already a vertex
        for k in range(curves.Count, 0, -1):
            try:
                curves.Item(k).SplitAtPoint(u, v)
                break
            except Exception:  # noqa: BLE001  (E_INVALIDARG: the point is not on this piece)
                continue
        else:
            failed += 1
    DIAG.append({"section_pieces": curves.Count, "splits_asked": len(split_mm or []), "splits_failed": failed})
    if prof.End(0) != 0:
        raise RuntimeError("section profile did not validate")
    return prof.CurveBody.Curves, prof.CurveBody.CurveVertices.Item(1)


def keypoint_curve(doc: Any, pts_mm: list):
    n = len(pts_mm)
    res = doc.Constructions.KeyPointCurves.AddEx(n, [0] * n, [None] * n, [0] * n,
                                                 [c / 1000 for p in pts_mm for c in p], 1, 1)
    return res[0] if isinstance(res, tuple) else res


def blue_skin(app: Any, doc: Any, curves: dict):
    """BlueSurf through 2 sections + 3D guides. curves = {"sections": [pts, pts], "planes": [[base, axis, v], ...],
    "guides": [pts, ...]} (mm). Guides FIRST, then sections, then BlueSurf (order matters, G35).
    Returns (feature, construction model of the new surface, area_mm2)."""
    cons = doc.Constructions
    n0 = cons.Count                     # read BEFORE: any call between the sections and BlueSurf can stale them
    gpts = curves.get("guides", [])
    guides = [keypoint_curve(doc, g).Edges(1) for g in gpts]
    ends = [[g[0] for g in gpts], [g[-1] for g in gpts]]
    secs = [section_curve(doc, s, pl, ends[k]) for k, (s, pl) in enumerate(zip(curves["sections"], curves["planes"]))]
    with quiet_alerts(app):
        res = cons.BlueSurfs.Add(2, [s[0] for s in secs], [s[1] for s in secs], igNatural, 0.0, igNatural, 0.0,
                                 len(guides), guides if guides else [None] * 2, igNatural, 0.0, igNatural, 0.0,
                                 False, False)
    f = res[0] if isinstance(res, tuple) else res
    cm = cons.Item(cons.Count) if cons.Count > n0 else None
    fs = f.Faces(1)
    area = sum(fs.Item(i).Area for i in range(1, fs.Count + 1)) * 1e6
    return f, cm, area


def split_by_surface(doc: Any, body_name: str, surface_cm: Any) -> dict:
    """Split a design body by a construction surface (multiple design bodies option). Returns the bodies after."""
    m = part._model_named(doc, body_name)
    m.Splits.Add(1, [m.Body], 1, [surface_cm.Body], 0, 0)
    return bodies(doc)


def bodies(doc: Any) -> dict:
    out = {}
    for i in range(1, doc.Models.Count + 1):
        m = doc.Models.Item(i)
        name = safe(lambda: m.BodyName) or f"model{i}"
        b = safe(lambda: m.Body)
        if b is None:
            continue
        rng = safe(lambda: b.GetExactRange([0.0] * 3, [0.0] * 3)) or safe(lambda: b.GetRange([0.0] * 3, [0.0] * 3))
        vol = safe(lambda: b.Volume)
        out[name] = {"volume_mm3": round(vol * 1e9, 0) if vol else None,
                     "min_mm": [round(v * 1000, 1) for v in rng[0]] if rng else None,
                     "max_mm": [round(v * 1000, 1) for v in rng[1]] if rng else None}
    return out

"""Surfacing spike 11: Split / Trim / Extend / Intersection curve / Project curve / Keypoint curve
(NEW scratch part, synchronous). STOPS at the first server exception (G24). NEVER Recompute (G29); deferred
results read after doc.Save(). Calls follow the SE 107 API reference pages (see gotchas G29).
 SP Split block 600x400x300 by an arc surface (Front plane, chord 800 at z 150, sagitta 50, extruded symmetric
    along Y): Model.Splits.Add(1, [block body], 1, [surface body], 0 multiple design bodies, 0) -> 2 bodies,
    bottom = 400 * integral of the arc over x -300..300, top = rest.
 TR Trim: bounded planar surface from 4 sketch lines (400 x 300), trimmed by a D100 sketch circle on the same plane:
    ConstructionModel.TrimSurfaces.Add(1, [circle curve], igTSLeft) -> area 120000 - 7853.98 or 7853.98.
 EX Extend: extruded arc surface (R925, chord 600, 400 high), top arc edge extended 100 tangent-continuous:
    ConstructionModel.ExtendSurfaces.AddEx(1, [edge], 0.1, 3) -> area + arc length x 100.
 IC Intersection curve: arc surface x horizontal bounded plane at z 200 -> arc at z 200, x -300..300, y -50..0.
 PC Project curve: D100 circle on the Front plane at (x 0, z 200) projected onto the arc surface ->
    x -50..50, z 150..250, y -50..-48.65.
 KP Keypoint curve through 4 free space points (igSpacePoint 0, natural ends) -> passes the points.
View fitted after every step. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
R_ARC, CHORD_ARC, SAG_ARC, H_ARC = 925.0, 600.0, 50.0, 400.0
TH_ARC = 2 * math.asin(CHORD_ARC / 2 / R_ARC)


def faces_of(obj) -> list:
    fs = obj.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def area(faces: list) -> float:
    return round(sum(f.Area for f in faces) * 1e6, 3)


def mm_range(obj) -> list | None:
    r = safe(lambda: obj.GetExactRange([0.0] * 3, [0.0] * 3)) or safe(lambda: obj.GetRange([0.0] * 3, [0.0] * 3))
    if not r:
        return None
    return [[round(v * 1000, 2) for v in r[0]], [round(v * 1000, 2) for v in r[1]]]


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike11", ".par")))
    log: dict = {"doc": doc.FullName}
    st: dict = {}

    def cons_with_area(target_mm2: float, tol: float = 1.0):
        """Construction model whose body faces total target_mm2 (newest first)."""
        for i in range(doc.Constructions.Count, 0, -1):
            c = doc.Constructions.Item(i)
            b = safe(lambda: c.Body)
            if b is None:
                continue
            a = safe(lambda: area(faces_of(b)))
            if a is not None and abs(a - target_mm2) < tol:
                return c
        return None

    def new_cons_since(n0: int) -> list:
        return [doc.Constructions.Item(i) for i in range(n0 + 1, doc.Constructions.Count + 1)]

    def bodies() -> dict:
        out = {}
        for m in items(doc.Models):
            b = safe(lambda: m.Body)
            out[safe(lambda: m.BodyName) or "?"] = round(b.Volume * 1e9, 3) if b is not None else None
        return out

    def rect_profile(rp, x0, y0, w, h):
        prof = doc.Sketches.Add().Profiles.Add(rp)
        pts = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
        ln = [prof.Lines2d.AddBy2Points(a[0] / 1000, a[1] / 1000, b[0] / 1000, b[1] / 1000)
              for a, b in zip(pts, pts[1:] + pts[:1])]
        for i, line in enumerate(ln):
            prof.Relations2d.AddKeypoint(line, part.igLineEnd, ln[(i + 1) % 4], part.igLineStart)
        assert prof.End(0) == 0
        return prof

    def curves(prof) -> list:
        cs = prof.CurveBody.Curves
        return [cs.Item(i) for i in range(1, cs.Count + 1)]

    def bounded_from(prof):
        res = doc.Constructions.SurfaceByBoundaries.Add(4, curves(prof))
        return res[0] if isinstance(res, tuple) else res

    def arc_surface(y_shift: float = 0.0):
        prof = doc.ProfileSets.Add().Profiles.Add(part.resolve_plane(doc, "top")[0])
        prof.Arcs2d.AddByCenterStartEnd(0.0, (y_shift + R_ARC - SAG_ARC) / 1000, -CHORD_ARC / 2000, y_shift / 1000,
                                        CHORD_ARC / 2000, y_shift / 1000)
        assert prof.End(0) == 0
        return doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igRight, H_ARC / 1000, False)

    def step(label: str, fn) -> bool:
        try:
            with quiet_alerts(app):
                rec = {"ok": True, **(fn() or {})}
        except Exception as e:  # noqa: BLE001
            rec = {"ok": False, "error": repr(e)[:300]}
        log[label] = rec
        se_doc.fit_view(doc)
        return "server threw" not in rec.get("error", "").lower()

    # ---- SP: split a block by an arc surface
    def sp():
        design.add_panels(doc, [{"name": "BLOCK", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400,
                                 "height": 300}])
        m = part._model_named(doc, "BLOCK")
        r = (400 ** 2 + 50 ** 2) / (2 * 50)
        zc = 150 + 50 - r
        prof = doc.ProfileSets.Add().Profiles.Add(part.resolve_plane(doc, "front")[0])
        prof.Arcs2d.AddByCenterStartEnd(0.0, zc / 1000, 0.4, 0.15, -0.4, 0.15)
        assert prof.End(0) == 0
        n0 = doc.Constructions.Count
        doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igSymmetric, 1.0, False)
        cm = new_cons_since(n0)[-1]
        split = m.Splits.Add(1, [m.Body], 1, [cm.Body], 0, 0)
        before_save = bodies()
        doc.Save()
        after = bodies()

        def F(x):
            return (x * math.sqrt(r * r - x * x) + r * r * math.asin(x / r)) / 2

        bottom = 400 * (F(300) - F(-300) + zc * 600)
        safe(lambda: setattr(cm, "Visible", False))
        return {"split_feature": safe(lambda: split.Name), "mode": safe(lambda: split.ModelingModeType),
                "bodies_before_save": before_save, "bodies_after_save": after,
                "expected_bottom": round(bottom, 3), "expected_top": round(72e6 - bottom, 3),
                "sum_after": round(sum(v for v in after.values() if v), 3)}

    # ---- TR: trim a planar bounded surface with a circle
    def tr():
        rp = part.resolve_plane(doc, "top")[0]
        rect = rect_profile(rp, 1000, 0, 400, 300)
        n0 = doc.Constructions.Count
        bs = bounded_from(rect)
        cm = new_cons_since(n0)[-1] if doc.Constructions.Count > n0 else cons_with_area(120000.0)
        a0 = area(faces_of(cm.Body))
        circ = doc.Sketches.Add().Profiles.Add(rp)
        circ.Circles2d.AddByCenterRadius(1.2, 0.15, 0.05)
        assert circ.End(0) == 0
        t = cm.TrimSurfaces.Add(1, curves(circ), 1)  # igTSLeft
        t = t[0] if isinstance(t, tuple) else t
        a1 = area(faces_of(cm.Body))
        return {"bounded_feature": safe(lambda: bs.Name), "area_before": a0, "trim_feature": safe(lambda: t.Name),
                "trim_mode": safe(lambda: t.ModelingModeType), "area_after": a1,
                "expected_hole": round(120000 - math.pi * 50 ** 2, 3), "expected_disc": round(math.pi * 50 ** 2, 3)}

    # ---- EX: extend the top edge of an arc surface
    def ex():
        n0 = doc.Constructions.Count
        f = arc_surface(y_shift=-1000.0)
        st["arc"] = f
        cm = new_cons_since(n0)[-1]
        st["arc_cm"] = cm
        a0 = area(faces_of(cm.Body))
        top = [e for e in (f.Edges(1).Item(i) for i in range(1, f.Edges(1).Count + 1))
               if all(abs(v - H_ARC / 1000) < 1e-6 for v in (e.GetRange([0.0] * 3, [0.0] * 3)[0][2],
                                                             e.GetRange([0.0] * 3, [0.0] * 3)[1][2]))]
        x = cm.ExtendSurfaces.AddEx(len(top), top, 0.1, 3)  # igESLinearTangentContinuous
        x = x[0] if isinstance(x, tuple) else x
        a1 = area(faces_of(cm.Body))
        return {"top_edges": len(top), "area_before": a0, "expected_before": round(R_ARC * TH_ARC * H_ARC, 3),
                "extend_feature": safe(lambda: x.Name), "extend_mode": safe(lambda: x.ModelingModeType),
                "area_after": a1, "expected_after": round(R_ARC * TH_ARC * (H_ARC + 100), 3),
                "range_after": mm_range(cm.Body)}

    # ---- IC: intersection of an arc surface and a horizontal plane surface at z 200
    def ic():
        n0 = doc.Constructions.Count
        arc = arc_surface(y_shift=-2000.0)
        rect = rect_profile(part.resolve_plane(doc, "top", 200)[0], -400, -2200, 800, 400)
        plane_s = bounded_from(rect)
        n1 = doc.Constructions.Count
        try:
            c = doc.Constructions.IntersectionCurves.Add(faces_of(arc)[0], faces_of(plane_s)[0])
            how = "single Face objects"
        except Exception as e1:  # noqa: BLE001
            if "server threw" in repr(e1).lower():
                raise
            c = doc.Constructions.IntersectionCurves.Add(arc.Faces(1), plane_s.Faces(1))
            how = f"Faces collections (single faces failed: {repr(e1)[:120]})"
        new = new_cons_since(n1)
        return {"input": how, "feature": safe(lambda: c.Name), "mode": safe(lambda: c.ModelingModeType),
                "new_constructions": len(new), "range_mm": mm_range(new[-1].Body) if new else safe(lambda: c.Range([0.0] * 3, [0.0] * 3)),
                "expected": "z 200, x -300..300, y -2050..-2000", "constructions_before": n0}

    # ---- PC: project a circle onto the arc surface
    def pc():
        arc = st["arc"]  # arc surface from EX (y shift -1000, extended to 500 high)
        front, _ = part.resolve_plane(doc, "front")
        fr = part.plane_frame(doc, front)

        def uv(p):
            d = [(a - b) / 1000 for a, b in zip(p, fr["origin_mm"])]
            return (sum(a * b for a, b in zip(d, fr["sketch_x"])), sum(a * b for a, b in zip(d, fr["sketch_y"])))

        cx, cy = uv([0, 0, 200])
        circ = doc.Sketches.Add().Profiles.Add(front)
        circ.Circles2d.AddByCenterRadius(cx, cy, 0.05)
        assert circ.End(0) == 0
        face = faces_of(st["arc_cm"].Body)[0]
        trail = {}
        for direction in (part.igRight, part.igLeft):
            n1 = doc.Constructions.Count
            try:
                c = doc.Constructions.ProjectCurves.Add(circ.CurveBody.Curves, face, front, direction, 82)
                new = new_cons_since(n1)
                return {"direction": direction, "feature": safe(lambda: c.Name), "mode": safe(lambda: c.ModelingModeType),
                        "range_mm": mm_range(new[-1].Body) if new else None,
                        "expected": "x -50..50, z 150..250, y -1050..-1048.65", "tries": trail}
            except Exception as e:  # noqa: BLE001
                trail[str(direction)] = repr(e)[:160]
                if "server threw" in repr(e).lower():
                    raise
        return {"ok": False, "error": "both directions failed", "tries": trail}

    # ---- KP: keypoint curve through free space points
    def kp():
        pts = [(-300, 3000, 0), (-100, 3050, 100), (100, 3000, 200), (300, 3050, 300)]
        flat = [c / 1000 for p in pts for c in p]
        n1 = doc.Constructions.Count
        c = doc.Constructions.KeyPointCurves.AddEx(4, [0] * 4, [], [0] * 4, flat, 1, 1)
        c = c[0] if isinstance(c, tuple) else c
        new = new_cons_since(n1)
        return {"feature": safe(lambda: c.Name), "mode": safe(lambda: c.ModelingModeType),
                "range_mm": mm_range(new[-1].Body) if new else None,
                "expected": "x -300..300, z 0..300, y about 3000..3050 (may overshoot slightly)"}

    for label, fn in (("SP_split_block_by_surface", sp), ("TR_trim_with_circle", tr), ("EX_extend_top_edge", ex),
                      ("IC_intersection_curve", ic), ("PC_project_circle", pc), ("KP_keypoint_curve", kp)):
        if not step(label, fn):
            log["stopped"] = f"server exception in {label}"
            break
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

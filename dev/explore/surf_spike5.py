"""Surfacing spike 5 (NEW scratch part, synchronous). STOPS at the first server exception (G24 lesson).
NEVER calls Recompute (spike 4: it wipes synchronous geometry). Deferred results are read after doc.Save().
 C2 Bounded surface capping a revolved surface's top circle (Add returns a tuple: [in,out] edge array): area pi r^2.
 RF Replace Face: block 600x400x300, top -> arc surface; Save; volume vs hand calc.
 BL BlueSurf, tangent types igNatural (113), GuideCurves None: Origins = profiles / None / 2D arcs (stop at first ok).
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
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igNatural = 113


def faces_of(f) -> list:
    fs = f.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def edges_of(f) -> list:
    es = f.Edges(1)
    return [es.Item(i) for i in range(1, es.Count + 1)]


def area(f) -> float:
    return round(sum(x.Area for x in faces_of(f)) * 1e6, 3)


def arc_profile(doc, rp, chord: float, sag: float, y0: float = 0.0):
    r = (chord ** 2 / 4 + sag ** 2) / (2 * sag)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    arc = prof.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -chord / 2000, y0 / 1000, chord / 2000, y0 / 1000)
    assert prof.End(0) == 0
    return prof, arc


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike5", ".par")))
    log: dict = {"doc": doc.FullName}

    def step(label: str, fn) -> bool:
        try:
            with quiet_alerts(app):
                rec = {"ok": True, **(fn() or {})}
        except Exception as e:  # noqa: BLE001
            rec = {"ok": False, "error": repr(e)[:300]}
        log[label] = rec
        se_doc.fit_view(doc)
        return "server threw" not in rec.get("error", "").lower()

    def c2():
        front, _ = part.resolve_plane(doc, "front")
        prof = doc.ProfileSets.Add().Profiles.Add(front)
        prof.Lines2d.AddBy2Points(0.9, 0.0, 0.95, 0.3)
        ax = prof.SetAxisOfRevolution(prof.Lines2d.AddBy2Points(0.8, 0.0, 0.8, 0.3))
        assert prof.End(16) == 0
        rev = doc.Constructions.RevolvedSurfaces.AddFinite(1, [prof], ax, part.igRight, 2 * math.pi, False)
        top = [e for e in edges_of(rev)
               if all(abs(v * 1000 - 300) < 1e-3 for v in (e.GetRange([0.0] * 3, [0.0] * 3)[0][2],
                                                            e.GetRange([0.0] * 3, [0.0] * 3)[1][2]))]
        res = doc.Constructions.SurfaceByBoundaries.Add(len(top), top)
        cap = res[0] if isinstance(res, tuple) else res
        return {"top_edges": len(top), "revolved_mode": safe(lambda: rev.ModelingModeType),
                "cap_feature": safe(lambda: cap.Name), "cap_mode": safe(lambda: cap.ModelingModeType),
                "cap_area_mm2": area(cap), "expected_mm2": round(math.pi * 150 ** 2, 3)}

    def rf():
        design.add_panels(doc, [{"name": "BLOCK", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400, "height": 300}])
        m = part._model_named(doc, "BLOCK")
        v0 = m.Body.Volume * 1e9
        chord, sag, ztop = 700.0, 40.0, 300.0
        r = (chord ** 2 / 4 + sag ** 2) / (2 * sag)
        zc = ztop + sag - r
        prof = doc.ProfileSets.Add().Profiles.Add(part.resolve_plane(doc, "front")[0])
        prof.Arcs2d.AddByCenterStartEnd(0.0, zc / 1000, chord / 2000, ztop / 1000, -chord / 2000, ztop / 1000)
        assert prof.End(0) == 0
        surf = doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igSymmetric, 1.0, False)
        topf = design._faces_at(m, 2, ztop)
        rfeat = m.ReplaceFaces.Add(topf[0], faces_of(surf)[0])
        mode0 = safe(lambda: rfeat.ModelingModeType)
        v_before_save = round(part._model_named(doc, "BLOCK").Body.Volume * 1e9, 3)
        doc.Save()
        v_after_save = round(part._model_named(doc, "BLOCK").Body.Volume * 1e9, 3)

        def F(x):
            return (x * math.sqrt(r * r - x * x) + r * r * math.asin(x / r)) / 2

        exp = v0 + 400 * (F(300) - F(-300) - 600 * (ztop - zc))
        return {"replace_mode_at_creation": mode0, "replace_mode_after_save": safe(lambda: rfeat.ModelingModeType),
                "volume_before_save": v_before_save, "volume_after_save": v_after_save, "expected": round(exp, 3)}

    def bl(kind: str, y0: float):
        def fn():
            p1, a1 = arc_profile(doc, part.resolve_plane(doc, "top")[0], 600, 50, y0)
            p2, a2 = arc_profile(doc, part.resolve_plane(doc, "top", 400)[0], 600, 100, y0)
            origins = {"profiles": [p1, p2], "none": None, "arcs2d": [a1, a2]}[kind]
            res = doc.Constructions.BlueSurfs.Add(2, [p1, p2], origins, igNatural, 0.0, igNatural, 0.0, 0, None,
                                                  igNatural, 0.0, igNatural, 0.0, False, False)
            f = res[0] if isinstance(res, tuple) else res
            return {"feature": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType), "area_mm2": area(f)}
        return fn

    plan = [("C2_bounded_cap", c2), ("RF_replace_face_then_save", rf),
            ("BL1_origins_profiles", bl("profiles", -1000.0)), ("BL2_origins_none", bl("none", -2000.0)),
            ("BL3_origins_arcs2d", bl("arcs2d", -3000.0))]
    for label, fn in plan:
        if not step(label, fn):
            log["stopped"] = f"server exception in {label}"
            break
        if label.startswith("BL") and log[label].get("ok"):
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

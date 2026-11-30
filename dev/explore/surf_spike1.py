"""Surfacing spike 1 (NEW scratch part, synchronous). STOPS at the first server exception (G24 lesson).
 S1 Extruded surface: open arc in plan (Top plane, chord 600, sagitta 50 -> R 925, bulging to -Y), 400 up.
    Area = R * theta * 400.
 S2 Thicken S1 into a NEW design body "CURVED FRONT" (AddBody + Models.AddThickenFeature), 19 mm.
    Volume = theta/2 * ((R+t)^2 - R^2) * H (away from the arc center) or theta/2 * (R^2 - (R-t)^2) * H.
 S3 Revolved surface (AddFiniteSync): line r 100 -> 150 over z 0 -> 300 (Front plane) about a vertical axis, 360.
    Area = pi * (r1 + r2) * slant.
 S4 Thicken S3 into a NEW body "SHADE", 3 mm: Pappus on the t x slant strip (both sides computed).
 S5 Offset surface of the S1 face by 25 mm: area = (R +/- 25) * theta * 400.
Per step: ok / raw error, feature ModelingModeType, doc.ModelingMode, areas / volumes vs hand calc.
The view is fitted after every step (user request). Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
VT = pythoncom
R, CHORD, SAG, H, T1 = 925.0, 600.0, 50.0, 400.0, 19.0
THETA = 2 * math.asin(CHORD / 2 / R)
X_AXIS, R1, R2, ZH, T2 = 800.0, 100.0, 150.0, 300.0, 3.0


def darr(objs: list) -> list:
    """Params typed (24585) = SAFEARRAY(IDispatch) byref: pywin32 builds the array from a PLAIN list.
    A VARIANT wrapper is rejected here ('Objects for SAFEARRAYS must be sequences'); VARIANT is only for
    params declared as VARIANT (12), like AddLoftedProtrusion's."""
    return list(objs)


def faces_of(feature) -> list:
    fs = feature.Faces(1)  # igQueryAll
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def area_mm2(faces: list) -> float:
    return sum(fc.Area for fc in faces) * 1e6


def rng(obj) -> list | None:
    r = safe(lambda: obj.Range([0.0] * 3, [0.0] * 3))  # [in,out] arrays must be seeded
    if not r:
        return None
    return [[round(v * 1000, 3) for v in r[0]], [round(v * 1000, 3) for v in r[1]]]


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike1", ".par")))
    log: dict = {"doc": doc.FullName}
    state: dict = {}

    def step(label: str, fn) -> bool:
        n0 = doc.Constructions.Count
        try:
            with quiet_alerts(app):
                rec = fn() or {}
            rec = {"ok": True, **rec}
        except Exception as e:  # noqa: BLE001
            rec = {"ok": False, "error": repr(e)[:300]}
        rec.update({"doc_modeling_mode": safe(lambda: doc.ModelingMode),
                    "constructions": f"{n0} -> {safe(lambda: doc.Constructions.Count)}"})
        log[label] = rec
        se_doc.fit_view(doc)
        return "server threw" not in rec.get("error", "").lower()

    def s1():
        top, _ = part.resolve_plane(doc, "top")
        prof = doc.ProfileSets.Add().Profiles.Add(top)
        prof.Arcs2d.AddByCenterStartEnd(0.0, (R - SAG) / 1000, -CHORD / 2000, 0.0, CHORD / 2000, 0.0)
        st = prof.End(0)
        f = doc.Constructions.ExtrudedSurfaces.AddFinite(1, darr([prof]), part.igRight, H / 1000, False)
        state["s1"], state["s1_prof"] = f, prof
        fcs = faces_of(f)
        return {"profile_end": st, "feature": safe(lambda: f.Name), "modeling_mode_type": safe(lambda: f.ModelingModeType),
                "faces": len(fcs), "area_mm2": round(area_mm2(fcs), 3), "expected_mm2": round(R * THETA * H, 3),
                "range_mm": rng(f)}

    def s2():
        face = faces_of(state["s1"])[0]
        doc.Models.AddBody(1, "CURVED FRONT")
        m = doc.Models.AddThickenFeature(part.igRight, T1 / 1000, 1, darr([face]))
        box = design._all_boxes(doc).get("CURVED FRONT")
        out_v = THETA / 2 * ((R + T1) ** 2 - R ** 2) * H
        in_v = THETA / 2 * (R ** 2 - (R - T1) ** 2) * H
        return {"returned": safe(lambda: m.BodyName), "volume_mm3": round(box[2], 3) if box else None,
                "expected_away_from_center": round(out_v, 3), "expected_toward_center": round(in_v, 3),
                "box_min": [round(v, 3) for v in box[0]] if box else None,
                "box_max": [round(v, 3) for v in box[1]] if box else None,
                "s1_surface_visible": safe(lambda: state["s1"].Visible),
                "design_bodies": [safe(lambda: x.BodyName) for x in part._design_models(doc)]}

    def s3():
        front, _ = part.resolve_plane(doc, "front")
        prof = doc.ProfileSets.Add().Profiles.Add(front)
        prof.Lines2d.AddBy2Points((X_AXIS + R1) / 1000, 0.0, (X_AXIS + R2) / 1000, ZH / 1000)
        axis = prof.Lines2d.AddBy2Points(X_AXIS / 1000, 0.0, X_AXIS / 1000, ZH / 1000)
        ax = prof.SetAxisOfRevolution(axis)
        st = prof.End(0)
        f = doc.Constructions.RevolvedSurfaces.AddFiniteSync(1, darr([prof]), ax, part.igRight, 2 * math.pi, False)
        state["s3"] = f
        fcs = faces_of(f)
        slant = math.hypot(R2 - R1, ZH)
        return {"profile_end": st, "feature": safe(lambda: f.Name), "modeling_mode_type": safe(lambda: f.ModelingModeType),
                "faces": len(fcs), "area_mm2": round(area_mm2(fcs), 3),
                "expected_mm2": round(math.pi * (R1 + R2) * slant, 3), "range_mm": rng(f)}

    def s4():
        fcs = faces_of(state["s3"])
        doc.Models.AddBody(1, "SHADE")
        doc.Models.AddThickenFeature(part.igRight, T2 / 1000, len(fcs), darr(fcs))
        box = design._all_boxes(doc).get("SHADE")
        slant = math.hypot(R2 - R1, ZH)
        n_r = ZH / slant  # radial component of the outward unit normal of the cone line
        vol = {side: 2 * math.pi * ((R1 + R2) / 2 + sgn * T2 / 2 * n_r) * slant * T2
               for side, sgn in (("outward", 1), ("inward", -1))}
        return {"volume_mm3": round(box[2], 3) if box else None,
                "expected_outward": round(vol["outward"], 3), "expected_inward": round(vol["inward"], 3),
                "box_min": [round(v, 3) for v in box[0]] if box else None,
                "box_max": [round(v, 3) for v in box[1]] if box else None,
                "design_bodies": [safe(lambda: x.BodyName) for x in part._design_models(doc)]}

    def s5():
        face = faces_of(state["s1"])[0]
        f = doc.Constructions.OffsetSurfaces.Add(part.igRight, 25 / 1000, face)
        fcs = faces_of(f)
        return {"feature": safe(lambda: f.Name), "modeling_mode_type": safe(lambda: f.ModelingModeType),
                "area_mm2": round(area_mm2(fcs), 3), "expected_R_plus_25": round((R + 25) * THETA * H, 3),
                "expected_R_minus_25": round((R - 25) * THETA * H, 3), "range_mm": rng(f)}

    for label, fn in (("S1_extruded_surface", s1), ("S2_thicken_new_body", s2), ("S3_revolved_surface_sync", s3),
                      ("S4_thicken_shade", s4), ("S5_offset_surface", s5)):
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

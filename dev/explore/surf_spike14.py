"""Trim the USER's way (2026-11-24 screenshot): target = curved surface, tool = a flat SURFACE crossing it, then pick
the REGION. API: ConstructionModel.TrimSurfaces.AddByPointOnFace (SE 107 example):
    cm = target_feature.Parent; target = [target_feature.Faces(igQueryAll)]; tool = [tool_feature.Faces(igQueryAll)]
    cm.TrimSurfaces.AddByPointOnFace(3, [x, y, z], 3, [0, 0, 1], 1, target, 1, tool)
NEW scratch part. STOPS at the first server exception (G24). NEVER Recompute (G29). Plain data only out of the job.
 R1 arc surface (R925, chord 600, 400 high, bulging to -y) + flat extruded surface at z 300 crossing it;
    region point (0, -50, 350) on the arc ABOVE the flat surface, direction (0, 0, 1) (doc example).
    removed -> area R*theta*300 = 183315.03 ; kept -> R*theta*100 = 61105.01
 R2 if R1 fails: direction (0, 1, 0)
 R3 second fresh pair, region point BELOW (0, -50, 100) -> confirms the remove/keep rule
View fitted after every step. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
R, CHORD, SAG, H, ZCUT = 925.0, 600.0, 50.0, 400.0, 300.0
TH = 2 * math.asin(CHORD / 2 / R)
LOG: dict = {}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike14_trim", ".par")))
    log = LOG
    log["doc"] = doc.FullName
    log["expected_if_removed"] = round(R * TH * ZCUT, 3)
    log["expected_if_kept"] = round(R * TH * (H - ZCUT), 3)
    top = part.resolve_plane(doc, "top")[0]
    front = part.resolve_plane(doc, "front")[0]
    fr = part.plane_frame(doc, front)

    def uv(p_mm):  # model point -> Front-plane sketch coords (m), from the plane's real frame
        d = [(a - b) / 1000 for a, b in zip(p_mm, fr["origin_mm"])]
        return (sum(a * b for a, b in zip(d, fr["sketch_x"])), sum(a * b for a, b in zip(d, fr["sketch_y"])))

    def area_of(feature) -> float | None:
        fs = safe(lambda: feature.Faces(1))
        if fs is None:
            return None
        return safe(lambda: round(sum(fs.Item(i).Area for i in range(1, fs.Count + 1)) * 1e6, 3))

    def pair(x_shift: float):
        """Arc surface (target) + flat surface at z 300 crossing it (tool), shifted along X."""
        prof = doc.ProfileSets.Add().Profiles.Add(top)
        prof.Arcs2d.AddByCenterStartEnd(x_shift / 1000, (R - SAG) / 1000, (x_shift - CHORD / 2) / 1000, 0.0,
                                        (x_shift + CHORD / 2) / 1000, 0.0)
        assert prof.End(0) == 0
        target = doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igRight, H / 1000, False)
        line = doc.ProfileSets.Add().Profiles.Add(front)
        line.Lines2d.AddBy2Points(*uv([x_shift - 400, 0, ZCUT]), *uv([x_shift + 400, 0, ZCUT]))
        assert line.End(0) == 0
        tool = doc.Constructions.ExtrudedSurfaces.AddFinite(1, [line], part.igSymmetric, 0.4, False)
        return target, tool

    def trim(label: str, target, tool, point_mm, direction) -> bool:
        rec: dict = {"point_mm": point_mm, "direction": direction, "area_before": area_of(target)}
        try:
            with quiet_alerts(app):
                cm = target.Parent
                t = cm.TrimSurfaces.AddByPointOnFace(3, [c / 1000 for c in point_mm], 3, list(direction),
                                                     1, [target.Faces(1)], 1, [tool.Faces(1)])
                t = t[0] if isinstance(t, tuple) else t
            rec.update({"ok": True, "feature": safe(lambda: t.Name), "mode": safe(lambda: t.ModelingModeType),
                        "target_area_after": area_of(target), "trim_feature_area": area_of(t),
                        "cm_body_area": safe(lambda: round(sum(cm.Body.Faces(1).Item(i).Area
                                                               for i in range(1, cm.Body.Faces(1).Count + 1)) * 1e6, 3))})
            doc.Save()
            rec.update({"after_save_trim_feature_area": area_of(t),
                        "after_save_cm_body_area": safe(lambda: round(sum(cm.Body.Faces(1).Item(i).Area
                                                                          for i in range(1, cm.Body.Faces(1).Count + 1)) * 1e6, 3)),
                        "tool_still_there_area": area_of(tool)})
        except Exception as e:  # noqa: BLE001
            rec.update({"ok": False, "error": repr(e)[:250]})
        log[label] = rec
        se_doc.fit_view(doc)
        return rec.get("ok", False)

    t1, k1 = pair(0.0)
    ok = trim("R1_point_above_dir_z", t1, k1, [0.0, -50.0, 350.0], (0.0, 0.0, 1.0))
    if not ok and "server threw" not in log["R1_point_above_dir_z"].get("error", "").lower():
        ok = trim("R2_point_above_dir_y", t1, k1, [0.0, -50.0, 350.0], (0.0, 1.0, 0.0))
    if ok:
        t3, k3 = pair(1000.0)
        trim("R3_point_below", t3, k3, [1000.0, -50.0, 100.0],
             (0.0, 0.0, 1.0) if log.get("R1_point_above_dir_z", {}).get("ok") else (0.0, 1.0, 0.0))
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        fut = w.submit(run, retry_busy=False)
        try:
            out = fut.result()
        except Exception as e:  # noqa: BLE001
            out = {"partial_log": LOG, "raw_error": repr(e)}
        print(json.dumps(out, indent=1, default=str))
    finally:
        w.stop()

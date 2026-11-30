"""Subdivision spike 1 (2026-11-28, user: "approach an advanced surfacing method in SE: Subdivision Modeling in the
Surfacing tab"). NEW scratch part, no camera changes. API (makepy Part typelib):
  PartDocument.Constructions.SubdivisionFeatures.AddBox(center[3], dirX[3], dirY[3], dirZ[3], L, W, H, sx, sy, sz)
  SubdivisionFeature.GetSubdivisionBodies() -> (n, cage bodies, subdivision bodies); SetBlendValue(edge, v) (crease)
  ConstructionModel.SyncLinearMove(...) = drag cage faces/edges/vertices; CageScale / CageOffset; lift segments.
Steps (each reports raw results / errors): 1 box cage; 2 bodies (type, volume, faces); 3 drag the top cage face +Z;
4 crease one edge; 5 can it become a DESIGN body (ModelingModeType, toggle)?"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402


def err(e) -> str:
    return repr(e)[:160]


def body_info(b):
    if b is None:
        return None
    out = {}
    for k, fn in (("volume_mm3", lambda: round(b.Volume * 1e9, 1)), ("is_solid", lambda: b.IsSolid),
                  ("faces", lambda: b.Faces(1).Count), ("edges", lambda: b.Edges(1).Count),
                  ("vertices", lambda: b.Vertices.Count), ("type", lambda: b.Type)):
        try:
            out[k] = fn()
        except Exception as e:  # noqa: BLE001
            out[k] = "ERR " + err(e)
    try:
        r = b.GetExactRange([0.0] * 3, [0.0] * 3)
        out["range_mm"] = [round(v * 1000, 2) for v in list(r[0]) + list(r[1])] if isinstance(r, tuple) else str(r)
    except Exception as e:  # noqa: BLE001
        out["range_mm"] = "ERR " + err(e)
    return out


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "subd_spike1", ".par")))
    log: dict = {"doc": doc.FullName}
    subs = doc.Constructions.SubdivisionFeatures
    # 1 box cage 400 x 300 x 200 mm, 2 x 2 x 2 segments, centred at (0, 0, 100)
    try:
        with quiet_alerts(app):
            feat = subs.AddBox([0.0, 0.0, 0.1], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0],
                               0.4, 0.3, 0.2, 2, 2, 2)
        log["1_add_box"] = {"ok": True, "name": safe(lambda: feat.Name), "mode": safe(lambda: feat.ModelingModeType),
                            "status": safe(lambda: feat.Status), "type": safe(lambda: feat.Type),
                            "parent": safe(lambda: type(feat.Parent).__name__ + " " + str(feat.Parent.Name))}
    except Exception as e:  # noqa: BLE001
        log["1_add_box"] = {"ok": False, "error": err(e)}
        return log
    time.sleep(0.5)
    # 2 bodies
    cages, smooth = [], []
    try:
        n, cages, smooth = feat.GetSubdivisionBodies()
        log["2_bodies"] = {"n": n, "cage": [body_info(b) for b in cages], "subdivision": [body_info(b) for b in smooth]}
    except Exception as e:  # noqa: BLE001
        log["2_bodies"] = {"error": err(e)}
    log["2_constructions_count"] = safe(lambda: doc.Constructions.Count)
    log["2_design_models"] = safe(lambda: doc.Models.Count)
    # 3 drag the TOP cage face +Z by 80 mm (find the cage face with the highest centre)
    cm = safe(lambda: feat.Parent)
    try:
        cage = cages[0]
        faces = cage.Faces(1)
        best, best_z = None, -1e9
        for i in range(1, faces.Count + 1):
            f = faces.Item(i)
            r = f.GetRange([0.0] * 3, [0.0] * 3)
            lo, hi = r if isinstance(r, tuple) else (None, None)
            zc = (lo[2] + hi[2]) / 2 if lo else -1e9
            if zc > best_z:
                best, best_z = f, zc
        log["3_cage_faces"] = faces.Count
        v0 = smooth[0].Volume
        with quiet_alerts(app):
            cm.SyncLinearMove(1, [best], 0, 0, None, 0.0, 0.0, best_z, 0.0, 0.0, 1.0, None, 0.08, False, False)
        time.sleep(0.5)
        n, cages, smooth = feat.GetSubdivisionBodies()
        log["3_drag_top_face"] = {"ok": True, "volume_change_mm3": round((smooth[0].Volume - v0) * 1e9, 1),
                                  "subdivision": body_info(smooth[0])}
    except Exception as e:  # noqa: BLE001
        log["3_drag_top_face"] = {"ok": False, "error": err(e)}
    # 4 crease: blend value of one cage edge
    try:
        e0 = cages[0].Edges(1).Item(1)
        before = feat.GetBlendValue(e0)
        with quiet_alerts(app):
            feat.SetBlendValue(e0, 1.0)
        after = feat.GetBlendValue(e0)
        n, cages, smooth = feat.GetSubdivisionBodies()
        log["4_crease"] = {"before": str(before), "after": str(after), "subdivision": body_info(smooth[0])}
    except Exception as e:  # noqa: BLE001
        log["4_crease"] = {"error": err(e)}
    with quiet_alerts(app):
        doc.Save()
    log["5_after_save"] = {"subdivision": body_info(feat.GetSubdivisionBodies()[2][0]) if smooth else None,
                           "design_models": safe(lambda: doc.Models.Count)}
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

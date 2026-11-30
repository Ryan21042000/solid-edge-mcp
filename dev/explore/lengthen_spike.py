"""Lengthen spike (user's ways, 2026-11-24) on a NEW scratch part, Design Intent (live rules) suspended.
CYL  = solid  D4" x 50" along Z at (0, 0),     z 0..50
TUBE = hollow D4"/D3" x 50" along Z at (8", 0), z 0..50
 A) face drag: SyncLinearMove of the TOP end face +5" (and -5" back), each MoveConnectedFace type x precedence
 B) PMI dimension between the two end faces: AddDistanceBetweenObjects, Constraint=True (lock),
    SetPMIEditDirection(1 origin / 2 measured / 3 symmetric), Value = new length -> which end moved?
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
IN = 25.4


def box(doc, name):
    mn, mx, vol = design._box_mm(part._model_named(doc, name))
    return {"z": [round(mn[2] / IN, 4), round(mx[2] / IN, 4)], "len_in": round((mx[2] - mn[2]) / IN, 4),
            "vol_in3": round(vol / IN ** 3, 3)}


def end_faces(doc, name):
    m = part._model_named(doc, name)
    mn, mx, _ = design._box_mm(m)
    return m, design._faces_at(m, 2, mn[2]), design._faces_at(m, 2, mx[2])


def build(doc, name, x_in, inner_d=None):
    part.add_body(doc, name)
    p = part.sketch_circle(doc, "top", x_in * IN, 0, 4 * IN)
    part.extrude(doc, p["profile_id"], 50 * IN, "normal", "add")
    if inner_d:
        p = part.sketch_circle(doc, "top", x_in * IN, 0, inner_d * IN)
        part.extrude(doc, p["profile_id"], None, "normal", "cut", through_all=True, cut_bodies=[name])


def face_drag(doc, name, log):
    res = {}
    for conn in (0, 1, 2):
        for prec in (1, 2):
            m, _bot, top = end_faces(doc, name)
            before = box(doc, name)
            try:
                with quiet_alerts(doc.Application):
                    m.SyncLinearMove(len(top), top, conn, prec, None, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, None,
                                     5 * IN / 1000, False, False)
                res[f"conn{conn}_prec{prec}"] = {"ok": True, "after": box(doc, name)}
                # shrink back so the next variant starts from 50"
                m, _bot, top = end_faces(doc, name)
                with quiet_alerts(doc.Application):
                    m.SyncLinearMove(len(top), top, conn, prec, None, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0, None,
                                     5 * IN / 1000, False, False)
                res[f"conn{conn}_prec{prec}"]["back"] = box(doc, name)
                log[f"A_{name}"] = res
                return  # first working variant is enough
            except Exception as e:  # noqa: BLE001
                res[f"conn{conn}_prec{prec}"] = {"ok": False, "error": repr(e)[:200], "before": before}
    log[f"A_{name}"] = res


def pmi_edit(doc, name, log):
    res = {}
    m, bot, top = end_faces(doc, name)
    mn, mx, _ = design._box_mm(m)
    cx, cy = (mn[0] + mx[0]) / 2000, (mn[1] + mx[1]) / 2000
    try:
        dim = doc.PMI.Dimensions.AddDistanceBetweenObjects(bot[0], cx, cy, mn[2] / 1000, False,
                                                           top[0], cx, cy, mx[2] / 1000, False)
        res["created"] = {"value_in": round(dim.Value * 1000 / IN, 4), "constraint": safe(lambda: dim.Constraint),
                          "status": safe(lambda: dim.StatusOfDimension)}
    except Exception as e:  # noqa: BLE001
        res["create_error"] = repr(e)[:300]
        log[f"B_{name}"] = res
        return
    try:
        dim.Constraint = True
        res["locked"] = {"constraint": safe(lambda: dim.Constraint), "status": safe(lambda: dim.StatusOfDimension)}
    except Exception as e:  # noqa: BLE001
        res["lock_error"] = repr(e)[:200]
    for direction, new_len in ((2, 55), (1, 60), (3, 64)):
        before = box(doc, name)
        try:
            dim.SetPMIEditDirection(direction)
            with quiet_alerts(doc.Application):
                dim.Value = new_len * IN / 1000
            res[f"dir{direction}_to_{new_len}"] = {"before": before, "after": box(doc, name),
                                                   "dim_value_in": round(dim.Value * 1000 / IN, 4)}
        except Exception as e:  # noqa: BLE001
            res[f"dir{direction}_to_{new_len}"] = {"error": repr(e)[:250], "before": before, "after": box(doc, name)}
    log[f"B_{name}"] = res


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "lengthen_spike", ".par")))
    log = {"doc": doc.FullName}
    build(doc, "CYL", 0)
    build(doc, "TUBE", 8, inner_d=3)
    log["start"] = {"CYL": box(doc, "CYL"), "TUBE": box(doc, "TUBE")}
    doc.SuspendLiveRules(True)
    try:
        for name in ("CYL", "TUBE"):
            face_drag(doc, name, log)
        for name in ("CYL", "TUBE"):
            pmi_edit(doc, name, log)
    finally:
        safe(lambda: doc.SuspendLiveRules(False))
    log["final"] = {"CYL": box(doc, "CYL"), "TUBE": box(doc, "TUBE")}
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

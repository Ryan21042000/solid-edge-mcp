"""ONE Thin Wall call per run (no open faces), on a NEW scratch part, to find which bodies the API can shell
(server exceptions accumulate and crashed Solid Edge once, G24: run cases one at a time, stop at the first error).
  box_only        : one box body (add_panels), activated
  box_last        : extruded cylinder first, then box; shell the BOX (last built)
  cyl_not_last    : extruded cylinder first, then box; shell the CYLINDER (not last)
  box_not_last    : box first, then extruded cylinder; shell the BOX (not last)
  via_model1      : like box_not_last but call doc.Models.Item(1).Thinwalls after activating the box
Usage: python explore/thinwall_probe.py <case>"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
CASE = sys.argv[1]
T = 0.01  # 10 mm wall


def cyl(doc, name, x):
    part.add_body(doc, name)
    p = part.sketch_circle(doc, "top", x, 0, 100)
    part.extrude(doc, p["profile_id"], 300, "normal", "add")


def box(doc, name, x):
    design.add_panels(doc, [{"name": name, "x": x, "y": -100, "z": 0, "width": 200, "depth": 200, "height": 300}])


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", f"thinwall_probe_{CASE}", ".par")))
    if CASE == "box_only":
        box(doc, "B", 0)
        target = "B"
    elif CASE in ("box_last", "cyl_not_last"):
        cyl(doc, "C", 0)
        box(doc, "B", 300)
        target = "B" if CASE == "box_last" else "C"
    elif CASE in ("box_not_last", "via_model1"):
        box(doc, "B", 0)
        cyl(doc, "C", 400)
        target = "B"
    elif CASE in ("live_like", "live_like_clear"):   # same layout as tests/live_thin_wall.py
        design.add_panels(doc, [
            {"name": "BOX", "x": -30, "y": 0, "z": 0, "width": 12, "depth": 16, "height": 20},
            {"name": "BOX 2", "x": -14, "y": 0, "z": 0, "width": 12, "depth": 16, "height": 20},
            {"name": "SHELL", "x": 2, "y": 0, "z": 0, "width": 10, "depth": 10, "height": 10},
            {"name": "NEIGHBOR", "x": 30, "y": 0, "z": 0, "width": 4, "depth": 4, "height": 4}], units="in")
        cyl(doc, "POST", 20 * 25.4)
        target = "BOX"
        globals()["T"] = 0.75 * 0.0254
    else:
        raise SystemExit(f"unknown case {CASE}")
    m = part._model_named(doc, target)
    v0 = design._box_mm(m)[2]
    if len(sys.argv) > 2 and sys.argv[2] == "tool":   # run the real design.thin_wall (shell + cut) directly
        out = {"doc": doc.FullName, "case": CASE + "+tool", "vol_before": round(v0, 3)}
        try:
            out["result"] = design.thin_wall(doc, target, 19.05, ["top"])
        except Exception as e:  # noqa: BLE001
            out["error"] = repr(e)[:200]
            out["vol_after"] = round(design._box_mm(part._model_named(doc, target))[2], 3)
        out["features"] = [(f.Name, getattr(f, "Type", None)) for f in doc.DesignEdgebarFeatures]
        with quiet_alerts(app):
            doc.Save()
        return out
    ss = doc.SelectSet
    sel_before = [repr(ss.Item(i))[:70] for i in range(1, ss.Count + 1)]
    if CASE == "live_like_clear":
        ss.RemoveAll()
    m.ActivateBody()
    sel_after_activate = doc.SelectSet.Count
    coll = doc.Models.Item(1).Thinwalls if CASE == "via_model1" else m.Thinwalls
    out = {"doc": doc.FullName, "case": CASE, "target": target, "vol_before": round(v0, 3),
           "select_set_before": sel_before, "select_count_after_activate": sel_after_activate,
           "models": doc.Models.Count, "target_index": [i for i in range(1, doc.Models.Count + 1)
                                                         if doc.Models.Item(i).BodyName == target]}
    try:
        with quiet_alerts(app):
            coll.Add(4, T)
        out["ok"] = True
        out["vol_after"] = round(design._box_mm(part._model_named(doc, target))[2], 3)
        out["changed"] = abs(out["vol_after"] - v0) > 0.01
    except Exception as e:  # noqa: BLE001
        out["ok"] = False
        out["error"] = repr(e)[:200]
    with quiet_alerts(app):
        doc.Save()
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), default=str))
    finally:
        w.stop()

"""Tapped hole spike 5 (NEW scratch part, one hole per attempt, STOPS at a server exception).
Finding (tapped_data_probe2): HoleType 37 is not accepted (reads 36); a SIMPLE hole (33) becomes threaded once
ThreadNominalDiameter is set (ThreadDepthMethod -> 13 finite, default depth 0.0508).
 L1 M6: simple + minor 4.917 / external 6 / desc M6, then ThreadNominalDiameter 0.006, ThreadDepth 0.012; BLIND 15
 L2 same data, THROUGH
 L3 Thread command (Model.Threads.Add) with that data on a plain D4.917 through hole
Modeled diameter from the removed volume (Holes.txt: threaded holes are modeled at the internal minor diameter).
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
T = 18.0
VT = pythoncom
STATUS = {1216476310: "OK", 1216476311: "FAILED", 1216476312: "WARNED"}
FIELDS = ("HoleType", "HoleDiameter", "ThreadMinorDiameter", "ThreadNominalDiameter", "ThreadDescription",
          "ThreadDepthMethod", "ThreadDepth")


def fields(d):
    return {k: safe(lambda: getattr(d, k)) for k in FIELDS} if d is not None else None


def m6(hdc, thread_depth=0.012):
    d = hdc.Add(33, 0.006, ThreadMinorDiameter=0.004917, ThreadExternalDiameter=0.006, ThreadDescription="M6",
                IgnoreSavedDefaultValues=True)
    d.ThreadNominalDiameter = 0.006
    d.ThreadDepth = thread_depth
    return d


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "tapped_spike5", ".par")))
    design.add_panels(doc, [{"name": "PANEL", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400, "height": T}])
    top, _ = part.resolve_plane(doc, "top", T)
    hdc = doc.HoleDataCollection
    log = {"doc": doc.FullName}

    def hole(label, data, x, through, depth_mm=0.0):
        rec = {"data": fields(data)}
        try:
            m = part._model_named(doc, "PANEL")
            prof = doc.ProfileSets.Add().Profiles.Add(top)
            prof.Holes2d.Add(x / 1000, 0.2)
            assert prof.End(1) == 0
            v0 = design._box_mm(m)[2]
            names0 = {safe(lambda: f.Name) for f in items(doc.DesignEdgebarFeatures)}
            with quiet_alerts(app):
                m.Holes.AddSyncMultiBody(1, [prof], part.igLeft, 16 if through else 13,
                                         0.0 if through else depth_mm / 1000, data, 1, [m.Body])
            v1 = design._box_mm(part._model_named(doc, "PANEL"))[2]
            new = [f for f in items(doc.DesignEdgebarFeatures) if safe(lambda: f.Name) not in names0]
            length = T if through else depth_mm
            rec.update({"ok": True, "removed": round(v0 - v1, 3),
                        "modeled_diameter_mm": round(math.sqrt(4 * (v0 - v1) / (math.pi * length)), 4),
                        "feature": [safe(lambda: f.Name) for f in new],
                        "feature_data": fields(safe(lambda: new[0].HoleData)) if new else None})
        except Exception as e:  # noqa: BLE001
            rec.update({"ok": False, "error": repr(e)[:250]})
        log[label] = rec
        return "server threw" not in repr(rec.get("error", "")).lower()

    ok = hole("L1_M6_blind15_thread12", m6(hdc), -200, False, 15.0)
    if ok:
        ok = hole("L2_M6_through", m6(hdc, 0.018), 0, True)
    if ok:
        rec = {}
        try:
            design.add_holes(doc, "PANEL", "top", 4.917, [[200, 200]], through=True)
            m = part._model_named(doc, "PANEL")
            wall = topedge = None
            for fc in design._faces(m):
                mn, mx = fc.GetRange([0.0] * 3, [0.0] * 3)
                ext = [(b - a) * 1000 for a, b in zip(mn, mx)]
                if abs(ext[0] - 4.917) < 0.01 and abs(ext[2] - T) < 0.01 and abs((mn[0] + mx[0]) * 500 - 200) < 0.01:
                    wall = fc
            for e in items(wall.Edges):
                r = e.GetRange([0.0] * 3, [0.0] * 3)
                if abs(r[0][2] * 1000 - T) < 1e-4 and abs(r[1][2] * 1000 - T) < 1e-4:
                    topedge = e
            v0 = design._box_mm(m)[2]
            names0 = {safe(lambda: f.Name) for f in items(doc.DesignEdgebarFeatures)}
            with quiet_alerts(app):
                th = m.Threads.Add(m6(hdc, 0.018), 1, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [wall._oleobj_]),
                                   VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [topedge._oleobj_]))
            v1 = design._box_mm(part._model_named(doc, "PANEL"))[2]
            st = safe(lambda: th.Status)
            rec.update({"ok": True, "volume_change": round(v1 - v0, 4),
                        "new_features": [safe(lambda: f.Name) for f in items(doc.DesignEdgebarFeatures)
                                         if safe(lambda: f.Name) not in names0],
                        "status": STATUS.get(st[0] if isinstance(st, tuple) else st, st)})
        except Exception as e:  # noqa: BLE001
            rec.update({"ok": False, "error": repr(e)[:250]})
        log["L3_Thread_on_plain_hole"] = rec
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

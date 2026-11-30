"""Tapped hole spike 3 on a NEW scratch part (one hole per attempt, STOPS at the first server exception).
 H1 simple-type HoleData (33) carrying M6 thread data -> through hole: modeled diameter? thread kept on the feature?
 H2 plain D4.917 hole (M6 internal minor, Holes.txt) through, then Model.Threads.Add(threadData, 1, [hole wall],
    [top face]) = the Thread command on the hole wall: volume must not change (cosmetic thread), Thread feature OK?
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
T = 18.0
STATUS = {1216476310: "OK", 1216476311: "FAILED", 1216476312: "WARNED"}
FIELDS = ("HoleType", "HoleDiameter", "ThreadMinorDiameter", "ThreadExternalDiameter", "ThreadDescription",
          "ThreadDepthMethod", "ThreadDepth", "ThreadDiameterOption")


def fields(d):
    return {k: safe(lambda: getattr(d, k)) for k in FIELDS} if d is not None else None


def m6(hdc, hole_type=33, dia=0.006):
    return hdc.Add(hole_type, dia, ThreadMinorDiameter=0.004917, ThreadExternalDiameter=0.006,
                   ThreadDescription="M6", IgnoreSavedDefaultValues=True)


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "tapped_spike3", ".par")))
    design.add_panels(doc, [{"name": "PANEL", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400, "height": T}])
    top, _ = part.resolve_plane(doc, "top", T)
    hdc = doc.HoleDataCollection
    log = {"doc": doc.FullName}

    def make_hole(data, x):
        m = part._model_named(doc, "PANEL")
        prof = doc.ProfileSets.Add().Profiles.Add(top)
        prof.Holes2d.Add(x / 1000, 0.2)
        assert prof.End(1) == 0
        v0 = design._box_mm(m)[2]
        names0 = {safe(lambda: f.Name) for f in items(doc.DesignEdgebarFeatures)}
        with quiet_alerts(app):
            m.Holes.AddSyncMultiBody(1, [prof], part.igLeft, 16, 0.0, data, 1, [m.Body])
        v1 = design._box_mm(part._model_named(doc, "PANEL"))[2]
        new = [f for f in items(doc.DesignEdgebarFeatures) if safe(lambda: f.Name) not in names0]
        return v0 - v1, new

    # H1
    try:
        d = m6(hdc)
        removed, new = make_hole(d, -200)
        log["H1_simple_with_M6_data"] = {"data": fields(d), "removed": round(removed, 3),
                                         "modeled_diameter_mm": round(math.sqrt(4 * removed / (math.pi * T)), 4),
                                         "feature": [safe(lambda: f.Name) for f in new],
                                         "feature_data": fields(safe(lambda: new[0].HoleData)) if new else None}
    except Exception as e:  # noqa: BLE001
        log["H1_simple_with_M6_data"] = {"error": repr(e)[:250]}
        if "server threw" in repr(e).lower():
            return log

    # H2: plain minor-diameter hole, then the Thread command on its wall
    try:
        plain = hdc.Add(33, 0.004917, IgnoreSavedDefaultValues=True)
        removed, new = make_hole(plain, 0)
        rec = {"plain_removed": round(removed, 3), "plain_diameter_mm": round(math.sqrt(4 * removed / (math.pi * T)), 4)}
        m = part._model_named(doc, "PANEL")
        wall, topface = None, None
        for fc in design._faces(m):
            mn, mx = fc.GetRange([0.0] * 3, [0.0] * 3)
            ext = [(b - a) * 1000 for a, b in zip(mn, mx)]
            cx = (mn[0] + mx[0]) * 500
            if abs(ext[0] - 4.917) < 0.01 and abs(ext[1] - 4.917) < 0.01 and abs(ext[2] - T) < 0.01 and abs(cx) < 0.01:
                wall = fc
            if abs(ext[2]) < 1e-6 and abs(mn[2] * 1000 - T) < 1e-4:
                topface = fc
        rec["found_wall"] = wall is not None
        v0 = design._box_mm(m)[2]
        names0 = {safe(lambda: f.Name) for f in items(doc.DesignEdgebarFeatures)}
        tdata = m6(hdc)
        with quiet_alerts(app):
            th = m.Threads.Add(tdata, 1, [wall], [topface])
        v1 = design._box_mm(part._model_named(doc, "PANEL"))[2]
        new = [f for f in items(doc.DesignEdgebarFeatures) if safe(lambda: f.Name) not in names0]
        st = safe(lambda: th.Status)
        rec.update({"thread_ok": True, "volume_change": round(v1 - v0, 3), "new_features": [safe(lambda: f.Name) for f in new],
                    "thread_status": STATUS.get(st[0] if isinstance(st, tuple) else st, st),
                    "thread_data": fields(safe(lambda: th.HoleData))})
        log["H2_plain_hole_plus_Thread"] = rec
    except Exception as e:  # noqa: BLE001
        log["H2_plain_hole_plus_Thread"] = {"error": repr(e)[:250]}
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

"""Tapped hole spike 2 on a NEW scratch part (one hole per attempt, STOPS at the first server exception).
 G1 Add(37, 0.006, ThreadMinorDiameter=0.004917, ThreadExternalDiameter=0.006, ThreadDescription="M6",
       IgnoreSavedDefaultValues=True), THROUGH an 18 mm panel
 G2 same + ThreadDepthMethod igFinite 13, ThreadDepth 0.012, BLIND 15
 G3 AddEx(37, Standard="ISO Metric", Size="M6", IgnoreSavedDefaultValues=True), THROUGH
Reports the modeled diameter (from the removed volume) and the created feature's hole data.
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
FIELDS = ("HoleType", "HoleDiameter", "ThreadMinorDiameter", "ThreadExternalDiameter", "ThreadDescription",
          "ThreadDepthMethod", "ThreadDepth", "ThreadDiameterOption", "Standard", "Size")


def fields(d):
    return {k: safe(lambda: getattr(d, k)) for k in FIELDS} if d is not None else None


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "tapped_spike2", ".par")))
    design.add_panels(doc, [{"name": "PANEL", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400, "height": T}])
    top, _ = part.resolve_plane(doc, "top", T)
    hdc = doc.HoleDataCollection
    log = {"doc": doc.FullName}

    def hole(label, make_data, x, through, depth_mm=0.0):
        rec = {}
        try:
            data = make_data()
            rec["data"] = fields(data)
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
                        "new_features": [safe(lambda: f.Name) for f in new],
                        "feature_hole_data": fields(safe(lambda: new[0].HoleData)) if new else None})
        except Exception as e:  # noqa: BLE001
            rec.update({"ok": False, "error": repr(e)[:250]})
        log[label] = rec
        return "server threw" not in repr(rec.get("error", "")).lower()

    def g1():
        return hdc.Add(37, 0.006, ThreadMinorDiameter=0.004917, ThreadExternalDiameter=0.006, ThreadDescription="M6",
                       IgnoreSavedDefaultValues=True)

    def g2():
        return hdc.Add(37, 0.006, ThreadMinorDiameter=0.004917, ThreadExternalDiameter=0.006, ThreadDescription="M6",
                       ThreadDepthMethod=13, ThreadDepth=0.012, IgnoreSavedDefaultValues=True)

    ok = hole("G1_M6_explicit_through", g1, -200, True)
    if ok:
        ok = hole("G2_M6_explicit_blind15_thread12", g2, 0, False, 15.0)
    if ok:
        hole("G3_AddEx_ISO_M6_through", lambda: hdc.AddEx(37, Standard="ISO Metric", Size="M6",
                                                          IgnoreSavedDefaultValues=True), 200, True)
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

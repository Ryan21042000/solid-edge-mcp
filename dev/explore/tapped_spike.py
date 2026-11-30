"""Tapped (threaded) hole spike on a NEW scratch part. STOPS at the first server exception (G24 lesson).
PANEL 600 x 400 x 18. Holes.txt says a threaded hole is modeled at the INTERNAL MINOR diameter (M6 -> 4.917,
1/4-20 UNC -> 0.1959"). Modeled diameter is derived from the removed volume.
 T1 HoleDataCollection.Add(igTappedHole 37, 0.006, ThreadDescription="M6"), through
 T2 Add(37, 0.006) then data.ThreadDataByDescription = "M6"; blind 15, thread depth 12 (ThreadDepthMethod tries)
 T3 1/4-20 UNC through (inch)
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
T = 18.0
FIELDS = ("HoleType", "HoleDiameter", "ThreadMinorDiameter", "ThreadNominalDiameter", "ThreadExternalDiameter",
          "ThreadDescription", "ThreadDepthMethod", "ThreadDepth", "ThreadDiameterOption", "ThreadTapDrillDiameter",
          "ThreadSetting", "Units", "BottomAngle")


def fields(data):
    return {k: safe(lambda: getattr(data, k)) for k in FIELDS}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "tapped_spike", ".par")))
    design.add_panels(doc, [{"name": "PANEL", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400, "height": T}])
    m = part._model_named(doc, "PANEL")
    top, _ = part.resolve_plane(doc, "top", T)
    hdc = doc.HoleDataCollection
    log = {"doc": doc.FullName}

    def hole(label, make_data, x, through, depth_mm=0.0):
        rec = {}
        try:
            data = make_data()
            rec["data_before"] = fields(data)
            prof = doc.ProfileSets.Add().Profiles.Add(top)
            prof.Holes2d.Add(x / 1000, 0.2)
            assert prof.End(1) == 0
            v0 = design._box_mm(m)[2]
            with quiet_alerts(app):
                h = m.Holes.AddSyncMultiBody(1, [prof], part.igLeft, 16 if through else 13,
                                             0.0 if through else depth_mm / 1000, data, 1, [m.Body])
            v1 = design._box_mm(part._model_named(doc, "PANEL"))[2]
            removed = v0 - v1
            length = T if through else depth_mm
            rec.update({"ok": True, "removed": round(removed, 3),
                        "modeled_diameter_mm": round(math.sqrt(4 * removed / (math.pi * length)), 4),
                        "data_after": fields(data),
                        "feature_data": fields(safe(lambda: h.HoleData)) if safe(lambda: h.HoleData) else None})
        except Exception as e:  # noqa: BLE001
            rec.update({"ok": False, "error": repr(e)[:250]})
        log[label] = rec
        return "server threw" not in repr(rec.get("error", "")).lower()

    ok = hole("T1_M6_through_desc", lambda: hdc.Add(37, 0.006, ThreadDescription="M6"), -200, True)

    def t2():
        d = hdc.Add(37, 0.006)
        d.ThreadDataByDescription = "M6"
        safe(lambda: setattr(d, "ThreadDepth", 0.012))
        return d

    if ok:
        ok = hole("T2_M6_blind15_by_description", t2, 0, False, 15.0)
    if ok:
        def t3():
            d = hdc.Add(37, 0.25 * 0.0254)
            d.ThreadDataByDescription = "1/4-20 UNC"
            return d
        hole("T3_quarter20_through", t3, 200, True)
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

"""Step-by-step probe of add_plane on a NEW scratch part: which call raises 0x80010108 (object disconnected)?
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


def run(app):
    require_no_teamcenter_mode(app)
    log = {}

    def step(label, fn):
        try:
            r = fn()
            log[label] = {"ok": True, "ret": repr(r)[:160]}
            return r
        except Exception as e:  # noqa: BLE001
            log[label] = {"ok": False, "error": repr(e)[:300]}
            return None

    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "plane_frame_probe", ".par")))
    base = step("resolve front", lambda: part.resolve_plane(doc, "front", 0.0)[0])
    step("front normal", lambda: base.GetNormal([0.0] * 3))
    rp = step("sketch_plane tilted", lambda: part.sketch_plane(doc, "front", -380.0, 10.0, "x", 0.0)[0])
    step("tilted normal", lambda: rp.GetNormal([0.0] * 3))
    pset = step("ProfileSets.Add", lambda: doc.ProfileSets.Add())
    prof = step("Profiles.Add(rp)", lambda: pset.Profiles.Add(rp))
    step("Convert2DCoordinate(0,0)", lambda: prof.Convert2DCoordinate(0.0, 0.0))
    step("Convert2DCoordinate(1,0)", lambda: prof.Convert2DCoordinate(1.0, 0.0))
    step("prof.Delete (profile only)", lambda: prof.Delete())
    step("tilted normal after prof.Delete", lambda: rp.GetNormal([0.0] * 3))
    step("pset still there? Profiles.Count", lambda: pset.Profiles.Count)
    rp2 = step("2nd tilted plane", lambda: part.sketch_plane(doc, "front", -100.0, 20.0, "x", 0.0)[0])
    pset2 = doc.ProfileSets.Add()
    prof2 = pset2.Profiles.Add(rp2)
    step("2nd convert", lambda: prof2.Convert2DCoordinate(0.0, 0.0))
    step("prof2.Visible = False (keep)", lambda: setattr(prof2, "Visible", False))
    step("2nd normal after hide", lambda: rp2.GetNormal([0.0] * 3))
    step("sketch on 2nd plane afterwards", lambda: doc.ProfileSets.Add().Profiles.Add(rp2).Lines2d.AddBy2Points(0, 0, 0.1, 0))
    step("plane_frame(base front)", lambda: part.plane_frame(doc, base))
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

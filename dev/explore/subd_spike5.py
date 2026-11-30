"""Subdivision spike 5 (2026-11-28, NEW scratch part): map the edge BLEND value scale. Spike 4: AddBox gives a SHARP
box (every edge blend 1.0); setting all edges to 0.0 changed nothing (volume = box); spike 2: 0.5 on one edge
rounded it a little. Here a 2x2x2 box 400 x 300 x 200; for each value v in (0.75, 0.5, 0.25, 0.1, 0.01, 0.0):
set ALL edges to v (edges re-fetched), read one back, report the subdivision body volume and range.
Box volume = 24,000,000 mm3; a fully smooth Catmull-Clark limit of that cage is much smaller."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402


def err(e) -> str:
    return repr(e)[:120]


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "subd_spike5", ".par")))
    with quiet_alerts(app):
        feat = doc.Constructions.SubdivisionFeatures.AddBox([0.0, 0.0, 0.1], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
                                                            [0.0, 0.0, 1.0], 0.4, 0.3, 0.2, 2, 2, 2)

    def bodies():
        _, c, s = feat.GetSubdivisionBodies()
        return c[0], s[0]

    def state():
        c, s = bodies()
        r = s.GetRange([0.0] * 3, [0.0] * 3)
        return {"subd_volume_mm3": round(s.Volume * 1e9, 1),
                "range_mm": [round(v * 1000, 1) for v in list(r[0]) + list(r[1])],
                "edge1_blend": str(feat.GetBlendValue(c.Edges(1).Item(1)))}

    log: dict = {"doc": doc.FullName, "start": state()}
    n = bodies()[0].Edges(1).Count
    values = [float(a) for a in sys.argv[1:]] or [0.75, 0.5, 0.25, 0.1, 0.01, 0.0]
    for v in values:
        fails = 0
        for i in range(1, n + 1):
            try:
                feat.SetBlendValue(bodies()[0].Edges(1).Item(i), v)
            except Exception:  # noqa: BLE001
                fails += 1
        log[f"all_{v}"] = {"failed": fails, **state()}
    with quiet_alerts(app):
        doc.Save()
    log["after_save"] = state()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

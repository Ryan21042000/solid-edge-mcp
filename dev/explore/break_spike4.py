"""Spike 4 (G38): the reworked design.pattern_body (one feature per copy) in a NEW scratch part: 4 bodies total,
then delete the MIDDLE copy alone and change nothing else. Run: .venv\\Scripts\\python.exe explore\\break_spike4.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from solid_edge_mcp.se import design  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    safe(lambda: doc.SuspendLiveRules(True))
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "pattern_independent", ".par")))
    design.add_panels(doc, [{"name": "SLAT 1", "x": 0, "y": 0, "z": 0, "width": 50, "depth": 200, "height": 20}])
    r = design.pattern_body(doc, "SLAT 1", "x", 4, 100)
    out = {"doc": doc.FullName, "check": r["check"], "copies": [(c["name"], c["min"][0], c["ok"]) for c in r["copies"]],
           "features": [safe(lambda: f.EdgebarName) for f in doc.DesignEdgebarFeatures]}
    d = design.delete_body(doc, "SLAT 1 3", dry_run=False)
    out["delete_middle"] = {k: d[k] for k in ("deleted_features", "body_removed", "other_bodies_changed", "check")}
    out["final"] = {k: [round(v, 1) for v in b[0]] for k, b in design._all_boxes(doc).items()}
    with quiet_alerts(app):
        doc.Save()
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

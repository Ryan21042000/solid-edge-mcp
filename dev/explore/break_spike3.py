"""Spike 3 (G38): ONE pattern feature per copy (pattern_body count=2 at spacing*k) -> is each copy owned by its own
feature, so delete_body works on a single copy (and on the source)? Runs on the break_spike part.
Run: .venv\\Scripts\\python.exe explore\\break_spike3.py <doc>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from solid_edge_mcp.se import design  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402


def run(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == sys.argv[1].lower())
    require_scratch(app, doc, action="modify", tool="break_spike3")
    out = {}
    design.add_panels(doc, [{"name": "SLAT A", "x": 0, "y": 0, "z": 100, "width": 50, "depth": 200, "height": 20}])
    for k in (1, 2):
        out[f"pattern_{k}"] = design.pattern_body(doc, "SLAT A", "x", 2, 100 * k, names=[f"SLAT A{k + 1}"])["check"]
    out["features"] = [safe(lambda: f.EdgebarName) for f in doc.DesignEdgebarFeatures]
    for nm in ("SLAT A2", "SLAT A3"):
        try:
            out[f"dry_{nm}"] = design.delete_body(doc, nm, dry_run=True)["would_delete_features"]
        except Exception as e:  # noqa: BLE001
            out[f"dry_{nm}"] = repr(e)[:200]
    try:
        out["delete_A2"] = design.delete_body(doc, "SLAT A2", dry_run=False)
    except Exception as e:  # noqa: BLE001
        out["delete_A2"] = repr(e)[:200]
    out["final"] = sorted(design._all_boxes(doc))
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

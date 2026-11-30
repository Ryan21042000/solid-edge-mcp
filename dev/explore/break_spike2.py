"""Spike 2 (G38): after pattern_body (copies detached + toggled to design bodies), DELETE the Pattern feature itself:
do the copies survive as independent bodies (and can each then be deleted alone)? Runs on the break_spike part.
Run: .venv\\Scripts\\python.exe explore\\break_spike2.py <doc>"""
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
    require_scratch(app, doc, action="modify", tool="break_spike2")
    out = {"before": design._all_boxes(doc)}
    pat = next(f for f in doc.DesignEdgebarFeatures if (safe(lambda: f.EdgebarName) or "").startswith("Pattern"))
    try:
        with quiet_alerts(app):
            pat.Delete()
        out["pattern_delete"] = "ok"
    except Exception as e:  # noqa: BLE001
        out["pattern_delete"] = repr(e)[:160]
    out["features"] = [safe(lambda: f.EdgebarName) for f in doc.DesignEdgebarFeatures]
    out["after"] = design._all_boxes(doc)
    for nm in ("SLAT 1 3", "SLAT 1"):
        try:
            out[f"delete_{nm}"] = design.delete_body(doc, nm, dry_run=False)
        except Exception as e:  # noqa: BLE001
            out[f"delete_{nm}"] = repr(e)[:200]
    out["final"] = design._all_boxes(doc)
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

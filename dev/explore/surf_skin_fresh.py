"""Seating skin as the FIRST operation in a FRESH scratch part (surf_lib.blue_skin). NEVER Recompute.
Run: .venv\\Scripts\\python.exe explore\\surf_skin_fresh.py <skin_curves.json>"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import surf_lib  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
CURVES = json.loads(Path(sys.argv[1]).read_text())


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    safe(lambda: doc.SuspendLiveRules(True))
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_skin_fresh", ".par")))
    log: dict = {"doc": doc.FullName}
    try:
        f, cm, area = surf_lib.blue_skin(app, doc, CURVES)
        log["skin"] = {"feature": safe(lambda: f.Name), "area_mm2": round(area, 1)}
    except Exception as e:  # noqa: BLE001
        log["error"] = repr(e)[:200]
        log["where"] = [ln for ln in traceback.format_exc().splitlines() if "surf_" in ln]
    log["diag"] = surf_lib.DIAG
    se_doc.fit_view(doc)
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

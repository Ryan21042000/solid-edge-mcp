"""HYBRID shell: BlueSurf seating skin (surfacing) splits the lofted BLANK (solid). --doc must be an open scratch
part holding body BLANK. NEVER Recompute. Writes only scratch files.
Run: .venv\\Scripts\\python.exe explore\\surf_hybrid_spike.py <skin_curves.json> --doc <scratch .par>"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import surf_lib  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

ARGS = sys.argv[1:]
CURVES = json.loads(Path(ARGS[0]).read_text())
DOC = ARGS[ARGS.index("--doc") + 1]


def run(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == DOC.lower())
    require_scratch(app, doc, action="modify", tool="surf_hybrid_spike")
    safe(lambda: doc.SuspendLiveRules(True))
    log: dict = {"doc": doc.FullName, "before": surf_lib.bodies(doc)}
    try:
        f, cm, area = surf_lib.blue_skin(app, doc, CURVES)
        log["skin"] = {"feature": safe(lambda: f.Name), "area_mm2": round(area, 1), "construction": safe(lambda: cm.Name)}
        with quiet_alerts(app):
            log["after_split"] = surf_lib.split_by_surface(doc, "BLANK", cm)
    except Exception as e:  # noqa: BLE001
        log["error"] = repr(e)[:300]
        log["where"] = [ln for ln in traceback.format_exc().splitlines() if "surf_" in ln]
    se_doc.fit_view(doc)
    with quiet_alerts(app):
        doc.Save()
    log["after_save"] = surf_lib.bodies(doc)
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

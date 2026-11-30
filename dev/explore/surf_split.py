"""Split a design body by the (newest) BlueSurf construction surface of an open scratch part. NEVER Recompute.
Run: .venv\\Scripts\\python.exe explore\\surf_split.py --doc <scratch .par> --body BLANK"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import surf_lib  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

ARGS = sys.argv[1:]
DOC = ARGS[ARGS.index("--doc") + 1]
BODY = ARGS[ARGS.index("--body") + 1]


def run(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == DOC.lower())
    require_scratch(app, doc, action="modify", tool="surf_split")
    log: dict = {"before": surf_lib.bodies(doc)}
    cons = doc.Constructions
    surf = None
    for i in range(cons.Count, 0, -1):
        c = cons.Item(i)
        if safe(lambda: c.Body) is not None and safe(lambda: c.Body.Faces(1).Count):
            surf = c
            break
    log["surface"] = safe(lambda: surf.Name)
    try:
        with quiet_alerts(app):
            log["after"] = surf_lib.split_by_surface(doc, BODY, surf)
    except Exception as e:  # noqa: BLE001
        log["error"] = repr(e)[:200]
        log["where"] = [ln for ln in traceback.format_exc().splitlines() if "surf_" in ln]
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

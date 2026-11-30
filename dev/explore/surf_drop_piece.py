"""Remove a split-off design body (its features are shared with the kept body, so delete_body refuses):
probe Model.Delete() on that body's model, then hide it as a fallback. Renames the kept body. NEVER Recompute.
Run: .venv\\Scripts\\python.exe explore\\surf_drop_piece.py --doc <scratch .par> --drop BLANK --keep "Design Body_2" --name SHELL"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import surf_lib  # noqa: E402
from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

ARGS = sys.argv[1:]
arg = lambda k: ARGS[ARGS.index(k) + 1]  # noqa: E731


def run(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == arg("--doc").lower())
    require_scratch(app, doc, action="modify", tool="surf_drop_piece")
    log: dict = {"before": surf_lib.bodies(doc)}
    m = part._model_named(doc, arg("--drop"))
    try:
        with quiet_alerts(app):
            m.Delete()
        log["delete"] = "ok"
    except Exception as e:  # noqa: BLE001
        log["delete"] = repr(e)[:160]
        log["hide"] = safe(lambda: setattr(m.Body, "Visible", False)) is None and "tried"
    k = part._model_named(doc, arg("--keep"))
    log["rename"] = safe(lambda: setattr(k, "BodyName", arg("--name"))) is None and "tried"
    with quiet_alerts(app):
        doc.Save()
    log["after"] = surf_lib.bodies(doc)
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

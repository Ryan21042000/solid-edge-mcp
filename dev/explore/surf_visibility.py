"""Hide a design body and all construction geometry (camera/display only) in an open scratch part; probes which
visibility property works. NEVER Recompute.
Run: .venv\\Scripts\\python.exe explore\\surf_visibility.py --doc <scratch .par> --hide BLANK"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch  # noqa: E402

ARGS = sys.argv[1:]
arg = lambda k: ARGS[ARGS.index(k) + 1]  # noqa: E731


def try_set(obj, attr):
    try:
        setattr(obj, attr, False)
        return getattr(obj, attr) is False or getattr(obj, attr) == 0
    except Exception as e:  # noqa: BLE001
        return repr(e)[:80]


def run(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == arg("--doc").lower())
    require_scratch(app, doc, action="modify", tool="surf_visibility")
    log: dict = {}
    m = part._model_named(doc, arg("--hide"))
    log["model.Visible"] = try_set(m, "Visible")
    log["body.Visible"] = try_set(m.Body, "Visible")
    cons = doc.Constructions
    log["constructions"] = []
    for i in range(1, cons.Count + 1):
        c = cons.Item(i)
        log["constructions"].append(try_set(c, "Visible"))
    for coll in ("KeyPointCurves", "BlueSurfs"):
        try:
            col = getattr(cons, coll)
            log[coll] = [try_set(col.Item(i), "Visible") for i in range(1, col.Count + 1)]
        except Exception as e:  # noqa: BLE001
            log[coll] = repr(e)[:80]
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

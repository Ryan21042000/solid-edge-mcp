"""Boolean spike 2 on bool_spike.par (--doc): BODY-tool variants for Subtracts / Unions / Intersects (spike 1:
[Body] targets + [Body] tools -> E_NOINTERFACE). NEVER Recompute."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

ARGS = sys.argv[1:]
arg = lambda k: ARGS[ARGS.index(k) + 1]  # noqa: E731


def run(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == arg("--doc").lower())
    require_scratch(app, doc, action="modify", tool="bool_spike2")
    log: dict = {}

    def bodies():
        return {safe(lambda: m.BodyName): (round(m.Body.Volume * 1e9, 1) if safe(lambda: m.Body) else None)
                for m in items(doc.Models)}

    def attempt(label, fn):
        try:
            with quiet_alerts(app):
                r = fn()
            log[label] = {"ok": True, "feature": safe(lambda: r.Name), "bodies": bodies()}
            return True
        except Exception as e:  # noqa: BLE001
            log[label] = repr(e)[:110]
            return False

    a, b = part._model_named(doc, "A"), part._model_named(doc, "B")
    variants = [
        ("models", lambda: a.Subtracts.Add(1, [a], 1, [b], [0], 0, 0)),
        ("body_target_model_tool", lambda: a.Subtracts.Add(1, [a.Body], 1, [b], [0], 0, 0)),
        ("opt1", lambda: a.Subtracts.Add(1, [a.Body], 1, [b.Body], [0], 1, 0)),
        ("opt2", lambda: a.Subtracts.Add(1, [a.Body], 1, [b.Body], [0], 2, 0)),
        ("dir2", lambda: a.Subtracts.Add(1, [a.Body], 1, [b.Body], [2], 0, 0)),
        ("from_tool_model", lambda: b.Subtracts.Add(1, [a.Body], 1, [b.Body], [0], 0, 0)),
        ("doc_models", lambda: doc.Models.Item(1).Subtracts.Add(1, [a.Body], 1, [b.Body], [0], 0, 0)),
    ]
    for label, fn in variants:
        if attempt("SB_" + label, fn):
            break
    f, g = part._model_named(doc, "F"), part._model_named(doc, "G")
    for label, fn in [("models", lambda: f.Unions.Add(1, [f], 1, [g], 0, 0)),
                      ("opt1", lambda: f.Unions.Add(1, [f.Body], 1, [g.Body], 1, 0)),
                      ("opt2", lambda: f.Unions.Add(1, [f.Body], 1, [g.Body], 2, 0)),
                      ("from_tool", lambda: g.Unions.Add(1, [f.Body], 1, [g.Body], 0, 0))]:
        if attempt("UN_" + label, fn):
            break
    with quiet_alerts(app):
        doc.Save()
    log["after_save"] = bodies()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

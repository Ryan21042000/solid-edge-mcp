"""Probe surface-tool booleans on a scratch part (--doc, --target BODY, --surf "Surface Body_6"): Subtracts dir 1 /
dir 2 (option 0 and 1), then (only with --split) Splits.Add. Reports each attempt and the bodies. NEVER Recompute."""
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
    require_scratch(app, doc, action="modify", tool="v15_probe_subtract")
    cons = doc.Constructions
    cm = None
    names = []
    for i in range(1, cons.Count + 1):
        c = cons.Item(i)
        nm = safe(lambda: c.Name)
        names.append(nm)
        if nm == arg("--surf") or str(i) == arg("--surf"):
            cm = c
    log = {"constructions": names, "found": cm is not None}
    if cm is None:
        return log
    m = part._model_named(doc, arg("--target"))
    for label, call in [("sub_d1_o0", lambda: m.Subtracts.Add(1, [m.Body], 1, [cm.Body], [1], 0, 0)),
                        ("sub_d2_o0", lambda: m.Subtracts.Add(1, [m.Body], 1, [cm.Body], [2], 0, 0)),
                        ("sub_d1_o1", lambda: m.Subtracts.Add(1, [m.Body], 1, [cm.Body], [1], 1, 0)),
                        ("sub_d2_o1", lambda: m.Subtracts.Add(1, [m.Body], 1, [cm.Body], [2], 1, 0))]:
        try:
            with quiet_alerts(app):
                call()
            log[label] = {"ok": True, "bodies": surf_lib.bodies(doc)}
            break
        except Exception as e:  # noqa: BLE001
            log[label] = repr(e)[:90]
    if "--split" in ARGS and not any(isinstance(v, dict) for v in log.values()):
        try:
            with quiet_alerts(app):
                m.Splits.Add(1, [m.Body], 1, [cm.Body], 0, 0)
            log["split"] = {"ok": True, "bodies": surf_lib.bodies(doc)}
        except Exception as e:  # noqa: BLE001
            log["split"] = repr(e)[:90]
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

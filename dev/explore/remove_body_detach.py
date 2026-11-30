"""Scratch-only: remove design bodies whose features can't be deleted (broken patterns / face sets / feature-less
geometry): Detach ALL faces -> construction body -> delete it. Checks every other body is unchanged.
Run: .venv\\Scripts\\python.exe explore\\remove_body_detach.py <doc> "DOOR 1" ["DOOR 3" ...]"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

DOC, NAMES = sys.argv[1], sys.argv[2:]


def run(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == DOC.lower())
    require_scratch(app, doc, action="modify", tool="remove_body_detach")
    out = {}
    for name in NAMES:
        before = design._all_boxes(doc)
        rec = {}
        try:
            m = part._model_named(doc, name)
            faces = design._faces(m)
            rec["faces"] = len(faces)
            n0 = doc.Constructions.Count
            try:                                   # 1st: Delete Faces with the body's whole face set
                with quiet_alerts(app):
                    r = m.DeleteFaces.Add(m.Body.Faces(1))
                rec["delete_faces"] = repr(r)[:80]
            except Exception as e:  # noqa: BLE001
                rec["delete_faces_error"] = repr(e)[:160]
                with quiet_alerts(app):
                    m.Detach(len(faces), faces)
            rec["constructions_added"] = doc.Constructions.Count - n0
            for i in range(doc.Constructions.Count, n0, -1):
                c = doc.Constructions.Item(i)
                try:
                    c.Delete()
                    rec.setdefault("deleted_constructions", 0)
                    rec["deleted_constructions"] += 1
                except Exception as e:  # noqa: BLE001
                    rec["construction_delete_error"] = repr(e)[:160]
        except Exception as e:  # noqa: BLE001
            rec["error"] = repr(e)[:200]
        after = design._all_boxes(doc)
        rec["gone"] = name not in after
        rec["leftover"] = after.get(name)
        rec["others_changed"] = [n for n in before if n != name and (n not in after or abs(before[n][2] - after[n][2]) > 0.01)]
        out[name] = rec
        if rec["others_changed"]:
            break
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

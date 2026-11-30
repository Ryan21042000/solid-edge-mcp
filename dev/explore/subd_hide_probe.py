"""Hide the subdivision construction bodies (cage + subdivision body) after ToggleToDesigns - which property works?
Scratch doc only (offline). Usage: .venv\\Scripts\\python.exe explore\\subd_hide_probe.py <scratch doc path>"""
import json
import sys
from pathlib import Path

from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import require_scratch  # noqa: E402


def err(e):
    return f"{type(e).__name__}: {e}"


def job(app, path):
    doc = next(app.Documents.Item(i) for i in range(1, app.Documents.Count + 1)
               if app.Documents.Item(i).FullName.lower() == path.lower())
    require_scratch(app, doc)
    out = []
    cons = doc.Constructions
    for i in range(1, cons.Count + 1):
        c = cons.Item(i)
        rec = {"i": i}
        for attr in ("Name", "Visible", "Type"):
            try:
                rec[attr] = str(getattr(c, attr))
            except Exception as e:  # noqa: BLE001
                rec[attr] = err(e)
        try:
            b = c.Body
            rec["body_visible"] = str(b.Visible)
        except Exception as e:  # noqa: BLE001
            rec["body"] = err(e)
        out.append(rec)
    # try hiding each
    res = []
    for i in range(1, cons.Count + 1):
        c = cons.Item(i)
        r = {"i": i}
        try:
            c.Visible = False
            r["model.Visible=False"] = "ok -> " + str(c.Visible)
        except Exception as e:  # noqa: BLE001
            r["model.Visible=False"] = err(e)
        try:
            c.Body.Visible = False
            r["body.Visible=False"] = "ok -> " + str(c.Body.Visible)
        except Exception as e:  # noqa: BLE001
            r["body.Visible=False"] = err(e)
        res.append(r)
    return {"constructions": out, "hide": res}


w = ComWorker()
w.start()
try:
    print(json.dumps(w.submit(lambda app: job(app, sys.argv[1]), retry_busy=False).result(), indent=1))
finally:
    w.stop()

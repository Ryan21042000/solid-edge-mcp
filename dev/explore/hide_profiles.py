"""Hide every sketch profile left visible in a SCRATCH part (display only: Profile.Visible = False) - leftovers of
failed / faulted extrudes stay on screen as blue lines. Usage: .venv\\Scripts\\python.exe explore\\hide_profiles.py
<scratch doc path>"""
import json
import sys
from pathlib import Path

from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import log_action, require_scratch  # noqa: E402


def job(app, path):
    doc = next(app.Documents.Item(i) for i in range(1, app.Documents.Count + 1)
               if app.Documents.Item(i).FullName.lower() == path.lower())
    require_scratch(app, doc)
    seen = hidden = 0
    errors = []
    sets = doc.ProfileSets
    for i in range(1, sets.Count + 1):
        profs = sets.Item(i).Profiles
        for k in range(1, profs.Count + 1):
            p = profs.Item(k)
            seen += 1
            try:
                if p.Visible:
                    p.Visible = False
                    hidden += 1
            except Exception as e:  # noqa: BLE001
                errors.append(f"{i}.{k}: {type(e).__name__}: {e}")
    log_action("explore.hide_profiles", {}, doc.FullName, "ok", {"profiles": seen, "hidden": hidden})
    return {"profiles": seen, "hidden": hidden, "errors": errors[:5]}


w = ComWorker()
w.start()
try:
    print(json.dumps(w.submit(lambda app: job(app, sys.argv[1]), retry_busy=False).result(), indent=1))
finally:
    w.stop()

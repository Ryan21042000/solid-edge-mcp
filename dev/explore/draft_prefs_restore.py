"""Spike 2026-12-08: after hidden edges went off (pref False + member toggle + Update), restore the draft pref to
True: do the views keep them off (also after another Update)? Unsaved draft only. Usage: ... <draft> <sheet>"""
import asyncio, sys
from solid_edge_mcp import server
from solid_edge_mcp.core.util import items
from solid_edge_mcp.se.session import resolve_document


def job(app, d, sheet):
    doc = resolve_document(app, d)
    assert not doc.Path
    p = doc.FilePreferences
    sh = next(s for s in items(doc.Sheets) if s.Name == sheet)
    vs = list(items(sh.DrawingViews))
    out = {"before": [v.DVLines2d.Count for v in vs]}
    p.DVShowHiddenEdgesInOrthographicViews = True
    out["pref_true"] = [v.DVLines2d.Count for v in vs]
    for v in vs:
        v.Update()
    out["pref_true_updated"] = [v.DVLines2d.Count for v in vs]
    return out


server.worker.start()
print(asyncio.run(server.worker.run(lambda app: job(app, sys.argv[1], sys.argv[2]), retry_busy=False)))
server.worker.stop()

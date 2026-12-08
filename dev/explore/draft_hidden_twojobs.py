"""Spike 2026-12-08: pref False (job 1) then member toggle + Update (job 2) in ONE fresh process; then restore.
Unsaved draft only. Usage: ... <draft> <sheet> [same]   (same = pref + toggle in one job)"""
import asyncio, sys
from solid_edge_mcp import server
from solid_edge_mcp.core.util import items
from solid_edge_mcp.se.session import resolve_document

D, S = sys.argv[1], sys.argv[2]
SAME = "same" in sys.argv


def views(app):
    doc = resolve_document(app, D)
    assert not doc.Path
    return doc, list(items(next(s for s in items(doc.Sheets) if s.Name == S).DrawingViews))


def pref(app, val):
    doc, _ = views(app)
    doc.FilePreferences.DVShowHiddenEdgesInOrthographicViews = val


def toggle(app):
    doc, vs = views(app)
    if SAME:
        doc.FilePreferences.DVShowHiddenEdgesInOrthographicViews = False
    out = []
    for v in vs:
        for m in items(v.ModelMembers):
            m.ShowHiddenEdges = True
            m.ShowHiddenEdges = False
        v.Update()
        out.append(v.DVLines2d.Count)
    return out


async def main():
    w = server.worker
    w.start()
    if not SAME:
        await w.run(lambda app: pref(app, False), retry_busy=False)
        await asyncio.sleep(float(next((a for a in sys.argv[3:] if a[0].isdigit()), "0")))
    print("after toggle", await w.run(toggle, retry_busy=False))
    await w.run(lambda app: pref(app, True), retry_busy=False)
    w.stop()

asyncio.run(main())

"""Spike 2026-12-08: why the hidden-edge toggle sticks from a later process but not right after add_drawing_views.
Usage: ... <part> <template> <close-draft>"""
import asyncio, json, sys
from solid_edge_mcp import server  # noqa
from solid_edge_mcp.app import mcp, worker
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se.session import resolve_document


async def call(tool, **a):
    r = await mcp.call_tool(tool, a)
    return json.loads([c.text for c in r.content if getattr(c, "type", "") == "text"][-1])


async def main(part, tpl, close):
    worker.start()
    def cl(app):
        for i in range(1, app.Documents.Count + 1):
            d = app.Documents.Item(i)
            if d.Name == close and not d.Path:
                d.Close(False); return True
    print("closed", await worker.run(cl, retry_busy=False))
    r = await call("new_drawing", document=part, template=tpl)
    print(r)
    d = r.get("document") or r["existing_drawing"]["document"]
    out = await call("add_drawing_views", draft=d)
    print(d, out.get("views_updated"))

    def probe(app, toggle):
        doc = resolve_document(app, d)
        sh = next(s for s in items(doc.Sheets) if s.Name == out["sheet"])
        res = []
        for v in items(sh.DrawingViews):
            row = [v.Name, v.DVLines2d.Count, [m.ShowHiddenEdges for m in items(v.ModelMembers)]]
            if toggle:
                for m in items(v.ModelMembers):
                    m.ShowHiddenEdges = True
                    m.ShowHiddenEdges = False
                    m.ShowEdgesHiddenByOtherParts = True
                    m.ShowEdgesHiddenByOtherParts = False
                v.Update()
                row.append(v.DVLines2d.Count)
            res.append(row)
        return res
    print("read  ", await worker.run(lambda app: probe(app, False)))
    def pref(app, val):
        resolve_document(app, d).FilePreferences.DVShowHiddenEdgesInOrthographicViews = val
    print("toggle", await worker.run(lambda app: probe(app, "A"), retry_busy=False))
    print("restored", await worker.run(lambda app: probe(app, False)))
    worker.stop()

asyncio.run(main(*sys.argv[1:4]))

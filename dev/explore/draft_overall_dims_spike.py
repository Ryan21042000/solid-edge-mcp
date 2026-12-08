"""Spike 2026-12-08: se.draft_dims.add_overall on an unsaved draft (a style, text scale, round-off).
Usage: ... <draft> <sheet> <style> <text_scale> <round_off>"""
import asyncio, json, sys
from solid_edge_mcp import server
from solid_edge_mcp.core.util import items
from solid_edge_mcp.se.session import resolve_document
from solid_edge_mcp.se import draft_dims


def job(app):
    doc = resolve_document(app, sys.argv[1])
    assert not doc.Path
    sh = next(s for s in items(doc.Sheets) if s.Name == sys.argv[2])
    if "--clear" in sys.argv:   # our own test dimensions on an unsaved draft
        for d in list(items(sh.Dimensions)):
            d.Delete()
    return draft_dims.add_overall(app, doc, sh, sys.argv[3], float(sys.argv[4]), sys.argv[5], True)


server.worker.start()
try:
    print(json.dumps(asyncio.run(server.worker.run(job, retry_busy=False)), indent=1, default=str))
finally:
    server.worker.stop()

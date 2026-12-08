"""Spike 2026-12-08: the draft's DraftFilePreferences hidden-edge flags (FilePreferences); --apply sets the
orthographic ones False and updates the views. Unsaved draft only. Usage: ... <draft> <sheet> [--apply]"""
from __future__ import annotations

import asyncio, json, os, sys
from solid_edge_mcp import server
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se.session import resolve_document

FLAGS = ["DVShowHiddenEdgesInOrthographicViews", "DVShowHiddenEdgesInPictorialViews",
         "DVShowHiddenOtherEdgesInOrthographicViews", "DVShowHiddenOtherEdgesInPictorialViews",
         "DVShowHiddenTangentEdges", "DVShowTangentEdgesInOrthographicViews", "DVShowTangentEdgesInPictorialViews"]


def job(app, draft, sheet, apply):
    doc = resolve_document(app, draft)
    if os.path.isabs(safe(lambda: doc.FullName, "") or ""):
        raise RuntimeError("unsaved draft only")
    p = safe(lambda: doc.FilePreferences, None) or doc.FilePreferences()
    out = {"before": {n: safe(lambda: getattr(p, n), "ERR") for n in FLAGS}}
    if apply:
        p.DVShowHiddenEdgesInOrthographicViews = False
        p.DVShowHiddenEdgesInPictorialViews = False
        sh = next(s for s in items(doc.Sheets) if s.Name == sheet)
        for v in items(sh.DrawingViews):
            v.Update()
        out["after"] = {n: safe(lambda: getattr(p, n), "ERR") for n in FLAGS}
    return out


if __name__ == "__main__":
    server.worker.start()
    try:
        r = asyncio.run(server.worker.run(lambda app: job(app, sys.argv[1], sys.argv[2], "--apply" in sys.argv),
                                          retry_busy=False))
        print(json.dumps(r, indent=1, default=str))
    finally:
        server.worker.stop()

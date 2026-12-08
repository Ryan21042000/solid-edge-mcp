"""Spike 2026-12-08: why hidden edges show although ModelMember.ShowHiddenEdges reads False; try turning them off.
Unsaved draft only (writes: ModelMember props + DrawingView.Update). Usage: ... <draft> <sheet> [--apply]"""
from __future__ import annotations

import asyncio, json, os, sys
from solid_edge_mcp import server
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se.session import resolve_document

MM = ["DisplayType", "ShowHiddenEdges", "HiddenEdgeStyleName", "VisibleEdgeStyleName", "ShowEdgesHiddenByOtherParts",
      "ShowEdgesHiddenTangentEdgesSelfHidden", "ShowEdgesHiddenTangentEdgesHiddenByOtherParts", "ShowTangentEdges"]


def job(app, draft, sheet, apply):
    doc = resolve_document(app, draft)
    if os.path.isabs(safe(lambda: doc.FullName, "") or ""):
        raise RuntimeError("unsaved draft only")
    pref = safe(lambda: doc.DraftFilePreferences, None)
    out = {"prefs": {n: safe(lambda: getattr(pref, n), "ERR") for n in
                     ["DVShowHiddenEdgesInOrthographicViews", "DVShowHiddenEdgesInPictorialViews",
                      "DVShowHiddenOtherEdgesInOrthographicViews", "DVShowHiddenTangentEdges"]} if pref else "none"}
    sh = next(s for s in items(doc.Sheets) if s.Name == sheet)
    out["views"] = []
    for v in items(sh.DrawingViews):
        segs = sum(1 for l in items(v.DVLines2d) if safe(lambda: l.SegmentedStyleCount, 0) > 1)
        row = {"name": v.Name, "lines": v.DVLines2d.Count, "segmented_lines": segs,
               "members": [{n: safe(lambda: getattr(m, n), "ERR") for n in MM} for m in items(v.ModelMembers)]}
        if apply:
            for m in items(v.ModelMembers):
                if "--displaytype" in sys.argv:
                    m.DisplayType = 0
                m.ShowHiddenEdges = True
                m.ShowHiddenEdges = False
                m.ShowEdgesHiddenByOtherParts = False
            v.Update()
            row["after_lines"] = v.DVLines2d.Count
            row["after_segmented"] = sum(1 for l in items(v.DVLines2d) if safe(lambda: l.SegmentedStyleCount, 0) > 1)
        out["views"].append(row)
    return out


if __name__ == "__main__":
    server.worker.start()
    try:
        r = asyncio.run(server.worker.run(lambda app: job(app, sys.argv[1], sys.argv[2], "--apply" in sys.argv),
                                          retry_busy=False))
        print(json.dumps(r, indent=1, default=str))
    finally:
        server.worker.stop()

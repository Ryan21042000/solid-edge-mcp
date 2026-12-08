"""Spike 2026-12-08: hidden edges on drawing views + dimension styles (name, text scale, round off) on an unsaved
draft. Read only. Usage: python.exe dev\explore\draft_style_probe.py <draft> <sheet>"""
from __future__ import annotations

import asyncio, json, sys
from solid_edge_mcp import server
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se.session import resolve_document


def props(o, names):
    return {n: str(safe(lambda: getattr(o, n), "ERR"))[:60] for n in names}


def job(app, draft, sheet):
    doc = resolve_document(app, draft)
    sh = next(s for s in items(doc.Sheets) if s.Name == sheet)
    out = {"views": [], "styles": []}
    for v in items(sh.DrawingViews):
        d = props(v, ["Name", "DisplayMode", "ShowHiddenEdges", "HiddenEdgeStyle", "ShowTangentEdges",
                      "Shading", "ShowHiddenLines", "ViewHiddenEdges"])
        mm = safe(lambda: v.ModelMembers, None)
        if mm is not None:
            d["members"] = [props(m, ["ShowHiddenEdges", "DisplayHiddenEdges", "Hidden"]) for m in items(mm)]
        out["views"].append(d)
    for st in items(doc.DimensionStyles):
        out["styles"].append(props(st, ["Name", "TextScale", "PrimaryDecimalRoundOff", "RoundOff",
                                        "PrimaryFractionalRoundOff", "LinearPrecision", "Units", "Font"]))
    out["active_style"] = str(safe(lambda: doc.DimensionStyles.ActiveStyle, "ERR"))
    return out


if __name__ == "__main__":
    server.worker.start()
    try:
        print(json.dumps(asyncio.run(server.worker.run(lambda app: job(app, sys.argv[1], sys.argv[2]))), indent=1))
    finally:
        server.worker.stop()

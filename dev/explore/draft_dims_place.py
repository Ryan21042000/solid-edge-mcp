"""Spike 2026-12-04 (draft_dims_probe follow-up): make the height / depth dimensions vertical
(Dimension.MeasurementAxisDirection = True; MeasurementAxisEx / MeasurementAxis change nothing) and move every
dimension line outside its view with TrackDistance (sign found by one test step, then solved linearly).
Targets (sheet mm): width line 10 mm above the front view's top edge; height and depth lines 10 mm left of their
views. Unsaved draft only. Usage: ...python.exe dev\explore\draft_dims_place.py <draft> <sheet>"""
from __future__ import annotations

import asyncio
import json
import os
import sys

from solid_edge_mcp import server
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se.session import resolve_document


def line_pos(d, vertical: bool) -> float:
    """Dimension line position: key points of type 1 are the two dimension-line ends (read pass)."""
    ends = [d.GetKeyPoint(i) for i in range(d.KeyPointCount)]
    ends = [e for e in ends if e[4] == 1]
    return ends[0][0] if vertical else ends[0][1]


def place(d, vertical: bool, target_m: float) -> dict:
    t0, p0 = d.TrackDistance, line_pos(d, vertical)
    d.TrackDistance = t0 + 0.005
    p1 = line_pos(d, vertical)
    s = (p1 - p0) / 0.005                      # +1 or -1 (or 0 if TrackDistance does nothing)
    if abs(abs(s) - 1) > 0.05:
        d.TrackDistance = t0
        return {"error": f"TrackDistance moved the line by {s:.3f} per unit"}
    d.TrackDistance = t0 + (target_m - p0) / s
    return {"track_mm": round(d.TrackDistance * 1000, 2), "line_at_mm": round(line_pos(d, vertical) * 1000, 2),
            "target_mm": round(target_m * 1000, 2), "sign": round(s)}


def job(app, draft, sheet):
    doc = resolve_document(app, draft)
    if os.path.isabs(safe(lambda: doc.FullName, "") or "") or doc.Type != 2:
        raise RuntimeError("unsaved draft only")
    sh = next(s for s in items(doc.Sheets) if s.Name == sheet)
    width, height, depth = list(items(sh.Dimensions))[:3]
    height.MeasurementAxisDirection = True
    depth.MeasurementAxisDirection = True
    out = {}
    # view edges from the read pass (sheet mm): front top 114.57, front left 42.14, top-view left 42.14
    out["width"] = place(width, False, (114.57 + 10) / 1000)
    out["height"] = place(height, True, (42.14 - 10) / 1000)
    out["depth"] = place(depth, True, (42.14 - 10) / 1000)
    for k, d in (("width", width), ("height", height), ("depth", depth)):
        out[k]["value_in"] = round(d.Value / 0.0254, 4)
        out[k]["vertical"] = d.MeasurementAxisDirection
    return out


if __name__ == "__main__":
    server.worker.start()
    try:
        print(json.dumps(asyncio.run(server.worker.run(lambda app: job(app, sys.argv[1], sys.argv[2]))), indent=1))
    finally:
        server.worker.stop()

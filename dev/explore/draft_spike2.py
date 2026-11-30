"""Spike 2 on the scratch drawing from draft_spike.py: does changing the front view's ScaleFactor
carry to folded views, and does the ~6.35 mm box border scale? Then capture the sheet.
Only touches the newest *_drawing_spike.dft under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.se.document import capture_view  # noqa: E402
from solid_edge_mcp.core.safety import require_scratch  # noqa: E402
from solid_edge_mcp.core.util import items  # noqa: E402


def size(v):
    r = v.Range()
    return [round((r[2] - r[0]) * 1000, 2), round((r[3] - r[1]) * 1000, 2)]


def spike(app):
    target = sorted(Path(r"C:\SE_MCP_Scratch").glob("*_drawing_spike.dft"))[-1]
    doc = next(d for d in items(app.Documents) if d.FullName.lower() == str(target).lower())
    require_scratch(app, doc)
    sheet = doc.ActiveSheet
    views = list(items(sheet.DrawingViews))
    names = {v.Name: v for v in views}
    front = next(v for v in views if v.ViewOrientation()[-1] == 4 and v.DrawingViewType == 1)
    out = {"before": {v.Name: {"scale": v.ScaleFactor, "size": size(v)} for v in views}}
    front.ScaleFactor = 0.2
    out["after_front_scale_0.2"] = {v.Name: {"scale": v.ScaleFactor, "size": size(v)} for v in views}
    front.ScaleFactor = 0.1
    out["capture"] = capture_view(doc, 1600, 1036, "current", False)
    out["view_names"] = list(names)
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(spike, retry_busy=False).result(), indent=2))
    finally:
        w.stop()

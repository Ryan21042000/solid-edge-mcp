"""READ-ONLY probe: Body.Visible + range of every design body of the open part(s). Nothing is changed."""
from __future__ import annotations

import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402


def job(app):
    out = []
    for doc in items(app.Documents):
        if safe(lambda: doc.Type) != 1:  # igPartDocument
            continue
        out.append(doc.FullName)
        for m in items(doc.Models):
            b = safe(lambda: m.Body)
            if b is None:
                continue
            mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
            size = [round((q - p) / 0.0254, 4) for p, q in zip(mn, mx)]
            out.append(f"  {safe(lambda: m.BodyName)!s:30} visible={safe(lambda: b.Visible)!s:5} size_in={size}")
    return out


w = ComWorker()
w.start()
try:
    print("\n".join(w.submit(job).result()))
finally:
    w.stop()

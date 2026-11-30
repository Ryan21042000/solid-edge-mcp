"""READ-ONLY: Body.GetRange vs Body.GetExactRange for every design body of an open part (mm).
Usage: python explore/exact_range_probe.py <full path of an open document>"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

DOC = sys.argv[1]


def run(app):
    doc = next(d for d in items(app.Documents) if d.FullName.lower() == DOC.lower())
    out = {}
    for m in part._design_models(doc):
        b = m.Body
        mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
        ex = safe(lambda: b.GetExactRange([0.0] * 3, [0.0] * 3))
        out[m.BodyName] = {"range": [round(v * 1000, 3) for v in list(mn) + list(mx)],
                           "exact": [round(v * 1000, 3) for v in list(ex[0]) + list(ex[1])] if ex else None}
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run).result(), indent=0))
    finally:
        w.stop()

"""READ-ONLY: what is in an open (scratch) part after a surfacing spike: features with type / ModelingModeType /
status, design models, construction items with body type. Changes nothing.
Usage: python explore/surf_probe.py <document name or full path>"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

WANT = sys.argv[1].lower()
STATUS = {1216476310: "OK", 1216476311: "FAILED", 1216476312: "WARNED"}


def run(app):
    doc = next(d for d in items(app.Documents)
               if WANT in ((safe(lambda: d.FullName) or "").lower(), (safe(lambda: d.Name) or "").lower()))
    out = {"document": doc.FullName, "modeling_mode": safe(lambda: doc.ModelingMode), "features": [],
           "models": [], "constructions": []}
    for f in items(doc.DesignEdgebarFeatures):
        st = safe(lambda: f.Status)
        st = st[0] if isinstance(st, tuple) else st
        out["features"].append({"name": safe(lambda: f.Name), "type": safe(lambda: f.Type),
                                "mode_type": safe(lambda: f.ModelingModeType), "status": STATUS.get(st, st)})
    for i in range(1, doc.Models.Count + 1):
        m = doc.Models.Item(i)
        b = safe(lambda: m.Body)
        out["models"].append({"name": safe(lambda: m.BodyName), "has_body": b is not None,
                              "volume_mm3": round(b.Volume * 1e9, 3) if b is not None else None})
    for i in range(1, doc.Constructions.Count + 1):
        c = doc.Constructions.Item(i)
        b = safe(lambda: c.Body)
        out["constructions"].append({"name": safe(lambda: c.Name) or safe(lambda: c.BodyName),
                                     "type": safe(lambda: c.Type), "has_body": b is not None,
                                     "is_solid": safe(lambda: b.IsSolid) if b is not None else None,
                                     "visible": safe(lambda: c.Visible)})
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run).result(), indent=1, default=str))
    finally:
        w.stop()

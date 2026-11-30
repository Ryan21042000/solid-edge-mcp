"""Read-only: what is in PartDocument.Constructions (the PathFinder 'Construction Bodies' node)?
Compares with the Models that have no Body. Checks Dirty before/after."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402


def probe(app):
    doc = app.ActiveDocument
    out = {"document": doc.Name, "dirty_before": bool(doc.Dirty)}
    with_geom, without = [], []
    for m in items(doc.Models):
        (with_geom if safe(lambda: m.Body) is not None else without).append(safe(lambda: m.BodyName))
    out["models_with_geometry"] = len(with_geom)
    out["models_without_geometry"] = Counter(without)
    cons = safe(lambda: doc.Constructions)
    out["constructions_count"] = safe(lambda: cons.Count)
    names = []
    if cons is not None:
        for c in items(cons):
            names.append({"name": safe(lambda: c.Name), "display": safe(lambda: c.DisplayName),
                          "body_name": safe(lambda: c.BodyName),
                          "has_body": safe(lambda: c.Body) is not None})
    out["constructions"] = names
    out["dirty_after"] = bool(doc.Dirty)
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(probe).result(), indent=2, default=str))
    finally:
        w.stop()

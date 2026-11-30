"""READ-ONLY: what the user's UI Extend created in a part (changes nothing): features (name / type / mode / status),
every ConstructionModel's surface area and its ExtendSurfaces items with all simple properties.
Usage: python explore/extend_probe.py <document name or full path>"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

WANT = sys.argv[1].lower()
STATUS = {1216476310: "OK", 1216476311: "FAILED", 1216476312: "WARNED"}


def simple_props(obj) -> dict:
    """All readable properties with plain values; COM objects shown by their interface name."""
    out = {}
    for name in sorted(getattr(obj, "_prop_map_get_", {})):
        if name in ("Application", "Parent", "AttributeSets"):
            continue
        v = safe(lambda: getattr(obj, name), "<read failed>")
        if isinstance(v, (int, float, str, bool)) or v is None:
            out[name] = v
        elif isinstance(v, tuple):
            out[name] = str(v)[:120]
        else:
            out[name] = "<" + (safe(lambda: v._oleobj_.GetTypeInfo().GetDocumentation(-1)[0]) or "object") + ">"
    return out


def run(app):
    doc = next(d for d in items(app.Documents)
               if WANT in ((safe(lambda: d.FullName) or "").lower(), (safe(lambda: d.Name) or "").lower()))
    out = {"document": doc.FullName, "modeling_mode": safe(lambda: doc.ModelingMode), "features": [], "constructions": []}
    for f in items(doc.DesignEdgebarFeatures):
        st = safe(lambda: f.Status)
        st = st[0] if isinstance(st, tuple) else st
        out["features"].append({"name": safe(lambda: f.Name), "type": safe(lambda: f.Type),
                                "mode": safe(lambda: f.ModelingModeType), "status": STATUS.get(st, st)})
    for i in range(1, doc.Constructions.Count + 1):
        c = doc.Constructions.Item(i)
        body = safe(lambda: c.Body)
        fs = safe(lambda: body.Faces(1)) if body is not None else None
        rec = {"index": i, "has_body": body is not None,
               "area_mm2": safe(lambda: round(sum(fs.Item(k).Area for k in range(1, fs.Count + 1)) * 1e6, 3)) if fs else None,
               "range_mm": None, "extend_surfaces": []}
        r = safe(lambda: body.GetExactRange([0.0] * 3, [0.0] * 3)) if body is not None else None
        if r:
            rec["range_mm"] = [[round(v * 1000, 2) for v in r[0]], [round(v * 1000, 2) for v in r[1]]]
        es = safe(lambda: c.ExtendSurfaces)
        if es is not None:
            for k in range(1, (safe(lambda: es.Count) or 0) + 1):
                rec["extend_surfaces"].append(simple_props(es.Item(k)))
        out["constructions"].append(rec)
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run).result(), indent=1, default=str))
    finally:
        w.stop()

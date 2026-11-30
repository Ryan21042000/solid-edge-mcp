"""READ-ONLY probe of the subdivision features in a part (any open document, e.g. one the user made in the UI).
Reports per feature: name, mode, cage + subdivision body (volume, range, faces / edges / vertices, face geometry
types) and a histogram of the edge BLEND values (GetBlendValue on every cage edge). Changes nothing.
Usage: .venv\\Scripts\\python.exe explore\\subd_probe.py [document name or full path]   (default: active doc)"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402


def body(b):
    r = safe(lambda: b.GetRange([0.0] * 3, [0.0] * 3))
    return {"volume_mm3": safe(lambda: round(b.Volume * 1e9, 1)),
            "range_mm": [round(v * 1000, 1) for v in list(r[0]) + list(r[1])] if r else None,
            "faces": safe(lambda: b.Faces(1).Count), "edges": safe(lambda: b.Edges(1).Count),
            "vertices": safe(lambda: b.Vertices.Count),
            "face_geom_types": dict(Counter(safe(lambda i=i: b.Faces(1).Item(i).Geometry.Type)
                                            for i in range(1, (safe(lambda: b.Faces(1).Count) or 0) + 1)))}


def run(app, name):
    if name:
        doc = next(d for d in app.Documents if name.lower() in (str(d.FullName).lower(), str(d.Name).lower()))
    else:
        doc = app.ActiveDocument
    out = {"document": safe(lambda: doc.FullName) or safe(lambda: doc.Name), "features": []}
    subs = doc.Constructions.SubdivisionFeatures
    for k in range(1, subs.Count + 1):
        f = subs.Item(k)
        entry = {"name": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType)}
        try:
            n, cages, smooth = f.GetSubdivisionBodies()
            entry["cages"] = [body(c) for c in cages]
            entry["subdivision"] = [body(s) for s in smooth]
            blends = Counter()
            for c in cages:
                e = c.Edges(1)
                for i in range(1, e.Count + 1):
                    blends[str(safe(lambda i=i: f.GetBlendValue(e.Item(i))))] += 1
            entry["edge_blend_values"] = dict(blends)
        except Exception as e:  # noqa: BLE001
            entry["error"] = repr(e)[:150]
        out["features"].append(entry)
    out["constructions"] = [safe(lambda i=i: doc.Constructions.Item(i).BodyName)
                            for i in range(1, doc.Constructions.Count + 1)]
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        arg = sys.argv[1] if len(sys.argv) > 1 else None
        print(json.dumps(w.submit(lambda app: run(app, arg)).result(), indent=1, default=str))
    finally:
        w.stop()

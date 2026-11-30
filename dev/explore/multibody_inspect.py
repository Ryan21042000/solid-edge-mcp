"""Read-only: list Models and Constructions of the newest multibody_spike scratch part."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402


def inspect(app):
    target = sorted(Path(r"C:\SE_MCP_Scratch").glob("*_multibody_spike.par"))[-1]
    doc = next(d for d in items(app.Documents) if d.FullName.lower() == str(target).lower())
    out = {"doc": doc.FullName, "models": [], "constructions": []}
    for i, m in enumerate(items(doc.Models), 1):
        out["models"].append({"i": i, "name": safe(lambda: m.Name), "body_name": safe(lambda: m.BodyName),
                              "has_body": safe(lambda: m.Body) is not None,
                              "body_active": safe(lambda: m.IsBodyActive), "model_active": safe(lambda: m.IsModelActive),
                              "body_type": safe(lambda: m.BodyType)})
    for c in items(doc.Constructions):
        out["constructions"].append({"body_name": safe(lambda: c.BodyName), "has_body": safe(lambda: c.Body) is not None})
    out["design_edgebar"] = [safe(lambda: f.EdgebarName) for f in items(doc.DesignEdgebarFeatures)]
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(inspect).result(), indent=2))
    finally:
        w.stop()

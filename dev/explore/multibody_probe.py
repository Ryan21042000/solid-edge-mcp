"""Read-only probe of a multi-body part (works on Teamcenter files: reads only).
Lists each Model (body): name, body name/type, volume, bbox, stored mass props; checks Dirty before/after."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.units import pt_mm  # noqa: E402
from solid_edge_mcp.core.util import enum_name, items, safe  # noqa: E402


def probe(app):
    doc = app.ActiveDocument
    out = {"document": doc.Name, "path": doc.FullName, "type": doc.Type,
           "modeling_mode": safe(lambda: doc.ModelingMode), "dirty_before": bool(doc.Dirty),
           "models_count": doc.Models.Count, "bodies": []}
    for m in items(doc.Models):
        body = safe(lambda: m.Body)
        rng = safe(lambda: body.GetRange([0.0] * 3, [0.0] * 3)) if body is not None else None
        r = safe(lambda: m.GetPhysicalProperties(
            CenterOfGravity=[0.0] * 3, CenterOfVolume=[0.0] * 3, GlobalMomentsOfInteria=[0.0] * 6,
            PrincipalMomentsOfInteria=[0.0] * 3, PrincipalAxes=[0.0] * 9, RadiiOfGyration=[0.0] * 3))
        out["bodies"].append({
            "model_name": safe(lambda: m.Name),
            "body_name": safe(lambda: m.BodyName),
            "body_type": enum_name("AddBodyTypeConstants", safe(lambda: m.BodyType)),
            "volume_mm3": round(body.Volume * 1e9, 1) if body is not None else None,
            "bbox_size_mm": [round((b - a) * 1000, 2) for a, b in zip(*rng)] if rng else None,
            "bbox_min_mm": pt_mm(rng[0]) if rng else None,
            "stored_mass_kg": round(r[5], 4) if r and r[6] is not None else None,
            "stored_density": round(r[1], 3) if r and r[6] is not None else None,
            "phys_status": r[0] if r else None,
        })
    out["dirty_after"] = bool(doc.Dirty)
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(probe).result(), indent=2))
    finally:
        w.stop()

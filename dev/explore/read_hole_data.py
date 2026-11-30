"""READ-ONLY: dump every Hole / Thread feature of an open part with ALL its HoleData fields (to learn how a threaded
hole made in the Solid Edge UI is described, then copy it through the API). Changes nothing; works on any open part.
Usage: python explore/read_hole_data.py <document name or full path>"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

WANT = sys.argv[1].lower()
FIELDS = ("Name", "HoleType", "HoleDiameter", "Units", "Standard", "SubType", "Size", "Fit", "BottomAngle",
          "CounterboreDiameter", "CounterboreDepth", "CountersinkDiameter", "CountersinkAngle", "TreatmentType",
          "ThreadDescription", "InternalThreadDescription", "ThreadSetting", "ThreadDiameterOption",
          "ThreadNominalDiameter", "ThreadMinorDiameter", "ThreadExternalDiameter", "ThreadTapDrillDiameter",
          "ThreadDepthMethod", "ThreadDepth", "ThreadHeight", "ThreadLocation", "ThreadOffset", "ThreadTaperAngle",
          "InsideEffectiveThreadLength", "OutsideEffectiveThreadLength", "IsThreadLeftHanded", "HeadClearance",
          "VBottomDimType")


def run(app):
    doc = next(d for d in items(app.Documents)
               if WANT in ((safe(lambda: d.FullName) or "").lower(), (safe(lambda: d.Name) or "").lower()))
    out = {"document": doc.FullName, "features": []}
    for f in items(doc.DesignEdgebarFeatures):
        name = safe(lambda: f.Name) or ""
        if not (name.startswith("Hole") or name.startswith("Thread")):
            continue
        hd = safe(lambda: f.HoleData)
        out["features"].append({"feature": name, "type": safe(lambda: f.Type),
                                "hole_data": {k: safe(lambda: getattr(hd, k)) for k in FIELDS} if hd else None})
    hdc = safe(lambda: doc.HoleDataCollection)
    out["hole_data_collection_count"] = safe(lambda: hdc.Count)
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run).result(), indent=1, default=str))
    finally:
        w.stop()

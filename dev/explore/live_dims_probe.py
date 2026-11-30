"""READ-ONLY probe: what are the synchronous live 3D dimensions on a scratch part's boxes?
Looks at doc.PMI and per-model dimension collections. Changes nothing."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

DOC = r"C:\SE_MCP_Scratch\20261123_224527_PARTNO_Closet_Panel_Right.par"


def attrs(o, names):
    return {n: str(safe(lambda: getattr(o, n)))[:80] for n in names}


def run(app):
    doc = next(d for d in items(app.Documents) if d.FullName.lower() == DOC.lower())
    out = {}
    pmi = safe(lambda: doc.PMI)
    out["has_PMI"] = pmi is not None
    if pmi is not None:
        dims = safe(lambda: pmi.Dimensions)
        out["PMI.Dimensions.Count"] = safe(lambda: dims.Count)
        out["first_dims"] = []
        for d in list(items(dims))[:6] if dims is not None else []:
            out["first_dims"].append(attrs(d, ["Name", "Value", "DimensionType", "Type", "Constraint",
                                               "DisplayName", "Tolerance", "IsLocked", "Locked",
                                               "ReferenceType", "TrackDistance"]))
        out["pmi_members"] = [m for m in dir(pmi) if not m.startswith("_")][:60]
    m = items(doc.Models)
    first = next(iter(m), None)
    out["model_members_with_dim"] = [n for n in dir(first) if "im" in n.lower()][:30] if first else []
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run).result(), indent=1, default=str))
    finally:
        w.stop()

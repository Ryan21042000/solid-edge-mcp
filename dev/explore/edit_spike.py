"""Edit-in-place spike on a NEW scratch part (synchronous): one 600 x 18 x 700 box body.
 1) inspect the live 3D dimensions the box creates (doc.PMI / Dimensions): names, values, settable?
 2) try changing one (height 700 -> 750) and see which face moves
Writes ONLY a new .par under C:\\SE_MCP_Scratch. Refuses in Teamcenter mode."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


def bbox(doc):
    out = {}
    for m in items(doc.Models):
        b = safe(lambda: m.Body)
        if b is None:
            continue
        mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
        out[m.BodyName] = {"vol": round(b.Volume * 1e9, 1), "min": [round(v * 1000, 2) for v in mn],
                           "max": [round(v * 1000, 2) for v in mx]}
    return out


def dim_info(d):
    keys = ["Name", "Value", "DimensionType", "Type", "DisplayName", "Constraint", "ReferenceType"]
    return {k: str(safe(lambda: getattr(d, k)))[:60] for k in keys}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "edit_spike", ".par")))
    log = {"doc": doc.FullName}
    top = doc.RefPlanes.Item(1)
    doc.Models.AddBody(1, "PANEL")
    doc.Models.AddBoxByTwoPoints(0, 0, 0, 0.6, 0.018, 0, 0, 0.7, top, 2, False, None, 0)
    log["before"] = bbox(doc)

    pmi = safe(lambda: doc.PMI)
    log["PMI"] = pmi is not None
    dims = safe(lambda: pmi.Dimensions) if pmi is not None else None
    log["n_dims"] = safe(lambda: dims.Count)
    found = [dim_info(d) for d in items(dims)] if dims is not None else []
    log["dims"] = found
    if dims is not None:
        log["dim_members"] = [m for m in dir(dims.Item(1)) if not m.startswith("_")]
    # also: Variables lists synchronous dims?
    log["variables"] = [(safe(lambda: v.Name), safe(lambda: v.Value)) for v in items(doc.Variables)][:12]
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

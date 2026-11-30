"""Delete-body spike on a NEW scratch part (synchronous): A = box, B = extruded cylinder, C = box.
Delete B by deleting the features in B's own Model collections. Expect: B gone, A and C unchanged.
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
COLLECTIONS = ["ExtrudedProtrusions", "ExtrudedCutouts", "RevolvedProtrusions", "RevolvedCutouts", "Rounds",
               "Chamfers", "Holes", "BoxFeatures", "CylinderFeatures", "FaceMoves", "Thinwalls", "Drafts",
               "UnionFeatures", "SubtractFeatures"]


def bodies(doc):
    out = {}
    for m in items(doc.Models):
        b = safe(lambda: m.Body)
        if b is None:
            continue
        out[m.BodyName] = round(b.Volume * 1e9, 1)
    return out


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "delete_spike", ".par")))
    top = doc.RefPlanes.Item(1)
    doc.Models.AddBody(1, "A")
    doc.Models.AddBoxByTwoPoints(0, 0, 0, 0.1, 0.1, 0, 0, 0.1, top, 2, False, None, 0)
    doc.Models.AddBody(1, "B")
    prof = doc.ProfileSets.Add().Profiles.Add(top)
    prof.Circles2d.AddByCenterRadius(0.3, 0.05, 0.05)
    prof.End(1)
    doc.Models.AddFiniteExtrudedProtrusion(1, [prof], 2, 0.1)
    doc.Models.AddBody(1, "C")
    doc.Models.AddBoxByTwoPoints(0.5, 0, 0, 0.6, 0.1, 0, 0, 0.1, top, 2, False, None, 0)
    log = {"doc": doc.FullName, "start": bodies(doc)}
    B = next(m for m in items(doc.Models) if safe(lambda: m.BodyName) == "B")
    found = {}
    for cname in COLLECTIONS:
        col = safe(lambda: getattr(B, cname))
        n = safe(lambda: col.Count, 0) if col is not None else 0
        if n:
            found[cname] = n
    log["B_feature_collections"] = found
    deleted = []
    for cname in found:
        col = getattr(B, cname)
        for i in range(col.Count, 0, -1):
            ft = col.Item(i)
            nm = safe(lambda: ft.Name)
            ft.Delete()
            deleted.append(f"{cname}:{nm}")
    log["deleted"] = deleted
    log["after"] = bodies(doc)
    log["models_count"] = doc.Models.Count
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

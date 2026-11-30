"""Edit-in-place spike 2 on a NEW scratch part: two touching, coplanar boxes A and B.
 - map each live dimension to its body + axis via GetRelated (faces, key points)
 - resize A's height 700 -> 750 moving only the top face (does B follow via live rules?)
 - move A -10 mm in X as two edits (min face, then max face)
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


def bodies(doc):
    out = {}
    for m in items(doc.Models):
        b = safe(lambda: m.Body)
        if b is None:
            continue
        mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
        out[m.BodyName] = {"vol": round(b.Volume * 1e9, 1), "min": [round(v * 1000, 3) for v in mn],
                           "max": [round(v * 1000, 3) for v in mx]}
    return out


def related(d):
    """[(face, (x,y,z)), ...] for the dimension's two parents."""
    out = []
    n = d.GetRelatedCount()
    for i in range(n):
        r = d.GetRelated(i)
        out.append(r)
    return n, out


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "edit_spike2", ".par")))
    top = doc.RefPlanes.Item(1)
    log = {"doc": doc.FullName}
    doc.Models.AddBody(1, "A")
    doc.Models.AddBoxByTwoPoints(0, 0, 0, 0.6, 0.018, 0, 0, 0.7, top, 2, False, None, 0)
    doc.Models.AddBody(1, "B")
    doc.Models.AddBoxByTwoPoints(0.6, 0, 0, 1.2, 0.018, 0, 0, 0.7, top, 2, False, None, 0)
    log["start"] = bodies(doc)

    dims = doc.PMI.Dimensions
    info = []
    for d in items(dims):
        try:
            n, rel = related(d)
            desc = []
            for r in rel:
                obj = r[0] if isinstance(r, tuple) else r
                body_vol = safe(lambda: round(obj.Body.Volume * 1e9, 1))
                desc.append({"type": str(safe(lambda: obj.Type)), "body_vol": body_vol,
                             "pt": [round(v * 1000, 2) for v in r[1:4]] if isinstance(r, tuple) else None})
            info.append({"name": d.Name, "value_mm": round(d.Value * 1000, 3), "n_rel": n, "rel": desc})
        except Exception as e:  # noqa: BLE001
            info.append({"name": safe(lambda: d.Name), "error": repr(e)[:200]})
    log["dims"] = info

    # find A's height dim: value 0.7 whose related faces belong to body A (first box created)
    a_body = next(m for m in items(doc.Models) if m.BodyName == "A").Body
    a_vol = round(a_body.Volume * 1e9, 1)
    tried = []
    for d in items(dims):
        if abs(d.Value - 0.7) > 1e-9:
            continue
        n, rel = related(d)
        vols = [safe(lambda: round((r[0] if isinstance(r, tuple) else r).Body.Volume * 1e9, 1)) for r in rel]
        zs = [round(r[3] * 1000, 2) if isinstance(r, tuple) else None for r in rel]
        tried.append({"name": d.Name, "vols": vols, "z": zs})
        if all(v == a_vol for v in vols):
            # move the parent at the higher z
            which = 2 if (zs[1] or 0) > (zs[0] or 0) else 1
            d.SetPMIEditDirection(which)
            d.Value = 0.75
            log["resize_A_height"] = {"dim": d.Name, "moved_parent": which, "after": bodies(doc)}
            break
    log["height_candidates"] = tried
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

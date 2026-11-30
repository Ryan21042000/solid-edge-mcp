"""Body-pattern spike: pattern a body's own features (copies MERGE into the body, pattern_spike S4), then split each copy
off as its own design body: Model.Detach(copy faces) -> construction body -> Models.ToggleToDesigns -> rename.
SLAT 600 x 50 x 18 at y 0..50 with a D10 hole (so the copies must carry it); 4 along Y, spacing 80; plus a SHELF 600 x 300
x 18 patterned 3 along Z, spacing 300 (front plane, checks the Z direction). NEW scratch part; stops at a server exception.
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "pattern_body_spike", ".par")))
    design.add_panels(doc, [{"name": "SLAT", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 50, "height": 18},
                            {"name": "SHELF", "x": -300, "y": 200, "z": 100, "width": 600, "depth": 300, "height": 18}])
    design.add_holes(doc, "SLAT", "top", 10, [[0, 25]], through=True)
    log = {"doc": doc.FullName}

    def body_copies(name, plane_key, nx, ny, sx, sy, axis, spacing, count):
        m = part._model_named(doc, name)
        mn0, mx0, v0 = design._box_mm(m)
        prints = {design._fingerprint(x.Body): x.BodyName for x in part._design_models(doc)}
        own = [f for f in items(doc.DesignEdgebarFeatures) if design._feature_owners(f, prints) == {name}]
        rec = {"features": [safe(lambda: f.Name) for f in own], "v0": round(v0, 3)}
        plane, _ = part.resolve_plane(doc, plane_key, 0)
        m.ActivateBody()
        with quiet_alerts(app):
            m.Patterns.AddByRectangular(len(own), own, plane, nx, ny, sx / 1000, sy / 1000, 0.0, 2, 1)
        mn1, mx1, v1 = design._box_mm(part._model_named(doc, name))
        rec["merged"] = {"vol_factor": round(v1 / v0, 5), "box": [round(v, 3) for v in mn1 + mx1]}
        made = []
        for k in range(1, count):
            m = part._model_named(doc, name)
            lo = [a + (k * spacing if i == axis else 0) for i, a in enumerate(mn0)]
            hi = [b + (k * spacing if i == axis else 0) for i, b in enumerate(mx0)]
            faces = []
            for fc in design._faces(m):
                r = fc.GetRange([0.0] * 3, [0.0] * 3)
                if all(lo[i] - 1e-3 <= r[0][i] * 1000 and r[1][i] * 1000 <= hi[i] + 1e-3 for i in range(3)):
                    faces.append(fc)
            n_con = doc.Constructions.Count
            try:
                with quiet_alerts(app):
                    m.Detach(len(faces), faces)
                con = doc.Constructions.Item(doc.Constructions.Count)
                before = set(design._all_boxes(doc))
                doc.Models.ToggleToDesigns.Add(1, [con.Body])
                new = [n for n in design._all_boxes(doc) if n not in before]
                if len(new) == 1:
                    part._model_named(doc, new[0]).BodyName = f"{name} {k + 1}"
                mnk, mxk, vk = design._box_mm(part._model_named(doc, f"{name} {k + 1}"))
                made.append({"k": k, "faces": len(faces), "constructions_added": doc.Constructions.Count - n_con,
                             "vol": round(vk, 3), "box": [round(v, 3) for v in mnk + mxk]})
            except Exception as e:  # noqa: BLE001
                made.append({"k": k, "faces": len(faces), "error": repr(e)[:250]})
                break
        mns, mxs, vs = design._box_mm(part._model_named(doc, name))
        rec["copies"] = made
        rec["source_after"] = {"vol": round(vs, 3), "box": [round(v, 3) for v in mns + mxs]}
        rec["constructions_left"] = doc.Constructions.Count
        return rec

    try:
        log["SLAT_y"] = body_copies("SLAT", "top", 1, 4, 0, 80, 1, 80, 4)
        log["SHELF_z"] = body_copies("SHELF", "front", 1, 3, 0, 300, 2, 300, 3)
    except Exception as e:  # noqa: BLE001
        log["error"] = repr(e)[:300]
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

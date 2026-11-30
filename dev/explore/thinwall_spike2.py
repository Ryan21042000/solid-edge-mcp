"""Thin wall spike 2 on a NEW scratch part.
 A) Models.AddExtrudedProtrusionWithThinWall: circle D4" -> 20" extrude with ThinWall 1/4" -> new body TUBE.
    Expected (wall inside): OD 4 / ID 3.5 -> vol = pi/4 (4^2 - 3.5^2) * 20 in^3. Tries ThicknessSide 4/5 x RemoveInside.
 B) Model.Thinwalls.Add on a solid POST with ActivateBody first; reports the feature Status.
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
IN = 25.4
igFinite, igNone, igRight, igInside, igOutside = 13, 44, 2, 4, 5
STATUS = {1216476310: "OK", 1216476311: "FAILED", 1216476312: "WARNED", 1216476313: "SUPPRESSED",
          1216476314: "ROLLED_BACK"}


def vols(doc):
    return {n: {"vol": round(v[2], 3), "min": [round(a, 3) for a in v[0]], "max": [round(a, 3) for a in v[1]]}
            for n, v in design._all_boxes(doc).items()}


def thin_extrude(doc, prof, depth_m, thick_m, side, remove_inside):
    return doc.Models.AddExtrudedProtrusionWithThinWall(
        1, [prof], igRight, igFinite, igRight, depth_m, None, 1, None, 44, 0.0,
        44, 44, 0.0, 0, 44, 44, 0.0, 0.0,                 # treatment 1: none
        igNone, igNone, 0.0, None, 1, None, 44, 0.0,     # extent 2: none
        44, 44, 0.0, 0, 44, 44, 0.0, 0.0,                 # treatment 2: none
        True, False, remove_inside, thick_m, side)


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "thinwall_spike2", ".par")))
    log = {"doc": doc.FullName}
    exp_in = math.pi / 4 * ((4 * IN) ** 2 - (3.5 * IN) ** 2) * 20 * IN
    exp_out = math.pi / 4 * ((4.5 * IN) ** 2 - (4 * IN) ** 2) * 20 * IN
    log["expected"] = {"inside_wall": round(exp_in, 3), "outside_wall": round(exp_out, 3)}

    # A) thin-wall extrude, one new body per variant, placed side by side
    for i, (side, remove) in enumerate(((igInside, True), (igOutside, True), (igInside, False))):
        name = f"TUBE_side{side}_rm{int(remove)}"
        doc.Models.AddBody(1, name)
        rp, _ = part.resolve_plane(doc, "top", 0)
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        prof.Circles2d.AddByCenterRadius(i * 0.2, 0, 2 * IN / 1000)
        prof.End(1)
        try:
            with quiet_alerts(app):
                thin_extrude(doc, prof, 20 * IN / 1000, 0.25 * IN / 1000, side, remove)
            log[f"A_{name}"] = vols(doc).get(name, f"no body named {name}; bodies {list(vols(doc))}")
        except Exception as e:  # noqa: BLE001
            log[f"A_{name}"] = {"error": repr(e)[:300]}
            safe(lambda: setattr(prof, "Visible", False))

    # B) Thinwalls.Add on a solid POST with the body active
    part.add_body(doc, "POST")
    p = part.sketch_circle(doc, "top", 800, 0, 4 * IN)
    part.extrude(doc, p["profile_id"], 20 * IN, "normal", "add")
    m = part._model_named(doc, "POST")
    m.ActivateBody()
    mn, mx, v0 = design._box_mm(m)
    ends = design._faces_at(m, 2, mn[2]) + design._faces_at(m, 2, mx[2])
    for label, fn in (("no_open_faces", lambda: m.Thinwalls.Add(igInside, 0.25 * IN / 1000)),
                      ("one_end_open", lambda: m.Thinwalls.Add(igInside, 0.25 * IN / 1000, ends[1]))):
        try:
            with quiet_alerts(app):
                tw = fn()
            st = safe(lambda: tw.Status)
            log[f"B_{label}"] = {"status": STATUS.get(st if not isinstance(st, tuple) else st[0], st),
                                 "status_raw": repr(st)[:150], "post": vols(doc)["POST"]}
            safe(lambda: tw.Delete())
        except Exception as e:  # noqa: BLE001
            log[f"B_{label}"] = {"error": repr(e)[:250]}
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

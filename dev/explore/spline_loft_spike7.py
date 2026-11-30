"""Spike 7 (NEW scratch part): MODEL smooth upholstery from step_sections/smooth_sections.json (final points;
built by build_smooth_sections.py): closed-spline sections + solid loft for SHELL, SEAT, BACK. Checks each body
exists (the loft can fail without raising). If a loft makes no body, lofts each NEIGHBOURING PAIR to locate it."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
DATA = Path(__file__).resolve().parent / "step_sections" / "smooth_sections.json"
VT = pythoncom


def loft(app, doc, name, secs):
    doc.Models.AddBody(1, name)
    profs, origins = [], []
    for s in secs:
        rp, _ = part.resolve_plane(doc, s["plane"], s["offset_mm"])
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        pts = s["points_mm"]
        prof.BSplineCurves2d.AddByPointsWithCloseOption(4, len(pts), [v / 1000 for p in pts for v in p], True)
        if prof.End(1) != 0:
            return {"body": False, "error": f"profile End failed at c={s['c']}"}
        profs.append(prof)
        origins.append((pts[0][0] / 1000, pts[0][1] / 1000))
    n = len(profs)
    err = None
    try:
        with quiet_alerts(app):
            doc.Models.AddLoftedProtrusion(
                n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p in profs]),
                VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for o in origins]),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
    except Exception as e:  # noqa: BLE001
        err = repr(e)[:200]
    for p in profs:
        safe(lambda: setattr(p, "Visible", False))
    m = {safe(lambda: x.BodyName): x for x in part._design_models(doc)}.get(name)
    return {"sections": n, "error": err, "body": bool(m),
            "volume_mm3": round(m.Body.Volume * 1e9, 1) if m else None,
            "faces": safe(lambda: m.Body.Faces(1).Count, -1) if m else None,
            "box": part._body_info(m) if m else None}


def run(app):
    require_no_teamcenter_mode(app)
    data = json.loads(DATA.read_text())
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "smooth_chair_v2", ".par")))
    log: dict = {"doc": doc.FullName}
    for name, key in (("SHELL", "shell"), ("SEAT CUSHION", "seat"), ("BACK CUSHION", "back")):
        res = loft(app, doc, name, data[key])
        log[name] = res
        if not res["body"]:
            pairs = {}
            secs = data[key]
            for i in range(len(secs) - 1):
                r = loft(app, doc, f"{key}_{i}", secs[i:i + 2])
                pairs[f"{secs[i]['c']}->{secs[i + 1]['c']}"] = "ok" if r["body"] else "NO BODY"
            log[name]["pairs"] = pairs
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

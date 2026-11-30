"""Spike 6 (NEW scratch part): loft every NEIGHBOURING PAIR of BACK and SHELL spline sections as its own body, to
find which transitions make the multi-section spline loft fail silently (spikes 2-5)."""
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
DATA = Path(__file__).resolve().parent / "step_sections" / "sections_sketch.json"
VT = pythoncom


def attempt(app, doc, name, plane, secs, every=2):
    doc.Models.AddBody(1, name)
    profs, origins = [], []
    for off, pts in secs:
        rp, _ = part.resolve_plane(doc, plane, off)
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        sel = [tuple(p) for p in pts[::every]]
        prof.BSplineCurves2d.AddByPointsWithCloseOption(4, len(sel), [v / 1000 for p in sel for v in p], True)
        prof.End(1)
        profs.append(prof)
        origins.append((sel[0][0] / 1000, sel[0][1] / 1000))
    n = len(profs)
    try:
        with quiet_alerts(app):
            doc.Models.AddLoftedProtrusion(
                n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p in profs]),
                VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for o in origins]),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
    except Exception as e:  # noqa: BLE001
        return f"error {repr(e)[:80]}"
    finally:
        for p in profs:
            safe(lambda: setattr(p, "Visible", False))
    return "ok" if name in {safe(lambda: m.BodyName) for m in part._design_models(doc)} else "NO BODY"


def run(app):
    require_no_teamcenter_mode(app)
    data = json.loads(DATA.read_text())
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "spline_pairs_spike", ".par")))
    log: dict = {"doc": doc.FullName}
    for body, plane in (("back", "top"), ("shell", "front")):
        secs = data[body]["sections"]
        res = {}
        for i in range(len(secs) - 1):
            a, b = secs[i], secs[i + 1]
            res[f"{a['c']}->{b['c']}"] = attempt(app, doc, f"{body}_{i}", plane,
                                                 [(a["offset_mm"], a["points_mm"]), (b["offset_mm"], b["points_mm"])])
        log[body] = res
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

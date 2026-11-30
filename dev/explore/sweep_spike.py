"""Sweep spike on a NEW scratch part. STOPS at the first server exception (G24 lesson).
Path (front plane, a = X, b = Z, OPEN): line (0,0)->(150,0), arc R50 centre (150,50) to (200,50), line ->(200,250).
Section: circle D20 on the right plane (x = 0, a = Y, b = Z) centred (0,0) = perpendicular to the path start.
Expected = pi * 10^2 * (150 + pi*50/2 + 200).
Models.AddSweptProtrusion(1, [path], [48], 1, [section], [48], [origin], [], igRight, 44, 0, None, 44, 0, None)
with typed arrays (as loft). Path End() validation tried: 0, then igProfileSingle 4.
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
VT = pythoncom
EXPECTED = math.pi * 100 * (150 + math.pi * 50 / 2 + 200)


def path_profile(doc, end_flag, dy_mm=0.0):
    rp, _ = part.resolve_plane(doc, "front", -dy_mm)  # front plane at y = dy (front normal is -Y)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    l1 = prof.Lines2d.AddBy2Points(0, 0, 0.15, 0)
    arc = prof.Arcs2d.AddByCenterStartEnd(0.15, 0.05, 0.15, 0, 0.2, 0.05)
    l2 = prof.Lines2d.AddBy2Points(0.2, 0.05, 0.2, 0.25)
    rel = prof.Relations2d
    rel.AddKeypoint(l1, part.igLineEnd, arc, part.igArcStart)
    rel.AddKeypoint(arc, part.igArcEnd, l2, part.igLineStart)
    return prof, prof.End(end_flag)


def section(doc, dy_mm=0.0):
    rp, _ = part.resolve_plane(doc, "right", 0)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    prof.Circles2d.AddByCenterRadius(dy_mm / 1000, 0, 0.01)
    assert prof.End(1) == 0
    return prof, (dy_mm / 1000 + 0.01, 0.0)


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "sweep_spike", ".par")))
    log = {"doc": doc.FullName, "expected": round(EXPECTED, 3)}
    for i, flag in enumerate((0, 4)):
        dy = i * 100.0
        name = f"RAIL_end{flag}"
        path, st = path_profile(doc, flag, dy)
        rec = {"path_end_status": st}
        if st != 0:
            rec["error"] = "path profile invalid"
            log[name] = rec
            safe(lambda: setattr(path, "Visible", False))
            continue
        doc.Models.AddBody(1, name)
        sec, origin = section(doc, dy)
        try:
            with quiet_alerts(app):
                doc.Models.AddSweptProtrusion(
                    1, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [path._oleobj_]), VARIANT(VT.VT_ARRAY | VT.VT_I4, [48]),
                    1, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [sec._oleobj_]), VARIANT(VT.VT_ARRAY | VT.VT_I4, [48]),
                    VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(origin))]),
                    VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None)
            box = design._all_boxes(doc).get(name)
            rec.update({"ok": True, "vol": round(box[2], 3) if box else f"no body {name}",
                        "min": [round(v, 3) for v in box[0]] if box else None,
                        "max": [round(v, 3) for v in box[1]] if box else None})
            log[name] = rec
            break
        except Exception as e:  # noqa: BLE001
            rec.update({"ok": False, "error": repr(e)[:250]})
            log[name] = rec
            if "server threw" in repr(e).lower():
                return log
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

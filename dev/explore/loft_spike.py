"""Loft spike on a NEW scratch part (synchronous). STOPS at the first server exception (G24 lesson).
 A) square 100x100 at z=0 -> square 60x60 at z=200 (centered): frustum = 200/3 (A1 + A2 + sqrt(A1 A2)) = 1306666.667
 B) circle D100 at z=0 -> circle D60 at z=200: pi*200/3 (50^2 + 50*30 + 30^2) = 1026254.0
Models.AddLoftedProtrusion(n, [profiles], [48]*n, origins, segmentmaps, side, igNone 44, 0, None, igNone, 0, None,
                           igNatural 113 / igNone, 0, ..., 0) after AddBody.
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


def square(doc, z_mm, s_mm, cx=0.0):
    rp, _ = part.resolve_plane(doc, "top", z_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    h = s_mm / 2000
    pts = [(cx / 1000 - h, -h), (cx / 1000 + h, -h), (cx / 1000 + h, h), (cx / 1000 - h, h)]
    lines = [prof.Lines2d.AddBy2Points(*a, *b) for a, b in zip(pts, pts[1:] + pts[:1])]
    for i, ln in enumerate(lines):
        prof.Relations2d.AddKeypoint(ln, part.igLineEnd, lines[(i + 1) % 4], part.igLineStart)
    assert prof.End(1) == 0
    return prof, pts[0]


def circle(doc, z_mm, d_mm, cx=0.0):
    rp, _ = part.resolve_plane(doc, "top", z_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    prof.Circles2d.AddByCenterRadius(cx / 1000, 0, d_mm / 2000)
    assert prof.End(1) == 0
    return prof, (cx / 1000 + d_mm / 2000, 0.0)


def loft(doc, profs, origins, variant):
    n = len(profs)
    if variant == "plain":
        return doc.Models.AddLoftedProtrusion(n, profs, [48] * n, [list(o) for o in origins], None, 2,
                                              44, 0.0, None, 44, 0.0, None, 113, 0.0, 113, 0.0)
    if variant == "typed":
        return doc.Models.AddLoftedProtrusion(
            n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p in profs]),
            VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for o in origins]),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), 2, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
    raise ValueError(variant)


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "loft_spike", ".par")))
    log = {"doc": doc.FullName}
    exp_sq = 200 / 3 * (100 ** 2 + 60 ** 2 + 100 * 60)
    exp_ci = math.pi * 200 / 3 * (50 ** 2 + 50 * 30 + 30 ** 2)
    for variant in ("plain", "typed"):
        name = f"SQ_{variant}"
        doc.Models.AddBody(1, name)
        a, oa = square(doc, 0, 100, cx=0 if variant == "plain" else 300)
        b, ob = square(doc, 200, 60, cx=0 if variant == "plain" else 300)
        try:
            with quiet_alerts(app):
                loft(doc, [a, b], [oa, ob], variant)
            box = design._all_boxes(doc).get(name)
            log[name] = {"ok": True, "vol": round(box[2], 3) if box else f"no body {name}",
                         "expected": round(exp_sq, 3)}
        except Exception as e:  # noqa: BLE001
            log[name] = {"ok": False, "error": repr(e)[:250]}
            for p in (a, b):
                safe(lambda: setattr(p, "Visible", False))
            if "server threw" in repr(e).lower():
                return log  # stop: server exception
            continue
        # circle -> circle with the variant that worked
        name = f"CI_{variant}"
        doc.Models.AddBody(1, name)
        c1, o1 = circle(doc, 0, 100, cx=600)
        c2, o2 = circle(doc, 200, 60, cx=600)
        try:
            with quiet_alerts(app):
                loft(doc, [c1, c2], [o1, o2], variant)
            box = design._all_boxes(doc).get(name)
            log[name] = {"ok": True, "vol": round(box[2], 3) if box else f"no body {name}",
                         "expected": round(exp_ci, 3)}
        except Exception as e:  # noqa: BLE001
            log[name] = {"ok": False, "error": repr(e)[:250]}
        break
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

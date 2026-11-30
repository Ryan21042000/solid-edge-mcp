"""BlueSurf workarounds for more than 2 sections (NEW scratch part). STOPS at the first server exception. NEVER Recompute.
BlueSurfs.Add fails (E_FAIL) with 3 sections whatever the geometry/origins (spike 8). Try:
 W1 Add with the 2 END sections, then BlueSurf.SetCrossSections(3, ...) + SetOrigins(3, ...) to insert the middle one
 W2 Lofted surface through the same 3 sections (LoftedSurfaces.Add, VARIANT arrays)
 W3 BlueSurf 2 sections + 2 SIDE GUIDES (3-point arcs on planes x = -300 / +300 through the section ends,
    bulging 80 mm at z 200) - the usual chair-back setup
Sections: open arcs chord 600, sagitta 50 / 120 / 50 at z 0 / 200 / 400. View fitted after every step.
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igNatural = 113
VT = pythoncom


def faces_of(f) -> list:
    fs = f.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def result(f) -> dict:
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for fc in faces_of(f):
        mn, mx = fc.GetExactRange([0.0] * 3, [0.0] * 3)
        lo = [min(a, b * 1000) for a, b in zip(lo, mn)]
        hi = [max(a, b * 1000) for a, b in zip(hi, mx)]
    return {"feature": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType),
            "area_mm2": round(sum(x.Area for x in faces_of(f)) * 1e6, 3),
            "range_mm": [[round(v, 2) for v in lo], [round(v, 2) for v in hi]]}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike9_bluesurf", ".par")))
    log: dict = {"doc": doc.FullName}
    planes = {0: part.resolve_plane(doc, "top")[0], 200: part.resolve_plane(doc, "top", 200)[0],
              400: part.resolve_plane(doc, "top", 400)[0]}

    def arc(z, sag, y0):
        r = (600 ** 2 / 4 + sag ** 2) / (2 * sag)
        prof = doc.Sketches.Add().Profiles.Add(planes[z])
        prof.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -0.3, y0 / 1000, 0.3, y0 / 1000)
        assert prof.End(0) == 0
        return prof

    def origin(p):
        return p.CurveBody.CurveVertices.Item(1)

    def blue(profs, guides=None):
        guides = guides or []
        res = doc.Constructions.BlueSurfs.Add(len(profs), [p.CurveBody.Curves for p in profs], [origin(p) for p in profs],
                                              igNatural, 0.0, igNatural, 0.0, len(guides),
                                              [g.CurveBody.Curves for g in guides] or [None] * len(profs),
                                              igNatural, 0.0, igNatural, 0.0, False, False)
        return res[0] if isinstance(res, tuple) else res

    def step(label, fn) -> bool:
        try:
            with quiet_alerts(app):
                rec = {"ok": True, **(fn() or {})}
        except Exception as e:  # noqa: BLE001
            rec = {"ok": False, "error": repr(e)[:300]}
        log[label] = rec
        se_doc.fit_view(doc)
        return "server threw" not in rec.get("error", "").lower()

    def w1():
        y0 = 0.0
        p0, p2 = arc(0, 50, y0), arc(400, 50, y0)
        f = blue([p0, p2])
        before = result(f)
        p1 = arc(200, 120, y0)
        trail = {}
        try:
            f.SetCrossSections(3, [p0.CurveBody.Curves, p1.CurveBody.Curves, p2.CurveBody.Curves])
            trail["SetCrossSections"] = "ok"
        except Exception as e:  # noqa: BLE001
            trail["SetCrossSections"] = repr(e)[:200]
        try:
            f.SetOrigins(3, [origin(p0), origin(p1), origin(p2)])
            trail["SetOrigins"] = "ok"
        except Exception as e:  # noqa: BLE001
            trail["SetOrigins"] = repr(e)[:200]
        return {"before_insert": before, "calls": trail, "after_insert": result(f),
                "expect_after": "y min near -120 (middle section) if the middle section was taken"}

    def w2():
        y0 = -1000.0
        profs = [arc(z, s, y0) for z, s in ((0, 50), (200, 120), (400, 50))]
        org = [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(part._profile_origin(p))) for p in profs]
        f = doc.Constructions.LoftedSurfaces.Add(
            3, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p in profs]), VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * 3),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, org), 44, 44, 44, 0.0, 44, 0.0, 0,
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), False)
        return {**result(f), "expect": f"y min about {y0 - 120}"}

    def w3():
        y0 = -2000.0
        p0, p2 = arc(0, 50, y0), arc(400, 50, y0)
        guides = []
        for x in (-300.0, 300.0):
            rp = part._plane_at_world(doc, 0, x)
            fr = part.plane_frame(doc, rp)

            def uv(pm):
                d = [(a - b) / 1000 for a, b in zip(pm, fr["origin_mm"])]
                return (sum(a * b for a, b in zip(d, fr["sketch_x"])), sum(a * b for a, b in zip(d, fr["sketch_y"])))

            g = doc.Sketches.Add().Profiles.Add(rp)
            g.Arcs2d.AddByStartAlongEnd(*uv([x, y0, 0]), *uv([x, y0 - 80, 200]), *uv([x, y0, 400]))
            assert g.End(0) == 0
            guides.append(g)
        f = blue([p0, p2], guides)
        return {**result(f), "expect": f"edges bulge to y {y0 - 80} at z 200; middle lower (about {y0 - 130})"}

    for label, fn in (("W1_insert_middle_section", w1), ("W2_lofted_3_sections", w2), ("W3_two_side_guides", w3)):
        if not step(label, fn):
            log["stopped"] = f"server exception in {label}"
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

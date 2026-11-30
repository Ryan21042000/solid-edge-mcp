"""BlueSurf 3+ sections diagnostic (NEW scratch part). STOPS at the first server exception (G24). NEVER Recompute.
2 sections OK, 2 sections + guide OK, 3 sections -> E_FAIL / E_NOINTERFACE. Here: log each section's CurveVertices
coordinates, then try 3 sections with
 V1 origins = vertex nearest x = -300 on every section (matched ends)
 V2 origins = vertex nearest x = +300
 V3 three straight LINES (z 0/200/400, y offset 0/-100/0) with matched origins (rules out arcs)
 V4 V1 with ProfileSets profiles
 V5 V1 with guides = [None] * 2 (the doc example's 2-element guide array)
View fitted after every step. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igNatural = 113


def faces_of(f) -> list:
    fs = f.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike8_bluesurf", ".par")))
    log: dict = {"doc": doc.FullName}
    planes = {0: part.resolve_plane(doc, "top")[0], 200: part.resolve_plane(doc, "top", 200)[0],
              400: part.resolve_plane(doc, "top", 400)[0]}

    def vxyz(v) -> list | None:
        p = safe(lambda: v.GetPointData([0.0] * 3))
        p = p[-1] if isinstance(p, tuple) and len(p) and isinstance(p[-1], (list, tuple)) else p
        return [round(c * 1000, 2) for c in p] if p else None

    def arc(z, sag, y0, sketches=True):
        chord = 600
        r = (chord ** 2 / 4 + sag ** 2) / (2 * sag)
        prof = (doc.Sketches.Add() if sketches else doc.ProfileSets.Add()).Profiles.Add(planes[z])
        prof.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -0.3, y0 / 1000, 0.3, y0 / 1000)
        assert prof.End(0) == 0
        return prof

    def line(z, y):
        prof = doc.Sketches.Add().Profiles.Add(planes[z])
        prof.Lines2d.AddBy2Points(-0.3, y / 1000, 0.3, y / 1000)
        assert prof.End(0) == 0
        return prof

    def verts(prof) -> list:
        cv = prof.CurveBody.CurveVertices
        return [cv.Item(i) for i in range(1, cv.Count + 1)]

    def pick(prof, x_target):
        vs = verts(prof)
        return min(vs, key=lambda v: abs((vxyz(v) or [1e9])[0] - x_target))

    def add(profs, origins, guides):
        res = doc.Constructions.BlueSurfs.Add(len(profs), [p.CurveBody.Curves for p in profs], origins, igNatural, 0.0,
                                              igNatural, 0.0, 0, guides, igNatural, 0.0, igNatural, 0.0, False, False)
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

    def result(f) -> dict:
        lo, hi = [math.inf] * 3, [-math.inf] * 3
        for fc in faces_of(f):
            mn, mx = fc.GetExactRange([0.0] * 3, [0.0] * 3)
            lo = [min(a, b * 1000) for a, b in zip(lo, mn)]
            hi = [max(a, b * 1000) for a, b in zip(hi, mx)]
        return {"feature": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType),
                "area_mm2": round(sum(x.Area for x in faces_of(f)) * 1e6, 3),
                "range_mm": [[round(v, 2) for v in lo], [round(v, 2) for v in hi]]}

    def diag():
        p = arc(0, 50, 3000.0)
        out = {"vertex_count": p.CurveBody.CurveVertices.Count, "vertices_mm": [vxyz(v) for v in verts(p)]}
        safe(lambda: setattr(p, "Visible", False))
        return out

    def v_arcs(y0, x_target, sketches=True, guides=None):
        def fn():
            profs = [arc(z, s, y0, sketches) for z, s in ((0, 50), (200, 120), (400, 50))]
            origins = [pick(p, x_target) for p in profs]
            r = result(add(profs, origins, guides if guides is not None else [None] * 3))
            r["origins_mm"] = [vxyz(o) for o in origins]
            return r
        return fn

    def v3():
        profs = [line(0, -5000), line(200, -5100), line(400, -5000)]
        origins = [pick(p, -300) for p in profs]
        r = result(add(profs, origins, [None] * 3))
        r["origins_mm"] = [vxyz(o) for o in origins]
        return r

    plan = [("D_vertex_coordinates", diag), ("V1_matched_origins_minus_x", v_arcs(0.0, -300)),
            ("V2_matched_origins_plus_x", v_arcs(-1000.0, 300)), ("V3_three_lines", v3),
            ("V4_profilesets", v_arcs(-2000.0, -300, sketches=False)),
            ("V5_guides_2xNone", v_arcs(-3000.0, -300, guides=[None, None]))]
    for label, fn in plan:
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

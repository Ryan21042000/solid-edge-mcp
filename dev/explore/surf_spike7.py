"""BlueSurf spike 2 (NEW scratch part). STOPS at the first server exception (G24). NEVER Recompute (G29).
Spike 6: 2 sections OK (exact = ruled blend); 3 sections -> E_NOINTERFACE (0x80004002) with guides [None]*3.
 T1-T4  3 sections (sagitta 50/120/50 at z 0/200/400): guides [None]*2 / [None] / None / tangents igNone 44
 G1     2 sections (sagitta 50 at z 0 and 400) + 1 GUIDE (3-point arc on the Right plane through both section
        midpoints, bulging to y -120 at z 200): NumGuideCurves 1, GuideCurves [guide.CurveBody.Curves]
 TH     thicken the first working curved BlueSurf into NEW body "CHAIR BACK" 15 mm (after Save): ~ area x 15
Origin vertex types are logged. View fitted after every step. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igNatural, igNone = 113, 44


def faces_of(f) -> list:
    fs = f.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def area(f) -> float:
    return round(sum(x.Area for x in faces_of(f)) * 1e6, 3)


def rng(f) -> list:
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for fc in faces_of(f):
        mn, mx = fc.GetExactRange([0.0] * 3, [0.0] * 3)
        lo = [min(a, b * 1000) for a, b in zip(lo, mn)]
        hi = [max(a, b * 1000) for a, b in zip(hi, mx)]
    return [[round(v, 2) for v in lo], [round(v, 2) for v in hi]]


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike7_bluesurf", ".par")))
    log: dict = {"doc": doc.FullName}
    st: dict = {}

    def plane_z(z: float):
        return part.resolve_plane(doc, "top", z)[0] if z else part.resolve_plane(doc, "top")[0]

    def arc(rp, chord: float, sag: float, y0: float):
        r = (chord ** 2 / 4 + sag ** 2) / (2 * sag)
        prof = doc.Sketches.Add().Profiles.Add(rp)
        prof.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -chord / 2000, y0 / 1000, chord / 2000, y0 / 1000)
        assert prof.End(0) == 0
        return prof

    def add(profs: list, guides_arg, n_guides: int = 0, tangent: int = igNatural):
        sections = [p.CurveBody.Curves for p in profs]
        origins = [p.CurveBody.CurveVertices.Item(1) for p in profs]
        res = doc.Constructions.BlueSurfs.Add(len(profs), sections, origins, tangent, 0.0, tangent, 0.0, n_guides,
                                              guides_arg, tangent, 0.0, tangent, 0.0, False, False)
        f = res[0] if isinstance(res, tuple) else res
        return f, [safe(lambda: o.Type) for o in origins]

    def step(label: str, fn) -> bool:
        try:
            with quiet_alerts(app):
                rec = {"ok": True, **(fn() or {})}
        except Exception as e:  # noqa: BLE001
            rec = {"ok": False, "error": repr(e)[:300]}
        log[label] = rec
        se_doc.fit_view(doc)
        return "server threw" not in rec.get("error", "").lower()

    def three(y0: float, guides_arg, tangent: int = igNatural):
        def fn():
            profs = [arc(plane_z(z), 600, s, y0) for s, z in zip((50, 120, 50), (0, 200, 400))]
            f, otypes = add(profs, guides_arg, 0, tangent)
            st.setdefault("curved", f)
            return {"feature": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType), "area_mm2": area(f),
                    "range_mm": rng(f), "origin_types": otypes}
        return fn

    def g1():
        y0 = -4000.0
        profs = [arc(plane_z(z), 600, 50, y0) for z in (0, 400)]
        # guide on the Right plane (x = 0) through model points (0, y0-50, 0) -> (0, y0-120, 200) -> (0, y0-50, 400);
        # model -> sketch coords from the plane's real frame (no guessing of axis directions)
        rp, _ = part.resolve_plane(doc, "right")
        fr = part.plane_frame(doc, rp)

        def uv(p_mm):
            d = [(a - b) / 1000 for a, b in zip(p_mm, fr["origin_mm"])]
            return (sum(x * y for x, y in zip(d, fr["sketch_x"])), sum(x * y for x, y in zip(d, fr["sketch_y"])))

        s, a, e = uv([0, y0 - 50, 0]), uv([0, y0 - 120, 200]), uv([0, y0 - 50, 400])
        gp = doc.Sketches.Add().Profiles.Add(rp)
        gp.Arcs2d.AddByStartAlongEnd(*s, *a, *e)
        assert gp.End(0) == 0
        f, otypes = add(profs, [gp.CurveBody.Curves], 1)
        st.setdefault("curved", f)
        return {"feature": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType), "area_mm2": area(f),
                "range_mm": rng(f), "expect": f"y min about {y0 - 120} at the middle, z 0..400"}

    def th():
        f = st["curved"]
        fcs = faces_of(f)
        doc.Models.AddBody(1, "CHAIR BACK")
        doc.Models.AddThickenFeature(part.igRight, 0.015, len(fcs), fcs)
        doc.Save()
        vol = None
        for m in items(doc.Models):
            if safe(lambda: m.BodyName) == "CHAIR BACK" and safe(lambda: m.Body) is not None:
                vol = round(m.Body.Volume * 1e9, 1)
        a = area(f)
        return {"from": safe(lambda: f.Name), "volume_mm3": vol, "area_x_15": round(a * 15, 1),
                "ratio": round(vol / (a * 15), 4) if vol else None}

    plan = [("T1_3sec_guides_2xNone", three(0.0, [None, None])), ("T2_3sec_guides_1xNone", three(-1000.0, [None])),
            ("T3_3sec_guides_None", three(-2000.0, None)), ("T4_3sec_tangent_igNone", three(-3000.0, [None] * 3, igNone)),
            ("G1_2sec_plus_guide", g1)]
    for label, fn in plan:
        if not step(label, fn):
            log["stopped"] = f"server exception in {label}"
            break
    if "curved" in st and "stopped" not in log:
        step("TH_thicken_chair_back", th)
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

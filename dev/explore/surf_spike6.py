"""BlueSurf spike (NEW scratch part, synchronous). STOPS at the first server exception (G24). NEVER Recompute (G29).
Recipe from the SE 107 API example (SolidEdgePart~BlueSurfs~Add): sketches from doc.Sketches.Add().Profiles.Add(plane),
cross sections = Profile.CurveBody.Curves, origins = Profile.CurveBody.CurveVertices.Item(1), guide array of
Nothing, all tangents igNatural (113), magnitudes 0, NumGuideCurves 0, WantEndCaps False, Periodic False.
 B1 two open arcs (z 0: chord 600 sagitta 50; z 400: sagitta 100), Sketches-based  -> area vs ruled blend 251261.6
 B2 same with ProfileSets-based profiles (what our sketch tools make)
 B3 three sections (sagitta 50 / 120 / 50 at z 0 / 200 / 400): a curved chair back; range must reach y -120
 B4 thicken B3 into NEW body "CHAIR BACK" 15 mm (read after Save): volume ~ area x 15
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
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igNatural = 113


def faces_of(f) -> list:
    fs = f.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def area(f) -> float:
    return round(sum(x.Area for x in faces_of(f)) * 1e6, 3)


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike6_bluesurf", ".par")))
    log: dict = {"doc": doc.FullName}
    st: dict = {}

    def arc(rp, chord: float, sag: float, y0: float, use_sketches: bool):
        r = (chord ** 2 / 4 + sag ** 2) / (2 * sag)
        holder = doc.Sketches.Add() if use_sketches else doc.ProfileSets.Add()
        prof = holder.Profiles.Add(rp)
        prof.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -chord / 2000, y0 / 1000, chord / 2000, y0 / 1000)
        assert prof.End(0) == 0
        return prof

    def bluesurf(profs: list):
        sections = [p.CurveBody.Curves for p in profs]
        origins = [p.CurveBody.CurveVertices.Item(1) for p in profs]
        res = doc.Constructions.BlueSurfs.Add(len(profs), sections, origins, igNatural, 0.0, igNatural, 0.0, 0,
                                              [None] * len(profs), igNatural, 0.0, igNatural, 0.0, False, False)
        return res[0] if isinstance(res, tuple) else res

    def rng(f) -> list:
        lo, hi = [math.inf] * 3, [-math.inf] * 3
        for fc in faces_of(f):
            mn, mx = fc.GetExactRange([0.0] * 3, [0.0] * 3)
            lo = [min(a, b * 1000) for a, b in zip(lo, mn)]
            hi = [max(a, b * 1000) for a, b in zip(hi, mx)]
        return [[round(v, 2) for v in lo], [round(v, 2) for v in hi]]

    def step(label: str, fn) -> bool:
        try:
            with quiet_alerts(app):
                rec = {"ok": True, **(fn() or {})}
        except Exception as e:  # noqa: BLE001
            rec = {"ok": False, "error": repr(e)[:300]}
        log[label] = rec
        se_doc.fit_view(doc)
        return "server threw" not in rec.get("error", "").lower()

    def make(label_y0: float, sags: list[float], zs: list[float], use_sketches: bool):
        profs = [arc(part.resolve_plane(doc, "top", z)[0] if z else part.resolve_plane(doc, "top")[0], 600, s,
                     label_y0, use_sketches) for s, z in zip(sags, zs)]
        f = bluesurf(profs)
        return f

    def b1():
        f = make(0.0, [50, 100], [0, 400], True)
        return {"feature": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType), "area_mm2": area(f),
                "ruled_blend_mm2": 251261.6, "range_mm": rng(f)}

    def b2():
        f = make(-1000.0, [50, 100], [0, 400], False)
        return {"feature": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType), "area_mm2": area(f),
                "range_mm": rng(f)}

    def b3():
        f = make(-2000.0, [50, 120, 50], [0, 200, 400], True)
        st["b3"] = f
        return {"feature": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType), "area_mm2": area(f),
                "range_mm": rng(f), "expect": "y min about -2120 (middle section sagitta 120), z 0..400"}

    def b4():
        f = st["b3"]
        fcs = faces_of(f)
        doc.Models.AddBody(1, "CHAIR BACK")
        doc.Models.AddThickenFeature(part.igRight, 0.015, len(fcs), fcs)
        doc.Save()
        vol = None
        for m in items(doc.Models):
            if safe(lambda: m.BodyName) == "CHAIR BACK" and safe(lambda: m.Body) is not None:
                vol = round(m.Body.Volume * 1e9, 1)
        a = area(f)
        return {"volume_mm3": vol, "area_x_15": round(a * 15, 1),
                "ratio": round(vol / (a * 15), 4) if vol else None}

    for label, fn in (("B1_bluesurf_2_sections_sketches", b1), ("B2_bluesurf_profilesets", b2),
                      ("B3_bluesurf_3_sections", b3), ("B4_thicken_chair_back", b4)):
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

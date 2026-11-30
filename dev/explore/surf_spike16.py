"""Extend, round 2 (NEW scratch part). Doc example (SE 107 ExtendSurfaces.Add1): edges come from the FACE's own
Edges collection (`face.Edges`), owner = doc.Constructions.Item(1); Add1 = extend UP TO a target surface BODY.
Spike 15 used feature / body edges -> E_NOINTERFACE first, then E_FAIL (a failed try may spoil the surface), so
every variant here gets a FRESH arc surface (R925, chord 600, 400 high). Top edge +100 -> area + 611.05 x 100.
 V1 f.Parent.ExtendSurfaces.Add(face, 1, [face.Edges top], 0.1, natural 1)
 V2 doc.Constructions.Item(1).ExtendSurfaces.Add(...same...)
 V3 f.Parent.ExtendSurfaces.AddEx(1, [face.Edges top], 0.1, linear 2)
 V4 f.Parent.ExtendSurfaces.Add1(1, [face.Edges top], 0.0, linear 2, flat surface body at z 500) (extend TO it)
 V5 BlueSurf (B-spline) top edge: AddEx(1, [face.Edges top], 0.1, tangent 3)
STOPS at the first server exception. NEVER Recompute. Plain data only. Writes ONLY a new .par in C:\\SE_MCP_Scratch."""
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
R, CHORD, SAG, H = 925.0, 600.0, 50.0, 400.0
TH = 2 * math.asin(CHORD / 2 / R)
LOG: dict = {}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike16_extend", ".par")))
    log = LOG
    log["doc"] = doc.FullName
    log["expected_after"] = round(R * TH * (H + 100), 3)
    top = part.resolve_plane(doc, "top")[0]
    front = part.resolve_plane(doc, "front")[0]
    fr = part.plane_frame(doc, front)
    stop = {"flag": False}

    def uv(p_mm):
        d = [(a - b) / 1000 for a, b in zip(p_mm, fr["origin_mm"])]
        return (sum(a * b for a, b in zip(d, fr["sketch_x"])), sum(a * b for a, b in zip(d, fr["sketch_y"])))

    def items_of(c) -> list:
        return [c.Item(i) for i in range(1, c.Count + 1)]

    def area_of(feature) -> float | None:
        return safe(lambda: round(sum(f.Area for f in items_of(feature.Faces(1))) * 1e6, 3))

    def z_of(e) -> tuple[float, float]:
        r = safe(lambda: e.GetExactRange([0.0] * 3, [0.0] * 3)) or e.GetRange([0.0] * 3, [0.0] * 3)
        return r[0][2], r[1][2]

    def top_face_edge(feature):
        face = items_of(feature.Faces(1))[0]
        tops = [e for e in items_of(face.Edges) if all(abs(z - H / 1000) < 1e-5 for z in z_of(e))]
        return face, tops

    def arc_surface(x_shift: float):
        prof = doc.ProfileSets.Add().Profiles.Add(top)
        prof.Arcs2d.AddByCenterStartEnd(x_shift / 1000, (R - SAG) / 1000, (x_shift - CHORD / 2) / 1000, 0.0,
                                        (x_shift + CHORD / 2) / 1000, 0.0)
        assert prof.End(0) == 0
        return doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igRight, H / 1000, False)

    def flat_at(z_mm: float, x_shift: float):
        line = doc.ProfileSets.Add().Profiles.Add(front)
        line.Lines2d.AddBy2Points(*uv([x_shift - 400, 0, z_mm]), *uv([x_shift + 400, 0, z_mm]))
        assert line.End(0) == 0
        return doc.Constructions.ExtrudedSurfaces.AddFinite(1, [line], part.igSymmetric, 0.4, False)

    def variant(key: str, feature, call):
        if stop["flag"]:
            log[key] = "skipped (server exception earlier)"
            return
        face, tops = top_face_edge(feature)
        rec = {"face_edges_top": len(tops), "area_before": area_of(feature)}
        try:
            with quiet_alerts(app):
                out = call(face, tops)
                out = out[0] if isinstance(out, tuple) else out
            rec.update({"ok": True, "returned": safe(lambda: out._oleobj_.GetTypeInfo().GetDocumentation(-1)[0]),
                        "area_after": area_of(feature)})
        except Exception as e:  # noqa: BLE001
            rec.update({"ok": False, "error": repr(e)[:220]})
            stop["flag"] = "server threw" in repr(e).lower()
        log[key] = rec
        se_doc.fit_view(doc)

    f1 = arc_surface(0.0)
    variant("V1 f.Parent Add(face, face edge, natural)", f1,
            lambda face, tops: f1.Parent.ExtendSurfaces.Add(face, len(tops), tops, 0.1, 1))
    f2 = arc_surface(1000.0)
    variant("V2 Constructions.Item(1) Add(face, face edge, natural)", f2,
            lambda face, tops: doc.Constructions.Item(1).ExtendSurfaces.Add(face, len(tops), tops, 0.1, 1))
    f3 = arc_surface(2000.0)
    variant("V3 f.Parent AddEx(face edge, linear)", f3,
            lambda face, tops: f3.Parent.ExtendSurfaces.AddEx(len(tops), tops, 0.1, 2))
    f4 = arc_surface(3000.0)
    tgt = flat_at(500.0, 3000.0)
    tgt_body = items_of(tgt.Faces(1))[0].Body
    variant("V4 f.Parent Add1(face edge, 0, linear, target body z 500)", f4,
            lambda face, tops: f4.Parent.ExtendSurfaces.Add1(len(tops), tops, 0.0, 2, tgt_body))
    if not stop["flag"]:
        y0 = -1500.0
        profs = []
        for z, sag in ((0, 50), (400, 100)):
            r = (CHORD ** 2 / 4 + sag ** 2) / (2 * sag)
            p = doc.Sketches.Add().Profiles.Add(part.resolve_plane(doc, "top", z)[0] if z else top)
            p.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -0.3, y0 / 1000, 0.3, y0 / 1000)
            assert p.End(0) == 0
            profs.append(p)
        res = doc.Constructions.BlueSurfs.Add(2, [p.CurveBody.Curves for p in profs],
                                              [p.CurveBody.CurveVertices.Item(1) for p in profs],
                                              113, 0.0, 113, 0.0, 0, [None, None], 113, 0.0, 113, 0.0, False, False)
        bs = res[0] if isinstance(res, tuple) else res
        variant("V5 BlueSurf AddEx(face edge, tangent)", bs,
                lambda face, tops: bs.Parent.ExtendSurfaces.AddEx(len(tops), tops, 0.1, 3))
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        fut = w.submit(run, retry_busy=False)
        try:
            out = fut.result()
        except Exception as e:  # noqa: BLE001
            out = {"partial_log": LOG, "raw_error": repr(e)}
        print(json.dumps(out, indent=1, default=str))
    finally:
        w.stop()

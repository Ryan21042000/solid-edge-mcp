"""Smooth upholstery spike on a NEW scratch part (offline only). User feedback 2026-11-27 on MODEL: too many facets,
cushion / shell fronts too sharp and flat, "try using more surfacing tool to make the model smoother".

 A  SEAT_SPLINE: solid loft through the 15 MODEL seat sections drawn as CLOSED B-SPLINES
    (Profile.BSplineCurves2d.AddByPointsWithCloseOption, every 2nd STEP point) instead of 64-segment polygons.
    Compare volume with the polygon loft (23,956,627 mm3) and count faces (polygon loft: ~64 side faces).
 B  Round the front end-cap edge of SEAT_SPLINE (R 1", then R 1/2" if that fails) -> rounded front.
 C  Surfacing route on the same sections (shifted +X 700 mm): lofted SURFACE through the splines, bounded surfaces
    capping both open ends, StitchSurfaces -> is it a closed solid? ToggleToDesigns -> design body SEAT_SURF?
STOPS at the first "server threw" exception (G24 lesson). Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
DATA = Path(__file__).resolve().parent / "step_sections" / "sections_sketch.json"
VT = pythoncom
POLY_VOL = 23956626.91


def coll(c) -> list:
    return [c.Item(i) for i in range(1, c.Count + 1)]


def spline_profile(doc, plane, offset_mm, pts_mm, every=2, dx=0.0, log=None):
    rp, _ = part.resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    sel = [(p[0] + dx, p[1]) for p in pts_mm[::every]]
    arr = [v / 1000 for p in sel for v in p]
    try:
        prof.BSplineCurves2d.AddByPointsWithCloseOption(4, len(sel), arr, True)
        how = "ArraySize=points"
    except Exception as e:  # noqa: BLE001
        if "server threw" in repr(e).lower():
            raise
        prof.BSplineCurves2d.AddByPointsWithCloseOption(4, len(arr), arr, True)
        how = f"ArraySize=doubles (points failed: {repr(e)[:120]})"
    status = prof.End(1)
    if log is not None:
        log.append({"offset": offset_mm, "n": len(sel), "how": how, "end_status": status,
                    "splines": prof.BSplineCurves2d.Count})
    return prof, (sel[0][0] / 1000, sel[0][1] / 1000), status


def typed_loft_args(profs, origins):
    n = len(profs)
    return (n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p in profs]),
            VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for o in origins]))


def face_count(body) -> int:
    return safe(lambda: body.Faces(1).Count, -1)


def run(app):
    require_no_teamcenter_mode(app)
    sections = json.loads(DATA.read_text())["seat"]["sections"]
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "spline_loft_spike", ".par")))
    log: dict = {"doc": doc.FullName}

    # ---- A: solid loft through closed splines
    A: dict = {"profiles": []}
    log["A"] = A
    try:
        doc.Models.AddBody(1, "SEAT_SPLINE")
        profs, origins = [], []
        for s in sections:
            p, o, st = spline_profile(doc, "front", s["offset_mm"], s["points_mm"], log=A["profiles"])
            if st != 0:
                A["error"] = f"profile at offset {s['offset_mm']} End status {st}"
                return log
            profs.append(p)
            origins.append(o)
        n, pa, ta, oa = typed_loft_args(profs, origins)
        with quiet_alerts(app):
            doc.Models.AddLoftedProtrusion(n, pa, ta, oa, VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight,
                                           44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
        for p in profs:
            safe(lambda: setattr(p, "Visible", False))
        m = part._model_named(doc, "SEAT_SPLINE")
        A.update({"ok": True, "volume_mm3": round(m.Body.Volume * 1e9, 1),
                  "vs_polygon_loft_pct": round((m.Body.Volume * 1e9 / POLY_VOL - 1) * 100, 3),
                  "faces": face_count(m.Body), "box": part._body_info(m)})
    except Exception as e:  # noqa: BLE001
        A.update({"ok": False, "error": repr(e)[:300]})
        if "server threw" in repr(e).lower():
            return log
        with quiet_alerts(app):
            doc.Save()
        return log

    # ---- B: round the front cap edge(s)
    B: dict = {}
    log["B"] = B
    y_front = -sections[0]["offset_mm"]  # front-plane offset +d = plane y = -d
    box = {"min": [-400.0, y_front - 1.0, 250.0], "max": [400.0, y_front + 1.0, 500.0]}
    found = part.find_edges(doc, "SEAT_SPLINE", None, box)
    B["front_edges"] = [d for _, d in found]
    for r in (25.4, 12.7):
        if not found:
            break
        try:
            v0 = part._model_named(doc, "SEAT_SPLINE").Body.Volume
            edges = [e for e, _ in found]
            with quiet_alerts(app):
                part._model_named(doc, "SEAT_SPLINE").Rounds.Add(len(edges), edges, [r / 1000] * len(edges))
            m = part._model_named(doc, "SEAT_SPLINE")
            B[f"R{r}"] = {"ok": True, "volume_change_mm3": round((m.Body.Volume - v0) * 1e9, 1),
                          "faces": face_count(m.Body), "box": part._body_info(m)}
            break
        except Exception as e:  # noqa: BLE001
            B[f"R{r}"] = {"ok": False, "error": repr(e)[:300]}
            if "server threw" in repr(e).lower():
                return log
            found = part.find_edges(doc, "SEAT_SPLINE", None, box)

    # ---- C: surfacing route (lofted surface + bounded caps + stitch)
    C: dict = {}
    log["C"] = C
    try:
        profs, origins = [], []
        for s in sections:
            p, o, st = spline_profile(doc, "front", s["offset_mm"], s["points_mm"], dx=700.0)
            profs.append(p)
            origins.append(o)
        n, pa, ta, oa = typed_loft_args(profs, origins)
        n0 = doc.Constructions.Count
        with quiet_alerts(app):
            surf = doc.Constructions.LoftedSurfaces.Add(n, pa, ta, oa, 44, 44, 44, 0.0, 44, 0.0, 0,
                                                        VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), False)
        surf = surf[0] if isinstance(surf, tuple) else surf
        for p in profs:
            safe(lambda: setattr(p, "Visible", False))
        C["lofted_surface"] = {"name": safe(lambda: surf.Name), "mode": safe(lambda: surf.ModelingModeType),
                               "faces": safe(lambda: surf.Faces(1).Count)}
        edges = coll(surf.Edges(1))
        y_back = -sections[-1]["offset_mm"]

        def at_y(e, y):
            lo, hi = e.GetRange([0.0] * 3, [0.0] * 3)
            return abs(lo[1] * 1000 - y) < 0.5 and abs(hi[1] * 1000 - y) < 0.5
        front = [e for e in edges if at_y(e, y_front)]
        back = [e for e in edges if at_y(e, y_back)]
        C["open_edges"] = {"total": len(edges), "front": len(front), "back": len(back)}
        caps = []
        for name, es in (("front", front), ("back", back)):
            res = doc.Constructions.SurfaceByBoundaries.Add(len(es), es)
            cap = res[0] if isinstance(res, tuple) else res
            caps.append(cap)
            C[f"cap_{name}"] = {"name": safe(lambda: cap.Name), "mode": safe(lambda: cap.ModelingModeType)}
        new_cms = [doc.Constructions.Item(i) for i in range(n0 + 1, doc.Constructions.Count + 1)]
        bodies = [cm.Body for cm in new_cms if safe(lambda: cm.Body) is not None]
        C["construction_bodies_to_stitch"] = len(bodies)
        with quiet_alerts(app):
            st = doc.Constructions.StitchSurfaces.Add(len(bodies), bodies)
        st = st[0] if isinstance(st, tuple) else st
        C["stitch"] = {"name": safe(lambda: st.Name), "mode": safe(lambda: st.ModelingModeType)}
        solids = []
        for i in range(1, doc.Constructions.Count + 1):
            cm = doc.Constructions.Item(i)
            b = safe(lambda: cm.Body)
            if b is not None and safe(lambda: b.IsSolid):
                solids.append((cm, b))
        C["solid_construction_bodies"] = len(solids)
        if solids:
            cm, b = solids[-1]
            C["stitched_volume_mm3"] = round(safe(lambda: b.Volume, 0.0) * 1e9, 1)
            before = {safe(lambda: m.BodyName) for m in part._design_models(doc)}
            with quiet_alerts(app):
                doc.Models.ToggleToDesigns.Add(1, [b])
            new = [m for m in part._design_models(doc) if safe(lambda: m.BodyName) not in before]
            if new:
                safe(lambda: setattr(new[0], "BodyName", "SEAT_SURF"))
                C["toggled_design_body"] = part._body_info(new[0])
                C["toggled_faces"] = face_count(new[0].Body)
            else:
                C["toggled_design_body"] = None
    except Exception as e:  # noqa: BLE001
        C["error"] = repr(e)[:300]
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

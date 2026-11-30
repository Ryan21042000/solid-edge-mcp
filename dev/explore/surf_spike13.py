"""Surfacing spike 13 - Trim with REAL edges on the surface, Extend with body edges (NEW scratch part).
STOPS at the first server exception (G24). NEVER Recompute (G29). Only plain data leaves the COM thread.
Spike 12: Trim with sketch curves -> E_NOINTERFACE / E_FAIL; Extend with feature edges -> E_NOINTERFACE / E_FAIL.
 TA Trim the arc surface (cylinder R925, chord 600, 400 high) by a D100 circle PROJECTED onto it (ProjectCurve
    igBoth/82): tools = the projected curve's edges -> area = arc - patch or patch (patch = numeric integral).
 TB Trim a planar bounded surface (400 x 300) by a D100 circle projected onto it -> 120000 - 7853.98 or 7853.98.
 EA Extend the arc surface's top edge 100, edge/face taken from the construction BODY: Add natural / AddEx tangent.
 EB Extend a LOFTED (B-spline) surface's top edge 100 with AddEx tangent-continuous (non-analytic face).
View fitted after every step. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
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
R, CHORD, SAG, H = 925.0, 600.0, 50.0, 400.0
TH = 2 * math.asin(CHORD / 2 / R)
VT = pythoncom


def faces_of(obj) -> list:
    fs = obj.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def edges_of(obj) -> list:
    es = obj.Edges(1)
    return [es.Item(i) for i in range(1, es.Count + 1)]


def area(obj) -> float | None:
    return safe(lambda: round(sum(f.Area for f in faces_of(obj)) * 1e6, 3))


def patch_area(r_circle: float, r_cyl: float, n: int = 20000) -> float:
    """Area of the D(2r) circle (in the XZ plane) projected along Y onto a cylinder of radius r_cyl (axis Z)."""
    h = 2 * r_circle / n
    tot = 0.0
    for i in range(n):
        x = -r_circle + (i + 0.5) * h
        tot += 2 * math.sqrt(r_circle ** 2 - x ** 2) * r_cyl / math.sqrt(r_cyl ** 2 - x ** 2) * h
    return tot


LOG: dict = {}  # module level so a harness can print the partial log when a step throws


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike13", ".par")))
    log = LOG
    log["doc"] = doc.FullName
    stop = {"flag": False}
    top = part.resolve_plane(doc, "top")[0]
    front = part.resolve_plane(doc, "front")[0]

    def attempt(bucket: dict, key: str, fn):
        if stop["flag"]:
            bucket[key] = "skipped (server exception earlier)"
            return None
        try:
            with quiet_alerts(app):
                out = fn()
            bucket[key] = {"ok": True, "name": safe(lambda: (out[0] if isinstance(out, tuple) else out).Name)}
            return out[0] if isinstance(out, tuple) else out
        except Exception as e:  # noqa: BLE001
            bucket[key] = {"ok": False, "error": repr(e)[:220]}
            if "server threw" in repr(e).lower():
                stop["flag"] = True
            return None

    def newest(n0: int):
        return doc.Constructions.Item(doc.Constructions.Count) if doc.Constructions.Count > n0 else None

    def arc_surface(y0: float):
        prof = doc.ProfileSets.Add().Profiles.Add(top)
        prof.Arcs2d.AddByCenterStartEnd(0.0, (y0 + R - SAG) / 1000, -0.3, y0 / 1000, 0.3, y0 / 1000)
        assert prof.End(0) == 0
        n0 = doc.Constructions.Count
        f = doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igRight, H / 1000, False)
        return f, newest(n0)

    def sketch_circle_on(rp, p_mm, r_mm):
        fr = part.plane_frame(doc, rp)
        d = [(a - b) / 1000 for a, b in zip(p_mm, fr["origin_mm"])]
        cx = sum(a * b for a, b in zip(d, fr["sketch_x"]))
        cy = sum(a * b for a, b in zip(d, fr["sketch_y"]))
        prof = doc.Sketches.Add().Profiles.Add(rp)
        prof.Circles2d.AddByCenterRadius(cx, cy, r_mm / 1000)
        assert prof.End(0) == 0
        return prof

    def project(prof, face, rp):
        n0 = doc.Constructions.Count
        doc.Constructions.ProjectCurves.Add(prof.CurveBody.Curves.Item(1), face, rp, 6, 82)
        return newest(n0)

    # ---- TA: trim arc surface by projected circle edges
    TA: dict = {}
    f, cm = arc_surface(0.0)
    a0 = area(cm.Body)
    pc = project(sketch_circle_on(front, [0, 0, 200], 50), faces_of(cm.Body)[0], front)
    tools = edges_of(pc.Body) if pc is not None else []
    TA.update({"area_before": a0, "projected_edges": len(tools)})
    for side in (1, 2):
        res = attempt(TA, f"TrimSurfaces.Add(projected edges, side {side})",
                      lambda: cm.TrimSurfaces.Add(len(tools), tools, side))
        if res is not None:
            p = patch_area(50, R)
            TA.update({"side": side, "area_after": safe(lambda: area(cm.Body)), "expected_hole": round(a0 - p, 3),
                       "expected_patch": round(p, 3)})
            break
        if stop["flag"]:
            break
    log["TA_trim_arc_by_projected_circle"] = TA
    se_doc.fit_view(doc)

    # ---- TB: trim planar bounded surface by a circle projected onto it
    TB: dict = {}
    if not stop["flag"]:
        prof = doc.Sketches.Add().Profiles.Add(top)
        pts = [(1.0, 0.0), (1.4, 0.0), (1.4, 0.3), (1.0, 0.3)]
        ln = [prof.Lines2d.AddBy2Points(*a, *b) for a, b in zip(pts, pts[1:] + pts[:1])]
        for i, line in enumerate(ln):
            prof.Relations2d.AddKeypoint(line, part.igLineEnd, ln[(i + 1) % 4], part.igLineStart)
        assert prof.End(0) == 0
        cs = prof.CurveBody.Curves
        n0 = doc.Constructions.Count
        doc.Constructions.SurfaceByBoundaries.Add(4, [cs.Item(i) for i in range(1, 5)])
        pcm = newest(n0)
        up = part.resolve_plane(doc, "top", 100)[0]
        circ = sketch_circle_on(up, [1200, 150, 100], 50)
        pc2 = project(circ, faces_of(pcm.Body)[0], up)
        tools2 = edges_of(pc2.Body) if pc2 is not None else []
        TB.update({"area_before": safe(lambda: area(pcm.Body)), "pcm_body_after_projection": safe(lambda: pcm.Body is not None, "Body read FAILED"), "projected_edges": len(tools2)})
        for side in (1, 2):
            res = attempt(TB, f"TrimSurfaces.Add(projected edges, side {side})",
                          lambda: pcm.TrimSurfaces.Add(len(tools2), tools2, side))
            if res is not None:
                TB.update({"side": side, "area_after": safe(lambda: area(pcm.Body)),
                           "expected_hole": round(120000 - math.pi * 2500, 3), "expected_disc": round(math.pi * 2500, 3)})
                break
            if stop["flag"]:
                break
        log["TB_trim_plane_by_projected_circle"] = TB
        se_doc.fit_view(doc)

    # ---- EA: extend the arc top edge, edge + face from the construction body
    EA: dict = {}
    if not stop["flag"]:
        f2, cm2 = arc_surface(-1000.0)
        a0 = area(cm2.Body)
        top_e = [e for e in edges_of(cm2.Body)
                 if all(abs(v - 0.4) < 1e-6 for v in (e.GetRange([0.0] * 3, [0.0] * 3)[0][2],
                                                     e.GetRange([0.0] * 3, [0.0] * 3)[1][2]))]
        face = faces_of(cm2.Body)[0]
        EA.update({"area_before": a0, "top_edges": len(top_e)})
        res = attempt(EA, "Add(body face, body edge, natural)", lambda: cm2.ExtendSurfaces.Add(face, len(top_e), top_e, 0.1, 1))
        if res is None and not stop["flag"]:
            res = attempt(EA, "AddEx(body edge, tangent)", lambda: cm2.ExtendSurfaces.AddEx(len(top_e), top_e, 0.1, 3))
        if res is not None:
            EA.update({"area_after": area(cm2.Body), "expected_after": round(R * TH * (H + 100), 3)})
        log["EA_extend_arc_body_edge"] = EA
        se_doc.fit_view(doc)

    # ---- EB: extend a lofted (B-spline) surface's top edge with AddEx
    EB: dict = {}
    if not stop["flag"]:
        y0 = -2000.0

        def arc_prof(z, sag):
            r = (CHORD ** 2 / 4 + sag ** 2) / (2 * sag)
            p = doc.ProfileSets.Add().Profiles.Add(part.resolve_plane(doc, "top", z)[0] if z else top)
            p.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -0.3, y0 / 1000, 0.3, y0 / 1000)
            assert p.End(0) == 0
            return p

        p1, p2 = arc_prof(0, 50), arc_prof(400, 100)
        org = [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(part._profile_origin(p))) for p in (p1, p2)]
        n0 = doc.Constructions.Count
        doc.Constructions.LoftedSurfaces.Add(
            2, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p1._oleobj_, p2._oleobj_]), VARIANT(VT.VT_ARRAY | VT.VT_I4, [48, 48]),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, org), 44, 44, 44, 0.0, 44, 0.0, 0, VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []),
            False)
        lcm = newest(n0)
        EB["body_read_before_save"] = safe(lambda: lcm.Body is not None, "Body read FAILED (deferred?)")
        doc.Save()  # G29: lofted results are deferred until Save
        a0 = area(lcm.Body)
        top_e = [e for e in edges_of(lcm.Body)
                 if all(abs(v - 0.4) < 1e-6 for v in (e.GetRange([0.0] * 3, [0.0] * 3)[0][2],
                                                     e.GetRange([0.0] * 3, [0.0] * 3)[1][2]))]
        EB.update({"area_before": a0, "top_edges": len(top_e)})
        res = attempt(EB, "AddEx(body edge, tangent)", lambda: lcm.ExtendSurfaces.AddEx(len(top_e), top_e, 0.1, 3))
        if res is None and not stop["flag"]:
            res = attempt(EB, "AddEx(body edge, linear 2)", lambda: lcm.ExtendSurfaces.AddEx(len(top_e), top_e, 0.1, 2))
        if res is not None:
            r_ = safe(lambda: lcm.Body.GetExactRange([0.0] * 3, [0.0] * 3))
            EB.update({"area_after": area(lcm.Body),
                       "z_max_after_mm": round(r_[1][2] * 1000, 2) if r_ else None,
                       "expect": "area grows ~ top arc length x 100; z max rises toward 500 (extension follows the tangent)"})
        log["EB_extend_lofted_addex"] = EB
        se_doc.fit_view(doc)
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

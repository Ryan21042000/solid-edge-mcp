"""Extend the USER's way (2026-11-24: select ONE edge of a surface, drag outward; extend only, never shorten).
Owner = feature.Parent (like Trim; spike 12: Constructions.Item -> E_NOINTERFACE, feature.Parent -> E_FAIL = closer).
NEW scratch part. STOPS at the first server exception (G24). NEVER Recompute (G29). Plain data only out of the job.
Arc surface R925 chord 600 400 high (cylinder = ANALYTIC: doc says only igESNatural 1 works, via Add(face, ...)):
 E1 Add(feature face, 1, [feature top edge], 0.1, natural)      top edge up 100: area + 611.05 x 100
 E2 Add(body face,    1, [body top edge],    0.1, natural)
 E3 Add(feature Faces collection, 1, [feature top edge], 0.1, natural)
 E4 AddEx(1, [feature top edge], 0.1, linear 2)
 E5 SIDE (straight) edge, Add natural 0.1: grows along the arc -> area + 400 x 100 (arc length distance)
 E6 BlueSurf (B-spline, NOT analytic), top edge, AddEx tangent-continuous 3 / linear 2
Stops at the first variant that works per surface. View fitted after every step.
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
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
        doc.SaveAs(str(unique_scratch_path("", "surf_spike15_extend", ".par")))
    log = LOG
    log["doc"] = doc.FullName
    top = part.resolve_plane(doc, "top")[0]
    stop = {"flag": False}

    def coll_items(c) -> list:
        return [c.Item(i) for i in range(1, c.Count + 1)]

    def area_of(feature) -> float | None:
        return safe(lambda: round(sum(f.Area for f in coll_items(feature.Faces(1))) * 1e6, 3))

    def exact_rng(e):
        r = safe(lambda: e.GetExactRange([0.0] * 3, [0.0] * 3)) or e.GetRange([0.0] * 3, [0.0] * 3)
        return r

    def edges_at_z(edges: list, z_m: float) -> list:
        return [e for e in edges if all(abs(v - z_m) < 1e-5 for v in (exact_rng(e)[0][2], exact_rng(e)[1][2]))]

    def side_edges(edges: list) -> list:  # straight vertical edges spanning z 0..0.4
        return [e for e in edges if abs(exact_rng(e)[0][2]) < 1e-5 and abs(exact_rng(e)[1][2] - H / 1000) < 1e-5
                and abs(exact_rng(e)[0][0] - exact_rng(e)[1][0]) < 1e-6]

    def arc_surface(x_shift: float):
        prof = doc.ProfileSets.Add().Profiles.Add(top)
        prof.Arcs2d.AddByCenterStartEnd(x_shift / 1000, (R - SAG) / 1000, (x_shift - CHORD / 2) / 1000, 0.0,
                                        (x_shift + CHORD / 2) / 1000, 0.0)
        assert prof.End(0) == 0
        return doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igRight, H / 1000, False)

    def attempt(bucket: dict, key: str, feature, fn) -> bool:
        if stop["flag"]:
            bucket[key] = "skipped (server exception earlier)"
            return False
        a0 = area_of(feature)
        try:
            with quiet_alerts(app):
                fn()
            bucket[key] = {"ok": True, "area_before": a0, "area_after": area_of(feature)}
            return True
        except Exception as e:  # noqa: BLE001
            bucket[key] = {"ok": False, "error": repr(e)[:220]}
            stop["flag"] = "server threw" in repr(e).lower()
            return False

    # ---- top edge of an analytic (cylindrical) surface
    T: dict = {"expected_after_top_extend": round(R * TH * (H + 100), 3)}
    f = arc_surface(0.0)
    cm = f.Parent
    fedges = coll_items(f.Edges(1))
    top_f = edges_at_z(fedges, H / 1000)
    T["feature_top_edges"] = len(top_f)
    face_f = coll_items(f.Faces(1))[0]
    variants = [
        ("E1 Add(feature face, feature edge, natural)", lambda: cm.ExtendSurfaces.Add(face_f, 1, top_f, 0.1, 1)),
        ("E2 Add(body face, body edge, natural)",
         lambda: cm.ExtendSurfaces.Add(coll_items(cm.Body.Faces(1))[0], 1,
                                       edges_at_z(coll_items(cm.Body.Edges(1)), H / 1000), 0.1, 1)),
        ("E3 Add(Faces collection, feature edge, natural)", lambda: cm.ExtendSurfaces.Add(f.Faces(1), 1, top_f, 0.1, 1)),
        ("E4 AddEx(feature edge, linear)", lambda: cm.ExtendSurfaces.AddEx(1, top_f, 0.1, 2)),
    ]
    for key, fn in variants:
        if attempt(T, key, f, fn):
            break
    log["top_edge_analytic"] = T
    se_doc.fit_view(doc)

    # ---- side edge (along the arc)
    S: dict = {"expected_after_side_extend": round(R * TH * H + 100 * H, 3)}
    if not stop["flag"]:
        g = arc_surface(1000.0)
        gcm = g.Parent
        sides = side_edges(coll_items(g.Edges(1)))
        S["side_edges_found"] = len(sides)
        if sides:
            gface = coll_items(g.Faces(1))[0]
            for key, fn in (("E5 Add(face, side edge, natural)", lambda: gcm.ExtendSurfaces.Add(gface, 1, sides[:1], 0.1, 1)),
                            ("E5b AddEx(side edge, linear)", lambda: gcm.ExtendSurfaces.AddEx(1, sides[:1], 0.1, 2))):
                if attempt(S, key, g, fn):
                    break
    log["side_edge_analytic"] = S
    se_doc.fit_view(doc)

    # ---- BlueSurf (B-spline): top edge with AddEx
    B: dict = {}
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
        bcm = bs.Parent
        btop = edges_at_z(coll_items(bs.Edges(1)), H / 1000)
        B["bluesurf_top_edges"] = len(btop)
        for key, fn in (("E6 AddEx(top edge, tangent 3)", lambda: bcm.ExtendSurfaces.AddEx(1, btop, 0.1, 3)),
                        ("E6b AddEx(top edge, linear 2)", lambda: bcm.ExtendSurfaces.AddEx(1, btop, 0.1, 2)),
                        ("E6c Add(face, top edge, natural)",
                         lambda: bcm.ExtendSurfaces.Add(coll_items(bs.Faces(1))[0], 1, btop, 0.1, 1))):
            if attempt(B, key, bs, fn):
                rr = safe(lambda: bcm.Body.GetExactRange([0.0] * 3, [0.0] * 3))
                B["z_max_after_mm"] = round(rr[1][2] * 1000, 2) if rr else None
                break
    log["top_edge_bluesurf"] = B
    se_doc.fit_view(doc)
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

"""Surface-network spike (user's SolidWorks workflow: view sketches -> 3D curves -> surfaces -> stitch -> solid).
NEW scratch part, synchronous, NEVER Recompute. Each test is logged and the run continues past failures.

S1 CROSS CURVE   top-view spline x 2nd side-view spline -> CrossCurves.Add -> one 3D curve (range, end points)
S2 BOUNDED PATCH 4 keypoint curves (shared corners) -> SurfaceByBoundaries.Add / Add3 (+ centre guide wire = crown)
S3 TANGENCY      a 2nd patch on S2's edge: Add3 natural vs tangent (50) -> angle between the normals at the join
S4 STITCH SOLID  crowned top + 4 walls + bottom (all bounded) -> StitchSurfaces.Add -> solid? -> ToggleToDesigns
S5 INTERSECT     oversized surfaces (extruded wall tube, crowned top, flat bottom) -> IntersectSurfaces.AddByAutoTrim
Run: .venv\\Scripts\\python.exe explore\\surf_net_spike.py [--only S1,S2]"""
from __future__ import annotations

import json
import math
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import surf_lib  # noqa: E402
from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
ARGS = sys.argv[1:]
ONLY = set(ARGS[ARGS.index("--only") + 1].split(",")) if "--only" in ARGS else None
NAT, TAN, CURV = 113, 50, 171


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    safe(lambda: doc.SuspendLiveRules(True))
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_net_spike", ".par")))
    cons = doc.Constructions
    log: dict = {"doc": doc.FullName}

    # ---------------- helpers ----------------
    def kp(pts):
        return surf_lib.keypoint_curve(doc, pts)

    def edge_of(feat):
        es = feat.Edges(1)
        return es.Item(1)

    def first(res):
        return res[0] if isinstance(res, tuple) else res

    def newest(n0):
        return [cons.Item(i) for i in range(n0 + 1, cons.Count + 1)]

    def faces(obj):
        fs = obj.Faces(1)
        return [fs.Item(i) for i in range(1, fs.Count + 1)]

    def rng(obj):
        r = obj.GetRange([0.0] * 3, [0.0] * 3)
        return [[round(v * 1000, 2) for v in r[0]], [round(v * 1000, 2) for v in r[1]]]

    def area(obj):
        return round(sum(f.Area for f in faces(obj)) * 1e6, 1)

    def normal_at(face, p_mm):
        r = face.GetParamAtPoint(1, [c / 1000 for c in p_mm], [0.0, 0.0], [0.0], [0.0, 0.0], [0])
        prm = list(r[3])
        n = face.GetNormal(1, prm, [0.0] * 3)
        n = n[-1] if isinstance(n, tuple) else n
        return [float(v) for v in n], round(float(r[2][0]) * 1000, 3)

    def join_angle(f1, f2, p_mm):
        n1, d1 = normal_at(f1, p_mm)
        n2, d2 = normal_at(f2, p_mm)
        dot = max(-1.0, min(1.0, sum(a * b for a, b in zip(n1, n2))))
        a = math.degrees(math.acos(dot))
        return {"angle_deg": round(min(a, 180 - a), 2), "dev_mm": [d1, d2]}

    def sketch_spline(base, pts_mm):
        rp, fr = part.resolve_plane(doc, base, 0.0)
        fr = part.plane_frame(doc, rp)
        o, sx, sy = fr["origin_mm"], fr["sketch_x"], fr["sketch_y"]
        uv = [(sum((p[i] - o[i]) * sx[i] for i in range(3)) / 1000, sum((p[i] - o[i]) * sy[i] for i in range(3)) / 1000)
              for p in pts_mm]
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        prof.BSplineCurves2d.AddByPoints(4, len(uv), [v for q in uv for v in q])
        if prof.End(0) != 0:
            raise RuntimeError("profile did not validate")
        return prof

    def step(key, fn):
        if ONLY and key not in ONLY:
            return
        try:
            log[key] = fn()
        except Exception as e:  # noqa: BLE001
            log[key] = {"error": repr(e)[:300],
                        "where": [ln.strip() for ln in traceback.format_exc().splitlines() if "surf_net" in ln][-2:]}

    # ---------------- S1 cross curve ----------------
    def s1():
        out = {}
        # plan curve (top view): front outline bowing forward; side curve (right view): rising profile
        plan = [(-200, -100, 0), (-100, -125, 0), (0, -132, 0), (100, -125, 0), (200, -100, 0)]
        side = [(0, -160, 10), (0, -132, 40), (0, -110, 55), (0, -80, 60)]
        p1 = sketch_spline("top", plan)
        p2 = sketch_spline("right", side)
        tries = [("profiles", lambda: ([p1], [p2])),
                 ("curves_item", lambda: ([p1.CurveBody.Curves.Item(1)], [p2.CurveBody.Curves.Item(1)])),
                 ("curvebody", lambda: ([p1.CurveBody], [p2.CurveBody]))]
        for name, args in tries:
            n0 = cons.Count
            try:
                a, b = args()
                cc = first(cons.CrossCurves.Add(1, a, 1, b))
                out["worked_with"] = name
                out["feature"] = safe(lambda: cc.Name)
                out["mode"] = safe(lambda: cc.ModelingModeType)
                out["new_constructions"] = [safe(lambda: c.Type) for c in newest(n0)]
                es = cc.Edges(1)
                out["edges"] = es.Count
                e = es.Item(1)
                out["range_mm"] = rng(e)
                ex = e.GetEndPoints([0.0] * 3, [0.0] * 3)
                out["ends_mm"] = [[round(v * 1000, 2) for v in ex[0]], [round(v * 1000, 2) for v in ex[1]]]
                break
            except Exception as ex:  # noqa: BLE001
                out[f"fail_{name}"] = repr(ex)[:160]
        return out

    # ---------------- S2 bounded crowned patch ----------------
    W, D = 200.0, 150.0          # half sizes

    def edge_pts(a, b, rise, n=7):
        """Curve a->b bowing up by `rise` (sin), n points; a, b exact corners."""
        return [tuple(a[k] + (b[k] - a[k]) * i / (n - 1) for k in range(2)) + (a[2] + (b[2] - a[2]) * i / (n - 1)
                + rise * math.sin(math.pi * i / (n - 1)),) for i in range(n)]

    A, B, Cc, Dd = (-W, -D, 0.0), (W, -D, 0.0), (W, D, 0.0), (-W, D, 0.0)
    st: dict = {}

    def s2():
        out = {}
        crv = {"AB": kp(edge_pts(A, B, 30)), "BC": kp(edge_pts(B, Cc, 20)),
               "CD": kp(edge_pts(Cc, Dd, 30)), "DA": kp(edge_pts(Dd, A, 20))}
        st["crv"] = crv
        edges = [edge_of(crv[k]) for k in ("AB", "BC", "CD", "DA")]
        # 2a plain Add
        n0 = cons.Count
        try:
            r = cons.SurfaceByBoundaries.Add(4, edges)
            f = first(r)
            out["add"] = {"feature": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType),
                          "area_mm2": area(f), "range_mm": rng(f.Faces(1).Item(1))}
            st["plain"] = f
        except Exception as ex:  # noqa: BLE001
            out["add"] = {"error": repr(ex)[:200]}
        # 2b Add3 + centre guide wire (crown 80 at the middle)
        g = kp([(0, -D, 30), (0, -D / 2, 68), (0, 0, 80), (0, D / 2, 68), (0, D, 30)])
        st["guide"] = g
        edges = [edge_of(crv[k]) for k in ("AB", "BC", "CD", "DA")]
        variants = [("empty_lists", lambda: cons.SurfaceByBoundaries.Add3(4, edges, 0, [], [], 0, [], 1,
                                                                            [edge_of(g)], False, 0)),
                    ("none_lists", lambda: cons.SurfaceByBoundaries.Add3(4, edges, 0, [None], [0], 0, [None], 1,
                                                                           [edge_of(g)], False, 0)),
                    ("natural_all", lambda: cons.SurfaceByBoundaries.Add3(4, edges, 4, edges, [NAT] * 4, 0, [None], 1,
                                                                            [edge_of(g)], False, 0))]
        for name, fn in variants:
            try:
                f = first(fn())
                out["add3_guide"] = {"variant": name, "feature": safe(lambda: f.Name),
                                     "mode": safe(lambda: f.ModelingModeType), "area_mm2": area(f),
                                     "range_mm": rng(f.Faces(1).Item(1))}
                st["crowned"] = f
                break
            except Exception as ex:  # noqa: BLE001
                out[f"add3_fail_{name}"] = repr(ex)[:160]
        out["constructions_added"] = cons.Count - n0
        return out

    # ---------------- S3 tangency across a join ----------------
    def s3():
        out = {}
        # wall rising from the back edge, leaning back: C -> C' -> D' -> D
        Cu, Du = (W, D + 60, 150.0), (-W, D + 60, 150.0)
        up1 = kp([Cc, (W, D + 10, 75.0), Cu])
        top = kp(edge_pts(Cu, Du, 25))
        up2 = kp([Du, (-W, D + 10, 75.0), Dd])
        res = {}
        for bname in ("plain", "crowned"):
            base = st.get(bname)
            if base is None:
                res[bname] = {"error": "needs S2"}
                continue
            bface = base.Faces(1).Item(1)
            bes = bface.Edges
            backs = []
            for i in range(1, bes.Count + 1):
                e = bes.Item(i)
                ex = e.GetEndPoints([0.0] * 3, [0.0] * 3)
                p, q = [v * 1000 for v in ex[0]], [v * 1000 for v in ex[1]]
                if abs(p[1] - D) < 1 and abs(q[1] - D) < 1:      # GetRange boxes are loose: use the end points
                    backs.append(e)
            nb = len(backs)
            es = backs + [edge_of(up1), edge_of(top), edge_of(up2)]
            if bname == "crowned":
                continue
            for name, tt, fm in (("natural", NAT, 0), ("tangent", TAN, 0), ("tangent_fm1", TAN, 1),
                                 ("tangent_fm2", TAN, 2), ("curvature_fm1", CURV, 1)):
                key = f"{bname}_{name}"
                try:
                    f = first(cons.SurfaceByBoundaries.Add3(len(es), es, nb, backs, [tt] * nb, nb, [bface] * nb,
                                                            0, [None], False, fm))
                    res[key] = {"faces": f.Faces(1).Count, "area_mm2": area(f), "name": safe(lambda: f.Name)}
                    safe(lambda: setattr(f, "Visible", False))
                except Exception as ex:  # noqa: BLE001
                    res[key] = {"error": repr(ex)[:120], "back_edges": nb}
        out["wall_variants"] = res
        return out

    # ---------------- S4 closed set -> stitch -> solid ----------------
    def s4():
        out = {}
        dx = 700.0
        sh = lambda p: (p[0] + dx, p[1], p[2])  # noqa: E731
        a, b, c, d = map(sh, (A, B, Cc, Dd))
        z0 = -100.0
        ab, bc, cd, da = (kp(edge_pts(a, b, 30)), kp(edge_pts(b, c, 20)), kp(edge_pts(c, d, 30)), kp(edge_pts(d, a, 20)))
        g = kp([sh((0, -D, 30)), sh((0, -D / 2, 68)), sh((0, 0, 80)), sh((0, D / 2, 68)), sh((0, D, 30))])
        lo = {k: (p[0], p[1], z0) for k, p in zip("abcd", (a, b, c, d))}
        vert = {k: kp([p, (p[0], p[1], (p[2] + z0) / 2), lo[k]]) for k, p in zip("abcd", (a, b, c, d))}
        bot = {"ab": kp([lo["a"], lo["b"]]), "bc": kp([lo["b"], lo["c"]]), "cd": kp([lo["c"], lo["d"]]),
               "da": kp([lo["d"], lo["a"]])}
        n0 = cons.Count
        made = {}
        try:
            made["top"] = first(cons.SurfaceByBoundaries.Add3(4, [edge_of(x) for x in (ab, bc, cd, da)], 0, [], [],
                                                              0, [], 1, [edge_of(g)], False, 0))
        except Exception as ex:  # noqa: BLE001
            out["top_add3_error"] = repr(ex)[:160]
            made["top"] = first(cons.SurfaceByBoundaries.Add(4, [edge_of(x) for x in (ab, bc, cd, da)]))
        for k, (p, q), topc in (("front", "ab", ab), ("right", "bc", bc), ("back", "cd", cd), ("left", "da", da)):
            pass
        walls = (("front", ab, "a", "b", "ab"), ("right", bc, "b", "c", "bc"), ("back", cd, "c", "d", "cd"),
                 ("left", da, "d", "a", "da"))
        for name, topc, p, q, bk in walls:
            try:
                made[name] = first(cons.SurfaceByBoundaries.Add(4, [edge_of(topc), edge_of(vert[q]), edge_of(bot[bk]),
                                                                    edge_of(vert[p])]))
            except Exception as ex:  # noqa: BLE001
                out[f"wall_{name}_error"] = repr(ex)[:160]
        try:
            made["bottom"] = first(cons.SurfaceByBoundaries.Add(4, [edge_of(bot[k]) for k in ("ab", "bc", "cd", "da")]))
        except Exception as ex:  # noqa: BLE001
            out["bottom_error"] = repr(ex)[:160]
        out["patches"] = {k: area(v) for k, v in made.items()}
        cms = [cm for cm in newest(n0) if safe(lambda: cm.Body) is not None and safe(lambda: cm.Body.Faces(1).Count)]
        bodies = [cm.Body for cm in cms]
        out["surface_bodies"] = len(bodies)
        with quiet_alerts(app):
            stt = first(cons.StitchSurfaces.Add(len(bodies), bodies, True, 1e-5))
        out["stitch"] = {"name": safe(lambda: stt.Name), "mode": safe(lambda: stt.ModelingModeType)}
        solids = []
        for i in range(1, cons.Count + 1):
            cm = cons.Item(i)
            bb = safe(lambda: cm.Body)
            if bb is not None and safe(lambda: bb.IsSolid):
                solids.append(cm)
        out["solid_constructions"] = len(solids)
        if solids:
            bb = solids[-1].Body
            out["solid_volume_mm3"] = round(safe(lambda: bb.Volume, 0.0) * 1e9)
            nm = doc.Models.Count
            with quiet_alerts(app):
                doc.Models.ToggleToDesigns.Add(1, [bb])
            if doc.Models.Count > nm:
                m = doc.Models.Item(doc.Models.Count)
                safe(lambda: setattr(m, "BodyName", "STITCHED"))
                out["design_body"] = {"name": safe(lambda: m.BodyName),
                                      "volume_mm3": round(safe(lambda: m.Body.Volume, 0.0) * 1e9),
                                      "faces": safe(lambda: m.Body.Faces(1).Count)}
        # expected volume (numeric): box 400 x 300 x 100 + crown volume above z 0
        return out

    # ---------------- S5 oversized surfaces -> intersect (auto trim) ----------------
    def s5():
        out = {}
        dx = 1400.0
        # wall tube: closed? no - an OPEN 4-line polyline would leave a gap; use a closed rectangle extruded as surface
        rp, fr = surf_lib.plane_through(doc, "top", 2, -150.0)
        o, sx, sy = fr["origin_mm"], fr["sketch_x"], fr["sketch_y"]
        to_uv = lambda p: (sum((p[i] - o[i]) * sx[i] for i in range(3)) / 1000,  # noqa: E731
                           sum((p[i] - o[i]) * sy[i] for i in range(3)) / 1000)
        corners = [(dx - W, -D, -150), (dx + W, -D, -150), (dx + W, D, -150), (dx - W, D, -150)]
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        uv = [to_uv(p) for p in corners]
        for i in range(4):
            prof.Lines2d.AddBy2Points(*uv[i], *uv[(i + 1) % 4])
        for i in range(4):
            safe(lambda: prof.Relations2d.AddKeypoint(prof.Lines2d.Item(i + 1), 1, prof.Lines2d.Item((i + 1) % 4 + 1), 0))
        out["tube_profile_end"] = prof.End(0)
        n0 = cons.Count
        side = part.igRight if fr["normal"][2] > 0 else part.igLeft   # igRight = along +normal
        tube = first(cons.ExtrudedSurfaces.AddFinite(1, [prof], side, 0.35, False))
        out["tube"] = {"area_mm2": area(tube), "range_mm": rng(tube.Faces(1).Item(1))}
        # crowned top, oversized (corners beyond the tube)
        Wo, Do = W + 60, D + 60
        a, b, c, d = (dx - Wo, -Do, 0.0), (dx + Wo, -Do, 0.0), (dx + Wo, Do, 0.0), (dx - Wo, Do, 0.0)
        top = first(cons.SurfaceByBoundaries.Add(4, [edge_of(kp(edge_pts(a, b, 30))), edge_of(kp(edge_pts(b, c, 20))),
                                                     edge_of(kp(edge_pts(c, d, 30))), edge_of(kp(edge_pts(d, a, 20)))]))
        out["top_area_mm2"] = area(top)
        z0 = -100.0
        bot = first(cons.SurfaceByBoundaries.Add(4, [edge_of(kp([(dx - Wo, -Do, z0), (dx + Wo, -Do, z0)])),
                                                     edge_of(kp([(dx + Wo, -Do, z0), (dx + Wo, Do, z0)])),
                                                     edge_of(kp([(dx + Wo, Do, z0), (dx - Wo, Do, z0)])),
                                                     edge_of(kp([(dx - Wo, Do, z0), (dx - Wo, -Do, z0)]))]))
        out["bottom_area_mm2"] = area(bot)
        cms = [cm for cm in newest(n0) if safe(lambda: cm.Body) is not None and safe(lambda: cm.Body.Faces(1).Count)]
        out["surface_bodies"] = len(cms)
        nm, nc = doc.Models.Count, cons.Count
        owners = [("cm_last", lambda: cms[-1]), ("tube_parent", lambda: tube.Parent), ("model", lambda: doc.Models.Item(1))
                  if doc.Models.Count else ("none", lambda: None)]
        variants = [(f"{on}_{an}", of, af) for on, of in owners
                    for an, af in (("bodies", lambda: [cm.Body for cm in cms]), ("features", lambda: [tube, top, bot]))]
        for name, owner, args in variants:
            try:
                coll = owner().IntersectSurfaces
                with quiet_alerts(app):
                    isf = first(coll.AddByAutoTrim(len(args()), args(), False, True, True, 1e-5))
                out["intersect"] = {"variant": name, "name": safe(lambda: isf.Name),
                                    "mode": safe(lambda: isf.ModelingModeType)}
                break
            except Exception as ex:  # noqa: BLE001
                out[f"intersect_fail_{name}"] = repr(ex)[:200]
        out["models_added"] = doc.Models.Count - nm
        out["constructions_added"] = cons.Count - nc
        if doc.Models.Count > nm:
            m = doc.Models.Item(doc.Models.Count)
            out["new_model"] = {"name": safe(lambda: m.BodyName), "volume_mm3": round(safe(lambda: m.Body.Volume, 0.0) * 1e9),
                                "faces": safe(lambda: m.Body.Faces(1).Count), "range_mm": safe(lambda: rng(m.Body))}
        sol = []
        for i in range(1, cons.Count + 1):
            cm = cons.Item(i)
            bb = safe(lambda: cm.Body)
            if bb is not None and safe(lambda: bb.IsSolid):
                sol.append(round(safe(lambda: bb.Volume, 0.0) * 1e9))
        out["solid_construction_volumes"] = sol
        return out

    step("S1", s1)
    step("S2", s2)
    step("S3", s3)
    step("S4", s4)
    step("S5", s5)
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

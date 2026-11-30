"""Surfacing spike 2 (NEW scratch part, synchronous). STOPS at the first server exception (G24 lesson).
 A  Revolved surface (lamp shade line r 100 -> 150 over z 0 -> 300 about a vertical axis): three variants until one
    works: AddFiniteSync + End(16 RefAxisRequired); AddFinite; AddFiniteSync with the axis Line2d. Area pi(r1+r2)s.
 B  Thicken A into NEW body "SHADE" 3 mm; read the body immediately, else after Application.DoIdle(). Pappus volume.
 C  Bounded surface (SurfaceByBoundaries) capping A's top circle edge: flat disc, area pi 150^2.
 G  Replace Face: block 600x400x300, top face replaced by an arc surface (Front plane, chord 700, sagitta 40,
    extruded symmetric along Y): volume = block + 400 * integral of the arc above z 300 over x -300..300.
 E  Lofted surface through 2 open arcs (z 0 sagitta 50, z 400 sagitta 100, chord 600): area vs numeric ruled loft.
 D  Stitch A + C (features, else surface bodies).
 F  BlueSurf through 2 new arcs (Origins unclear: empty array) - LAST, riskiest.
Per step: ok / raw error, ModelingModeType (1 = synchronous, 2 = ordered), numbers vs hand calc.
The view is fitted after every step (user request). Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
VT = pythoncom
MODE = {1: "synchronous", 2: "ORDERED"}
X_AX, R1, R2, ZH, T2 = 800.0, 100.0, 150.0, 300.0, 3.0
SLANT = math.hypot(R2 - R1, ZH)


def faces_of(f) -> list:
    fs = f.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def edges_of(f) -> list:
    es = f.Edges(1)
    return [es.Item(i) for i in range(1, es.Count + 1)]


def area_mm2(faces: list) -> float:
    return sum(fc.Area for fc in faces) * 1e6


def erange(e) -> tuple[list[float], list[float]]:
    mn, mx = e.GetRange([0.0] * 3, [0.0] * 3)
    return [v * 1000 for v in mn], [v * 1000 for v in mx]


def arc_profile(doc, rp, chord: float, sag: float, y0: float = 0.0):
    """Open arc on plane rp (sketch coords, mm): ends (+-chord/2, y0), bulging to -y by `sag`."""
    r = (chord ** 2 / 4 + sag ** 2) / (2 * sag)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    prof.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -chord / 2000, y0 / 1000, chord / 2000, y0 / 1000)
    assert prof.End(0) == 0
    return prof, r


def ruled_loft_area(c1, s1, c2, s2, height, y0=0.0, n=400) -> float:
    """Area of the straight-line blend between two arcs (equal angle fractions), numeric midpoint rule."""
    def arc(chord, sag):
        r = (chord ** 2 / 4 + sag ** 2) / (2 * sag)
        cy = y0 + r - sag
        a0 = math.atan2(y0 - cy, -chord / 2)
        a1 = math.atan2(y0 - cy, chord / 2)
        return r, cy, a0, a1

    A, B = arc(c1, s1), arc(c2, s2)

    def p(arcd, t):
        r, cy, a0, a1 = arcd
        a = a0 + (a1 - a0) * t
        return (r * math.cos(a), cy + r * math.sin(a))

    total = 0.0
    h = 1.0 / n
    for i in range(n):
        t = (i + 0.5) * h
        pa, pb = p(A, t), p(B, t)
        pa2, pb2 = p(A, t + 1e-6), p(B, t + 1e-6)
        for j in range(n):
            v = (j + 0.5) * h
            s_v = (pb[0] - pa[0], pb[1] - pa[1], height)
            s_t = (((1 - v) * (pa2[0] - pa[0]) + v * (pb2[0] - pb[0])) / 1e-6,
                   ((1 - v) * (pa2[1] - pa[1]) + v * (pb2[1] - pb[1])) / 1e-6, 0.0)
            cx = s_t[1] * s_v[2] - s_t[2] * s_v[1]
            cy_ = s_t[2] * s_v[0] - s_t[0] * s_v[2]
            cz = s_t[0] * s_v[1] - s_t[1] * s_v[0]
            total += math.sqrt(cx * cx + cy_ * cy_ + cz * cz) * h * h
    return total


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike2", ".par")))
    log: dict = {"doc": doc.FullName}
    st: dict = {}

    def body(name: str):
        """(volume mm3, DoIdle calls needed, box) of design body `name`, retrying after Application.DoIdle()."""
        for attempt in range(3):
            for m in items(doc.Models):
                if (safe(lambda: m.BodyName) or "") == name and safe(lambda: m.Body) is not None:
                    mn, mx = part.body_range(m.Body)
                    return (round(m.Body.Volume * 1e9, 3), attempt,
                            [[round(v * 1000, 3) for v in mn], [round(v * 1000, 3) for v in mx]])
            safe(lambda: app.DoIdle())
        return None, "not found after 2 DoIdle", None

    def step(label: str, fn) -> bool:
        try:
            with quiet_alerts(app):
                rec = {"ok": True, **(fn() or {})}
        except Exception as e:  # noqa: BLE001
            rec = {"ok": False, "error": repr(e)[:300]}
        log[label] = rec
        se_doc.fit_view(doc)
        return "server threw" not in rec.get("error", "").lower()

    def mode(f) -> str:
        v = safe(lambda: f.ModelingModeType)
        return MODE.get(v, v)

    # ---- A: revolved surface, 3 variants
    def a():
        front, _ = part.resolve_plane(doc, "front")
        tries = {}
        for variant in ("sync_end16", "nonsync_end16", "sync_axis_line"):
            prof = doc.ProfileSets.Add().Profiles.Add(front)
            prof.Lines2d.AddBy2Points((X_AX + R1) / 1000, 0.0, (X_AX + R2) / 1000, ZH / 1000)
            line = prof.Lines2d.AddBy2Points(X_AX / 1000, 0.0, X_AX / 1000, ZH / 1000)
            ax = prof.SetAxisOfRevolution(line)
            end = prof.End(16)
            try:
                rs = doc.Constructions.RevolvedSurfaces
                if variant == "sync_end16":
                    f = rs.AddFiniteSync(1, [prof], ax, part.igRight, 2 * math.pi, False)
                elif variant == "nonsync_end16":
                    f = rs.AddFinite(1, [prof], ax, part.igRight, 2 * math.pi, False)
                else:
                    f = rs.AddFiniteSync(1, [prof], line, part.igRight, 2 * math.pi, False)
                st["A"] = f
                tries[variant] = {"ok": True, "profile_end": end, "feature": safe(lambda: f.Name), "mode": mode(f),
                                  "area_mm2": round(area_mm2(faces_of(f)), 3),
                                  "expected_mm2": round(math.pi * (R1 + R2) * SLANT, 3)}
                break
            except Exception as e:  # noqa: BLE001
                tries[variant] = {"ok": False, "profile_end": end, "error": repr(e)[:220]}
                safe(lambda: setattr(prof, "Visible", False))
                if "server threw" in repr(e).lower():
                    raise
        return {"tries": tries}

    # ---- B: thicken A into a new body
    def b():
        fcs = faces_of(st["A"])
        doc.Models.AddBody(1, "SHADE")
        n0 = doc.Models.Count
        doc.Models.AddThickenFeature(part.igRight, T2 / 1000, len(fcs), fcs)
        n1 = doc.Models.Count
        vol, idles, box = body("SHADE")
        n_r = ZH / SLANT
        exp = {s: round(2 * math.pi * ((R1 + R2) / 2 + k * T2 / 2 * n_r) * SLANT * T2, 3)
               for s, k in (("outward", 1), ("inward", -1))}
        return {"models_count": f"{n0} -> {n1}", "volume_mm3": vol, "doidle_calls_needed": idles, "box": box,
                "expected": exp}

    # ---- C: bounded cap on A's top circle
    def c():
        top = [e for e in edges_of(st["A"]) if abs(erange(e)[0][2] - ZH) < 1e-3 and abs(erange(e)[1][2] - ZH) < 1e-3]
        if not top:
            return {"ok": False, "error": "no top circle edge found"}
        f = doc.Constructions.SurfaceByBoundaries.Add(len(top), top)
        st["C"] = f
        return {"feature": safe(lambda: f.Name), "mode": mode(f), "area_mm2": round(area_mm2(faces_of(f)), 3),
                "expected_mm2": round(math.pi * R2 ** 2, 3)}

    # ---- G: replace the top face of a block with an arc surface
    def g():
        design.add_panels(doc, [{"name": "BLOCK", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400, "height": 300}])
        m = part._model_named(doc, "BLOCK")
        v0 = m.Body.Volume * 1e9
        front, _ = part.resolve_plane(doc, "front")
        chord, sag, ztop = 700.0, 40.0, 300.0
        r = (chord ** 2 / 4 + sag ** 2) / (2 * sag)
        zc = ztop + sag - r
        prof = doc.ProfileSets.Add().Profiles.Add(front)
        prof.Arcs2d.AddByCenterStartEnd(0.0, zc / 1000, chord / 2000, ztop / 1000, -chord / 2000, ztop / 1000)
        assert prof.End(0) == 0
        surf = doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igSymmetric, 1.0, False)
        sface = faces_of(surf)[0]
        smin, smax = sface.GetRange([0.0] * 3, [0.0] * 3)
        topf = design._faces_at(m, 2, ztop)
        if len(topf) != 1:
            return {"ok": False, "error": f"top faces at z={ztop}: {len(topf)}"}
        rf = m.ReplaceFaces.Add(topf[0], sface)
        vol, idles, box = body("BLOCK")

        def F(x):
            return (x * math.sqrt(r * r - x * x) + r * r * math.asin(x / r)) / 2

        added = 400 * (F(300) - F(-300) - 600 * (ztop - zc))
        return {"surface_mode": mode(surf), "surface_y_mm": [round(smin[1] * 1000, 1), round(smax[1] * 1000, 1)],
                "replace_feature": safe(lambda: rf.Name), "replace_mode": mode(rf), "volume_before": round(v0, 3),
                "volume_after": vol, "expected_after": round(v0 + added, 3), "box": box, "doidle_calls_needed": idles}

    # ---- E: lofted surface through two open arcs
    def e():
        y0 = -1000.0
        p1, _ = arc_profile(doc, part.resolve_plane(doc, "top")[0], 600, 50, y0)
        p2, _ = arc_profile(doc, part.resolve_plane(doc, "top", 400)[0], 600, 100, y0)
        origins = [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(part._profile_origin(p))) for p in (p1, p2)]
        f = doc.Constructions.LoftedSurfaces.Add(
            2, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p1._oleobj_, p2._oleobj_]), VARIANT(VT.VT_ARRAY | VT.VT_I4, [48, 48]),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, origins), 44, 44, 44, 0.0, 44, 0.0, 0,
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), False)
        st["E"] = f
        return {"feature": safe(lambda: f.Name), "mode": mode(f), "area_mm2": round(area_mm2(faces_of(f)), 3),
                "ruled_estimate_mm2": round(ruled_loft_area(600, 50, 600, 100, 400.0, y0), 1)}

    # ---- D: stitch A + C
    def d():
        if "A" not in st or "C" not in st:
            return {"ok": False, "error": "needs A and C"}
        try:
            f = doc.Constructions.StitchSurfaces.Add(2, [st["A"], st["C"]])
            how = "features"
        except Exception as ex:  # noqa: BLE001
            if "server threw" in repr(ex).lower():
                raise
            first = repr(ex)[:200]
            bodies = [c.Body for c in design._construction_bodies(doc)][:2]
            f = doc.Constructions.StitchSurfaces.Add(len(bodies), bodies)
            how = f"surface bodies (features failed: {first})"
        return {"input": how, "feature": safe(lambda: f.Name), "mode": mode(f),
                "faces": len(faces_of(f)), "area_mm2": round(area_mm2(faces_of(f)), 3)}

    # ---- F: BlueSurf (riskiest, last)
    def f_():
        y0 = -2000.0
        p1, _ = arc_profile(doc, part.resolve_plane(doc, "top")[0], 600, 50, y0)
        p2, _ = arc_profile(doc, part.resolve_plane(doc, "top", 400)[0], 600, 100, y0)
        f = doc.Constructions.BlueSurfs.Add(2, [p1, p2], [], 44, 0.0, 44, 0.0, 0, [], 44, 0.0, 44, 0.0, False, False)
        return {"feature": safe(lambda: f.Name), "mode": mode(f), "area_mm2": round(area_mm2(faces_of(f)), 3),
                "ruled_estimate_mm2": round(ruled_loft_area(600, 50, 600, 100, 400.0, y0), 1)}

    for label, fn in (("A_revolved_surface", a), ("B_thicken_shade", b), ("C_bounded_cap", c),
                      ("G_replace_face", g), ("E_lofted_surface", e), ("D_stitch", d), ("F_bluesurf", f_)):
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

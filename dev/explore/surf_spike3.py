"""Surfacing spike 3 (NEW scratch part, synchronous). STOPS at the first server exception (G24 lesson).
Spike 2 showed results that are DEFERRED: a thickened body / Replace Face volume / lofted-surface mode are only
readable after the job ends. Here:
 U1 Thicken (igRight) an arc surface into NEW body "PANEL R": read at once, then poll with sleeps (SE idle time),
    then doc.Recompute(), then doc.Save(): which one makes the body readable?
 U2 Same surface, igLeft into NEW body "PANEL L" (same trigger) -> side convention vs the face normal.
 U3 Offset surface: ModelingModeType at creation and after the trigger.
 B1-B3 BlueSurf Origins variants: None, the 2D arcs, the profiles (fresh profiles each try).
The view is fitted after every step (user request). Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
R, CHORD, SAG, H, T = 925.0, 600.0, 50.0, 400.0, 19.0
THETA = 2 * math.asin(CHORD / 2 / R)
V_AWAY = THETA / 2 * ((R + T) ** 2 - R ** 2) * H
V_TOWARD = THETA / 2 * (R ** 2 - (R - T) ** 2) * H


def faces_of(f) -> list:
    fs = f.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def arc_profile(doc, rp, chord: float, sag: float, y0: float = 0.0):
    r = (chord ** 2 / 4 + sag ** 2) / (2 * sag)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    arc = prof.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -chord / 2000, y0 / 1000, chord / 2000, y0 / 1000)
    assert prof.End(0) == 0
    return prof, arc


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike3", ".par")))
    log: dict = {"doc": doc.FullName, "expected_away_from_center": round(V_AWAY, 3),
                 "expected_toward_center": round(V_TOWARD, 3)}
    st: dict = {}

    def vol(name: str):
        for m in items(doc.Models):
            if (safe(lambda: m.BodyName) or "") == name and safe(lambda: m.Body) is not None:
                return round(m.Body.Volume * 1e9, 3)
        return None

    def settle(name: str) -> dict:
        """Which trigger makes body `name` readable: immediate / sleep poll / Recompute / Save."""
        v = vol(name)
        if v is not None:
            return {"volume_mm3": v, "readable_after": "immediately"}
        t0 = time.time()
        while time.time() - t0 < 4.0:
            time.sleep(0.25)
            v = vol(name)
            if v is not None:
                return {"volume_mm3": v, "readable_after": f"sleep {time.time() - t0:.2f}s"}
        doc.Recompute()
        v = vol(name)
        if v is not None:
            return {"volume_mm3": v, "readable_after": "doc.Recompute()"}
        with quiet_alerts(app):
            doc.Save()
        v = vol(name)
        return {"volume_mm3": v, "readable_after": "doc.Save()" if v is not None else "NOT READABLE"}

    def step(label: str, fn) -> bool:
        try:
            with quiet_alerts(app):
                rec = {"ok": True, **(fn() or {})}
        except Exception as e:  # noqa: BLE001
            rec = {"ok": False, "error": repr(e)[:300]}
        log[label] = rec
        se_doc.fit_view(doc)
        return "server threw" not in rec.get("error", "").lower()

    def normal_info(face) -> dict:
        """Surface normal at the middle of the face + the arc center direction (to name the side)."""
        pr = safe(lambda: face.GetParamRange([0.0] * 2, [0.0] * 2))
        if not pr:
            return {"normal": "GetParamRange failed"}
        mid = [(a + b) / 2 for a, b in zip(pr[0], pr[1])]
        n = safe(lambda: face.GetNormal(1, mid, [0.0] * 3))
        p = safe(lambda: face.GetPointAtParam(1, mid, [0.0] * 3))
        n = n[-1] if isinstance(n, tuple) else n
        p = p[-1] if isinstance(p, tuple) else p
        return {"normal_at_mid": [round(c, 4) for c in n] if n else None,
                "point_at_mid_mm": [round(c * 1000, 2) for c in p] if p else None,
                "arc_center_mm": [0.0, R - SAG, None]}

    def u1():
        prof, _ = arc_profile(doc, part.resolve_plane(doc, "top")[0], CHORD, SAG)
        f = doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igRight, H / 1000, False)
        st["surf"] = f
        face = faces_of(f)[0]
        doc.Models.AddBody(1, "PANEL R")
        doc.Models.AddThickenFeature(part.igRight, T / 1000, 1, [face])
        return {**normal_info(face), "side": "igRight", **settle("PANEL R")}

    def u2():
        face = faces_of(st["surf"])[0]
        doc.Models.AddBody(1, "PANEL L")
        doc.Models.AddThickenFeature(part.igLeft, T / 1000, 1, [face])
        return {"side": "igLeft", **settle("PANEL L")}

    def u3():
        face = faces_of(st["surf"])[0]
        f = doc.Constructions.OffsetSurfaces.Add(part.igRight, 60 / 1000, face)
        m0 = safe(lambda: f.ModelingModeType)
        area0 = safe(lambda: round(sum(x.Area for x in faces_of(f)) * 1e6, 3))
        time.sleep(1.0)
        m1 = safe(lambda: f.ModelingModeType)
        doc.Recompute()
        m2 = safe(lambda: f.ModelingModeType)
        return {"mode_at_creation": m0, "mode_after_1s": m1, "mode_after_recompute": m2, "area_mm2": area0,
                "expected_R_plus_60": round((R + 60) * THETA * H, 3), "expected_R_minus_60": round((R - 60) * THETA * H, 3)}

    def blue(origins_kind: str, y0: float):
        def fn():
            p1, a1 = arc_profile(doc, part.resolve_plane(doc, "top")[0], 600, 50, y0)
            p2, a2 = arc_profile(doc, part.resolve_plane(doc, "top", 400)[0], 600, 100, y0)
            origins = {"none": None, "arcs2d": [a1, a2], "profiles": [p1, p2]}[origins_kind]
            f = doc.Constructions.BlueSurfs.Add(2, [p1, p2], origins, 44, 0.0, 44, 0.0, 0, [], 44, 0.0, 44, 0.0,
                                                False, False)
            f = f[0] if isinstance(f, tuple) else f
            return {"feature": safe(lambda: f.Name), "mode": safe(lambda: f.ModelingModeType),
                    "area_mm2": safe(lambda: round(sum(x.Area for x in faces_of(f)) * 1e6, 3))}
        return fn

    plan = [("U1_thicken_igRight_trigger", u1), ("U2_thicken_igLeft", u2), ("U3_offset_mode", u3),
            ("B1_bluesurf_origins_none", blue("none", -1000.0)), ("B2_bluesurf_origins_arcs2d", blue("arcs2d", -2000.0)),
            ("B3_bluesurf_origins_profiles", blue("profiles", -3000.0))]
    for label, fn in plan:
        if not step(label, fn):
            log["stopped"] = f"server exception in {label}"
            break
        if label.startswith("B") and log[label].get("ok"):
            break  # first working BlueSurf variant is enough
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

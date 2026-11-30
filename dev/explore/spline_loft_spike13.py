"""Spike 13 (NEW scratch part, no camera changes, short pauses so the user can watch): MODEL front v2.
 1 SHELL  ONE loft through front_v2.json shell_full (generated elliptical nose + smooth STEP sections), each section
          2 smooth pieces split at the deck centre. Fallback: main loft + nose loft into the same body.
          Then ROUND the small back-end cap edge (surfacing blend instead of a flat cap).
 2 SEAT   seat_short (bullnose stopped at a clear angle), 2 pieces per section; ROUND the front cap edges.
 3 BACK   back_short (crown stopped at k 0.7), 2 pieces per section; ROUND the top cap edges.
Rounds try R big -> small; each result reports volume change / errors."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

DATA = Path(__file__).resolve().parent / "step_sections" / "front_v2.json"
VT = pythoncom
PAUSE = 0.15


def section(doc, s):
    rp, _ = part.resolve_plane(doc, s["plane"], s["offset_mm"])
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    pts = s["points_mm"]
    n, half = len(pts), len(pts) // 2
    cs = []
    for a, b in ((0, half), (half, n)):
        run = [pts[i % n] for i in range(a, b + 1)]
        cs.append((prof.BSplineCurves2d.AddByPoints(4, len(run), [v / 1000 for p in run for v in p]), len(run)))
    for i, (c, k) in enumerate(cs):
        prof.Relations2d.AddKeypoint(c, k - 1, cs[(i + 1) % 2][0], 0)
    st = prof.End(1)
    safe(lambda: setattr(rp, "Visible", False))
    time.sleep(PAUSE)
    return prof, (pts[0][0] / 1000, pts[0][1] / 1000), st


def vol(doc, name):
    m = {safe(lambda: x.BodyName): x for x in part._design_models(doc)}.get(name)
    return round(m.Body.Volume * 1e9, 1) if m else None


def loft(app, doc, secs, new=None, into=None):
    if into:
        part._model_named(doc, into).ActivateBody()
    else:
        doc.Models.AddBody(1, new)
    before = vol(doc, into) if into else None
    pl = [section(doc, s) for s in secs]
    if any(st != 0 for _, _, st in pl):
        return False, "bad profile"
    n = len(pl)
    err = None
    try:
        with quiet_alerts(app):
            doc.Models.AddLoftedProtrusion(
                n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p, _, _ in pl]),
                VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for _, o, _ in pl]),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
    except Exception as e:  # noqa: BLE001
        err = repr(e)[:120]
    for p, _, _ in pl:
        safe(lambda: setattr(p, "Visible", False))
    after = vol(doc, into or new)
    ok = after is not None and (before is None or after > before + 1)
    time.sleep(1.0)
    return ok, err or f"volume {before} -> {after}"


def round_cap(app, doc, body, box, radii):
    found = part.find_edges(doc, body, None, box)
    res = {"edges": len(found)}
    for r in radii:
        if not found:
            break
        try:
            v0 = vol(doc, body)
            edges = [e for e, _ in found]
            with quiet_alerts(app):
                part._model_named(doc, body).Rounds.Add(len(edges), edges, [r / 1000] * len(edges))
            res[f"R{r}"] = {"ok": True, "volume_change": round(vol(doc, body) - v0, 1)}
            time.sleep(1.0)
            break
        except Exception as e:  # noqa: BLE001
            res[f"R{r}"] = {"ok": False, "error": repr(e)[:90]}
            found = part.find_edges(doc, body, None, box)
    return res


def run(app):
    require_no_teamcenter_mode(app)
    data = json.loads(DATA.read_text())
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "smooth_chair_v6", ".par")))
    log: dict = {"doc": doc.FullName}

    # 1 SHELL
    shell = data["shell_full"]
    ok, info = loft(app, doc, shell, new="SHELL")
    log["shell_one_loft"] = {"ok": ok, "info": info}
    if not ok:
        main = [s for s in shell if s["c"] >= -12.0 - 1e-9]
        nose = [s for s in shell if s["c"] <= -12.0 + 1e-9]
        ok1, i1 = loft(app, doc, main, new="SHELL")
        ok2, i2 = loft(app, doc, nose, into="SHELL") if ok1 else (False, "main failed")
        log["shell_main_plus_nose"] = {"main": [ok1, i1], "nose": [ok2, i2]}
    if vol(doc, "SHELL"):
        yb = -shell[-1]["offset_mm"]
        log["shell_back_round"] = round_cap(app, doc, "SHELL", {"min": [-400, yb - 0.5, 600], "max": [400, yb + 0.5, 900]},
                                            (12.0, 6.0, 3.0))
        log["shell_volume"] = vol(doc, "SHELL")

    # 2 SEAT
    seat = data["seat_short"]
    ok, info = loft(app, doc, seat, new="SEAT CUSHION")
    log["seat_loft"] = {"ok": ok, "info": info}
    if ok:
        yf = -seat[0]["offset_mm"]
        log["seat_front_round"] = round_cap(app, doc, "SEAT CUSHION",
                                            {"min": [-400, yf - 0.5, 250], "max": [400, yf + 0.5, 500]},
                                            (25.4, 15.0, 8.0))
        log["seat_volume"] = vol(doc, "SEAT CUSHION")

    # 3 BACK
    back = data["back_short"]
    ok, info = loft(app, doc, back, new="BACK CUSHION")
    log["back_loft"] = {"ok": ok, "info": info}
    if ok:
        zt = back[-1]["offset_mm"]
        log["back_top_round"] = round_cap(app, doc, "BACK CUSHION",
                                          {"min": [-400, -100, zt - 0.5], "max": [400, 400, zt + 0.5]}, (10.0, 5.0, 2.5))
        log["back_volume"] = vol(doc, "BACK CUSHION")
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

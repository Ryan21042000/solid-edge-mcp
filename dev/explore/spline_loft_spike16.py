"""Spike 16 (2026-11-28, NEW scratch part): SMOOTH joints by splitting ONE closed spline (spike 15: tangent
relations solve but the loft then makes nothing). Section = AddByPointsWithCloseOption (C2 everywhere), then
BSplineCurve2d.SplitAtPoints / SplitAtPoint at the matching points (index 0 = bottom centre, index n/2 = deck
centre). The pieces are parts of one curve -> no crease, and the loft still has matching vertices.
Variants on the deep-U shell pair y -12 / -11: A SplitAtPoints(two points), B SplitAtPoint twice.
Then the full SHELL (35 sections, front_v4.json) with the winning variant, + the v7 2-piece loft for comparison."""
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

SP = Path(__file__).resolve().parent / "step_sections"
VT = pythoncom


def section(doc, s, mode, x_shift=0.0):
    rp, _ = part.resolve_plane(doc, s["plane"], s["offset_mm"])
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    pts = [[p[0] + x_shift, p[1]] for p in s["points_mm"]]
    n, half = len(pts), len(pts) // 2
    flat = [v / 1000 for p in pts for v in p]
    c = prof.BSplineCurves2d.AddByPointsWithCloseOption(4, n, flat, True)
    p0, ph = pts[0], pts[half]
    info = {}
    try:
        if mode == "A":
            r = c.SplitAtPoints(p0[0] / 1000, p0[1] / 1000, ph[0] / 1000, ph[1] / 1000)
            info["ret"] = str(r)[:80]
        elif mode == "B":
            r1 = c.SplitAtPoint(p0[0] / 1000, p0[1] / 1000)
            info["ret1"] = str(r1)[:80]
            r2 = c.SplitAtPoint(ph[0] / 1000, ph[1] / 1000)
            info["ret2"] = str(r2)[:80]
    except Exception as e:  # noqa: BLE001
        info["error"] = repr(e)[:120]
    info["curves"] = prof.BSplineCurves2d.Count
    st = prof.End(1)
    info["end"] = st
    safe(lambda: setattr(rp, "Visible", False))
    return prof, (p0[0] / 1000, p0[1] / 1000), st, info


def loft(app, doc, pl):
    n = len(pl)
    try:
        with quiet_alerts(app):
            doc.Models.AddLoftedProtrusion(
                n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p, _, _, _ in pl]),
                VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for _, o, _, _ in pl]),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
        return None
    except Exception as e:  # noqa: BLE001
        return repr(e)[:120]


def body_info(doc, name):
    m = {safe(lambda: x.BodyName): x for x in part._design_models(doc)}.get(name)
    if not m:
        return None
    return {"volume_mm3": round(m.Body.Volume * 1e9, 1), "faces": safe(lambda: m.Body.Faces(1).Count)}


def run(app):
    require_no_teamcenter_mode(app)
    v4 = json.loads((SP / "front_v4.json").read_text())["shell_v4"]
    pair = [s for s in v4 if s["c"] in (-12.0, -11.0)]
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "split_spline_test", ".par")))
    log: dict = {"doc": doc.FullName}
    winner = None
    for k, mode in enumerate(("A", "B")):
        name = f"PAIR_{mode}"
        doc.Models.AddBody(1, name)
        pl = [section(doc, s, mode, x_shift=900.0 * k) for s in pair]
        entry = {"sections": [i for _, _, _, i in pl]}
        if all(st == 0 for _, _, st, _ in pl):
            entry["loft_error"] = loft(app, doc, pl)
            entry["body"] = body_info(doc, name)
        for p, _, _, _ in pl:
            safe(lambda: setattr(p, "Visible", False))
        log[mode] = entry
        if entry.get("body") and winner is None and all(i["curves"] == 2 for i in entry["sections"]):
            winner = mode
    log["winner"] = winner
    if winner:
        doc.Models.AddBody(1, "SHELL")
        t0 = time.time()
        pl = [section(doc, s, winner, x_shift=-1000.0) for s in v4]
        bad = [i for _, _, st, i in pl if st != 0 or i["curves"] != 2]
        log["shell_bad_sections"] = bad[:3]
        if not bad:
            log["shell_loft_error"] = loft(app, doc, pl)
            log["shell"] = body_info(doc, "SHELL")
        log["shell_s"] = round(time.time() - t0, 1)
        for p, _, _, _ in pl:
            safe(lambda: setattr(p, "Visible", False))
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

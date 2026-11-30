"""Spike 8: SHELL from SEGMENTED spline sections (part in argv[1]). Spike 7: one closed spline per section fails on
the deep U sections (y -8..5) - Solid Edge maps closed splines by parameter, the arms drift and the loft folds.
Here each section = 4 OPEN B-splines joined end-to-start by keypoints, split at matching points:
bottom centre (start) -> right rim tip -> deck centre -> left rim tip -> back to start. The loft then maps
segment to segment. If the full loft makes no body, lofts each neighbouring pair to locate it."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

import time  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.se.document import NAMED_VIEWS  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

PAUSE = 0.25  # s between section sketches, so the user can watch (user 2026-11-27: "watch the whole process,
              # don't zoom in too close")


def show(doc, pause=0.0):
    """NO camera change (user 2026-11-27: "don't need to zoom to fit anymore, I'm starting dizzy, let it be as
    normal"). Only a short pause so the user can watch each step."""
    if pause:
        time.sleep(pause)

DATA = Path(__file__).resolve().parent / "step_sections" / "smooth_sections.json"
VT = pythoncom
IG_START, IG_END = 0, 1


def runs_of(pts):
    """Split 72 points (2 halves of 36: bottom-centre -> deck-centre via +X, then back via -X) at the rim tips."""
    n = len(pts)
    half = n // 2
    tip_r = max(range(1, half), key=lambda i: pts[i][1])
    tip_l = max(range(half + 1, n), key=lambda i: pts[i][1])
    idx = [0, tip_r, half, tip_l, n]
    return [[pts[i % n] for i in range(a, b + 1)] for a, b in zip(idx, idx[1:])]


def seg_profile(doc, s):
    rp, _ = part.resolve_plane(doc, s["plane"], s["offset_mm"])
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    curves = []
    for run in runs_of(s["points_mm"]):
        arr = [v / 1000 for p in run for v in p]
        curves.append((prof.BSplineCurves2d.AddByPoints(4, len(run), arr), len(run)))
    rel = prof.Relations2d
    # spike 9: a B-spline's keypoints are its FIT POINTS: end = index n-1 (index 1 = 2nd fit point -> End -103)
    for i, (c, n_fit) in enumerate(curves):
        rel.AddKeypoint(c, n_fit - 1, curves[(i + 1) % len(curves)][0], IG_START)
    st = prof.End(1)
    safe(lambda: setattr(rp, "Visible", False))  # keep the view clean: hide the section's offset plane
    time.sleep(PAUSE)
    p0 = s["points_mm"][0]
    return prof, (p0[0] / 1000, p0[1] / 1000), st


def loft(app, doc, name, secs, into=None):
    """New body `name` (or, with into=, add the loft to that existing body)."""
    if into:
        part._model_named(doc, into).ActivateBody()
    else:
        doc.Models.AddBody(1, name)
    profs, origins = [], []
    for k, s in enumerate(secs):
        prof, o, st = seg_profile(doc, s)
        if st != 0:
            return {"body": False, "error": f"profile End status {st} at c={s['c']}"}
        profs.append(prof)
        origins.append(o)
        if k % 4 == 3:
            show(doc)
    n = len(profs)
    err = None
    try:
        with quiet_alerts(app):
            doc.Models.AddLoftedProtrusion(
                n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p in profs]),
                VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for o in origins]),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
    except Exception as e:  # noqa: BLE001
        err = repr(e)[:200]
    for p in profs:
        safe(lambda: setattr(p, "Visible", False))
    show(doc, pause=1.5)
    m = {safe(lambda: x.BodyName): x for x in part._design_models(doc)}.get(into or name)
    return {"sections": n, "error": err, "body": bool(m),
            "volume_mm3": round(m.Body.Volume * 1e9, 1) if m else None,
            "faces": safe(lambda: m.Body.Faces(1).Count, -1) if m else None,
            "box": part._body_info(m) if m else None}


def closed_loft(app, doc, name, secs):
    """Seat / back: one closed spline per section (works, spike 7)."""
    doc.Models.AddBody(1, name)
    profs, origins = [], []
    for k, s in enumerate(secs):
        rp, _ = part.resolve_plane(doc, s["plane"], s["offset_mm"])
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        pts = s["points_mm"]
        prof.BSplineCurves2d.AddByPointsWithCloseOption(4, len(pts), [v / 1000 for p in pts for v in p], True)
        prof.End(1)
        safe(lambda: setattr(rp, "Visible", False))
        profs.append(prof)
        origins.append((pts[0][0] / 1000, pts[0][1] / 1000))
        time.sleep(PAUSE)
        if k % 4 == 3:
            show(doc)
    n = len(profs)
    with quiet_alerts(app):
        doc.Models.AddLoftedProtrusion(
            n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p in profs]), VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for o in origins]),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
    for p in profs:
        safe(lambda: setattr(p, "Visible", False))
    show(doc, pause=1.5)
    return name in {safe(lambda: x.BodyName) for x in part._design_models(doc)}


def run(app):
    from solid_edge_mcp.core.safety import require_no_teamcenter_mode, unique_scratch_path
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "smooth_chair_v5", ".par")))
    data = json.loads(DATA.read_text())
    secs = data["shell"]
    log = {"doc": doc.FullName}
    log["SEAT CUSHION"] = closed_loft(app, doc, "SEAT CUSHION", data["seat"])
    log["BACK CUSHION"] = closed_loft(app, doc, "BACK CUSHION", data["back"])
    # SHELL in chunks (spike 8: every neighbouring pair lofts, the 29-section loft does not); chunks share their
    # end section, each chunk after the first is added to the same SHELL body.
    n = len(secs)
    for plan in ([(0, 17), (17, n - 1)], [(0, 10), (10, 17), (17, n - 1)],
                 [(0, 6), (6, 10), (10, 14), (14, 17), (17, 22), (22, n - 1)]):
        if "SHELL" in {safe(lambda: x.BodyName) for x in part._design_models(doc)}:
            break
        tag = f"{len(plan)} chunks"
        res = []
        for k, (a, b) in enumerate(plan):
            r = loft(app, doc, "SHELL", secs[a:b + 1], into="SHELL" if k else None)
            res.append({"y": f"{secs[a]['c']}..{secs[b]['c']}", "body": r["body"], "volume_mm3": r["volume_mm3"]})
            if not r["body"]:
                break
        log[tag] = res
        if not res[-1]["body"] and len(res) > 1:
            # a later chunk failed into an existing SHELL: rename the partial body so the next plan starts clean
            safe(lambda: setattr(part._model_named(doc, "SHELL"), "BodyName", f"SHELL_partial_{len(plan)}"))
    log["SHELL"] = {safe(lambda: x.BodyName): round(x.Body.Volume * 1e9, 1) for x in part._design_models(doc)}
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

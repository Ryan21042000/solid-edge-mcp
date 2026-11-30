"""Spike 5: isolate why BACK / SHELL spline lofts make no body (spike 2, also on a clean run). On the part in argv[1]:
 T0 SEAT_2ND  the seat spline loft again as a 2nd body, shifted +X 700 mm  -> is it a "second body" problem?
 T1 BACK_A    sections start at the smooth BACK-centre point (not the front-centre cusp), every 2nd point
 T2 BACK_B    T1 + 2 passes of 3-point smoothing (eases the tuft-seam cusp)
 T3 SHELL_A   without the sliver end sections (y -13.9 / 13.9), 2 smoothing passes
 T4 SHELL_B   T3 without smoothing
Each variant checks that its body exists (the loft does not always raise)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

DATA = Path(__file__).resolve().parent / "step_sections" / "sections_sketch.json"
VT = pythoncom


def smooth(pts, passes):
    for _ in range(passes):
        n = len(pts)
        pts = [[(pts[i - 1][0] + 2 * pts[i][0] + pts[(i + 1) % n][0]) / 4,
                (pts[i - 1][1] + 2 * pts[i][1] + pts[(i + 1) % n][1]) / 4] for i in range(n)]
    return pts


def attempt(app, doc, name, plane, secs, every=2):
    doc.Models.AddBody(1, name)
    profs, origins = [], []
    for off, pts in secs:
        rp, _ = part.resolve_plane(doc, plane, off)
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        sel = [tuple(p) for p in pts[::every]]
        prof.BSplineCurves2d.AddByPointsWithCloseOption(4, len(sel), [v / 1000 for p in sel for v in p], True)
        if prof.End(1) != 0:
            return {"body": False, "error": f"profile End failed at {off}"}
        profs.append(prof)
        origins.append((sel[0][0] / 1000, sel[0][1] / 1000))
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
    m = {safe(lambda: x.BodyName): x for x in part._design_models(doc)}.get(name)
    return {"sections": n, "error": err, "body": bool(m),
            "volume_mm3": round(m.Body.Volume * 1e9, 1) if m else None,
            "faces": safe(lambda: m.Body.Faces(1).Count, -1) if m else None,
            "box": part._body_info(m) if m else None}


def run(app, path):
    doc = next(d for d in (app.Documents.Item(i) for i in range(1, app.Documents.Count + 1))
               if safe(lambda: d.FullName, "").lower() == path.lower())
    data = json.loads(DATA.read_text())
    seat = [(s["offset_mm"], [[p[0] + 700, p[1]] for p in s["points_mm"]]) for s in data["seat"]["sections"]]
    back_rot = [(s["offset_mm"], s["points_mm"][32:] + s["points_mm"][:32]) for s in data["back"]["sections"]]
    shell_mid = [(s["offset_mm"], s["points_mm"]) for s in data["shell"]["sections"][1:-1]]
    tests = [("SEAT_2ND", "front", seat),
             ("BACK_A", "top", back_rot),
             ("BACK_B", "top", [(o, smooth(p, 2)) for o, p in back_rot]),
             ("SHELL_A", "front", [(o, smooth(p, 2)) for o, p in shell_mid]),
             ("SHELL_B", "front", shell_mid)]
    log = {}
    for name, plane, secs in tests:
        if name == "BACK_B" and log.get("BACK_A", {}).get("body"):
            continue
        if name == "SHELL_B" and log.get("SHELL_A", {}).get("body"):
            continue
        log[name] = attempt(app, doc, name, plane, secs)
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(lambda app: run(app, sys.argv[1]), retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

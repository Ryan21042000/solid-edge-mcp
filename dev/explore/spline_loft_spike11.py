"""Spike 11 (part in argv[1]): FULL 29-section MODEL shell with split points that stay consistent along the
whole length (spike 10: 3 arm sections loft fine as 2 or 4 open splines; chunks failed only when they started at
the nose, where the 'rim tip' = highest point per side jumps around).
 S2  2 open splines per section: split at bottom centre + deck centre (x = 0 crossings)
 S4x 4 open splines: bottom centre, right-most point (max x), deck centre, left-most point (min x)
No camera changes."""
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

DATA = Path(__file__).resolve().parent / "step_sections" / "smooth_sections.json"
VT = pythoncom


def split_idx(pts, mode):
    n = len(pts)
    half = n // 2
    if mode == "S2":
        return [0, half, n]
    xr = max(range(1, half), key=lambda i: pts[i][0])
    xl = min(range(half + 1, n), key=lambda i: pts[i][0])
    return [0, xr, half, xl, n]


def profile(doc, s, mode):
    rp, _ = part.resolve_plane(doc, s["plane"], s["offset_mm"])
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    pts = s["points_mm"]
    n = len(pts)
    idx = split_idx(pts, mode)
    cs = []
    for a, b in zip(idx, idx[1:]):
        run = [pts[i % n] for i in range(a, b + 1)]
        cs.append((prof.BSplineCurves2d.AddByPoints(4, len(run), [v / 1000 for p in run for v in p]), len(run)))
    for i, (c, k) in enumerate(cs):
        prof.Relations2d.AddKeypoint(c, k - 1, cs[(i + 1) % len(cs)][0], 0)
    st = prof.End(1)
    safe(lambda: setattr(rp, "Visible", False))
    return prof, (pts[0][0] / 1000, pts[0][1] / 1000), st


def attempt(app, doc, name, secs, mode):
    doc.Models.AddBody(1, name)
    pl = [profile(doc, s, mode) for s in secs]
    bad = [s["c"] for s, (_, _, st) in zip(secs, pl) if st != 0]
    if bad:
        return {"body": False, "bad_profiles": bad}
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
        err = repr(e)[:150]
    for p, _, _ in pl:
        safe(lambda: setattr(p, "Visible", False))
    m = {safe(lambda: x.BodyName): x for x in part._design_models(doc)}.get(name)
    return {"body": bool(m), "error": err, "faces": safe(lambda: m.Body.Faces(1).Count, -1) if m else None,
            "volume_mm3": round(m.Body.Volume * 1e9, 1) if m else None, "box": part._body_info(m) if m else None}


def run(app, path):
    doc = next(d for d in (app.Documents.Item(i) for i in range(1, app.Documents.Count + 1))
               if safe(lambda: d.FullName, "").lower() == path.lower())
    shell = json.loads(DATA.read_text())["shell"]
    log = {}
    for mode in ("S2", "S4x"):
        log[mode] = attempt(app, doc, "SHELL" if mode == "S2" else "SHELL_S4x", shell, mode)
        if log[mode]["body"]:
            break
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

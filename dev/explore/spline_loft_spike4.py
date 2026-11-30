"""Spike 4 (NEW scratch part): which BACK / SHELL spline sections are bad?
 1. Draw every section as a closed spline (every 2nd STEP point), sample it back with BSplineCurve2d.Evaluate,
    test the sampled polyline for SELF-INTERSECTION and for overshoot beyond the input points' box.
 2. Loft BACK as the FIRST body of this fresh part (rules out state left by earlier failed lofts)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
DATA = Path(__file__).resolve().parent / "step_sections" / "sections_sketch.json"
VT = pythoncom


def seg_cross(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0)


def self_intersections(pts):
    n = len(pts)
    hits = []
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if seg_cross(a, b, pts[j], pts[(j + 1) % n]):
                hits.append((round(a[0], 1), round(a[1], 1)))
    return hits


def check(doc, plane, off, pts_mm, every=2):
    rp, _ = part.resolve_plane(doc, plane, off)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    sel = [tuple(p) for p in pts_mm[::every]]
    arr = [v / 1000 for p in sel for v in p]
    sp = prof.BSplineCurves2d.AddByPointsWithCloseOption(4, len(sel), arr, True)
    st = prof.End(1)
    samp = []
    try:
        rng = sp.GetParameterRange()
        t0, t1 = rng[0], rng[1]
    except Exception as e:  # noqa: BLE001
        return prof, (sel[0][0] / 1000, sel[0][1] / 1000), {"offset": off, "end": st,
                                                              "error": "GetParameterRange " + repr(e)[:120]}
    try:
        for k in range(400):
            r = sp.Evaluate(t0 + (t1 - t0) * k / 400, [0.0, 0.0], [0.0, 0.0], [0.0, 0.0])
            pt = r[0] if isinstance(r, tuple) and isinstance(r[0], (tuple, list)) else r
            samp.append((pt[0] * 1000, pt[1] * 1000))
    except Exception as e:  # noqa: BLE001
        try:
            nodes = sp.GetData()
            return prof, (sel[0][0] / 1000, sel[0][1] / 1000), {"offset": off, "end": st, "range": [t0, t1],
                                                                  "error": "Evaluate " + repr(e)[:120],
                                                                  "getdata_len": len(nodes)}
        except Exception as e2:  # noqa: BLE001
            return prof, (sel[0][0] / 1000, sel[0][1] / 1000), {"offset": off, "end": st, "range": [t0, t1],
                                                                  "error": "Evaluate " + repr(e)[:100],
                                                                  "getdata": repr(e2)[:100]}
    xs, ys = [p[0] for p in sel], [p[1] for p in sel]
    over = max(max(0, min(xs) - min(p[0] for p in samp)), max(0, max(p[0] for p in samp) - max(xs)),
               max(0, min(ys) - min(p[1] for p in samp)), max(0, max(p[1] for p in samp) - max(ys)))
    hits = self_intersections(samp)
    return prof, (sel[0][0] / 1000, sel[0][1] / 1000), {"offset": off, "end": st, "self_x": len(hits),
                                                          "where": hits[:3], "overshoot_mm": round(over, 2)}


def run(app):
    require_no_teamcenter_mode(app)
    data = json.loads(DATA.read_text())
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "spline_check_spike", ".par")))
    log: dict = {"doc": doc.FullName}
    profs = {}
    for body, plane in (("back", "top"), ("shell", "front"), ("seat", "front")):
        rows, pl = [], []
        for s in data[body]["sections"]:
            p, o, info = check(doc, plane, s["offset_mm"], s["points_mm"])
            rows.append(info)
            pl.append((p, o))
        log[body] = rows
        profs[body] = pl
    # loft BACK as the first body
    pl = profs["back"]
    doc.Models.AddBody(1, "BACK_FIRST")
    n = len(pl)
    try:
        with quiet_alerts(app):
            doc.Models.AddLoftedProtrusion(
                n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p, _ in pl]),
                VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for _, o in pl]),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
        err = None
    except Exception as e:  # noqa: BLE001
        err = repr(e)[:200]
    names = [safe(lambda: m.BodyName) for m in part._design_models(doc)]
    log["BACK_FIRST"] = {"error": err, "bodies": names}
    for body in profs.values():
        for p, _ in body:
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

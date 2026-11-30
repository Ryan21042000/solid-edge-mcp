"""Spike 10 (NEW scratch part): segmented-spline sections loft as PAIRS but not as 3+ sections (spike 8).
3 shell sections (y -6, -4, -2) per variant, each its own body:
 V1 4 open splines (split at bottom centre, rim tips, deck centre), tangents igNone 44   [spike 8]
 V2 same, end tangency igNatural 113
 V3 2 open splines (split only at bottom centre + deck centre)
 V4 same 72 points as LINES (polygon)  [control: polygons lofted 23 sections before]
 V5 1 closed spline (AddByPointsWithCloseOption)  [spike 7: fails in this region]
No camera changes (user 2026-11-27)."""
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

DATA = Path(__file__).resolve().parent / "step_sections" / "smooth_sections.json"
VT = pythoncom


def split_idx(pts, mode):
    n = len(pts)
    half = n // 2
    if mode == "2":
        return [0, half, n]
    tip_r = max(range(1, half), key=lambda i: pts[i][1])
    tip_l = max(range(half + 1, n), key=lambda i: pts[i][1])
    return [0, tip_r, half, tip_l, n]


def profile(doc, s, mode):
    rp, _ = part.resolve_plane(doc, s["plane"], s["offset_mm"])
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    pts = s["points_mm"]
    n = len(pts)
    if mode == "closed":
        prof.BSplineCurves2d.AddByPointsWithCloseOption(4, n, [v / 1000 for p in pts for v in p], True)
    elif mode == "lines":
        ls = [prof.Lines2d.AddBy2Points(pts[i][0] / 1000, pts[i][1] / 1000, pts[(i + 1) % n][0] / 1000,
                                        pts[(i + 1) % n][1] / 1000) for i in range(n)]
        for i, ln in enumerate(ls):
            prof.Relations2d.AddKeypoint(ln, 1, ls[(i + 1) % n], 0)
    else:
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


def attempt(app, doc, name, secs, mode, tangent):
    doc.Models.AddBody(1, name)
    pl = [profile(doc, s, mode) for s in secs]
    if any(st != 0 for _, _, st in pl):
        return {"body": False, "end_status": [st for _, _, st in pl]}
    n = len(pl)
    err = None
    try:
        with quiet_alerts(app):
            doc.Models.AddLoftedProtrusion(
                n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p, _, _ in pl]),
                VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for _, o, _ in pl]),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, tangent, 0.0, None, tangent, 0.0, None,
                tangent, 0.0, tangent, 0.0)
    except Exception as e:  # noqa: BLE001
        err = repr(e)[:150]
    for p, _, _ in pl:
        safe(lambda: setattr(p, "Visible", False))
    m = {safe(lambda: x.BodyName): x for x in part._design_models(doc)}.get(name)
    return {"body": bool(m), "error": err, "faces": safe(lambda: m.Body.Faces(1).Count, -1) if m else None,
            "volume_mm3": round(m.Body.Volume * 1e9, 1) if m else None}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "loft3_variants", ".par")))
    shell = json.loads(DATA.read_text())["shell"]
    secs = [s for s in shell if s["c"] in (-6.0, -4.0, -2.0)]
    log = {"doc": doc.FullName}
    for name, mode, tan in (("V1_4seg", "4", 44), ("V2_4seg_natural", "4", 113), ("V3_2seg", "2", 44),
                            ("V4_lines", "lines", 44), ("V5_closed", "closed", 44)):
        try:
            log[name] = attempt(app, doc, name, secs, mode, tan)
        except Exception as e:  # noqa: BLE001
            log[name] = {"error": repr(e)[:200]}
            if "server threw" in repr(e).lower():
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

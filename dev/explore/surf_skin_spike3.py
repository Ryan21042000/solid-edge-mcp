"""Seating-surface SKIN: BlueSurf through 2 sketch-spline sections on ANY base planes (json "planes":
[[base, axis, value_mm], ...]) + 3D keypoint guides (Edges collection). Into a NEW scratch part, or --doc <open
scratch part>. NEVER Recompute. Writes only scratch files.
Run: .venv\\Scripts\\python.exe explore\\surf_skin_spike3.py <curves.json> [--doc <scratch .par>]"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igNatural = 113
ARGS = sys.argv[1:]
CURVES = json.loads(Path(ARGS[0]).read_text())
DOC = ARGS[ARGS.index("--doc") + 1] if "--doc" in ARGS else None


def build_skin(app, doc, curves: dict, use_guides=None) -> dict:
    cons = doc.Constructions
    log: dict = {}

    def plane_through(base, axis, value_mm):
        for off in (value_mm, -value_mm):
            rp, _ = part.resolve_plane(doc, base, off)
            fr = part.plane_frame(doc, rp)
            if abs(fr["origin_mm"][axis] - value_mm) < 1e-3:
                return rp, fr
        raise RuntimeError(f"no {base} plane through {value_mm}")

    def sketch_curve(pts, plane):
        base, axis, value = plane
        rp, fr = plane_through(base, axis, value)
        o, sx, sy = fr["origin_mm"], fr["sketch_x"], fr["sketch_y"]
        uv = [(sum((p[i] - o[i]) * sx[i] for i in range(3)) / 1000, sum((p[i] - o[i]) * sy[i] for i in range(3)) / 1000)
              for p in pts]
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        prof.BSplineCurves2d.AddByPoints(4, len(uv), [v for q in uv for v in q])
        if prof.End(0) != 0:
            raise RuntimeError("section profile did not close/validate")
        return prof.CurveBody.Curves, prof.CurveBody.CurveVertices.Item(1)   # grab NOW: the handle goes stale

    def kp_curve(pts):
        n = len(pts)
        res = cons.KeyPointCurves.AddEx(n, [0] * n, [None] * n, [0] * n, [c / 1000 for p in pts for c in p], 1, 1)
        return res[0] if isinstance(res, tuple) else res

    # ORDER MATTERS (2026-11-28): keypoint curves created AFTER the section sketches make the sections' curve
    # handles stale (RPC disconnect / E_INVALIDARG) -> guides FIRST, then the sections, then BlueSurf at once.
    guides = []
    sel = range(len(curves["guides"])) if use_guides is None else use_guides
    for k, g in [(i, curves["guides"][i]) for i in sel]:
        guides.append(kp_curve(g).Edges(1))
    profs = [sketch_curve(s, pl) for s, pl in zip(curves["sections"], curves["planes"])]
    with quiet_alerts(app):
        res = cons.BlueSurfs.Add(2, [p[0] for p in profs], [p[1] for p in profs],
                                 igNatural, 0.0, igNatural, 0.0, len(guides), guides if guides else [None] * 2, igNatural, 0.0, igNatural, 0.0,
                                 False, False)
    f = res[0] if isinstance(res, tuple) else res
    fs = f.Faces(1)
    log["skin"] = {"feature": safe(lambda: f.Name), "faces": fs.Count,
                   "area_mm2": round(sum(fs.Item(i).Area for i in range(1, fs.Count + 1)) * 1e6, 1)}
    return log


def run(app):
    require_no_teamcenter_mode(app)
    if DOC:
        doc = next(d for d in app.Documents if d.FullName.lower() == DOC.lower())
        require_scratch(app, doc, action="modify", tool="surf_skin_spike3")
    else:
        doc = app.Documents.Add("SolidEdge.PartDocument", Company)
        if doc.ModelingMode != 1:
            doc.ModelingMode = 1
        with quiet_alerts(app):
            doc.SaveAs(str(unique_scratch_path("", "surf_skin_spike3", ".par")))
    safe(lambda: doc.SuspendLiveRules(True))
    log = {"doc": doc.FullName}
    modes = json.loads(ARGS[ARGS.index("--modes") + 1]) if "--modes" in ARGS else {"all": None}
    for key, sel in modes.items():
        try:
            log[key] = build_skin(app, doc, CURVES, sel).get("skin")
        except Exception as e:  # noqa: BLE001
            log[key] = repr(e)[:160]
    se_doc.fit_view(doc)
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

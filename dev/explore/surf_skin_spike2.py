"""BlueSurf with SKETCH-SPLINE sections (open B-splines on front planes) + guides as planar sketches or 3D keypoint
curves (NEW scratch part). NEVER Recompute. Writes ONLY a new .par under C:\\SE_MCP_Scratch.
Run: .venv\\Scripts\\python.exe explore\\surf_skin_spike2.py <curves.json>"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igNatural = 113
CURVES = json.loads(Path(sys.argv[1]).read_text())


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    safe(lambda: doc.SuspendLiveRules(True))
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_skin_spike2", ".par")))
    log: dict = {"doc": doc.FullName}
    cons = doc.Constructions

    def plane_through(base, axis, value_mm):
        """Base plane offset so it passes through model coordinate axis = value (sign found from the frame)."""
        for off in (value_mm, -value_mm):
            rp, _ = part.resolve_plane(doc, base, off)
            fr = part.plane_frame(doc, rp)
            if abs(fr["origin_mm"][axis] - value_mm) < 1e-3 or abs(value_mm) < 1e-9:
                return rp, fr
        raise RuntimeError(f"no {base} plane through {value_mm}")

    def sketch_curve(pts, base, axis):
        rp, fr = plane_through(base, axis, pts[0][axis])
        o, sx, sy = fr["origin_mm"], fr["sketch_x"], fr["sketch_y"]
        uv = [(sum((p[i] - o[i]) * sx[i] for i in range(3)) / 1000, sum((p[i] - o[i]) * sy[i] for i in range(3)) / 1000)
              for p in pts]
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        prof.BSplineCurves2d.AddByPoints(4, len(uv), [v for q in uv for v in q])
        st = prof.End(0)
        return prof, st

    def kp_curve(pts):
        n = len(pts)
        res = cons.KeyPointCurves.AddEx(n, [0] * n, [None] * n, [0] * n, [c / 1000 for p in pts for c in p], 1, 1)
        return res[0] if isinstance(res, tuple) else res

    def blue(key, guides):
        secs = [sketch_curve(s, "front", 1) for s in CURVES["sections"]]       # FRESH sections every attempt
        curves = [p.CurveBody.Curves for p, _ in secs]
        origins = [p.CurveBody.CurveVertices.Item(1) for p, _ in secs]
        try:
            with quiet_alerts(app):
                res = cons.BlueSurfs.Add(2, curves, origins, igNatural, 0.0, igNatural, 0.0, len(guides),
                                         guides if guides else [None] * 2, igNatural, 0.0, igNatural, 0.0, False, False)
            f = res[0] if isinstance(res, tuple) else res
            fs = f.Faces(1)
            log[key] = {"ok": True, "feature": safe(lambda: f.Name), "faces": fs.Count,
                        "area_mm2": round(sum(fs.Item(i).Area for i in range(1, fs.Count + 1)) * 1e6, 1)}
            return f
        except Exception as e:  # noqa: BLE001
            log[key] = {"ok": False, "error": repr(e)[:160]}
            return None

    G = CURVES["guides"]          # 0 edgeL 1 crestL 2 seamL 3 centre 4 seamR 5 crestR 6 edgeR
    for key, idx in (("G3_centre_crests", [1, 3, 5]), ("G5_plus_seams", [1, 2, 3, 4, 5]),
                     ("G2_edges_only", [0, 6]), ("G7_all", [0, 1, 2, 3, 4, 5, 6])):
        blue(key, [kp_curve(G[i]).Edges(1) for i in idx])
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

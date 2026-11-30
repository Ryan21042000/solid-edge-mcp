"""Diagnose section splitting (NEW scratch part, closed by the caller): build one BlueSurf section of a surfaces
JSON (--key P --sec 1) and split it at every guide end, reporting each attempt. NEVER Recompute."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import surf_lib  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
ARGS = sys.argv[1:]
arg = lambda k: ARGS[ARGS.index(k) + 1]  # noqa: E731


def run(app):
    require_no_teamcenter_mode(app)
    s = json.loads(Path(arg("--file")).read_text())[arg("--key")]
    k = int(arg("--sec"))
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "v15_diag_split", ".par")))
    pts, (base, axis, value) = s["sections"][k], s["planes"][k]
    ends = [g[0] if k == 0 else g[-1] for g in s["guides"]]
    rp, fr = surf_lib.plane_through(doc, base, axis, value)
    o, sx, sy = fr["origin_mm"], fr["sketch_x"], fr["sketch_y"]
    uvf = lambda p: (sum((p[i] - o[i]) * sx[i] for i in range(3)) / 1000,  # noqa: E731
                     sum((p[i] - o[i]) * sy[i] for i in range(3)) / 1000)
    uv = [uvf(p) for p in pts]
    off = [round(sum((p[i] - o[i]) * fr["normal"][i] for i in range(3)), 4) for p in pts[:3]]
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    curves = prof.BSplineCurves2d
    curves.AddByPoints(4, len(uv), [v for q in uv for v in q])
    log = {"doc": doc.FullName, "plane_offset_of_points_mm": off, "n_points": len(uv), "attempts": []}
    if "--sorted" in ARGS:   # left to right along the section: each split then lands on the LAST piece
        ends = sorted(ends, key=lambda e: uvf(e)[0])
    for e in ends:
        u, v = uvf(e)
        near = min(range(len(uv)), key=lambda i: (uv[i][0] - u) ** 2 + (uv[i][1] - v) ** 2)
        rec = {"end_mm": [round(c, 2) for c in e], "uv": [round(u, 5), round(v, 5)],
               "nearest_pt_index": near, "dist_mm": round(1000 * ((uv[near][0] - u) ** 2 + (uv[near][1] - v) ** 2) ** 0.5, 5),
               "tries": []}
        for j in range(1, curves.Count + 1):
            try:
                curves.Item(j).SplitAtPoint(u, v)
                rec["tries"].append(f"piece {j}: ok")
                break
            except Exception as ex:  # noqa: BLE001
                rec["tries"].append(f"piece {j}: {repr(ex)[:60]}")
        rec["pieces_after"] = curves.Count
        log["attempts"].append(rec)
    log["end"] = safe(lambda: prof.End(0))
    cv = prof.CurveBody.CurveVertices
    verts = []
    for i in range(1, cv.Count + 1):
        p = safe(lambda: cv.Item(i).GetPointData([0.0] * 3))
        p = p[-1] if p and isinstance(p[0], (tuple, list)) else p
        verts.append([round(c * 1000, 1) for c in p] if p else None)
    log["curve_vertices_mm"] = verts
    log["section_first_last_mm"] = [[round(c, 1) for c in pts[0]], [round(c, 1) for c in pts[-1]]]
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

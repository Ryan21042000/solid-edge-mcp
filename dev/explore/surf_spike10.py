"""Last BlueSurf 3-section tries (NEW scratch part). STOPS at the first server exception. NEVER Recompute.
 X1 origins [None]*3       X2 origins = CurveVertices.Item(2) (the other end) on every section
 X3 guides [] (empty)      X4 guides = the section Curves objects as dummies (NumGuideCurves still 0)
Sections: open arcs chord 600, sagitta 50 / 120 / 50 at z 0 / 200 / 400 (Sketches). Stops at the first success.
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igNatural = 113


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike10_bluesurf", ".par")))
    log: dict = {"doc": doc.FullName}
    planes = {0: part.resolve_plane(doc, "top")[0], 200: part.resolve_plane(doc, "top", 200)[0],
              400: part.resolve_plane(doc, "top", 400)[0]}

    def arc(z, sag, y0):
        r = (600 ** 2 / 4 + sag ** 2) / (2 * sag)
        prof = doc.Sketches.Add().Profiles.Add(planes[z])
        prof.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -0.3, y0 / 1000, 0.3, y0 / 1000)
        assert prof.End(0) == 0
        return prof

    def attempt(kind: str, y0: float):
        profs = [arc(z, s, y0) for z, s in ((0, 50), (200, 120), (400, 50))]
        curves = [p.CurveBody.Curves for p in profs]
        origins = {"X1": [None] * 3, "X2": [p.CurveBody.CurveVertices.Item(2) for p in profs]}.get(
            kind, [p.CurveBody.CurveVertices.Item(1) for p in profs])
        guides = {"X3": [], "X4": list(curves)}.get(kind, [None] * 3)
        res = doc.Constructions.BlueSurfs.Add(3, curves, origins, igNatural, 0.0, igNatural, 0.0, 0, guides,
                                              igNatural, 0.0, igNatural, 0.0, False, False)
        f = res[0] if isinstance(res, tuple) else res
        fs = f.Faces(1)
        return {"feature": safe(lambda: f.Name), "area_mm2": round(sum(fs.Item(i).Area for i in range(1, fs.Count + 1)) * 1e6, 3)}

    for i, kind in enumerate(("X1", "X2", "X3", "X4")):
        try:
            with quiet_alerts(app):
                log[kind] = {"ok": True, **attempt(kind, -1000.0 * i)}
        except Exception as e:  # noqa: BLE001
            log[kind] = {"ok": False, "error": repr(e)[:250]}
        se_doc.fit_view(doc)
        if log[kind]["ok"] or "server threw" in log[kind].get("error", "").lower():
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

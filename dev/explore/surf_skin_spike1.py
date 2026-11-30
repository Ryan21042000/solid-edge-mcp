"""BlueSurf skin from 3D KEYPOINT curves: 2 sections + N guides (NEW scratch part). Probes which object of a
keypoint curve BlueSurfs.Add accepts (feature / Body / Edges / single Edge). NEVER Recompute.
Writes ONLY a new .par under C:\\SE_MCP_Scratch.
Run: .venv\\Scripts\\python.exe explore\\surf_skin_spike1.py <curves.json>
curves.json = {"sections": [[[x,y,z] mm, ...], [...]], "guides": [[[x,y,z], ...], ...]}"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import document as se_doc  # noqa: E402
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
        doc.SaveAs(str(unique_scratch_path("", "surf_skin_spike1", ".par")))
    log: dict = {"doc": doc.FullName}
    cons = doc.Constructions

    def kp_curve(pts):
        n = len(pts)
        flat = [c / 1000.0 for p in pts for c in p]
        res = cons.KeyPointCurves.AddEx(n, [0] * n, [None] * n, [0] * n, flat, 1, 1)
        return res[0] if isinstance(res, tuple) else res

    def members(obj):
        try:
            ti = obj._oleobj_.GetTypeInfo()
            attr = ti.GetTypeAttr()
            return sorted({ti.GetNames(ti.GetFuncDesc(i).memid)[0] for i in range(attr.cFuncs)})
        except Exception as e:  # noqa: BLE001
            return repr(e)[:120]

    secs = [kp_curve(s) for s in CURVES["sections"]]
    guides = [kp_curve(g) for g in CURVES["guides"]]
    log["curves"] = {"sections": [safe(lambda c=c: c.Name) for c in secs],
                     "guides": [safe(lambda c=c: c.Name) for c in guides]}
    probe = secs[0]
    log["members"] = members(probe)
    log["probe"] = {k: safe(fn) for k, fn in {
        "type": lambda: probe.Type, "has_Body": lambda: probe.Body is not None,
        "body_edges": lambda: probe.Body.Edges(1).Count, "body_vertices": lambda: probe.Body.Vertices.Count,
        "curvebody": lambda: probe.CurveBody is not None}.items()}

    log["edges"] = safe(lambda: probe.Edges(1).Count)
    sets = {"g0": [], "g2_edges": [guides[0], guides[-1]], "g3": [guides[0], guides[3], guides[-1]],
            "g7": guides}
    for name, gl in sets.items():
        for oname, of in (("origin_startvertex", lambda c: c.Edges(1).Item(1).StartVertex),
                          ("origin_none", lambda c: None)):
            key = f"{name}/{oname}"
            try:
                origins = [of(c) for c in secs]
                with quiet_alerts(app):
                    res = cons.BlueSurfs.Add(2, list(secs), origins, igNatural, 0.0, igNatural, 0.0, len(gl),
                                             list(gl) if gl else [None] * 2, igNatural, 0.0, igNatural, 0.0,
                                             False, False)
                f = res[0] if isinstance(res, tuple) else res
                fs = f.Faces(1)
                log[key] = {"ok": True, "feature": safe(lambda: f.Name), "faces": fs.Count,
                            "area_mm2": round(sum(fs.Item(i).Area for i in range(1, fs.Count + 1)) * 1e6, 1)}
                break
            except Exception as e:  # noqa: BLE001
                log[key] = {"ok": False, "error": repr(e)[:160]}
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

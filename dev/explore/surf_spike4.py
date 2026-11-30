"""Surfacing spike 4 - DIAGNOSTIC (NEW scratch part). Spike 3 ended with an EMPTY part (bodies AND surfaces gone)
although PANEL R had been readable mid-run. Find the call that wipes earlier work: snapshot the whole part after
every single call. No BlueSurf, no Offset here.
 1 arc surface   2 AddBody + Thicken igRight   3 Save   4 AddBody + Thicken igLeft on the SAME face   5 Save
 6 Recompute     7 Save
STOPS at the first server exception. View fitted after every call. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike4", ".par")))
    log: list = [{"doc": doc.FullName}]
    st: dict = {}

    def snap() -> dict:
        models = []
        for m in items(doc.Models):
            b = safe(lambda: m.Body)
            models.append(f"{safe(lambda: m.BodyName)}={round(b.Volume * 1e9, 1) if b is not None else 'no body'}")
        cons = []
        for i in range(1, doc.Constructions.Count + 1):
            c = doc.Constructions.Item(i)
            cons.append("body" if safe(lambda: c.Body) is not None else "no body")
        feats = [f"{safe(lambda: f.Name)}({safe(lambda: f.ModelingModeType)})" for f in items(doc.DesignEdgebarFeatures)
                 if not (safe(lambda: f.Name) or "").startswith("RefPlane")]
        return {"models": models, "constructions": cons, "features": feats}

    def do(label: str, fn) -> bool:
        try:
            with quiet_alerts(app):
                r = fn()
            rec = {"step": label, "ok": True, "returned": r, **snap()}
        except Exception as e:  # noqa: BLE001
            rec = {"step": label, "ok": False, "error": repr(e)[:250], **snap()}
        log.append(rec)
        se_doc.fit_view(doc)
        return "server threw" not in rec.get("error", "").lower()

    def surface():
        rp, _ = part.resolve_plane(doc, "top")
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        prof.Arcs2d.AddByCenterStartEnd(0.0, 0.875, -0.3, 0.0, 0.3, 0.0)
        assert prof.End(0) == 0
        st["surf"] = doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igRight, 0.4, False)
        return safe(lambda: st["surf"].Name)

    def thicken(name: str, side: int):
        def fn():
            fs = st["surf"].Faces(1)
            face = fs.Item(1)
            doc.Models.AddBody(1, name)
            m = doc.Models.AddThickenFeature(side, 0.019, 1, [face])
            return f"faces on surface: {fs.Count}; returned model name: {safe(lambda: m.BodyName)}"
        return fn

    def save():
        doc.Save()
        return "saved"

    def recompute():
        doc.Recompute()
        return "recomputed"

    for label, fn in (("1 arc surface", surface), ("2 thicken igRight -> PANEL R", thicken("PANEL R", part.igRight)),
                      ("3 Save", save), ("4 thicken igLeft -> PANEL L (same face)", thicken("PANEL L", part.igLeft)),
                      ("5 Save", save), ("6 Recompute", recompute), ("7 Save", save)):
        if not do(label, fn):
            log.append({"stopped": f"server exception in {label}"})
            break
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

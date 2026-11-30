"""Do Offset surface / Lofted surface / Replace Face make the synchronous part HYBRID (an Ordered group in PathFinder)?
They report ModelingModeType 2 (seModelingModeOrdered). One NEW scratch part with all three, PartDocument.
OrderedBodyInSyncVisible read before / after each, feature list at the end. NEVER Recompute (G29). The part is
left OPEN (fitted) so the user can look at PathFinder. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
VT = pythoncom


def arc_profile(doc, rp, chord, sag, y0=0.0):
    r = (chord ** 2 / 4 + sag ** 2) / (2 * sag)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    prof.Arcs2d.AddByCenterStartEnd(0.0, (y0 + r - sag) / 1000, -chord / 2000, y0 / 1000, chord / 2000, y0 / 1000)
    assert prof.End(0) == 0
    return prof


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_ordered_check", ".par")))
    log: dict = {"doc": doc.FullName}

    def obs(label):
        log[label] = {"OrderedBodyInSyncVisible": safe(lambda: doc.OrderedBodyInSyncVisible, "read failed"),
                      "ModelingMode": safe(lambda: doc.ModelingMode)}
        se_doc.fit_view(doc)

    obs("0 new part")
    with quiet_alerts(app):
        design.add_panels(doc, [{"name": "BLOCK", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400,
                                 "height": 300}])
        obs("1 block")
        s = doc.Constructions.ExtrudedSurfaces.AddFinite(
            1, [arc_profile(doc, part.resolve_plane(doc, "top")[0], 600, 50, -800.0)], part.igRight, 0.4, False)
        obs("2 extruded surface")
        off = doc.Constructions.OffsetSurfaces.Add(part.igRight, 0.06, s.Faces(1).Item(1))
        obs("3 offset surface")
        log["3 offset surface"]["mode"] = safe(lambda: off.ModelingModeType)
        p1 = arc_profile(doc, part.resolve_plane(doc, "top")[0], 600, 50, -1500.0)
        p2 = arc_profile(doc, part.resolve_plane(doc, "top", 400)[0], 600, 100, -1500.0)
        org = [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(part._profile_origin(p))) for p in (p1, p2)]
        loft = doc.Constructions.LoftedSurfaces.Add(
            2, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p1._oleobj_, p2._oleobj_]), VARIANT(VT.VT_ARRAY | VT.VT_I4, [48, 48]),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, org), 44, 44, 44, 0.0, 44, 0.0, 0, VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []),
            False)
        obs("4 lofted surface")
        log["4 lofted surface"]["mode"] = safe(lambda: loft.ModelingModeType)
        m = part._model_named(doc, "BLOCK")
        prof = doc.ProfileSets.Add().Profiles.Add(part.resolve_plane(doc, "front")[0])
        prof.Arcs2d.AddByCenterStartEnd(0.0, -1.21125, 0.35, 0.3, -0.35, 0.3)
        assert prof.End(0) == 0
        arc_s = doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igSymmetric, 1.0, False)
        rf = m.ReplaceFaces.Add(design._faces_at(m, 2, 300.0)[0], arc_s.Faces(1).Item(1))
        doc.Save()
        obs("5 replace face + save")
        log["5 replace face + save"].update({"mode": safe(lambda: rf.ModelingModeType),
                                             "block_volume_mm3": round(m.Body.Volume * 1e9, 3),
                                             "expected": 79266094.361})
        for c in design._construction_bodies(doc):  # hide the helper surfaces so the block is visible
            safe(lambda: setattr(c, "Visible", False))
        doc.Save()
    log["features"] = [f"{safe(lambda: f.Name)} (mode {safe(lambda: f.ModelingModeType)})"
                       for f in items(doc.DesignEdgebarFeatures)]
    se_doc.fit_view(doc)
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

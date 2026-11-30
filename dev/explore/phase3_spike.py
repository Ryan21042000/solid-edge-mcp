"""Phase 3 spike: raw COM calls for new part -> sketch -> extrude -> cut, on a NEW scratch doc.

Writes ONLY a new file under C:\\SE_MCP_Scratch. Refuses if SE is in Teamcenter mode.
Prints each step so we learn which side constants do what before wrapping them as tools.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker, SolidEdgeError  # noqa: E402

TEMPLATE = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
SCRATCH = Path(r"C:\SE_MCP_Scratch")
igProfileClosed, igLeft, igRight, igSymmetric = 1, 1, 2, 3
igLineStart, igLineEnd = 0, 1


def rng(doc):
    body = doc.Models.Item(1).Body
    mn, mx = body.GetRange([0.0] * 3, [0.0] * 3)
    return {"min_mm": [round(v * 1000, 3) for v in mn], "max_mm": [round(v * 1000, 3) for v in mx],
            "volume_mm3": round(body.Volume * 1e9, 1)}


def rect_profile(doc, plane, x, y, w, h):
    prof = doc.ProfileSets.Add().Profiles.Add(plane)
    L = prof.Lines2d
    p = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    lines = [L.AddBy2Points(*p[i], *p[(i + 1) % 4]) for i in range(4)]
    rel = prof.Relations2d
    for i in range(4):
        rel.AddKeypoint(lines[i], igLineEnd, lines[(i + 1) % 4], igLineStart)
    status = prof.End(igProfileClosed)
    return prof, status


def spike(app):
    log = {}
    caption = app.Caption
    log["caption"] = caption
    if "teamcenter" in caption.lower():
        raise RuntimeError("Teamcenter mode is on; refusing to create documents.")

    doc = app.Documents.Add("SolidEdge.PartDocument", TEMPLATE)
    log["created_type"] = doc.Type
    log["mode_before"] = doc.ModelingMode
    doc.ModelingMode = 2  # ordered
    log["mode_after"] = doc.ModelingMode

    SCRATCH.mkdir(parents=True, exist_ok=True)
    path = SCRATCH / f"{dt.datetime.now():%Y%m%d_%H%M%S}_spike_panel.par"
    assert not path.exists()
    doc.SaveAs(str(path))
    log["saved_as"] = doc.FullName

    planes = {doc.RefPlanes.Item(i).Name: i for i in range(1, doc.RefPlanes.Count + 1)}
    log["refplanes"] = planes
    top = doc.RefPlanes.Item(1)
    log["top_normal"] = list(top.GetNormal([0.0] * 3))

    # Base: 600 x 450 rectangle on Top, extrude 18 mm with igRight
    prof, st = rect_profile(doc, top, 0.0, 0.0, 0.600, 0.450)
    log["base_profile_end_status"] = st
    feat = doc.Models.AddFiniteExtrudedProtrusion(1, [prof], igRight, 0.018)
    prof.Visible = False
    log["base_feature_type"] = type(feat).__name__
    log["after_base_igRight"] = rng(doc)

    # Rabbet: 600 x 6 strip along the y=450 edge, on Top plane, cut 9 mm with igRight
    prof2, st2 = rect_profile(doc, top, 0.0, 0.444, 0.600, 0.006)
    log["rabbet_profile_end_status"] = st2
    model = doc.Models.Item(1)
    cut = model.ExtrudedCutouts.AddFinite(prof2, igLeft, igRight, 0.009)
    prof2.Visible = False
    s = cut.Status
    log["cut_status_raw"] = s if not isinstance(s, tuple) else list(s)
    log["after_cut"] = rng(doc)
    log["expected_volume_mm3"] = 600 * 450 * 18 - 600 * 6 * 9
    log["dirty"] = bool(doc.Dirty)
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(spike, retry_busy=False).result(), indent=2))
    except SolidEdgeError as e:
        print("COM error:", json.dumps(e.to_dict(), indent=2))
    finally:
        w.stop()

"""Spike: create a MULTI-BODY scratch part. Body 1 'SIDE PANEL' (18 x 450 x 700), then AddBody 'TOP PANEL'
(600 x 450 x 18 on top), activate it, extrude into it; then a 35 mm circle cut through the top panel.
Writes ONLY a new .par under C:\\SE_MCP_Scratch. Refuses in Teamcenter mode."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker, SolidEdgeError  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igLeft, igRight, igProfileClosed, igLineStart, igLineEnd, igPartType = 1, 2, 1, 0, 1, 1


def rect(doc, plane, x, y, w, h):
    prof = doc.ProfileSets.Add().Profiles.Add(plane)
    p = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    ln = [prof.Lines2d.AddBy2Points(*p[i], *p[(i + 1) % 4]) for i in range(4)]
    for i in range(4):
        prof.Relations2d.AddKeypoint(ln[i], igLineEnd, ln[(i + 1) % 4], igLineStart)
    assert prof.End(igProfileClosed) == 0
    return prof


def bodies(doc):
    out = []
    for m in items(doc.Models):
        b = safe(lambda: m.Body)
        if b is None:
            continue
        mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
        out.append({"name": m.BodyName, "active": safe(lambda: bool(m.IsBodyActive)),
                    "volume_mm3": round(b.Volume * 1e9, 1),
                    "size_mm": [round((q - p) * 1000, 2) for p, q in zip(mn, mx)],
                    "min_mm": [round(v * 1000, 2) for v in mn]})
    return out


def spike(app):
    require_no_teamcenter_mode(app)
    log = {}
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    doc.ModelingMode = 2
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "multibody_spike", ".par")))
    log["doc"] = doc.FullName
    top_plane = doc.RefPlanes.Item(1)  # Top (xy), normal +Z
    front_plane = doc.RefPlanes.Item(3)

    # Body 1: side panel 18 (X) x 450 (Y) x 700 (Z): rectangle on top plane, extrude 700 up
    p1 = rect(doc, top_plane, 0.0, 0.0, 0.018, 0.450)
    doc.Models.AddFiniteExtrudedProtrusion(1, [p1], igRight, 0.700)
    m1 = doc.Models.Item(1)
    log["body1_name_default"] = m1.BodyName
    m1.BodyName = "SIDE PANEL"
    log["after_body1"] = bodies(doc)

    # Body 2: new design body, activate, extrude a 600 x 450 x 18 top panel sitting on z=700..718
    count_before = doc.Models.Count
    doc.Models.AddBody(igPartType, "TOP PANEL")
    log["models_count_before_after_AddBody"] = [count_before, doc.Models.Count]
    m2 = next(m for m in items(doc.Models) if m.BodyName == "TOP PANEL")
    m2.ActivateBody()
    log["top_panel_active"] = bool(m2.IsBodyActive)
    off = doc.RefPlanes.AddParallelByDistance(top_plane, 0.700, 2)
    p2 = rect(doc, off, 0.0, 0.0, 0.600, 0.450)
    attempts = []
    try:
        f = m2.ExtrudedProtrusions.AddFinite(p2, igLeft, igRight, 0.018)
        attempts.append({"call": "TOP_PANEL_model.ExtrudedProtrusions.AddFinite", "ok": True})
    except Exception as e:  # noqa: BLE001
        attempts.append({"call": "TOP_PANEL_model.ExtrudedProtrusions.AddFinite", "ok": False, "error": repr(e)})
    log["body2_attempts"] = attempts
    log["after_body2"] = bodies(doc)

    # Circle cut: 35 mm hole through the top panel at (300, 225), only into the active body
    p3 = doc.ProfileSets.Add().Profiles.Add(off)
    p3.Circles2d.AddByCenterRadius(0.300, 0.225, 0.0175)
    log["circle_profile_end"] = p3.End(igProfileClosed)
    try:
        m2.ExtrudedCutouts.AddFinite(p3, igLeft, igRight, 0.018)
        log["circle_cut"] = "ok"
    except Exception as e:  # noqa: BLE001
        log["circle_cut"] = repr(e)
    log["after_hole"] = bodies(doc)
    log["expected_top_volume_after_hole_mm3"] = round(600 * 450 * 18 - math.pi * 17.5 ** 2 * 18, 1)
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(spike, retry_busy=False).result(), indent=2))
    except SolidEdgeError as e:
        print("COM error:", json.dumps(e.to_dict(), indent=2))
    except Exception as e:  # noqa: BLE001
        print("Error:", repr(e))
    finally:
        w.stop()

"""Rotation spike (synchronous, multi-body) on a NEW scratch part:
 A) box with dAngle=30deg on the top plane -> panel rotated about Z (where is the pivot?)
 B) angular reference plane: Top tilted 15deg about its intersection with Front (the X axis),
    then sketch + extrude 18 mm -> tilted panel
Writes ONLY a new .par under C:\\SE_MCP_Scratch. Refuses in Teamcenter mode."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igLeft, igRight, igProfileClosed, igLineStart, igLineEnd, igPartType = 1, 2, 1, 0, 1, 1
igNormalSide, igPivotStart, igPivotEnd = 2, 3, 4


def bodies(doc) -> dict:
    out = {}
    for m in items(doc.Models):
        b = safe(lambda: m.Body)
        if b is None:
            continue
        mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
        out[m.BodyName] = {"vol": round(b.Volume * 1e9, 2),
                           "min": [round(v * 1000, 2) for v in mn], "max": [round(v * 1000, 2) for v in mx]}
    return out


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "rotation_spike", ".par")))
    top, right, front = doc.RefPlanes.Item(1), doc.RefPlanes.Item(2), doc.RefPlanes.Item(3)
    log = {"doc": doc.FullName, "mode": doc.ModelingMode}

    # A) 600 x 18 footprint, 700 tall, rotated 30 deg about Z
    try:
        doc.Models.AddBody(igPartType, "ROTATED Z30")
        doc.Models.AddBoxByTwoPoints(0, 0, 0, 0.600, 0.018, 0, math.radians(30), 0.700, top, igRight,
                                     False, None, 0)
        a = math.radians(30)
        corners = [(0, 0), (0.6 * math.cos(a), 0.6 * math.sin(a)), (-0.018 * math.sin(a), 0.018 * math.cos(a)),
                   (0.6 * math.cos(a) - 0.018 * math.sin(a), 0.6 * math.sin(a) + 0.018 * math.cos(a))]
        log["A"] = {"ok": True, "bodies": bodies(doc),
                    "expected_if_pivot_at_first_point": {
                        "min": [round(min(c[0] for c in corners) * 1000, 2), round(min(c[1] for c in corners) * 1000, 2)],
                        "max": [round(max(c[0] for c in corners) * 1000, 2), round(max(c[1] for c in corners) * 1000, 2)]},
                    "expected_volume": 600 * 18 * 700}
    except Exception as e:  # noqa: BLE001
        log["A"] = {"ok": False, "error": repr(e)[:300]}

    # B) tilted plane: Top rotated 15 deg about the X axis (pivot = Front plane)
    attempts = []
    tilted = None
    for pivot_name, pivot in (("front", front), ("right", right)):
        for origin in (igPivotStart, igPivotEnd):
            try:
                tilted = doc.RefPlanes.AddAngularByAngle(top, math.radians(15), igNormalSide, pivot, origin)
                n = tilted.GetNormal([0.0] * 3)
                attempts.append({"pivot": pivot_name, "origin": origin, "ok": True,
                                 "normal": [round(v, 4) for v in n]})
                break
            except Exception as e:  # noqa: BLE001
                attempts.append({"pivot": pivot_name, "origin": origin, "ok": False, "error": repr(e)[:160]})
        if tilted is not None:
            break
    log["B_plane_attempts"] = attempts
    if tilted is not None:
        try:
            doc.Models.AddBody(igPartType, "TILTED X15")
            prof = doc.ProfileSets.Add().Profiles.Add(tilted)
            p = [(0.0, 0.0), (0.600, 0.0), (0.600, 0.400), (0.0, 0.400)]
            ln = [prof.Lines2d.AddBy2Points(*p[i], *p[(i + 1) % 4]) for i in range(4)]
            for i in range(4):
                prof.Relations2d.AddKeypoint(ln[i], igLineEnd, ln[(i + 1) % 4], igLineStart)
            assert prof.End(igProfileClosed) == 0
            doc.Models.AddFiniteExtrudedProtrusion(1, [prof], igRight, 0.018)
            log["B"] = {"ok": True, "bodies": bodies(doc), "expected_volume": 600 * 400 * 18,
                        "expected_z_span_if_tilted_about_X": round(400 * math.sin(math.radians(15))
                                                                   + 18 * math.cos(math.radians(15)), 2)}
        except Exception as e:  # noqa: BLE001
            log["B"] = {"ok": False, "error": repr(e)[:300]}
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1))
    finally:
        w.stop()

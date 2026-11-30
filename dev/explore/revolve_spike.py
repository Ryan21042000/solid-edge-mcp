"""Revolve spike on a NEW scratch part (synchronous, multi-body).
Turned leg: half profile on the FRONT plane (sketch x -> X, y -> Z), axis = vertical line x = 0:
  (0,0) (25,0) (25,100) (15,150) (15,300) (0,300)  -> D50 x 100, cone 50 -> 30 over 50, D30 x 150
Variants (each a new body, shifted along X so they don't touch):
  A edge_axis_rad  : axis = the profile's own x=0 edge, angle 2*pi
  B separate_axis  : axis = an extra line x=0 drawn outside the loop (z -10..310), angle 2*pi
  C edge_axis_deg  : like A, angle 360  (radians or degrees?)
  D half_turn      : like A, angle pi (expect half volume)
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
PTS = [(0, 0), (25, 0), (25, 100), (15, 150), (15, 300), (0, 300)]
EXPECTED = math.pi * 25 ** 2 * 100 + math.pi * 50 / 3 * (25 ** 2 + 25 * 15 + 15 ** 2) + math.pi * 15 ** 2 * 150


def build(doc, name, dx, axis_mode, angle):
    doc.Models.AddBody(1, name)
    rp, _ = part.resolve_plane(doc, "front", 0)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    pts = [((x + dx) / 1000, y / 1000) for x, y in PTS]
    lines = [prof.Lines2d.AddBy2Points(*a, *b) for a, b in zip(pts, pts[1:] + pts[:1])]
    for i, ln in enumerate(lines):
        prof.Relations2d.AddKeypoint(ln, part.igLineEnd, lines[(i + 1) % len(lines)], part.igLineStart)
    if axis_mode == "edge":
        axis_line = lines[-1]                      # (0,300) -> (0,0), the x = 0 edge
    else:
        axis_line = prof.Lines2d.AddBy2Points(dx / 1000, -0.01, dx / 1000, 0.31)
    ax = prof.SetAxisOfRevolution(axis_line)
    status = prof.End(1)
    rec = {"end_status": status, "axis_obj": repr(ax)[:60]}
    if status != 0:
        rec["error"] = "profile not valid"
        return rec
    try:
        with quiet_alerts(doc.Application):
            doc.Models.AddFiniteRevolvedProtrusionSync(1, [prof], ax, part.igRight, angle)
        b = design._all_boxes(doc).get(name)
        rec.update({"vol": round(b[2], 3) if b else None, "min": [round(v, 3) for v in b[0]] if b else None,
                    "max": [round(v, 3) for v in b[1]] if b else None})
    except Exception as e:  # noqa: BLE001
        rec["error"] = repr(e)[:250]
        safe(lambda: setattr(prof, "Visible", False))
    return rec


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "revolve_spike", ".par")))
    log = {"doc": doc.FullName, "expected_full": round(EXPECTED, 3), "expected_half": round(EXPECTED / 2, 3)}
    for name, dx, mode, ang in (("A_edge_rad", 0, "edge", 2 * math.pi), ("B_separate", 100, "separate", 2 * math.pi),
                                ("C_edge_deg", 200, "edge", 360.0), ("D_half", 300, "edge", math.pi)):
        log[name] = build(doc, name, dx, mode, ang)
        if "error" in log[name] and "exception" in log[name]["error"].lower():
            break  # stop at a server exception (G24 lesson)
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

"""SE Hole command spike on a NEW scratch part (synchronous, multi-body).
PANEL = 600 x 400 x 19.05 (3/4") centered, z 0..19.05; OTHER = a second panel under it (must stay untouched).
Each case: HoleDataCollection.Add(type, ...) -> profile on the top face with Holes2d (fallback Circles2d) ->
Holes.AddSyncMultiBody(1, [profile], side, extent, depth, data, 1, [PANEL body]). Volume removed is reported.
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
igRegularHole, igCounterboreHole, igCountersinkHole = 33, 34, 35
igFinite, igThroughAll = 13, 16
T = 19.05


def vols(doc):
    return {n: round(v[2], 3) for n, v in design._all_boxes(doc).items()}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "hole_spike", ".par")))
    log = {"doc": doc.FullName}
    design.add_panels(doc, [
        {"name": "PANEL", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400, "height": T},
        {"name": "OTHER", "x": -300, "y": 0, "z": -T, "width": 600, "depth": 400, "height": T},
    ])
    panel = part._model_named(doc, "PANEL")
    top_plane, _ = part.resolve_plane(doc, "top", T)
    hdc = doc.HoleDataCollection
    log["hdc_count0"] = safe(lambda: hdc.Count)

    def case(label, make_data, extent, depth_mm, x_mm, y_mm, expected=None):
        before = vols(doc)
        rec = {}
        try:
            data = make_data()
            rec["data"] = {k: safe(lambda: getattr(data, k)) for k in
                           ("HoleType", "HoleDiameter", "CounterboreDiameter", "CounterboreDepth",
                            "CountersinkDiameter", "CountersinkAngle", "BottomAngle", "Units")}
            prof = doc.ProfileSets.Add().Profiles.Add(top_plane)
            try:
                prof.Holes2d.Add(x_mm / 1000, y_mm / 1000)
                rec["profile"] = "Holes2d"
            except Exception as e:  # noqa: BLE001
                rec["holes2d_error"] = repr(e)[:150]
                prof.Circles2d.AddByCenterRadius(x_mm / 1000, y_mm / 1000, 0.001)
                rec["profile"] = "Circles2d"
            rec["end_status"] = prof.End(1)
            with quiet_alerts(app):
                h = panel.Holes.AddSyncMultiBody(1, [prof], part.igLeft, extent, depth_mm / 1000, data, 1,
                                                 [panel.Body])
            rec["ok"] = True
            rec["hole"] = repr(h)[:80]
        except Exception as e:  # noqa: BLE001
            rec["ok"] = False
            rec["error"] = repr(e)[:400]
        after = vols(doc)
        rec["removed_mm3"] = round(before["PANEL"] - after["PANEL"], 3)
        rec["other_changed"] = abs(before["OTHER"] - after["OTHER"]) > 0.01
        if expected is not None:
            rec["flat_cylinder_mm3"] = round(expected, 3)
        log[label] = rec

    r = 4.0
    case("simple_D8_blind10", lambda: hdc.Add(igRegularHole, 0.008), igFinite, 10, -200, 100, math.pi * r * r * 10)
    case("simple_D8_through", lambda: hdc.Add(igRegularHole, 0.008), igThroughAll, 0, -100, 100, math.pi * r * r * T)
    case("simple_D8_blind10_flat", lambda: hdc.Add(igRegularHole, 0.008, BottomAngle=0.0), igFinite, 10, 0, 100,
         math.pi * r * r * 10)
    case("cbore_D5_cb10x5_through", lambda: hdc.Add(igCounterboreHole, 0.005, CounterboreDiameter=0.010,
                                                     CounterboreDepth=0.005), igThroughAll, 0, 100, 100,
         math.pi * 2.5 ** 2 * (T - 5) + math.pi * 25 * 5)
    case("csink_D5_cs10_90_through", lambda: hdc.Add(igCountersinkHole, 0.005, CountersinkDiameter=0.010,
                                                      CountersinkAngle=math.radians(90)), igThroughAll, 0, 200, 100)
    # degrees? expected: cylinder D5 through + extra of a 90-deg cone D10 -> D5 (2.5 deep)
    cs_exp = math.pi * 2.5 ** 2 * T + (math.pi * 2.5 / 3 * (25 + 12.5 + 6.25) - math.pi * 6.25 * 2.5)
    case("csink_D5_cs10_90DEG_through", lambda: hdc.Add(igCountersinkHole, 0.005, CountersinkDiameter=0.010,
                                                         CountersinkAngle=90.0), igThroughAll, 0, 200, 200, cs_exp)
    case("simple_D8_blind10_V118", lambda: hdc.Add(igRegularHole, 0.008, BottomAngle=118.0), igFinite, 10, -200, 200,
         math.pi * 16 * 10 + math.pi * 16 * (4 / math.tan(math.radians(59))) / 3)
    log["final_vols"] = vols(doc)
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

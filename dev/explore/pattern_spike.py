"""Pattern spike on a NEW scratch part (synchronous, multi-body). STOPS at the first server exception (G24 lesson).
PANEL 600 x 400 x 18 (x -300..300, y 0..400, z 0..18); SLAT 600 x 50 x 18 at y 500..550.
 S1 rectangular pattern of an extruded-cut hole D5 x 12 (add_holes): 5 along X, spacing 32 -> 5x volume
 S2 rectangular pattern of a Hole feature D8 x 10 (add_hole_feature): 3 x 2, spacing 50 / 50 -> 6x
 S3 circular pattern of a hole D6 x 10 at (100, 200): 6 around (0, 200), 60 deg -> 6x
 S4 rectangular pattern of SLAT's own box feature: 1 x 4 along Y, spacing 80 -> merged? new bodies? constructions?
Models.Patterns.AddByRectangular(n, feats, plane, nx, ny, sx, sy, angle, method 2 = fixed spacing, ref index 1)
Models.Patterns.AddByCircular(n, feats, plane, count, angle_rad, axis_point, method 2, side 1, arc False)
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


def feats(doc):
    return [(safe(lambda: f.Name), f) for f in items(doc.DesignEdgebarFeatures)]


def newest(doc, before_names):
    return [(n, f) for n, f in feats(doc) if n not in before_names]


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "pattern_spike", ".par")))
    design.add_panels(doc, [{"name": "PANEL", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400, "height": 18},
                            {"name": "SLAT", "x": -300, "y": 500, "z": 0, "width": 600, "depth": 50, "height": 18}])
    top, _ = part.resolve_plane(doc, "top", 0)
    panel = part._model_named(doc, "PANEL")
    log = {"doc": doc.FullName}

    def vols():
        return {n: round(v[2], 3) for n, v in design._all_boxes(doc).items()}

    def step(label, make_feature, do_pattern, expect_factor=None):
        names0 = {n for n, _ in feats(doc)}
        one = make_feature()
        new = newest(doc, names0)
        rec = {"made": one.get("removed_mm3") if isinstance(one, dict) else None, "new_features": [n for n, _ in new]}
        v0 = vols()
        try:
            with quiet_alerts(app):
                do_pattern([f for _, f in new])
            v1 = vols()
            rec.update({"ok": True, "removed_by_pattern": round(v0["PANEL"] - v1["PANEL"], 3),
                        "models": doc.Models.Count, "constructions": doc.Constructions.Count})
            if expect_factor and rec["made"]:
                rec["expected_by_pattern"] = round(rec["made"] * (expect_factor - 1), 3)
        except Exception as e:  # noqa: BLE001
            rec.update({"ok": False, "error": repr(e)[:250]})
        log[label] = rec
        return "server threw" not in repr(rec.get("error", "")).lower()

    ok = step("S1_rect_cut", lambda: design.add_holes(doc, "PANEL", "top", 5, [[-250, 37]], depth=12),
              lambda fs: panel.Patterns.AddByRectangular(len(fs), fs, top, 5, 1, 0.032, 0.0, 0.0, 2, 1), 5)
    if ok:
        ok = step("S2_rect_hole", lambda: design.add_hole_feature(doc, "PANEL", "top", 8, [[-250, 200]], depth=10),
                  lambda fs: panel.Patterns.AddByRectangular(len(fs), fs, top, 3, 2, 0.05, 0.05, 0.0, 2, 1), 6)
    if ok:
        ok = step("S3_circ_3d_axis", lambda: design.add_holes(doc, "PANEL", "top", 6, [[100, 200]], depth=10),
                  lambda fs: panel.Patterns.AddByCircular(len(fs), fs, top, 6, math.radians(60), [0.0, 0.2, 0.018],
                                                          2, 1, False), 6)
    if ok:
        slat = part._model_named(doc, "SLAT")
        box_feats = [f for n, f in feats(doc) if n and n.startswith("Box_")]
        prints = {design._fingerprint(x.Body): x.BodyName for x in part._design_models(doc)}
        slat_feats = [f for f in box_feats if design._feature_owners(f, prints) == {"SLAT"}]
        v0 = vols()
        rec = {"slat_features": [safe(lambda: f.Name) for f in slat_feats], "models_before": doc.Models.Count}
        try:
            slat.ActivateBody()
            with quiet_alerts(app):
                slat.Patterns.AddByRectangular(len(slat_feats), slat_feats, top, 1, 4, 0.0, 0.08, 0.0, 2, 1)
            v1 = vols()
            rec.update({"ok": True, "bodies_after": {n: v for n, v in v1.items()},
                        "slat_box_after": [round(v, 3) for v in design._box_mm(part._model_named(doc, "SLAT"))[0] +
                                           design._box_mm(part._model_named(doc, "SLAT"))[1]],
                        "models": doc.Models.Count, "constructions": doc.Constructions.Count,
                        "slat_vol_factor": round(v1["SLAT"] / v0["SLAT"], 4)})
        except Exception as e:  # noqa: BLE001
            rec.update({"ok": False, "error": repr(e)[:250]})
        log["S4_body_pattern"] = rec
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

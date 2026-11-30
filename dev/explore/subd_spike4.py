"""Subdivision spike 4 (2026-11-28, NEW scratch part): the Blender-style operations a cage design needs.
Spikes 1-3: AddBox ok (synchronous); edge blend 1.0 = SHARP (default), lower = rounder; CageScale ok; CageOffset ok;
SyncLinearMove ok with FEATURE faces (feat.Faces) on the CAGE ConstructionModel (feat.Parent), connected 2, prec 0.
Here: 1 box 600 x 500 x 300, 3 x 3 x 2 segments; 2 all edges smooth (blend 0, edges re-fetched each time);
3 INSET the top-centre face (SplitFacesWithOffset); 4 EXTRUDE it down (lift segments + SyncLinearMove) = tub
cavity; 5 symmetry (StartSymmetry on the Right plane / StopSymmetry); 6 the smooth body -> DESIGN body
(Models.ToggleToDesigns) on purpose LAST. Every step reports cage faces / subd volume / range or the raw error."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402


def err(e) -> str:
    return repr(e)[:150]


def center(f):
    r = f.GetRange([0.0] * 3, [0.0] * 3)
    return [(a + b) / 2 for a, b in zip(r[0], r[1])]


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "subd_spike4", ".par")))
    log: dict = {"doc": doc.FullName}
    with quiet_alerts(app):
        feat = doc.Constructions.SubdivisionFeatures.AddBox([0.0, 0.0, 0.15], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
                                                            [0.0, 0.0, 1.0], 0.6, 0.5, 0.3, 3, 3, 2)
    cage_cm = feat.Parent

    def bodies():
        _, c, s = feat.GetSubdivisionBodies()
        return c[0], s[0]

    def state():
        c, s = bodies()
        r = s.GetRange([0.0] * 3, [0.0] * 3)
        return {"cage_faces": c.Faces(1).Count, "subd_volume_mm3": round(s.Volume * 1e9, 1),
                "range_mm": [round(v * 1000, 1) for v in list(r[0]) + list(r[1])]}

    log["1_box"] = state()
    # 2 smooth every edge, re-fetching the edge list after each change (the cage is rebuilt)
    n_edges = bodies()[0].Edges(1).Count
    fails = []
    for i in range(1, n_edges + 1):
        try:
            feat.SetBlendValue(bodies()[0].Edges(1).Item(i), 0.0)
        except Exception as e:  # noqa: BLE001
            fails.append((i, err(e)[-30:]))
    log["2_smooth_all"] = {"edges": n_edges, "failed": len(fails), "first_fail": fails[:2], **state()}
    time.sleep(0.5)
    # 3 inset the top-centre face (feature faces, as the move needs)
    try:
        ff = feat.Faces(1)
        faces = [ff.Item(i) for i in range(1, ff.Count + 1)]
        top = max(faces, key=lambda f: (round(center(f)[2], 4), -abs(center(f)[0]) - abs(center(f)[1])))
        with quiet_alerts(app):
            feat.SplitFacesWithOffset(1, [top], 30.0)
        log["3_inset"] = {"ok": True, **state()}
    except Exception as e:  # noqa: BLE001
        log["3_inset"] = {"ok": False, "error": err(e)}
    # 4 extrude the inset face DOWN 200 mm: lift segment count 1, then the move
    try:
        before = safe(lambda: cage_cm.GetSubdivisionLiftSegmentCount(1))
        cage_cm.SetSubdivisionLiftSegmentCount(1, 1)
        ff = feat.Faces(1)
        faces = [ff.Item(i) for i in range(1, ff.Count + 1)]
        top = min((f for f in faces if center(f)[2] > 0.299), key=lambda f: abs(center(f)[0]) + abs(center(f)[1]))
        with quiet_alerts(app):
            cage_cm.SyncLinearMove(1, [top], 2, 0, None, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0, None, 0.2, False, False)
        log["4_extrude_down"] = {"ok": True, "lift_before": before,
                                 "lift_now": safe(lambda: cage_cm.GetSubdivisionLiftSegmentCount(1)), **state()}
    except Exception as e:  # noqa: BLE001
        log["4_extrude_down"] = {"ok": False, "error": err(e)}
    # 5 symmetry about the Right plane (x = 0)
    try:
        right = next(doc.RefPlanes.Item(i) for i in range(1, 4) if "right" in str(doc.RefPlanes.Item(i).Name).lower())
        for side in (1, 0, 2):
            try:
                feat.StartSymmetry(right, side)
                log["5_symmetry_start"] = {"ok": True, "side": side}
                break
            except Exception as e:  # noqa: BLE001
                log[f"5_symmetry_side{side}"] = err(e)
        feat.StopSymmetry()
        log["5_symmetry_stop"] = {"ok": True, **state()}
    except Exception as e:  # noqa: BLE001
        log["5_symmetry"] = {"ok": False, "error": err(e)}
    with quiet_alerts(app):
        doc.Save()
    # 6 to a design body
    try:
        m0 = doc.Models.Count
        with quiet_alerts(app):
            doc.Models.ToggleToDesigns.Add(1, [bodies()[1]])
        names = [safe(lambda i=i: doc.Models.Item(i).BodyName) for i in range(1, doc.Models.Count + 1)]
        log["6_to_design"] = {"ok": True, "models_before": m0, "models_after": doc.Models.Count, "names": names,
                              "design_volume_mm3": safe(lambda: round(doc.Models.Item(doc.Models.Count).Body.Volume
                                                                        * 1e9, 1)),
                              "subdivision_features_left": safe(lambda: doc.Constructions.SubdivisionFeatures.Count)}
    except Exception as e:  # noqa: BLE001
        log["6_to_design"] = {"ok": False, "error": err(e)}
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

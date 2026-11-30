"""Subdivision spike 8 (2026-11-28, NEW scratch part): finish the basic toolkit on a SMOOTH cube cage (sphere
primitive level 1 = 6 faces, everything blend 3.0). Spike 7: lift works (drag a feature face with lift count 1,
bCopy False -> +4 cage faces); crease needs re-fetching after every change.
 1 cube cage 600 x 500 x 300 (AddSphere level 1)
 2 SplitFacesUniform: the 4 SIDE faces split by 2 (a horizontal edge loop around the middle) - reference edges
   = each face's top / bottom edges
 3 crease the 4 TOP edges (blend 0), re-fetching the feature edges before each one (match by midpoint)
 4 symmetry: StartSymmetry(Right plane via part.resolve_plane, side 0/1/2), move the +X side face 50 mm out,
   check the -X side followed, StopSymmetry."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402

X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]


def err(e) -> str:
    return repr(e)[:120]


def center(o):
    r = o.GetRange([0.0] * 3, [0.0] * 3)
    return [(a + b) / 2 for a, b in zip(r[0], r[1])]


def st(feat):
    _, c, s = feat.GetSubdivisionBodies()
    rs = s[0].GetRange([0.0] * 3, [0.0] * 3)
    rc = c[0].GetRange([0.0] * 3, [0.0] * 3)
    return {"cage_faces": c[0].Faces(1).Count, "subd_volume_mm3": round(s[0].Volume * 1e9, 1),
            "cage_range_mm": [round(v * 1000, 1) for v in list(rc[0]) + list(rc[1])],
            "subd_range_mm": [round(v * 1000, 1) for v in list(rs[0]) + list(rs[1])]}


def feat_faces(feat):
    ff = feat.Faces(1)
    return [ff.Item(i) for i in range(1, ff.Count + 1)]


def cage_faces(feat):
    """Feature faces that are CAGE faces (planar: the cage is a polyhedron; body faces are B-spline)."""
    return [f for f in feat_faces(feat) if f.Geometry.Type == -1909484335]


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "subd_spike8", ".par")))
    log: dict = {"doc": doc.FullName}
    with quiet_alerts(app):
        feat = doc.Constructions.SubdivisionFeatures.AddSphere([0.0, 0.0, 0.15], X, Y, Z, 0.6, 0.5, 0.3, 1)
    cage_cm = feat.Parent
    log["1_cube_cage"] = {**st(feat), "feature_faces": len(feat_faces(feat)), "cage_faces_planar": len(cage_faces(feat))}
    # 2 split the 4 side faces by 2
    try:
        sides = [f for f in cage_faces(feat) if abs(center(f)[2] - 0.15) < 1e-6]
        refs_s, refs_e = [], []
        for f in sides:
            fe = f.Edges
            es = [fe.Item(i) for i in range(1, fe.Count + 1)]
            es.sort(key=lambda e: center(e)[2])
            refs_s.append(es[-1])      # top edge
            refs_e.append(es[0])       # bottom edge
        with quiet_alerts(app):
            feat.SplitFacesUniform(2, len(sides), sides, refs_s, refs_e)
        log["2_split_sides"] = {"ok": True, "faces_split": len(sides), **st(feat)}
    except Exception as e:  # noqa: BLE001
        log["2_split_sides"] = {"ok": False, "error": err(e)}
    # 3 crease the 4 top edges, re-fetching
    res = []
    for k in range(4):
        try:
            top = max(cage_faces(feat), key=lambda f: center(f)[2])
            fe = top.Edges
            mids = [center(fe.Item(i)) for i in range(1, fe.Count + 1)]
            edges = feat.Edges(1)
            cands = [edges.Item(i) for i in range(1, edges.Count + 1)]
            match = [e for e in cands if any(sum((a - b) ** 2 for a, b in zip(center(e), m)) < 1e-10 for m in mids)]
            todo = [e for e in match if float(feat.GetBlendValue(e)) != 0.0]
            if not todo:
                break
            feat.SetBlendValue(todo[0], 0.0)
            res.append("ok")
        except Exception as e:  # noqa: BLE001
            res.append(err(e)[-30:])
    log["3_crease_top"] = {"results": res, **st(feat)}
    # 4 symmetry
    try:
        rp, desc = part.resolve_plane(doc, "right", 0.0)
        started = None
        for side in (0, 1, 2):
            try:
                feat.StartSymmetry(rp, side)
                started = side
                break
            except Exception as e:  # noqa: BLE001
                log[f"4_sym_side{side}"] = err(e)
        if started is not None:
            plus_x = max(cage_faces(feat), key=lambda f: center(f)[0])
            before = st(feat)["subd_range_mm"]
            with quiet_alerts(app):
                cage_cm.SyncLinearMove(1, [plus_x], 2, 0, None, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, None, 0.05, False, False)
            after = st(feat)["subd_range_mm"]
            feat.StopSymmetry()
            log["4_symmetry"] = {"side": started, "range_before": before, "range_after": after,
                                 "mirrored": after[0] < before[0] - 1, **st(feat)}
    except Exception as e:  # noqa: BLE001
        log["4_symmetry"] = {"error": err(e)}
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

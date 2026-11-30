"""Subdivision spike 7 (2026-11-28, NEW scratch part). Spike 6: blend 3.0 = SMOOTH (sphere / torus: every edge and
vertex 3.0, the body inside the cage = Catmull-Clark); a feature's Edges = cage edges + body edges; the BOX
primitive is special (sharp by design, vertices refuse blends). So start organic shapes from the SPHERE primitive:
its cage is a CUBE with everything smooth (Blender's subdivided cube).
 1 AddSphere 600 x 500 x 300 at levels 1 / 2 / 3 (side by side): cage faces, body volume, range vs cage
 2 on the level-2 one: crease the cage edges of the TOP face (blend 0) -> sharper top? (volume / range)
 3 on a fresh level-2 one: inset the top face, then drag it down 200 mm with lift (count 1, bCopy True / False)
   -> new faces (tub cavity)?"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]


def err(e) -> str:
    return repr(e)[:120]


def center(o):
    r = o.GetRange([0.0] * 3, [0.0] * 3)
    return [(a + b) / 2 for a, b in zip(r[0], r[1])]


def st(feat):
    _, c, s = feat.GetSubdivisionBodies()
    rc = c[0].GetRange([0.0] * 3, [0.0] * 3)
    rs = s[0].GetRange([0.0] * 3, [0.0] * 3)
    return {"cage_faces": c[0].Faces(1).Count, "subd_volume_mm3": round(s[0].Volume * 1e9, 1),
            "cage_range_mm": [round(v * 1000, 1) for v in list(rc[0]) + list(rc[1])],
            "subd_range_mm": [round(v * 1000, 1) for v in list(rs[0]) + list(rs[1])]}


def cage_edges_of_face(feat, face):
    """Feature edges lying on the given (feature) face: match by the face's edges' midpoints."""
    fe = feat.Edges(1)
    edges = [fe.Item(i) for i in range(1, fe.Count + 1)]
    face_mids = []
    fed = face.Edges
    for i in range(1, fed.Count + 1):
        face_mids.append(center(fed.Item(i)))
    out = []
    for e in edges:
        m = center(e)
        if any(sum((a - b) ** 2 for a, b in zip(m, fm)) < 1e-10 for fm in face_mids):
            out.append(e)
    return out


def top_face(feat, cage_only=True):
    ff = feat.Faces(1)
    faces = [ff.Item(i) for i in range(1, ff.Count + 1)]
    return max(faces, key=lambda f: (round(center(f)[2], 4), -abs(center(f)[0]) - abs(center(f)[1])))


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "subd_spike7", ".par")))
    subs = doc.Constructions.SubdivisionFeatures
    log: dict = {"doc": doc.FullName}
    feats = {}
    for k, level in enumerate((1, 2, 3)):
        try:
            with quiet_alerts(app):
                feats[level] = subs.AddSphere([0.8 * (k - 1), 0.0, 0.15], X, Y, Z, 0.6, 0.5, 0.3, level)
            log[f"1_sphere_level{level}"] = st(feats[level])
        except Exception as e:  # noqa: BLE001
            log[f"1_sphere_level{level}"] = {"error": err(e)}
    # 2 crease the top face's edges on level 2
    f2 = feats.get(2)
    if f2 is not None:
        try:
            tf = top_face(f2)
            es = cage_edges_of_face(f2, tf)
            v0 = st(f2)["subd_volume_mm3"]
            res = []
            for e in es:
                try:
                    res.append((str(f2.GetBlendValue(e)), "set"))
                    f2.SetBlendValue(e, 0.0)
                except Exception as ex:  # noqa: BLE001
                    res.append(("?", err(ex)[-25:]))
            s = st(f2)
            log["2_crease_top_edges"] = {"edges_found": len(es), "results": res[:8],
                                         "volume_change_mm3": round(s["subd_volume_mm3"] - v0, 1), **s}
        except Exception as e:  # noqa: BLE001
            log["2_crease_top_edges"] = {"error": err(e)}
    # 3 tub: fresh level-2 sphere at y = 0.8, inset top, drag down with lift
    try:
        with quiet_alerts(app):
            tub = subs.AddSphere([0.0, 0.8, 0.15], X, Y, Z, 0.6, 0.5, 0.3, 2)
        cage_cm = tub.Parent
        log["3_start"] = st(tub)
        with quiet_alerts(app):
            tub.SplitFacesWithOffset(1, [top_face(tub)], 25.0)
        log["3_inset"] = st(tub)
        cage_cm.SetSubdivisionLiftSegmentCount(1, 1)
        for copy in (True, False):
            n0 = st(tub)["cage_faces"]
            try:
                with quiet_alerts(app):
                    cage_cm.SyncLinearMove(1, [top_face(tub)], 2, 0, None, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0, None, 0.15,
                                           copy, False)
                s = st(tub)
                log[f"3_drag_down_copy{copy}"] = {"ok": True, "new_cage_faces": s["cage_faces"] - n0, **s}
                if s["cage_faces"] > n0:
                    break
            except Exception as e:  # noqa: BLE001
                log[f"3_drag_down_copy{copy}"] = {"ok": False, "error": err(e)}
    except Exception as e:  # noqa: BLE001
        log["3_tub"] = {"error": err(e)}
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

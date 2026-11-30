"""Subdivision spike 2 (2026-11-28) on the OPEN scratch part from spike 1 (subd_spike1). Spike 1: AddBox works
(synchronous), cage + "subdivision" body both report the box volume, SyncLinearMove E_INVALIDARG (precedence 0,
owner = feat.Parent), SetBlendValue E_FAIL. Here:
 a what owns the feature (Parent, Constructions items) and what are the bodies' face geometries (plane / B-spline)
 b SyncLinearMove with the pattern that works for design bodies (connected 0, precedence 1, start 0,0,0) on each
   candidate owner, moving a cage FACE, then a cage VERTEX, then a cage EDGE
 c SetBlendValue on an edge / a vertex with values 0.5 / 1 / 100
Usage: .venv\\Scripts\\python.exe explore\\subd_spike2.py <scratch doc path>"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

SCRATCH = Path(r"C:\SE_MCP_Scratch")


def err(e) -> str:
    return repr(e)[:150]


def describe(o) -> dict:
    out = {}
    for k in ("Name", "Type", "ModelingModeType", "BodyName", "Count"):
        try:
            out[k] = getattr(o, k)
        except Exception:  # noqa: BLE001
            pass
    out["has_SyncLinearMove"] = hasattr(o, "SyncLinearMove")
    return out


def face_kinds(body, n=6):
    kinds = []
    faces = body.Faces(1)
    for i in range(1, min(n, faces.Count) + 1):
        f = faces.Item(i)
        kinds.append({"geom_type": safe(lambda: f.Geometry.Type), "area_mm2": safe(lambda: round(f.Area * 1e6, 1))})
    return kinds


def center_z(f):
    r = f.GetRange([0.0] * 3, [0.0] * 3)
    return (r[0][2] + r[1][2]) / 2


def run(app, path):
    require_no_teamcenter_mode(app)
    p = Path(path).resolve()
    if SCRATCH not in p.parents:
        raise ValueError("scratch documents only")
    doc = next(d for d in app.Documents if str(d.FullName).lower() == str(p).lower())
    log: dict = {}
    feat = doc.Constructions.SubdivisionFeatures.Item(1)
    log["a_feature"] = describe(feat)
    log["a_parent"] = safe(lambda: describe(feat.Parent))
    cons = doc.Constructions
    log["a_constructions"] = [safe(lambda i=i: describe(cons.Item(i))) for i in range(1, cons.Count + 1)]
    n, cages, smooth = feat.GetSubdivisionBodies()
    log["a_same_body_object"] = cages[0]._oleobj_ == smooth[0]._oleobj_
    log["a_cage_faces"] = face_kinds(cages[0])
    log["a_subd_faces"] = face_kinds(smooth[0])
    owners = {"feat.Parent": safe(lambda: feat.Parent)}
    for i in range(1, cons.Count + 1):
        owners[f"Constructions.Item({i})"] = safe(lambda i=i: cons.Item(i))
    # b drag: face, vertex, edge
    results = {}
    for oname, owner in owners.items():
        if owner is None or not hasattr(owner, "SyncLinearMove"):
            results[oname] = "no SyncLinearMove"
            continue
        for kind in ("face", "vertex", "edge"):
            n, cages, smooth = feat.GetSubdivisionBodies()
            cage = cages[0]
            if kind == "face":
                coll = cage.Faces(1)
            elif kind == "vertex":
                coll = cage.Vertices
            else:
                coll = cage.Edges(1)
            items = [coll.Item(i) for i in range(1, coll.Count + 1)]
            if kind == "vertex":
                top = max(items, key=lambda v: v.GetPointData([0.0] * 3)[2] if True else 0)
            else:
                top = max(items, key=center_z)
            v0 = smooth[0].Volume
            try:
                with quiet_alerts(app):
                    owner.SyncLinearMove(1, [top], 0, 1, None, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, None, 0.03, False, False)
                n, cages, smooth = feat.GetSubdivisionBodies()
                results[f"{oname} {kind}"] = {"ok": True, "volume_change_mm3": round((smooth[0].Volume - v0) * 1e9, 1)}
            except Exception as e:  # noqa: BLE001
                results[f"{oname} {kind}"] = {"ok": False, "error": err(e)}
    log["b_drag"] = results
    # c crease
    n, cages, smooth = feat.GetSubdivisionBodies()
    cr = {}
    for kind, ent in (("edge", cages[0].Edges(1).Item(1)), ("vertex", cages[0].Vertices.Item(1)),
                      ("face", cages[0].Faces(1).Item(1))):
        try:
            cr[f"{kind}_get"] = str(feat.GetBlendValue(ent))
        except Exception as e:  # noqa: BLE001
            cr[f"{kind}_get"] = "ERR " + err(e)
        for v in (0.5, 1.0, 100.0):
            try:
                with quiet_alerts(app):
                    feat.SetBlendValue(ent, v)
                cr[f"{kind}_set_{v}"] = "ok"
                break
            except Exception as e:  # noqa: BLE001
                cr[f"{kind}_set_{v}"] = "ERR " + err(e)
    log["c_crease"] = cr
    n, cages, smooth = feat.GetSubdivisionBodies()
    log["end_volumes_mm3"] = {"cage": round(cages[0].Volume * 1e9, 1), "subd": round(smooth[0].Volume * 1e9, 1)}
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(lambda app: run(app, sys.argv[1]), retry_busy=False).result(), indent=1,
                         default=str))
    finally:
        w.stop()

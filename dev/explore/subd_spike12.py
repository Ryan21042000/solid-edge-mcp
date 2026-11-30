"""Subdivision spike 12 (2026-11-28): EDGE / VERTEX moves on the spike-11 tub (Save As a new scratch file first, so
spike 11 stays). Round the BACK corners in plan: TIP-move the vertical cage edges at the two back corners
diagonally inward (the webinars drag edges a lot). If edges are refused, try their vertices.
Usage: subd_spike12.py <open spike-11 doc full path> [dist_mm=90]"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch, unique_scratch_path  # noqa: E402

TIP = 1
EPS = 1e-6


def err(e) -> str:
    return repr(e)[:160]


def rng(o):
    r = o.GetRange([0.0] * 3, [0.0] * 3)
    return list(r[0]), list(r[1])


def mm(v):
    return [round(x * 1000, 1) for x in v]


def st(feat, k=0):
    _, c, s = feat.GetSubdivisionBodies()
    lo_c, hi_c = rng(c[k])
    lo_s, hi_s = rng(s[k])
    return {"cage_faces": c[k].Faces(1).Count, "subd_volume_mm3": round(s[k].Volume * 1e9, 1),
            "cage_range_mm": mm(lo_c + hi_c), "subd_range_mm": mm(lo_s + hi_s)}


def corner_edges(feat, sx):
    """Feature edges whose both ends sit on the back corner line x = sx*0.36, y >= 0.35 (cage edges only: the
    body's B-spline edges never lie exactly on the cage corner)."""
    fe = feat.Edges(1)
    out = []
    for i in range(1, fe.Count + 1):
        e = fe.Item(i)
        lo, hi = rng(e)
        if abs(lo[0] - sx * 0.36) < EPS and abs(hi[0] - sx * 0.36) < EPS and lo[1] > 0.35 - EPS:
            out.append(e)
    return out


def run(app, doc_path, dist):
    require_no_teamcenter_mode(app)
    doc = next(d for d in (app.Documents.Item(i) for i in range(1, app.Documents.Count + 1))
               if d.FullName.lower() == doc_path.lower())
    require_scratch(app, doc)
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "subd_spike12_tub_round", ".par")))
    feat = doc.Constructions.SubdivisionFeatures.Item(1)
    log: dict = {"doc": doc.FullName, "start": st(feat)}
    for sx in (-1, 1):
        es = corner_edges(feat, sx)
        d = [-sx / math.sqrt(2), -1 / math.sqrt(2), 0.0]
        rec: dict = {"edges_found": len(es), "edge_ranges_mm": [mm(sum(rng(e), [])) for e in es]}
        try:
            with quiet_alerts(app):
                feat.Parent.SyncLinearMove(len(es), es, TIP, 0, None, 0.0, 0.0, 0.0, d[0], d[1], d[2], None, dist,
                                           False, False)
            rec["edge_move"] = "ok"
        except Exception as e:  # noqa: BLE001
            rec["edge_move"] = err(e)
            # vertices of those edges
            vs, seen = [], []
            for ed in es:
                for v in (ed.StartVertex, ed.EndVertex):
                    p = v.GetPointData([0.0] * 3)
                    if not any(sum((a - b) ** 2 for a, b in zip(p, q)) < 1e-12 for q in seen):
                        seen.append(list(p))
                        vs.append(v)
            try:
                with quiet_alerts(app):
                    feat.Parent.SyncLinearMove(len(vs), vs, TIP, 0, None, 0.0, 0.0, 0.0, d[0], d[1], d[2], None,
                                               dist, False, False)
                rec["vertex_move"] = f"ok ({len(vs)} vertices)"
            except Exception as e2:  # noqa: BLE001
                rec["vertex_move"] = err(e2)
        rec.update(st(feat))
        log[f"corner_x{'+' if sx > 0 else '-'}"] = rec
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    path = sys.argv[1]
    dist = float(sys.argv[2]) / 1000 if len(sys.argv) > 2 else 0.09
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(lambda app: run(app, path, dist), retry_busy=False).result(), indent=1,
                         default=str))
    finally:
        w.stop()

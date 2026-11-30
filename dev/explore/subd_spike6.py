"""Subdivision spike 6 (2026-11-28, NEW scratch part). Fact sheet (Siemens 81947-C3): the BOX primitive is SHARP by
design ("box and cylinder shapes allow sharp edges with smooth flowing surfaces"), sphere / torus are smooth;
"Blend - set blend values to EDGES AND VERTICES"; "Move and rotate with LIFT creates new faces".
 A read the blend values of a SPHERE's and a TORUS's edges and vertices (smooth by default) -> which code = smooth
 B box: edges + vertices taken from the FEATURE (feat.Edges / edge.StartVertex / EndVertex - the move only
   accepted feature faces), read their blends; set all VERTICES to the sphere's value, then all EDGES -> shape
Each step: volume / range or the raw error. Leaves the part open for a capture."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402


def err(e) -> str:
    return repr(e)[:110]


def vols(feat):
    _, c, s = feat.GetSubdivisionBodies()
    r = s[0].GetRange([0.0] * 3, [0.0] * 3)
    return {"subd_volume_mm3": round(s[0].Volume * 1e9, 1),
            "range_mm": [round(v * 1000, 1) for v in list(r[0]) + list(r[1])]}


def topo(feat):
    """Edges from the feature and their end vertices (unique by pointer)."""
    fe = feat.Edges(1)
    edges = [fe.Item(i) for i in range(1, fe.Count + 1)]
    verts, seen = [], set()
    for e in edges:
        for v in (safe(lambda: e.StartVertex), safe(lambda: e.EndVertex)):
            if v is None:
                continue
            key = safe(lambda: tuple(round(c, 6) for c in v.GetPointData([0.0] * 3)))
            if key not in seen:
                seen.add(key)
                verts.append(v)
    return edges, verts


def blends(feat, items):
    c = Counter()
    for it in items:
        try:
            c[str(feat.GetBlendValue(it))] += 1
        except Exception as e:  # noqa: BLE001
            c["ERR " + err(e)[-28:]] += 1
    return dict(c)


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "subd_spike6", ".par")))
    subs = doc.Constructions.SubdivisionFeatures
    log: dict = {"doc": doc.FullName}
    X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]
    # A sphere + torus (smooth by default)
    for name, make in (("sphere", lambda: subs.AddSphere([-0.6, 0.0, 0.15], X, Y, Z, 0.3, 0.3, 0.3, 1)),
                       ("torus", lambda: subs.AddTorus([-0.6, 0.6, 0.15], X, Y, Z, 0.0, 0.05, 0.15, 8, 6))):
        try:
            with quiet_alerts(app):
                f = make()
            edges, verts = topo(f)
            log[f"A_{name}"] = {"edges": len(edges), "vertices": len(verts), "edge_blends": blends(f, edges),
                                "vertex_blends": blends(f, verts), **vols(f)}
        except Exception as e:  # noqa: BLE001
            log[f"A_{name}"] = {"error": err(e)}
    # B box with feature topology
    with quiet_alerts(app):
        box = subs.AddBox([0.0, 0.0, 0.1], X, Y, Z, 0.4, 0.3, 0.2, 2, 2, 2)
    edges, verts = topo(box)
    log["B_box_start"] = {"edges": len(edges), "vertices": len(verts), "edge_blends": blends(box, edges),
                          "vertex_blends": blends(box, verts), **vols(box)}
    sm = log.get("A_sphere", {}).get("vertex_blends", {})
    target_v = max(sm, key=sm.get) if sm else "3.0"
    se_ = log.get("A_sphere", {}).get("edge_blends", {})
    target_e = max(se_, key=se_.get) if se_ else "3.0"
    log["B_targets"] = {"vertex": target_v, "edge": target_e}
    for what, coll_fn, target in (("vertices", lambda: topo(box)[1], target_v), ("edges", lambda: topo(box)[0],
                                                                                    target_e)):
        try:
            tv = float(target)
        except ValueError:
            log[f"B_set_{what}"] = f"no numeric target ({target})"
            continue
        n = len(coll_fn())
        fails = []
        for i in range(n):
            try:
                box.SetBlendValue(coll_fn()[i], tv)
            except Exception as e:  # noqa: BLE001
                fails.append(err(e)[-30:])
        log[f"B_set_{what}_{tv}"] = {"n": n, "failed": len(fails), "first_fail": fails[:1], **vols(box)}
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

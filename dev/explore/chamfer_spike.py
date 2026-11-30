"""Chamfer spike on a NEW scratch part (synchronous, multi-body). STOPS at the first server exception (G24 lesson).
Boxes 200 (X) x 150 (Y) x 100 (Z), each its own body, spaced along X. Edges picked geometrically.
 A  equal 5, the 4 top edges, passed one-edge-per-set (n=4, [e1..e4])  -> d^2 (W+D) - 4 d^3/3 = 8583.333
 B  equal 5, the 4 top edges as ONE set (n=1, [[e1..e4]])               -> same if sets work like that
 C  unequal 5 / 10, ONE top front edge (along X), reference face = top  -> d1 d2 / 2 * L = 5000; which side is d1?
 D  setback 5 + angle 30 (radians), same edge, reference face = top     -> d * (5 tan30 or 5 / tan30) / 2 * L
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
W, D, H = 200.0, 150.0, 100.0


def top_edges(m, only_front_x=False):
    """Straight edges lying in the body's top face plane (z = max); optionally only the front one along X."""
    mn, mx, _ = design._box_mm(m)
    out = []
    for e in items(m.Body.Edges(1)):
        rng = safe(lambda: e.GetRange([0.0] * 3, [0.0] * 3))
        if not rng or abs(rng[0][2] * 1000 - mx[2]) > 1e-4 or abs(rng[1][2] * 1000 - mx[2]) > 1e-4:
            continue
        if only_front_x and not (abs(rng[0][1] * 1000 - mn[1]) < 1e-4 and abs(rng[1][1] * 1000 - mn[1]) < 1e-4):
            continue
        out.append(e)
    return out


def top_face(m):
    mn, mx, _ = design._box_mm(m)
    fs = design._faces_at(m, 2, mx[2])
    assert len(fs) == 1, len(fs)
    return fs[0]


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "chamfer_spike", ".par")))
    names = ["A", "B", "C", "D"]
    design.add_panels(doc, [{"name": n, "x": i * 300, "y": 0, "z": 0, "width": W, "depth": D, "height": H}
                            for i, n in enumerate(names)])
    d = 5.0
    log = {"doc": doc.FullName,
           "expected": {"A_B_4edges_equal5": round(d * d * (W + D) - 4 * d ** 3 / 3, 3),
                        "C_unequal_5_10_one_edge": 5 * 10 / 2 * W,
                        "D_if_d2=5tan30": round(5 * 5 * math.tan(math.radians(30)) / 2 * W, 3),
                        "D_if_d2=5/tan30": round(5 * 5 / math.tan(math.radians(30)) / 2 * W, 3)}}

    def attempt(name, fn):
        m = part._model_named(doc, name)
        v0 = design._box_mm(m)[2]
        try:
            with quiet_alerts(app):
                fn(m)
            m = part._model_named(doc, name)
            mn, mx, v1 = design._box_mm(m)
            tf = design._faces_at(m, 2, mx[2])
            tf_rng = [round(v * 1000, 3) for v in list(tf[0].GetRange([0.0] * 3, [0.0] * 3)[0]) +
                      list(tf[0].GetRange([0.0] * 3, [0.0] * 3)[1])] if tf else None
            log[name] = {"ok": True, "removed": round(v0 - v1, 3), "top_face_range_after": tf_rng,
                         "others_changed": [n for n in names if n != name and
                                            abs(design._box_mm(part._model_named(doc, n))[2] - W * D * H) > 0.01
                                            and n > name]}
            return True
        except Exception as e:  # noqa: BLE001
            log[name] = {"ok": False, "error": repr(e)[:250]}
            return "server threw" not in repr(e).lower()

    steps = [
        ("A", lambda m: m.Chamfers.AddEqualSetback(4, top_edges(m), d / 1000)),
        ("B", lambda m: m.Chamfers.AddEqualSetback(1, [top_edges(m)], d / 1000)),
        ("C", lambda m: m.Chamfers.AddUnequalSetback(top_face(m), 1, top_edges(m, True), 0.005, 0.010)),
        ("D", lambda m: m.Chamfers.AddSetbackAngle(top_face(m), 1, top_edges(m, True), 0.005, math.radians(30))),
    ]
    for name, fn in steps:
        part._model_named(doc, name).ActivateBody()
        if attempt(name, fn) is False:
            break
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

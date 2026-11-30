"""Subdivision spike 10 (2026-11-28, NEW scratch part): PROBE the split commands and the lift switch with vertex
dumps (spike 9: SplitFacesWithOffset on a smooth cube's top made 4 quads around a centre pole, not an inset; lift
stayed ON after SetSubdivisionLiftSegmentCount(1, 1) and (1, 0) was refused, so later moves extruded too).
One cube cage (AddSphere level 1, 720 x 700 x 420) per experiment, 1 m apart in X:
 A SplitFacesWithOffset(top, p) p = 20 / 50 / 80   -> top faces' vertices
 B SplitFacesUniform(n, top, start = edge at -Y, end = edge at +Y) n = 2 / 3
 C SplitFacesNonUniform(top, ...) positions as xyz points / as parameters
 D lift switch: Get(0/1/2) on a fresh cage; Set variants; does a plain move add faces after each?"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402

X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]
PLANAR = -1909484335
W, D, H = 0.72, 0.70, 0.42


def err(e) -> str:
    return repr(e)[:140]


def rng(o):
    r = o.GetRange([0.0] * 3, [0.0] * 3)
    return list(r[0]), list(r[1])


def center(o):
    lo, hi = rng(o)
    return [(a + b) / 2 for a, b in zip(lo, hi)]


def size(o):
    lo, hi = rng(o)
    return [b - a for a, b in zip(lo, hi)]


def cage_faces(feat):
    ff = feat.Faces(1)
    return [f for f in (ff.Item(i) for i in range(1, ff.Count + 1)) if f.Geometry.Type == PLANAR]


def verts(face, x0):
    vs = face.Vertices
    out = []
    for i in range(1, vs.Count + 1):
        p = vs.Item(i).GetPointData([0.0] * 3)
        out.append([round((p[0] - x0) * 1000), round(p[1] * 1000), round(p[2] * 1000)])
    return out


def top_dump(feat, x0):
    zt = max(center(f)[2] for f in cage_faces(feat))
    tops = [f for f in cage_faces(feat) if size(f)[2] < 1e-5 and abs(center(f)[2] - zt) < 1e-5]
    return {"n_cage_faces": len(cage_faces(feat)), "n_top": len(tops),
            "top_faces_xy_mm": [[v[:2] for v in verts(f, x0)] for f in tops]}


def top_face(feat):
    return max(cage_faces(feat), key=lambda f: center(f)[2])


def edge_at(face, axis, sign):
    fe = face.Edges
    es = [fe.Item(i) for i in range(1, fe.Count + 1)]
    return max(es, key=lambda e: sign * center(e)[axis])


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "subd_spike10_probe", ".par")))
    subs = doc.Constructions.SubdivisionFeatures
    log: dict = {"doc": doc.FullName}
    slot = [0]

    def cube():
        x0 = 1.0 * slot[0]
        slot[0] += 1
        with quiet_alerts(app):
            f = subs.AddSphere([x0, 0.0, H / 2], X, Y, Z, W, D, H, 1)
        return f, x0

    for p in (20.0, 50.0, 80.0):
        f, x0 = cube()
        try:
            with quiet_alerts(app):
                f.SplitFacesWithOffset(1, [top_face(f)], p)
            log[f"A_offset_{int(p)}"] = top_dump(f, x0)
        except Exception as e:  # noqa: BLE001
            log[f"A_offset_{int(p)}"] = {"error": err(e)}
    for n in (2, 3):
        f, x0 = cube()
        try:
            t = top_face(f)
            with quiet_alerts(app):
                f.SplitFacesUniform(n, 1, [t], [edge_at(t, 1, -1)], [edge_at(t, 1, +1)])
            log[f"B_uniform_{n}"] = top_dump(f, x0)
        except Exception as e:  # noqa: BLE001
            log[f"B_uniform_{n}"] = {"error": err(e)}
    # C non-uniform: 2 splits at x = -0.21 / +0.21 (150 mm from the +-0.36 sides)
    variants = {
        "xyz_points": lambda x0, ea, eb: ([x0 - 0.21, -0.35, H, x0 + 0.21, -0.35, H],
                                          [x0 - 0.21, 0.35, H, x0 + 0.21, 0.35, H]),
        "params": lambda x0, ea, eb: ([0.2083, 0.7917], [0.2083, 0.7917]),
    }
    for name, mk in variants.items():
        f, x0 = cube()
        try:
            t = top_face(f)
            ea, eb = edge_at(t, 1, -1), edge_at(t, 1, +1)
            pa, pb = mk(x0, ea, eb)
            with quiet_alerts(app):
                f.SplitFacesNonUniform(1, [t], [ea], [eb], 2, pa, pb)
            log[f"C_nonuniform_{name}"] = top_dump(f, x0)
        except Exception as e:  # noqa: BLE001
            log[f"C_nonuniform_{name}"] = {"error": err(e)}
    # D lift switch
    f, x0 = cube()
    cm = f.Parent
    d: dict = {}
    for t in (0, 1, 2, 3):
        try:
            d[f"get{t}_fresh"] = cm.GetSubdivisionLiftSegmentCount(t)
        except Exception as e:  # noqa: BLE001
            d[f"get{t}_fresh"] = err(e)[-30:]

    def probe_move(tag):
        n0 = len(cage_faces(f))
        try:
            side = max(cage_faces(f), key=lambda q: center(q)[0])
            with quiet_alerts(app):
                cm.SyncLinearMove(1, [side], 2, 0, None, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, None, 0.02, False, False)
            d[tag] = f"+{len(cage_faces(f)) - n0} faces"
        except Exception as e:  # noqa: BLE001
            d[tag] = err(e)[-40:]

    probe_move("move_fresh")
    for args in [(1, 1), (1, 0), (0, 0), (0, 1), (2, 0), (1, -1)]:
        try:
            cm.SetSubdivisionLiftSegmentCount(*args)
            d[f"set{args}"] = "ok " + str([cm.GetSubdivisionLiftSegmentCount(t) for t in (0, 1, 2)])
        except Exception as e:  # noqa: BLE001
            d[f"set{args}"] = err(e)[-30:]
        probe_move(f"move_after_set{args}")
    log["D_lift"] = d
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

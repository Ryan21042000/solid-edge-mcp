"""Subdivision spike 11 (2026-11-28, NEW scratch part): TUB CHAIR SHELL v2 with quad topology.
Spike 10: MoveConnectedFaceType 0 = ExtendTrim, 1 = TIP (plain move), 2 = LIFT (extrude; I used 2 everywhere ->
every move extruded); SplitFacesNonUniform(xyz points on the start / end edges) cuts exactly; a cut on ONE face
leaves n-gons on its neighbours -> cut whole LOOPS (chain of faces, each with the edge it enters and leaves by).
 1 cube cage (AddSphere level 1) 720 W x 700 D x 420 H, floor z = 0
 2 loops: x = +-210 (arm band 150), y = +-200 (back band / front rail 150), z = 40 (floor support loop)
 3 LIFT the U (back row 3 cells + both arm columns 2 cells each) +330 in ONE move
 4 TIP moves: back rim faces +Y 60 (tilt), front arm cells down 80 (arms slope to the front)"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402

X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]
PLANAR = -1909484335
EPS = 1e-6
TIP, LIFT = 1, 2
W, D, H = 0.72, 0.70, 0.42
ARM, BACK = 0.15, 0.15
RIM = 0.33


def err(e) -> str:
    return repr(e)[:160]


def rng(o):
    r = o.GetRange([0.0] * 3, [0.0] * 3)
    return list(r[0]), list(r[1])


def center(o):
    lo, hi = rng(o)
    return [(a + b) / 2 for a, b in zip(lo, hi)]


def same(a, b, tol=1e-7):
    return sum((p - q) ** 2 for p, q in zip(a, b)) < tol


def mm(v):
    return [round(x * 1000, 1) for x in v]


def cage_faces(feat):
    ff = feat.Faces(1)
    return [f for f in (ff.Item(i) for i in range(1, ff.Count + 1)) if f.Geometry.Type == PLANAR]


def st(feat, k=0):
    _, c, s = feat.GetSubdivisionBodies()
    lo_c, hi_c = rng(c[k])
    lo_s, hi_s = rng(s[k])
    return {"cage_faces": c[k].Faces(1).Count, "subd_volume_mm3": round(s[k].Volume * 1e9, 1),
            "cage_range_mm": mm(lo_c + hi_c), "subd_range_mm": mm(lo_s + hi_s)}


def crossed_edges(face, axis, c):
    fe = face.Edges
    out = []
    for i in range(1, fe.Count + 1):
        e = fe.Item(i)
        lo, hi = rng(e)
        if lo[axis] < c - EPS and hi[axis] > c + EPS:
            out.append(e)
    return out


def loop_cut(feat, axis, cuts):
    """Split every cage face crossed by the planes axis = c (c in cuts) as ONE chain (SplitFacesNonUniform)."""
    faces = []
    for f in cage_faces(feat):
        lo, hi = rng(f)
        if all(lo[axis] < c - EPS and hi[axis] > c + EPS for c in cuts):
            faces.append(f)
    info = {f"crossed_faces": len(faces)}
    if not faces:
        return info
    data = [(f, crossed_edges(f, axis, cuts[0])) for f in faces]
    if any(len(es) != 2 for _, es in data):
        info["error"] = "a face is not crossed by exactly 2 edges"
        return info
    chain = [(data[0][0], data[0][1][0], data[0][1][1])]
    used = {0}
    while True:
        end_c = center(chain[-1][2])
        nxt = None
        for j, (f, es) in enumerate(data):
            if j in used:
                continue
            for k in (0, 1):
                if same(center(es[k]), end_c):
                    nxt = (j, f, es[k], es[1 - k])
                    break
            if nxt:
                break
        if nxt is None:
            break
        used.add(nxt[0])
        chain.append(nxt[1:])
    info["chain_len"] = len(chain)

    def pts(edge):
        out = []
        for c in cuts:
            p = center(edge)
            p[axis] = c
            out.extend(p)
        return out

    f_list = [c[0] for c in chain]
    s_list = [c[1] for c in chain]
    e_list = [c[2] for c in chain]
    with quiet_alerts(feat.Application):
        feat.SplitFacesNonUniform(len(chain), f_list, s_list, e_list, len(cuts), pts(s_list[0]), pts(e_list[0]))
    info.update(st(feat))
    return info


def top_cells(feat):
    zt = max(center(f)[2] for f in cage_faces(feat))
    cells = {}
    for f in cage_faces(feat):
        lo, hi = rng(f)
        if hi[2] - lo[2] < EPS and abs(lo[2] - zt) < EPS:
            cx, cy = center(f)[:2]
            col = -1 if cx < -W / 2 + ARM + EPS else (1 if cx > W / 2 - ARM - EPS else 0)
            row = -1 if cy < -D / 2 + BACK + EPS else (1 if cy > D / 2 - BACK - EPS else 0)
            cells[(col, row)] = f
    return zt, cells


def move(feat, faces, d, dist, kind):
    with quiet_alerts(feat.Application):
        feat.Parent.SyncLinearMove(len(faces), faces, kind, 0, None, 0.0, 0.0, 0.0, d[0], d[1], d[2], None, dist,
                                   False, False)


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "subd_spike11_tub", ".par")))
    log: dict = {"doc": doc.FullName}
    with quiet_alerts(app):
        feat = doc.Constructions.SubdivisionFeatures.AddSphere([0.0, 0.0, H / 2], X, Y, Z, W, D, H, 1)
    log["1_cube"] = st(feat)
    for name, axis, cuts in (("2a_loops_x", 0, [-W / 2 + ARM, W / 2 - ARM]),
                             ("2b_loops_y", 1, [-D / 2 + BACK, D / 2 - BACK]),
                             ("2c_floor_loop", 2, [0.04])):
        try:
            log[name] = loop_cut(feat, axis, cuts)
        except Exception as e:  # noqa: BLE001
            log[name] = {"error": err(e)}
    try:
        zt, cells = top_cells(feat)
        log["3_top_cells"] = sorted(str(k) for k in cells)
        u = [cells[k] for k in cells if k[1] == 1 or k[0] != 0]
        n0 = st(feat)["cage_faces"]
        move(feat, u, Z, RIM, LIFT)
        s = st(feat)
        log["3_lift_U"] = {"faces_lifted": len(u), "new_cage_faces": s["cage_faces"] - n0, **s}
    except Exception as e:  # noqa: BLE001
        log["3_lift_U"] = {"error": err(e)}
    try:
        zt, cells = top_cells(feat)
        back = [cells[k] for k in cells if k[1] == 1]
        n0 = st(feat)["cage_faces"]
        move(feat, back, Y, 0.06, TIP)
        log["4a_back_tilt"] = {"faces": len(back), "new_cage_faces": st(feat)["cage_faces"] - n0, **st(feat)}
    except Exception as e:  # noqa: BLE001
        log["4a_back_tilt"] = {"error": err(e)}
    try:
        zt, cells = top_cells(feat)
        fronts = [cells[k] for k in cells if k[1] == -1 and k[0] != 0]
        n0 = st(feat)["cage_faces"]
        move(feat, fronts, [0.0, 0.0, -1.0], 0.08, TIP)
        log["4b_arm_fronts_down"] = {"faces": len(fronts), "new_cage_faces": st(feat)["cage_faces"] - n0,
                                     **st(feat)}
    except Exception as e:  # noqa: BLE001
        log["4b_arm_fronts_down"] = {"error": err(e)}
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

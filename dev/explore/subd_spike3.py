"""Subdivision spike 3 (2026-11-28) on the OPEN subd_spike1 part. Spike 2: cage edges have blend 1.0 (= SHARP);
SetBlendValue(edge, 0.5) rounds (volume down); the subdivision body is B-spline; SyncLinearMove E_INVALIDARG on
every owner / element. Here:
 a every cage edge blend -> 0.0 (fully smooth) -> volume / range of the subdivision body
 b ConstructionModel(cage).CageScale(top faces, 1.5 x 1.5 x 1) -> volume change
 c CageOffset(one side face, 30 mm, type 0/1/2, 1 segment)
 d SyncLinearMove sweep: elements from the FEATURE (feat.Faces) vs the cage body; connected 0-3 x precedence 0-2
Usage: .venv\\Scripts\\python.exe explore\\subd_spike3.py <scratch doc path>"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode  # noqa: E402

SCRATCH = Path(r"C:\SE_MCP_Scratch")


def err(e) -> str:
    return repr(e)[:140]


def rng(o):
    r = o.GetRange([0.0] * 3, [0.0] * 3)
    return [round(v * 1000, 1) for v in list(r[0]) + list(r[1])]


def center(f):
    r = f.GetRange([0.0] * 3, [0.0] * 3)
    return [(a + b) / 2 for a, b in zip(r[0], r[1])]


def run(app, path):
    require_no_teamcenter_mode(app)
    p = Path(path).resolve()
    if SCRATCH not in p.parents:
        raise ValueError("scratch documents only")
    doc = next(d for d in app.Documents if str(d.FullName).lower() == str(p).lower())
    feat = doc.Constructions.SubdivisionFeatures.Item(1)
    cage_cm = feat.Parent
    log: dict = {}

    def bodies():
        _, c, s = feat.GetSubdivisionBodies()
        return c[0], s[0]

    def vol():
        return round(bodies()[1].Volume * 1e9, 1)

    # a all edges smooth
    cage, sub = bodies()
    edges = cage.Edges(1)
    bad = 0
    for i in range(1, edges.Count + 1):
        try:
            feat.SetBlendValue(edges.Item(i), 0.0)
        except Exception:  # noqa: BLE001
            bad += 1
    cage, sub = bodies()
    log["a_all_smooth"] = {"edges": edges.Count, "failed": bad, "volume_mm3": vol(), "range_mm": rng(sub),
                           "faces": sub.Faces(1).Count}
    # b CageScale top faces
    v0 = vol()
    try:
        faces = [cage.Faces(1).Item(i) for i in range(1, cage.Faces(1).Count + 1)]
        top = [f for f in faces if center(f)[2] > 0.199]
        c = center(top[0]) if len(top) == 1 else [0.0, 0.0, 0.2]
        with quiet_alerts(app):
            cage_cm.CageScale(len(top), top, c[0], c[1], c[2], 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0,
                              1.5, 1.5, 1.0)
        log["b_cage_scale"] = {"ok": True, "faces": len(top), "volume_change_mm3": round(vol() - v0, 1),
                               "range_mm": rng(bodies()[1])}
    except Exception as e:  # noqa: BLE001
        log["b_cage_scale"] = {"ok": False, "error": err(e)}
    # c CageOffset a side face (+X side)
    for t in (0, 1, 2):
        cage, sub = bodies()
        faces = [cage.Faces(1).Item(i) for i in range(1, cage.Faces(1).Count + 1)]
        side = max(faces, key=lambda f: center(f)[0])
        v0 = vol()
        try:
            with quiet_alerts(app):
                cage_cm.CageOffset(1, [side], 0.03, t, 1)
            log[f"c_cage_offset_type{t}"] = {"ok": True, "volume_change_mm3": round(vol() - v0, 1),
                                             "cage_faces": bodies()[0].Faces(1).Count, "range_mm": rng(bodies()[1])}
            break
        except Exception as e:  # noqa: BLE001
            log[f"c_cage_offset_type{t}"] = {"ok": False, "error": err(e)}
    # d SyncLinearMove sweep
    sweep = {}
    sources = {"feature_faces": lambda: feat.Faces(1), "cage_faces": lambda: bodies()[0].Faces(1)}
    done = False
    for sname, src in sources.items():
        try:
            coll = src()
            items = [coll.Item(i) for i in range(1, coll.Count + 1)]
        except Exception as e:  # noqa: BLE001
            sweep[sname] = "ERR " + err(e)
            continue
        top = max(items, key=lambda f: center(f)[2])
        for owner_name, owner in (("cage_cm", cage_cm), ("subd_cm", doc.Constructions.Item(2))):
            for conn in (0, 1, 2, 3):
                for prec in (0, 1, 2):
                    v0 = vol()
                    try:
                        with quiet_alerts(app):
                            owner.SyncLinearMove(1, [top], conn, prec, None, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, None, 0.03,
                                                 False, False)
                        sweep[f"{sname}/{owner_name}/c{conn}/p{prec}"] = {"ok": True,
                                                                          "volume_change_mm3": round(vol() - v0, 1)}
                        done = True
                        break
                    except Exception as e:  # noqa: BLE001
                        sweep.setdefault("errors", {})
                        sweep["errors"].setdefault(err(e)[-40:], 0)
                        sweep["errors"][err(e)[-40:]] += 1
                if done:
                    break
            if done:
                break
        if done:
            break
    log["d_sync_move"] = sweep
    with quiet_alerts(app):
        doc.Save()
    log["end"] = {"volume_mm3": vol(), "range_mm": rng(bodies()[1])}
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(lambda app: run(app, sys.argv[1]), retry_busy=False).result(), indent=1,
                         default=str))
    finally:
        w.stop()

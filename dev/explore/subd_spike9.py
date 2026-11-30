"""Subdivision spike 9 (2026-11-28, NEW scratch part): first real piece with the webinar logic - a TUB CHAIR
SHELL from ONE smooth cube cage (AddSphere level 1), Blender-style:
 0 probe: what SplitFacesWithOffset's percent means (inner face size) on a throwaway cube, then delete it
 1 cube cage 720 W x 700 D x 420 H (seat height), floor at z = 0
 2 inset the top face -> seat face + 4 ring faces (ring ~ arm thickness)
 3 LIFT the back + left + right ring faces together +330 mm (rim 750) -> arms + back (region extrude?)
 4 plain move: seat face down 60 mm (well), back top face +80 mm rearward (tilt)
 5 bottom inset (support loop near the floor edge -> flatter bottom)
Usage: subd_spike9.py            -> new scratch part, prints a JSON log"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402

X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]
PLANAR = -1909484335
W, D, H = 0.72, 0.70, 0.42          # cage size (m)
RING_TARGET = 0.15                  # wanted ring width at the top (m) ~ arm thickness in the cage
LIFT = 0.33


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


def horizontal_at(feat, z, tol=1e-5):
    return [f for f in cage_faces(feat) if size(f)[2] < tol and abs(center(f)[2] - z) < tol]


def top_z(feat):
    return max(center(f)[2] for f in cage_faces(feat))


def move(cage_cm, faces, d, dist):
    cage_cm.SyncLinearMove(len(faces), faces, 2, 0, None, 0.0, 0.0, 0.0, d[0], d[1], d[2], None, dist, False, False)


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "subd_spike9_tub", ".par")))
    subs = doc.Constructions.SubdivisionFeatures
    log: dict = {"doc": doc.FullName}

    # 0 probe the inset percent on a throwaway cube far away
    pct = 60.0
    try:
        with quiet_alerts(app):
            probe = subs.AddSphere([3.0, 0.0, H / 2], X, Y, Z, W, D, H, 1)
        top = horizontal_at(probe, top_z(probe))[0]
        with quiet_alerts(app):
            probe.SplitFacesWithOffset(1, [top], pct)
        tops = horizontal_at(probe, top_z(probe))
        inner = min(tops, key=lambda f: abs(center(f)[0] - 3.0) + abs(center(f)[1]))
        isz = size(inner)
        ratio = isz[0] / W                                  # inner width / outer width
        log["0_probe"] = {"top_faces_after": len(tops), "inner_size_mm": mm(isz[:2]), "inner_ratio": round(ratio, 3)}
        # inner = ratio(pct) * outer; pick pct for the target ring, assuming linear in pct through 0 or 100
        want = (W - 2 * RING_TARGET) / W
        pct_if_inner_eq_pct = want * 100.0
        pct_if_inner_eq_100_minus = 100.0 - want * 100.0
        pct = pct_if_inner_eq_pct if abs(ratio - pct / 100) < abs(ratio - (1 - pct / 100)) else pct_if_inner_eq_100_minus
        log["0_probe"]["pct_chosen"] = round(pct, 1)
        try:
            probe.Delete()
            log["0_probe"]["deleted"] = True
        except Exception as e:  # noqa: BLE001
            log["0_probe"]["deleted"] = err(e)
    except Exception as e:  # noqa: BLE001
        log["0_probe"] = {"error": err(e)}

    # 1 cube cage
    with quiet_alerts(app):
        feat = subs.AddSphere([0.0, 0.0, H / 2], X, Y, Z, W, D, H, 1)
    cage_cm = feat.Parent
    log["1_cube"] = st(feat)

    # 2 inset the top
    try:
        top = horizontal_at(feat, top_z(feat))[0]
        with quiet_alerts(app):
            feat.SplitFacesWithOffset(1, [top], pct)
        tops = horizontal_at(feat, top_z(feat))
        inner = min(tops, key=lambda f: abs(center(f)[0]) + abs(center(f)[1]))
        log["2_inset_top"] = {"top_faces": len(tops), "seat_face_mm": mm(size(inner)[:2]), **st(feat)}
    except Exception as e:  # noqa: BLE001
        log["2_inset_top"] = {"error": err(e)}

    # 3 lift back + arms as one move
    try:
        z0 = top_z(feat)
        tops = horizontal_at(feat, z0)
        inner = min(tops, key=lambda f: abs(center(f)[0]) + abs(center(f)[1]))
        ring = [f for f in tops if f is not inner and center(f) != center(inner)]
        back = max(ring, key=lambda f: center(f)[1])
        left = min(ring, key=lambda f: center(f)[0])
        right = max(ring, key=lambda f: center(f)[0])
        n0 = st(feat)["cage_faces"]
        cage_cm.SetSubdivisionLiftSegmentCount(1, 1)
        log["3_lift_count"] = cage_cm.GetSubdivisionLiftSegmentCount(1)
        with quiet_alerts(app):
            move(cage_cm, [back, left, right], Z, LIFT)
        s = st(feat)
        log["3_lift_back_arms"] = {"ok": True, "new_cage_faces": s["cage_faces"] - n0, **s}
    except Exception as e:  # noqa: BLE001
        log["3_lift_back_arms"] = {"ok": False, "error": err(e)}
    finally:
        try:
            cage_cm.SetSubdivisionLiftSegmentCount(1, 0)
        except Exception as e:  # noqa: BLE001
            log["3_lift_reset"] = err(e)

    # 4 seat well + back tilt (plain moves)
    try:
        seat = min(horizontal_at(feat, H), key=lambda f: abs(center(f)[0]) + abs(center(f)[1]))
        with quiet_alerts(app):
            move(cage_cm, [seat], [0.0, 0.0, -1.0], 0.06)
        log["4a_seat_down"] = {"ok": True, **st(feat)}
    except Exception as e:  # noqa: BLE001
        log["4a_seat_down"] = {"ok": False, "error": err(e)}
    try:
        rim = horizontal_at(feat, top_z(feat))
        back_top = max(rim, key=lambda f: center(f)[1])
        with quiet_alerts(app):
            move(cage_cm, [back_top], Y, 0.08)
        log["4b_back_tilt"] = {"ok": True, "rim_faces": len(rim), **st(feat)}
    except Exception as e:  # noqa: BLE001
        log["4b_back_tilt"] = {"ok": False, "error": err(e)}

    # 5 bottom support loop
    try:
        bottom = [f for f in cage_faces(feat) if size(f)[2] < 1e-5 and abs(center(f)[2]) < 1e-5]
        with quiet_alerts(app):
            feat.SplitFacesWithOffset(1, [bottom[0]], 85.0 if pct > 50 else 15.0)
        log["5_bottom_loop"] = {"ok": True, **st(feat)}
    except Exception as e:  # noqa: BLE001
        log["5_bottom_loop"] = {"ok": False, "error": err(e)}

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

"""Spike 9: why is a section made of 4 OPEN B-splines rejected (Profile.End status -103, spike 8)?
One MODEL shell section (y = 0) on the part in argv[1], profile-only variants (no loft):
 a  4 open splines, keypoint relations end->start (igBsplineCurveEnd 1 / Start 0)  [spike 8]
 b  4 open splines, NO relations
 c  4 polylines (lines) through the same runs, keypoint relations  [control: lines work in sketch_from_points]
 d  4 open splines, relations with the keypoint index of the LAST fit point (n-1) instead of 1
 e  splines via AddByPointsWithCloseOption(.., False) (open variant of the call that works for closed curves)
Reports Profile.End status per variant and each spline's keypoint count / end points."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

DATA = Path(__file__).resolve().parent / "step_sections" / "smooth_sections.json"


def runs_of(pts):
    n = len(pts)
    half = n // 2
    tip_r = max(range(1, half), key=lambda i: pts[i][1])
    tip_l = max(range(half + 1, n), key=lambda i: pts[i][1])
    idx = [0, tip_r, half, tip_l, n]
    return [[pts[i % n] for i in range(a, b + 1)] for a, b in zip(idx, idx[1:])]


def run(app, path):
    doc = next(d for d in (app.Documents.Item(i) for i in range(1, app.Documents.Count + 1))
               if safe(lambda: d.FullName, "").lower() == path.lower())
    s = next(x for x in json.loads(DATA.read_text())["shell"] if abs(x["c"]) < 1e-9)
    runs = runs_of(s["points_mm"])
    log = {"run_lengths": [len(r) for r in runs]}

    def make(variant):
        rp, _ = part.resolve_plane(doc, "front", s["offset_mm"])
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        objs, info = [], []
        for r in runs:
            arr = [v / 1000 for p in r for v in p]
            if variant == "c":
                for p, q in zip(r, r[1:]):
                    objs.append(("line", prof.Lines2d.AddBy2Points(p[0] / 1000, p[1] / 1000, q[0] / 1000, q[1] / 1000)))
                continue
            if variant == "e":
                c = prof.BSplineCurves2d.AddByPointsWithCloseOption(4, len(r), arr, False)
            else:
                c = prof.BSplineCurves2d.AddByPoints(4, len(r), arr)
            objs.append(("spline", c, len(r)))
            info.append({"keypoints": safe(lambda: c.KeyPointCount, None),
                         "start": safe(lambda: [round(v * 1000, 2) for v in c.GetKeyPoint(0)[:2]], None),
                         "end": safe(lambda: [round(v * 1000, 2) for v in c.GetKeyPoint(1)[:2]], None)})
        rel = prof.Relations2d
        if variant in ("a", "c", "e", "d"):
            for i, o in enumerate(objs):
                nxt = objs[(i + 1) % len(objs)]
                end_idx = 1 if variant != "d" or o[0] != "spline" else o[2] - 1
                try:
                    rel.AddKeypoint(o[1], end_idx, nxt[1], 0)
                except Exception as e:  # noqa: BLE001
                    info.append({"relation_error": repr(e)[:120]})
                    break
        st = prof.End(1)
        safe(lambda: setattr(prof, "Visible", False))
        return {"end_status": st, "curves": info}

    for v in ("a", "b", "c", "d", "e"):
        try:
            log[v] = make(v)
        except Exception as e:  # noqa: BLE001
            log[v] = {"error": repr(e)[:200]}
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(lambda app: run(app, sys.argv[1]), retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

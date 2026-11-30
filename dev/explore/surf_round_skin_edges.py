"""Round the boundary edges of a body's largest face (the BlueSurf seating face after the split) - the edges where
the skin leaves the blank. All at once, then edge by edge as a fallback (reports which fail). NEVER Recompute.
Run: .venv\\Scripts\\python.exe explore\\surf_round_skin_edges.py --doc <scratch .par> --body SHELL --r 15.24"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import surf_lib  # noqa: E402
from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

ARGS = sys.argv[1:]
arg = lambda k: ARGS[ARGS.index(k) + 1]  # noqa: E731


def run(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == arg("--doc").lower())
    require_scratch(app, doc, action="modify", tool="surf_round_skin_edges")
    r = float(arg("--r")) / 1000
    m = part._model_named(doc, arg("--body"))
    fs = m.Body.Faces(1)
    faces = [fs.Item(i) for i in range(1, fs.Count + 1)]
    areas = [safe(lambda f=f: f.Area) or 0 for f in faces]
    top = faces[max(range(len(faces)), key=lambda i: areas[i])]
    es = top.Edges
    edges = [es.Item(i) for i in range(1, es.Count + 1)]

    def info(e):
        rng = safe(lambda: e.GetRange([0.0] * 3, [0.0] * 3))
        return [[round(v * 1000, 0) for v in rng[0]], [round(v * 1000, 0) for v in rng[1]]] if rng else None
    log: dict = {"faces": len(faces), "top_area_mm2": round(max(areas) * 1e6), "edges": [info(e) for e in edges],
                 "before": surf_lib.bodies(doc)}
    try:
        with quiet_alerts(app):
            m.Rounds.Add(len(edges), edges, [r] * len(edges))
        log["all_at_once"] = "ok"
    except Exception as e:  # noqa: BLE001
        log["all_at_once"] = repr(e)[:120]
        res = []
        for i in range(len(edges)):
            try:
                fs2 = part._model_named(doc, arg("--body")).Body.Faces(1)
                f2 = [fs2.Item(k) for k in range(1, fs2.Count + 1)]
                top2 = max(f2, key=lambda f: safe(lambda: f.Area) or 0)
                e2 = top2.Edges.Item(1)
                with quiet_alerts(app):
                    part._model_named(doc, arg("--body")).Rounds.Add(1, [e2], [r])
                res.append("ok")
            except Exception as e3:  # noqa: BLE001
                res.append(repr(e3)[:60])
                break
        log["one_by_one"] = res
    with quiet_alerts(app):
        doc.Save()
    log["after"] = surf_lib.bodies(doc)
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

"""Edges of a body for rounding (scratch part). NEVER Recompute.
  --dump  --doc P --body SHELL --out f.json : faces (index, area, 3x3 sample points mm) + edges (index, face
          indices, 5 sample points mm, length) -> JSON (classify them elsewhere)
  --round --doc P --body SHELL --edges "3,7,9" --r 12.7 [--fallback "8,5"] : Rounds.Add on those edges (indices of
          the dump, body unchanged since), all at once, then smaller radii, then edge by edge."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

ARGS = sys.argv[1:]
arg = lambda k, d=None: ARGS[ARGS.index(k) + 1] if k in ARGS else d  # noqa: E731


def out_arr(res):
    return res[-1] if isinstance(res, tuple) and res and isinstance(res[0], (tuple, list)) else res


def face_samples(f):
    rng = f.GetParamRange([0.0] * 2, [0.0] * 2)
    pts = []
    for a in (0.2, 0.5, 0.8):
        for b in (0.2, 0.5, 0.8):
            uv = [rng[0][0] + a * (rng[1][0] - rng[0][0]), rng[0][1] + b * (rng[1][1] - rng[0][1])]
            p = safe(lambda: out_arr(f.GetPointAtParam(1, uv, [0.0] * 3)))
            if p:
                pts.append([round(v * 1000, 2) for v in p])
    return pts


def edge_samples(e):
    r = safe(lambda: e.GetParamExtents(0.0, 0.0))
    pts = []
    if r:
        t0, t1 = r[0], r[1]
        for k in range(5):
            t = t0 + (t1 - t0) * (0.1 + 0.2 * k)
            p = safe(lambda: out_arr(e.GetPointAtParam(1, [t], [0.0] * 3)))
            if p:
                pts.append([round(v * 1000, 2) for v in p])
    return pts


def faces_edges(body):
    fs = body.Faces(1)
    faces = [fs.Item(i) for i in range(1, fs.Count + 1)]
    es = body.Edges(1)
    edges = [es.Item(i) for i in range(1, es.Count + 1)]
    return faces, edges


def run(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == arg("--doc").lower())
    m = part._model_named(doc, arg("--body"))
    faces, edges = faces_edges(m.Body)
    if "--dump" in ARGS:
        fid = {}
        fl = []
        for i, f in enumerate(faces):
            fid[safe(lambda: f.Tag) or id(f)] = i
            fl.append({"i": i, "area_mm2": round((safe(lambda: f.Area) or 0) * 1e6), "pts": face_samples(f)})
        el = []
        for j, e in enumerate(edges):
            ef = safe(lambda: e.Faces)
            idx = []
            if ef is not None:
                for k in range(1, ef.Count + 1):
                    g = ef.Item(k)
                    idx.append(fid.get(safe(lambda: g.Tag), -1))
            el.append({"j": j, "faces": idx, "len_mm": round((safe(lambda: e.Length) or 0) * 1000, 1),
                       "pts": edge_samples(e)})
        Path(arg("--out")).write_text(json.dumps({"faces": fl, "edges": el}))
        return {"faces": len(fl), "edges": len(el), "out": arg("--out")}
    require_scratch(app, doc, action="modify", tool="v15_edges")
    if arg("--near"):   # pick edges by a point near them (inches "x,y,z;x,y,z") - indices change after each round
        _, edges0 = faces_edges(m.Body)
        sel = []
        for q in arg("--near").split(";"):
            pq = [float(c) * 25.4 for c in q.split(",")]
            best = min(range(len(edges0)), key=lambda j: min(
                (sum((a - b) ** 2 for a, b in zip(p, pq)) for p in edge_samples(edges0[j])), default=1e18))
            sel.append(best)
    else:
        sel = [int(s) for s in arg("--edges").split(",") if s]
    r0 = [float(s) for s in arg("--r").split(",")]
    r0 = r0 * len(sel) if len(r0) == 1 else r0                  # one radius per edge, or one for all
    scales = [1.0] + [float(s) for s in (arg("--fallback") or "").split(",") if s]   # fallback = scale factors
    log = {"edges": sel}
    for sc in scales:
        rr = [r * sc for r in r0]
        try:
            faces, edges = faces_edges(part._model_named(doc, arg("--body")).Body)
            es = [edges[j] for j in sel]
            with quiet_alerts(app):
                part._model_named(doc, arg("--body")).Rounds.Add(len(es), es, [r / 1000 for r in rr])
            log[f"radii_mm {rr}"] = "ok"
            break
        except Exception as e:  # noqa: BLE001
            log[f"radii_mm {rr}"] = repr(e)[:80]
    log["volume_mm3"] = round(part._model_named(doc, arg("--body")).Body.Volume * 1e9)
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

"""Read-only probe of surf_net_spike S3: are GetParamAtPoint / GetNormal read correctly? For the base patch and each
wall variant: params of points on the join, point re-evaluated at those params, GetNormal, and a finite-difference
normal (cross of the param derivatives). Also the wall's slope just off the join (point 3 mm inside the wall).
Run: .venv\\Scripts\\python.exe explore\\surf_net_probe.py <doc> [patch names...]"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

DOC = sys.argv[1]
NAMES = sys.argv[2:] or ["Surface Patch_1", "Surface Patch_3", "Surface Patch_4", "Surface Patch_5"]
D = 150.0


def run(app):
    doc = next(d for d in app.Documents if d.FullName.lower() == DOC.lower())
    sbb = doc.Constructions.SurfaceByBoundaries
    feats = {safe(lambda: sbb.Item(i).Name): sbb.Item(i) for i in range(1, sbb.Count + 1)}
    out = {"features": list(feats)}

    def pt(face, prm):
        r = face.GetPointAtParam(1, list(prm), [0.0] * 3)
        r = r[-1] if isinstance(r, tuple) else r
        return [v * 1000 for v in r]

    def info(face, p_mm):
        lo0, hi0 = face.GetParamRange([0.0] * 2, [0.0] * 2)
        best = None
        for gi in range(5):           # GetParamAtPoint converges to a WRONG local point from a bad guess: try a grid
            for gj in range(5):
                g = [lo0[0] + (hi0[0] - lo0[0]) * gi / 4, lo0[1] + (hi0[1] - lo0[1]) * gj / 4]
                r = face.GetParamAtPoint(1, [c / 1000 for c in p_mm], g, [0.0], [0.0, 0.0], [0])
                d = math.dist(pt(face, list(r[3])), p_mm)
                if best is None or d < best[0]:
                    best = (d, r)
        r = best[1]
        prm = list(r[3])
        back = pt(face, prm)
        n = face.GetNormal(1, prm, [0.0] * 3)
        n = list(n[-1] if isinstance(n, tuple) else n)
        lo, hi = face.GetParamRange([0.0] * 2, [0.0] * 2)
        hu, hv = (hi[0] - lo[0]) * 1e-4, (hi[1] - lo[1]) * 1e-4
        u = min(max(prm[0], lo[0] + hu), hi[0] - hu)
        v = min(max(prm[1], lo[1] + hv), hi[1] - hv)
        su = [a - b for a, b in zip(pt(face, (u + hu, v)), pt(face, (u - hu, v)))]
        sv = [a - b for a, b in zip(pt(face, (u, v + hv)), pt(face, (u, v - hv)))]
        c = [su[1] * sv[2] - su[2] * sv[1], su[2] * sv[0] - su[0] * sv[2], su[0] * sv[1] - su[1] * sv[0]]
        L = math.sqrt(sum(x * x for x in c)) or 1
        return {"raw": [list(x) if isinstance(x, tuple) else x for x in r], "params": prm,
                "back_mm": [round(x, 3) for x in back], "getnormal": [round(x, 4) for x in n],
                "fd_normal": [round(x / L, 4) for x in c], "param_range": [list(lo), list(hi)]}

    for nm in NAMES:
        f = feats.get(nm)
        if f is None:
            out[nm] = "missing"
            continue
        fs = f.Faces(1)
        out[nm] = {"faces": fs.Count}
        for k, q in (("mid", (0.0, D, 30.0)), ("quarter", (100.0, D, 30 * math.sin(math.pi * 0.75)))):
            cands = [c for c in (safe(lambda: info(fs.Item(i), q)) for i in range(1, fs.Count + 1)) if c]
            # multi-face fills: the face holding q
            best = min(cands, key=lambda c: math.dist(c["back_mm"], q))
            best.pop("raw")
            out[nm][k] = best
    base = out.get(NAMES[0])
    if isinstance(base, dict):
        for nm in NAMES[1:]:
            if isinstance(out.get(nm), dict):
                for k in ("mid", "quarter"):
                    a, b = base[k]["getnormal"], out[nm][k]["getnormal"]
                    ang = math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))))
                    out[nm][k]["angle_to_base_deg"] = round(min(ang, 180 - ang), 2)
                    out[nm][k]["miss_mm"] = round(math.dist(out[nm][k]["back_mm"], base[k]["back_mm"]), 3)
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run).result(), indent=1, default=str))
    finally:
        w.stop()

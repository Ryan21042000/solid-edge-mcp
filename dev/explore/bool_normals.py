"""Read-only on bool_spike.par (--doc): normals of the two arc construction surfaces used by the surface
Subtracts (C1 dir [1] kept the BOTTOM, C2 dir [2] kept the TOP) -> which side each direction removes."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

ARGS = sys.argv[1:]
arg = lambda k: ARGS[ARGS.index(k) + 1]  # noqa: E731


def run(app):
    doc = next(d for d in app.Documents if d.FullName.lower() == arg("--doc").lower())
    out = []
    cons = doc.Constructions
    for i in range(1, cons.Count + 1):
        c = cons.Item(i)
        b = safe(lambda: c.Body)
        if b is None:
            continue
        fs = safe(lambda: b.Faces(1))
        if not fs or fs.Count == 0:
            continue
        f = fs.Item(1)
        rng = f.GetParamRange([0.0] * 2, [0.0] * 2)
        mid = [(rng[0][0] + rng[1][0]) / 2, (rng[0][1] + rng[1][1]) / 2]
        pt = f.GetPointAtParam(1, mid, [0.0] * 3)
        pt = pt[-1] if isinstance(pt[0], (tuple, list)) else pt
        nm = f.GetNormal(1, mid, [0.0] * 3)
        nm = nm[-1] if isinstance(nm[0], (tuple, list)) else nm
        out.append({"i": i, "name": safe(lambda: c.Name), "point_mm": [round(v * 1000, 1) for v in pt],
                    "normal": [round(v, 3) for v in nm]})
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run).result(), indent=1, default=str))
    finally:
        w.stop()

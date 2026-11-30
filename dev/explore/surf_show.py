"""Scratch-only: show just the named construction features (SurfaceByBoundaries / BlueSurfs / KeyPointCurves ...),
hide the other surface features, so a capture shows the ones being studied. Also reports each shown face's
vertices (mm). Run: .venv\\Scripts\\python.exe explore\\surf_show.py <doc> "Surface Patch_1" "Surface Patch_4" """
from __future__ import annotations

import json
import sys
from pathlib import Path

from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import require_scratch  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

DOC, SHOW = sys.argv[1], set(sys.argv[2:])
COLLS = ("SurfaceByBoundaries", "BlueSurfs", "ExtrudedSurfaces", "StitchSurfaces", "CrossCurves", "KeyPointCurves")


def run(app):
    doc = next(d for d in app.Documents if d.FullName.lower() == DOC.lower())
    require_scratch(app, doc, action="modify", tool="surf_show")
    out = {}
    for cname in COLLS:
        col = safe(lambda: getattr(doc.Constructions, cname))
        if col is None:
            continue
        for i in range(1, col.Count + 1):
            f = col.Item(i)
            nm = safe(lambda: f.Name)
            vis = nm in SHOW
            safe(lambda: setattr(f, "Visible", vis))
            if vis:
                fs = f.Faces(1)
                verts = []
                for k in range(1, fs.Count + 1):
                    vs = fs.Item(k).Vertices
                    for j in range(1, vs.Count + 1):
                        p = vs.Item(j).GetPointData([0.0] * 3)
                        p = p[-1] if isinstance(p, tuple) and isinstance(p[0], (tuple, list)) else p
                        verts.append([round(v * 1000, 1) for v in p])
                out[nm] = {"faces": fs.Count, "edges": f.Edges(1).Count, "vertices_mm": verts}
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

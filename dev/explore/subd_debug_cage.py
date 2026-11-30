"""Read-only: dump the cage faces (corner points, mm) of each subdivision feature in an open part."""
import sys

from solid_edge_mcp.core.com_worker import ComWorker
from solid_edge_mcp.se import subdivision as sd

DOC = sys.argv[1]
ONLY = int(sys.argv[2]) if len(sys.argv) > 2 else None


def job(app):
    doc = next(app.Documents.Item(i) for i in range(1, app.Documents.Count + 1)
               if app.Documents.Item(i).Name == DOC or app.Documents.Item(i).FullName == DOC)
    out = []
    for k, f in enumerate(sd.features(doc), 1):
        if ONLY and k != ONLY:
            continue
        faces = sd.cage_faces(f)
        out.append(f"{f.Name}: {len(faces)} cage faces, Faces(1).Count={f.Faces(1).Count}, Edges(1)={f.Edges(1).Count}")
        for fc in faces[:60]:
            pts = sd.face_points(fc)
            uniq = sorted({tuple(round(x * 1000, 1) for x in p) for p in pts})
            out.append(f"   {len(pts)} pts {uniq}")
    return "\n".join(out)


w = ComWorker()
w.start()
try:
    print(w.submit(job).result())
finally:
    w.stop()

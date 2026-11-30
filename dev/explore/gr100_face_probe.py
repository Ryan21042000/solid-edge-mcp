"""Read-only: list the faces of one body of an open part whose range is flat in x, y or z (mm) - to see where cuts
landed. Usage: .venv\\Scripts\\python.exe explore\\gr100_face_probe.py <doc path> <body name>"""
import json
import sys
from pathlib import Path

from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402


def job(app, path, name):
    doc = next(app.Documents.Item(i) for i in range(1, app.Documents.Count + 1)
               if app.Documents.Item(i).FullName.lower() == path.lower())
    out = []
    for i in range(1, doc.Models.Count + 1):
        m = doc.Models.Item(i)
        try:
            b = m.Body
            if m.BodyName != name:
                continue
        except Exception:  # noqa: BLE001
            continue
        fs = b.Faces(1)
        for k in range(1, fs.Count + 1):
            f = fs.Item(k)
            lo, hi = f.GetRange([0.0] * 3, [0.0] * 3)[:2]
            lo = [round(v * 1000, 1) for v in lo]
            hi = [round(v * 1000, 1) for v in hi]
            flat = [ax for ax in range(3) if abs(hi[ax] - lo[ax]) < 0.05]
            out.append({"face": k, "flat": "xyz"[flat[0]] if flat else "-", "lo": lo, "hi": hi,
                        "area_mm2": round(f.Area * 1e6, 0)})
    return out


w = ComWorker()
w.start()
try:
    res = w.submit(lambda app: job(app, sys.argv[1], sys.argv[2])).result()
    for r in res:
        print(r)
finally:
    w.stop()

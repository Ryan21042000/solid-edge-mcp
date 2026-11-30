"""Spike 3: why did the BACK / SHELL spline lofts make no body (spike 2: no exception, no body)?
Adds to the spike-2 part (SAME scratch file, path in argv[1]). Variants per body (each in its own new body):
  v1 every=1 (all 64 points, tight spline), all sections
  v2 every=2, without the thin end sections (back: z 17.25; shell: y -13.9 and 13.9)
  v3 every=1, without the thin end sections
Reports which variants create a body (checks the body exists; the loft does not always raise)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

DATA = Path(__file__).resolve().parent / "step_sections" / "sections_sketch.json"
VT = pythoncom


def spline_profile(doc, plane, offset_mm, pts_mm, every):
    rp, _ = part.resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    sel = [tuple(p) for p in pts_mm[::every]]
    arr = [v / 1000 for p in sel for v in p]
    prof.BSplineCurves2d.AddByPointsWithCloseOption(4, len(sel), arr, True)
    st = prof.End(1)
    return prof, (sel[0][0] / 1000, sel[0][1] / 1000), st


def try_loft(app, doc, name, plane, secs, every):
    doc.Models.AddBody(1, name)
    profs, origins, bad = [], [], []
    for off, pts in secs:
        p, o, st = spline_profile(doc, plane, off, pts, every)
        if st != 0:
            bad.append(off)
        profs.append(p)
        origins.append(o)
    n = len(profs)
    err = None
    try:
        with quiet_alerts(app):
            doc.Models.AddLoftedProtrusion(
                n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p in profs]),
                VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for o in origins]),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
    except Exception as e:  # noqa: BLE001
        err = repr(e)[:200]
    for p in profs:
        safe(lambda: setattr(p, "Visible", False))
    names = {safe(lambda: m.BodyName): m for m in part._design_models(doc)}
    m = names.get(name)
    return {"sections": n, "bad_profiles": bad, "error": err, "body": bool(m),
            "volume_mm3": round(m.Body.Volume * 1e9, 1) if m else None,
            "faces": safe(lambda: m.Body.Faces(1).Count, -1) if m else None}


def run(app, path):
    doc = next(d for d in (app.Documents.Item(i) for i in range(1, app.Documents.Count + 1))
               if safe(lambda: d.FullName, "").lower() == path.lower())
    data = json.loads(DATA.read_text())
    back = [(s["offset_mm"], s["points_mm"]) for s in data["back"]["sections"]]
    shell = [(s["offset_mm"], s["points_mm"]) for s in data["shell"]["sections"]]
    log = {}
    for body, plane, secs, trimmed in (("BACK", "top", back, back[1:]), ("SHELL", "front", shell, shell[1:-1])):
        for tag, ss, every in (("v1", secs, 1), ("v2", trimmed, 2), ("v3", trimmed, 1)):
            name = f"{body}_{tag}"
            log[name] = try_loft(app, doc, name, plane, ss, every)
            if log[name]["body"]:
                break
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

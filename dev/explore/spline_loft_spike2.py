"""Smooth MODEL upholstery, round thick fronts - spike 2 on a NEW scratch part (offline only).
Spike 1 (spline_loft_spike.py): closed B-spline sections -> smooth solid loft (3 faces); Round on the loft end cap
FAILS (E_FAIL); lofted SURFACE = ordered (mode 2) and bounded caps on its edges FAIL -> not used.
Here:
 SEAT_SMOOTH  spline loft; the front 2" is replaced by a BULLNOSE: the STEP section at y = -12 (4.67" thick) is
              carried forward and shrunk elliptically (height * sqrt(1-(d/R)^2), width - R(1-sqrt(1-(d/R)^2)))
              over R = 2" -> rounded, thick front ending at y = -14 (the STEP front).
 BACK_SMOOTH  spline loft through the 16 STEP sections.
 SHELL_SMOOTH spline loft through the 23 STEP sections (unchanged shape: shows what splines do to the thin lip).
Writes ONLY a new .par under C:\\SE_MCP_Scratch. Prints volumes / faces / boxes."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
DATA = Path(__file__).resolve().parent / "step_sections" / "sections_sketch.json"
VT = pythoncom
IN = 25.4


def spline_profile(doc, plane, offset_mm, pts_mm, every=2):
    rp, _ = part.resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    sel = [tuple(p) for p in pts_mm[::every]]
    arr = [v / 1000 for p in sel for v in p]
    prof.BSplineCurves2d.AddByPointsWithCloseOption(4, len(sel), arr, True)
    st = prof.End(1)
    if st != 0:
        raise RuntimeError(f"spline profile at offset {offset_mm}: End status {st}")
    return prof, (sel[0][0] / 1000, sel[0][1] / 1000)


def loft_body(app, doc, name, plane, secs):
    """secs: [(offset_mm, points_mm)] in loft order."""
    doc.Models.AddBody(1, name)
    profs, origins = [], []
    for off, pts in secs:
        p, o = spline_profile(doc, plane, off, pts)
        profs.append(p)
        origins.append(o)
    n = len(profs)
    with quiet_alerts(app):
        doc.Models.AddLoftedProtrusion(
            n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p in profs]), VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for o in origins]),
            VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
    for p in profs:
        safe(lambda: setattr(p, "Visible", False))
    m = part._model_named(doc, name)
    return {"ok": True, "sections": n, "volume_mm3": round(m.Body.Volume * 1e9, 1),
            "faces": safe(lambda: m.Body.Faces(1).Count, -1), "box": part._body_info(m)}


def bullnose(base_pts, n_front_y_in, base_y_in, R_in, fractions):
    """Sections in front of base_y (toward -Y), shrunk elliptically; returns [(y_in, pts)] from the FRONT backwards."""
    xs = [p[0] for p in base_pts]
    zs = [p[1] for p in base_pts]
    zc = (min(zs) + max(zs)) / 2
    w = max(abs(x) for x in xs)
    out = []
    for f in sorted(fractions, reverse=True):  # front-most (largest d) first
        d = f * R_in
        k = math.sqrt(max(0.0, 1 - (d / R_in) ** 2))
        dx = R_in * IN * (1 - k)
        sx = max(0.05, (w - dx) / w)
        pts = [[round(x * sx, 2), round(zc + (z - zc) * k, 2)] for x, z in base_pts]
        out.append((base_y_in - d, pts))
    return out


def run(app):
    require_no_teamcenter_mode(app)
    data = json.loads(DATA.read_text())
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "smooth_chair_spike", ".par")))
    log: dict = {"doc": doc.FullName}

    # SEAT: bullnose front from the y = -12 section, R = 2"
    seat = data["seat"]["sections"]
    base = next(s for s in seat if abs(s["c"] + 12.0) < 1e-6)
    rest = [s for s in seat if s["c"] >= -12.0 - 1e-6]
    nose = bullnose(base["points_mm"], -14.0, -12.0, 2.0, [0.2, 0.4, 0.6, 0.75, 0.87, 0.95, 0.99])
    secs = [(-y * IN, pts) for y, pts in nose] + [(s["offset_mm"], s["points_mm"]) for s in rest]
    log["nose_sections_y_in"] = [round(y, 3) for y, _ in nose]
    for name, plane, ss in (("SEAT_SMOOTH", "front", secs),
                            ("BACK_SMOOTH", "top", [(s["offset_mm"], s["points_mm"]) for s in data["back"]["sections"]]),
                            ("SHELL_SMOOTH", "front", [(s["offset_mm"], s["points_mm"])
                                                       for s in data["shell"]["sections"]])):
        try:
            log[name] = loft_body(app, doc, name, plane, ss)
        except Exception as e:  # noqa: BLE001
            log[name] = {"ok": False, "error": repr(e)[:300]}
            if "server threw" in repr(e).lower():
                break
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

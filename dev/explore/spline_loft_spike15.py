"""Spike 15 (2026-11-28, NEW scratch part): make the joints between the 2 spline pieces of a split section SMOOTH.
v7 showed a crease line where the pieces meet (seat front, shell lip centre). Relations2d candidates:
  AddTangent(c1, c2)                         tangent (G1)
  AddEqualDirection(c1, i1, c2, i2)          G1 at the shared keypoints
  AddTangentEqualCurvature(c1, i1, c2, i2)   G2 at the shared keypoints
For each: build 2 shell sections (y -12 and -11, deep U) with that relation at both joints, check Profile.End,
loft them into a new body, report volume + face count (joint faces still exist, but should be smooth)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

SP = Path(__file__).resolve().parent / "step_sections"
VT = pythoncom


def section(doc, s, mode, x_shift=0.0):
    rp, _ = part.resolve_plane(doc, s["plane"], s["offset_mm"])
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    pts = [[p[0] + x_shift, p[1]] for p in s["points_mm"]]
    n, half = len(pts), len(pts) // 2
    cs = []
    for a, b in ((0, half), (half, n)):
        run = [pts[i % n] for i in range(a, b + 1)]
        cs.append((prof.BSplineCurves2d.AddByPoints(4, len(run), [v / 1000 for p in run for v in p]), len(run)))
    rel = prof.Relations2d
    errs = []
    for i, (c, k) in enumerate(cs):
        nxt = cs[(i + 1) % 2][0]
        rel.AddKeypoint(c, k - 1, nxt, 0)
        try:
            if mode == "tangent":
                rel.AddTangent(c, nxt)
            elif mode == "equal_direction":
                rel.AddEqualDirection(c, k - 1, nxt, 0)
            elif mode == "g2":
                rel.AddTangentEqualCurvature(c, k - 1, nxt, 0)
        except Exception as e:  # noqa: BLE001
            errs.append(repr(e)[:100])
    st = prof.End(1)
    safe(lambda: setattr(rp, "Visible", False))
    return prof, ((pts[0][0]) / 1000, pts[0][1] / 1000), st, errs


def run(app):
    require_no_teamcenter_mode(app)
    v4 = json.loads((SP / "front_v4.json").read_text())["shell_v4"]
    pair = [s for s in v4 if s["c"] in (-12.0, -11.0)]
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "tangent_joint_test", ".par")))
    log: dict = {"doc": doc.FullName}
    for k, mode in enumerate(("none", "tangent", "equal_direction", "g2")):
        name = f"T_{mode}"
        doc.Models.AddBody(1, name)
        pl = [section(doc, s, mode, x_shift=900.0 * k) for s in pair]
        entry = {"profile_end": [st for _, _, st, _ in pl], "relation_errors": [e for _, _, _, e in pl]}
        if all(st == 0 for _, _, st, _ in pl):
            try:
                with quiet_alerts(app):
                    doc.Models.AddLoftedProtrusion(
                        2, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p, _, _, _ in pl]),
                        VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * 2),
                        VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for _, o, _, _ in pl]),
                        VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
            except Exception as e:  # noqa: BLE001
                entry["loft_error"] = repr(e)[:120]
            m = {safe(lambda: x.BodyName): x for x in part._design_models(doc)}.get(name)
            if m:
                entry["volume_mm3"] = round(m.Body.Volume * 1e9, 1)
                entry["faces"] = safe(lambda: m.Body.Faces(1).Count)
        for p, _, _, _ in pl:
            safe(lambda: setattr(p, "Visible", False))
        log[mode] = entry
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

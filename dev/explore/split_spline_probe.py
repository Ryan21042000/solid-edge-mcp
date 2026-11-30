"""Probe (2026-11-28, NEW scratch part, closed afterwards): why the 2nd split of a split closed spline fails.
Closed spline (circle-ish, 40 points) -> SplitAtPoints(p0, p20) -> try on each piece: GetClosestPoint variants,
SplitAtPoint(p10) / SplitAtPoint(p30), report every raw error."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", r"C:\Solid Edge 2026\Template\Company\CompanyPart.par")
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "split_probe", ".par")))
    log: dict = {}
    try:
        rp, _ = part.resolve_plane(doc, "top", 0.0)
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        pts = [(0.1 * math.cos(2 * math.pi * k / 40), 0.06 * math.sin(2 * math.pi * k / 40)) for k in range(40)]
        cs = prof.BSplineCurves2d
        c = cs.AddByPointsWithCloseOption(4, 40, [v for p in pts for v in p], True)
        c.SplitAtPoints(pts[0][0], pts[0][1], pts[20][0], pts[20][1])
        log["after_first"] = cs.Count
        for k in range(1, cs.Count + 1):
            pc = cs.Item(k)
            e = {}
            for label, fn in (("closest_plain", lambda: pc.GetClosestPoint(pts[10][0], pts[10][1])),
                              ("range", lambda: pc.Range()),
                              ("param_range", lambda: pc.GetParameterRange())):
                try:
                    e[label] = str(fn())[:120]
                except Exception as ex:  # noqa: BLE001
                    e[label] = "ERR " + repr(ex)[:120]
            log[f"piece{k}"] = e
        for target in (10, 30):
            for k in range(1, cs.Count + 1):
                try:
                    r = cs.Item(k).SplitAtPoint(pts[target][0], pts[target][1])
                    log[f"split_p{target}_on_piece{k}"] = f"ok {str(r)[:60]} -> count {cs.Count}"
                    break
                except Exception as ex:  # noqa: BLE001
                    log[f"split_p{target}_on_piece{k}"] = "ERR " + repr(ex)[:120]
        log["final_count"] = cs.Count
        log["end"] = prof.End(1)
    finally:
        se_doc.close_document(doc, False)
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

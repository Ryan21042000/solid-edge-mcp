"""Thread command spike (Model.Threads) on a NEW scratch part, every step logged, STOPS at a server exception.
Plain D4.917 hole (M6 internal minor) through an 18 mm panel, then the Thread on its wall, tried as:
 K1 Threads.Add(data, 1, VT_ARRAY|VT_DISPATCH [wall], VT_ARRAY|VT_DISPATCH [top face])
 K2 same with the hole's TOP circular EDGE as the cylinder end
 K3 Threads.AddEx(data, 1, [wall], [top edge], False)  (cosmetic, not physical)
Volume must not change (cosmetic thread). Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
T = 18.0
VT = pythoncom
STATUS = {1216476310: "OK", 1216476311: "FAILED", 1216476312: "WARNED"}


def arr(objs):
    return VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [o._oleobj_ for o in objs])


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "tapped_spike4", ".par")))
    design.add_panels(doc, [{"name": "PANEL", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400, "height": T}])
    hdc = doc.HoleDataCollection
    log = {"doc": doc.FullName, "steps": []}

    def note(s):
        log["steps"].append(s)

    xs = (-200.0, 0.0, 200.0)
    for x in xs:   # three plain minor-diameter holes, one per attempt
        design.add_holes(doc, "PANEL", "top", 4.917, [[x, 200]], through=True)
    note("3 plain D4.917 holes made")
    m = part._model_named(doc, "PANEL")

    def wall_and_ends(x):
        wall = topface = topedge = None
        for fc in design._faces(m):
            mn, mx = fc.GetRange([0.0] * 3, [0.0] * 3)
            ext = [(b - a) * 1000 for a, b in zip(mn, mx)]
            cx = (mn[0] + mx[0]) * 500
            if abs(ext[0] - 4.917) < 0.01 and abs(ext[2] - T) < 0.01 and abs(cx - x) < 0.01:
                wall = fc
            if abs(ext[2]) < 1e-6 and abs(mn[2] * 1000 - T) < 1e-4:
                topface = fc
        if wall is not None:
            for e in items(wall.Edges):   # Face.Edges is a plain collection (Edges(1) = its first item)
                r = e.GetRange([0.0] * 3, [0.0] * 3)
                if abs(r[0][2] * 1000 - T) < 1e-4 and abs(r[1][2] * 1000 - T) < 1e-4:
                    topedge = e
        return wall, topface, topedge

    attempts = [
        ("K1_typed_wall_topface", lambda d, w, f, e: m.Threads.Add(d, 1, arr([w]), arr([f]))),
        ("K2_typed_wall_topedge", lambda d, w, f, e: m.Threads.Add(d, 1, arr([w]), arr([e]))),
        ("K3_AddEx_wall_topedge", lambda d, w, f, e: m.Threads.AddEx(d, 1, arr([w]), arr([e]), False)),
    ]
    for (label, fn), x in zip(attempts, xs):
        rec = {}
        try:
            w, f, e = wall_and_ends(x)
            rec["found"] = {"wall": w is not None, "topface": f is not None, "topedge": e is not None}
            d = hdc.Add(33, 0.006, ThreadMinorDiameter=0.004917, ThreadExternalDiameter=0.006,
                        ThreadDescription="M6", IgnoreSavedDefaultValues=True)
            v0 = design._box_mm(m)[2]
            names0 = {safe(lambda: ft.Name) for ft in items(doc.DesignEdgebarFeatures)}
            with quiet_alerts(app):
                th = fn(d, w, f, e)
            v1 = design._box_mm(part._model_named(doc, "PANEL"))[2]
            new = [safe(lambda: ft.Name) for ft in items(doc.DesignEdgebarFeatures) if safe(lambda: ft.Name) not in names0]
            st = safe(lambda: th.Status)
            rec.update({"ok": True, "volume_change": round(v1 - v0, 4), "new_features": new,
                        "status": STATUS.get(st[0] if isinstance(st, tuple) else st, st),
                        "thread_desc": safe(lambda: th.HoleData.ThreadDescription)})
            log[label] = rec
            break   # first working variant is enough
        except Exception as ex:  # noqa: BLE001
            rec.update({"ok": False, "error": repr(ex)[:250]})
            log[label] = rec
            if "server threw" in repr(ex).lower():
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

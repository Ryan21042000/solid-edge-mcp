"""Thin wall spike 3: Model.Thinwalls.Add with the body ACTIVATED first (spike 2: that made it work), fresh body per
case, open faces passed as a plain list vs VT_ARRAY|VT_DISPATCH. NEW scratch part.
 P_LIST / P_VARIANT: solid D4" x 20" cylinder, 1/4" inside, BOTH ends open -> tube 965277.748 mm3
 BOX: 400 x 300 x 150, 12 mm inside, TOP open -> 3678912 mm3.   OTHER: must stay unchanged.
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
IN = 25.4
igInside = 4


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "thinwall_spike3", ".par")))
    log = {"doc": doc.FullName}
    for i, name in enumerate(("P_LIST", "P_VARIANT")):
        part.add_body(doc, name)
        p = part.sketch_circle(doc, "top", i * 200, 0, 4 * IN)
        part.extrude(doc, p["profile_id"], 20 * IN, "normal", "add")
    design.add_panels(doc, [
        {"name": "BOX", "x": 400, "y": -150, "z": 0, "width": 400, "depth": 300, "height": 150},
        {"name": "OTHER", "x": 800, "y": -150, "z": 0, "width": 100, "depth": 100, "height": 100},
    ])

    def case(name, open_sides, thick_mm, as_variant):
        m = part._model_named(doc, name)
        mn, mx, _ = design._box_mm(m)
        faces = []
        for axis, which in open_sides:
            faces += design._faces_at(m, axis, mx[axis] if which == "max" else mn[axis])
        arg = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [f._oleobj_ for f in faces]) if as_variant else faces
        before = {n: v[2] for n, v in design._all_boxes(doc).items()}
        m.ActivateBody()
        try:
            with quiet_alerts(app):
                tw = m.Thinwalls.Add(igInside, thick_mm / 1000, arg)
            after = design._all_boxes(doc)
            log[name] = {"ok": True, "open_faces": len(faces), "status": repr(safe(lambda: tw.Status))[:40],
                         "vol": round(after[name][2], 3),
                         "box": [round(v, 3) for v in after[name][0] + after[name][1]],
                         "others_changed": [n for n in before if n != name and abs(after[n][2] - before[n]) > .01]}
        except Exception as e:  # noqa: BLE001
            log[name] = {"ok": False, "error": repr(e)[:250]}

    case("P_LIST", [(2, "min"), (2, "max")], 0.25 * IN, False)
    case("P_VARIANT", [(2, "min"), (2, "max")], 0.25 * IN, True)
    case("BOX", [(2, "max")], 12, False)
    log["expected"] = {"tube": 965277.748, "open_box": 400 * 300 * 150 - 376 * 276 * 138}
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

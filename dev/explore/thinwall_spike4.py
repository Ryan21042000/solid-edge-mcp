"""Thin wall spike 4: how must OpenFaces be passed? Fresh 400 x 300 x 150 box per variant, body ACTIVATED first
(user 2026-11-24: Thin Wall only works on the active body), 12 mm inside, top face open -> expect 3678912 mm3.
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
VT = pythoncom
EXPECTED = 400 * 300 * 150 - 376 * 276 * 138


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "thinwall_spike4", ".par")))
    log = {"doc": doc.FullName, "expected": EXPECTED}

    def raw(m, open_arg_vt, open_arg):
        ole = m.Thinwalls._oleobj_
        dispid = ole.GetIDsOfNames("Add")
        return ole.InvokeTypes(dispid, 0, VT.DISPATCH_METHOD, (VT.VT_DISPATCH, 0),
                               ((VT.VT_I4, 1), (VT.VT_R8, 1), (open_arg_vt, 1)), 4, 0.012, open_arg)

    variants = {
        "single_face": lambda m, fs: m.Thinwalls.Add(4, 0.012, fs[0]),
        "array+0+empty": lambda m, fs: m.Thinwalls.Add(
            4, 0.012, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [f._oleobj_ for f in fs]), 0,
            VARIANT(VT.VT_ARRAY | VT.VT_R8, []), VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [])),
        "array+1+thick": lambda m, fs: m.Thinwalls.Add(
            4, 0.012, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [f._oleobj_ for f in fs]), 0,
            VARIANT(VT.VT_ARRAY | VT.VT_R8, [0.012]), VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [fs[0]._oleobj_])),
        "raw_VARIANT_array": lambda m, fs: raw(m, VT.VT_VARIANT,
                                              VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [f._oleobj_ for f in fs])),
        "raw_byref_array": lambda m, fs: raw(m, VT.VT_VARIANT | VT.VT_BYREF,
                                            VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [f._oleobj_ for f in fs])),
        "raw_single_dispatch": lambda m, fs: raw(m, VT.VT_DISPATCH, fs[0]._oleobj_),
    }
    for i, (label, fn) in enumerate(variants.items()):
        name = f"BOX_{i}"
        design.add_panels(doc, [{"name": name, "x": i * 500, "y": 0, "z": 0, "width": 400, "depth": 300,
                                 "height": 150}])
        m = part._model_named(doc, name)
        mn, mx, _ = design._box_mm(m)
        faces = design._faces_at(m, 2, mx[2])
        before = {n: v[2] for n, v in design._all_boxes(doc).items()}
        m.ActivateBody()
        try:
            with quiet_alerts(app):
                tw = fn(m, faces)
            after = design._all_boxes(doc)
            vol = round(after[name][2], 3)
            log[label] = {"ok": True, "vol": vol, "match": abs(vol - EXPECTED) < 1,
                          "status": repr(safe(lambda: tw.Status))[:30] if tw is not None else None,
                          "others_changed": [n for n in before if n != name and abs(after[n][2] - before[n]) > .01]}
        except Exception as e:  # noqa: BLE001
            log[label] = {"ok": False, "error": repr(e)[:200]}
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

"""Break-pattern spike (G38): NEW scratch part, box SLAT 1 -> pattern_body (3 copies) -> try PartDocument.Break
variants until the pattern feature is gone and a copy can be deleted alone. NEVER Recompute.
Run: .venv\\Scripts\\python.exe explore\\break_spike.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pythoncom
from win32com.client import VARIANT

from solid_edge_mcp.se import design  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
LCID = 0


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    safe(lambda: doc.SuspendLiveRules(True))
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "break_spike", ".par")))
    out = {"doc": doc.FullName}
    design.add_panels(doc, [{"name": "SLAT 1", "x": 0, "y": 0, "z": 0, "width": 50, "depth": 200, "height": 20},
                            {"name": "BASE", "x": 0, "y": 300, "z": 0, "width": 50, "depth": 50, "height": 50}])
    out["pattern"] = design.pattern_body(doc, "SLAT 1", "x", 3, 100)["check"]

    def feature_names():
        return [safe(lambda: f.EdgebarName) or safe(lambda: f.Name) for f in doc.DesignEdgebarFeatures]

    def pattern_objs():
        res = []
        for i in range(1, doc.Models.Count + 1):
            pats = safe(lambda: doc.Models.Item(i).Patterns)
            for j in range(1, (safe(lambda: pats.Count, 0) or 0) + 1):
                res.append(pats.Item(j))
        return res

    out["features_before"] = feature_names()
    pats = pattern_objs()
    out["pattern_objs"] = [safe(lambda: p.Name) for p in pats]
    edgebar = [f for f in doc.DesignEdgebarFeatures if "attern" in (safe(lambda: f.EdgebarName) or "")]

    variants = {
        "wrapper_patternobj": lambda: doc.Break(1, [pats[0]]),
        "raw_patternobj": lambda: doc._oleobj_.InvokeTypes(24757, LCID, 1, (24, 0), ((3, 1), (24585, 3)), 1,
                                                          [pats[0]._oleobj_]),
        "variant_byref": lambda: doc._oleobj_.InvokeTypes(
            24757, LCID, 1, (24, 0), ((3, 1), (12, 1)), 1,
            VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH | pythoncom.VT_BYREF, [pats[0]._oleobj_])),
        "variant_array": lambda: doc._oleobj_.InvokeTypes(
            24757, LCID, 1, (24, 0), ((3, 1), (12, 1)), 1,
            VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [pats[0]._oleobj_])),
        "wrapper_edgebar": lambda: doc.Break(1, [edgebar[0]]),
        "wrapper_patternobj_faces": lambda: doc.Break(1, [pats[0].Faces(1)]),
    }
    out["tries"] = {}
    for name, fn in variants.items():
        if not pats and "patternobj" in name:
            continue
        try:
            with quiet_alerts(app):
                r = fn()
            fn_now = feature_names()
            out["tries"][name] = {"ok": True, "result": repr(r)[:120], "features": fn_now}
            if not any("Pattern" in (n or "") for n in fn_now):
                out["worked_with"] = name
                break
        except Exception as e:  # noqa: BLE001
            out["tries"][name] = {"error": repr(e)[:160]}
    out["features_after"] = feature_names()
    try:
        out["delete_copy_dry"] = design.delete_body(doc, "SLAT 1 3", dry_run=True)
    except Exception as e:  # noqa: BLE001
        out["delete_copy_dry"] = repr(e)[:200]
    with quiet_alerts(app):
        doc.Save()
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()

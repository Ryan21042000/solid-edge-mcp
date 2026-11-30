"""HoleData-only probe for tapped holes (NO geometry is created): which way of filling a HoleData gives a proper
M6 / 1/4-20 thread? Each attempt reads the fields back. NEW scratch part (HoleData objects live in its
HoleDataCollection). Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
FIELDS = ("HoleType", "HoleDiameter", "ThreadMinorDiameter", "ThreadNominalDiameter", "ThreadExternalDiameter",
          "ThreadDescription", "ThreadDepthMethod", "ThreadDepth", "ThreadDiameterOption", "ThreadTapDrillDiameter",
          "Standard", "SubType", "Size", "Units")


def fields(d):
    return {k: safe(lambda: getattr(d, k)) for k in FIELDS}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "tapped_data_probe", ".par")))
    hdc = doc.HoleDataCollection
    log = {}

    def attempt(label, fn):
        try:
            d = fn()
            log[label] = fields(d)
        except Exception as e:  # noqa: BLE001
            log[label] = {"error": repr(e)[:200]}

    attempt("P1_Add37_ignoreSaved", lambda: hdc.Add(37, 0.006, IgnoreSavedDefaultValues=True))

    def p2():
        d = hdc.Add(37, 0.006, IgnoreSavedDefaultValues=True)
        d.ThreadDataByDescription = "M6"
        return d
    attempt("P2_then_ThreadDataByDescription_M6", p2)

    def p3():
        d = hdc.Add(33, 0.006, IgnoreSavedDefaultValues=True)
        d.HoleType = 37
        d.ThreadDataByDescription = "M6"
        return d
    attempt("P3_simple_then_type37_then_M6", p3)

    def p4():
        d = hdc.Add(37, 0.006, IgnoreSavedDefaultValues=True)
        d.ThreadDataByDescription = "1/4-20 UNC"
        return d
    attempt("P4_quarter20", p4)

    attempt("P5_explicit_fields", lambda: hdc.Add(
        37, 0.006, ThreadMinorDiameter=0.004917, ThreadExternalDiameter=0.006, ThreadDescription="M6",
        IgnoreSavedDefaultValues=True))
    for std in ("ISO Metric", "Metric", "ANSI Inch"):
        attempt(f"P6_AddEx_{std}", lambda: hdc.AddEx(37, Standard=std, Size="M6" if "Inch" not in std else "1/4-20",
                                                    IgnoreSavedDefaultValues=True))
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

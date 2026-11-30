"""HoleData setter probe for threads (NO geometry): which thread fields can be set after creation, and does any
combination make the HoleType stick at 37 (tapped)? NEW scratch part. Writes ONLY a new .par in C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
FIELDS = ("HoleType", "HoleDiameter", "ThreadMinorDiameter", "ThreadNominalDiameter", "ThreadExternalDiameter",
          "ThreadDescription", "ThreadDepthMethod", "ThreadDepth", "ThreadDiameterOption", "ThreadSetting")


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "tapped_data_probe2", ".par")))
    hdc = doc.HoleDataCollection
    d = hdc.Add(33, 0.006, ThreadMinorDiameter=0.004917, ThreadExternalDiameter=0.006, ThreadDescription="M6",
                IgnoreSavedDefaultValues=True)
    log = {"start": {k: safe(lambda: getattr(d, k)) for k in FIELDS}}
    for prop, val in (("ThreadNominalDiameter", 0.006), ("ThreadDepthMethod", 99), ("ThreadDepthMethod", 13),
                      ("ThreadDepth", 0.012), ("HoleType", 37), ("HoleType", 38), ("HoleType", 36), ("HoleType", 33),
                      ("ThreadDataByDescription", "M6"), ("ThreadDataByDescription", "M6 x 1"),
                      ("ThreadDataByDescription", "1/4-20 UNC")):
        try:
            setattr(d, prop, val)
            log[f"set {prop}={val}"] = {k: safe(lambda: getattr(d, k)) for k in
                                        (("HoleType", "ThreadDepthMethod", "ThreadDepth", "ThreadNominalDiameter",
                                          "ThreadMinorDiameter", "ThreadDescription") if prop != "x" else FIELDS)}
        except Exception as e:  # noqa: BLE001
            log[f"set {prop}={val}"] = {"error": repr(e)[:160]}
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

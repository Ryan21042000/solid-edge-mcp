"""Which guides break a BlueSurf? NEW scratch part; tries the surface of --key with guide subsets (failed
BlueSurfs leave no feature; a later one still works in the same part). NEVER Recompute."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import surf_lib  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
ARGS = sys.argv[1:]
arg = lambda k: ARGS[ARGS.index(k) + 1]  # noqa: E731


def run(app):
    require_no_teamcenter_mode(app)
    s = json.loads(Path(arg("--file")).read_text())[arg("--key")]
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "v15_diag_guides", ".par")))
    log = {"doc": doc.FullName, "tries": {}}
    for subset in json.loads(arg("--subsets")):
        c = {"sections": s["sections"], "planes": s["planes"], "guides": [s["guides"][i] for i in subset]}
        try:
            _, _, area = surf_lib.blue_skin(app, doc, c)
            log["tries"][str(subset)] = round(area)
        except Exception as e:  # noqa: BLE001
            log["tries"][str(subset)] = repr(e)[:70]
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

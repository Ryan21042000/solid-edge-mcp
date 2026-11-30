"""Spike (user-approved 2026-11-27): create a NEW part while Solid Edge is in TEAMCENTER mode, in memory only.

The user asked to try creating a part with Teamcenter on and said saving documents is THEIR responsibility.
So this script deliberately skips require_no_teamcenter_mode, calls Documents.Add once with the local Company
template, then only READS what Solid Edge made of it (name, path, modeling mode, Teamcenter hints,
Document Number / Revision). It never saves, never closes, and never changes ModelingMode.
DisplayAlerts is left ON so any Teamcenter dialog is shown to the user instead of auto-answered.
The new document stays open for the user. Logged to logs/actions.log (rule 4).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker, SolidEdgeError  # noqa: E402
from solid_edge_mcp.core.safety import log_action, teamcenter_hints, teamcenter_mode  # noqa: E402
from solid_edge_mcp.core.util import enum_name, items, safe  # noqa: E402

Company = sys.argv[1] if len(sys.argv) > 1 else r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
# Run 2 (2026-11-27, user: "when work with TC, prioritize the TC stored template"): pass the Teamcenter-stored
# template from the SEEC cache, <SEEC cache>\<server>\<user>\Admin\Solid Edge Templates\Company\CompanyPart.par.
TOOL = "explore/tc_new_part_spike"


def run(app):
    out: dict = {"caption": app.Caption, "teamcenter_mode": teamcenter_mode(app),
                 "docs_before": [safe(lambda d=d: d.Name) for d in items(app.Documents)]}
    try:
        doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    except Exception as e:  # noqa: BLE001
        log_action(TOOL, {"template": Company}, None, "error", repr(e))
        raise
    full = safe(lambda: doc.FullName, "") or ""
    out["new_doc"] = {
        "name": safe(lambda: doc.Name),
        "full_name": full,
        "path": safe(lambda: doc.Path),
        "modeling_mode": enum_name("ModelingModeConstants", safe(lambda: doc.ModelingMode)),
        "modeling_mode_raw": safe(lambda: doc.ModelingMode),
        "read_only": safe(lambda: doc.ReadOnly),
        "dirty": safe(lambda: doc.Dirty),
        "teamcenter_hints": teamcenter_hints(full, app.Caption),
        "models_count": safe(lambda: doc.Models.Count),
    }
    props = safe(lambda: se_doc.file_properties(doc), {}) or {}
    out["project_information"] = props.get("ProjectInformation") if isinstance(props, dict) else None
    out["summary_information"] = props.get("SummaryInformation") if isinstance(props, dict) else None
    out["docs_after"] = [safe(lambda d=d: d.Name) for d in items(app.Documents)]
    out["active_doc"] = safe(lambda: app.ActiveDocument.Name)
    se_doc.fit_view(doc)  # camera only, keeps the overview visible
    log_action(TOOL, {"template": Company, "saved": False}, full or out["new_doc"]["name"], "ok",
               {"teamcenter_mode": out["teamcenter_mode"]})
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(timeout=150), indent=1, default=str))
    except SolidEdgeError as e:
        print("COM error:", json.dumps(e.to_dict(), indent=2))
    except Exception as e:  # noqa: BLE001
        print("Error:", repr(e))
    finally:
        w.stop()

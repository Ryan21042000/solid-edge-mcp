"""Phase 4 spike: new scratch drawing from CompanyDraft.dft, link the scratch carcass panel,
place front + folded views + dimetric, and report orientations and sheet boxes.
Writes ONLY a new .dft under C:\\SE_MCP_Scratch. Refuses in Teamcenter mode."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker, SolidEdgeError  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import enum_name, items, safe  # noqa: E402

TEMPLATE = r"C:\Solid Edge 2026\Template\Company\CompanyDraft.dft"
igFrontView, igDimetricTopFrontRightView = 4, 17
igFoldUp, igFoldDown, igFoldRight, igFoldLeft = 1, 2, 3, 4
sePartDesignedView = 0


def box(v):
    r = v.Range()
    return {"min_mm": [round(r[0] * 1000, 1), round(r[1] * 1000, 1)],
            "max_mm": [round(r[2] * 1000, 1), round(r[3] * 1000, 1)],
            "size_mm": [round((r[2] - r[0]) * 1000, 1), round((r[3] - r[1]) * 1000, 1)]}


def orient(v):
    o = v.ViewOrientation()
    return {"orientation": enum_name("ViewOrientationConstants", o[-1]),
            "view_vector": [round(c, 3) for c in o[:3]], "local_x": [round(c, 3) for c in o[3:6]]}


def spike(app):
    require_no_teamcenter_mode(app)
    panels = sorted(Path(r"C:\SE_MCP_Scratch").glob("*_carcass_panel.par"))
    model = str(panels[-1])
    log = {"model": model}
    doc = app.Documents.Add("SolidEdge.DraftDocument", TEMPLATE)
    out = unique_scratch_path("", "drawing_spike", ".dft")
    with quiet_alerts(app):
        doc.SaveAs(str(out))
    log["draft"] = doc.FullName
    log["sheets"] = [{"name": s.Name, "section": enum_name("SheetSectionTypeConstants", s.SectionType),
                      "size_mm": [round(s.SheetSetup.SheetWidth * 1000, 1), round(s.SheetSetup.SheetHeight * 1000, 1)]}
                     for s in items(doc.Sheets)
                     if enum_name("SheetSectionTypeConstants", s.SectionType) == "igWorkingSection"]
    sheet = doc.ActiveSheet
    log["active_sheet"] = sheet.Name
    link = doc.ModelLinks.Add(model)
    dvs = sheet.DrawingViews
    s = 0.1
    front = dvs.AddPartView(link, igFrontView, s, 0.12, 0.08, sePartDesignedView)
    top = dvs.AddByFold(front, igFoldUp, 0.12, 0.18)
    right = dvs.AddByFold(front, igFoldRight, 0.25, 0.08)
    dim = dvs.AddPartView(link, igDimetricTopFrontRightView, s, 0.33, 0.20, sePartDesignedView)
    log["views"] = {}
    for name, v in (("front", front), ("fold_up", top), ("fold_right", right), ("dimetric", dim)):
        log["views"][name] = {**orient(v), **box(v), "scale": safe(lambda: v.ScaleFactor)}
    # move test: shift the front view by +10 mm in x via SetOrigin and see if folded views follow
    ox, oy = front.GetOrigin()
    front.SetOrigin(ox + 0.010, oy)
    log["after_moving_front_10mm"] = {"front": box(front), "fold_up": box(top), "fold_right": box(right)}
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(spike, retry_busy=False).result(), indent=2))
    except SolidEdgeError as e:
        print("COM error:", json.dumps(e.to_dict(), indent=2))
    finally:
        w.stop()

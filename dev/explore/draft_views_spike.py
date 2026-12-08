"""Spike 2026-12-08 (drawing tools brainstorm): ONLINE, new UNSAVED draft from the Teamcenter CompanyDraft template,
link the open Teamcenter part (read only), place front / top / right + a shaded dimetric. Never saves anything.
Also lists what the template's active sheet already holds (tables, blocks) to find the free area.
Usage: .venv\\Scripts\\python.exe ..\\dev\\explore\\draft_views_spike.py "<part full path>" [template]"""
from __future__ import annotations

import json
import sys

from solid_edge_mcp.core.com_worker import ComWorker, SolidEdgeError
from solid_edge_mcp.core.safety import quiet_alerts, teamcenter_mode
from solid_edge_mcp.se.templates import resolve_template

igFrontView, igDimetricTopFrontRightView = 4, 17
igFoldUp, igFoldRight = 1, 3


def mm(r):
    return [round(x * 1000, 1) for x in r[:4]]


def safe(f):
    try:
        return f()
    except Exception as e:  # noqa: BLE001
        return f"ERR {type(e).__name__}: {e}"


def sheet_contents(sh) -> dict:
    out = {}
    for coll in ("DrawingViews", "Tables", "Blocks", "BlockOccurrences", "TextBoxes", "Lines2d", "Rectangles2d",
                 "Images", "SmartFrames2d", "Balloons", "Dimensions"):
        c = safe(lambda: getattr(sh, coll))
        if isinstance(c, str):
            out[coll] = c
            continue
        n = safe(lambda: c.Count)
        rec = {"count": n}
        if isinstance(n, int) and n and coll in ("Tables", "BlockOccurrences", "TextBoxes", "Images", "SmartFrames2d"):
            boxes = []
            for i in range(1, min(n, 8) + 1):
                it = c.Item(i)
                boxes.append(safe(lambda: mm(it.Range())))
            rec["boxes_mm"] = boxes
        out[coll] = rec
    return out


def run(app, part_path: str, template: str) -> dict:
    tc = teamcenter_mode(app)
    tpl = resolve_template(template, tc)
    log: dict = {"online": tc, "template": str(tpl)}
    part = next((app.Documents.Item(i) for i in range(1, app.Documents.Count + 1)
                 if app.Documents.Item(i).FullName.lower() == part_path.lower()), None)
    lo, hi = [1e9] * 3, [-1e9] * 3
    for i in range(1, part.Models.Count + 1):
        try:
            a, c = part.Models.Item(i).Body.GetExactRange([0.0] * 3, [0.0] * 3)[:2]
        except Exception:  # noqa: BLE001
            continue
        lo = [min(x, y * 1000) for x, y in zip(lo, a)]
        hi = [max(x, y * 1000) for x, y in zip(hi, c)]
    W, D, H = [h - l for l, h in zip(lo, hi)]
    log["model_mm"] = [round(W, 1), round(D, 1), round(H, 1)]

    with quiet_alerts(app):
        doc = app.Documents.Add("SolidEdge.DraftDocument", str(tpl))
    log["draft"] = {"name": doc.Name, "path": doc.Path, "full": doc.FullName}
    sheets = []
    for i in range(1, doc.Sheets.Count + 1):
        sh = doc.Sheets.Item(i)
        if int(sh.SectionType) != 1:   # igWorkingSection
            continue
        sheets.append({"name": sh.Name, "size_mm": [round(sh.SheetSetup.SheetWidth * 1000, 1),
                                                    round(sh.SheetSetup.SheetHeight * 1000, 1)],
                       "contents": sheet_contents(sh)})
    log["working_sheets"] = sheets
    sheet = doc.ActiveSheet
    log["active_sheet"] = sheet.Name
    bg = safe(lambda: sheet.Background)
    log["background"] = safe(lambda: {"name": bg.Name, "contents": sheet_contents(bg)})

    link = safe(lambda: doc.ModelLinks.Add(part_path))
    log["link"] = link if isinstance(link, str) else safe(lambda: link.FileName)
    if isinstance(link, str):
        return log
    s = 1 / 8
    dvs = sheet.DrawingViews
    with quiet_alerts(app):
        front = dvs.AddPartView(link, igFrontView, s, 0.100, 0.070, 0)
        top = dvs.AddByFold(front, igFoldUp, 0.100, 0.170)
        right = dvs.AddByFold(front, igFoldRight, 0.200, 0.070)
        dim = dvs.AddPartView(link, igDimetricTopFrontRightView, s, 0.280, 0.180, 0)
    views = {"front": front, "top": top, "right": right, "dimetric": dim}
    log["shading_before"] = safe(lambda: dim.Shading)
    log["shading_set"] = safe(lambda: setattr(dim, "Shading", True) or dim.Shading)
    log["shading_show_edges"] = safe(lambda: dim.ShadingShowVisibleEdges)
    log["ortho_hidden_edges"] = {n: safe(lambda: [v.ModelMembers.Item(i).ShowHiddenEdges
                                                  for i in range(1, v.ModelMembers.Count + 1)])
                                 for n, v in views.items() if n != "dimetric"}
    with quiet_alerts(app):
        upd = safe(lambda: dim.Update())
    log["update"] = upd
    log["views"] = {n: {"box_mm": safe(lambda: mm(v.Range())), "scale": safe(lambda: v.ScaleFactor),
                        "up_to_date": safe(lambda: v.IsUpToDate), "shading": safe(lambda: v.Shading)}
                    for n, v in views.items()}
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        tpl = sys.argv[2] if len(sys.argv) > 2 else "CompanyDraft.dft"
        print(json.dumps(w.submit(lambda app: run(app, sys.argv[1], tpl), retry_busy=False).result(), indent=1,
                         default=str))
    except SolidEdgeError as e:
        print("COM error:", json.dumps(e.to_dict(), indent=2))
    finally:
        w.stop()

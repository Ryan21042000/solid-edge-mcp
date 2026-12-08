"""New scratch DRAWING of a scratch part (user request 2026-11-28, GR-100 sofa: "let's try create draft file for
the sofa you just designed"). OFFLINE only; writes ONLY a new .dft under C:\\SE_MCP_Scratch; the part is only linked.
Layout = the Phase 4 decisions (old docs/phase4_plan.md, in git history): CompanyDraft.dft, sheet MAIN VIEWS, FRONT + TOP (fold up) + RIGHT
(fold right), third angle; scale FIT TO PAGE rounded DOWN to 2 significant figures; optional dimetric (their drawings
use DimetricTopFrontRight) in the free top-right corner. Tangent AND hidden edges off by default (subdivision / loft
patch borders and the frame cavity cluttered the GR-100 views).
Usage: .venv\\Scripts\\python.exe explore\\make_draft.py "<scratch part .par>" [--dimetric] [--tangent] [--hidden]"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker, SolidEdgeError  # noqa: E402
from solid_edge_mcp.core.safety import (DEFAULT_SCRATCH, log_action, quiet_alerts, require_no_teamcenter_mode,  # noqa: E402
                       unique_scratch_path)

TEMPLATE = r"C:\Solid Edge 2026\Template\Company\CompanyDraft.dft"
igFrontView, igDimetricTopFrontRightView = 4, 17
igFoldUp, igFoldRight = 1, 3
sePartDesignedView = 0
USABLE = (8.0, 8.0, 352.0, 232.0)     # CompanyDraft MAIN VIEWS, mm (title strip on the right) - gotchas G18
BORDER = 12.7                         # DrawingView.Range() adds 6.35 mm each side
MARGIN, GAP = 10.0, 25.0              # mm: page margin, gap between views (room for dimensions)


def envelope_mm(app, part_path: str) -> list[float]:
    doc = next((app.Documents.Item(i) for i in range(1, app.Documents.Count + 1)
                if app.Documents.Item(i).FullName.lower() == part_path.lower()), None)
    if doc is None:
        raise RuntimeError("Open the part first (its body boxes give the scale).")
    lo, hi = [1e9] * 3, [-1e9] * 3
    for i in range(1, doc.Models.Count + 1):
        try:
            b = doc.Models.Item(i).Body
            a, c = b.GetExactRange([0.0] * 3, [0.0] * 3)[:2]
        except Exception:  # noqa: BLE001
            continue
        lo = [min(x, y * 1000) for x, y in zip(lo, a)]
        hi = [max(x, y * 1000) for x, y in zip(hi, c)]
    return [h - l for l, h in zip(lo, hi)]


def round_down_2sig(s: float) -> float:
    e = math.floor(math.log10(s)) - 1
    return math.floor(s / 10 ** e) * 10 ** e


def center(v) -> tuple[float, float]:
    r = v.Range()
    return ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)


def move_to(v, cx_mm: float, cy_mm: float) -> None:
    """Move a view so its box centre lands on (cx, cy) mm (GetOrigin is only a reference point - G18)."""
    ox, oy = v.GetOrigin()
    c = center(v)
    v.SetOrigin(ox + cx_mm / 1000 - c[0], oy + cy_mm / 1000 - c[1])


def box_mm(v) -> list[float]:
    r = v.Range()
    return [round(x * 1000, 1) for x in r[:4]]


def run(app, part_path: str, dimetric: bool, tangent: bool, hidden: bool = False) -> dict:
    require_no_teamcenter_mode(app)
    if Path(part_path).resolve().parent != DEFAULT_SCRATCH.resolve():
        raise RuntimeError("make_draft only links scratch parts.")
    W, D, H = envelope_mm(app, part_path)
    x0, y0, x1, y1 = USABLE
    avail_w = (x1 - x0) - 2 * MARGIN - GAP - 2 * BORDER
    avail_h = (y1 - y0) - 2 * MARGIN - GAP - 2 * BORDER
    s = round_down_2sig(min(avail_w / (W + D), avail_h / (H + D)))
    log: dict = {"model": part_path, "model_size_mm": [round(W, 1), round(D, 1), round(H, 1)],
                 "scale": s, "scale_text": f"1:{round(1 / s, 3):g}"}
    doc = app.Documents.Add("SolidEdge.DraftDocument", TEMPLATE)
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", Path(part_path).stem.split("_", 2)[-1], ".dft")))
    log["draft"] = doc.FullName
    prefs = {}
    try:   # this NEW draft's own file preferences, before any view exists
        fp = doc.DraftFilePreferences
        for k, val in (("DVShowHiddenEdgesInOrthographicViews", hidden), ("DVShowHiddenEdgesInPictorialViews", hidden),
                       ("DVShowTangentEdgesInOrthographicViews", tangent),
                       ("DVShowTangentEdgesInPictorialViews", tangent)):
            setattr(fp, k, bool(val))
            prefs[k] = getattr(fp, k)
    except Exception as e:  # noqa: BLE001
        prefs["error"] = f"{type(e).__name__}: {e}"
    log["draft_file_prefs"] = prefs
    sheet = doc.ActiveSheet
    log["sheet"] = sheet.Name
    link = doc.ModelLinks.Add(part_path)
    dvs = sheet.DrawingViews
    wf, hf = W * s + BORDER, H * s + BORDER
    ht, wr = D * s + BORDER, D * s + BORDER
    cxf, cyf = x0 + MARGIN + wf / 2, y0 + MARGIN + hf / 2
    with quiet_alerts(app):
        front = dvs.AddPartView(link, igFrontView, s, cxf / 1000, cyf / 1000, sePartDesignedView)
        top = dvs.AddByFold(front, igFoldUp, cxf / 1000, (cyf + hf / 2 + GAP + ht / 2) / 1000)
        right = dvs.AddByFold(front, igFoldRight, (cxf + wf / 2 + GAP + wr / 2) / 1000, cyf / 1000)
    move_to(front, cxf, cyf)
    move_to(top, cxf, cyf + hf / 2 + GAP + ht / 2)
    move_to(right, cxf + wf / 2 + GAP + wr / 2, cyf)
    views = {"front": front, "top": top, "right": right}
    if dimetric:
        # free corner: right of the top view, above the right view
        bx0, by0 = box_mm(right)[0], box_mm(right)[3] + GAP
        bx1, by1 = x1 - MARGIN, y1 - MARGIN
        # a dimetric of W x D x H spans about 0.94 W + 0.47 D wide and 0.97 H + 0.35 (W + D) high (rough)
        sd = round_down_2sig(min((bx1 - bx0 - BORDER) / (0.94 * W + 0.47 * D),
                                 (by1 - by0 - BORDER) / (0.97 * H + 0.35 * (W + D))))
        with quiet_alerts(app):
            dim = dvs.AddPartView(link, igDimetricTopFrontRightView, sd, (bx0 + bx1) / 2000, (by0 + by1) / 2000,
                                  sePartDesignedView)
        move_to(dim, (bx0 + bx1) / 2, (by0 + by1) / 2)
        views["dimetric"] = dim
        log["dimetric_scale"] = sd
    # Edge display: DrawingView.Defaults_Show* did NOT change the views (GR-100 try 2); the switches that count are
    # per ModelMember (DrawingView.ModelMembers.Item(i).ShowHiddenEdges / ShowTangentEdges).
    tangent_set = {}
    for n, v in views.items():
        rec = {}
        try:
            v.Defaults_ShowTangentEdges = bool(tangent)
            v.Defaults_ShowHiddenEdges = bool(hidden)
            v.Defaults_ShowEdgesHiddenByOtherParts = bool(hidden)
            # multi-body part: every design body counts as an "other part" -> cushions behind the arms and legs
            # under the frame stayed dashed until this was off (GR-100 try 3)
            v.ShowEdgesHiddenByOtherParts = bool(hidden)
            rec["hidden_by_other_parts"] = v.ShowEdgesHiddenByOtherParts
        except Exception as e:  # noqa: BLE001
            rec["defaults"] = f"{type(e).__name__}: {e}"
        try:
            mms = v.ModelMembers
            for i in range(1, mms.Count + 1):
                mm_ = mms.Item(i)
                mm_.ShowHiddenEdges = bool(hidden)
                mm_.ShowTangentEdges = bool(tangent)
                mm_.ShowEdgesHiddenTangentEdgesHiddenByOtherParts = bool(hidden and tangent)
                mm_.ShowEdgesHiddenTangentEdgesSelfHidden = bool(hidden and tangent)
            rec["members"] = mms.Count
            rec["hidden"] = [mms.Item(i).ShowHiddenEdges for i in range(1, mms.Count + 1)]
            rec["tangent"] = [mms.Item(i).ShowTangentEdges for i in range(1, mms.Count + 1)]
        except Exception as e:  # noqa: BLE001
            rec["members"] = f"{type(e).__name__}: {e}"
        tangent_set[n] = rec
    with quiet_alerts(app):
        for v in views.values():
            try:
                v.Update()          # scratch draft only (a write)
            except Exception:  # noqa: BLE001
                pass
    log["tangent_edges"] = tangent_set
    log["views_mm"] = {n: {"box": box_mm(v), "scale": round(v.ScaleFactor, 4)} for n, v in views.items()}
    off = [n for n, v in views.items() if not (x0 - 1 <= box_mm(v)[0] and box_mm(v)[2] <= x1 + 1
                                               and y0 - 1 <= box_mm(v)[1] and box_mm(v)[3] <= y1 + 1)]
    log["views_outside_usable_area"] = off
    with quiet_alerts(app):
        doc.Save()
    log_action("explore.make_draft", {"model": part_path, "dimetric": dimetric, "tangent": tangent},
               doc.FullName, "ok", {"scale": s, "views": list(views)})
    return log


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(lambda app: run(app, args[0], "--dimetric" in sys.argv, "--tangent" in sys.argv,
                                                  "--hidden" in sys.argv),
                                  retry_busy=False).result(), indent=1))
    except SolidEdgeError as e:
        print("COM error:", json.dumps(e.to_dict(), indent=2))
    finally:
        w.stop()

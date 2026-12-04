"""Spike 2026-12-04: overall dimensions on drawing views (user: "I have an unsaved draft opened. give it some overall
dimensions"). Only an UNSAVED draft is touched (refused if it has a file); the linked model is never changed.
Read pass (default): per principal view, the DVLines2d in sheet coordinates (DrawingView.ViewToSheet) and the
outermost vertical / horizontal edges. --add: width (horizontal) + height (vertical) on the front view, depth on
the right view = sheet.Dimensions.AddDistanceBetweenObjects(line1.Reference, ..., line2.Reference, ...), then
TrackDistance to put the dimension outside the view.
Usage: solid-edge-mcp\.venv\Scripts\python.exe dev\explore\draft_dims_probe.py <draft> <sheet> [--add]"""
from __future__ import annotations

import json
import os
import sys

from solid_edge_mcp.core.com_worker import ComWorker  # noqa: F401
from solid_edge_mcp import server
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se.session import resolve_document
import asyncio

IN = 25.4
TOL = 1e-5   # m on the sheet


def sheet_pt(dv, x, y):
    r = dv.ViewToSheet(x, y)
    return r[0], r[1]


def lines_of(dv) -> list[dict]:
    out = []
    for i, ln in enumerate(items(dv.DVLines2d)):
        sx, sy = ln.GetStartPoint()
        ex, ey = ln.GetEndPoint()
        a, b = sheet_pt(dv, sx, sy), sheet_pt(dv, ex, ey)
        kind = "v" if abs(a[0] - b[0]) < TOL else ("h" if abs(a[1] - b[1]) < TOL else "a")
        out.append({"i": i, "obj": ln, "a": a, "b": b, "kind": kind, "len": ((a[0]-b[0])**2 + (a[1]-b[1])**2) ** 0.5,
                    "edge_type": safe(lambda: ln.EdgeType)})
    return out


def extremes(ls: list[dict]) -> dict:
    v = [l for l in ls if l["kind"] == "v"]
    h = [l for l in ls if l["kind"] == "h"]
    pick = lambda arr, key, f: f(arr, key=lambda l: (key(l), -l["len"])) if arr else None  # noqa: E731
    return {"left": pick(v, lambda l: l["a"][0], min), "right": pick(v, lambda l: -l["a"][0], min),
            "bottom": pick(h, lambda l: l["a"][1], min), "top": pick(h, lambda l: -l["a"][1], min)}


def mm(p):
    return [round(p[0] * 1000, 2), round(p[1] * 1000, 2)]


def describe(l):
    return None if l is None else {"i": l["i"], "a_mm": mm(l["a"]), "b_mm": mm(l["b"]), "edge_type": l["edge_type"]}


def mid(l):
    return ((l["a"][0] + l["b"][0]) / 2, (l["a"][1] + l["b"][1]) / 2)


def at_extreme(ls, kind, ax, f):
    """Longest line of `kind` ('v' / 'h') whose position on axis `ax` is the extreme f (min / max) of ALL end points."""
    pts = [p[ax] for l in ls for p in (l["a"], l["b"])]
    v = f(pts)
    cand = [l for l in ls if l["kind"] == kind and abs(l["a"][ax] - v) < TOL]
    return max(cand, key=lambda l: l["len"]) if cand else None


def keypoints(d):
    out = []
    for i in range(safe(lambda: d.KeyPointCount, 0) or 0):
        r = safe(lambda: d.GetKeyPoint(i))
        out.append([round(v * 1000, 2) if isinstance(v, float) else v for v in r] if r else None)
    return out


def add_overall(sh, views) -> list:
    """Width + height on the FRONT view, depth on the TOP view (orientation codes from the read pass: 4 = front,
    1 = top). Track: 10 mm outside the view: width above the front view (between front and top views), height and
    depth left of their views."""
    dims = sh.Dimensions
    by_orient = {v[4]: v for v in views.values()}
    plan = []
    if 4 in by_orient:
        dv, ls, _, sc, _ = by_orient[4]
        plan.append(("front width", at_extreme(ls, "v", 0, min), at_extreme(ls, "v", 0, max), "top", sc))
        plan.append(("front height", at_extreme(ls, "h", 1, min), at_extreme(ls, "h", 1, max), "left", sc))
    if 1 in by_orient:
        dv, ls, _, sc, _ = by_orient[1]
        plan.append(("top depth", at_extreme(ls, "h", 1, min), at_extreme(ls, "h", 1, max), "left", sc))
    made = []
    for label, l1, l2, side, sc in plan:
        info = {"label": label, "line1": describe(l1), "line2": describe(l2)}
        if l1 is None or l2 is None:
            info["skipped"] = "no straight edge at an extreme"
            made.append(info)
            continue
        # pick each line at its end on the side where the dimension goes
        if side == "top":
            p1 = max((l1["a"], l1["b"]), key=lambda p: p[1]); p2 = max((l2["a"], l2["b"]), key=lambda p: p[1])
        else:
            p1 = min((l1["a"], l1["b"]), key=lambda p: p[0]); p2 = min((l2["a"], l2["b"]), key=lambda p: p[0])
        try:
            d = dims.AddDistanceBetweenObjects(l1["obj"].Reference, p1[0], p1[1], 0.0, False,
                                               l2["obj"].Reference, p2[0], p2[1], 0.0, False)
        except Exception as e:  # noqa: BLE001
            info["error"] = f"{e!r:.300}"
            made.append(info)
            continue
        info["value_in"] = round(safe(lambda: d.Value, 0.0) / 0.0254, 4)
        info["expected_in"] = round(abs((l2["a"][0] - l1["a"][0]) if l1["kind"] == "v" else (l2["a"][1] - l1["a"][1]))
                                    / sc / 0.0254, 4)
        info["track_mm_default"] = round((safe(lambda: d.TrackDistance) or 0) * 1000, 2)
        info["keypoints_default"] = keypoints(d)
        info["display"] = safe(lambda: d.Constraint), safe(lambda: d.DisplayType)
        made.append(info)
    return made


def job(app, draft: str, sheet_name: str, add: bool) -> dict:
    doc = resolve_document(app, draft)
    full = safe(lambda: doc.FullName, "") or ""
    if os.path.isabs(full) or safe(lambda: doc.Type) != 2:
        raise RuntimeError(f"Only an UNSAVED draft is touched; '{full}' is saved or not a draft.")
    sh = next(s for s in items(doc.Sheets) if safe(lambda: s.Name) == sheet_name)
    res = {"active_sheet": safe(lambda: doc.ActiveSheet.Name), "dims_before": sh.Dimensions.Count, "views": {}}
    views = {}
    for dv in items(sh.DrawingViews):
        o = safe(lambda: dv.ViewOrientation())
        orient = o[-1] if isinstance(o, tuple) else o
        ls = lines_of(dv)
        ex = extremes(ls)
        scale = float(dv.ScaleFactor)
        views[safe(lambda: dv.Name)] = (dv, ls, ex, scale, orient)
        w = (ex["right"]["a"][0] - ex["left"]["a"][0]) / scale * 1000 if ex["left"] else None
        hgt = (ex["top"]["a"][1] - ex["bottom"]["a"][1]) / scale * 1000 if ex["bottom"] else None
        res["views"][safe(lambda: dv.Name)] = {
            "orientation": orient, "scale": scale, "lines": len(ls),
            "kinds": {k: sum(1 for l in ls if l["kind"] == k) for k in "vha"},
            "arcs": safe(lambda: dv.DVArcs2d.Count), "circles": safe(lambda: dv.DVCircles2d.Count),
            "splines": safe(lambda: dv.DVBSplineCurves2d.Count),
            "extremes": {k: describe(v) for k, v in ex.items()},
            "model_width_in": round(w / IN, 4) if w else None, "model_height_in": round(hgt / IN, 4) if hgt else None}
    if add:
        res["added"] = add_overall(sh, views)
        res["dims_after"] = sh.Dimensions.Count
    return res


async def main(draft: str, sheet: str, add: bool) -> None:
    out = await server.worker.run(lambda app: job(app, draft, sheet, add))
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main(sys.argv[1], sys.argv[2], "--add" in sys.argv))
    finally:
        server.worker.stop()

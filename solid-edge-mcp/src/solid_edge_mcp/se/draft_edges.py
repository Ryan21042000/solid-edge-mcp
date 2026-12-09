"""Picking drawing-view edges without coordinates (drawing edit tools, spec R3).

An edge spec is {"body": <name>, "side": "left"|"right"|"top"|"bottom"} = that body's outermost straight edge on
that side of the view, or {"at": [x, y]} = the edge nearest a model position (in `units`, measured from the left
/ bottom of the bodies shown in the view, like add_section_view). Choice logic is pure (unit tested); the COM
part reads the view's edges (DVLines2d / DVArcs2d / DVCircles2d, body = ModelMember.ComponentName, G59)."""
from __future__ import annotations

import math
from typing import Any

from ..core.util import items, safe
from . import draft_views as dv

SIDES = ("bottom", "left", "right", "top")
TIE_MM = 0.05            # two edges this close to the extreme count as a tie -> the longer one wins
FAR_MM = 25.0            # an `at` position further than this from every edge is refused
STRAIGHT_TOL = 1e-3      # |dy| (or |dx|) under this share of the length = horizontal (vertical)


def _is_line(e: dict) -> bool:
    return e.get("kind") == "line"


def _horizontal(e: dict) -> bool:
    (x1, y1), (x2, y2) = e["start_mm"], e["end_mm"]
    return abs(y2 - y1) <= STRAIGHT_TOL * max(abs(x2 - x1), 1e-9) and abs(x2 - x1) > 0


def _vertical(e: dict) -> bool:
    (x1, y1), (x2, y2) = e["start_mm"], e["end_mm"]
    return abs(x2 - x1) <= STRAIGHT_TOL * max(abs(y2 - y1), 1e-9) and abs(y2 - y1) > 0


def _length(e: dict) -> float:
    if _is_line(e):
        (x1, y1), (x2, y2) = e["start_mm"], e["end_mm"]
        return math.hypot(x2 - x1, y2 - y1)
    return 2 * math.pi * e.get("radius_mm", 0.0)


def _dist(e: dict, p: tuple[float, float]) -> float:
    """Distance from point p to the edge (segment, or the circle / arc's circle)."""
    if _is_line(e):
        (x1, y1), (x2, y2) = e["start_mm"], e["end_mm"]
        dx, dy = x2 - x1, y2 - y1
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((p[0] - x1) * dx + (p[1] - y1) * dy) / (dx * dx + dy * dy)))
        return math.hypot(p[0] - (x1 + t * dx), p[1] - (y1 + t * dy))
    cx, cy = e["center_mm"]
    return abs(math.hypot(p[0] - cx, p[1] - cy) - e["radius_mm"])


def _bodies(edges: list[dict]) -> list[str]:
    return sorted({e["body"] for e in edges if e.get("body")})


def choose_edge(edges: list[dict], spec: dict, origin_mm: tuple[float, float], f: float) -> int:
    """Index of the edge `spec` names. `at` is multiplied by f (units -> mm) and added to origin_mm, in the same
    space as the edges. Raises ValueError with what is available when the spec is bad or matches nothing."""
    if not isinstance(spec, dict):
        raise ValueError("An edge is {\"body\": name, \"side\": left|right|top|bottom} or {\"at\": [x, y]}.")
    if "at" in spec:
        at = spec["at"]
        if len(spec) != 1 or not isinstance(at, (list, tuple)) or len(at) != 2:
            raise ValueError("Edge by position: {\"at\": [x, y]} and nothing else.")
        if not edges:
            raise ValueError("The view has no edges to pick.")
        p = (origin_mm[0] + float(at[0]) * f, origin_mm[1] + float(at[1]) * f)
        order = sorted(range(len(edges)), key=lambda i: _dist(edges[i], p))
        d0 = _dist(edges[order[0]], p)
        if d0 > FAR_MM:
            raise ValueError(f"The nearest edge is {d0 / f:.1f} units from {list(at)}: give a position on the edge "
                             "(model units from the left / bottom of the bodies shown).")
        near = [i for i in order if _dist(edges[i], p) - d0 <= TIE_MM]
        if len(near) > 1:
            raise ValueError(f"Position {list(at)} is ambiguous: {len(near)} edges are equally near "
                             f"({[(edges[i].get('body'), edges[i]['kind']) for i in near[:4]]}). Move it onto one edge "
                             "(e.g. the middle of a line), or pick by body + side.")
        return order[0]
    body, side = spec.get("body"), str(spec.get("side", "")).lower()
    if not body or side not in SIDES or set(spec) != {"body", "side"}:
        raise ValueError("Edge by body: {\"body\": name, \"side\": one of left, right, top, bottom}.")
    mine = [i for i, e in enumerate(edges) if str(e.get("body", "")).lower() == str(body).lower()]
    if not mine:
        raise ValueError(f"No body '{body}' in this view. Bodies shown: {', '.join(_bodies(edges)) or 'none'}.")
    want = _horizontal if side in ("bottom", "top") else _vertical
    cand = [i for i in mine if _is_line(edges[i]) and want(edges[i])]
    if not cand:
        raise ValueError(f"'{body}' has no straight {side} edge in this view (sides it has: "
                         f"{side_edges([edges[i] for i in mine]).get(edges[mine[0]]['body'], [])}).")
    axis = 1 if side in ("bottom", "top") else 0
    pos = {i: edges[i]["start_mm"][axis] for i in cand}
    best = min(pos.values()) if side in ("bottom", "left") else max(pos.values())
    ties = [i for i in cand if abs(pos[i] - best) <= TIE_MM]
    return max(ties, key=lambda i: _length(edges[i]))


def side_edges(edges: list[dict]) -> dict[str, list[str]]:
    """Body -> the sides R3 can pick (a horizontal edge gives bottom + top, a vertical one left + right)."""
    out: dict[str, set[str]] = {}
    for e in edges:
        if not _is_line(e) or not e.get("body"):
            continue
        s = out.setdefault(e["body"], set())
        if _horizontal(e):
            s.update(("bottom", "top"))
        elif _vertical(e):
            s.update(("left", "right"))
    return {b: sorted(s) for b, s in sorted(out.items())}


# ---- COM -----------------------------------------------------------------------------------------------------
def _pt(v: Any, x: float, y: float, x0: float, y0: float) -> tuple[tuple[float, float], tuple[float, float]]:
    """(model mm from the outline's lower-left, sheet mm) of a view-space point (metres)."""
    s = v.ViewToSheet(x, y)
    return ((x - x0) * 1000, (y - y0) * 1000), (s[0] * 1000, s[1] * 1000)


def list_edges(view: Any) -> list[tuple[dict, Any]]:
    """Edges of the bodies SHOWN in the view: (EdgeInfo in model mm + sheet_* in sheet mm, COM edge)."""
    shown = {n.lower() for n, m in dv.body_members(view).items() if safe(lambda: bool(m.DisplayPart), True)}
    x0, y0, _, _ = dv.visible_outline_view(view)
    out: list[tuple[dict, Any]] = []

    def body_of(e: Any) -> str | None:
        return safe(lambda: str(e.ModelMember.ComponentName))

    for e in items(view.DVLines2d):
        b = body_of(e)
        if not b or (shown and b.lower() not in shown):
            continue
        (sm, ss), (em, es) = _pt(view, *e.GetStartPoint(), x0, y0), _pt(view, *e.GetEndPoint(), x0, y0)
        out.append(({"body": b, "kind": "line", "start_mm": sm, "end_mm": em, "sheet_start_mm": ss,
                     "sheet_end_mm": es}, e))
    for coll, kind in ((safe(lambda: view.DVCircles2d), "circle"), (safe(lambda: view.DVArcs2d), "arc")):
        for e in items(coll) if coll is not None else []:
            b = body_of(e)
            c = safe(lambda: e.GetCenterPoint())
            r = safe(lambda: float(e.Radius))
            if not b or c is None or r is None or (shown and b.lower() not in shown):
                continue
            cm, cs = _pt(view, c[0], c[1], x0, y0)
            out.append(({"body": b, "kind": kind, "center_mm": cm, "radius_mm": r * 1000, "sheet_center_mm": cs}, e))
    return out


def pick_edge(view: Any, spec: dict, units: str = "mm") -> tuple[Any, dict]:
    """The COM edge `spec` names in `view` and its EdgeInfo (reported back to the caller)."""
    found = list_edges(view)
    i = choose_edge([e for e, _ in found], spec, (0.0, 0.0), dv.unit_factor(units))
    return found[i][1], found[i][0]


def report(info: dict) -> dict:
    """The part of an EdgeInfo a tool result shows: body, kind, sheet mm points."""
    keys = ("body", "kind", "sheet_start_mm", "sheet_end_mm", "sheet_center_mm", "radius_mm")
    return {k: (tuple(round(v, 2) for v in info[k]) if isinstance(info[k], tuple) else round(info[k], 2)
                if isinstance(info[k], float) else info[k]) for k in keys if k in info}

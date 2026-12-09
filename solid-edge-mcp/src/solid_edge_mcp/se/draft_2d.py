"""draw_2d (round 3, 2026-12-09): lines, rectangles, polylines, circles, arcs on a sheet (sheet mm) or inside a
view (model units, from the left / bottom of the bodies shown); line style / width; optional fill. API:
docs/draft_commands.md section 5. Runs on the COM worker thread."""
from __future__ import annotations

from typing import Any, Callable

from ..core.safety import quiet_alerts
from ..core.util import items, safe
from . import draft_items as I
from .draft_views import find_view, unit_factor, visible_outline_view

SHAPES = ("line", "rect", "polyline", "circle", "arc")
Prim = tuple[str, tuple]


def _pt(p: Any, what: str) -> tuple[float, float]:
    if not isinstance(p, (list, tuple)) or len(p) != 2:
        raise ValueError(f"{what} must be [x, y], got {p!r}.")
    return float(p[0]), float(p[1])


def primitives(shape: dict) -> list[Prim]:
    """A shape dict -> ("line", (x1, y1, x2, y2)) / ("circle", (cx, cy, r)) / ("arc", (cx, cy, sx, sy, ex, ey))."""
    kind = shape.get("type")
    if kind not in SHAPES:
        raise ValueError(f"shape type {kind!r} not known; use {' / '.join(SHAPES)}.")
    if kind in ("line", "rect", "polyline"):
        pts = [_pt(p, "a point") for p in shape.get("points") or []]
        if len(pts) < 2 or (kind != "polyline" and len(pts) != 2):
            raise ValueError(f"a {kind} takes {'2 or more' if kind == 'polyline' else '2'} points"
                             " ([[x, y], ...]); got %d." % len(pts))
        if kind == "line":
            return [("line", pts[0] + pts[1])]
        if kind == "rect":
            (x0, y0), (x1, y1) = pts
            if x0 == x1 or y0 == y1:
                raise ValueError("a rect needs two opposite corners with different x and y.")
            c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            return [("line", c[i] + c[(i + 1) % 4]) for i in range(4)]
        if shape.get("closed"):
            pts = pts + [pts[0]]
        return [("line", pts[i] + pts[i + 1]) for i in range(len(pts) - 1)]
    cx, cy = _pt(shape.get("center"), "center")
    if kind == "circle":
        r = float(shape.get("radius") or 0)
        if r <= 0:
            raise ValueError("a circle needs radius > 0.")
        return [("circle", (cx, cy, r))]
    if shape.get("start") is None or shape.get("end") is None:
        raise ValueError("an arc needs center, start and end points (counter-clockwise from start to end).")
    return [("arc", (cx, cy) + _pt(shape["start"], "start") + _pt(shape["end"], "end"))]


def check_fill(fill: dict | None) -> None:
    if fill is None:
        return
    if not fill.get("style") or not fill.get("at") or len(fill["at"]) != 2:
        raise ValueError("fill = {\"style\": <fill style of the draft>, \"at\": [x, y] a point inside the closed "
                         "shapes}.")


# ---- COM -----------------------------------------------------------------------------------------------------
def _make(target: Any, prim: Prim, to_m: Callable[[float, float], tuple[float, float]], f: float) -> Any:
    kind, c = prim
    if kind == "line":
        a, b = to_m(c[0], c[1]), to_m(c[2], c[3])
        return target.Lines2d.AddBy2Points(a[0], a[1], b[0], b[1])
    ctr = to_m(c[0], c[1])
    if kind == "circle":
        return target.Circles2d.AddByCenterRadius(ctr[0], ctr[1], c[2] * f / 1000)
    s, e = to_m(c[2], c[3]), to_m(c[4], c[5])
    return target.Arcs2d.AddByCenterStartEnd(ctr[0], ctr[1], s[0], s[1], e[0], e[1])


def _style(obj: Any, style: str | None, width_mm: float | None) -> None:
    if style:
        obj.Style.LinearName = style
    if width_mm is not None:
        obj.Style.Width = float(width_mm) / 1000


def draw_2d(app: Any, doc: Any, shapes: list[dict], fill: dict | None = None, sheet: str | None = None,
            view: str | None = None, units: str = "mm") -> dict:
    """Draw the shapes (all or nothing, R4). On a sheet: sheet mm. In a view: model units from the left / bottom
    of the bodies shown (the geometry moves / scales with the view)."""
    from .draft import _sheet
    if not shapes:
        raise ValueError("shapes = [{\"type\": \"line\", \"points\": [[x, y], [x, y]]}, ...].")
    if view is None and (units or "mm").lower() != "mm":
        raise ValueError("Without a view, positions are sheet mm: pass units='mm', or draw inside a view (model "
                         "units).")
    prims = [(s, p) for s in shapes for p in primitives(s)]     # validate everything first
    check_fill(fill)
    if view is None:
        sh = _sheet(doc, sheet)
        target, f = sh, 1.0

        def to_m(x: float, y: float) -> tuple[float, float]:
            return x / 1000, y / 1000
        where: dict = {}
    else:
        f = unit_factor(units)
        sh, v = find_view(doc, view, sheet)
        x0, y0, _, _ = visible_outline_view(v)
        target = v.Sheet

        def to_m(x: float, y: float) -> tuple[float, float]:
            return x0 + x * f / 1000, y0 + y * f / 1000
        where = {"view": str(v.Name), "units": units}
    kinds = {"line": "line", "circle": "circle", "arc": "arc"}
    created = []
    with quiet_alerts(app), I.created() as made:
        for shape, prim in prims:
            obj = _make(target, prim, to_m, f)
            made.append(obj)
            _style(obj, shape.get("style"), shape.get("width"))
            created.append((kinds[prim[0]], obj))
        filled = None
        if fill:
            fx, fy = to_m(float(fill["at"][0]), float(fill["at"][1]))
            objs = [o for _, o in created]
            bnd = safe(lambda: target.Boundaries2d.AddByObjects(len(objs), objs, fx, fy))
            if bnd is None:
                bnd = target.Boundaries2d.AddByObjects(len(objs), objs)
            made.append(bnd)
            bnd.Style.FillName = fill["style"]
            filled = {"style": safe(lambda: bnd.Style.FillName), "area_mm2": safe(lambda: round(bnd.Area * 1e6, 2))}
            created.append(("fill", bnd))
        out_items = []
        for kind, obj in created:
            key = I.item_key(obj, len(list(items(getattr(target, I.COLLECTIONS[kind])))))
            out_items.append({"id": I.make_id(kind, key), "fingerprint": I.fingerprint(kind, I._box(obj))})
    out = {"sheet": str(sh.Name), **where, "created": out_items}
    if filled:
        out["fill"] = filled
    return out

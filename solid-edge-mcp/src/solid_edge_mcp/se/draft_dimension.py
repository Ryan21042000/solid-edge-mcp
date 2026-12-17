"""add_dimension / edit_dimension (round 3, 2026-12-09): detail dimensions between view edges picked by body +
side or model position (draft_edges, spec R3). API: docs/draft_commands.md section 2, gotchas G52 / G57.
Runs on the COM worker thread; returns plain data."""
from __future__ import annotations

import math
from typing import Any

from ..core.safety import quiet_alerts
from ..core.util import items, safe
from . import draft_dims as DD
from . import draft_items as I
from .draft_edges import pick_edge, report
from .draft_views import UNITS, find_view, unit_factor

EDGES_PER_KIND = {"distance": 2, "length": 1, "angle": 2, "radius": 1, "diameter": 1}
_PARALLEL_TOL = 0.02     # |cross| / lengths under this = parallel lines


def check_dim_args(kind: str, edges: list[dict] | None) -> None:
    n = EDGES_PER_KIND.get(kind)
    if n is None:
        raise ValueError(f"kind {kind!r} not available; use {' / '.join(EDGES_PER_KIND)}.")
    if not edges or len(edges) != n:
        raise ValueError(f"kind '{kind}' takes {n} edge{'s' if n > 1 else ''} (got {len(edges or [])}): each "
                         "{\"body\": <name>, \"side\": \"left\"|\"right\"|\"top\"|\"bottom\"} or {\"at\": [x, y]}.")


def to_mm(value: float, units: str) -> float:
    return float(value) * unit_factor(units)


def check_edit_args(style: str | None = None, **changes: Any) -> None:
    if style is not None:
        raise ValueError("A dimension's style can't be changed through the API (G59): delete and add again with "
                         "style=<name>.")
    if all(v is None for v in changes.values()):
        raise ValueError("nothing to change: give prefix, suffix, override, text_scale, round_off, offset, arrows, "
                         "text_position, extension_align or extension_gap.")


def inner_angle_deg(deg: float) -> float:
    d = deg % 360.0
    return round(min(d, 360.0 - d), 4)


def _dir(s: tuple) -> tuple[float, float]:
    return s[3] - s[1], s[4] - s[2]


def _parallel(a: tuple, b: tuple) -> bool:
    (ax, ay), (bx, by) = _dir(a), _dir(b)
    la, lb = math.hypot(ax, ay), math.hypot(bx, by)
    return la > 0 and lb > 0 and abs(ax * by - ay * bx) / (la * lb) < _PARALLEL_TOL


def measures_vertical(segs: list[tuple], vertical: bool | None) -> bool:
    """Does the dimension measure along Y? Explicit `vertical` wins; else lines that are more horizontal than
    vertical are measured across Y (a height), vertical lines across X (a width)."""
    if vertical is not None:
        return bool(vertical)
    dx, dy = _dir(segs[0])
    return abs(dx) > abs(dy)


def length_line_vertical(seg: tuple, vertical: bool | None) -> bool:
    """A length's dimension line runs along its edge: vertical for a (more) vertical edge."""
    if vertical is not None:
        return bool(vertical)
    dx, dy = _dir(seg)
    return abs(dy) > abs(dx)


def check_vertical(segs: list[tuple], vertical: bool | None) -> None:
    """Two parallel edges are measured across their gap: a `vertical` that says otherwise is refused."""
    if vertical is None or len(segs) != 2 or not _parallel(*segs):
        return
    natural = measures_vertical(segs, None)
    if bool(vertical) != natural:
        raise ValueError(f"These edges are parallel, so the dimension measures the gap between them "
                         f"({'vertically' if natural else 'horizontally'}): vertical={vertical} doesn't fit. "
                         "Leave vertical out, or pick edges that aren't parallel.")


# ---- COM -----------------------------------------------------------------------------------------------------
def _seg(edge: Any, info: dict) -> tuple:
    (x1, y1), (x2, y2) = info["sheet_start_mm"], info["sheet_end_mm"]
    return (edge, x1, y1, x2, y2)


def _pick(view: Any, specs: list[dict], units: str) -> list[tuple[Any, dict]]:
    return [pick_edge(view, s, units) for s in specs]


def _distance(sheet: Any, segs: list[tuple], vert: bool, scale: float) -> Any:
    a, b = segs
    if _parallel(a, b):
        pa, pb, gap = DD.level_picks(a, b)
        want = gap / scale
    else:
        pa, pb = ((a[1] + a[3]) / 2, (a[2] + a[4]) / 2), ((b[1] + b[3]) / 2, (b[2] + b[4]) / 2)
        want = abs(pb[1] - pa[1] if vert else pb[0] - pa[0]) / scale
    d = sheet.Dimensions.AddDistanceBetweenObjects(a[0].Reference, pa[0] / 1000, pa[1] / 1000, 0, False,
                                                   b[0].Reference, pb[0] / 1000, pb[1] / 1000, 0, False)
    if abs(d.Value * 1000 - want) > max(0.05, want * 0.002):    # G57: Solid Edge measured the other way
        d.MeasurementAxisDirection = not bool(d.MeasurementAxisDirection)
    return d


def _box(view: Any) -> tuple[float, float, float, float]:
    r = view.Range()
    return (r[0] * 1000, r[1] * 1000, r[2] * 1000, r[3] * 1000)


def _target(box: tuple, line_vertical: bool, offset_mm: float) -> float:
    """Sheet position of the dimension line `offset_mm` outside the view box: right / above for > 0, left / below
    for < 0."""
    if line_vertical:
        return box[2] + offset_mm if offset_mm >= 0 else box[0] + offset_mm
    return box[3] + offset_mm if offset_mm >= 0 else box[1] + offset_mm


def _dim_result(sheet: Any, d: Any, f: float, units: str, kind: str) -> dict:
    keyed = [(I.item_key(o, i), o) for i, o in enumerate(items(sheet.Dimensions), 1)]
    me = safe(lambda: str(d.Name))
    key = next((k for k, o in keyed if safe(lambda: str(o.Name)) == me), None) or I.item_key(d, len(keyed))
    box = I._box(d)
    out = {"id": I.make_id("dimension", key), "fingerprint": I.fingerprint("dimension", box), "kind": kind,
           "text": DD._text(d), "style": safe(lambda: d.Style.Name), "text_scale": safe(lambda: d.TextScale),
           "look": DD.look_of(d)}
    value = float(d.Value)
    if kind == "angle":
        out["value_deg"] = round(math.degrees(value), 3)
        out["inner_angle_deg"] = inner_angle_deg(math.degrees(value))
    else:
        out["value"] = round(value * 1000 / f, 4)
        out["units"] = units
    return out


def _texts(d: Any, prefix: str | None, suffix: str | None, override: str | None) -> None:
    if prefix is not None:
        d.PrefixString = prefix
    if suffix is not None:
        d.SuffixString = suffix
    if override is not None:
        d.OverrideString = override


def add_dimension(app: Any, doc: Any, view: str, kind: str, edges: list[dict], vertical: bool | None = None,
                  style: str | None = None, text_scale: float | None = None, round_off: str | None = None,
                  prefix: str | None = None, suffix: str | None = None, override: str | None = None,
                  offset: float | None = None, units: str = "mm", sheet: str | None = None,
                  arrows: str | None = None, text_position: str | None = None, extension_align: bool | None = None,
                  extension_gap: float | None = None) -> dict:
    """One dimension on `view`'s edges; deleted again if a later step fails (R4)."""
    check_dim_args(kind, edges)
    DD.check_look(arrows, text_position, extension_gap)
    f = unit_factor(units)
    ro = DD.round_off_code(round_off) if round_off else None
    sh, v = find_view(doc, view, sheet)
    picked = _pick(v, edges, units)
    infos = [i for _, i in picked]
    lines = kind in ("distance", "length", "angle")
    wrong = [i for i in infos if (i.get("kind") == "line") != lines]
    if wrong:
        need = "straight edges" if lines else "an arc or circle"
        raise ValueError(f"kind '{kind}' needs {need}; the pick found {[report(i) for i in wrong]}.")
    scale = float(v.ScaleFactor)
    dims = sh.Dimensions
    placed = None
    with quiet_alerts(app), DD._active_style(doc, style), I.created() as made:
        if kind == "distance":
            segs = [_seg(e, i) for e, i in picked]
            check_vertical(segs, vertical)
            vert = measures_vertical(segs, vertical)
            d = _distance(sh, segs, vert, scale)
            made.append(d)
            line_vertical = vert
        elif kind == "length":
            e, i = picked[0]
            d = dims.AddLength(e.Reference)
            made.append(d)
            line_vertical = length_line_vertical(_seg(e, i), vertical)
        elif kind == "angle":
            (e1, i1), (e2, i2) = picked
            p, q = i1["sheet_start_mm"], i2["sheet_end_mm"]
            d = dims.AddAngleBetweenObjects(e1.Reference, p[0] / 1000, p[1] / 1000, 0, False,
                                            e2.Reference, q[0] / 1000, q[1] / 1000, 0, False)
            made.append(d)
            line_vertical = None
        else:
            e, i = picked[0]
            if kind == "radius":
                d = dims.AddRadius(e.Reference)
            elif i["kind"] == "circle":
                d = dims.AddCircularDiameter(e.Reference)
            else:
                d = dims.AddRadialDiameter(e.Reference)
            made.append(d)
            line_vertical = None
        DD._format(d, text_scale, ro)
        _texts(d, prefix, suffix, override)
        if offset is not None and line_vertical is not None:
            placed = DD._place(d, line_vertical, _target(_box(v), line_vertical, to_mm(offset, units)))
        DD._look(d, arrows, text_position, extension_align, extension_gap)
        out = _dim_result(sh, d, f, units, kind)
    out.update(view=str(v.Name), sheet=str(sh.Name), edges_used=[report(i) for i in infos])
    if offset is not None:
        out["placed_outside_view"] = bool(placed)
    if kind in ("radius", "diameter"):
        out["note"] = "Radius / diameter on view arcs: placed where Solid Edge puts them; move with move_drawing_items."
    return out


def _nearest_view(sheet: Any, box: tuple) -> Any:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2

    def dist(v: Any) -> float:
        b = _box(v)
        dx = max(b[0] - cx, 0, cx - b[2])
        dy = max(b[1] - cy, 0, cy - b[3])
        return math.hypot(dx, dy)
    views = list(items(sheet.DrawingViews))
    return min(views, key=dist) if views else None


def edit_dimension(app: Any, doc: Any, item: str, sheet: str | None = None, prefix: str | None = None,
                   suffix: str | None = None, override: str | None = None, text_scale: float | None = None,
                   round_off: str | None = None, offset: float | None = None, units: str = "mm",
                   style: str | None = None, fingerprint: str | None = None, arrows: str | None = None,
                   text_position: str | None = None, extension_align: bool | None = None,
                   extension_gap: float | None = None) -> dict:
    """Change one dimension's texts / text scale / round-off / look, or move its line `offset` outside the
    nearest view."""
    from .draft import _sheet
    check_edit_args(style, prefix=prefix, suffix=suffix, override=override, text_scale=text_scale,
                    round_off=round_off, offset=offset, arrows=arrows, text_position=text_position,
                    extension_align=extension_align, extension_gap=extension_gap)
    DD.check_look(arrows, text_position, extension_gap)
    kind, _ = I.parse_id(item)
    if kind != "dimension":
        raise ValueError(f"'{item}' is not a dimension; edit_dimension takes 'dimension:<n>' ids.")
    f = unit_factor(units)
    ro = DD.round_off_code(round_off) if round_off else None
    sh = _sheet(doc, sheet)
    d = I.find_item(sh, item, fingerprint)
    placed = None
    with quiet_alerts(app):
        DD._format(d, text_scale, ro)
        _texts(d, prefix, suffix, override)
        if offset is not None:
            ends = [k for k in (d.GetKeyPoint(i) for i in range(d.KeyPointCount)) if k[4] == 1]
            if len(ends) < 2:
                raise ValueError(f"'{item}' has no straight dimension line to move (angle / radius): use "
                                 "move_drawing_items.")
            line_vertical = abs(ends[0][0] - ends[1][0]) < abs(ends[0][1] - ends[1][1])
            v = _nearest_view(sh, I._box(d) or (0, 0, 0, 0))
            if v is None:
                raise ValueError(f"No view on sheet '{sh.Name}' to measure the offset from.")
            pos = (ends[0][0] if line_vertical else ends[0][1]) * 1000
            b = _box(v)
            side = 1 if pos >= ((b[0] + b[2]) / 2 if line_vertical else (b[1] + b[3]) / 2) else -1
            placed = DD._place(d, line_vertical, _target(b, line_vertical, side * abs(to_mm(offset, units))))
        DD._look(d, arrows, text_position, extension_align, extension_gap)
        out = _dim_result(sh, d, f, units, "angle" if "value_deg" in I._dimension(d, f) else "dimension")
    out.update(sheet=str(sh.Name), prefix=safe(lambda: d.PrefixString) or None,
               suffix=safe(lambda: d.SuffixString) or None, override=safe(lambda: d.OverrideString) or None)
    if offset is not None:
        out["placed_outside_view"] = bool(placed)
    return out


__all__ = ["add_dimension", "edit_dimension", "EDGES_PER_KIND", "UNITS"]

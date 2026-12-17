"""Overall dimensions on a drawing's standard views (G52, G57): width + height on the FRONT view, depth on the
RIGHT view (else the TOP view). Each dimension measures between the view's outermost edges and is placed
`offset_mm` outside the view, in the gap the layout left for dimensions. Style, text scale and round-off come
from the caller (the user's standard), never from the server. Dimensions on model views stay DRIVEN: Solid
Edge ignores Constraint = True on them (G57)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any

from ..core.safety import quiet_alerts
from ..core.util import enum_name, items, safe

_FRACTIONS = {1: 1, 2: 2, 4: 3, 8: 4, 16: 5, 32: 6, 64: 7}   # DimFractionRoundOffTypeConstants
_ROUND_FRACTION, _ROUND_DECIMAL = 2, 1                         # DimRoundOffTypeConstants (fraction = 2)

Seg = tuple[Any, float, float, float, float]   # (line, x1, y1, x2, y2) in sheet mm


def round_off_code(text: str) -> tuple[str, int]:
    """'1/64' -> ('fraction', 7); '1' -> ('fraction', 1); '0.01' -> ('decimal', 2 places)."""
    t = str(text).replace(" ", "").replace('"', "")
    try:
        if "/" in t:
            num, den = t.split("/")
            if int(num) == 1 and int(den) in _FRACTIONS:
                return "fraction", _FRACTIONS[int(den)]
        elif t == "1":
            return "fraction", 1
        elif "." in t and float(t) > 0:
            return "decimal", len(t.split(".")[1].rstrip("0") or "0")
    except ValueError:
        pass
    raise ValueError(f"round_off '{text}' not understood: give 1/2 ... 1/64 (fractions) or 0.1, 0.01 ... (decimals).")


def outer_edges(segs: list[Seg], tol: float = 0.05) -> dict[str, Seg | None]:
    """The outermost vertical (left / right) and horizontal (bottom / top) lines of a view; ties -> the longest."""
    vert = [s for s in segs if abs(s[1] - s[3]) <= tol and abs(s[2] - s[4]) > tol]
    hori = [s for s in segs if abs(s[2] - s[4]) <= tol and abs(s[1] - s[3]) > tol]

    def pick(lines: list[Seg], pos, want_max: bool) -> Seg | None:
        if not lines:
            return None
        best = max(pos(s) for s in lines) if want_max else min(pos(s) for s in lines)
        ties = [s for s in lines if abs(pos(s) - best) <= tol]
        return max(ties, key=lambda s: abs(s[1] - s[3]) + abs(s[2] - s[4]))

    return {"left": pick(vert, lambda s: s[1], False), "right": pick(vert, lambda s: s[1], True),
            "bottom": pick(hori, lambda s: s[2], False), "top": pick(hori, lambda s: s[2], True)}



def level_picks(a: Seg, b: Seg) -> tuple[tuple[float, float], tuple[float, float], float]:
    """Pick points on two parallel lines, level with each other (Solid Edge measures along the larger offset
    between the picks, G57): vertical lines -> the highest common y, horizontal -> the rightmost common x.
    Returns (pick a, pick b, distance between the lines in sheet mm)."""
    vertical = abs(a[1] - a[3]) < abs(a[2] - a[4])
    i, j = (2, 4) if vertical else (1, 3)            # coordinate along the lines
    k = 1 if vertical else 2                          # coordinate across
    lo = max(min(a[i], a[j]), min(b[i], b[j]))
    hi = min(max(a[i], a[j]), max(b[i], b[j]))
    ta = tb = hi if hi >= lo else None
    if ta is None:                                    # no overlap: each line's own far end
        ta, tb = max(a[i], a[j]), max(b[i], b[j])
    pa = (a[k], ta) if vertical else (ta, a[k])
    pb = (b[k], tb) if vertical else (tb, b[k])
    return pa, pb, abs(b[k] - a[k])

# ---- Solid Edge -------------------------------------------------------------------------------------------
def _orientation(v: Any) -> str | None:
    o = safe(lambda: v.ViewOrientation())
    name = enum_name("ViewOrientationConstants", o[-1]) if o else None
    return name[2:] if name and name.startswith("ig") else name


def _segments(v: Any) -> list[Seg]:
    out = []
    for ln in items(v.DVLines2d):
        p1, p2 = safe(lambda: ln.GetStartPoint()), safe(lambda: ln.GetEndPoint())
        if not p1 or not p2:
            continue
        a, b = v.ViewToSheet(p1[0], p1[1]), v.ViewToSheet(p2[0], p2[1])
        out.append((ln, a[0] * 1000, a[1] * 1000, b[0] * 1000, b[1] * 1000))
    return out


def _line_pos(d: Any, vertical: bool) -> float:
    """Where the dimension line is (sheet m): key points of type 1 are its two ends (G52)."""
    ends = [k for k in (d.GetKeyPoint(i) for i in range(d.KeyPointCount)) if k[4] == 1]
    return ends[0][0] if vertical else ends[0][1]


def _place(d: Any, vertical: bool, target_mm: float) -> bool:
    """Move the dimension line to target (sheet mm) with TrackDistance; the sign is found with one step (G52)."""
    t0, p0 = d.TrackDistance, _line_pos(d, vertical)
    d.TrackDistance = t0 + 0.005
    sign = (_line_pos(d, vertical) - p0) / 0.005
    if abs(abs(sign) - 1) > 0.05:
        d.TrackDistance = t0
        return False
    d.TrackDistance = t0 + (target_mm / 1000 - p0) / sign
    return True


@contextmanager
def _active_style(doc: Any, style: str | None):
    """New dimensions take the draft's ACTIVE dimension style: set it for them, then put the user's back."""
    styles = doc.DimensionStyles
    old = safe(lambda: styles.Active)
    if style:
        names = [safe(lambda: s.Name) for s in items(styles)]
        if style not in names:
            raise ValueError(f"Dimension style '{style}' is not in this draft. Its styles: {names}.")
        styles.Active = style
    try:
        yield
    finally:
        if style and old:
            safe(lambda: setattr(styles, "Active", old))


def _dimension(sheet: Any, a: Seg, b: Seg, scale: float) -> Any:
    """Distance between two parallel view lines; checked against the geometry, the measuring direction is
    flipped when Solid Edge picked the other one (G57)."""
    pa, pb, dist = level_picks(a, b)
    want = dist / scale
    d = sheet.Dimensions.AddDistanceBetweenObjects(a[0].Reference, pa[0] / 1000, pa[1] / 1000, 0, False,
                                                   b[0].Reference, pb[0] / 1000, pb[1] / 1000, 0, False)
    if abs(d.Value * 1000 - want) > max(0.05, want * 0.002):
        d.MeasurementAxisDirection = not bool(d.MeasurementAxisDirection)
    return d


def _format(d: Any, text_scale: float | None, round_off: tuple[str, int] | None) -> None:
    """Per-dimension overrides: the round-off set on d.Style changes only this dimension, not the draft's
    style (checked on ANSImm, G57)."""
    if text_scale is not None:
        d.TextScale = float(text_scale)
    if round_off is not None:
        st = d.Style
        kind, code = round_off
        if kind == "fraction":
            st.RoundOffType = _ROUND_FRACTION
            st.PrimaryFractionRoundOff = code
        else:
            st.RoundOffType = _ROUND_DECIMAL
            st.PrimaryDecimalRoundOff = code


TEXT_POSITIONS = {"start": 1, "center": 2, "end": 3}   # Dimension.BreakPosition (3 = past the top / right end)
ARROWS = ("inside", "outside")                          # Dimension.TerminatorPosition False / True
_END_TEXT_DISTANCE_M = 0.006                            # BreakDistance (m) for text past an end
_CENTER_BREAK = 0.5                                     # BreakDistance used with the centered text


def check_look(arrows: str | None = None, text_position: str | None = None,
               extension_gap: float | None = None) -> None:
    if arrows is not None and arrows not in ARROWS:
        raise ValueError(f"arrows {arrows!r}: use 'inside' or 'outside'.")
    if text_position is not None and text_position not in TEXT_POSITIONS:
        raise ValueError(f"text_position {text_position!r}: use {' / '.join(TEXT_POSITIONS)}.")
    if extension_gap is not None and not 0 <= float(extension_gap) <= 50:
        raise ValueError(f"extension_gap {extension_gap}: give 0 ... 50 text heights (Solid Edge default 0.5).")


def _look(d: Any, arrows: str | None = None, text_position: str | None = None, extension_align: bool | None = None,
          extension_gap: float | None = None) -> None:
    """Per-dimension look (G75): arrows inside / outside, text centered or past an end, extension lines aligned
    and their gap from the model (in text heights). Set on d / d.Style = this dimension only (as round-off, G57)."""
    if arrows is not None:
        d.TerminatorPosition = arrows == "outside"
    if text_position is not None:
        d.BreakPosition = TEXT_POSITIONS[text_position]
        d.BreakDistance = _CENTER_BREAK if text_position == "center" else _END_TEXT_DISTANCE_M
    if extension_align is not None or extension_gap is not None:
        st = d.Style
        if extension_align is not None:
            st.ProjectionOffsetGapAlignment = bool(extension_align)
        if extension_gap is not None:
            st.ProjectionOffsetGap = float(extension_gap)


def look_of(d: Any) -> dict:
    pos = safe(lambda: int(d.BreakPosition))
    term = safe(lambda: bool(d.TerminatorPosition))
    return {"arrows": None if term is None else ("outside" if term else "inside"),
            "text_position": next((k for k, v in TEXT_POSITIONS.items() if v == pos), pos),
            "extension_align": safe(lambda: bool(d.Style.ProjectionOffsetGapAlignment)),
            "extension_gap": safe(lambda: round(float(d.Style.ProjectionOffsetGap), 3))}


def _text(d: Any) -> str | None:
    dd = safe(lambda: d.GetDisplayData())
    if dd is None:
        return None
    n = safe(lambda: dd.GetTextCount(), 0) or 0
    parts = [safe(lambda: dd.GetTextAtIndex(i)) for i in range(n)]
    parts = [p[0] if isinstance(p, tuple) else p for p in parts]
    return " ".join(str(p) for p in parts if p) or None


def add_overall(app: Any, doc: Any, sheet: Any, style: str | None = None, text_scale: float | None = None,
                round_off: str | None = None, offset_mm: float = 10.0, look: dict | None = None) -> dict:
    """Width + height on the front view, depth on the right view (else the top view); writes only to `doc`.
    A dimension whose value is already on the sheet is skipped (no duplicates when called twice). `look` =
    arrows / text_position / extension_align / extension_gap for every dimension made (_look)."""
    look = {k: v for k, v in (look or {}).items() if v is not None}
    check_look(look.get("arrows"), look.get("text_position"), look.get("extension_gap"))
    ro = round_off_code(round_off) if round_off else None
    views = {_orientation(v): v for v in items(sheet.DrawingViews)}
    front = views.get("FrontView")
    if front is None:
        raise ValueError(f"Sheet '{sheet.Name}' has no front view: add_drawing_views first.")
    plan = []   # (name, view name, line a, line b, measured line is vertical, target sheet mm)

    def add(name: str, vname: str, edges: dict, across: str) -> None:
        segs_box = edges["_box"]
        if across == "x" and edges["left"] and edges["right"]:       # width-like: dimension above the view
            plan.append((name, vname, edges["left"], edges["right"], False, segs_box[3] + offset_mm))
        elif across == "y" and edges["bottom"] and edges["top"]:     # height-like: dimension right of the view
            plan.append((name, vname, edges["bottom"], edges["top"], True, segs_box[2] + offset_mm))

    def edges_of(v: Any) -> dict:
        segs = _segments(v)
        e: dict = outer_edges(segs)
        xs = [c for s_ in segs for c in (s_[1], s_[3])]
        ys = [c for s_ in segs for c in (s_[2], s_[4])]
        e["_box"] = (min(xs), min(ys), max(xs), max(ys)) if segs else (0, 0, 0, 0)
        return e

    fe = edges_of(front)
    add("width", "FrontView", fe, "x")
    add("height", "FrontView", fe, "y")
    if "RightView" in views:
        add("depth", "RightView", edges_of(views["RightView"]), "x")
    elif "TopView" in views:
        add("depth", "TopView", edges_of(views["TopView"]), "y")
    out: dict[str, Any] = {}
    skipped = {}
    have = [safe(lambda: d.Value * 1000) for d in items(sheet.Dimensions)]
    with quiet_alerts(app), _active_style(doc, style):
        for name, vname, a, b, vertical, target in plan:
            want = level_picks(a, b)[2] / float(views[vname].ScaleFactor)
            if any(h is not None and abs(h - want) <= max(0.05, want * 0.002) for h in have):
                skipped[name] = f"a {round(want, 1)} mm dimension is already on the sheet"
                continue
            d = _dimension(sheet, a, b, float(views[vname].ScaleFactor))
            _format(d, text_scale, ro)
            placed = _place(d, vertical, target)
            if look:
                _look(d, **look)
            out[name] = {"value_mm": round(d.Value * 1000, 2), "value_in": round(d.Value / 0.0254, 4),
                         "text": _text(d), "view": vname,
                         "style": safe(lambda: d.Style.Name), "text_scale": safe(lambda: d.TextScale),
                         "placed_outside_view": placed}
            if look:
                out[name]["look"] = look_of(d)
    missing = [n for n in ("width", "height", "depth") if n not in out and n not in skipped]
    return {"sheet": str(sheet.Name), "dimensions": out, "skipped": skipped, "missing": missing}

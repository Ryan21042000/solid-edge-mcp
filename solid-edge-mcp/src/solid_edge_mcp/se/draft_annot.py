"""add_annotation / add_center_lines (round 3, 2026-12-09): text boxes, callouts, balloons, leaders pointing at
view edges picked by body + side or model position (spec R3); center lines and center marks. API:
docs/draft_commands.md section 3. Runs on the COM worker thread; returns plain data."""
from __future__ import annotations

import re
from contextlib import contextmanager
from typing import Any, Iterator

from ..core.safety import quiet_alerts
from ..core.util import items, safe
from . import draft_items as I
from .draft_items import find_item, items_sheet, parse_id
from .draft_edges import list_edges, pick_edge, report
from .draft_views import find_view, model_to_sheet, unit_factor

ANNOTATION_KINDS = ("text", "callout", "balloon", "leader")
_BALLOON_CIRCLE = 1          # DimBalloonTypeConstants: circle
_LEADER_OFFSET_MM = 15.0     # default text position: this far right / above the edge point


def norm_text(text: str) -> str:
    """Solid Edge text boxes break lines on CR LF."""
    return text.replace("\r\n", "\n").replace("\n", "\r\n")


def check_annotation_args(kind: str, text: str | None, place_mm: list[float] | None, view: str | None,
                          edge: dict | None) -> None:
    if kind not in ANNOTATION_KINDS:
        raise ValueError(f"kind {kind!r} not known; use {' / '.join(ANNOTATION_KINDS)}.")
    if kind != "leader" and not (text or "").strip():
        raise ValueError(f"kind '{kind}' needs text.")
    if place_mm is not None and len(place_mm) != 2:
        raise ValueError("place_mm = [x, y] in sheet mm from the sheet's lower-left corner.")
    if kind == "text":
        if place_mm is None:
            raise ValueError("kind 'text' needs place_mm = [x, y] (sheet mm) for the text.")
        return
    if not view or not edge:
        raise ValueError(f"kind '{kind}' points at an edge: give view (name or 'front' ...) and edge "
                         "({\"body\": <name>, \"side\": \"top\"} or {\"at\": [x, y]}).")


def check_center_args(between: list[dict] | None, marks: str | None, at: list[float] | None) -> None:
    given = [n for n, v in (("between", between), ("marks", marks), ("at", at)) if v]
    if len(given) != 1:
        raise ValueError("Give exactly one of: between = 2 edges (a center line between them), marks = 'circles' "
                         "(a center mark on every circle of the view), at = [x, y] (a center mark at a model "
                         "position).")
    if between is not None and len(between) != 2:
        raise ValueError("between takes 2 edges (got %d)." % len(between))
    if marks is not None and marks != "circles":
        raise ValueError(f"marks {marks!r} not known; use 'circles'.")
    if at is not None and len(at) != 2:
        raise ValueError("at = [x, y], model units from the left / bottom of the bodies shown in the view.")


# ---- COM -----------------------------------------------------------------------------------------------------
@contextmanager
def _active_text_style(doc: Any, style: str | None) -> Iterator[None]:
    """New texts take the draft's ACTIVE text style: set it for them, then put the user's back."""
    styles = safe(lambda: doc.TextStyles)
    old = safe(lambda: styles.Active) if styles is not None else None
    if style:
        names = [safe(lambda: s.Name) for s in items(styles)] if styles is not None else []
        if style not in names:
            raise ValueError(f"Text style '{style}' is not in this draft. Its styles: {names}.")
        styles.Active = style
    try:
        yield
    finally:
        if style and old:
            safe(lambda: setattr(styles, "Active", old))


def _edge_point(view: Any, info: dict) -> tuple[float, float]:
    """A sheet-mm point ON the picked edge: a line's middle, a circle / arc's rightmost point."""
    if info["kind"] == "line":
        (x1, y1), (x2, y2) = info["sheet_start_mm"], info["sheet_end_mm"]
        return (x1 + x2) / 2, (y1 + y2) / 2
    cx, cy = info["sheet_center_mm"]
    return cx + info["radius_mm"] * float(view.ScaleFactor), cy


def set_break_line(callout: Any, on: bool, text_x: float, arrow_x: float) -> None:
    """The short horizontal line between leader and text, on the text's side facing the arrow (the values Solid Edge
    stores on the user's own callouts, gotchas G86). Its length comes from the style and text scale."""
    callout.BreakLine = on
    if on:
        west = text_x >= arrow_x                                   # text right of the arrow: the line leaves it on the left
        callout.CalloutBalloonBreaklineDirection = 0 if west else 2   # West / East
        callout.CalloutLeaderTextConnectionPoint = 0 if west else 4


def id_of(sheet: Any, kind: str, obj: Any) -> dict:
    """id + fingerprint of an object just made on `sheet` (matched by Name in its collection)."""
    me = safe(lambda: str(obj.Name))
    keyed = I._keyed(sheet, kind)
    key = next((k for k, o in keyed if me and safe(lambda: str(o.Name)) == me), None)
    if key is None:
        key = I.item_key(obj, len(keyed))
    return {"id": I.make_id(kind, key), "fingerprint": I.fingerprint(kind, I._box(obj))}


def add_annotation(app: Any, doc: Any, kind: str, text: str | None = None, place_mm: list[float] | None = None,
                   view: str | None = None, edge: dict | None = None, sheet: str | None = None,
                   text_scale: float | None = None, style: str | None = None, units: str = "mm",
                   break_line: bool = True) -> dict:
    """A text box at place_mm, or a callout / balloon / leader from a view edge to place_mm (default 15 mm right
    and above the edge point). Deleted again if a later step fails (R4)."""
    from .draft import _sheet
    check_annotation_args(kind, text, place_mm, view, edge)
    unit_factor(units)
    info = None
    if kind == "text":
        sh = _sheet(doc, sheet)
    else:
        sh, v = find_view(doc, view, sheet)
        e, info = pick_edge(v, edge, units)
        ex, ey = _edge_point(v, info)
    px, py = place_mm if place_mm is not None else (ex + _LEADER_OFFSET_MM, ey + _LEADER_OFFSET_MM)
    with quiet_alerts(app), _active_text_style(doc, style), I.created() as made:
        if kind == "text":
            obj = sh.TextBoxes.Add(px / 1000, py / 1000, 0)
            made.append(obj)
            obj.Text = norm_text(text)
        elif kind == "leader":
            obj = sh.Leaders.AddByTerminator(e.Reference, ex / 1000, ey / 1000, 0, False, px / 1000, py / 1000, 0)
            made.append(obj)
        else:
            obj = sh.Balloons.AddByTerminator(e.Reference, ex / 1000, ey / 1000, 0, False)
            made.append(obj)
            obj.Callout = kind == "callout"
            if kind == "balloon":
                obj.BalloonType = _BALLOON_CIRCLE
            obj.BalloonText = norm_text(text)
            obj.Leader = True
            obj.AddVertex(px / 1000, py / 1000, 0)
            if kind == "callout":
                set_break_line(obj, break_line, px, ex)
        if text_scale is not None and kind != "leader":
            obj.TextScale = float(text_scale)
        out = {"kind": kind, **id_of(sh, kind, obj), "sheet": str(sh.Name), "box_mm": I._box(obj)}
    if info is not None:
        out["edge_used"] = report(info)
    if kind != "leader":
        out["text"] = safe(lambda: obj.Text) if kind == "text" else safe(lambda: obj.BalloonDisplayedText)
    return out


def add_center_lines(app: Any, doc: Any, view: str, between: list[dict] | None = None, marks: str | None = None,
                     at: list[float] | None = None, units: str = "mm", sheet: str | None = None) -> dict:
    """A center line between two straight edges, center marks on every circle of the view, or one center mark at
    a model position. All made ones are deleted again if one fails (R4)."""
    check_center_args(between, marks, at)
    f = unit_factor(units)
    sh, v = find_view(doc, view, sheet)
    out: dict = {"view": str(v.Name), "sheet": str(sh.Name)}
    with quiet_alerts(app), I.created() as made:
        if between:
            picked = [pick_edge(v, s, units) for s in between]
            bad = [report(i) for _, i in picked if i["kind"] != "line"]
            if bad:
                raise ValueError(f"A center line goes between straight edges; the pick found {bad}.")
            obj = sh.CenterLines.AddBetweenTwoLines(picked[0][0].Reference, picked[1][0].Reference)
            made.append(obj)
            out["created"] = [id_of(sh, "centerline", obj)]
            out["edges_used"] = [report(i) for _, i in picked]
        else:
            if at:
                points = [model_to_sheet(v, (float(at[0]) * f, float(at[1]) * f))]
            else:
                points = [i["sheet_center_mm"] for i, _ in list_edges(v) if i["kind"] == "circle"]
                if not points:
                    raise ValueError(f"View '{v.Name}' shows no circles to mark.")
            created = []
            for x, y in points:
                obj = sh.CenterMarks.Add(x / 1000, y / 1000, 0)
                made.append(obj)
                created.append({**id_of(sh, "centermark", obj), "at_sheet_mm": [round(x, 2), round(y, 2)]})
            out["created"] = created
    return out


def edit_callout_text(app: Any, doc: Any, item: str, text: str | None = None, sheet: str | None = None,
                      fingerprint: str | None = None, replace_links: bool = False, break_line: bool | None = None,
                      text_scale: float | None = None) -> dict:
    """Change the wording of ONE existing callout / balloon in place (its "Callout text"): same spot, style and
    leader. Text boxes are refused: writing their text drops their formatting (numbering, bold, color; live
    2026-12-11, G64). break_line / text_scale change the look, with or without a new text."""
    if text is None and break_line is None and text_scale is None:
        raise ValueError("nothing to change: give text, break_line or text_scale.")
    kind, _ = parse_id(item)
    if kind not in ("callout", "balloon"):
        raise ValueError(f"'{item}' is a {kind}: only a callout or balloon's text can be changed in place.")
    b = find_item(items_sheet(doc, sheet), item, fingerprint)
    if break_line is not None and kind != "callout":
        raise ValueError("break_line is for callouts; a balloon has none.")
    before = safe(lambda: str(b.BalloonText))
    if text is not None:
        _set_text(b, item, before, text, replace_links)
    if text_scale is not None:
        b.TextScale = float(text_scale)
    out = {"item": item, "before": before, "text": safe(lambda: str(b.BalloonDisplayedText))}
    if break_line is not None:
        box, arrow = I._box(b), b.GetTerminator()
        if box is None or not b.Leader:
            raise ValueError(f"'{item}' has no leader, so there is no break line to set.")
        set_break_line(b, break_line, (box[0] + box[2]) / 2, _arrow_x(arrow))
        out["break_line"] = bool(b.BreakLine)
    if text_scale is not None:
        out["text_scale"] = round(float(b.TextScale), 4)
    return out


def _arrow_x(terminator: tuple) -> float:
    """GetTerminator gives (object, x, y, z ...) in meters; x in mm."""
    return next(float(v) for v in terminator if isinstance(v, float)) * 1000


def _set_text(b: Any, item: str, before: str | None, text: str, replace_links: bool) -> None:
    links = re.findall(r"%\{[^}]*\}", before or "")
    lost = [k for k in links if k not in str(text)]
    if lost and not replace_links:
        raise ValueError(f"'{item}' shows linked properties {lost} (its text is {before!r}): keep them in the new "
                         "text (e.g. change only the part around them), or pass replace_links=true to replace "
                         "them with plain text.")
    b.BalloonText = str(text).replace("\r\n", "\n").replace("\n", "\r\n")

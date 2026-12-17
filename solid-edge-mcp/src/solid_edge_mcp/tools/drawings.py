"""Drawing tools (2026-12-08): new_drawing (a draft for a part that has none), add_drawing_views,
add_drawing_dimensions (overall sizes on the standard views)."""
from __future__ import annotations

from typing import Any

from ..app import WRITE, _require_type, _scratch_doc, _write, mcp
from ..se import draft as se_draft
from ..se import draft_dims
from ..se import draft_views as dv
from ..se.session import DRAFT_TYPES, resolve_document
from .info import list_templates


@mcp.tool(annotations=WRITE)
async def new_drawing(document: str | None = None, template: str | None = None) -> dict:
    """Create a drawing (draft) for a SAVED part, unless it already has one, and link the part (the part itself
    is only read, never changed). document = the part (default: the active document). An existing drawing = an
    open draft that links the part, or a .dft with the part's name next to its file: then nothing is created and
    `existing_drawing` names it. ONLINE (Teamcenter on): from a Teamcenter-stored template, the draft stays
    UNSAVED in memory - the user saves it into Teamcenter; returns `document` = its name (e.g. "Draft2").
    OFFLINE: saved at once as a new file in the scratch folder; returns the full path. An unsaved part is refused
    (a drawing links to a file: the user saves the part first). Without `template` this returns the list of draft
    templates. Next: add_drawing_views(draft=<document>)."""
    if not template:
        return {"needs_template": True, "message": "Which drawing template? (none given)",
                "templates": await list_templates("draft")}
    args = {"document": document, "template": template}

    def job(app: Any) -> dict:
        return se_draft.new_drawing(app, resolve_document(app, document), template)
    return await _write(job, "new_drawing", args)


@mcp.tool(annotations=WRITE)
async def add_drawing_views(draft: str, views: list[str] | None = None, scale: str | float | None = None,
                            model: str | None = None, area_mm: list[float] | None = None,
                            sheet: str | None = None, hidden_edges: bool = False,
                            dimension_room_mm: float = 20.0) -> dict:
    """Place drawing views of the linked part on a draft's sheet (default: the active sheet): views from
    "top", "front", "right", "dimetric" (default all four). Third-angle layout: FRONT bottom-left, TOP folded up
    above it, RIGHT folded to its right, the DIMETRIC shaded in the free top-right corner; gaps left for
    dimensions. Scaled to fit the page: the free area beside the title block, clear of tables and notes on the
    sheet (the scale reads like "1:7.4"), kept dimension_room_mm (default 20) inside the sheet border on every
    side so dimensions around the views stay off the border; scale="1:8" or 0.125 overrides; area_mm=[x0, y0,
    x1, y1] (sheet mm) overrides the area. Refused if existing views are in the way (it reports their boxes).
    The linked part must be open (its size is read; it is never changed); model = which link when the draft has
    several, or the open saved part to link again when the draft has none (deleting all views drops it). Works on
    drafts new_drawing made, never-saved drafts, scratch drafts offline, and ONLINE a saved, checked-out
    Teamcenter drawing after allow_editing (the user's request is the permission). The draft is never saved.
    hidden_edges=false (default) draws the views without hidden (dashed) edges, whatever the template says;
    true shows them."""
    args = {"document": draft, "views": views, "scale": scale, "model": model, "area_mm": area_mm, "sheet": sheet,
            "hidden_edges": hidden_edges, "dimension_room_mm": dimension_room_mm}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, draft)
        _require_type(doc, DRAFT_TYPES, "add_drawing_views needs a drawing (.dft)")
        return se_draft.add_views(app, doc, views or ["top", "front", "right", "dimetric"], scale, model,
                                  area_mm, sheet, hidden_edges, dimension_room_mm=dimension_room_mm)
    return await _write(job, "add_drawing_views", args)


@mcp.tool(annotations=WRITE)
async def add_drawing_dimensions(draft: str, sheet: str | None = None, style: str | None = None,
                                 text_scale: float | None = None, round_off: str | None = None,
                                 offset_mm: float = 10.0, arrows: str | None = None,
                                 text_position: str | None = None, extension_align: bool | None = None,
                                 extension_gap: float | None = None) -> dict:
    """Overall dimensions on a draft's standard views (after add_drawing_views): WIDTH above and HEIGHT right of
    the FRONT view, DEPTH above the RIGHT view (else right of the TOP view), each between the view's outermost
    edges, offset_mm outside the view. style = a dimension style of the draft (e.g. the user's standard; the
    draft's active style is put back afterwards), text_scale (e.g. 1.5), round_off ("1/64", "1/16", "0.01" ...)
    set on these dimensions only (the draft's styles are not changed). Returns each value (mm, in) and its text.
    Look, on these dimensions only: arrows = "inside" | "outside" (of the extension lines), text_position = "center" | "start" | "end" (the
    value centered on the line, or past its left / bottom or right / top end), extension_align = true (both
    extension lines stop the same gap from the model), extension_gap = that gap in text heights (Solid Edge
    default 0.5; raise it so the lines stop short of the outline when the picked points sit deep inside the view).
    A dimension whose value is already on the sheet is skipped. Dimensions on model views are driven (Solid Edge
    does not allow driving ones there). Same permissions as add_drawing_views; the draft is never saved."""
    args = {"document": draft, "sheet": sheet, "style": style, "text_scale": text_scale, "round_off": round_off,
            "offset_mm": offset_mm, "arrows": arrows, "text_position": text_position,
            "extension_align": extension_align, "extension_gap": extension_gap}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, draft)
        _require_type(doc, DRAFT_TYPES, "add_drawing_dimensions needs a drawing (.dft)")
        look = {"arrows": arrows, "text_position": text_position, "extension_align": extension_align,
                "extension_gap": extension_gap}
        return draft_dims.add_overall(app, doc, se_draft._sheet(doc, sheet), style, text_scale, round_off,
                                      offset_mm, look)
    return await _write(job, "add_drawing_dimensions", args)


def _draft_doc(app: Any, draft: str, tool: str) -> Any:
    doc = _scratch_doc(app, draft)
    _require_type(doc, DRAFT_TYPES, f"{tool} needs a drawing (.dft)")
    return doc


@mcp.tool(annotations=WRITE)
async def set_view_bodies(draft: str, view: str, only: list[str] | None = None, show: list[str] | None = None,
                          hide: list[str] | None = None, sheet: str | None = None) -> dict:
    """Show / hide bodies of a multi-body part in ONE drawing view (the part itself is not changed; other views
    keep theirs). view = the view's name (get_draft_info) or its orientation ("front", "top", "right" ...) when
    only one view on the sheet has it; sheet = where to look (default: the active sheet, then every sheet).
    only=[bodies] shows these and hides the rest; show / hide change single bodies. Body names are the part's
    design bodies (an unknown name is refused with the list). Same permissions as add_drawing_views; the draft is
    never saved."""
    args = {"document": draft, "view": view, "only": only, "show": show, "hide": hide, "sheet": sheet}

    def job(app: Any) -> dict:
        doc = _draft_doc(app, draft, "set_view_bodies")
        sh, v = dv.find_view(doc, view, sheet)
        out = dv.set_bodies(v, show, hide, only)
        out.update(sheet=str(sh.Name), box_mm=[round(x, 1) for x in se_draft._box_mm(v)])
        return out
    return await _write(job, "set_view_bodies", args)


@mcp.tool(annotations=WRITE)
async def add_section_view(draft: str, view: str, cut: str = "vertical", at: float | None = None,
                           flip: bool = False, target_sheet: str | None = None, place_mm: list[float] | None = None,
                           scale: str | float | None = None, sheet: str | None = None, units: str = "mm") -> dict:
    """Section view through an existing drawing view (Solid Edge letters it, e.g. "SECTION A-A"). view = its name
    (get_draft_info) or orientation ("front", "top", "right" ...); sheet = where to look. cut = "vertical" or
    "horizontal" line across the view; at = its position in MODEL units (mm, or units="in") from the left
    (vertical) / bottom (horizontal) of the outline of the bodies shown in that view; default the middle.
    flip=true looks the other way. Placed beside the source on the same sheet, in free room - other views slide
    over (and only if still needed shrink) to make room, every move is reported in `moved`; target_sheet = put it
    on another working sheet (a new name adds a sheet with the same background); place_mm=[x, y] = its centre on
    the sheet. scale overrides ("1:8"). Bodies hidden in the source stay hidden; hidden edges off. Same
    permissions as add_drawing_views; the draft is never saved. Next: add_detail_view on it if needed."""
    args = {"document": draft, "view": view, "cut": cut, "at": at, "flip": flip, "target_sheet": target_sheet,
            "place_mm": place_mm, "scale": scale, "sheet": sheet, "units": units}

    def job(app: Any) -> dict:
        return dv.add_section(app, _draft_doc(app, draft, "add_section_view"), view, cut, at, flip, target_sheet,
                              place_mm, scale, sheet, units)
    return await _write(job, "add_section_view", args)


@mcp.tool(annotations=WRITE)
async def add_detail_view(draft: str, view: str, at: list[float], radius: float, scale: str | float | None = None,
                          target_sheet: str | None = None, place_mm: list[float] | None = None,
                          sheet: str | None = None, units: str = "mm") -> dict:
    """Enlarged detail view of a circular area of an existing drawing view (Solid Edge letters it, e.g.
    "DETAIL B"). view = its name (get_draft_info) or orientation ("front" ...), also a section view; sheet = where
    to look. at = [x, y] the circle's centre in MODEL units (mm, or units="in") from the left / bottom of the
    outline of the bodies shown in that view; radius in model units. scale = the detail's scale ("1:2"); default
    4x the source view's scale. Placed in free room near the circle; if there is none the other views slide over
    first and, only if still needed, shrink (never below half their scale) - every move is reported in `moved`;
    nothing changes when even that can't make room (then use target_sheet). target_sheet = another working sheet
    (a new name adds one); place_mm=[x, y] = its centre on the sheet. Hidden edges off. Same permissions as
    add_drawing_views; the draft is never saved."""
    args = {"document": draft, "view": view, "at": at, "radius": radius, "scale": scale,
            "target_sheet": target_sheet, "place_mm": place_mm, "sheet": sheet, "units": units}

    def job(app: Any) -> dict:
        return dv.add_detail(app, _draft_doc(app, draft, "add_detail_view"), view, at, radius, scale, target_sheet,
                             place_mm, sheet, units)
    return await _write(job, "add_detail_view", args)


@mcp.tool(annotations=WRITE)
async def add_component_views(draft: str, bodies: list[str], views: list[str] | None = None,
                              sheet_name: str | None = None, background: str | None = None,
                              scale: str | float | None = None, model: str | None = None) -> dict:
    """A component page: adds a NEW working sheet (sheet_name, default the first body's name; background = a
    background sheet by name, default the active sheet's) with views of the chosen BODIES only (a multi-body
    part's other bodies are hidden in these views; the part itself is not changed). views from "top", "front",
    "right", "dimetric" (default top + front), laid out and scaled to fit like add_drawing_views but sized to
    those bodies. The linked part must be open; body names are its design bodies (an unknown name is refused
    before anything is added). Same permissions as add_drawing_views; the draft is never saved. Next:
    add_section_view on one of these views for a section of the component."""
    args = {"document": draft, "bodies": bodies, "views": views, "sheet_name": sheet_name,
            "background": background, "scale": scale, "model": model}

    def job(app: Any) -> dict:
        return dv.add_component(app, _draft_doc(app, draft, "add_component_views"), bodies, views, sheet_name,
                                background, scale, model)
    return await _write(job, "add_component_views", args)

"""Drawing editing tools (round 3, 2026-12-09): views, dimensions, annotations, blocks, 2D, sheets, tables,
properties, moving / deleting items. Same document rules as the other drawing tools (spec R1): never-saved
drafts, scratch drafts offline, a saved checked-out Teamcenter drawing after allow_editing; never saved."""
from __future__ import annotations

import json
from typing import Any

from mcp.server.mcpserver import Image

from ..app import READ_ONLY, WRITE, _require_type, _run, _scratch_doc, _write, mcp
from ..se import draft_views as dv
from ..se.session import DRAFT_TYPES, resolve_document


def _draft_doc(app: Any, draft: str, tool: str) -> Any:
    doc = _scratch_doc(app, draft)
    _require_type(doc, DRAFT_TYPES, f"{tool} needs a drawing (.dft)")
    return doc


@mcp.tool(annotations=WRITE)
async def add_drawing_view(draft: str, kind: str = "part", view: str | None = None, orientation: str | None = None,
                           scale: str | float | None = None, edge: dict | None = None,
                           rect: list[float] | None = None, place_mm: list[float] | None = None,
                           sheet: str | None = None, units: str = "mm", model: str | None = None) -> dict:
    """Add ONE drawing view. kind = "part": a view of the linked part, orientation from "front", "top", "right",
    "left", "back", "bottom", "iso", "dimetric", "trimetric" (pictorials shaded); scale ("1:10"; default the
    largest view's scale on the sheet); model = which linked part when there are several, or another open saved part (it gets linked). kind = "auxiliary": folded from
    a straight edge of `view` - edge = {"body": <name>, "side": "left" | "right" | "top" | "bottom"} (that body's
    outermost edge on that side) or {"at": [x, y]} (the edge nearest that model position). kind = "detail_rect": a
    rectangular detail of `view`, rect = [x0, y0, x1, y1] in model units from the left / bottom of the bodies shown
    there; scale default 4x the source. Placed in free room (other views slide, then shrink - every move reported)
    or centred at place_mm = [x, y] sheet mm. sheet = where to add / look (default active). Hidden edges off.
    Same permissions as add_drawing_views; the draft is never saved."""
    args = {"document": draft, "kind": kind, "view": view, "orientation": orientation, "scale": scale,
            "edge": edge, "rect": rect, "place_mm": place_mm, "sheet": sheet, "units": units, "model": model}

    def job(app: Any) -> dict:
        return dv.add_view(app, _draft_doc(app, draft, "add_drawing_view"), kind, view, orientation, scale, edge,
                           rect, place_mm, sheet, units, model)
    return await _write(job, "add_drawing_view", args)


@mcp.tool(annotations=WRITE)
async def edit_drawing_view(draft: str, view: str, scale: str | float | None = None, shading: str | None = None,
                            caption: str | None = None, show_caption: bool | None = None, lock: bool | None = None,
                            hidden_edges: bool | None = None, to_sheet: str | None = None, delete: bool = False,
                            sheet: str | None = None) -> dict:
    """Change one drawing view: scale ("1:8"; principal / auxiliary / section views - folded views follow their
    parent), shading "off" | "color" | "gray", caption = caption text (Solid Edge codes like %VS allowed),
    show_caption, lock, hidden_edges on / off, to_sheet = move it to another working sheet (a new name adds a sheet
    with the same background; placed in free room there), or delete=true alone (details made from it go too:
    reported). view = its name (get_draft_info) or orientation when unique; sheet = where to look. Same permissions
    as add_drawing_views; the draft is never saved."""
    args = {"document": draft, "view": view, "scale": scale, "shading": shading, "caption": caption,
            "show_caption": show_caption, "lock": lock, "hidden_edges": hidden_edges, "to_sheet": to_sheet,
            "delete": delete, "sheet": sheet}

    def job(app: Any) -> dict:
        return dv.edit_view(app, _draft_doc(app, draft, "edit_drawing_view"), view, scale, shading, caption,
                            show_caption, lock, hidden_edges, to_sheet, delete, sheet)
    return await _write(job, "edit_drawing_view", args)


@mcp.tool(annotations=WRITE)
async def add_dimension(draft: str, view: str, kind: str, edges: list[dict], vertical: bool | None = None,
                        style: str | None = None, text_scale: float | None = None, round_off: str | None = None,
                        prefix: str | None = None, suffix: str | None = None, override: str | None = None,
                        offset: float | None = None, units: str = "mm", sheet: str | None = None,
                        arrows: str | None = None, text_position: str | None = None,
                        extension_align: bool | None = None, extension_gap: float | None = None) -> dict:
    """Add ONE dimension to edges of a drawing view. kind = "distance" (2 edges: the gap between them; vertical
    = true / false forces a vertical / horizontal dimension, default from the edges), "length" (1 straight edge),
    "angle" (2 edges; reports the inner angle too), "radius" / "diameter" (1 arc or circle). Each of `edges`:
    {"body": <name>, "side": "left" | "right" | "top" | "bottom"} (that body's outermost straight edge on that side
    of the view) or {"at": [x, y]} (the edge nearest that model position, from the left / bottom of the bodies
    shown). style = a dimension style of the draft (the draft's active style is put back),
    text_scale, round_off ("1/64", "0.01" ...) on this dimension only, prefix / suffix / override text. offset
    (units) puts the dimension line that far outside the view: > 0 right / above, < 0 left / below. Look, on this
    dimension only: arrows = "inside" | "outside" (of the extension lines), text_position = "center" | "start" | "end" (the
    value centered on the line, or past its left / bottom or right / top end), extension_align = true (both
    extension lines stop the same gap from the model), extension_gap = that gap in text heights (Solid Edge
    default 0.5; raise it so the lines stop short of the outline when the picked points sit deep inside the view). Returns its
    id ("dimension:<n>") + fingerprint for edit_dimension / move / delete, the value in `units` and the edges used.
    Dimensions on model views are driven. Nothing is left behind if a step fails. Same permissions as
    add_drawing_views; the draft is never saved."""
    from ..se import draft_dimension as dd
    args = {"document": draft, "view": view, "kind": kind, "edges": edges, "vertical": vertical, "style": style,
            "text_scale": text_scale, "round_off": round_off, "prefix": prefix, "suffix": suffix,
            "override": override, "offset": offset, "units": units, "sheet": sheet, "arrows": arrows,
            "text_position": text_position, "extension_align": extension_align, "extension_gap": extension_gap}

    def job(app: Any) -> dict:
        return dd.add_dimension(app, _draft_doc(app, draft, "add_dimension"), view, kind, edges, vertical, style,
                                text_scale, round_off, prefix, suffix, override, offset, units, sheet,
                                arrows, text_position, extension_align, extension_gap)
    return await _write(job, "add_dimension", args)


@mcp.tool(annotations=WRITE)
async def edit_dimension(draft: str, item: str, sheet: str | None = None, prefix: str | None = None,
                         suffix: str | None = None, override: str | None = None, text_scale: float | None = None,
                         round_off: str | None = None, offset: float | None = None, units: str = "mm",
                         fingerprint: str | None = None, style: str | None = None, arrows: str | None = None,
                         text_position: str | None = None, extension_align: bool | None = None,
                         extension_gap: float | None = None) -> dict:
    """Change ONE existing dimension: item = its id from get_draft_info(include=["dimensions"]) or add_dimension
    ("dimension:<n>"; pass its fingerprint to be sure it is still the same one); sheet = its sheet (default
    active). prefix / suffix / override text ("" clears), text_scale, round_off ("1/64", "0.01" ...), offset =
    move its line that far (units) outside the nearest view, on the side it is on. Look: arrows = "inside" | "outside" (of the extension lines), text_position = "center" | "start" | "end" (the
    value centered on the line, or past its left / bottom or right / top end), extension_align = true (both
    extension lines stop the same gap from the model), extension_gap = that gap in text heights (Solid Edge
    default 0.5; raise it so the lines stop short of the outline when the picked points sit deep inside the view).
    A different style can't be set
    on an existing dimension (Solid Edge limit): delete it and add it again with style. Same permissions as
    add_drawing_views; the draft is never saved."""
    from ..se import draft_dimension as dd
    args = {"document": draft, "item": item, "sheet": sheet, "prefix": prefix, "suffix": suffix,
            "override": override, "text_scale": text_scale, "round_off": round_off, "offset": offset,
            "units": units, "fingerprint": fingerprint, "style": style, "arrows": arrows,
            "text_position": text_position, "extension_align": extension_align, "extension_gap": extension_gap}

    def job(app: Any) -> dict:
        return dd.edit_dimension(app, _draft_doc(app, draft, "edit_dimension"), item, sheet, prefix, suffix,
                                 override, text_scale, round_off, offset, units, style, fingerprint,
                                 arrows, text_position, extension_align, extension_gap)
    return await _write(job, "edit_dimension", args)


@mcp.tool(annotations=WRITE)
async def edit_callout_text(draft: str, item: str, text: str | None = None, sheet: str | None = None,
                            fingerprint: str | None = None, replace_links: bool = False, break_line: bool | None = None,
                            text_scale: float | None = None) -> dict:
    """Change ONE existing callout or balloon in place: its wording (text), break_line (callouts: true / false = the short horizontal line
    between leader and text, put on the side that faces the arrow) and / or text_scale; the rest stays (same spot, style and
    leader): item = its id from get_draft_info(include=["annotations"]) ("callout:<n>"; pass its fingerprint),
    sheet = its sheet (default the active one). A line break in text = a new line. Text boxes are refused (their
    formatting would be lost). A callout showing a linked property ("%{Document Number}-B") keeps the link: the
    new text must contain the same %{...} codes, else it is refused unless replace_links=true. Same permissions
    as add_drawing_views; the draft is never saved."""
    from ..se import draft_annot as da
    args = {"document": draft, "item": item, "text": text, "sheet": sheet, "fingerprint": fingerprint,
            "replace_links": replace_links, "break_line": break_line, "text_scale": text_scale}

    def job(app: Any) -> dict:
        return da.edit_callout_text(app, _draft_doc(app, draft, "edit_callout_text"), item, text, sheet,
                                    fingerprint, replace_links, break_line, text_scale)
    return await _write(job, "edit_callout_text", args)


@mcp.tool(annotations=WRITE)
async def add_annotation(draft: str, kind: str, text: str | None = None, place_mm: list[float] | None = None,
                         view: str | None = None, edge: dict | None = None, sheet: str | None = None,
                         text_scale: float | None = None, style: str | None = None, units: str = "mm",
                         break_line: bool = True) -> dict:
    """Add ONE annotation to a drawing sheet. kind = "text": a text box at place_mm = [x, y] (sheet mm from the
    lower-left corner; new lines with \n). kind = "callout" (text with a leader), "balloon" (circle with text,
    e.g. an item number) or "leader" (arrow only): they point at an edge of `view` - edge = {"body": <name>,
    "side": "left" | "right" | "top" | "bottom"} or {"at": [x, y]} (model position in that view) - with the text
    at place_mm (default 15 mm right / above the edge). text_scale; style = a text style of the draft (the active
    one is put back). break_line (callouts): the short horizontal line between leader and text. Texts may use property codes like %{File Name}. Returns its id for move / delete. Same
    permissions as add_drawing_views; the draft is never saved."""
    from ..se import draft_annot as da
    args = {"document": draft, "kind": kind, "text": text, "place_mm": place_mm, "view": view, "edge": edge,
            "sheet": sheet, "text_scale": text_scale, "style": style, "units": units, "break_line": break_line}

    def job(app: Any) -> dict:
        return da.add_annotation(app, _draft_doc(app, draft, "add_annotation"), kind, text, place_mm, view, edge,
                                 sheet, text_scale, style, units, break_line)
    return await _write(job, "add_annotation", args)


@mcp.tool(annotations=WRITE)
async def add_center_lines(draft: str, view: str, between: list[dict] | None = None, marks: str | None = None,
                           at: list[float] | None = None, units: str = "mm", sheet: str | None = None) -> dict:
    """Center lines / marks on a drawing view, exactly one of: between = 2 straight edges (each {"body": <name>,
    "side": ...} or {"at": [x, y]}) -> a center line between them; marks = "circles" -> a center mark on every
    circle the view shows; at = [x, y] -> one center mark at that model position (units, from the left / bottom
    of the bodies shown). Returns the ids made. Same permissions as add_drawing_views; never saved."""
    from ..se import draft_annot as da
    args = {"document": draft, "view": view, "between": between, "marks": marks, "at": at, "units": units,
            "sheet": sheet}

    def job(app: Any) -> dict:
        return da.add_center_lines(app, _draft_doc(app, draft, "add_center_lines"), view, between, marks, at,
                                   units, sheet)
    return await _write(job, "add_center_lines", args)


@mcp.tool(annotations=WRITE)
async def place_block(draft: str, block: str | None = None, library: str | None = None, sheet: str | None = None,
                      place_mm: list[float] | None = None, view: str | None = None, at: list[float] | None = None,
                      scale: float = 1.0, rotation_deg: float = 0.0, units: str = "mm", body: str | None = None,
                      offset: list[float] | None = None, blocks: list[dict] | None = None) -> dict:
    """Place blocks (symbols / labels saved as blocks) on a drawing. block = its name in the draft, or in library =
    a block library drawing (.dft path; Teamcenter's local cached copy is fine; the file is only read, and only the
    blocks used stay in the draft). Position, one of:
      view + body = centred on that body, INSIDE the view (= Draw In View: it moves / scales with the view);
        offset = [dx, dy] model units from the body's middle (e.g. a body with an opening there);
      view + at = [x, y] = the block's own origin, model units from the left / bottom of the bodies shown;
      place_mm = [x, y] = the block's own origin on the sheet, sheet mm.
    Several in ONE call: blocks = [{"block", "view", "body", ...}, ...] (keys as above + sheet, scale, rotation_deg;
    missing ones come from the call), all or nothing. With neither block nor blocks it only LISTS the block names of
    library (or of the draft). Results give the id, box_mm and, centred on a body, fits_body. To move / delete one inside a
    view pass view= there. Same permissions as add_drawing_views; the draft is never saved."""
    from ..se import draft_blocks as db
    args = {"document": draft, "block": block, "library": library, "sheet": sheet, "place_mm": place_mm,
            "view": view, "at": at, "scale": scale, "rotation_deg": rotation_deg, "units": units, "body": body,
            "offset": offset, "blocks": blocks}

    def job(app: Any) -> dict:
        doc = _draft_doc(app, draft, "place_block")
        if block is None and not blocks:
            return db.list_blocks(app, doc, library)
        return db.place_blocks(app, doc, block, library, sheet, place_mm, view, at, scale, rotation_deg, units, body,
                               offset, blocks)
    return await _write(job, "place_block", args)


@mcp.tool(annotations=WRITE)
async def draw_2d(draft: str, shapes: list[dict], fill: dict | None = None, sheet: str | None = None,
                  view: str | None = None, units: str = "mm") -> dict:
    """Draw 2D geometry on a drawing. shapes = list of {"type": "line" | "rect" | "polyline", "points": [[x, y],
    ...], "closed": bool (polyline)} or {"type": "circle", "center": [x, y], "radius": r} or {"type": "arc",
    "center", "start", "end"} (counter-clockwise), each optionally with "style" (a line type of the draft, e.g.
    "Phantom", "Hidden") and "width" (line width mm). Without view: sheet mm from the sheet's lower-left corner.
    With view: model units from the left / bottom of the bodies shown there (moves / scales with the view).
    fill = {"style": <fill style of the draft>, "at": [x, y] inside} fills the closed area the shapes make. All
    or nothing. Returns the ids made (inside a view: pass view= to move / delete them). Same permissions as
    add_drawing_views; the draft is never saved."""
    from ..se import draft_2d as d2
    args = {"document": draft, "shapes": shapes, "fill": fill, "sheet": sheet, "view": view, "units": units}

    def job(app: Any) -> dict:
        return d2.draw_2d(app, _draft_doc(app, draft, "draw_2d"), shapes, fill, sheet, view, units)
    return await _write(job, "draw_2d", args)


@mcp.tool(annotations=WRITE)
async def edit_sheets(draft: str, action: str, name: str, new_name: str | None = None,
                      background: str | None = None, confirm: bool = False, number: int | None = None) -> dict:
    """Manage a drawing's WORKING sheets: action = "add" (new sheet `name` at the end, paper size and background
    copied from the active sheet; background = a background sheet by name instead), "rename" (to new_name),
    "delete" (a sheet with views only with confirm=true; the last working sheet stays), "activate", "move" (to
    position `number` among the working sheets, 1 = first). Background sheets are never changed. Returns the
    sheet order. Same permissions as add_drawing_views; the draft is never saved."""
    from ..se import draft_sheets as ds
    args = {"document": draft, "action": action, "name": name, "new_name": new_name, "background": background,
            "confirm": confirm, "number": number}

    def job(app: Any) -> dict:
        return ds.edit_sheets(app, _draft_doc(app, draft, "edit_sheets"), action, name, new_name, background,
                              confirm, number)
    return await _write(job, "edit_sheets", args)


@mcp.tool(annotations=WRITE)
async def set_table_cells(draft: str, table: int | str, cells: list[dict] | None = None, add_rows: int = 0,
                          delete_rows: list[int] | None = None) -> dict:
    """Write cells of a table in a drawing: table = its index or name (get_draft_info(include=["tables"]));
    cells = [{"row": r, "col": c, "value": text}] 1-based (row 1 = the first row under the header); add_rows =
    rows to add at the end first; delete_rows = row numbers to delete (same numbering, as before the delete;
    done last, e.g. unused empty rows; the header is not a row; a table keeps one row). Returns rows_deleted with
    their text. Cells outside the table are refused with its size. All or nothing (old values put back, deleted
    rows restored if a step fails). A line break in value ("\\n") = a new line inside the same cell (no new row).
    The table is redrawn after the write. Work inside the drawing area: of tables with
    the same header, write the one with on_sheet true (a table beside the paper is a template side note).
    Same permissions as add_drawing_views; the draft is never saved."""
    from ..se import draft_sheets as ds
    args = {"document": draft, "table": table, "cells": cells, "add_rows": add_rows, "delete_rows": delete_rows}

    def job(app: Any) -> dict:
        return ds.set_table_cells(app, _draft_doc(app, draft, "set_table_cells"), table, cells, add_rows,
                                  delete_rows)
    return await _write(job, "set_table_cells", args)


@mcp.tool(annotations=WRITE)
async def set_drawing_properties(draft: str, properties: dict[str, str]) -> dict:
    """Set EXISTING properties of a drawing by name (any property set: summary, project, custom ...), e.g. the
    values a title block shows - it updates at once. In memory only: never saved (also ONLINE, where the user
    saves the drawing into Teamcenter). Unknown names are refused with the list of the drawing's properties; a
    property Solid Edge won't set is reported in `failed`. Same permissions as add_drawing_views."""
    from ..se import draft_sheets as ds
    args = {"document": draft, "properties": properties}

    def job(app: Any) -> dict:
        return ds.set_properties(app, _draft_doc(app, draft, "set_drawing_properties"), properties)
    return await _write(job, "set_drawing_properties", args)


@mcp.tool(annotations=READ_ONLY)
async def capture_drawing(draft: str | None = None, sheet: str | None = None, width: int = 1800,
                          height: int = 1100) -> list:
    """Picture (PNG, saved in the scratch folder) of a WHOLE drawing sheet so you can see the drawing: views,
    dimensions, notes, title block. draft = an open drawing (default the active document); sheet = a working
    sheet (default the active one; another sheet on a drawing the write tools may change, or a saved drawing
    that already has unsaved changes; on other saved drawings the user opens the sheet). The user's active sheet and zoom are put back afterwards (reported in
    `restored`). Works on any open drawing; nothing is changed."""
    from ..se import draft_sheets as ds

    def job(app: Any) -> dict:
        from ..core.safety import WriteRefused, require_scratch
        from ..core.util import safe
        doc = resolve_document(app, draft)
        _require_type(doc, DRAFT_TYPES, "capture_drawing needs a drawing (.dft)")
        try:   # switching the active sheet only on a drawing the write tools may change
            require_scratch(app, doc, "modify", "capture_drawing")
            may_switch = True
        except WriteRefused:   # a saved drawing: switching could mark it as changed, unless it already is
            may_switch = bool(safe(lambda: doc.Dirty, False))
        return ds.capture(doc, sheet, width, height, may_switch)
    info = await _run(job, "capture_drawing")
    return [Image(path=info["path"]), json.dumps(info)]


def _items_view(doc: Any, view: str | None, sheet: str | None) -> Any:
    return dv.find_view(doc, view, sheet)[1] if view else None


@mcp.tool(annotations=WRITE)
async def move_drawing_items(draft: str, items: list, dx: float, dy: float, units: str = "mm",
                             sheet: str | None = None, view: str | None = None) -> dict:
    """Move items on a drawing sheet by dx / dy (sheet distance in `units`): dimensions, texts, callouts,
    balloons, leaders, blocks, 2D lines / circles / arcs / fills, center lines. items = ids from get_draft_info
    (e.g. "dimension:20640") or {"id", "fingerprint"} to be sure they're unchanged; sheet = their sheet (default
    active); view = for items placed INSIDE a view. Every id is checked before anything moves; an item Solid Edge
    did not move is reported in `not_moved`. Views: use edit_drawing_view. Same permissions as
    add_drawing_views; the draft is never saved."""
    from ..se import draft_items as di
    args = {"document": draft, "items": items, "dx": dx, "dy": dy, "units": units, "sheet": sheet, "view": view}

    def job(app: Any) -> dict:
        doc = _draft_doc(app, draft, "move_drawing_items")
        return di.move_items(app, doc, sheet, items, dx, dy, units, _items_view(doc, view, sheet))
    return await _write(job, "move_drawing_items", args)


@mcp.tool(annotations=WRITE)
async def delete_drawing_items(draft: str, items: list, sheet: str | None = None, view: str | None = None) -> dict:
    """Delete items from a drawing sheet: dimensions, texts, callouts, balloons, leaders, blocks, 2D geometry,
    fills, center lines. items = ids from get_draft_info or the add_* tools (or {"id", "fingerprint"}); sheet =
    their sheet (default active); view = for items placed INSIDE a view. Every id is checked first: if one is
    missing or changed nothing is deleted. Background sheets are never touched. Views: use edit_drawing_view
    (delete=true). Same permissions as add_drawing_views; the draft is never saved."""
    from ..se import draft_items as di
    args = {"document": draft, "items": items, "sheet": sheet, "view": view}

    def job(app: Any) -> dict:
        doc = _draft_doc(app, draft, "delete_drawing_items")
        return di.delete_items(app, doc, sheet, items, _items_view(doc, view, sheet))
    return await _write(job, "delete_drawing_items", args)

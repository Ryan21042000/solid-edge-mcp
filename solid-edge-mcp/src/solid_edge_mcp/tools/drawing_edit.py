"""Drawing editing tools (round 3, 2026-12-09): views, dimensions, annotations, blocks, 2D, sheets, tables,
properties, moving / deleting items. Same document rules as the other drawing tools (spec R1): never-saved
drafts, scratch drafts offline, a saved checked-out Teamcenter drawing after allow_editing; never saved."""
from __future__ import annotations

from typing import Any

from ..app import WRITE, _require_type, _scratch_doc, _write, mcp
from ..se import draft_views as dv
from ..se.session import DRAFT_TYPES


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
    largest view's scale on the sheet); model = which link when there are several. kind = "auxiliary": folded from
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

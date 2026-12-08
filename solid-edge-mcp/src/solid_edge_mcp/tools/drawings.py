"""Drawing tools (2026-12-08): new_drawing (a draft for a part that has none) and add_drawing_views."""
from __future__ import annotations

from typing import Any

from ..app import WRITE, _require_type, _scratch_doc, _write, mcp
from ..se import draft as se_draft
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
                            sheet: str | None = None, hidden_edges: bool = False) -> dict:
    """Place drawing views of the linked part on a draft's sheet (default: the active sheet): views from
    "top", "front", "right", "dimetric" (default all four). Third-angle layout: FRONT bottom-left, TOP folded up
    above it, RIGHT folded to its right, the DIMETRIC shaded in the free top-right corner; gaps left for
    dimensions. Scaled to fit the page: the free area beside the title block, clear of tables and notes on the
    sheet (the scale reads like "1:7.4"); scale="1:8" or 0.125 overrides; area_mm=[x0, y0, x1, y1] (sheet mm)
    overrides the area. Refused if existing views are in the way (it reports their boxes). The linked part must
    be open (its size is read; it is never changed); model = which link when the draft has several. Works on
    drafts new_drawing made, never-saved drafts, scratch drafts offline, and ONLINE a saved, checked-out
    Teamcenter drawing after allow_editing (the user's request is the permission). The draft is never saved.
    hidden_edges=false (default) draws the views without hidden (dashed) edges, whatever the template says;
    true shows them."""
    args = {"document": draft, "views": views, "scale": scale, "model": model, "area_mm": area_mm, "sheet": sheet,
            "hidden_edges": hidden_edges}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, draft)
        _require_type(doc, DRAFT_TYPES, "add_drawing_views needs a drawing (.dft)")
        return se_draft.add_views(app, doc, views or ["top", "front", "right", "dimetric"], scale, model,
                                  area_mm, sheet, hidden_edges)
    return await _write(job, "add_drawing_views", args)

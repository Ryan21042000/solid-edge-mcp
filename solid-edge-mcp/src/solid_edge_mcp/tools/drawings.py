"""Drawing tools (2026-12-08): new_drawing (a draft for a part that has none) and add_drawing_views."""
from __future__ import annotations

from typing import Any

from ..app import WRITE, _write, mcp
from ..se import draft
from ..se.session import resolve_document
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
        return draft.new_drawing(app, resolve_document(app, document), template)
    return await _write(job, "new_drawing", args)

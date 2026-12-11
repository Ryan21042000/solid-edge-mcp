"""Variable, file property, export, save and close tools."""
from __future__ import annotations

from typing import Any

from ..se import document as se_doc
from ..se import tc_open
from ..core import safety
from ..core.safety import require_not_teamcenter_doc
from ..se.session import resolve_document
from ..app import WRITE, _scratch_doc, _write, mcp


@mcp.tool(annotations=WRITE)
async def set_variable(document: str, name: str, value: float | None = None, formula: str | None = None,
                       create_if_missing: bool = False, unit: str = "length") -> dict:
    """Set a variable or dimension on a scratch document. Give exactly one of: value (mm for lengths,
    degrees for angles) or formula (Solid Edge formula text, e.g. 'Width/2'). Plain numbers inside a
    formula are read in the DOCUMENT's display units (often inches), so write units explicitly
    (e.g. '18 mm') or use `value`. create_if_missing=true creates a new variable of `unit`
    (length, angle or scalar). Returns before/after."""
    args = {"document": document, "name": name, "value": value, "formula": formula,
            "create_if_missing": create_if_missing, "unit": unit}
    return await _write(lambda app: se_doc.set_variable(_scratch_doc(app, document), name, value, formula,
                                                        create_if_missing, unit), "set_variable", args)


@mcp.tool(annotations=WRITE)
async def set_file_property(document: str, name: str, value: str, property_set: str = "Custom") -> dict:
    """Set a file property on a scratch document (default set: Custom, created if missing; existing
    properties in SummaryInformation / ProjectInformation can also be changed). Returns before/after.
    OFFLINE only (it commits the property sets; online the user handles Teamcenter properties)."""
    args = {"document": document, "name": name, "value": value, "property_set": property_set}
    return await _write(lambda app: se_doc.set_file_property(
        _scratch_doc(app, document, "file_properties", "set_file_property"), name, value, property_set),
        "set_file_property", args)


@mcp.tool(annotations=WRITE)
async def export(document: str, format: str, file_name: str | None = None) -> dict:
    """Export a copy of an open document into C:\\SE_MCP_Scratch\\exports (never anywhere else, never
    overwriting). Parts/assemblies: step, x_t, stl, iges. Drafts: pdf, dxf, dwg. OFFLINE only; works on any
    non-Teamcenter document; the open document itself is not changed (reported as document_unchanged)."""
    args = {"document": document, "format": format, "file_name": file_name}

    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        require_not_teamcenter_doc(app, doc)
        return se_doc.export(app, doc, format, file_name)
    return await _write(job, "export", args)


@mcp.tool(annotations=WRITE)
async def allow_editing(confirm: str = "", document: str | None = None, allow: bool = True) -> dict:
    """ONLINE (Teamcenter mode) only: let the write tools change SAVED parts and drawings - Teamcenter files the
    user opened and checked out - for the rest of this Solid Edge session (every checked-out part / drawing, this
    chat and later ones;
    get_session_info shows saved_part_editing). The user's request to change a saved part IS their permission:
    call this without asking first, then make the change. Never call it on your own initiative (only for a
    change the user asked for). confirm must be "EDIT SAVED PARTS" (also for drawings). document (optional) = the
    part or drawing you want to edit first:
    reported if it can't be edited yet (read-only = not checked out: the user checks it out first).
    Changes stay in memory: saving, check-in / check-out and revising remain the user's job (the server never
    does them). allow=false withdraws the permission (no confirm needed)."""
    args = {"confirm": confirm, "document": document, "allow": allow}

    def job(app: Any) -> dict:
        if not allow:
            return {"allowed": False, "withdrawn": safety.revoke_edit()}
        if confirm.strip().upper() != safety.EDIT_CONFIRM:
            raise safety.WriteRefused(f"confirm must be exactly '{safety.EDIT_CONFIRM}' (for a change the user "
                                      "asked for on a saved part).")
        problem = safety.edit_problem(app)
        if problem:
            raise safety.WriteRefused(problem)
        doc = resolve_document(app, document) if document else None
        name = str(doc.Name) if doc is not None else None
        grant = safety.grant_edit(app, name)
        out = {"allowed": True, "scope": "every checked-out saved part until Solid Edge closes (all chats)",
               "granted_at": grant["granted_at"],
               "note": "Edits stay in memory; the user saves / checks in. Pass the document to the write tools."}
        if doc is not None:
            out["document"] = name
            out["document_problem"] = safety.edit_problem(app, doc)
        return out
    return await _write(job, "allow_editing", args)


@mcp.tool(annotations=WRITE)
async def save_scratch(document: str) -> dict:
    """Save a scratch document in place (it lives in the scratch folder, so nothing else is touched).
    OFFLINE only: online, saving (into Teamcenter) is the user's job."""
    args = {"document": document}
    return await _write(lambda app: se_doc.save_document(app, _scratch_doc(app, document, "save", "save_scratch")),
                        "save_scratch", args)


@mcp.tool(annotations=WRITE)
async def close_scratch(document: str, save: bool = False) -> dict:
    """Close a scratch document. save=false (default) discards unsaved changes without a prompt.
    OFFLINE only: online, the user saves and closes."""
    args = {"document": document, "save": save}
    return await _write(lambda app: se_doc.close_document(_scratch_doc(app, document, "close", "close_scratch"),
                                                          save), "close_scratch", args)


@mcp.tool(annotations=WRITE)
async def open_from_teamcenter(item_id: str, revision: str | None = None, file: str | None = None) -> dict:
    """Open a Teamcenter document READ-ONLY by item ID, from a fresh download (never an old cached copy).
    revision: default = the latest. file: default = the item's one 3D document (.par / .psm / .asm), else its
    drawing (.dft); name it when the revision holds several. ONLINE only. Never checks out, saves or changes
    anything in Teamcenter. A document that is already open is not downloaded or reloaded (already_open). Use it
    only when the user asks to open a document."""
    args = {"item_id": item_id, "revision": revision, "file": file}
    return await _write(lambda app: tc_open.open_from_teamcenter(app, item_id, revision, file),
                        "open_from_teamcenter", args)

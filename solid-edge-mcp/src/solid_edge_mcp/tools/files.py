"""Variable, file property, export, save and close tools."""
from __future__ import annotations

from typing import Any

from ..se import document as se_doc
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
async def allow_editing(document: str, confirm: str, allow: bool = True) -> dict:
    """ONLINE (Teamcenter mode) only: let the write tools change a SAVED part - a Teamcenter file the user opened
    and checked out. Call it ONLY after the user explicitly said yes in this conversation to editing that part;
    never on your own. confirm must be "EDIT <document name>" (the name get_active_document / the refusal shows).
    Changes stay in memory: saving, check-in / check-out and revising remain the user's job (the server never
    does them). The permission lasts until the part is closed or the server restarts; allow=false withdraws it.
    A part open read-only (not checked out) is refused: the user checks it out first."""
    args = {"document": document, "confirm": confirm, "allow": allow}

    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        name = str(doc.Name)
        if not allow:
            return {"document": name, "allowed": False, "withdrawn": safety.revoke_edit(doc)}
        if confirm.strip().lower() != f"edit {name}".lower():
            raise safety.WriteRefused(f"confirm must be exactly 'EDIT {name}', after the user agreed to editing it.")
        problem = safety.edit_problem(app, doc)
        if problem:
            raise safety.WriteRefused(problem)
        safety.grant_edit(doc)
        return {"document": name, "path": doc.FullName or None, "allowed": True,
                "note": "Edits stay in memory; the user saves / checks in. Pass this document to the write tools.",
                "granted_documents": safety.granted_documents()}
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

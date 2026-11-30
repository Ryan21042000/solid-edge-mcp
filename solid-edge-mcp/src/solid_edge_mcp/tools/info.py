"""Read-only tools: session, documents, variables, properties, features, occurrences, drafts, templates."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from ..core import environment
from ..se import assembly
from ..se import draft
from ..se import part
from ..se import templates
from ..se import document as se_doc
from ..se.session import ASSEMBLY_TYPES, DOC_TYPES, DRAFT_TYPES, PART_TYPES, document_details, resolve_document, session_info
from ..app import READ_ONLY, _require_type, _run, mcp


# ---- tools -----------------------------------------------------------------
@mcp.tool(annotations=READ_ONLY)
async def get_session_info() -> dict:
    """Solid Edge version and every open document: name, full path, type, read-only/dirty flags,
    whether it is Teamcenter-managed (path under the SEEC cache), and which one is active."""
    return await _run(session_info, "get_session_info")


@mcp.tool(annotations=READ_ONLY)
async def get_active_document(document: str | None = None) -> dict:
    """Details of one open document (default: the active one): name, path, type, display units,
    modeling mode (parts: synchronous/ordered), dirty and read-only flags, Teamcenter status, versions."""
    return await _run(lambda app: document_details(app, resolve_document(app, document)),
                      "get_active_document")


@mcp.tool(annotations=READ_ONLY)
async def list_variables(document: str | None = None, name_filter: str = "*",
                         include_dimensions: bool = False, include_physical: bool = False) -> list[dict]:
    """Variables from the Variable Table. Each: name, value (mm or deg), unit, formula, display string in
    the document's own units, and whether it is exposed. name_filter supports wildcards (e.g. 'W*').
    include_dimensions=true also lists driving dimensions (can be long on big parts).
    include_physical=true also lists the system mass-property variables (Mass, CoMX, Ixx, ...)."""
    return await _run(lambda app: se_doc.list_variables(resolve_document(app, document), name_filter,
                                                        include_dimensions, include_physical),
                      "list_variables")


@mcp.tool(annotations=READ_ONLY)
async def get_variable(name: str, document: str | None = None) -> dict:
    """One variable or dimension by name: value (mm/deg), unit, formula, display string."""
    def job(app: Any) -> dict:
        v = se_doc.get_variable(resolve_document(app, document), name)
        if v is None:
            raise ValueError(f"No variable or dimension named '{name}'.")
        return v
    return await _run(job, "get_variable")


@mcp.tool(annotations=READ_ONLY)
async def get_file_properties(document: str | None = None) -> dict:
    """All file property sets of a document: SummaryInformation, ProjectInformation (Document Number,
    Revision, Project Name), Custom, MechanicalModeling (material), etc. Read-only."""
    return await _run(lambda app: se_doc.file_properties(resolve_document(app, document)),
                      "get_file_properties")


@mcp.tool(annotations=READ_ONLY)
async def get_mass_properties(document: str | None = None) -> dict:
    """Mass, volume, area, density, center of mass and bounding box (mm) of a part, sheet-metal part or
    assembly. Returns the values STORED in the file plus status (up_to_date/out_of_date); never recomputes."""
    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        t = doc.Type
        if t in PART_TYPES:
            return part.mass_properties(doc)
        if t in ASSEMBLY_TYPES:
            return assembly.mass_properties(doc)
        raise ValueError(f"'{doc.Name}' is a {DOC_TYPES.get(t, t)}; mass properties need a part or assembly.")
    return await _run(job, "get_mass_properties")


@mcp.tool(annotations=READ_ONLY)
async def list_features(document: str | None = None) -> dict:
    """Feature tree of a part / sheet-metal part in PathFinder order: name, type, status
    (ok/failed/warned/suppressed/rolledback), suppressed flag, plus the part's modeling mode."""
    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        _require_type(doc, PART_TYPES, "list_features works on parts; use list_occurrences for assemblies")
        return part.list_features(doc)
    return await _run(job, "list_features")


@mcp.tool(annotations=READ_ONLY)
async def list_occurrences(document: str | None = None, recursive: bool = True,
                           max_depth: int = 5) -> dict:
    """Assembly component tree: name, file path, quantity, sub-assembly flag, visible, include_in_bom,
    reference_only, status, origin (mm) and rotation (deg) relative to the parent. Also returns a flat
    quantity rollup per file (`rollup_bom` excludes BOM-excluded and reference parts)."""
    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        _require_type(doc, ASSEMBLY_TYPES, "list_occurrences needs an assembly")
        return assembly.occurrence_tree(doc, recursive=recursive, max_depth=max_depth)
    return await _run(job, "list_occurrences")


@mcp.tool(annotations=READ_ONLY)
async def get_draft_info(document: str | None = None, include_background: bool = False) -> dict:
    """Drawing (.dft) overview: the working sheets (name, size mm, paper) with every drawing view (type,
    orientation, scale like '1:10', caption, box on the sheet in mm, up-to-date flag, linked model), the
    model links (flagged if Teamcenter-managed) and `out_of_date_views`. Background (title block) sheets
    are only listed with include_background=true; Solid Edge's internal sections are just counted.
    Read-only: never updates views, so it is safe on Teamcenter drawings. Report out-of-date views to
    the user; they update them in Solid Edge."""
    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        _require_type(doc, DRAFT_TYPES, "get_draft_info needs a drawing (.dft)")
        return draft.draft_info(doc, include_background)
    return await _run(job, "get_draft_info")


@mcp.tool(annotations=READ_ONLY)
async def list_templates(kind: str | None = None, include_obsolete: bool = False) -> list[dict]:
    """Solid Edge template files for the current environment. ONLINE (Teamcenter on): the TEAMCENTER-STORED
    templates (Solid Edge's local copy in the SEEC cache, source "teamcenter"), which new_part must use online.
    OFFLINE: the local template folder (source "local"). kind filters by part/assembly/draft/sheetmetal;
    Obsolete folders are skipped unless include_obsolete=true. The user chooses the template; there is no default."""
    try:
        tc = await _run(lambda app: environment.current(app) == environment.ONLINE, "list_templates")
    except ToolError:
        tc = False  # Solid Edge not reachable: show the local templates
    try:
        return templates.list_templates(kind, teamcenter=tc, include_obsolete=include_obsolete)
    except RuntimeError as e:
        raise ToolError(str(e)) from None

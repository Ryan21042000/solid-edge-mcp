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
    whether it is Teamcenter-managed (path under the SEEC cache), and which one is active. Also the
    environment (online / offline) with its rules and, online, saved_part_editing (whether the user already
    allowed editing saved parts in this Solid Edge session - allow_editing)."""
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
async def get_draft_info(document: str | None = None, include_background: bool = False,
                         include: list[str] | None = None, units: str = "mm", sheet: str | None = None,
                         find: str | list[str] | None = None) -> dict:
    """Drawing (.dft) overview: the working sheets (name, size mm, paper) with every drawing view (type,
    orientation, scale like '1:10', caption, box on the sheet in mm, up-to-date flag, linked model), the
    model links (flagged if Teamcenter-managed) and `out_of_date_views`. Background (title block) sheets
    are only listed with include_background=true; Solid Edge's internal sections are just counted.
    include adds, per working sheet: "dimensions" (id, value in `units` or degrees, text shown, prefix / suffix /
    override, style), "annotations" (texts, callouts, balloons, leaders: id, text, box), "blocks" (block
    occurrences + 2D lines / circles / arcs / fills / center lines: id, name, position), "edges" (per view, per
    body: edge count and the sides an edge pick can use); and "tables" (index, sheet, origin_mm, on_sheet - false = beside the paper, outside
    the drawing area -, header, cells), "sheets" (order,
    size, background, active). Item ids look like "dimension:20640" - pass them (with their fingerprint) to the
    edit / move / delete tools; re-read after deletes.
    sheet="<name>" lists ONE working sheet (its views, items and tables; the other names in
    other_sheets_not_listed): on a large drawing ask for the sheet and the include words the job needs only.
    find="METAL" (or a list of words) returns ONLY the dimensions, texts, callouts, block names and table rows that
    contain a word (upper / lower case ignored; table rows with their `row` number for set_table_cells) and the view
    names: the quickest read before a wording change. A block is found by its name, not the words drawn in it. include narrows what is searched.
    Read-only: never updates views, so it is safe on Teamcenter drawings. Report out-of-date views to
    the user; they update them in Solid Edge."""
    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        _require_type(doc, DRAFT_TYPES, "get_draft_info needs a drawing (.dft)")
        return draft.draft_info(doc, include_background, include, units, sheet, find)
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


# ---- selection + change detection (2026-12-01) ---------------------------------------
@mcp.tool(annotations=READ_ONLY)
async def get_selection(document: str | None = None, units: str = "mm") -> dict:
    """What the user has SELECTED in Solid Edge right now (read-only; any part, default the active one): each
    selected item (face, edge, body, body or feature in PathFinder) with the named design body it belongs to,
    its box (min / max), and for a face its area, middle point and normal. `bodies` = all bodies touched.
    Use it when the user says "this", "the selected one", "fix that face". Also reports changed_outside_server
    (see check_changes). units: "mm" or "in" for the coordinates."""
    from ..se import design, selection, watch

    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        out = selection.get_selection(doc, design._factor(units))
        out["units"] = units
        ch = watch.compare(app, doc.FullName)
        if ch:
            out["changed_outside_server"] = ch
        return out
    return await _run(job, "get_selection")


@mcp.tool(annotations=READ_ONLY)
async def check_changes(document: str, accept: bool = False) -> dict:
    """Has the part changed since THIS server last wrote to it (the user edited it in Solid Edge: bodies added,
    removed, moved or resized)? Call it before continuing work on a part the user may have touched. Returns
    `changes` ({} = none) with each changed body's volume change and new box (mm); `known` = false when the server
    has not written to this part in this session. accept=true makes the current state the new baseline (after
    you have taken the user's changes into account). Nothing in the document is changed."""
    from ..se import watch

    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        ch = watch.compare(app, doc.FullName)
        out = {"document": doc.FullName, "known": ch is not None, "changes": ch or {}}
        if accept:
            watch.remember(app, doc.FullName)
            out["accepted"] = True
        return out
    return await _run(job, "check_changes")


@mcp.tool(annotations=READ_ONLY)
async def measure(what: str, a: dict, b: dict | None = None, document: str | None = None, units: str = "mm") -> dict:
    """MEASURE (Inspect > Measure, read-only, any part). a and b are each ONE of:
      {"body": NAME} = the whole body;
      {"body": NAME, "side": "+z"} = its flat face on that side ("+x", "-x", "+y", "-y", "+z", "-z"): use this first;
      {"body": NAME, "at": [x, y, z]} = the face through that point. The point must lie ON the face: take the exact
        coordinate from bodies_now / list_bodies (e.g. the body's max z), a point inside the body finds nothing;
      {"point": [x, y, z]} = a bare point, only when BOTH a and b are points.
    what:
    "distance": minimum distance between a and b, + the closest points and dx/dy/dz. A point to a body does not
      exist: name the body's face there instead ({"body", "side"} or {"body", "at"}). Example, a screw head to a rail:
      a={"body": "SCREW", "side": "-z"}, b={"body": "RAIL", "side": "+z"};
    "angle": between two FLAT faces a and b (between the normals and between the planes);
    "area": a = a body (whole surface) or its face(s) (at = a list of points for several); no b;
    "length": of an edge: a = {"body": NAME, "at": [x, y, z]} with the point ON the edge -> length + end points; no b.
    units: "mm" / "in" (inputs and results; area in units2). Overall sizes: measure_bodies; overlaps / gaps:
    check_design."""
    from ..se import measure as se_measure

    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        _require_type(doc, PART_TYPES, "measure works on parts")
        return se_measure.measure(doc, what, a, b, units)
    return await _run(job, "measure")


@mcp.tool(annotations=READ_ONLY)
async def read_shape(body: str | None = None, document: str | None = None, units: str = "mm",
                     piece: int | None = None, new_name: str | None = None, to_origin: bool = False,
                     faces: bool = False) -> dict:
    """REVERSE ENGINEER a body: read its EXACT design from its faces and edges (never estimate sizes from a picture)
    and get ready-made steps to re-create it. Read-only; any open part, imported and construction bodies too.
    To copy a body: read_shape -> build_steps(steps_file=rebuild.steps_file, units="mm") in the target part ->
    compare_shapes(original, copy).
    Returns per different piece (a body may hold several; equal ones are reported once with their positions):
    - layers along `axis` (tilted: a direction), bottom to top: "straight" (outline(s) + openings, height), "turned" (profile =
      [radius, height, bulge]), "taper" (start and end outline). Outline points are [a, b] or [a, b, bulge] in the sketch
      plane's axes, exactly what sketch_from_points / revolve take (bulge = a true arc to the next point);
    - or stock + cuts (a simple block and what is taken off it), or a bent rod / tube (runs: straights and bends);
      joined_from = several of these joined; features = pads, pockets and so on found on top;
    - edge_rounds, edge_chamfers, holes (diameter, depth, through, counterbore / countersink parts, positions);
    - not_understood: faces that fit none of these (free-form skins, blends): recreate_shape copies those.
    explained_volume_pct compares the reading with the real volume: 100 = nothing missed.
    rebuild: complete (true = the steps make the whole body), left_out, steps_file. new_name names the new body;
    to_origin=true builds one piece standing on z = 0, centred on x = y = 0, else it lands at the original place.
    piece = only that piece of the list; faces=true adds every face with its exact data. units: "mm" or "in" for
    the returned numbers (the steps file is always mm)."""
    from ..se import shape_read

    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        _require_type(doc, PART_TYPES, "read_shape works on parts")
        return shape_read.read_shape(doc, body, units, piece, faces, new_name, to_origin)
    return await _run(job, "read_shape")


@mcp.tool(annotations=READ_ONLY)
async def section_outlines(at: list[float], plane: Any = "top", body: str | None = None, document: str | None = None,
                           points: int | None = None, tolerance: float | None = None, units: str = "mm") -> dict:
    """CUT THROUGH A BODY and measure the outline: what a sculpted body or a MESH (.stl, .obj, a scan) looks like at any height, as numbers for
    the modeling tools. Read-only; nothing is drawn or cut. The way to rebuild a shape recreate_shape can't.
    plane: top (outline points [a, b] = X, Y), front (X, Z), right (Y, Z); at = the places along its axis (Z / Y / X), up to 30 in one call. Or a
    tilted plane {"point": [x, y, z], "normal": [x, y, z]}, at = distances from it along the normal (0 = through the point).
    body: as in list_bodies, construction bodies too; needed when there are several.
    Returns per place the outlines, largest first, each with its box (min, max) and
    - circle: center, center_3d, diameter; or
    - outline: corners [a, b] or [a, b, bulge], lines and true arcs within `tolerance` (default 0.1 mm), as sketch_from_points / revolve take
      them; off = the largest distance from the real line;
    - with points = N (3-200): points_3d instead, N points at even distances, counter-clockwise from the right-hand side, alike in every cut:
      the sections of section_body.
    opening=true: the inside of it is empty (a hole, the inner side of a wall). closed=false: the body is an open shell.
    A turned part: one cut through its axis gives the profile; a bent bar: one cut along it gives the path (the middle of the two sides) and
    one across it the section. Don't cut exactly on a flat face; take a place just beside it."""
    from ..se import section
    return await _run(lambda app: section.section_outlines(_part(app, document), body, plane, at, points, tolerance, units), "section_outlines")


def _part(app: Any, document: str | None) -> Any:
    doc = resolve_document(app, document)
    _require_type(doc, PART_TYPES, "this works on parts")
    return doc


@mcp.tool(annotations=READ_ONLY)
async def compare_shapes(body_a: str | None = None, body_b: str | None = None, document_a: str | None = None,
                         document_b: str | None = None, units: str = "mm", piece_a: int | None = None,
                         piece_b: int | None = None, tolerance: float | None = None) -> dict:
    """Are two bodies the SAME solid? Compares every surface (kind, size, position, area), not just volume and box.
    Read-only; the bodies may be in different open parts, at different places, turned by 90 degrees or mirrored
    (reported as "opposite hand", same=false). Use it after re-creating a body, and to find what differs between two
    versions of a part: only_in_a / only_in_b / other_area list the differing surfaces with their position on a.
    document_* omitted = the active document. piece_a / piece_b: one piece of a body that holds several (numbers
    from read_shape). tolerance in `units` (default 0.01 mm)."""
    from ..se import shape_read

    def job(app: Any) -> dict:
        da, db = resolve_document(app, document_a), resolve_document(app, document_b)
        for d in (da, db):
            _require_type(d, PART_TYPES, "compare_shapes works on parts")
        return shape_read.compare_shapes(da, body_a, db, body_b, units, piece_a, piece_b, tolerance)
    return await _run(job, "compare_shapes")

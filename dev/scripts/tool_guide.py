"""Tool guide workbook: every Solid Edge MCP tool explained (Excel).

Run with the SYSTEM Python (it has openpyxl; the server venv does not):
    %LOCALAPPDATA%\\Programs\\Python\\Python311\\python.exe -I dev\\scripts\\tool_guide.py [out.xlsx]
It asks the server venv for the live tool list (names, parameters, types, defaults, full descriptions), adds the
plain-language texts below, and writes dev\\docs\\SE MCP Tool Guide.xlsx. Re-run after adding / changing tools: a tool
without a text below is still listed (marked "no plain text yet").
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
VENV_PY = ROOT / "solid-edge-mcp" / ".venv" / "Scripts" / "python.exe"
OUT = ROOT / "dev" / "docs" / "SE MCP Tool Guide.xlsx"

DUMP = r"""
import asyncio, json, sys
import solid_edge_mcp.server
from solid_edge_mcp import __version__
from solid_edge_mcp.app import mcp
async def main():
    tools = [t.model_dump(by_alias=True) for t in await mcp.list_tools()]
    mods = {n: t.fn.__module__.rsplit(".", 1)[-1] for n, t in mcp._tool_manager._tools.items()}
    for t in tools:
        t["_module"] = mods.get(t["name"], "?")
    print(json.dumps({"version": __version__, "tools": tools}, default=str))
asyncio.run(main())
"""

# ---- areas (code module -> name, what it covers), in the order a build uses them --------------------------------
AREAS = [
    ("info", "Read & inspect", "Look at Solid Edge, documents, selection, variables, properties, mass, features, "
                               "assemblies and drawings. Never change anything; work on Teamcenter files too."),
    ("view", "View & display", "Pictures of the model, turning the view, showing / hiding bodies, sketches and "
                               "3D dimensions. No geometry changes."),
    ("drawings", "Drawings", "A drawing for a saved part (template, part linked) and its standard views - top, "
                             "front, right and a shaded dimetric - scaled to fit the page."),
    ("drawing_edit", "Drawing editing", "Edit a drawing set: more views, detail dimensions, notes, callouts, "
                                        "balloons, center lines, blocks, 2D lines and fills, sheets, table cells, "
                                        "title-block properties, moving / deleting items, a picture of a sheet."),
    ("files", "Files, variables & permission", "Save / close / export scratch files, file properties, variables, "
                                               "and the one-time permission to edit saved Teamcenter parts."),
    ("shape3d", "Exact shapes & 3D files", "Open a STEP / SolidWorks file, read the exact design of a body, model it "
                                           "again natively and prove it by comparing."),
    ("soft", "Soft & curved shapes", "Cushions, pads, crowned faces, bars and tubes along a path, bodies through "
                                     "cross-sections."),
    ("bodies", "Bodies: create, edit, check", "New parts and named design bodies, boxes, tubes, in-place edits "
                                              "(Steering Wheel, Replace Face, lengths, stretch), mirror, pattern, rename, "
                                              "delete, measuring and the design check."),
    ("modify", "Modify: booleans, faces, materials, features", "Subtract / intersect / split bodies, face edits "
                                       "(offset, resize, delete, draft, thicken, Face Relate), materials and colors, "
                                       "coordinate systems, attributes, slots, grooves, variable rounds."),
    ("sketches", "Sketches & solid features", "Reference planes, sketch profiles, and the solid features made "
                                              "from them: extrude, loft, revolve, sweep."),
    ("builders", "Shape builders", "One-call builders for traced outlines (corners + radii), profile lofts and "
                                   "round rods."),
    ("trace", "Drawing tracing", "Read a free-form outline off a drawing picture (PDF page or image) into points "
                                 "for a smooth sketch. Works without Solid Edge."),
    ("finishing", "Finishing", "Rounds, chamfers and thin walls (shells)."),
    ("holes", "Holes & feature patterns", "Plain holes, real Hole features (counterbore, countersink), hole "
                                          "presets, patterns of features."),
    ("subdivision", "Subdivision (soft shapes)", "Cage modeling for soft, organic shapes (tub shells) and the "
                                                 "one-call soft block (cushions)."),
    ("surfacing", "Surfacing", "3D curves, surfaces through curves, and turning surfaces into solids or "
                               "shaping bodies with them."),
    ("batch", "Batch build", "Many tool calls in one call: the fast way to build a whole model."),
]
AREA_NAME = {m: n for m, n, _ in AREAS}
AREA_ORDER = [m for m, _, _ in AREAS]

# ---- what each tool changes and where it works ------------------------------------------------------------------
READ = "Read only"
VIEW = "View only (no geometry)"
PART = "Changes the part"
FILE = "File / session"
SETTINGS = "Server settings only"
ANY_DOC = "Both - any open document (Teamcenter too)"
MAY_CHANGE = "Both - parts the server may change (see Online vs Offline)"
OFFLINE = "Offline only - scratch files"

KIND = {
    "show_bodies": VIEW, "show_dimensions": VIEW, "show_sketches": VIEW, "rotate_view": VIEW,
    "allow_editing": FILE, "close_scratch": FILE, "export": FILE, "save_scratch": FILE, "set_file_property": FILE,
    "save_hole_setting": SETTINGS, "new_part": PART, "new_drawing": FILE, "add_drawing_views": FILE,
    "add_drawing_dimensions": FILE, "add_section_view": FILE, "add_detail_view": FILE, "set_view_bodies": FILE,
    "add_component_views": FILE,
    "add_drawing_view": FILE,
    "edit_drawing_view": FILE,
    "add_dimension": FILE,
    "edit_dimension": FILE,
    "add_annotation": FILE,
    "add_center_lines": FILE,
    "place_block": FILE,
    "draw_2d": FILE,
    "edit_sheets": FILE,
    "set_table_cells": FILE,
    "set_drawing_properties": FILE,
    "edit_callout_text": FILE,
    "open_from_teamcenter": FILE,
    "move_drawing_items": FILE,
    "delete_drawing_items": FILE,
}
WHERE = {
    "rotate_view": "Both - any open part / assembly (camera only)",
    "allow_editing": "Online only (Teamcenter on)",
    "close_scratch": OFFLINE, "save_scratch": OFFLINE, "set_file_property": OFFLINE,
    "export": "Offline only - any document that is not a Teamcenter file",
    "new_part": "Both - online: kept unsaved in memory; offline: saved at once in the scratch folder",
    "save_hole_setting": "Both - writes the server's own hole_settings.json (Solid Edge untouched)",
    "new_drawing": "Both - online: kept unsaved in memory; offline: saved at once in the scratch folder",
    "add_drawing_views": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "add_drawing_dimensions": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "add_section_view": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)", "add_detail_view": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)", "set_view_bodies": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)", "add_component_views": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "add_drawing_view": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "edit_drawing_view": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "add_dimension": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "edit_dimension": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "add_annotation": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "add_center_lines": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "place_block": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "draw_2d": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "edit_sheets": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "set_table_cells": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "set_drawing_properties": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "move_drawing_items": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "delete_drawing_items": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "edit_callout_text": "Both - drafts the server may change (a saved Teamcenter drawing after allow_editing)",
    "open_from_teamcenter": "Online only (Teamcenter on) - opens read-only, changes nothing in Teamcenter",
    "capture_drawing": "Both - any open drawing (sheet and zoom put back)",
    "measure_drawing": "Both - reads a PDF file only; Solid Edge not needed (pictures in <scratch>\\traces)",
    "trace_outline": "Both - reads a PDF / image file only; Solid Edge not needed (pictures in <scratch>\\traces)",
    "list_hole_settings": "Both", "list_surfaces": "Both - curves / surfaces made in this server session",
}

# ---- the closest Solid Edge command(s) for each tool (what the user would click to do the same by hand) ----------
SE_CMD: dict[str, str] = {
    # Read & inspect
    "get_session_info": "Title bar + View > Switch Windows (open documents)",
    "get_active_document": "File > Info > Properties",
    "get_file_properties": "File > Info > Properties (File Properties dialog)",
    "get_mass_properties": "Inspect > Physical Properties",
    "list_features": "PathFinder (feature tree)",
    "list_occurrences": "Assembly PathFinder",
    "list_variables": "Tools > Variables (Variable Table)",
    "get_variable": "Tools > Variables (Variable Table)",
    "list_templates": "File > New (template list)",
    "get_selection": "What is highlighted (Select tool / PathFinder)",
    "check_changes": "- (no SE command: compares with the server's last write)",
    "get_draft_info": "Draft PathFinder + sheet tabs + view / dimension properties",
    # View & display
    "capture_view": "File > Save As > Save As Image",
    "rotate_view": "View > Orient > Rotate (or middle-mouse drag)",
    "show_bodies": "PathFinder > Design Bodies: Show / Hide (eye icon)",
    "show_dimensions": "PathFinder > PMI > Dimensions: Show / Hide",
    "show_sketches": "PathFinder > Sketches: Show / Hide",
    # Drawings
    "new_drawing": "File > New > Create Drawing (from the part)",
    "add_drawing_views": "Home > Drawing Views > View Wizard",
    "add_drawing_dimensions": "Home > Dimension > Smart Dimension / Distance Between (overall)",
    "add_section_view": "Home > Drawing Views > Cutting Plane + Section",
    "add_detail_view": "Home > Drawing Views > Detail",
    "set_view_bodies": "Drawing View Properties > Display (show / hide bodies)",
    "add_component_views": "New sheet tab + View Wizard with chosen bodies",
    # Drawing editing
    "add_drawing_view": "Home > Drawing Views > Principal / Auxiliary / Detail",
    "edit_drawing_view": "Drawing View Properties / view command bar (scale, style)",
    "add_dimension": "Home > Dimension > Smart Dimension / Distance Between / Angle Between",
    "edit_dimension": "Select dimension > command bar / Properties",
    "add_annotation": "Home > Annotation > Callout / Balloon / Leader / Text",
    "add_center_lines": "Home > Annotation > Center Line / Center Mark / Bolt Hole Circle",
    "place_block": "Library > Blocks: drag a block onto the sheet",
    "draw_2d": "Sketching > Line / Rectangle / Circle / Fill",
    "edit_sheets": "Sheet tabs: Insert / Rename / Delete / Reorder; Sheet Setup",
    "set_table_cells": "Table: edit cells (Table Properties)",
    "set_drawing_properties": "File > Info > Properties",
    "capture_drawing": "File > Save As > Save As Image",
    "measure_drawing": "(none: a scale ruler on the print)",
    "trace_outline": "(none: tracing a picture by hand with sketch splines)",
    "move_drawing_items": "Select + drag (Home > Draw > Move)",
    "delete_drawing_items": "Select + Delete",
    # Files, variables & permission
    "allow_editing": "- (server permission; Teamcenter check-out stays yours)",
    "close_scratch": "File > Close",
    "save_scratch": "File > Save",
    "export": "File > Save As (STEP, Parasolid, PDF, ...)",
    "set_file_property": "File > Info > Properties > Custom",
    "set_variable": "Tools > Variables: edit Value / Formula",
    # Bodies
    "new_part": "File > New > Part template",
    "add_body": "PathFinder > Design Bodies > Add Body",
    "add_panel": "Sketch Rectangle + Extrude (Home > Solids)",
    "add_panels": "Add Body + Rectangle + Extrude, repeated",
    "add_hollow_profile": "Two rectangles + Extrude (hollow tube)",
    "check_design": "Inspect > Measure + interference check",
    "delete_body": "PathFinder > Design Body > Delete",
    "edit_body": "Steering Wheel / live 3D dimension edit",
    "list_bodies": "PathFinder > Design Bodies",
    "measure_bodies": "Inspect > Range Box / Measure Distance",
    "mirror_body": "Home > Pattern > Mirror (body)",
    "mirror_part": "Part Copy with a mirror plane",
    "add_bar": "Home > Solids > Sweep / Loft",
    "section_body": "Home > Solids > Loft",
    "dome_face": "Surfacing > Replace Face with a new surface",
    "pad_face": "Thicken + Surfacing",
    "cut_boxes": "Home > Solids > Cut",
    "read_shape": "(none: measuring every face by hand)",
    "compare_shapes": "(none: Inspect > Measure, face by face)",
    "section_outlines": "View > Set Planes + Inspect > Measure",
    "recreate_shape": "(none: modelling it again by hand)",
    "open_3d_file": "File > Open",
    "import_mesh": "(none: File > Open keeps the triangles)",
    "spline_surface": "(none)",
    "read_pdf": "(none: a PDF viewer)",
    "move_faces": "Steering Wheel (select faces, drag or type)",
    "pattern_body": "Home > Pattern > Rectangular Pattern (body)",
    "rename_body": "PathFinder > Design Body > Rename",
    "replace_face": "Surfacing > Replace Face",
    "set_length": "Click the live 3D dimension and type a value",
    "stretch": "Box-select end faces + Steering Wheel drag",
    "union": "Home > Solids > Boolean > Union",
    # Shape builders
    "add_rod": "Sketch Circle + Extrude (or Sweep along a line)",
    "profile_body": "Sketch Lines + Fillets + Extrude",
    "profile_loft": "Profiles on planes + Loft",
    "sketch_profile": "Sketching > Line + Fillet",
    # Sketches & solid features
    "add_plane": "Home > Planes > Coincident / Angled Plane",
    "extrude": "Home > Solids > Extrude",
    "loft": "Home > Solids > Loft",
    "revolve": "Home > Solids > Revolve",
    "sketch_circle": "Sketching > Circle by Center",
    "sketch_from_points": "Sketching > Line (closed)",
    "sketch_rectangle": "Sketching > Rectangle by 2 Points",
    "sweep": "Home > Solids > Sweep",
    # Finishing
    "add_chamfer": "Home > Solids > Chamfer (equal / unequal setbacks)",
    "add_round": "Home > Solids > Round",
    "thin_wall": "Home > Solids > Thin Wall",
    # Holes & feature patterns
    "add_hole_feature": "Home > Solids > Hole",
    "add_holes": "Sketch Circles + Extrude cut",
    "list_hole_settings": "Hole Options > saved settings list",
    "save_hole_setting": "Hole Options > Save settings (server's own file)",
    "pattern_features": "Home > Pattern > Rectangular / Circular Pattern",
    # Subdivision
    "subd_start": "Surfacing > Subdivision (start with a box cage)",
    "subd_points": "(reads the cage, nothing to click)",
    "subd_place": "Subdivision > Align Vertices to Curve / Steering Wheel, point by point",
    "subd_edit": "Subdivision > Scale, Offset, Delete, Fill, Bridge",
    "subd_fit": "(no command: wraps a cage onto a body)",
    "subd_loop_cut": "Subdivision > Insert Loop",
    "subd_move": "Subdivision > Steering Wheel move on the cage",
    "subd_crease": "Subdivision > Crease / edge weight",
    "subd_finish": "Subdivision > Finish (Close)",
    "soft_block": "Extrude + crowned faces + rounds in one",
    # Surfacing
    "curve_3d": "Surfacing > Keypoint Curve",
    "cross_curve": "Surfacing > Cross Curve",
    "surface_patch": "Surfacing > Bounded / BlueSurf",
    "extrude_surface": "Surfacing > Extruded (surface)",
    "skin_surface": "Surfacing > BlueSurf",
    "surfaces_to_solid": "Surfacing > Stitched Surface (create solid)",
    "cut_with_surface": "Surfacing > Split / Trim with a surface",
    "list_surfaces": "PathFinder > Constructions",
    # 1.0.0 part commands
    "subtract": "Home > Solids > Boolean > Subtract",
    "intersect": "Home > Solids > Boolean > Intersect",
    "split_body": "Home > Solids > Split",
    "scale_body": "Home > Modify > Scale Body",
    "offset_faces": "Home > Modify > Offset Face",
    "resize_hole": "Home > Modify > Resize Hole",
    "resize_rounds": "Home > Modify > Resize Rounds",
    "delete_faces": "Home > Modify > Delete Faces / Delete Holes / Delete Rounds",
    "add_draft": "Home > Solids > Draft",
    "thicken": "Home > Solids > Thicken",
    "align_faces": "Home > Modify > Face Relate (coplanar / offset / parallel / perpendicular / concentric)",
    "toggle_construction": "PathFinder > Toggle Design / Construction",
    "list_materials": "Home > Style > Material Table (list)",
    "set_material": "Home > Style > Material Table > Apply to Model",
    "set_color": "View > Style > Part Painter",
    "measure": "Inspect > Measure > Distance / Angle / Area / Length",
    "add_coordinate_system": "Home > Planes > Coordinate System",
    "set_attributes": "Tools > Attributes (add / edit)",
    "get_attributes": "Tools > Attributes (view)",
    "sketch_shape": "Sketching > Polygon / Ellipse",
    "add_slot": "Home > Solids > Slot",
    "add_groove": "Home > Solids > Lip (groove)",
    "add_variable_round": "Home > Solids > Round > Variable Radius",
    "revolve_surface": "Surfacing > Revolved (surface)",
    "copy_surface": "Surfacing > Copy Surface",
    "edit_callout_text": "Double-click a callout > Callout Text",
    "open_from_teamcenter": "File > Open from Teamcenter (search by item ID)",
    # Batch, support
    "build_steps": "- (many commands in a row)",
    "report_issue": "- (server only)",
}

# ---- plain texts: what it does | when to use it / tips | what you get back | you could say | Claude calls --------
T: dict[str, tuple[str, str, str, str, str]] = {
    "measure_drawing": (
        "Measures what a PDF drawing doesn't dimension: finds the view's scale from its dimensions and returns the lines, tangent arcs and "
        "curves of that view in inches or mm, with a picture that carries a ruler and numbered curves.",
        "Crowns of cushions, corner radii, how far a leg leans, a back's side profile, positions nobody dimensioned. A dimension on the "
        "drawing always wins. Not for scans: they have no lines.",
        "scale + the dimensions that agree, line types, curves as arcs, upright / level / slanted lines, crossings at given positions",
        "\"How thick is the back cushion in the side view, and how high is its crown?\"",
        "measure_drawing(source=\"C:\\\\Specs\\\\chair.pdf\", region=[0.45, 0.4, 0.72, 0.78], zero=\"left bottom\", at_x=[2, 6, 12])"),
    "trace_outline": (
        "Traces ONE closed free-form outline in a drawing (PDF page, vector or scanned, or a PNG / JPG) and returns "
        "points in inches or mm, scaled from the drawn overall dimensions, plus a picture of the trace on the "
        "drawing. Without a region it shows the page with a grid to pick the region from.",
        "Organic / curved outlines (pebble, kidney or stone shapes, curved panels) that corners + radii can't "
        "describe. Rotated views, two touching shapes and an outline running behind another shape (dashed) work too.",
        "points, size, area, fit error, warnings, the overlay picture",
        "\"Trace the top outline on page 2 of this spec; it's 64 3/4 x 36.\"",
        "trace_outline(source=\"C:\\\\Specs\\\\spec.pdf\", page=2, region=[0.04, 0.06, 0.33, 0.38], width=64.75, height=36)"),
    "report_issue": (
        "Saves a problem report (what went wrong, the failing tool, its arguments and raw error, versions, recent "
        "log lines) as one file in the server's reports folder.",
        "When a tool misbehaves. The chat panel's Report a problem button zips the reports for the developer.",
        "the report file's path",
        "\"Report that the stretch went wrong.\"",
        "report_issue(summary=\"stretch moved the wrong faces\", tool=\"stretch\")"),
    "add_drawing_view": (
        "Adds ONE drawing view: a view of the part in any orientation, an auxiliary view folded from an edge, or a rectangular detail. Finds free room like sections.",
        "When the standard views are not enough (a back or left view, a true-size slanted face, a square detail).",
        "the new view, caption, sheet, scale, box, views moved",
        "\"Add a back view at the same scale.\"",
        "add_drawing_view(draft=\"Draft3\", kind=\"part\", orientation=\"back\")"),
    "edit_drawing_view": (
        "Changes one view: scale, shading (off / color / gray), caption, lock, hidden edges, moves it to another sheet, or deletes it (its details go too).",
        "To tidy a view after placing it, or to remove one.",
        "what changed, the view's new box (or what was deleted)",
        "\"Shade the dimetric in gray and lock it.\"",
        "edit_drawing_view(draft=\"Draft3\", view=\"dimetric\", shading=\"gray\", lock=true)"),
    "add_dimension": (
        "Adds ONE dimension between view edges picked by body + side (e.g. the LEG's left edge) or by a model position: distance, length, angle, radius, diameter; style, text scale, round-off, prefix / suffix / override, offset outside the view.",
        "Detail dimensions after the overall ones. get_draft_info(include=[\"edges\"]) shows which body sides can be picked.",
        "its id + fingerprint, value, text, edges used",
        "\"Dimension the gap between the two legs.\"",
        "add_dimension(draft=\"Draft3\", view=\"front\", kind=\"distance\", edges=[{\"body\": \"LEG\", \"side\": \"right\"}, {\"body\": \"LEG 2\", \"side\": \"left\"}], offset=10)"),
    "edit_dimension": (
        "Changes one existing dimension: prefix, suffix, override text, text scale, round-off, or moves it further out. A new style needs delete + add again (Solid Edge limit).",
        "For \"(2X)\", \"TYP.\" or a cleaner position.",
        "the dimension's texts and value after the change",
        "\"Add (2X) in front of that dimension.\"",
        "edit_dimension(draft=\"Draft3\", item=\"dimension:20640\", prefix=\"(2X) \")"),
    "add_annotation": (
        "Adds a text box, or a callout / balloon / leader pointing at an edge picked by body + side.",
        "Notes, material callouts, item balloons.",
        "its id, text shown, the edge used",
        "\"Put a callout on the top: 3/4 STONE TOP.\"",
        "add_annotation(draft=\"Draft3\", kind=\"callout\", text=\"3/4 STONE TOP\", view=\"front\", edge={\"body\": \"STONE\", \"side\": \"top\"})"),
    "add_center_lines": (
        "Adds a center line between two edges, center marks on every circle of a view, or one center mark at a model position.",
        "Legs, holes, symmetric parts.",
        "the ids made",
        "\"Center lines on the legs.\"",
        "add_center_lines(draft=\"Draft3\", view=\"front\", between=[{\"body\": \"LEG\", \"side\": \"left\"}, {\"body\": \"LEG\", \"side\": \"right\"}])"),
    "place_block": (
        "Places a block (symbol, label) of the drawing or of a block library drawing (only read) on the sheet or inside a view; scale and rotation.",
        "Grain arrows, labels, standard symbols.",
        "its id, the blocks imported from the library",
        "\"Place the grain arrow on the top view.\"",
        "place_block(draft=\"Draft3\", block=\"GRAIN\", view=\"top\", at=[300, 200], scale=0.5)"),
    "draw_2d": (
        "Draws lines, rectangles, polylines, circles and arcs on the sheet or inside a view, with a line type, width and an optional fill.",
        "Break lines, phantom outlines, hatched areas.",
        "the ids made, fill area",
        "\"Draw a phantom rectangle around the drawer.\"",
        "draw_2d(draft=\"Draft3\", view=\"front\", shapes=[{\"type\": \"rect\", \"points\": [[0, 0], [500, 200]], \"style\": \"Phantom\"}])"),
    "edit_sheets": (
        "Adds, renames, deletes, activates or reorders working sheets (background sheets untouched).",
        "A new sheet for sections or components, or tidying the sheet order.",
        "the sheet order and active sheet",
        "\"Add a sheet called DETAILS after the others.\"",
        "edit_sheets(draft=\"Draft3\", action=\"add\", name=\"DETAILS\")"),
    "set_table_cells": (
        "Writes cells of a table in the drawing (and can add rows first).",
        "Material or revision tables.",
        "the values written, rows added",
        "\"Fill the first material row with WALNUT.\"",
        "set_table_cells(draft=\"Draft3\", table=1, cells=[{\"row\": 1, \"col\": 1, \"value\": \"WALNUT\"}])"),
    "set_drawing_properties": (
        "Sets existing properties of the drawing (what the title block shows), in memory only.",
        "Title block fields. Never saved by the server.",
        "the properties set, any that failed",
        "\"Set the title to NIGHTSTAND.\"",
        "set_drawing_properties(draft=\"Draft3\", properties={\"Title\": \"NIGHTSTAND\"})"),
    "capture_drawing": (
        "Takes a picture of a whole drawing sheet; your active sheet and zoom are put back.",
        "Let Claude look at the drawing after edits.",
        "the picture + its path, what was restored",
        "\"Show me sheet 2.\"",
        "capture_drawing(draft=\"Draft3\", sheet=\"SECTION VIEWS\")"),
    "move_drawing_items": (
        "Moves dimensions, notes, callouts, blocks, 2D items by a distance (ids from get_draft_info).",
        "Clearing overlaps. Dimensions move across their line only.",
        "items moved / not moved",
        "\"Move that note 10 mm right.\"",
        "move_drawing_items(draft=\"Draft3\", items=[\"text:22586\"], dx=10, dy=0)"),
    "delete_drawing_items": (
        "Deletes dimensions, notes, callouts, blocks, 2D items by id; checks every id first.",
        "Undoing an annotation or clearing a sheet.",
        "the ids deleted",
        "\"Delete those two dimensions.\"",
        "delete_drawing_items(draft=\"Draft3\", items=[\"dimension:20640\", \"dimension:20641\"])"),
    # Read & inspect
    "get_session_info": (
        "Lists Solid Edge's version and every open document (name, path, type, read-only / unsaved flags, "
        "Teamcenter file or not, which one is active), whether Teamcenter is on (online / offline) with the rules "
        "of that mode, and - online - whether you already allowed editing saved parts this Solid Edge session.",
        "First call of almost every job: tells Claude the mode and which documents it may change "
        "(server_may_modify per document).",
        "version, caption, environment + rules, saved_part_editing (online), documents[]",
        "\"What do I have open?\" / \"Is Teamcenter on?\"",
        "get_session_info()"),
    "get_active_document": (
        "Details of one open document (default: the active one): name, path, type, display units, modeling "
        "mode (synchronous / ordered), unsaved and read-only flags, Teamcenter status and versions.",
        "Before working in a part: check its units, mode and whether the server may change it.",
        "the document's details incl. units, modeling mode, versions",
        "\"What part is this and what units is it in?\"",
        "get_active_document()"),
    "check_changes": (
        "Tells whether you changed a part in Solid Edge since the server's last edit to it: bodies added, "
        "removed, moved or resized, with each body's volume change and new box.",
        "Before Claude carries on with a part you may have edited by hand. accept=true makes your version the "
        "new starting point. Changes nothing in the part.",
        "changes ({} = none) per body; known=false if the server has not edited this part yet",
        "\"I moved the top panel by hand - carry on from there.\"",
        "check_changes(document=\"Part4\", accept=true)"),
    "get_selection": (
        "Reads what you have selected in Solid Edge right now (faces, edges, bodies, PathFinder items) and the "
        "named body each belongs to, with its box; for a face also its area, middle point and normal.",
        "Whenever you say \"this\", \"that face\", \"the selected body\": select it in Solid Edge, then ask.",
        "items[] (type, body, box, face area / middle / normal), bodies touched, changed_outside_server",
        "\"Make this face 20 mm longer.\" (face selected)",
        "get_selection(units=\"mm\")"),
    "list_variables": (
        "Lists the variables from Solid Edge's Variable Table: name, value (mm / deg), unit, formula, display "
        "text and whether exposed; optionally the driving dimensions and the mass-property variables.",
        "To see what drives a part before changing a size by variable. name_filter takes wildcards (W*).",
        "variables[] (name, value, unit, formula, display, exposed)",
        "\"Which variables in this part start with W?\"",
        "list_variables(name_filter=\"W*\", include_dimensions=true)"),
    "get_variable": (
        "One variable or dimension by name: value (mm / deg), unit, formula and display string.",
        "A quick check of one value.",
        "name, value, unit, formula, display",
        "\"What is Width set to?\"",
        "get_variable(name=\"Width\")"),
    "get_file_properties": (
        "All file properties of a document: Summary (title, author ...), Project (Document Number, Revision, "
        "Project Name), Custom, material (MechanicalModeling) and the other sets.",
        "Reading part numbers, revisions or custom properties. Read only: safe on Teamcenter files.",
        "every property set with its properties and values",
        "\"What revision and document number does this file have?\"",
        "get_file_properties()"),
    "get_mass_properties": (
        "Mass, volume, surface area, density, centre of mass and bounding box of a part, sheet-metal part or "
        "assembly - the values STORED in the file.",
        "Weight / volume checks. It never recomputes (that would count as a change), so it also says whether the "
        "stored values are up to date.",
        "mass kg, volume mm3, area mm2, density kg/m3, centre of mass, box, status up_to_date / out_of_date",
        "\"How heavy is this part?\"",
        "get_mass_properties()"),
    "list_features": (
        "The part's feature tree in PathFinder order: each feature's name, type and status (ok / failed / "
        "warned / suppressed / rolled back), plus the part's modeling mode.",
        "Finding failed features, or the feature names to pattern.",
        "features[] (name, type, status, suppressed), modeling mode",
        "\"Are there any failed features in this part?\"",
        "list_features()"),
    "list_occurrences": (
        "An assembly's component tree: each component's name, file, quantity, sub-assembly flag, visibility, BOM "
        "/ reference flags, status, position and rotation; plus a flat quantity roll-up per file.",
        "Checking what is in an assembly and how many (a quick BOM). rollup_bom leaves out BOM-excluded and "
        "reference parts.",
        "occurrence tree, rollup, rollup_bom",
        "\"How many of each part are in this assembly?\"",
        "list_occurrences(recursive=true, max_depth=5)"),
    "get_draft_info": (
        "Overview of a drawing (.dft): working sheets (name, size, paper) with every drawing view (type, "
        "orientation, scale, caption, position, up-to-date flag, linked model), the model links and the "
        "out-of-date views.",
        "Checking a drawing before printing or release. It never updates views, so it is safe on Teamcenter "
        "drawings; you update out-of-date views in Solid Edge.",
        "sheets[] with views[], model links (Teamcenter flagged), out_of_date_views",
        "\"Which views on this drawing are out of date?\"",
        "get_draft_info()"),
    "new_drawing": (
        "Creates a drawing for a SAVED part from a drawing template and links the part - unless the part already "
        "has one (an open drawing that links it, or a .dft with its name beside it): then it names that one.",
        "Starting the drawing of a part (your default template is CompanyDraft). Online the drawing stays unsaved: "
        "you save it into Teamcenter. Save a new part first (a drawing links to a file).",
        "document (drawing name / path), template, part, sheets; or existing_drawing",
        "\"Make a drawing for this part.\"",
        "new_drawing(template=\"CompanyDraft.dft\")"),
    "add_drawing_views": (
        "Places top, front and right views (third angle) and a shaded dimetric of the linked part on a drawing "
        "sheet, scaled to fit the free area beside the title block and clear of tables.",
        "Right after new_drawing, or on a drawing whose sheet is still empty. It refuses if views are already in "
        "the way. Dimensions, sections and notes stay your hand work.",
        "sheet, scale (e.g. 1:7.4), each view's box on the sheet, outside_area",
        "\"Add the standard views.\"",
        "add_drawing_views(draft=\"Draft3\")"),
    "add_drawing_dimensions": (
        "Adds the overall width and height to the front view and the depth to the right (or top) view, in the "
        "dimension style, text scale and round-off you give; skips dimensions already on the sheet.",
        "Right after add_drawing_views. Detail dimensions, sections and notes stay your hand work.",
        "each dimension's value (mm, in), its text, style and text scale; skipped / missing ones",
        "\"Put the overall dimensions on.\"",
        "add_drawing_dimensions(draft=\"Draft3\", style=\"Standard\", text_scale=1.5, round_off=\"1/64\")"),
    "add_section_view": (
        "Adds a section view through a drawing view: a vertical or horizontal cut at a position in the part's own "
        "size (default the middle), looking either way, on the same sheet or another sheet. Finds free room; if "
        "there is none, slides the other views over and only then shrinks them (gaps kept), and says what moved.",
        "After the standard views, for a section A-A; put it on a sections sheet with target_sheet.",
        "the new view, its caption (SECTION A-A), sheet, scale, box, outline size, views moved",
        "\"Cut a section through the middle of the front view onto the SECTION VIEWS sheet.\"",
        "add_section_view(draft=\"Draft3\", view=\"front\", target_sheet=\"SECTION VIEWS\")"),
    "add_detail_view": (
        "Adds an enlarged detail of a circle on a drawing view (also of a section): centre and radius in the "
        "part's own size, default 4x the view's scale. Finds room the same way as sections; refuses without "
        "changing anything when even half-scale views leave no room.",
        "For a corner, joint or edge profile that is too small in the main views.",
        "the new view, its caption (DETAIL B), sheet, scale, box, views moved / rescaled",
        "\"Detail the top corner of section A-A.\"",
        "add_detail_view(draft=\"Draft3\", view=\"DrawingView 12\", at=[20, 1700], radius=60)"),
    "set_view_bodies": (
        "Shows or hides bodies of a multi-body part in ONE drawing view; the part and the other views are not "
        "changed.",
        "To show a single component in a view, or hide one that clutters it.",
        "bodies shown / hidden, the view's new box",
        "\"Show only the glass in that section.\"",
        "set_view_bodies(draft=\"Draft3\", view=\"front\", only=[\"GLASS\"])"),
    "add_component_views": (
        "Adds a new sheet (a component page) with views of chosen bodies only, laid out and scaled to fit the "
        "page like add_drawing_views; the other bodies are hidden in those views, the part is not changed.",
        "For a part that ships as separate components (e.g. a stone top) drawn on its own page.",
        "the new sheet, scale, each view's box, bodies shown",
        "\"Make a page for the stone top.\"",
        "add_component_views(draft=\"Draft3\", bodies=[\"STONE TOP\"])"),
    "list_templates": (
        "Lists Solid Edge template files for the current mode: the Teamcenter-stored templates when online, the "
        "local template folder when offline; filter by part / assembly / draft / sheet metal.",
        "Before new_part, to pick the template (your default is CompanyPart).",
        "templates[] (name, path, kind, source teamcenter / local)",
        "\"Which part templates can I use?\"",
        "list_templates(kind=\"part\")"),
    # View & display
    "capture_view": (
        "Takes a picture (PNG) of a document's window so Claude can SEE the model: the current view or iso / "
        "front / top / right / left / back / bottom / dimetric / trimetric. Your camera is put back afterwards.",
        "Checking shape and look after a build, comparing with a drawing.",
        "the picture + its file in the scratch folder",
        "\"Show me the part from the front.\"",
        "capture_view(view=\"front\", fit=true)"),
    "rotate_view": (
        "Turns the view (camera only, like dragging with the middle mouse button) about the screen or a model "
        "axis, optionally from a standard view first, and LEAVES it there; can return a picture.",
        "Looking at the model from the angle you ask for. Changes no geometry; any part or assembly.",
        "the new view (+ picture when capture=true)",
        "\"Turn the model 30 degrees to the left.\"",
        "rotate_view(angle_deg=30, axis=\"screen_up\")"),
    "show_bodies": (
        "Shows or hides design bodies (like the eye icon in PathFinder); only=true isolates the named bodies.",
        "Looking at one body alone. Show everything again afterwards: hidden bodies are skipped by "
        "measure_bodies and invisible to you.",
        "visible / hidden body names",
        "\"Show only the SEAT FRAME.\"",
        "show_bodies(document=\"Part4\", bodies=[\"SEAT FRAME\"], only=true)"),
    "show_dimensions": (
        "Shows or hides the blue synchronous 3D dimensions of a part (hidden automatically after add_panel / "
        "add_panels).",
        "Clearing clutter, or showing the live dimensions to edit by hand.",
        "the new state",
        "\"Hide the 3D dimensions.\"",
        "show_dimensions(document=\"Part4\", visible=false)"),
    "show_sketches": (
        "Shows or hides all sketch profiles of a part (display only).",
        "End of a build, so leftover outlines (e.g. from a failed cut) don't stay on screen.",
        "the new state",
        "\"Hide the sketches.\"",
        "show_sketches(document=\"Part4\", visible=false)"),
    # Files, variables & permission
    "allow_editing": (
        "Teamcenter mode only. Once you ask for a change to a SAVED part you have checked out, the modeling tools may change it "
        "- every such part, in every chat, until Solid Edge closes. Changes stay in memory; you save and check "
        "in. allow=false withdraws the permission.",
        "When Claude should edit an existing Teamcenter part. Your request is the permission: Claude calls it "
        "itself, no question. A part not checked out (read-only) is still refused.",
        "allowed, scope, granted_at; document_problem if the named part can't be edited yet",
        "\"Edit PARTNO: lengthen the top by 2 in.\" (Claude calls allow_editing, then edits)",
        "allow_editing(confirm=\"EDIT SAVED PARTS\", document=\"PARTNO.par\")"),
    "set_variable": (
        "Sets a variable or dimension to a value (mm / deg) or a formula, or creates a new variable; returns "
        "before / after.",
        "Driving a size by variable. In formulas write units ('18 mm'): plain numbers use the document's units "
        "(often inches).",
        "before / after value",
        "\"Set Width to 900 mm.\"",
        "set_variable(document=\"Part4\", name=\"Width\", value=900)"),
    "set_file_property": (
        "Sets a file property (default set Custom, created if missing; Summary / Project properties can be "
        "changed too); returns before / after.",
        "Filling in properties on scratch files. Offline only: online, Teamcenter properties are yours.",
        "before / after",
        "\"Set the custom property FINISH to WALNUT.\"",
        "set_file_property(document=\"C:\\SE_MCP_Scratch\\...\\part.par\", name=\"FINISH\", value=\"WALNUT\")"),
    "save_scratch": (
        "Saves a scratch document in place (it lives in the scratch folder, so nothing else is touched).",
        "Keeping a scratch build. Offline only: online you save into Teamcenter yourself.",
        "the saved path",
        "\"Save the scratch part.\"",
        "save_scratch(document=\"C:\\SE_MCP_Scratch\\...\\part.par\")"),
    "close_scratch": (
        "Closes a scratch document; save=false (default) discards unsaved changes without a prompt.",
        "Cleaning up after tests (Solid Edge slows down with many open parts). Offline only.",
        "the closed document",
        "\"Close the test part without saving.\"",
        "close_scratch(document=\"C:\\SE_MCP_Scratch\\...\\part.par\", save=false)"),
    "export": (
        "Exports a COPY of an open document into C:\\SE_MCP_Scratch\\exports: parts / assemblies to STEP, X_T, "
        "STL, IGES; drawings to PDF, DXF, DWG. Never overwrites; the open document is not changed.",
        "Sending geometry to someone or another program. Offline only; not on Teamcenter documents.",
        "export path, document_unchanged",
        "\"Export this part as STEP.\"",
        "export(document=\"C:\\SE_MCP_Scratch\\...\\part.par\", format=\"step\")"),
    # Bodies
    "new_part": (
        "Creates a new synchronous part from a template. Offline it is saved at once in the scratch folder "
        "(returns the path); online it stays unsaved in memory (returns its name, e.g. Part4) and you save it "
        "into Teamcenter.",
        "Start of a new model. Without a template it returns the list to choose from (your default: CompanyPart). "
        "A new part you opened yourself can be used instead.",
        "document (path or name) to pass to every following tool",
        "\"Start a new part from CompanyPart.\"",
        "new_part(template=\"CompanyPart.par\")"),
    "add_body": (
        "Starts a new named design body, like clicking Add Body and typing the name; its first geometry "
        "(add_panel, or a sketch + extrude) creates it.",
        "Before building each separately named piece. Names come from you / the drawing / the BOM.",
        "the body name, ready for geometry",
        "\"Add a body called LEG FL.\"",
        "add_body(document=\"Part4\", name=\"LEG FL\")"),
    "add_panel": (
        "Makes the body just started with add_body a box: corner at (x, y, z), extending +X by width, +Y by "
        "depth, +Z by height (mm).",
        "One rectangular plate, block or bar. For several boxes use add_panels (one call).",
        "volume, box, placement_check",
        "\"Make it a 600 x 400 x 18 box at the origin.\"",
        "add_panel(document=\"Part4\", x_mm=0, y_mm=0, z_mm=0, width_mm=600, depth_mm=400, height_mm=18)"),
    "add_panels": (
        "Builds a whole list of named box bodies in ONE call (mm or inches); checks each one's volume and "
        "position, real overlaps between ALL bodies and the overall size. Live dimensions are hidden after.",
        "Casegoods, frames, anything made of rectangular pieces - the fastest way. Stops at the first failure "
        "and says which panels were built.",
        "per-panel check, overlaps, envelope",
        "\"Add a 600 x 400 x 18 mm panel named TOP at z = 732.\"",
        "add_panels(document=\"Part4\", panels=[{\"name\": \"TOP\", \"x\": -300, \"y\": -200, \"z\": 732, "
        "\"width\": 600, \"depth\": 400, \"height\": 18}])"),
    "add_hollow_profile": (
        "A hollow rectangular section along x, y or z: ONE tube body (outer minus inner, wall thickness, optional "
        "corner radius) or FOUR separate board bodies (<name> FRONT / BACK / LEFT / RIGHT / TOP / BOTTOM).",
        "Rectangular tubing, or a box section made of four boards.",
        "per-body check vs the expected box + exact volume, other_bodies_changed (must be empty)",
        "\"Add a 2 x 1 in steel tube with a 1/16 in wall, 30 in long along X.\"",
        "add_hollow_profile(document=\"Part4\", name=\"RAIL\", kind=\"tube\", axis=\"x\", origin=[0, 0, 0], "
        "size=[30, 2, 1], wall=0.0625, units=\"in\")"),
    "edit_body": (
        "Changes an existing body IN PLACE (synchronous face moves): move it by [dx, dy, dz], or set any side of "
        "its box to a new position so it grows or shrinks on that side. Other bodies stay untouched.",
        "Correcting a size or position instead of rebuilding. Flat sides only (a curved side can't be resized).",
        "before / after box, steps, check ok / MISMATCH, other_bodies_changed",
        "\"Raise the bottom of SHELF to 4 in.\"",
        "edit_body(document=\"Part4\", body=\"SHELF\", new_min=[null, null, 4.0], units=\"in\")"),
    "set_length": (
        "Lengthens or shortens a body along an axis, like dragging its end face: the end, the start, or both "
        "ends (symmetric) move. Works on panels, round bars and tubes.",
        "\"Make the rail 1200 long\", keeping one end where it is. Touching bodies (caps) don't follow.",
        "length before / after, check, other_bodies_changed",
        "\"Make the stretcher 1200 mm long, keep the left end.\"",
        "set_length(document=\"Part4\", body=\"STRETCHER\", length=1200, axis=\"x\", grow=\"end\")"),
    "move_faces": (
        "The Steering Wheel: move or rotate a face, a hole or a whole body in any direction or about any axis. "
        "Pick it by your selection, by side (\"top\", \"+x\" ...), by a point on it (at), or the whole body; "
        "copy_name copies the body instead. Neighbouring faces follow (extend / trim, tip or lift).",
        "Tilts, tapers, splays, moving a hole, shifting, turning or copying a body - never rebuild for that. To "
        "stop AT another face, use replace_face.",
        "before / after, check ok / MISMATCH / NO CHANGE, other_bodies_changed",
        "\"Tilt this face 10 degrees about its bottom edge.\"",
        "move_faces(document=\"Part4\", use_selection=true, angle=10, axis_start=[0, 0, 0], "
        "axis_end=[600, 0, 0])"),
    "replace_face": (
        "Replace Face: extends or trims a face UP TO another body's face (an angled one too: it takes that "
        "slope) or a plane - no distance to work out. Only the face's body changes; no link remains.",
        "A panel end up to another panel's inner face, a block up to a tilted face, a top up to the underside "
        "of another body.",
        "before / after, volume_change_mm3, check ok / NO CHANGE / FAILED / MISMATCH, other_bodies_changed",
        "\"Extend the shelf's right end up to the inside of the right side.\"",
        "replace_face(document=\"Part4\", body=\"SHELF\", side=\"+x\", to_body=\"SIDE R\", to_side=\"-x\")"),
    "stretch": (
        "Makes the WHOLE part longer or shorter along one axis in one call - your box-select + Steering Wheel drag "
        "at each end. Everything entirely past a cut moves (all bodies together): end pieces slide whole, mitered "
        "ends keep their angle, bodies crossing the cut get longer / shorter, bodies between the cuts stay. The "
        "cuts go in the longest open stretch of each half (no face starts or ends there), or where you say.",
        "Resizing a finished part: \"make it 64 wide\", \"2 in taller\", \"6 in deeper keeping the back\". Never "
        "body by body.",
        "size_before / size_after, per end the cut + move + bodies, per body moved / pieces moved / longer / "
        "shorter / unchanged, check ok / MISMATCH, other_bodies_changed",
        "\"Shorten it to 64 inches wide.\"",
        "stretch(document=\"PARTNO.par\", axis=\"x\", new_size=64, units=\"in\")"),
    "mirror_body": (
        "Mirrors one body into a NEW named body (e.g. SIDE L -> SIDE R) across the right (X), front (Y) or top "
        "(Z) plane at a chosen position; cuts and notches come along; the source is untouched.",
        "Left / right pairs on a model centred on X = 0.",
        "new box vs expected, check, other_bodies_changed, construction_bodies_left (must be 0)",
        "\"Mirror LEG FL to make LEG FR.\"",
        "mirror_body(document=\"Part4\", body=\"LEG FL\", new_name=\"LEG FR\", plane=\"right\", at=0)"),
    "union": (
        "Combines 2 or more bodies into ONE body (Solid Edge Union). The first body stays (keeps its name or gets "
        "new_name); the others merge into it. Overlaps count once; bodies that don't touch become separate pieces.",
        "A top + edge band + cleats that should be one part; a weldment that is one piece.",
        "result box, pieces, volume before / after, overlap_removed_mm3, check, bodies_not_merged and "
        "other_bodies_changed (both must be empty)",
        "\"Union the TOP, EDGE BAND and CLEATS into one body called TOP.\"",
        "union(document=\"Part4\", bodies=[\"TOP\", \"EDGE BAND\", \"CLEATS\"])"),
    "pattern_body": (
        "Copies a whole body along +x, +y or +z at a spacing (count = total incl. the original); every copy is "
        "its own named body with all its holes and cuts.",
        "Rows of identical pieces: ribs, slats, shelves. Spacing must be bigger than the body (touching copies "
        "would fuse).",
        "each copy's box, check, source_unchanged, construction_bodies_left",
        "\"Make 10 ribs 90 mm apart along Y.\"",
        "pattern_body(document=\"Part4\", body=\"RIB 1\", axis=\"y\", count=10, spacing=90)"),
    "rename_body": (
        "Renames a design body.",
        "Making names match the drawing / BOM.",
        "old and new name",
        "\"Rename BODY 3 to BACK RAIL.\"",
        "rename_body(document=\"Part4\", old_name=\"BODY 3\", new_name=\"BACK RAIL\")"),
    "delete_body": (
        "Deletes ONE design body. dry_run (the default) first lists the features that would go; it refuses if a "
        "feature also shapes another body, and checks afterwards that the other bodies are unchanged.",
        "Removing a wrong body without starting a new part. (A part's only body can't be deleted.)",
        "features to delete / deleted, other_bodies_changed",
        "\"Delete the TEST BLOCK body.\"",
        "delete_body(document=\"Part4\", body=\"TEST BLOCK\", dry_run=false)"),
    "list_bodies": (
        "The part's design bodies (like PathFinder > Design Bodies): name, volume, box and size along X / Y / Z, "
        "which one is active; optionally the construction bodies.",
        "Seeing what is in a part. Any part, Teamcenter too.",
        "bodies[] (name, volume, box, size, active)",
        "\"List the bodies in this part.\"",
        "list_bodies()"),
    "measure_bodies": (
        "Overall Width x Depth x Height of everything SHOWN in a part, measured as one piece, with a ready "
        "table; inches as fractions to 1/32\"; optionally each body's size.",
        "\"How big is it?\" Hidden bodies are skipped and listed. Axis-aligned boxes: exact for square pieces, "
        "enclosing box otherwise.",
        "reply (W / D / H table), envelope, hidden_skipped, per-body sizes",
        "\"Measure the overall size in inches.\"",
        "measure_bodies(units=\"in\", per_body=true)"),
    "check_design": (
        "Design check of a multi-body part: overall size (optionally against the expected W x D x H), REAL solid "
        "overlaps between every pair of bodies, and gaps between named pairs (+ clearance, - overlap, 0 "
        "touching).",
        "After every build and every edit. Bodies that only touch, mitred joints and multi-piece bodies are not "
        "reported as overlaps.",
        "envelope (+ difference), overlaps[], box_only_pairs, gaps per pair",
        "\"Check the design for overlaps.\"",
        "check_design(document=\"Part4\", expected_size=[600, 400, 750], pairs=[[\"TOP\", \"SIDE L\"]])"),
    # Sketches & solid features
    "add_plane": (
        "A reference plane for angled / tilted parts: from the top, front or right plane, offset, and tilted "
        "about a hinge line. Returns a plane_id to sketch on.",
        "Leaning backs, splayed legs, angled panels: make the plane, then sketch + extrude on it. Check the "
        "normal in the result for the tilt direction.",
        "plane_id (PL1 ...), origin, sketch_x, sketch_y, normal",
        "\"Make a plane for a back panel leaning back 10 degrees.\"",
        "add_plane(document=\"Part4\", base=\"front\", offset=380, tilt_deg=10, tilt_axis=\"x\", hinge=0)"),
    "sketch_rectangle": (
        "A closed rectangle profile (optionally with rounded corners) on the top / front / right plane or an "
        "add_plane plane, at an offset. Returns a profile_id for extrude / loft.",
        "Rectangular shapes to extrude or cut. Axis mapping: top x->X y->Y; front x->X y->Z; right x->Y y->Z.",
        "profile_id",
        "\"Cut a 100 x 50 notch in the back corner.\"",
        "sketch_rectangle(document=\"Part4\", plane=\"top\", x=0, y=0, width=100, height=50, offset=18)"),
    "sketch_circle": (
        "A closed circle profile at (cx, cy) with a diameter, on a plane; returns a profile_id.",
        "Round bars, pins, round cut-outs.",
        "profile_id",
        "\"Add a 25 mm round post.\"",
        "sketch_circle(document=\"Part4\", plane=\"top\", cx=0, cy=0, diameter=25)"),
    "sketch_from_points": (
        "A closed profile through your points: straight lines (polygon) or one smooth curve (smooth=true), with "
        "optional split points for loft sections.",
        "Any traced outline; smooth=true for organic shapes (about 30-80 points, denser in tight turns).",
        "profile_id",
        "\"Extrude this L-shaped outline 18 mm.\"",
        "sketch_from_points(document=\"Part4\", plane=\"top\", points=[[0, 0], [300, 0], [300, 50], [50, 50], "
        "[50, 200], [0, 200]])"),
    "extrude": (
        "Extrudes a profile: ADD material as the new body (or into a named body), or CUT only the bodies you "
        "list; normal / reverse / symmetric, or through all for cuts.",
        "Turning any sketch into a solid or a cut. A cut never touches bodies you didn't list.",
        "changes per body (created / volume change / unchanged) + every body's box",
        "\"Extrude it 18 mm into the new body.\"",
        "extrude(document=\"Part4\", profile_id=\"P1\", distance=18, mode=\"add\")"),
    "loft": (
        "A solid through 2 or more cross-sections in order: tapers, square-to-round, flared and free-form "
        "shapes.",
        "Shapes whose section changes along the length. Draw the sections the same way round to avoid twist; "
        "long lofts can be done in parts into the same body.",
        "volume and box (error if no material was made)",
        "\"Loft from the square base to the round top.\"",
        "loft(document=\"Part4\", profile_ids=[\"P1\", \"P2\"])"),
    "revolve": (
        "Revolves a half cross-section (a closed outline on one side of the axis) about an axis: turned parts, "
        "knobs, rings - or cuts a groove.",
        "Anything round and turned.",
        "volume vs the Pappus hand calculation, check",
        "\"Make a turned foot 60 mm across and 40 mm high.\"",
        "revolve(document=\"Part4\", plane=\"front\", points=[[0, 0], [30, 0], [25, 40], [0, 40]], "
        "axis=[[0, 0], [0, 100]])"),
    "sweep": (
        "Sweeps a closed cross-section along an open path, with an optional bend radius at every corner: bent "
        "tubes, rails, mouldings, frames.",
        "Constant sections following a path. Draw the section square to the path at its first point.",
        "path_length_mm, volume (= area x length)",
        "\"Sweep a 25 mm round tube along this U path with 50 mm bends.\"",
        "sweep(document=\"Part4\", plane=\"front\", path=[[0, 0], [0, 700], [500, 700], [500, 0]], "
        "section_profile_id=\"P3\", bend_radius=50)"),
    # Shape builders
    "sketch_profile": (
        "A SMOOTH closed profile from sharp corners plus a radius at each corner - the way you trace an outline "
        "from a drawing view. The server makes the points and draws one smooth curve.",
        "Outlines traced from drawings (arms, sides, shaped panels), then extrude or loft. Keep convex radii "
        "> 1.5 x any edge round you add later.",
        "profile_id, point count",
        "\"Trace the arm side from the drawing with these corners and radii.\"",
        "sketch_profile(document=\"Part4\", plane=\"right\", corners=[[0, 0, 0], [600, 0, 20], "
        "[600, 650, 80], [0, 650, 10]])"),
    "profile_body": (
        "ONE named body from a traced profile (corners + radii) extruded a thickness, with optional rounded "
        "side edges and a mirrored copy - in one call.",
        "Any body defined by one view's outline: side panels, arms, brackets.",
        "body box(es)",
        "\"Make ARM L from this profile, 40 mm thick, and mirror it as ARM R.\"",
        "profile_body(document=\"Part4\", name=\"ARM L\", plane=\"right\", corners=[...], thickness=40, "
        "start=-400, edge_round=6, mirror_name=\"ARM R\")"),
    "profile_loft": (
        "ONE named body as a smooth loft through scaled copies of one traced profile at stations along the "
        "plane's normal: tapered, crowned or soft-ended shapes without writing sections.",
        "Cushions and padded pieces that thin out toward the ends (small scale at the end stations = soft ends).",
        "volume + box (~0.5 s per station)",
        "\"Make the seat cushion from this side profile, softly rounded at both ends.\"",
        "profile_loft(document=\"Part4\", name=\"CUSHION\", plane=\"right\", corners=[...], "
        "anchor=[[0, 0], [550, 0]], stations=[{\"offset\": -300, \"scale\": 0.6}, {\"offset\": -280, "
        "\"scale\": 1}, {\"offset\": 280, \"scale\": 1}, {\"offset\": 300, \"scale\": 0.6}])"),
    "add_rod": (
        "A round rod / bar / pin between two 3D points, vertical or leaning, with an optional mirrored copy.",
        "Round legs, stretchers, dowels; hollow it with thin_wall for a tube.",
        "body box(es)",
        "\"Add a 25 mm round leg from the floor to the seat frame, mirrored.\"",
        "add_rod(document=\"Part4\", name=\"LEG FL\", start=[-250, -200, 0], end=[-240, -190, 400], "
        "diameter=25, mirror_name=\"LEG FR\")"),
    # Finishing
    "add_round": (
        "Rounds (fillets) edges of one body, picked by geometry (edges along an axis and / or inside a box). "
        "dry_run (default) first lists the matched edges.",
        "Softening edges once the shape is done. Check the edge count of the dry run, then run it for real.",
        "matched edges with end points (dry run) / the result",
        "\"Round the vertical edges of TOP with 3 mm.\"",
        "add_round(document=\"Part4\", body=\"TOP\", radius=3, parallel_to=\"z\", dry_run=false)"),
    "add_chamfer": (
        "Chamfers edges of one body: equal setback, two setbacks, or setback + angle; edges picked by face, "
        "direction and / or box. dry_run first.",
        "Bevels and eased edges.",
        "matched edges, removed vs expected volume, check",
        "\"Chamfer the top edges of TOP 2 mm.\"",
        "add_chamfer(document=\"Part4\", body=\"TOP\", setback=2, on_face=\"top\", dry_run=false)"),
    "thin_wall": (
        "Hollows one body to a wall thickness, leaving the faces you name open (top, bottom, sides) - like the "
        "Thin Wall command.",
        "Open boxes, trays, tubes from solid posts. Boxes: any faces; round posts: the end faces; other shapes: "
        "closed shell only.",
        "expected vs actual volume, check, outer size unchanged",
        "\"Hollow the post to a 2 mm wall, open at both ends.\"",
        "thin_wall(document=\"Part4\", body=\"POST\", thickness=2, open_faces=[\"top\", \"bottom\"])"),
    # Holes
    "add_holes": (
        "Drills plain round holes into ONE body: many at once (a row or grid), blind or through, from any side.",
        "Shelf-pin rows, bolt holes. Positions are model coordinates on the face's other two axes.",
        "removed vs expected volume, check, features_created",
        "\"Drill 5 mm shelf-pin holes 12 deep every 32 mm on the inside of SIDE L.\"",
        "add_holes(document=\"Part4\", body=\"SIDE L\", face=\"inside\", diameter=5, positions=[[37, 200], "
        "[37, 232], [37, 264]], depth=12)"),
    "add_hole_feature": (
        "Real Solid Edge Hole features: simple, counterbore, countersink, drill-point bottom - from a saved "
        "preset or explicit sizes; many holes per call.",
        "Counterbores / countersinks, or when the hole must be a real Hole feature.",
        "removed vs hand-calculated volume, check, features_created",
        "\"Add counterbored bolt holes at these two points.\"",
        "add_hole_feature(document=\"Part4\", body=\"RAIL\", face=\"bottom\", positions=[[100, 20], [500, 20]], "
        "hole_type=\"counterbore\", diameter=6.6, counterbore_diameter=11, counterbore_depth=6.5, through=true)"),
    "list_hole_settings": (
        "Lists the named hole presets in the server's hole settings (seeded from your Solid Edge Hole Saved "
        "Settings).",
        "Choosing a preset for add_hole_feature(setting=...).",
        "presets (type, sizes, depth in mm / deg)",
        "\"Which counterbore presets do I have?\"",
        "list_hole_settings(filter_text=\"counterbore\")"),
    "save_hole_setting": (
        "Adds a named preset to the server's own hole settings file (Solid Edge's settings file is never "
        "touched).",
        "Saving a hole you use often.",
        "the saved preset",
        "\"Save a preset: 8 mm through, countersunk 16 mm at 90 degrees.\"",
        "save_hole_setting(name=\"8 CSK 90\", hole_type=\"countersink\", diameter=8, through=true, "
        "countersink_diameter=16, countersink_angle=90)"),
    "pattern_features": (
        "Patterns features (holes, cut-outs, slots) inside ONE body: rectangular (one or two directions) or "
        "circular; the copies stay in that body.",
        "Repeating a hole or cut-out many times. Put the original at the low end (copies go toward +axis).",
        "instances, volume_change_mm3 (should be (n - 1) x one feature)",
        "\"Repeat that hole 8 times every 32 mm up the side.\"",
        "pattern_features(document=\"Part4\", body=\"SIDE L\", features=[\"Hole 1\"], kind=\"rectangular\", "
        "axis1=\"z\", count1=8, spacing1=32)"),
    # Subdivision
    "subd_start": (
        "Step 1 of subdivision (soft, organic) modeling: a smooth cube CAGE of a given size and direction; the "
        "smooth body lies inside the cage (like a sphere in a cube).",
        "Tub chairs, shells, soft organic forms. Order: subd_start -> subd_loop_cut (all loops) -> subd_move -> "
        "subd_crease -> subd_finish.",
        "the feature name for the next subd_* calls",
        "\"Start a subdivision cage 830 x 830 x 720 for the tub shell.\"",
        "subd_start(document=\"Part4\", center=[0, 0, 360], size=[830, 830, 720])"),
    "subd_points": (
        "Reads a subdivision cage as numbered points: where each one is, and where the smooth body passes it. Changes nothing.",
        "Before subd_place, and after loops, lifts or deletes (the numbers are new then).",
        "points [no, x, y, z, sx, sy, sz], faces, sharp edges, open rims",
        "(between two steps)",
        "subd_points(document=\"Part4\", select=[{\"z\": [100, null]}])"),
    "subd_place": (
        "Puts cage points at exact places; the smooth body then goes through your points. With mirror half the points are enough.",
        "Sculpting by numbers from a drawing: crowns, outlines, tilted ends. About 0.2 s per point.",
        "how many were placed, the largest miss (off)",
        "\"The seat is 4 in high in the middle and 3 1/4 at the edges.\"",
        "subd_place(document=\"Part4\", points=[[12, 0, 0, 4], [13, 6, 0, 3.75]], mirror={\"x\": 0}, units=\"in\")"),
    "subd_edit": (
        "Other changes to a cage: turn, scale, offset, delete, dissolve, fill an open rim, bridge two faces (joins two cages or makes a hole).",
        "Tapering or turning one end, opening and closing a shell, a hole through a soft body.",
        "what changed, the cage after it",
        "\"Turn the back 10 degrees.\"",
        "subd_edit(document=\"Part4\", action=\"turn\", select=[{\"y\": [200, null]}], axis=\"x\", angle=10)"),
    "subd_fit": (
        "Wraps a cage onto an existing body or mesh: one smooth, light body with few points instead of thousands of facets.",
        "Sculpted pieces that came as a mesh (.obj, .stl). Sharp steps come out rounded.",
        "largest and typical distance, share within 1 mm",
        "\"Make this imported cushion a clean, editable body.\"",
        "subd_fit(document=\"Part4\", body=\"SEAT MESH\")"),
    "subd_loop_cut": (
        "Cuts edge loops all round the cage at given positions along an axis. Loops near an edge make that edge "
        "tighter; loops also make the cells you move later.",
        "Right after subd_start: cut ALL loops first, before lifting.",
        "loops added",
        "(part of a tub recipe)",
        "subd_loop_cut(document=\"Part4\", axis=\"z\", at=[40, 280, 680])"),
    "subd_move": (
        "Moves cage faces or edges (tip = plain move) or extrudes faces (lift = new walls, raised parts). The "
        "selection is by regions (x / y / z ranges); dry_run lists what is picked.",
        "Shaping the cage: raising arms and back, tilting, rounding corners.",
        "picked count and centres / what moved",
        "\"Lift the arms and back 300 mm.\"",
        "subd_move(document=\"Part4\", select=[{\"z\": [680, 680]}], direction=\"z\", distance=300, "
        "mode=\"lift\")"),
    "subd_crease": (
        "Sets the sharpness of selected cage edges: 0 = sharp crease ... 3 = smooth.",
        "A crisp edge or a flat face on a soft body.",
        "edges changed",
        "\"Make the bottom edge sharp.\"",
        "subd_crease(document=\"Part4\", select=[{\"z\": [0, 0]}], value=0)"),
    "subd_finish": (
        "Finishes subdivision: the smooth shape becomes a named design body (the cage stays hidden as "
        "construction) that every other tool can use.",
        "Last subdivision step.",
        "the body",
        "(end of the build)",
        "subd_finish(document=\"Part4\", name=\"TUB SHELL\")"),
    "soft_block": (
        "A padded block in one call: a box or your own outline with gently crowned faces and rounded "
        "edges, exact and native.",
        "Cushions, seats, backs, upholstered blocks. The overall size comes out exactly as given; it "
        "can lean and taper.",
        "box, sharp_edges_left, check",
        "\"Add a seat cushion 24 x 22 x 5 in with a 3/4 in crown.\"",
        "soft_block(document=\"Part4\", name=\"SEAT CUSHION\", corner=[-12, -22, 12], size=[24, 22, "
        "5], dome_top=0.75, dome_sides=[0.25, 0, 0, 0], round_top=0.75, round_corners=1, units=\"in\")"),
    # Exact shapes, bars, pads
    "add_bar": (
        "One bar along a path, as one named body: straight, tapered, bent with corner radii, mitred, "
        "curved or a closed ring; round, rectangular or with your own section; solid or a tube.",
        "Legs, stretchers, rails, tube frames, curved arms. bend_radius for bent tubes, smooth=true "
        "for a flowing curve.",
        "box, check, sharp_edges_left, what could not be rounded",
        "\"Make the back leg: 1.5 in at the floor, 1 in at the top, leaning back.\"",
        "add_bar(document=\"Part4\", name=\"BACK LEG\", path=[[0, 0, 0], [0, 3, 32]], sizes=[1.5, 1], "
        "round_edges=0.125, units=\"in\")"),
    "section_body": (
        "One smooth body through two or more cross-sections anywhere in space.",
        "Curved backs, shells, seat boards, anything whose section changes along the way. Every "
        "section has the same number of points, in the same order.",
        "box, check, sharp_edges_left",
        "\"Make the curved back panel from these five sections.\"",
        "section_body(document=\"Part4\", name=\"BACK\", sections=[[...], [...], [...]], corners=[0, "
        "4, 5, 9], round_edges=0.25, units=\"in\")"),
    "dome_face": (
        "Crowns a face: its middle stays, its edges drop by a height - an even, exact skin like "
        "padding.",
        "Seats and boards that need a slight crown. Crown first, then round the edges.",
        "box before / after, points on every edge around the crown (for add_round)",
        "\"Give the seat top a 1/2 in crown.\"",
        "dome_face(document=\"Part4\", body=\"SEAT\", at=[0, 0, 18], height=0.5, units=\"in\")"),
    "pad_face": (
        "An upholstery layer on a face of another body: follows the face (flat, bent or free-form), "
        "with crown and rounded edges, as its own body.",
        "Seat and back pads on wooden or metal panels; inset = the pad ends inside the panel's edge.",
        "box, top_at (highest point), sharp_edges_left, check",
        "\"Put a 1 in pad on the seat panel.\"",
        "pad_face(document=\"Part4\", body=\"SEAT PANEL\", at=[0, 0, 17], name=\"SEAT PAD\", "
        "thickness=1, crown=0.35, edge=1.2, round_top=0.5, units=\"in\")"),
    "cut_boxes": (
        "Cuts one or many box-shaped volumes out of one or many bodies in one step.",
        "Notches, grooves, rebates, rectangular openings and pockets. Let a box stand out past an open "
        "side.",
        "removed volume per body, result boxes, check",
        "\"Notch the two sides for the toe kick.\"",
        "cut_boxes(document=\"Part4\", targets=[\"LEFT SIDE\", \"RIGHT SIDE\"], boxes=[{\"x\": -20, "
        "\"y\": -24, \"z\": 0, \"width\": 40, \"depth\": 3, \"height\": 4}], units=\"in\")"),
    "mirror_part": (
        "The opposite-handed version of a whole part, as a new part; bodies keep their names.",
        "Left / right units. The source is only read; online you save the new part yourself.",
        "new document, bodies, matched, renamed, check",
        "\"Make the opposite-handed unit of this part.\"",
        "mirror_part(source=\"LEFT UNIT.par\", template=\"CompanyPart.par\", plane=\"right\")"),
    "read_shape": (
        "Reads the exact design of a body (outlines, heights, tapers, holes, rounds) and writes "
        "ready-made steps that build it again.",
        "Reverse engineering of an old or imported body. Only reads.",
        "layers, holes, rounds, volume check, steps file for build_steps",
        "\"Read how this bracket is made.\"",
        "read_shape(body=\"BRACKET\", units=\"in\")"),
    "compare_shapes": (
        "Compares two bodies surface by surface: same, mirrored, or where they differ.",
        "After building a copy; to find what changed between two versions of a part.",
        "same, surfaces only in a / only in b, largest difference",
        "\"Is the new leg identical to the old one?\"",
        "compare_shapes(body_a=\"LEG\", body_b=\"LEG NEW\")"),
    "section_outlines": (
        "Cuts through a body at any place and gives the outline as numbers: lines, arcs, circles or even points. Works on "
        "triangle meshes (.obj, .stl) too.",
        "To build a sculpted or downloaded shape again with real features: profile for revolve, path and section for "
        "add_bar, sections for section_body. Only reads, draws nothing.",
        "outlines per cut with size, circles with diameter, arcs with bulge, openings",
        "\"What does this faucet look like every inch?\"",
        "section_outlines(plane=\"top\", at=[1, 2, 3], points=24, units=\"in\")"),
    "open_3d_file": (
        "Opens a 3D file as a new part: STEP, SolidWorks and others as real solid bodies, .stl and .obj (Blender, "
        "scans, downloads) as triangle bodies.",
        "Vendor and customer models. Works on a copy; the file is never changed. A mesh file has no unit: say it "
        "(units=\"m\" for Blender) and look at the size in the answer. recreate_shape makes a mesh real.",
        "new document, bodies with sizes",
        "\"Open the vendor's STEP file.\"",
        "open_3d_file(path=\"C:\\Models\\hinge.step\", template=\"CompanyPart.par\")"),
    "import_mesh": (
        "Turns a polygon model (.obj from Blender or 3ds Max) into real Solid Edge bodies, one named body per piece.",
        "Soft pieces become a few smooth surfaces, plain ones exact planes and cylinders. Halves are mirrored, coarse "
        "cages smoothed. Without a document it only lists the pieces: look at the sizes and questions first.",
        "per piece: what it is made of, largest distance from the file, volume in percent, or a question",
        "\"Bring this Blender chair into Solid Edge.\"",
        "import_mesh(path=\"C:\\Models\\chair.obj\", document=\"Part5\", file_units=\"m\", units=\"in\")"),
    "recreate_shape": (
        "Models bodies of another open part again, exactly, with native features - and proves it by "
        "comparing.",
        "Imported models that should become editable parts. Bodies made of triangles (Blender, scans) "
        "become real faces or smooth surfaces; very sculpted solids are copied exactly.",
        "per body: rebuilt / partly rebuilt / copied exactly, largest difference",
        "\"Rebuild this Blender chair as real geometry.\"",
        "recreate_shape(document=\"Part5\", source_document=\"chair.par\", units=\"in\")"),
    "spline_surface": (
        "An exact free-form surface from its spline numbers.",
        "Used by the steps that read_shape writes; seldom called by hand.",
        "surface_id",
        "(part of a rebuild)",
        "spline_surface(document=\"Part4\", order_u=4, order_v=4, count_u=8, count_v=6, poles=[...], "
        "knots_u=[...], knots_v=[...])"),
    "read_pdf": (
        "Reads a PDF: typed comments word for word, text, and sharp pictures of the pages.",
        "Drawings, specs, marked-up review copies. region = zoom into one place.",
        "per page: comments, text, picture",
        "\"Read the review comments in this PDF.\"",
        "read_pdf(source=\"C:\\Jobs\\review.pdf\", pages=\"1-3\")"),
    # Surfacing
    "curve_3d": (
        "Step 1 of surfacing: a smooth 3D curve through points (model coordinates).",
        "Boundary edges and guide wires for surfaces. Curves that meet must use EXACTLY the same end points.",
        "curve_id (C1 ...), end points",
        "\"Make a curve for the crowned top edge.\"",
        "curve_3d(document=\"Part4\", points=[[0, 0, 400], [300, 0, 430], [600, 0, 400]])"),
    "cross_curve": (
        "A 3D curve made from TWO views of it - e.g. the plan shape (top view) combined with the side profile "
        "(right view), like a projected curve.",
        "Edges you can draw in two drawing views. The two outlines must overlap along their shared axis.",
        "curve_id",
        "\"Make the arm-top curve from the plan and the side view.\"",
        "cross_curve(document=\"Part4\", view1=\"top\", points1=[[0, 0], [100, 300], [0, 600]], "
        "view2=\"right\", points2=[[0, 600], [300, 650], [600, 600]])"),
    "surface_patch": (
        "A smooth surface bounded by 3 or more curves forming a closed loop, optionally passing through guide "
        "curves inside it.",
        "Crowned tops, free-form faces.",
        "surface_id (S1 ...), area, range, normal at the middle",
        "\"Fill these four edges with a crowned surface.\"",
        "surface_patch(document=\"Part4\", boundary=[\"C1\", \"C2\", \"C3\", \"C4\"], guides=[\"C5\"])"),
    "extrude_surface": (
        "A surface extruded straight from a sketch profile - e.g. the walls of a plan outline as one surface "
        "tube.",
        "Side walls for surfaces_to_solid. The profile is used up.",
        "surface_id",
        "\"Extrude the plan outline as walls 500 mm high.\"",
        "extrude_surface(document=\"Part4\", profile_id=\"P1\", distance=500)"),
    "skin_surface": (
        "A smooth skin through two or more curves, exact at every point.",
        "Flowing shapes. extend lets the skin run on, so that it can cut a body.",
        "surface_id",
        "\"Skin through these four curves.\"",
        "skin_surface(document=\"Part4\", sections=[[[...], ...], [[...], ...], [[...], ...]], "
        "extend=1, units=\"in\")"),
    "surfaces_to_solid": (
        "Turns surfaces into ONE named design body: \"intersect\" trims oversized crossing surfaces against "
        "each other; \"stitch\" joins a closed set whose edges meet exactly.",
        "Last surfacing step. The surfaces are hidden afterwards.",
        "volume and box",
        "\"Make the solid from the walls and the crowned top.\"",
        "surfaces_to_solid(document=\"Part4\", surfaces=[\"S1\", \"S2\", \"S3\"], name=\"TOP CAP\", "
        "method=\"intersect\")"),
    "cut_with_surface": (
        "Shapes an existing body with a surface: removes the material on one side of it (e.g. everything above "
        "a crowned surface).",
        "Crowning or sculpting a body you already built. The surface must cross the body completely.",
        "removed volume",
        "\"Crown the top of TOP with that surface.\"",
        "cut_with_surface(document=\"Part4\", body=\"TOP\", surface=\"S1\", remove_toward=[0, 0, 1])"),
    "list_surfaces": (
        "The curves and surfaces made in this server session for a part (ids, ends, areas, normals).",
        "Finding the ids for the next surfacing step.",
        "curves[] and surfaces[]",
        "\"Which surfaces have we made so far?\"",
        "list_surfaces(document=\"Part4\")"),
    # Batch
    "build_steps": (
        "Runs MANY tool calls on one part in ONE call (a list, or a .json steps file). Every step is checked "
        "before anything runs, uses the normal safety rules and logging, can use earlier results "
        "(\"$3.profile_id\"), can rebuild only named bodies (only=[...]), and the design is checked at the end. "
        "Progress shows on Solid Edge's status bar.",
        "Building a whole model fast; rebuilding a few bodies. Not inside a batch: build_steps, new_part, "
        "close_scratch, capture_view.",
        "per step: ok, time, summary or error; totals; the design check",
        "\"Build the whole cabinet from the drawing.\"",
        "build_steps(document=\"Part4\", steps=[{\"tool\": \"add_panels\", \"panels\": [...]}, "
        "{\"tool\": \"mirror_body\", \"body\": \"SIDE L\", \"new_name\": \"SIDE R\"}])"),
    # ---- 1.0.0 part commands ----
    "subtract": (
        "Removes the volume of one or more TOOL bodies from one or more TARGET bodies (Boolean Subtract). The tools "
        "stay as bodies unless keep_tools=false.",
        "A shaped cutout made by another body, e.g. one block cutting the same notch through several panels.",
        "removed volume per target and per pair, result boxes, check, other_bodies_changed",
        "\"Cut the CUTTER block out of both side panels, then delete it.\"",
        "subtract(document=\"Part4\", targets=[\"SIDE L\", \"SIDE R\"], tools=[\"CUTTER\"], keep_tools=false)"),
    "intersect": (
        "Keeps only the volume the TARGET shares with the TOOL (Boolean Intersect). The tool body is used up.",
        "A shape cut in two views: a plan-view outline body intersected with a side-view outline body.",
        "volume before / after, result box, check, other_bodies_changed",
        "\"Intersect the PLAN body with the SIDE body.\"",
        "intersect(document=\"Part4\", target=\"PLAN\", tool=\"SIDE\")"),
    "split_body": (
        "Cuts one body into separate named bodies at a plane (x / y / z at a position, or a plane_id) or along a "
        "surface from the surfacing tools.",
        "One long piece into two parts; a top cut along a curved line (with a surface that passes right through).",
        "each piece's box and name (low to high along the cut), volume check, other_bodies_changed",
        "\"Split the TOP at x = 600 into TOP L and TOP R.\"",
        "split_body(document=\"Part4\", body=\"TOP\", plane=\"x\", at=600, names=[\"TOP L\", \"TOP R\"])"),
    "scale_body": (
        "Scales one body uniformly or per axis about a point that stays put (its center, its min corner, the "
        "origin or a point). Construction bodies (imported / copied parts) become design bodies first, same name.",
        "An imported part that came in at the wrong scale (25.4 = inch values read as mm).",
        "box before / after vs expected, volume check, check, other_bodies_changed",
        "\"The sink came in tiny - scale it by 25.4, sitting on the floor.\"",
        "scale_body(document=\"Part4\", body=\"SINK\", factor=25.4, about=\"min\")"),
    "offset_faces": (
        "Moves faces along their own normal by a distance: flat faces (angled too) and round faces. + = out of the "
        "material (a bar gets thicker, a hole smaller), - = into it.",
        "A thicker panel face, a fatter round leg, a slanted face moved square to itself.",
        "before / after, volume change, check, other_bodies_changed",
        "\"Make the round leg 2 mm thicker all round.\"",
        "offset_faces(document=\"Part4\", body=\"LEG\", distance=2, at=[50, 50, 300])"),
    "resize_hole": (
        "Gives a hole (or any round face) a new diameter; the axis stays where it is.",
        "A hole drilled the wrong size; a dowel made thicker.",
        "diameter before / after, volume change, check, other_bodies_changed",
        "\"Make that hole 10 mm.\"",
        "resize_hole(document=\"Part4\", body=\"RAIL\", at=[100, 9, 40], diameter=10)"),
    "resize_rounds": (
        "Gives rounds a new radius: the ones at given points, or every round of the body.",
        "Softer or sharper edges after the part is built.",
        "radius before / after, volume change, check, other_bodies_changed",
        "\"Change all the rounds on the TOP to 3 mm.\"",
        "resize_rounds(document=\"Part4\", body=\"TOP\", radius=3)"),
    "delete_faces": (
        "Removes a hole, pocket, notch or boss and heals the body as if it was never there; rounds=true removes "
        "rounds (the sharp edge comes back).",
        "Undo a feature you no longer want without rebuilding the body.",
        "before / after, volume change, check (ok / NO CHANGE), other_bodies_changed",
        "\"Remove the hole in the shelf.\"",
        "delete_faces(document=\"Part4\", body=\"SHELF\", at=[200, 150, 9])"),
    "add_draft": (
        "Tilts faces by an angle about their line on a hinge plane (a taper), leaning into the body (material off) "
        "or outward (material on).",
        "Tapered legs or sides that stay put at the bottom.",
        "volume change, check, other_bodies_changed",
        "\"Taper the leg sides 2 degrees, keeping the bottom.\"",
        "add_draft(document=\"Part4\", body=\"LEG\", angle=2, side=\"+x\", hinge=\"z\", hinge_at=0)"),
    "thicken": (
        "Makes a NEW body from faces of a body: a skin of the given thickness that follows the faces (curved ones "
        "too), outward or inward. The source body is unchanged.",
        "A veneer or a shell plate that follows a curved face.",
        "the new body's box, check, other_bodies_changed",
        "\"Put a 3 mm skin on the front face, called VENEER.\"",
        "thicken(document=\"Part4\", body=\"FRONT\", thickness=3, new_body=\"VENEER\", side=\"-y\")"),
    "align_faces": (
        "Face Relate done once: moves or turns faces so they are coplanar, offset, parallel, perpendicular or "
        "concentric to a face of another body or a base plane. No relationship stays in the part.",
        "Make a shelf flush with a side, line a hole up with another, square up a slanted face.",
        "before / after, check, other_bodies_changed",
        "\"Make the top of the SHELF flush with the top of the SIDE.\"",
        "align_faces(document=\"Part4\", body=\"SHELF\", relation=\"coplanar\", side=\"top\", to_body=\"SIDE L\", to_side=\"top\")"),
    "toggle_construction": (
        "Turns a design body into a construction body (kept as a reference, not in the solid, mass or parts "
        "lists), or a construction body back into a design body with the same name.",
        "Reference geometry you want to keep but not count; an imported part you want to edit.",
        "the design bodies after",
        "\"Make the GUIDE body construction.\"",
        "toggle_construction(document=\"Part4\", body=\"GUIDE\", to=\"construction\")"),
    "list_materials": (
        "Lists the material libraries, their materials, and the part's current material. Changes nothing.",
        "Before set_material, to find the exact name.",
        "libraries with material names, current material",
        "\"Which materials can I use?\"",
        "list_materials(document=\"Part4\")"),
    "set_material": (
        "Assigns a material from the Material Table to the part (density and face style come with it). The "
        "library itself is never changed.",
        "Right weight in mass properties; the right look.",
        "material before / after, check",
        "\"Make the part walnut.\"",
        "set_material(document=\"Part4\", material=\"Walnut\")"),
    "set_color": (
        "Colors a whole body or some of its faces with a face style (by name) or an RGB color.",
        "Telling pieces apart on screen or in pictures.",
        "the style used, bodies / faces colored",
        "\"Color the drawer fronts blue.\"",
        "set_color(document=\"Part4\", body=\"DRAWER FRONT\", style=\"Blue\")"),
    "measure": (
        "Measures the minimum distance (bodies, faces or points), the angle between two flat faces, the area of a "
        "body or faces, or the length of an edge. Changes nothing.",
        "Checking a gap, an angle or a size without a drawing.",
        "the value, closest points / dx dy dz (distance), end points (length)",
        "\"How far is the shelf from the top?\"",
        "measure(what=\"distance\", a={\"body\": \"SHELF\"}, b={\"body\": \"TOP\"}, document=\"Part4\")"),
    "add_coordinate_system": (
        "Adds a coordinate system at a point, turned by angles about X / Y / Z.",
        "A reference for mass properties or a customer's datum.",
        "its name",
        "\"Add a coordinate system at the back left corner.\"",
        "add_coordinate_system(document=\"Part4\", origin=[0, 600, 0])"),
    "set_attributes": (
        "Stores name -> value attributes (text, number, true / false) on a body, in a named attribute set.",
        "Tagging bodies with data other tools or scripts read later.",
        "the set and the values stored",
        "\"Tag the TOP with finish = oiled.\"",
        "set_attributes(document=\"Part4\", body=\"TOP\", values={\"finish\": \"oiled\"})"),
    "get_attributes": (
        "Lists the attribute sets stored on the part's bodies (all, or one). Changes nothing.",
        "Reading back what set_attributes stored.",
        "per body: sets and values",
        "\"What attributes does the TOP have?\"",
        "get_attributes(document=\"Part4\", body=\"TOP\")"),
    "sketch_shape": (
        "Draws a closed regular polygon (by corner radius or across flats) or an ellipse on a plane; returns a "
        "profile for extrude / revolve.",
        "Hex or octagon legs and posts, oval tops and openings.",
        "profile_id, expected area",
        "\"An octagon leg 50 across flats.\"",
        "sketch_shape(document=\"Part4\", plane=\"top\", kind=\"polygon\", center=[25, 25], sides=8, across_flats=50)"),
    "add_slot": (
        "Cuts a slot of constant width and depth into a flat face along a straight or bent path; round ends (like "
        "a router bit) or square.",
        "Grooves, tracks, keyways, routed channels.",
        "volume removed vs expected, check, other_bodies_changed",
        "\"Rout a 6 mm wide, 5 mm deep slot along the top, 20 mm from the front.\"",
        "add_slot(document=\"Part4\", body=\"TOP\", path=[[20, 20], [580, 20]], width=6, depth=5, plane=\"z\")"),
    "add_groove": (
        "Cuts a step around all edges of one flat face (Lip command, groove type): width in from the edges, depth "
        "down.",
        "A rabbet all the way round a panel face (e.g. for a glass or a back).",
        "volume change, check, other_bodies_changed",
        "\"A 10 x 6 rabbet around the back face.\"",
        "add_groove(document=\"Part4\", body=\"FRAME\", width=10, depth=6, side=\"+y\")"),
    "add_variable_round": (
        "Rounds ONE edge with a radius that changes from the edge's start to its end.",
        "A sweeping, fading edge; a round that grows along an arm. Constant rounds: add_round.",
        "volume change, the edge's end points, check, other_bodies_changed",
        "\"Round that edge from 2 mm at the back to 10 mm at the front.\"",
        "add_variable_round(document=\"Part4\", body=\"ARM\", at=[30, 300, 600], start_radius=2, end_radius=10)"),
    "revolve_surface": (
        "Makes a surface by turning an open line about an axis (a cone, a dome skin, a lampshade).",
        "A curved cutting surface for split_body / cut_with_surface, or a skin for surfaces_to_solid.",
        "surface_id, area, box",
        "\"A cone surface to split the base with.\"",
        "revolve_surface(document=\"Part4\", plane=\"front\", points=[[200, 0], [230, 40]], axis=[[180, 0], [180, 50]])"),
    "copy_surface": (
        "Copies faces of a body as a construction surface; the body is unchanged.",
        "Cutting or splitting another body with exactly that face's shape.",
        "surface_id, area, box",
        "\"Copy the curved front of the TOP as a surface.\"",
        "copy_surface(document=\"Part4\", body=\"TOP\", side=\"-y\")"),
    "edit_callout_text": (
        "Changes the words of one existing callout or balloon in place (same spot, style and leader). Linked "
        "property codes must stay unless replace_links=true. The draft is never saved.",
        "Fixing a callout's wording without redrawing it.",
        "the text before / after",
        "\"Change that callout to 1/2 GLASS.\"",
        "edit_callout_text(draft=\"Draft3\", item=\"callout:12\", text=\"1/2 GLASS\")"),
    "open_from_teamcenter": (
        "Opens a Teamcenter document READ-ONLY by item ID (latest revision unless one is named), from a fresh "
        "download. Never checks out, saves or changes anything in Teamcenter.",
        "Looking at or measuring a part or drawing you have the number of.",
        "the opened document, revision, already_open",
        "\"Open item 12345 from Teamcenter.\"",
        "open_from_teamcenter(item_id=\"12345\")"),
}

# ---- parameter meanings: "tool.param" first, then "param" ------------------------------------------------------
P: dict[str, str] = {
    "measure_drawing.source": "Full path of the drawing (PDF).",
    "measure_drawing.page": "PDF page number, from 1.",
    "measure_drawing.region": "Box around ONE view with its dimensions, page fractions [left, top, right, bottom].",
    "measure_drawing.zero": "Where 0, 0 is on the outline: left / center / right + bottom / center / top.",
    "measure_drawing.scale": "Drawing scale, e.g. 1:12, when the dimensions don't give it.",
    "measure_drawing.width": "Real width of the outline, instead of the scale.",
    "measure_drawing.height": "Real height of the outline, instead of the scale.",
    "measure_drawing.at_x": "Positions across: returns only the heights where the lines cross them.",
    "measure_drawing.at_y": "Heights: returns only the positions where the lines cross them.",
    "measure_drawing.lines": "Only these line types (A, B, ... as the answer lists them).",
    "measure_drawing.points": "Curves as this many evenly spread points instead of arcs.",
    "measure_drawing.tolerance": "How close the arcs follow the drawn curve (default 0.01 in).",
    "trace_outline.source": "Full path of the drawing: a PDF or a PNG / JPG picture.",
    "trace_outline.page": "PDF page number, from 1.",
    "trace_outline.region": "Box around the outline as page fractions [left, top, right, bottom]; omit it for the grid preview.",
    "trace_outline.width": "Overall width of the shape as drawn (along the view's horizontal after the drawn angle).",
    "trace_outline.height": "Overall height of the shape as drawn; give both and the x / y scales are checked.",
    "trace_outline.scale": "Drawing scale instead of width / height (PDF only), e.g. 1:16 or 3/4\"=1'-0\".",
    "trace_outline.seed": "A page point inside the wanted shape (two touching shapes, mode enclosed).",
    "trace_outline.mode": "outer = outside edge of everything inside the outline; enclosed = the area around seed.",
    "trace_outline.lines": "all, or bold = ignore thin (dashed / centre) lines.",
    "trace_outline.drawn_angle": "Degrees the shape is drawn rotated (counter-clockwise +), or auto.",
    "trace_outline.axis": "Two page points on the width dimension line: the exact angle (tapered shapes).",
    "trace_outline.hidden": "behind = a point in the covering shape, through = 1-3 rough points on the hidden dashed line.",
    "trace_outline.points": "How many points to return (20-200, default 60; denser where the outline turns).",
    "trace_outline.preview": "true with a region: that box zoomed with a finer grid, to place seed / axis / hidden points.",
    "get_draft_info.include": "Extra lists: dimensions, annotations, blocks, tables, sheets, edges (item ids for the edit tools).",
    "capture_view.display": "current, shaded, wireframe (all edges) or hidden_lines; restored afterwards.",
    "capture_view.hide_bodies": "Bodies to hide for this picture only (to look inside).",
    "capture_view.show_only": "The only bodies to show for this picture.",
    "add_annotation.kind": "text, callout, balloon or leader.",
    "add_annotation.text": "The text (a new line = backslash n); property codes like %{File Name} allowed.",
    "add_annotation.place_mm": "Where the text goes: [x, y] sheet mm (callouts: default 15 mm beside the edge).",
    "add_annotation.edge": "What a callout / balloon / leader points at. An edge: {\"body\": name, \"side\": left / right / top / bottom} or {\"at\": [x, y]} model position in the view.",
    "add_center_lines.between": "Two straight edges: a center line between them. An edge: {\"body\": name, \"side\": left / right / top / bottom} or {\"at\": [x, y]} model position in the view.",
    "add_center_lines.marks": "\"circles\" = a center mark on every circle of the view.",
    "add_center_lines.at": "[x, y] model position for one center mark.",
    "add_dimension.kind": "distance (2 edges), length (1), angle (2), radius / diameter (1 arc or circle).",
    "add_dimension.edges": "The edges to dimension. An edge: {\"body\": name, \"side\": left / right / top / bottom} or {\"at\": [x, y]} model position in the view.",
    "add_dimension.vertical": "true / false forces a vertical / horizontal distance; default from the edges.",
    "add_dimension.prefix": "Text before the value, e.g. \"(2X) \".",
    "add_dimension.suffix": "Text after the value, e.g. \" TYP.\".",
    "add_dimension.override": "Text shown instead of the value.",
    "add_drawing_view.kind": "part (any orientation), auxiliary (folded from an edge) or detail_rect.",
    "add_drawing_view.orientation": "front, top, right, left, back, bottom, iso, dimetric, trimetric (kind part).",
    "add_drawing_view.edge": "The fold edge of an auxiliary view. An edge: {\"body\": name, \"side\": left / right / top / bottom} or {\"at\": [x, y]} model position in the view.",
    "add_drawing_view.rect": "[x0, y0, x1, y1] model units: the rectangular detail's area.",
    "add_drawing_view.place_mm": "[x, y] sheet mm: the view's centre (default: free room is found).",
    "capture_drawing.width": "Picture width in pixels.",
    "capture_drawing.height": "Picture height in pixels.",
    "delete_drawing_items.items": "Ids from get_draft_info, e.g. dimension:20640 (or {id, fingerprint}).",
    "draw_2d.shapes": "line / rect / polyline (points), circle (center, radius), arc (center, start, end); optional style, width.",
    "draw_2d.fill": "{style: fill style, at: [x, y] inside} fills the closed area.",
    "edit_dimension.item": "The dimension's id, e.g. dimension:20640.",
    "edit_dimension.prefix": "Text before the value (\"\" clears).",
    "edit_dimension.suffix": "Text after the value (\"\" clears).",
    "edit_dimension.override": "Text shown instead of the value (\"\" clears).",
    "edit_dimension.fingerprint": "From get_draft_info: makes sure the id still means the same dimension.",
    "edit_drawing_view.shading": "off, color or gray.",
    "edit_drawing_view.caption": "Caption text (Solid Edge codes like %VS allowed).",
    "edit_drawing_view.show_caption": "Show / hide the caption.",
    "edit_drawing_view.lock": "Lock / unlock the view.",
    "edit_drawing_view.to_sheet": "Move the view to this working sheet (a new name adds one).",
    "edit_drawing_view.delete": "true = delete the view (alone, no other changes).",
    "edit_sheets.action": "add, rename, delete, activate or move.",
    "edit_sheets.new_name": "The new name (rename).",
    "edit_sheets.background": "Background sheet for a new sheet (default the active sheet's).",
    "edit_sheets.number": "New position among the working sheets (move; 1 = first).",
    "move_drawing_items.items": "Ids from get_draft_info (or {id, fingerprint}).",
    "move_drawing_items.dx": "Distance right (negative = left), in units.",
    "move_drawing_items.dy": "Distance up (negative = down), in units.",
    "place_block.block": "The block's name.",
    "place_block.library": "A block library drawing (.dft) to import it from; only read.",
    "place_block.place_mm": "[x, y] sheet mm.",
    "place_block.at": "[x, y] model position inside `view` (moves with the view).",
    "place_block.rotation_deg": "Rotation in degrees.",
    "set_drawing_properties.properties": "{name: value} of existing drawing properties.",
    "set_table_cells.table": "The table's index or name (get_draft_info include tables).",
    "set_table_cells.cells": "[{row, col, value}] 1-based.",
    "set_table_cells.add_rows": "Rows to add at the end first.",
    "report_issue.summary": "One line: what went wrong.",
    "report_issue.details": "What was asked, what happened, what was expected.",
    "report_issue.tool": "The tool that failed.",
    "report_issue.args": "Its arguments.",
    "report_issue.error": "The raw error text.",
    "document": "The open document: full path or file name (online: the name new_part returned, e.g. Part4). "
                "Read tools: leave out = the active document.",
    "units": "\"mm\" or \"in\" for every length in this call (results come back in the same units).",
    "build_steps.units": "Added to every step whose tool takes units and doesn't set its own.",
    "body": "Name of the design body (as in PathFinder).",
    "name": "Name of the new body.",
    "get_variable.name": "Variable or dimension name.",
    "add_section_view.cut": "Cut line: vertical or horizontal across the view.",
    "add_section_view.at": "Cut position in model units from the left (vertical) / bottom (horizontal) of the bodies shown; default the middle.",
    "add_section_view.flip": "true = look the other way.",
    "add_section_view.target_sheet": "Put the section on this working sheet (a new name adds one, same paper and background).",
    "add_section_view.place_mm": "[x, y] centre on the sheet (mm) instead of finding room.",
    "add_detail_view.at": "[x, y] circle centre in model units from the left / bottom of the bodies shown in the view.",
    "add_detail_view.target_sheet": "Put the detail on this working sheet (a new name adds one).",
    "add_detail_view.place_mm": "[x, y] centre on the sheet (mm) instead of finding room.",
    "set_view_bodies.only": "Show only these bodies, hide the rest.",
    "set_view_bodies.show": "Bodies to show.",
    "set_view_bodies.hide": "Bodies to hide.",
    "add_component_views.bodies": "Design bodies to show on the component page.",
    "add_component_views.sheet_name": "Name of the new sheet (default: the first body's name).",
    "add_component_views.background": "Background (title block) sheet by name; default: the active sheet's.",
    "set_variable.name": "Variable or dimension name.",
    "set_file_property.name": "Property name.",
    "new_part.name": "Base name of the new file (offline).",
    "save_hole_setting.name": "Preset name.",
    "add_hollow_profile.name": "Body name (tube) or name prefix of the four boards.",
    "subd_finish.name": "Name of the finished design body.",
    "surfaces_to_solid.name": "Name of the new design body.",
    "plane": "Sketch plane: \"top\", \"front\", \"right\" or a plane_id from add_plane (PL1 ...).",
    "mirror_body.plane": "\"right\" flips X (left <-> right), \"front\" flips Y, \"top\" flips Z.",
    "add_hollow_profile.axis": "Axis the section runs along: x, y or z.",
    "set_length.axis": "Axis to measure along (x / y / z); leave out = the body's longest axis.",
    "move_faces.axis": "Rotate about \"x\" / \"y\" / \"z\" through the centre of the moved faces (instead of "
                       "axis_start / axis_end).",
    "pattern_body.axis": "Direction of the copies: x, y or z (toward +axis).",
    "revolve.axis": "Two [a, b] sketch points on the axis line, e.g. [[0, 0], [0, 100]].",
    "pattern_features.axis": "Circular pattern: axis direction (z = around a vertical line).",
    "subd_loop_cut.axis": "Normal of the loop planes: x, y, z or [dx, dy, dz].",
    "rotate_view.axis": "\"screen_up\" (= dragging left / right), \"screen_right\" (= dragging up / down) or "
                        "model x / y / z.",
    "offset": "Distance of a parallel plane from the base plane, along its normal (negative = the other side).",
    "add_plane.offset": "Parallel distance along the base plane's normal axis (front, offset 380 = the plane "
                        "y = 380).",
    "diameter": "Diameter.",
    "list_templates.kind": "part, assembly, draft or sheetmetal (leave out = all).",
    "add_hollow_profile.kind": "\"tube\" = one hollow body; \"boards\" = four plate bodies.",
    "pattern_features.kind": "\"rectangular\" or \"circular\".",
    "subd_move.kind": "\"faces\", \"edges\" (lift only on an open rim) or \"points\" (tip only).",
    "dry_run": "true (default) = only list what would happen; call again with false to do it.",
    "subd_move.dry_run": "true = list what the selection picks (count + centres) without moving.",
    "move_faces.direction": "[dx, dy, dz] direction of the move (normalised).",
    "extrude.direction": "\"normal\" (along the plane normal), \"reverse\" or \"symmetric\" (add only).",
    "subd_move.direction": "x, -z ... or [dx, dy, dz].",
    "extrude_surface.direction": "\"normal\", \"reverse\" or \"symmetric\".",
    "distance": "How far to move / extrude (> 0).",
    "extrude.distance": "Extrude depth (ignored with through_all).",
    "move_faces.at": "[x, y, z] point on the face to pick (a hole: any point on its axis inside the body).",
    "replace_face.at": "[x, y, z] point on the face to extend / trim.",
    "stretch.axis": "x / y / z, or width / depth / height (= x / y / z).",
    "stretch.new_size": "The overall size wanted along the axis (the bodies stretched, end to end).",
    "stretch.change": "How much longer (+) or shorter (-) instead of new_size.",
    "stretch.keep": "\"center\" (default: both ends move half) or the end that stays: \"min\" / \"max\" or a side "
                    "(left / right / front / back / bottom / top); the other end moves the whole change.",
    "stretch.cut": "Where to cut (model coordinate along the axis). Leave out = automatic. Center: one value for "
                   "both ends or [low-end cut, high-end cut]. Must be in an open stretch longer than the shrink.",
    "stretch.bodies": "Only these bodies (default: every visible body; hidden ones stay and are listed).",
    "mirror_body.at": "Where the mirror plane sits along its axis (default 0).",
    "subd_loop_cut.at": "Positions along the axis where loops are cut (model coordinates for x / y / z).",
    "add_chamfer.angle_deg": "Angle from the reference face (1-89 deg), used with setback.",
    "revolve.angle_deg": "Revolve angle in degrees (360 = full turn).",
    "pattern_features.angle_deg": "Circular pattern: step between copies (default 360 / count).",
    "rotate_view.angle_deg": "Rotation in degrees (+ = right-handed about the axis).",
    "feature": "Subdivision feature to work on (leave out = the newest).",
    "add_hollow_profile.size": "[sx, sy, sz] box to fill; the size along `axis` is the length.",
    "subd_start.size": "[U, V, W] cage size along u_dir, v_dir and w = u x v.",
    "soft_block.size": "[U, V, W] block size along u_dir, v_dir and w.",
    "revolve.points": "Closed HALF cross-section [[a, b], ...] on one side of the axis.",
    "sketch_from_points.points": "Outline points [[x, y], ...] in the plane's sketch axes (closed automatically).",
    "curve_3d.points": "[[x, y, z], ...] model points the curve passes through.",
    "revolve.mode": "\"add\" (new body or `body`) or \"cut\" (only cut_bodies).",
    "extrude.mode": "\"add\" (new body or `body`) or \"cut\" (only cut_bodies).",
    "subd_move.mode": "\"tip\" = plain move; \"lift\" = extrude the faces (new side faces).",
    "corners": "[[a, b, r], ...] sharp corners in the plane's sketch axes + the radius at each (r = 0 sharp).",
    "set_variable.value": "New value (mm for lengths, degrees for angles).",
    "set_file_property.value": "Property text.",
    "subd_crease.value": "Sharpness: 0 = crease, 1 / 2 in between, 3 = smooth.",
    "depth": "Blind hole depth (or through=true).",
    "save_hole_setting.depth": "Blind depth of the preset (or through=true).",
    "through": "true = through the whole body.",
    "visible": "true = show, false = hide.",
    "build_steps.only": "Rebuild only these bodies: each is deleted first, then its steps run again.",
    "show_bodies.only": "true = the named bodies get `visible`, every other body the opposite (isolate).",
    "expected_size": "[W, D, H] the overall size should be; the difference is reported.",
    "corner_radius": "Corner radius (0 = sharp).",
    "side": "\"+x\" / \"-z\" / \"top\" / \"front\" ...: that flat OUTER side face of the body.",
    # ---- 1.0.0 part commands ----
    "at": "[x, y, z] a point on the face to pick (a hole: a point on its axis inside the body); a list of points = several faces.",
    "split_body.at": "Model coordinate of the cut along the plane's axis (with a plane_id: an optional offset).",
    "split_body.surface_id": "A surface from the surfacing tools (S1 ...) that passes right through the body.",
    "add_slot.at": "Model coordinate of the face along the plane's axis (default: the body's + side, e.g. its top).",
    "add_variable_round.at": "[x, y, z] a point on the edge to round.",
    "measure.what": "distance, angle, area or length.",
    "measure.a": "What to measure: {\"body\": name}, a face {\"body\", \"side\" / \"at\"}, or {\"point\": [x, y, z]}.",
    "measure.b": "The second item for distance / angle (same forms as a).",
    "edit_callout_text.item": "The callout's id from get_draft_info(include=[\"annotations\"]), e.g. callout:12.",
    "edit_callout_text.text": "The new wording; a line break = a new line. Linked %{...} codes must stay.",
    "edit_callout_text.fingerprint": "The fingerprint get_draft_info gave for the item (guards against a changed sheet).",
    "edit_callout_text.replace_links": "true = allow the new text to drop linked %{...} property codes.",
    "open_from_teamcenter.item_id": "The Teamcenter item ID (the part / drawing number).",
    "open_from_teamcenter.revision": "A revision to open (default: the latest).",
    "open_from_teamcenter.file": "Which file of the revision (default: its one 3D document, else its drawing).",
    "scale_body.factor": "One number (uniform, e.g. 25.4) or [sx, sy, sz] along X / Y / Z; all > 0.",
    "scale_body.about": "The point that stays put: center, min (box min corner), origin, or [x, y, z].",
    "add_coordinate_system.rotation_deg": "[rx, ry, rz] degrees about model X, Y, Z (default none).",
    "add_draft.hinge_at": "Model coordinate of the hinge plane along its axis (the faces keep their line there).",
    "add_draft.outward": "false = lean into the body (material off); true = lean outward (material on).",
    "add_groove.width": "How far in from the face's edges the step goes.",
    "add_slot.width": "Slot width.",
    "add_slot.ends": "round (like a router bit) or square.",
    "add_variable_round.start_radius": "Radius at the edge's start point (reported back).",
    "add_variable_round.end_radius": "Radius at the edge's end point.",
    "align_faces.relation": "coplanar, offset, parallel, perpendicular or concentric.",
    "delete_faces.rounds": "true = delete rounds (at the points, or every round of the body when at is omitted).",
    "intersect.target": "The body that keeps only the shared volume (keeps its name).",
    "intersect.tool": "The body it is intersected with (used up).",
    "library": "A material library name (only needed when a material name is in several libraries).",
    "set_attributes.values": "{name: value} - text, number or true / false.",
    "set_attributes.set_name": "The attribute set to store them in (made if missing).",
    "set_color.rgb": "[r, g, b] 0..255 (instead of a style name).",
    "set_material.material": "A material name from list_materials (case ignored).",
    "subtract.targets": "Bodies to cut.",
    "subtract.tools": "Bodies whose volume is removed from every target.",
    "subtract.keep_tools": "true (default) = the tool bodies stay; false = deleted afterwards.",
    "thicken.thickness": "Thickness of the new skin.",
    "thicken.new_body": "Name of the new body.",
    "thicken.inward": "false (default) = outward from the faces; true = inward.",
    "toggle_construction.to": "construction or design.",
    "sketch_shape.kind": "polygon or ellipse.",
    "sketch_shape.center": "[a, b] the center in the plane's sketch axes.",
    "sketch_shape.sides": "Polygon: number of sides (3 or more).",
    "sketch_shape.across_flats": "Polygon: flat-to-flat size (instead of radius).",
    "sketch_shape.width": "Ellipse: full width.",
    "sketch_shape.height": "Ellipse: full height.",
    "sketch_shape.rotation_deg": "Turns the shape in the plane.",
    "revolve_surface.points": "[[a, b], ...] the open line to turn, in the plane's sketch axes.",
    "revolve_surface.axis": "[[a, b], [a, b]] two points on the axis line.",
    "revolve_surface.angle_deg": "How far to turn (360 = all the way round).",
    "pattern_body.count": "Total number of bodies incl. the original.",
    "pattern_features.count": "Circular pattern: total instances.",
    "mirror_body.new_name": "Name of the new mirrored body.",
    "union.bodies": "2 or more body names; the FIRST one stays and the others merge into it.",
    "union.new_name": "Optional new name for the combined body (default: the first body's name).",
    "rename_body.new_name": "New name.",
    "measure_bodies.bodies": "Limit the measurement to these body names.",
    "show_bodies.bodies": "Bodies to show / hide (leave out = all).",
    "thin_wall.thickness": "Wall thickness.",
    "profile_body.thickness": "Thickness along the plane's normal axis.",
    "parallel_to": "Only straight edges along x / y / z.",
    "within_bbox_min": "Only edges fully inside this box: its min corner [x, y, z] (model coordinates).",
    "within_bbox_max": "Only edges fully inside this box: its max corner [x, y, z].",
    "cut_bodies": "Bodies the cut may remove material from; every other body is untouched.",
    "sketch_rectangle.width": "Size along the sketch x axis.",
    "sketch_rectangle.height": "Size along the sketch y axis.",
    "capture_view.width": "Picture width in pixels.",
    "capture_view.height": "Picture height in pixels.",
    "profile_id": "Profile from a sketch tool (P1 ...).",
    "profile_body.start": "Model coordinate where the thickness starts (leave out = symmetric about 0).",
    "add_rod.start": "[x, y, z] start point of the rod's axis.",
    "mirror_name": "Also make a mirrored copy with this name.",
    "mirror_plane": "Plane of the mirrored copy: right / front / top.",
    "face": "Side drilled from: top, bottom, left, right, front, back (+z, -z, -x, +x, -y, +y), or inside / "
            "outside (toward / away from X = 0).",
    "positions": "Hole centres in model coordinates on the face's other two axes (top / bottom: [x, y]; left / "
                 "right / inside / outside: [y, z]; front / back: [x, z]).",
    "hole_type": "simple, counterbore or countersink.",
    "bottom_angle": "Blind hole bottom: 0 = flat, 118 = drill point (degrees).",
    "counterbore_diameter": "Counterbore diameter.",
    "counterbore_depth": "Counterbore depth.",
    "countersink_diameter": "Countersink diameter at the surface.",
    "countersink_angle": "Countersink angle in degrees (default 82).",
    "pattern_features.center": "[x, y, z] point on the circular pattern's axis.",
    "edit_callout_text.break_line": "true / false: the short horizontal line between leader and text (callouts).",
    "subd_edit.action": "turn, scale, offset, delete, dissolve, fill or bridge.",
    "subd_edit.to": "bridge: the region that holds the other face.",
    "subd_edit.axis": "turn: x, y, z or [dx, dy, dz].",
    "subd_edit.about": "turn / scale: the point it happens about (default: the middle of the picked points).",
    "subd_edit.factors": "scale: [fx, fy, fz].",
    "subd_edit.lift": "offset: true = grow new faces instead of moving these.",
    "subd_edit.segments": "offset with lift, bridge: rows of new faces.",
    "subd_finish.thickness": "Open cages only: thickness of the shell; negative = on the other side.",
    "subd_fit.from_document": "The open part the body is in, if it is another one (only read).",
    "subd_place.points": "[[no, x, y, z], ...] with the numbers from subd_points; null = this coordinate stays.",
    "subd_place.on": "\"surface\" (the smooth body goes through the places) or \"cage\" (the cage points go there).",
    "subd_place.mirror": "One plane, e.g. {\"x\": 0}: the mirrored points move too.",
    "subd_points.faces": "true = also the faces, as point numbers.",
    "subd_start.shape": "cube, sheet, cylinder, torus or bar (a block bent along path).",
    "subd_start.segments": "Even rows per direction; bar: [across, up].",
    "subd_start.fit_body": "bar: wrap it onto this body right away.",
    "subd_start.from_document": "The open part fit_body is in, if it is another one.",
    "subd_start.center": "[x, y, z] centre of the cage.",
    "u_dir": "First axis of the block / cage: x, y, z, -x ... or [dx, dy, dz].",
    "v_dir": "Second axis (perpendicular to u_dir); w = u x v.",
    "select": "Regions {\"x\": [min, max], \"y\": [...], \"z\": [...]}: an element is picked when all its corners lie "
              "inside a region; a missing axis or null bound is open; equal min and max = on that plane.",
    "surface_patch.guides": "curve_ids of guide wires inside the loop (their ends on the boundary).",
    "skin_surface.guides": "Guide point lists [[x, y, z], ...], each from a point of section 1 to a point of "
                           "section 2.",
    "fit": "Fit the whole model in the window / picture.",
    "steps": "List of steps: {\"tool\": name, ...its arguments, \"label\": optional, \"optional\": true/false}.",
    "steps_file": "Path of a .json file holding the steps (instead of `steps`), for long generated lists.",
    "stop_on_error": "true = stop at the first failing step (optional steps never stop the build).",
    "check": "true = run check_design at the end.",
    "validate_only": "true = only check the steps (names, arguments); nothing is built.",
    "name_filter": "Name filter with wildcards, e.g. 'W*'.",
    "include_dimensions": "true = also the driving dimensions (long on big parts).",
    "include_physical": "true = also the mass-property variables (Mass, CoMX, Ixx ...).",
    "recursive": "true = go into sub-assemblies.",
    "max_depth": "How many assembly levels deep.",
    "include_background": "true = also list background (title block) sheets.",
    "include_obsolete": "true = also templates in Obsolete folders.",
    "accept": "true = make the current state the new baseline.",
    "template": "Full path, path relative to the template folder, or a unique file name (CompanyPart.par).",
    "x_mm": "Box corner X (mm).", "y_mm": "Box corner Y (mm).", "z_mm": "Box corner Z (mm).",
    "width_mm": "Size along +X (mm).", "depth_mm": "Size along +Y (mm).", "height_mm": "Size along +Z (mm).",
    "panels": "[{\"name\", \"x\", \"y\", \"z\", \"width\", \"depth\", \"height\"}, ...]: corner + sizes along +X / +Y / +Z.",
    "hide_dimensions": "true = hide the live 3D dimensions afterwards.",
    "origin": "[x, y, z] min corner of the box to fill.",
    "wall": "Wall thickness.",
    "move": "[dx, dy, dz] shift of the whole body.",
    "new_min": "[x, y, z] new min sides of the box (null = keep).",
    "new_max": "[x, y, z] new max sides of the box (null = keep).",
    "length": "New total length along the axis.",
    "grow": "\"end\" (+axis end moves), \"start\" (-axis end moves) or \"symmetric\" (both by half).",
    "whole_body": "true = move / rotate the whole body.",
    "use_selection": "true = work on what you selected in Solid Edge.",
    "angle": "Rotation angle in degrees (right-hand rule about the axis).",
    "axis_start": "[x, y, z] first point of the rotation axis.",
    "axis_end": "[x, y, z] second point of the rotation axis.",
    "copy_name": "Copy the whole body to the new place as a new body with this name.",
    "connected": "How neighbouring faces follow: \"extend_trim\" (default), \"tip\" or \"lift\".",
    "to_body": "Body that owns the target face.",
    "to_side": "Target face by side (\"-x\", \"top\" ...).",
    "to_at": "Target face by a point [x, y, z] on it.",
    "to_plane": "Target plane: \"top\" / \"front\" / \"right\" or a plane_id.",
    "to_offset": "Offset of the target plane.",
    "spacing": "Centre-to-centre spacing (must exceed the body's size along the axis).",
    "names": "One name per copy (default \"<body> 2\", \"<body> 3\" ...).",
    "pairs": "Body pairs to report gaps for, e.g. [[\"TOP\", \"SIDE L\"]].",
    "visible_only": "true = skip hidden bodies.",
    "per_body": "true = also each body's size.",
    "old_name": "Current body name.",
    "include_construction": "true = also list construction bodies.",
    "open_faces": "Faces left open: top, bottom, left, right, front, back; [] = closed hollow shell.",
    "radius": "Round radius.",
    "setback": "Chamfer setback (equal 45 deg when alone).",
    "setback2": "Second setback (unequal chamfer: setback on reference_face, setback2 on the other face).",
    "reference_face": "Face the setback / angle is measured on (default: on_face).",
    "on_face": "Edges lying in this face: top, bottom, left, right, front, back, +x ..., inside, outside.",
    "base": "Base plane: top, front or right.",
    "tilt_deg": "Tilt in degrees (-89 .. 89, right-hand rule about +tilt_axis).",
    "tilt_axis": "World axis the hinge line is parallel to (x / y / z).",
    "hinge": "Position of the hinge line along the plane's other in-plane axis.",
    "profile_ids": "Section profiles in loft order, e.g. [\"P1\", \"P2\", \"P3\"].",
    "path": "OPEN polyline [[a, b], ...] on the plane: the sweep path.",
    "section_profile_id": "CLOSED section profile drawn square to the path at its first point.",
    "bend_radius": "Radius at every path corner (0 = sharp corners).",
    "x": "Rectangle corner, sketch x.", "y": "Rectangle corner, sketch y.",
    "cx": "Circle centre, sketch x.", "cy": "Circle centre, sketch y.",
    "smooth": "true = one smooth curve through the points (at least 4); false = straight lines.",
    "split_at": "Point indices where the smooth curve is split into pieces (for matching loft sections).",
    "through_all": "Cuts: through everything (distance ignored).",
    "edge_round": "Round on the outline edges of the side faces.",
    "round_faces": "Which side faces get edge_round: both, start, end or none.",
    "anchor": "Two points [[a0, b0], [a1, b1]] on a straight line of the profile; scaling goes toward it.",
    "stations": "[{\"offset\", \"scale\", \"stretch\"}, ...] in loft order, at least 2 (see the tool's description).",
    "end": "[x, y, z] end point of the rod's axis.",
    "formula": "Solid Edge formula text, e.g. 'Width/2' or '18 mm'.",
    "create_if_missing": "true = create the variable if it doesn't exist.",
    "unit": "Unit of a new variable: length, angle or scalar.",
    "property_set": "Property set: Custom (default), SummaryInformation, ProjectInformation ...",
    "format": "step, x_t, stl, iges (parts / assemblies); pdf, dxf, dwg (drawings).",
    "file_name": "Name of the exported file (default: from the document).",
    "confirm": "Must be exactly \"EDIT SAVED PARTS\" (for a change the user asked for).",
    "allow": "true = allow; false = withdraw the permission.",
    "draft": "The drawing: its name (e.g. \"Draft3\") or full path.",
    "views": "Which views: top, front, right, dimetric (default all four; top / right need front).",
    "scale": "Override the fit-to-page scale: \"1:8\" or 0.125.",
    "model": "Which linked part, when the drawing links several (file name).",
    "area_mm": "Override the free area: [x0, y0, x1, y1] in sheet mm.",
    "sheet": "Sheet name (default: the active sheet).",
    "hidden_edges": "true = draw hidden (dashed) edges; false (default) = without them.",
    "style": "Dimension style of the drawing (e.g. the company style); default = the drawing's active style.",
    "text_scale": "Dimension text scale (e.g. 1.5); default = the style's.",
    "round_off": "Dimension round-off: \"1/64\", \"1/16\" ... or \"0.01\"; default = the style's.",
    "offset_mm": "Distance of the dimension line from the view (sheet mm, default 10).",
    "save": "true = save before closing; false (default) = discard changes.",
    "filter_text": "Only presets whose name contains this text.",
    "note": "Free note stored with the preset.",
    "overwrite": "true = replace a preset with the same name.",
    "setting": "Name of a saved hole preset (list_hole_settings) - supplies type, sizes, depth.",
    "features": "Feature names to pattern (features_created from add_holes / add_hole_feature, or list_features).",
    "axis1": "Rectangular pattern: first direction (x / y / z).",
    "count1": "Instances along axis1 (incl. the original).",
    "spacing1": "Spacing along axis1.",
    "axis2": "Optional second direction.",
    "count2": "Instances along axis2.",
    "spacing2": "Spacing along axis2.",
    "lift_segments": "Rows of side faces made by a lift.",
    "corner": "[x, y, z] min corner of the block in its u / v / w frame.",
    "loops": "[s_u, s_v0, s_v1, s_w_base, s_w_top] support-loop distances from the edges (smaller = tighter).",
    "dome": "The top's perimeter drops by this while its centre stays at full height.",
    "dome_extra_v0": "Extra dome drop along the v = 0 side.",
    "bulge_u": "Outward bulge of the u sides' centres.",
    "bulge_v0": "Outward bulge of the v = 0 side.",
    "bulge_v1": "Outward bulge of the v = V side.",
    "taper": "Narrowing of one u side toward v = V.",
    "taper_side": "Which u side tapers: \"max\" or \"min\".",
    "view1": "First view of the curve: top, front or right.",
    "points1": "2D points in view1's model axes (top [x, y], front [x, z], right [y, z]).",
    "view2": "Second view of the curve.",
    "points2": "2D points in view2's model axes.",
    "boundary": "curve_ids forming a CLOSED loop, in order (ends meet exactly).",
    "sections": "Exactly 2 sections: {\"plane\": front / right / top, \"points\": [[x, y, z], ...]}.",
    "surfaces": "surface_ids to turn into the body.",
    "method": "\"intersect\" (oversized crossing surfaces) or \"stitch\" (closed set meeting exactly).",
    "surface": "surface_id that crosses the body completely.",
    "remove_toward": "[dx, dy, dz] pointing to the side to REMOVE, e.g. [0, 0, 1] = everything above.",
    "view": "current, iso, front, top, right, left, back, bottom, dimetric or trimetric.",
    "start_view": "Standard view applied first (iso, front, top ...).",
    "capture": "true = return a picture of the result.",
    # ---- shapes, soft bodies, bars, PDFs ----
    "document_a": "Part that holds the first body (default: the active document).",
    "document_b": "Part that holds the second body (default: the active document).",
    "body_a": "First body: the original.",
    "body_b": "Second body: the copy to check against it.",
    "piece_a": "One piece of the first body, when it holds several (number from read_shape).",
    "piece_b": "The same for the second body.",
    "section_outlines.at": "Places of the cuts along the plane's axis, up to 30: heights for top, depths for front, x for right.",
    "section_outlines.plane": "top, front, right, or a tilted one: {point: [x, y, z], normal: [x, y, z]}.",
    "section_outlines.points": "This many points at even distances instead of lines and arcs: for section_body.",
    "section_outlines.tolerance": "How far lines and arcs may be off the real outline (default 0.1 mm).",
    "compare_shapes.tolerance": "Differences up to this size count as equal (default 0.01 mm).",
    "get_draft_info.find": "A word, or a list of words: only the texts, dimensions, callouts, blocks and table rows that contain it.",
    "read_shape.piece": "Only this piece of a body that holds several.",
    "read_shape.new_name": "Name of the new body in the steps file.",
    "read_shape.to_origin": "true = the copy stands on z = 0, centred; false = it lands where the original is.",
    "read_shape.faces": "true = every face with its exact data as well.",
    "arrows": "\"inside\" or \"outside\" of the extension lines.",
    "text_position": "Where the value sits: \"center\", \"start\" or \"end\" (past that end of the line).",
    "extension_align": "true = both extension lines stop the same distance from the model.",
    "extension_gap": "That distance, in text heights.",
    "add_drawing_views.dimension_room_mm": "Free room for dimensions inside the sheet border (default 20 mm).",
    "add_annotation.break_line": "Callouts: the short level line between leader and text (true = on).",
    "place_block.blocks": "Several blocks in one call: a list with block, view, body ... for each; all are placed or none.",
    "set_table_cells.delete_rows": "Row numbers to delete.",
    "import_mesh.path": "The .obj file. It is only read.",
    "import_mesh.document": "The active part to build in. Without it the pieces are only listed.",
    "import_mesh.pieces": "Only these pieces (default all).",
    "import_mesh.names": "Other names for the bodies, one per piece.",
    "import_mesh.file_units": "What the numbers in the file mean: mm, cm, m, in or ft. Blender's default is m.",
    "import_mesh.up": "The file's upright axis: y (usual for .obj) or z.",
    "import_mesh.mirror": "Completes a half model: [\"x\"], [\"y\"] or both. [] = nothing is mirrored.",
    "import_mesh.smooth": "true = smooth a coarse cage first, false = never; default: only when it is certain.",
    "import_mesh.origin": "keep, or bottom_center: the model stands on z = 0, centred.",
    "recreate_shape.source_document": "The open part to copy from; it is not changed.",
    "recreate_shape.bodies": "Bodies of the source to copy (default all).",
    "recreate_shape.exact_copy": "true = a body that can't be rebuilt is copied exactly as one plain body; false = it is left out.",
    "spline_surface.order_u": "Degree + 1 in the first direction.",
    "spline_surface.order_v": "Degree + 1 in the second direction.",
    "spline_surface.count_u": "Number of poles in the first direction.",
    "spline_surface.count_v": "Number of poles in the second direction.",
    "spline_surface.poles": "All control points [x, y, z], first direction running fastest.",
    "spline_surface.knots_u": "Knot values, first direction (count + order of them).",
    "spline_surface.knots_v": "Knot values, second direction.",
    "spline_surface.weights": "Weights, only for a rational surface.",
    "extend": "How far the surface runs on past its open sides, so that it crosses a body completely.",
    "dome_face.height": "How far the edges of the face drop below its middle.",
    "edge": "0 = one full crown, soft all over; > 0 = level in the middle, falling off within this distance from the edges; or the profile itself, [[distance from the edge, drop], ...].",
    "pad_face.thickness": "Thickness at the middle of the pad.",
    "pad_face.crown": "How much thinner the pad is along its outline.",
    "pad_face.inset": "The pad ends this far inside the edges of the face.",
    "round_top": "Radius of the edges around the top.",
    "round_bottom": "Radius of the edges around the underside.",
    "round_corners": "Radius of the upright edges; one number, or one per corner.",
    "soft_block.outline": "[[u, v] or [u, v, bulge], ...] outline seen from the top, instead of a box (bulge = curved side).",
    "soft_block.bow": "The sides of a box curved outwards this much (inside the size); < 0 = pulled in.",
    "soft_block.end_height": "Another height at the far (v) end: a wedge.",
    "soft_block.dome_top": "Crown of the top: how far its edges lie below its middle.",
    "soft_block.dome_bottom": "The same for the underside.",
    "soft_block.dome_sides": "The same for the sides; one number, or one per side.",
    "mirror_part.source": "The open, saved part to mirror.",
    "mirror_part.ordered": "true = the new part is Ordered instead of Synchronous.",
    "cut_boxes.targets": "The bodies to cut; only these are touched.",
    "cut_boxes.boxes": "Boxes to take out: x, y, z (lowest corner), width, depth, height for each.",
    "intersect.tools": "The bodies the target is intersected with.",
    "add_plane.point": "[x, y, z] a point on the plane: the sketch's zero point.",
    "add_plane.normal": "[x, y, z] the direction the plane looks.",
    "add_plane.x_dir": "[x, y, z] the direction of the sketch's x axis.",
    "sketch_from_points.splines": "Exact spline curves between points, as read_shape gives them.",
    "add_rod.end_diameter": "Diameter at the end: a tapered rod.",
    "sketch_profile.exact": "true = true lines and tangent arcs instead of one smooth curve.",
    "add_round.near": "[[x, y, z], ...] a point on each edge to round.",
    "add_round.sharp": "true = every edge that is still sharp.",
    "skin_surface.closed": "true = every curve is a closed loop.",
    "add_bar.size": "Diameter, or [width, height] of a rectangular bar.",
    "add_bar.sizes": "One size per point of the path: a taper.",
    "add_bar.section": "\"round\", \"rect\", or an own outline around the path.",
    "add_bar.turn": "Twist in degrees; one, or one per point of the path.",
    "add_bar.up": "The direction the height of the section looks (default z).",
    "add_bar.ends": "How the ends are cut: \"square\", \"level\", a direction, or to fit a round tube; [start, end] for two different ones.",
    "round_edges": "Radius of the edges along the body.",
    "round_ends": "Radius around the end faces; one, or [start, end].",
    "read_pdf.source": "Full path of the PDF.",
    "read_pdf.pages": "\"2\", \"1-3\" or \"2,5\".",
    "read_pdf.region": "[left, top, right, bottom] as fractions 0-1 of one page: zoom.",
    "read_pdf.pictures": "false = comments and text only.",
    "section_body.loop": "true = the last section runs back into the first: a ring.",
}

WORKFLOWS = [
    ("Start", "get_session_info -> list_templates -> new_part (CompanyPart), or use the new part you already have open",
     "Mode (Teamcenter on / off) and the documents decide what the server may change."),
    ("Box furniture (casegoods)", "add_panels (all boxes) -> mirror_body / pattern_body -> add_holes / "
     "add_hole_feature -> add_round / add_chamfer -> check_design -> measure_bodies -> capture_view",
     "add_panels takes inches directly (units=\"in\")."),
    ("Shaped piece from a drawing", "add_body -> sketch_profile / sketch_from_points / sketch_rectangle -> extrude; "
     "or profile_body in one call -> add_round", "Trace outlines as corners + radii."),
    ("Angled / leaning parts", "add_plane (tilted) -> sketch_* on its plane_id -> extrude; or move_faces to tilt a "
     "face of an existing body", "Check the plane's normal in the result."),
    ("Round, turned and bent parts", "add_rod (legs, dowels); revolve (turned feet, knobs); sweep (bent tubes, "
     "rails); thin_wall to hollow", ""),
    ("Change an existing model", "get_selection (\"this\") -> move_faces / edit_body / set_length / replace_face -> "
     "check_changes -> check_design", "Edit in place instead of rebuilding; other bodies stay untouched."),
    ("Resize a whole part", "measure_bodies -> stretch (axis, new_size or change, keep) -> check_design -> "
     "measure_bodies", "One call per resize; end pieces slide whole. Never body by body."),
    ("Soft / upholstered pieces", "soft_block (cushions, backs) -> pad_face (pads on panels) -> dome_face (a crown on a "
     "face); section_body (shells, curved backs); add_bar (legs, rails, tube frames)", "Subdivision tools only for "
     "shapes these don't cover."),
    ("Imported or Blender model -> editable part", "open_3d_file -> new_part -> recreate_shape -> check_design",
     "The comparison with the original is part of the answer."),
    ("Free-form surfaces", "curve_3d / cross_curve -> surface_patch / extrude_surface / skin_surface -> "
     "surfaces_to_solid or cut_with_surface", "Curves that meet must share exact end points."),
    ("Whole model fast", "build_steps (one call, all steps checked first, progress on the status bar; "
     "only=[...] rebuilds named bodies)", "The way the design skills build models."),
    ("Edit a Teamcenter part", "open + check out the part -> ask for the change -> allow_editing -> edit tools -> "
     "you save / check in", "Your request is the yes; it lasts until Solid Edge closes (all parts, all chats)."),
    ("Finish (offline scratch)", "show_sketches(false) -> save_scratch and / or export -> close_scratch", ""),
    ("Start a drawing", "new_drawing(template) -> add_drawing_views(draft) -> add_drawing_dimensions(draft)",
     "Then add detail dimensions by hand."),
    ("Drawings, assemblies, properties (read)", "get_draft_info, list_occurrences, get_file_properties, "
     "get_mass_properties, list_variables", "Read only: safe on Teamcenter files."),
]

MODES = [
    ("How the mode is found", "\"Teamcenter\" in the Solid Edge title bar (unreadable = online, the safer side)",
     "No \"Teamcenter\" in the title bar"),
    ("Templates", "Teamcenter-stored templates (Solid Edge's local copy)", "Local folder C:\\Solid Edge 2026\\Template"),
    ("new_part", "Part stays UNSAVED in memory; returns its name (Part4)", "Saved at once in C:\\SE_MCP_Scratch; "
     "returns the path"),
    ("Parts the tools may change", "Never-saved parts (new_part's or one you opened as new) + checked-out saved / "
     "Teamcenter parts you ask to change (allow_editing)", "Files in C:\\SE_MCP_Scratch + never-saved parts"),
    ("Saved / Teamcenter parts", "Only after allow_editing (once per Solid Edge session); read-only (not checked "
     "out) parts always refused", "Never (Save As into the scratch folder to work on a copy)"),
    ("Save / close", "You (into Teamcenter); the server never saves", "save_scratch / close_scratch on scratch files"),
    ("Export / file properties", "Refused", "Available (export into C:\\SE_MCP_Scratch\\exports)"),
    ("Read tools", "Every open document, Teamcenter included", "Same"),
]

NEVER = [
    "Never starts Solid Edge - it only attaches to the one you have running.",
    "Never checks in, checks out, revises, saves to or deletes from Teamcenter.",
    "Never saves over an existing file; writes go to C:\\SE_MCP_Scratch only.",
    "Never changes a saved / Teamcenter part you did not ask it to change (allow_editing, online, once "
    "per Solid Edge session).",
    "Never recomputes a part (it can wipe synchronous geometry) and never updates drawing views or mass properties.",
    "Logs every change (tool, arguments, document, time) in %LOCALAPPDATA%\\SolidEdgeMCP\\logs\\actions.log.",
    "No 'run any code' tool: Claude can only use the tools listed here.",
]

# ---- styling ----------------------------------------------------------------------------------------------------
FONT = "Arial"
NAVY = "1F3864"
HEAD_FILL = PatternFill("solid", start_color=NAVY)
HEAD_FONT = Font(name=FONT, bold=True, color="FFFFFF", size=10)
BODY_FONT = Font(name=FONT, size=10)
BOLD = Font(name=FONT, size=10, bold=True)
MONO = Font(name="Consolas", size=9)
TITLE = Font(name=FONT, size=16, bold=True, color=NAVY)
SUB = Font(name=FONT, size=10, italic=True, color="595959")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
BAND = PatternFill("solid", start_color="F2F5FA")
KIND_FILL = {READ: "E2EFDA", VIEW: "DDEBF7", PART: "FCE4D6", FILE: "FFF2CC", SETTINGS: "EDEDED"}


def header(ws, row: int, names: list[str], widths: list[int]) -> None:
    for i, (n, w) in enumerate(zip(names, widths), start=1):
        c = ws.cell(row=row, column=i, value=n)
        c.font, c.fill, c.border = HEAD_FONT, HEAD_FILL, BORDER
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[row].height = 30


def cell(ws, row: int, col: int, value, font=BODY_FONT, fill=None):
    c = ws.cell(row=row, column=col, value=value)
    c.font, c.alignment, c.border = font, WRAP, BORDER
    if fill is not None:
        c.fill = fill
    return c


def type_text(s: dict) -> str:
    if "anyOf" in s:
        return " or ".join(type_text(x) for x in s["anyOf"] if x.get("type") != "null")
    t = s.get("type", "any")
    if t == "array":
        return "list of " + type_text(s.get("items", {}))
    return {"string": "text", "number": "number", "integer": "whole number", "boolean": "true / false",
            "object": "object"}.get(t, t)


def default_text(v) -> str:
    if v is None:
        return "(none)"
    if isinstance(v, bool):
        return "true" if v else "false"
    return json.dumps(v) if not isinstance(v, (int, float)) else f"{v:g}"


def main(out: Path) -> None:
    data = json.loads(subprocess.run([str(VENV_PY), "-c", DUMP], capture_output=True, text=True, check=True,
                                     encoding="utf-8").stdout)
    version, tools = data["version"], data["tools"]
    tools.sort(key=lambda t: (AREA_ORDER.index(t["_module"]) if t["_module"] in AREA_ORDER else 99, t["name"]))
    missing = [t["name"] for t in tools if t["name"] not in T]
    today = dt.date.today().isoformat()

    wb = Workbook()
    wb.calculation.fullCalcOnLoad = True

    # Overview
    ov = wb.active
    ov.title = "Overview"
    ov["A1"] = "Solid Edge MCP server - tool guide"
    ov["A1"].font = TITLE
    ov["A2"] = (f"Server {version} - {len(tools)} tools - generated {today} from the live server "
                f"(dev\\scripts\\tool_guide.py). Under construction: tools are built and tested one by one.")
    ov["A2"].font = SUB
    ov["A4"] = ("How to use it: you talk to Claude in plain words (chat panel in Solid Edge, or VS Code); Claude "
                "picks these tools and calls them. You never type the calls yourself - the 'Claude calls' column "
                "only shows what happens behind your request. Sheets: Tools (one row per tool), Parameters (every "
                "input of every tool), Workflows (which tools work together), Online vs Offline (Teamcenter rules).")
    ov["A4"].font, ov["A4"].alignment = BODY_FONT, WRAP
    ov.merge_cells("A4:D4")
    ov.row_dimensions[4].height = 58
    header(ov, 6, ["Area", "What it covers", "Tools", "Tool names"], [30, 70, 8, 80])
    r = 7
    for mod, name, what in AREAS:
        names = ", ".join(t["name"] for t in tools if t["_module"] == mod)
        cell(ov, r, 1, name, BOLD)
        cell(ov, r, 2, what)
        cell(ov, r, 3, f'=COUNTIF(Tools!$B$2:$B${len(tools) + 1},A{r})').alignment = Alignment(horizontal="center",
                                                                                              vertical="top")
        cell(ov, r, 4, names, MONO)
        r += 1
    cell(ov, r, 1, "Total", BOLD)
    cell(ov, r, 2, "")
    cell(ov, r, 3, f"=SUM(C7:C{r - 1})", BOLD).alignment = Alignment(horizontal="center", vertical="top")
    cell(ov, r, 4, "")
    r += 2
    header(ov, r, ["What a tool changes", "Meaning", "Tools", ""], [30, 70, 8, 80])
    ov.cell(row=r, column=4).fill = PatternFill(fill_type=None)
    ov.cell(row=r, column=4).border = Border()
    meanings = [
        (READ, "Looks only; works on every open document, Teamcenter files included."),
        (VIEW, "Camera, pictures, show / hide; no geometry or property change."),
        (PART, "Creates or changes geometry, bodies or variables - only in parts the server may change."),
        (FILE, "Saves, closes, exports, sets file properties, or the edit permission (rules per mode)."),
        (SETTINGS, "Writes only the server's own settings file; Solid Edge is not touched."),
    ]
    first = r + 1
    for kind, meaning in meanings:
        r += 1
        cell(ov, r, 1, kind, BOLD, PatternFill("solid", start_color=KIND_FILL[kind]))
        cell(ov, r, 2, meaning)
        cell(ov, r, 3, f'=COUNTIF(Tools!$D$2:$D${len(tools) + 1},A{r})').alignment = Alignment(
            horizontal="center", vertical="top")
    r += 1
    cell(ov, r, 1, "Total", BOLD)
    cell(ov, r, 2, "")
    cell(ov, r, 3, f"=SUM(C{first}:C{r - 1})", BOLD).alignment = Alignment(horizontal="center", vertical="top")
    r += 2
    ov.cell(row=r, column=1, value="What the server never does").font = BOLD
    for line in NEVER:
        r += 1
        c = ov.cell(row=r, column=1, value="- " + line)
        c.font = BODY_FONT
        ov.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
    ov.freeze_panes = "A7"

    # Tools
    ws = wb.create_sheet("Tools")
    cols = ["#", "Area", "Tool", "Solid Edge command (closest)", "What it changes", "Works where", "What it does (plain words)",
            "When to use it / tips", "What you get back", "You could say", "Claude calls (example)",
            "Parameters (name: type = default)", "Full description from the server"]
    header(ws, 1, cols, [5, 20, 22, 42, 16, 26, 60, 50, 40, 38, 60, 48, 90])
    for i, t in enumerate(tools, start=1):
        row = i + 1
        name = t["name"]
        ro = bool((t.get("annotations") or {}).get("readOnlyHint"))
        kind = READ if ro else KIND.get(name, PART)
        where = WHERE.get(name, ANY_DOC if ro else MAY_CHANGE)
        plain, when, returns, say, call = T.get(name, ("(no plain text yet - see the full description)", "",
                                                       "", "", ""))
        sch = t["inputSchema"]
        req = set(sch.get("required", []))
        params = []
        for k, v in sch.get("properties", {}).items():
            params.append(f"{k}: {type_text(v)}" + ("  (required)" if k in req else f" = {default_text(v.get('default'))}"))
        fill = BAND if i % 2 == 0 else None
        cell(ws, row, 1, i, fill=fill)
        cell(ws, row, 2, AREA_NAME.get(t["_module"], t["_module"]), fill=fill)
        cell(ws, row, 3, name, Font(name="Consolas", size=10, bold=True), fill)
        cell(ws, row, 4, SE_CMD.get(name, "(not mapped yet)"), fill=fill)
        cell(ws, row, 5, kind, fill=PatternFill("solid", start_color=KIND_FILL[kind]))
        cell(ws, row, 6, where, fill=fill)
        cell(ws, row, 7, plain, fill=fill)
        cell(ws, row, 8, when, fill=fill)
        cell(ws, row, 9, returns, fill=fill)
        cell(ws, row, 10, say, fill=fill)
        cell(ws, row, 11, call, MONO, fill)
        cell(ws, row, 12, "\n".join(params) if params else "(none)", MONO, fill)
        cell(ws, row, 13, " ".join(t["description"].split()), Font(name=FONT, size=9), fill)
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(tools) + 1}"

    # Parameters
    ps = wb.create_sheet("Parameters")
    header(ps, 1, ["Tool", "Area", "Parameter", "Type", "Required?", "Default", "Meaning"],
           [22, 20, 22, 22, 10, 16, 90])
    row = 2
    for t in tools:
        sch = t["inputSchema"]
        req = set(sch.get("required", []))
        for k, v in sch.get("properties", {}).items():
            meaning = P.get(f"{t['name']}.{k}") or P.get(k) or "(see the tool's full description)"
            cell(ps, row, 1, t["name"], Font(name="Consolas", size=10, bold=True))
            cell(ps, row, 2, AREA_NAME.get(t["_module"], t["_module"]))
            cell(ps, row, 3, k, MONO)
            cell(ps, row, 4, type_text(v))
            cell(ps, row, 5, "yes" if k in req else "no")
            cell(ps, row, 6, "" if k in req else default_text(v.get("default")), MONO)
            cell(ps, row, 7, meaning)
            row += 1
    ps.freeze_panes = "D2"
    ps.auto_filter.ref = f"A1:G{row - 1}"

    # Workflows
    wf = wb.create_sheet("Workflows")
    header(wf, 1, ["Job", "Tools, in order", "Tip"], [32, 100, 50])
    for i, (job, chain, tip) in enumerate(WORKFLOWS, start=2):
        cell(wf, i, 1, job, BOLD)
        cell(wf, i, 2, chain, MONO)
        cell(wf, i, 3, tip)
    wf.freeze_panes = "A2"

    # Online vs Offline
    md = wb.create_sheet("Online vs Offline")
    header(md, 1, ["", "ONLINE (Teamcenter on)", "OFFLINE (Teamcenter off)"], [30, 70, 60])
    for i, (what, on, off) in enumerate(MODES, start=2):
        cell(md, i, 1, what, BOLD)
        cell(md, i, 2, on)
        cell(md, i, 3, off)
    md.freeze_panes = "A2"

    for sheet in wb.worksheets:
        sheet.sheet_view.zoomScale = 90
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    n_params = sum(len(t["inputSchema"].get("properties", {})) for t in tools)
    no_meaning = [f"{t['name']}.{k}" for t in tools for k in t["inputSchema"].get("properties", {})
                  if not (P.get(f"{t['name']}.{k}") or P.get(k))]
    print(json.dumps({"out": str(out), "version": version, "tools": len(tools), "parameters": n_params,
                      "tools_without_text": missing, "parameters_without_meaning": no_meaning}, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)

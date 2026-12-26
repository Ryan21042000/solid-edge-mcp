# Solid Edge MCP Server

Lets Claude (desktop app or Claude Code) read and carefully edit a **running** Siemens Solid Edge 2025 or 2026 session
through COM. Local stdio MCP server, Python 3.11, `pywin32`, `mcp` 2.x (`MCPServer`). Windows only.

> **Status: 1.0.1 (2026-12-15; 1.0.0 = the first official release, 2026-12-13); not reviewed by IT yet.** See `CHANGELOG.md`.

> Safety: the server only **attaches** to a running Solid Edge, never starts one, never calls Teamcenter/SEEC write
> APIs, never saves, checks in or checks out, changes a Teamcenter file only after you allow it
> (`allow_editing`, Teamcenter mode), and logs every write. Rules: `core/safety.py`,
> `core/environment.py`.

## Layout

```
solid-edge-mcp/
  pyproject.toml                package metadata, dependencies, `solid-edge-mcp` command
  src/solid_edge_mcp/
    server.py                   entry point (`python -m solid_edge_mcp`)
    app.py                      MCPServer, COM worker, server instructions, run/write helpers
    tools/                      the MCP tools, one module per area (info, view, bodies, holes, sketches,
                                builders, finishing, files)
    core/                       COM worker thread, safety rules, environments, units, data paths
    se/                         Solid Edge operations (plain data in and out, run on the COM thread)
  tests/unit/                   no Solid Edge needed: `python -m pytest`
  tests/live/                   need a running Solid Edge (scratch parts only)
```

Runtime data lives outside the code, in `%LOCALAPPDATA%\SolidEdgeMCP\` (env `SE_MCP_DATA` overrides):
`logs\server.log`, `logs\actions.log` (every write), `logs\calls.log` (every tool call with its time in ms) and `hole_settings.json` (our own hole presets).
Scratch documents: `C:\SE_MCP_Scratch` (env `SE_MCP_SCRATCH`).

## Install

```powershell
cd "C:\RYAN\SE MCP\solid-edge-mcp"
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

### Behind the corporate proxy (SSL inspection)

A fresh venv ships an old pip that doesn't trust the proxy's certificate. Bootstrap once with the Windows CA bundle,
then plain `pip install` works (pip ≥ 24.2 uses the Windows certificate store):

```powershell
# export Windows root + intermediate certs (includes the corporate proxy CA)
$out = ".certs\windows-ca-bundle.pem"; New-Item -ItemType Directory -Force .certs | Out-Null
$sb = New-Object System.Text.StringBuilder
foreach ($s in 'Cert:\LocalMachine\Root','Cert:\CurrentUser\Root','Cert:\LocalMachine\CA') {
  foreach ($c in Get-ChildItem $s) { [void]$sb.AppendLine("-----BEGIN CERTIFICATE-----")
    [void]$sb.AppendLine([Convert]::ToBase64String($c.RawData,'InsertLineBreaks'))
    [void]$sb.AppendLine("-----END CERTIFICATE-----") } }
[IO.File]::WriteAllText((Resolve-Path .).Path + "\$out", $sb.ToString())
.\.venv\Scripts\python.exe -m pip install --cert $out --upgrade pip truststore
```

Don't disable SSL verification and don't use `--trusted-host`.

## Register in Claude desktop

Add to `%APPDATA%\Claude\claude_desktop_config.json` (merge into the existing file; keep other keys):

```json
{
  "mcpServers": {
    "solid-edge": {
      "command": "C:\\RYAN\\SE MCP\\solid-edge-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "solid_edge_mcp"]
    }
  }
}
```

Then **fully quit** Claude desktop (tray icon → Quit) and start it again. Solid Edge must be running when you use the tools.

## Register in Claude Code

Project scope: the workspace's `.mcp.json` (here `SE MCP\.mcp.json`) starts the server with
`.venv\Scripts\python.exe -m solid_edge_mcp`; approve it once when Claude Code asks (or in `/mcp`). Only that
workspace loads the tools. To make it available in every workspace instead:
`claude mcp add --scope user solid-edge -- "<venv python>" -m solid_edge_mcp` (and remove the project file).

Run `/mcp` (reconnect) in open sessions after a server change.

## Tools (Phase 2, read-only)

| Tool | What it returns |
|---|---|
| `get_session_info` | SE version, open documents, Teamcenter flag, active doc |
| `get_active_document` | name, path, type, display units, modeling mode, flags |
| `list_variables` / `get_variable` | variables (and optionally dimensions): value mm/deg, formula |
| `get_file_properties` | all property sets (Summary, Project, Custom, ...) |
| `get_mass_properties` | stored mass/volume/area/CoM + bounding box (mm); never recomputes |
| `list_features` | part feature tree with status |
| `list_occurrences` | assembly tree + quantity rollup |
| `capture_view` | PNG of the model window (camera restored afterwards) |
| `rotate_view` | orbit the view so all bodies turn together (like middle-mouse drag); camera only, view left rotated |
| `check_design` | envelope vs expected size, real (solid) overlaps between bodies, gaps between named pairs |
| `get_selection` | what the user selected (faces, bodies, PathFinder items) with the design body each belongs to |
| `check_changes` | bodies the user added / removed / resized / moved since the server's last write to the part |
| `measure_bodies` | bounding-box W×D×H of the bodies shown on screen (hidden skipped), mm (default) or inches + 1/32" fractions, plus their envelope and a ready-to-show `reply` table; any part, Teamcenter included |
| `list_templates` | template files to choose from: Teamcenter-stored ones online, local ones offline |

## Tools (Phase 3, write: scratch documents only)

`build_steps` runs a whole list of the tool calls below on one part in ONE call: every step is validated first
(tool, argument names, required arguments), each step goes through the normal tool (same safety rules and logs),
it stops at the first error with the steps not run, reports MCP progress per step and ends with `check_design`.
`only=[body names]` deletes and rebuilds just those bodies. A 6-step box builds in about 3 s.

**Soft and curved shapes** (exact, native bodies; edit them afterwards with `move_faces`, `resize_rounds`, `add_round`):
- `soft_block`: a padded block from a box or an outline: crowned top / bottom / sides, rounded corners and edges, wedge height, any
  direction. `edge` = 0: one full crown; > 0: level in the middle, falling off near the outline. 1-4 s, exact overall size.
- `dome_face`: a crown on a face of a body (flat, cylindrical, free-form). `pad_face`: an even, crowned layer on a face of another body.
- `add_bar`: a round, square or free section along a path: straight, bent, smoothly curved, closed ring; tapered, twisted, hollow; ends cut
  square, level or to any direction. `section_body`: one smooth solid through any number of cross-sections in space.

**Subdivision** (under development): by numbers `subd_start` (cube, sheet, cylinder, torus or a block bent along a path) -> `subd_points` (read) ->
`subd_place` (points to exact places, the smooth body goes through them) / `subd_edit` / `subd_fit` (wrap onto a body or mesh) -> `subd_finish`.
Live test: `tests/live/live_subd_numbers.py`. By hand: `subd_start` (smooth cube cage) -> `subd_loop_cut` (edge loops at exact positions)
-> `subd_move` (cage faces / edges picked by regions; tip = move, lift = extrude; dry_run) -> `subd_crease` (edge
sharpness 0-3) -> `subd_finish` (the smooth body becomes a named design body). Live test:
`tests/live/live_subdivision.py`. Cuts, holes, unions and copies of such a body: the server makes a normal body of it first, its cage stays
hidden in the part. `add_seam`: sewn lines, double lines and piping on soft bodies (`tests/live/live_seams.py`).

**Surfacing** (0.6.0, curve / surface network): `curve_3d` (3D curve through points), `cross_curve` (3D curve
from two view outlines) -> `surface_patch` (closed loop of curves + guide wires), `extrude_surface` (from a sketch
profile), `skin_surface` (any number of curves; 2 sections with guides) -> `surfaces_to_solid` (intersect = mutual trim of oversized
surfaces, or stitch a closed set; ends as a named design body) or `cut_with_surface` (remove one side of a body).
`list_surfaces` lists the ids (C1 / S1, valid until the server restarts). Live test: `tests/live/live_surfacing.py`.

**Exact shapes** (copy a 3D file or another part's body): `open_3d_file` (STEP, SolidWorks .sldprt, Parasolid, IGES, ACIS: a new
unsaved part; the original is only copied) -> `new_part` -> `recreate_shape(document, source_document)`. Every body is read face by face, built
again with native features and compared with the original (`max_difference`, normally below 0.01 mm). A body too sculpted for
that is copied exactly as one plain body, and the answer says which and why. Inside one part: `read_shape` (sizes + steps) ->
`build_steps` -> `compare_shapes`. Blender models: `import_mesh` reads the .obj itself (whole, half or cage) and builds every piece in one call. Other meshes (.stl) open as mesh bodies; `recreate_shape` makes them real. Too sculpted for that: `section_outlines`
cuts through the body and gives the outlines as lines, arcs, circles or even points for the sketch tools and `section_body`.
`spline_surface`: an exact free-form surface from its B-spline numbers.

### Two working environments (2026-11-27)

The server works in one of two environments, decided by Solid Edge's title bar (`src/solid_edge_mcp/core/environment.py`
holds the rules). `get_session_info` reports which one is active, and every write result and refusal names it.

| | **Online** (Teamcenter on) | **Offline** (Teamcenter off) |
|---|---|---|
| Detected by | title bar shows "Teamcenter" | anything else |
| Templates (`list_templates`) | Teamcenter-stored (Solid Edge's local copy, `SEEC\...\Admin\Solid Edge Templates`) | local, the Solid Edge `Template` folder (e.g. `C:\Solid Edge 2026\Template`) |
| `new_part` | part kept **unsaved** in memory, returns its name ("Part4") | saved at once in `C:\SE_MCP_Scratch`, returns the path |
| Server may change | unsaved parts; saved / Teamcenter parts (checked out) after you allow it once per Solid Edge session (`allow_editing`) | only files in `C:\SE_MCP_Scratch` |
| Save / close | **you** (you save into Teamcenter) | `save_scratch` / `close_scratch` |
| `export`, `set_file_property` | refused | available |
| Read tools | every open document, Teamcenter files included | same |

Teamcenter files and your own documents are never changed without your permission (online: `allow_editing`;
the server never saves them), and every write is logged to
`%LOCALAPPDATA%\SolidEdgeMCP\logs\actions.log`. Online, once you save the part into Teamcenter it is a Teamcenter file and every write tool
refuses it until you allow editing it. If the server restarts (e.g. `/mcp` reconnect), it can't change parts it created before.
Solid Edge's own Teamcenter "Offline mode" still shows Teamcenter in the title bar, so it counts as online.

Parts are **synchronous and multi-body**, built the way you work: Add Body → name → geometry.

| Tool | What it does |
|---|---|
| `new_part` | new synchronous part from a template you choose: kept unsaved from a Teamcenter template (online), or saved straight into the scratch folder (offline) |
| `add_body` | start a new named design body (like Add Body + typing the name) |
| `add_panel` | box geometry for the new body: corner x/y/z + width/depth/height (mm) |
| `add_panels` | a whole list of box bodies in ONE call (mm or inches), each checked + overlap check |
| `add_hollow_profile` | rectangular hollow section along X/Y/Z: `tube` (1 body, optional corner radius) or `boards` (4 plate bodies); any wall |
| `edit_body` | move a body, or move one side of it, **in place** (synchronous face moves); other bodies untouched |
| `delete_body` | remove one wrong body (dry run first); refuses shared features and the part's only body |
| `add_holes` | round holes (many per call) into one body from a face (top/inside/+x...), blind depth or through; volume-checked |
| `add_hole_feature` | real SE Hole features: simple / counterbore / countersink, flat or 118° bottom, blind or through; volume-checked |
| `list_hole_settings` | read-only: named hole presets in `hole_settings.json` in the data folder (seeded from Solid Edge saved settings) |
| `save_hole_setting` | add a named hole preset to our own profile (Solid Edge's Custom.XML is never written) |
| `add_plane` | reference plane for angled / tilted panels (base + offset + tilt about a hinge line); returns plane_id + its exact sketch frame |
| `thin_wall` | hollow a body to a wall thickness, leaving chosen faces open (open box, tube from a round post, closed shell) |
| `revolve` | revolve a half cross-section about an axis (turned parts, knobs, rings; or a groove cut) |
| `loft` | loft through 2+ sketched sections (tapers, square-to-round, flared shapes) |
| `sweep` | sweep a section along a polyline path with bend radius (bent tubes, rails, mouldings) |
| `sketch_profile` | smooth closed profile from traced corners + radii (no point lists) |
| `profile_body` | body from one view's outline: extrude, side-face rounds, optional mirror |
| `profile_loft` | one smooth loft through scaled copies of a traced profile (stations: offset, scale toward an anchor line, stretch): tapers, crowns, soft ends |
| `add_rod` | round bar / pin between two points (vertical or leaning), optional mirror |
| `add_chamfer` | chamfer edges (equal, unequal, setback + angle) picked by face / axis / box; dry run first; volume-checked |
| `pattern_features` | rectangular (1-2 directions) or circular pattern of a body's features (holes, cuts); copies stay in that body |
| `pattern_body` | repeat a whole body N times along an axis, each copy its own independent named design body |
| `move_faces` | the Steering Wheel: move a face / hole / body in any direction, tilt or turn it about an axis, copy it (`copy_name`); on the user's selection or body + side / at; connected faces extend_trim / tip / lift |
| `replace_face` | Replace Face: extend / trim a face up to another body's face (angled too) or a plane, no distance needed |
| `stretch` | make the whole part longer / shorter along x / y / z in one call (box-select + drag each end): faces past the cut move together across all bodies, end pieces slide whole, bodies crossing it stretch; new size or change, keep center / an end, automatic or given cuts |
| `set_length` | lengthen / shorten a body in place: new length + which end moves (end / start / symmetric); plates, rods, tubes |
| `union` | combine 2+ design bodies into one (Union, single-body option): the first keeps its name or gets new_name; overlaps count once; apart bodies become pieces |
| `mirror_body` | mirror one body into a new named design body (Detach Faces, no persist, Toggle Design/Construction); plane right/front/top + position |
| `show_dimensions` | show/hide the live 3D dimensions (hidden automatically after building panels) |
| `sketch_rectangle` / `sketch_from_points` / `sketch_circle` | closed profile on top/front/right (optionally offset); rectangles can have corner radii |
| `extrude` | `mode=add`: new body or `body=` existing one. `mode=cut`: only the `cut_bodies` you name |
| `add_round` | round edges of one body, selected by axis / bounding box; dry run first |
| `rename_body` / `list_bodies` | rename a body; list bodies with volume and size |
| `set_variable` / `set_file_property` | edit or create variables and custom properties |
| `export` | STEP / X_T / STL / IGES (parts, assemblies), PDF / DXF / DWG (drafts) into `scratch\exports` |
| `save_scratch` / `close_scratch` | save or close a scratch document |
| `open_from_teamcenter` | open a Teamcenter document read-only by item ID (latest revision by default; online only) |

To let Claude edit one of your own files, Save As a copy into `C:\SE_MCP_Scratch` first.

## Tools (Part commands, 1.0.0)

Synchronous Part commands added for 1.0.0 (live tests in `tests/live/`: booleans, faces, relate, measure,
reference, features, surfaces2, scale).

| Tool | Solid Edge command |
|---|---|
| `cut_boxes` | Box-shaped cuts through any number of bodies in one step: notches, grooves, rebates, openings |
| `subtract` / `intersect` / `split_body` | Subtract / Intersect bodies, Split a body by a plane or a surface |
| `scale_body` | Scale Body (uniform or per axis, about a fixed point) |
| `offset_faces` / `resize_hole` / `resize_rounds` | Offset Face, Resize Hole, Resize Rounds |
| `delete_faces` / `add_draft` / `thicken` | Delete Faces / Rounds, Draft, Thicken |
| `align_faces` | Face Relate (coplanar / offset / parallel / perpendicular / concentric), applied once |
| `toggle_construction` | Toggle Design / Construction body |
| `list_materials` / `set_material` / `set_color` | Material Table, face / body colors |
| `measure` | Measure distance / angle / area / length (read-only) |
| `add_coordinate_system` / `set_attributes` / `get_attributes` | Coordinate System, Attributes |
| `read_shape` | Reverse engineering (read-only): exact layers, turned profiles, tapers, holes and edge rounds of a body, checked against its volume, + a steps file for `build_steps` |
| `compare_shapes` | Are two bodies the same solid? Surface by surface, also moved, turned or mirrored (read-only) |
| `sketch_shape` | Polygon, ellipse |
| `add_slot` / `add_groove` / `add_variable_round` | Slot, Lip (groove), Variable Round |
| `revolve_surface` / `copy_surface` | Revolved Surface, Copy Surface |

## Tools (drawings)

| Tool | What it does |
|---|---|
| `get_draft_info` | working sheets, views (type, orientation, scale, up-to-date), model links, out-of-date list. Safe on Teamcenter drawings |
| `new_drawing` | a draft for a SAVED part that has none (an open draft linking it or a same-name .dft beside it counts as existing); part linked. Online unsaved, offline in scratch |
| `add_drawing_views` | top / front / right (third angle) + shaded dimetric, scaled to fit the free area beside the title block and clear of tables, spread evenly; hidden edges off unless `hidden_edges=true`; refuses if views are in the way |
| `add_drawing_dimensions` | overall width / height (front view) and depth (right or top view) with the given style, text scale and round-off; skips ones already there |
| `add_section_view` | section through a view (vertical / horizontal cut at a model position, default the middle; flip; same sheet or another sheet); finds room, sliding / shrinking other views if needed |
| `add_detail_view` | enlarged detail of a circle on a view (centre + radius in model units; default 4x scale); finds room the same way, or another sheet |
| `set_view_bodies` | show / hide bodies of a multi-body part in ONE view (the part is not changed) |
| `add_component_views` | new sheet with views of chosen bodies only (a component page), scaled to fit |
| `add_drawing_view` / `edit_drawing_view` | one more view (part view any orientation, auxiliary from an edge, rectangular detail); change scale / shading / caption / lock / hidden edges, move to a sheet, delete |
| `edit_callout_text` | change the wording of an existing callout / balloon in place (keeps linked properties) |
| `add_dimension` / `edit_dimension` | distance / length / angle / radius / diameter on edges picked by body + side or model position; style, text scale, round-off, prefix / suffix / override, offset |
| `add_annotation` / `add_center_lines` | text, callout, balloon, leader; center lines between edges, center marks |
| `place_block` / `draw_2d` | blocks of the draft or a block library (.dft, only read), centred on a body inside a view or at a position, several per call, or list a library's blocks; 2D lines / rects / circles / arcs with line style and fill, on the sheet or inside a view |
| `edit_sheets` / `set_table_cells` / `set_drawing_properties` | add / rename / delete / activate / move sheets; table cells (+ rows); drawing properties in memory |
| `capture_drawing` | PNG of a whole sheet (active sheet and zoom restored) |
| `read_pdf` | a PDF in one call: typed comments word for word (id, place, author), text, page kind (text / scan) and a sharp picture per page; `pages`, `region` = zoom, `pictures=false`; longer than 4 pages = overview first. The PDF is only read |
| `measure_drawing` | the lines, tangent arcs and curves of one view of a PDF drawing in real units, for what no dimension says (crowns, radii, leaning legs): the scale is found from the dimensions, positions at any x or y, picture with a ruler and numbered curves. Read-only, no Solid Edge needed |
| `trace_outline` | one closed free-form outline from a drawing view (PDF page or PNG / JPG) -> points in real units for `sketch_from_points(smooth=true)`; preview grid, scale from the drawn dimensions or the drawing scale, rotated views, an outline running behind another shape; overlay picture to check. Read-only, no Solid Edge needed |
| `move_drawing_items` / `delete_drawing_items` | move / delete items by the ids `get_draft_info(include=...)` lists |

Items are addressed by ids like `dimension:20640` from `get_draft_info(include=[...])`; a tool that fails part way deletes what it made. Section and detail views find room themselves: other views slide first and shrink only if needed (gaps kept, never below half scale); every move is reported.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest                         # unit tests, no Solid Edge needed
.\.venv\Scripts\python.exe tests\live\stdio_smoke.py          # real stdio launch, like Claude desktop (read-only)
.\.venv\Scripts\python.exe tests\live\live_tools.py           # every read tool in-process
.\.venv\Scripts\python.exe tests\live\live_phase3.py          # export/variables/properties + safety refusals
.\.venv\Scripts\python.exe tests\live\live_phase5.py          # synchronous multi-body cabinet, volume-checked
.\.venv\Scripts\python.exe tests\live\live_move_faces.py      # move_faces (steering wheel) 12 checks
.\.venv\Scripts\python.exe tests\live\live_replace_face.py    # replace_face 12 checks
.\.venv\Scripts\python.exe tests\live\live_stretch.py         # stretch (whole-part resize) 10 checks
.\.venv\Scripts\python.exe tests\live\live_design_tools.py    # add_panels / edit_body / check_design / show_dimensions
```

Most live tests write scratch parts and expect OFFLINE (Teamcenter off). Screenshots: `C:\SE_MCP_Scratch\captures\`.

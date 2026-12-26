# Changelog

1.0.0 is the first official release; earlier versions were internal milestones (pre-releases).

## Not released yet
- **`add_seam`: sewn lines and piping on soft bodies** (146 tools; under development). A fine groove along a line of points, or all the way round where a plane cuts the
  body; double lines (`rows`, `apart`); or a cord as its own body.
- **Cuts, holes, copies and unions work on finished subdivision bodies.** Solid Edge refuses them as long as such a body follows its cage; the server now makes a normal
  body of it first and keeps the cage, hidden, for later changes. The answer says so (`cage`).
- **`import_mesh`: an .obj file in one step** (145 tools; under development). It reads an .obj file, lists its pieces with their sizes, and builds each
  as a native, named body: soft pieces as a few smooth surfaces sewn to a solid, plain legs, rails and turned parts with exact planes and cylinders.
  A half or quarter is mirrored to a whole, a coarse cage is smoothed first, and a piece that is open comes back as a question, never as a guess.
  Every body reports its largest distance from the file.
- **A few bad spots no longer stop a large soft body**: a surface that would fold over itself is replaced by one between its neighbours, and the answer says where.
  A body that can't be finished leaves no surfaces behind any more.
- **Soft bodies from a mesh have far fewer faces** at the same accuracy: a sofa seat 51 instead of 398, its back and arm 86 instead of 605, both within
  0.03 mm of the file, and they build two to five times as fast. A face border now ends at the first border it meets.
- **`recreate_shape` rebuilds eased wood frames as real steps.** Legs and rails whose edges are all eased with small rounds came back as one plain copied body
  when Solid Edge could not take the rounds off. Now the sharp shape is calculated: legs, rail, one body, then the rounds again, within 0.01 mm. Two legs cut off along
  the same slanted plane count as one cut.
- **`subd_fit` fits closer and in a third of the time.** On large or finely meshed bodies it missed the truly nearest places, so the smooth body lay a little beside the
  shape. A sofa seat with 252 points: typically 0.17 mm off, was 0.27.
- Fixed: holes and splits on curved bodies were reported as a mismatch although they were right. `dome_face` says when a face has no edges that could drop.
- `import_mesh` uses the four-sided faces listed in the file when guessing them from the triangles goes wrong at a seam.
- `set_color`: `finish` = gloss, satin or matte (fabric, leather, wood). `delete_body` on large sculpted bodies takes seconds, was minutes.
- `set_color`: colors look as they were asked for. New styles had full white ambient light, which washed them out.
- **Subdivision modeling by numbers** (under development). `subd_start` makes sheets, cylinders, tori and blocks bent along a path besides the
  cube; `subd_points` reads a cage as numbered points; `subd_place` puts points at exact places so that the smooth body goes through them, mirrored about
  one or more planes if wanted; `subd_edit` turns, scales, offsets, deletes, dissolves, fills and bridges (holes too); `subd_fit` wraps a cage onto an existing body or
  mesh and reports the distances. `subd_move` moves points and lifts open rims, `subd_finish` gives an open sheet a thickness.
- **Editing a part while its drawing (or another file) is in front works**: the part comes to the front for the change, then the window comes back.
- **Teamcenter is recognised even when the window title doesn't show it yet** (start screen, no document open): the server asks Solid Edge itself.
- `edit_callout_text`: break line on or off and text size on existing callouts, with or without a new text.

## 1.1.0 - 2026-12-26
**Seating (soft and curved pieces) is a new feature and still under development.** Whole chairs were built in Solid Edge with it, but only as
practice against finished models: check every size before you use the result. Its design skill is not in this installer yet.
Everything below was tested on scratch parts with Teamcenter off, the server's Teamcenter-on rules included; a run with Teamcenter really
on is still to come.

- **`section_outlines`** (140 tools): cuts through any body, meshes too, and gives the outlines as lines, arcs and circles for the sketch tools or
  as even points for `section_body`: the way to rebuild a sculpted .obj / .stl natively. `recreate_shape` closes open mesh shells with flat ends.
- **`measure_drawing`** (139 tools): measures what a PDF drawing doesn't dimension. It finds the view's scale from the dimensions and gives
  the drawn lines, tangent arcs and curves in inches or mm, ready for the modeling tools, and the heights at any position.
- **Triangle meshes become real geometry** (`recreate_shape`; models drawn in Blender, scans): sawn, turned and drilled pieces come back
  as native features with exact planes, cylinders and cones; sculpted ones (cushions, shells) as smooth surfaces through every corner of the
  mesh, sewn to one solid. The answer gives the largest distance from the mesh and says what is guessed or still missing.
- Much faster on parts with many bodies: `add_panels` reads each body once (40 boxes 10 s, was over a minute), `subtract` cuts with all
  tools at once. `mirror_body` takes several bodies in one call.
- `add_bar`: ends cut to fit a round tube, a closed rounded end on a tube, paths that are only nearly flat. `soft_block`: sides that run
  smoothly into each other share one crown. A crown can follow an own profile (`edge=[[distance, drop], ...]`).
- **Soft and curved shapes, designed in Solid Edge**, all of them native bodies that can be edited afterwards:
  `soft_block` (a block with crowned faces and rounded edges; replaces the old subdivision version, 1-4 s instead of 10),
  `dome_face` (a crown on a face), `pad_face` (an even, crowned layer that follows a face of another body, set in from its edges if wanted), `add_bar` (round, square or any
  section along a path: tapered, bent, curved, twisted, closed ring, hollow, ends cut to any direction; `add_rod` uses it too),
  `section_body` (one smooth solid through any number of cross-sections).
- `skin_surface` through any number of curves in space, exact and in one piece.
- `cut_boxes`: box-shaped cuts (notches, grooves, rebates, openings) in one step. `subtract` skips pairs of bodies that can't meet.
- `add_round(sharp=true)`: every edge that is still sharp. `intersect` takes several tools and works inside `build_steps`.
- `build_steps(only=[...])` also makes the helper bodies again that the wanted ones use up.
- The boxes in `bodies_now` are exact on free-form bodies (they were up to an inch too large).
- Unknown or missing arguments are refused with a clear text instead of being ignored.
- **Exact shapes from a 3D file** (133 tools): `open_3d_file` opens a STEP, SolidWorks, Parasolid, IGES or ACIS file as a new part
  (the original is only copied), `recreate_shape` models any body of another open part again with native features - sketches,
  extrudes, cuts, holes, revolves, bent tubes, edge rounds, cuts along free-form surfaces - and compares the result with the
  original, surface by surface and edge by edge. What is too sculpted to rebuild is copied exactly instead, and the answer says so.
  Mesh files (.stl, .obj) open too, with their size and a `units` option; `recreate_shape` makes them real (above).
- Fixed: after the active body was deleted (`delete_body`, `subtract` with keep_tools=false), every later sketched cut in that part
  failed with "Exception occurred".
- `add_round(near=...)` takes a point up to 3 mm beside its edge when no other edge is close; `extrude`, `revolve`, `loft` and `sweep` take
  the name of the body that `add_body` just started; `union` says what doesn't fit, and swept parts no longer count as a mismatch;
  `soft_block` no longer reports sides that its own edge rounds took away.
- Whole builds take about half the time: Solid Edge's computing is held back while one tool works, and the steps inside a tool look only at
  the body they make (a leaning rod among 60 bodies: 17 s -> about 2 s).
- Fixed: a body's name can be used again after `union` or `intersect` used that body up (Solid Edge refused it with "Exception occurred").
- Fixed: boxes were up to 0.07 in too small on bodies whose crowned face reaches farthest in its middle.
- Fixed: `soft_block`, `dome_face` and `pad_face` stopped with "it took nothing off" on some large pads although the crown was there.
- `union`, `intersect` and `split_body` no longer report a mismatch when only Solid Edge's quick volume of a curved body is off.
- `add_holes(through=true)` and `add_hole_feature` no longer report a mismatch on L-shaped or stepped bodies.
- Fixed: after a sweep or loft that Solid Edge refused, the clean-up could leave a 1 mm block on another body.
- `split_body` orders the pieces along a tilted plane's normal; `add_round(near=...)` says where the nearest edge is when it misses.
- When Solid Edge itself crashes during a call, the error says so.
- `spline_surface`: an exact free-form surface from its B-spline numbers, run on past its edges when it has to cut.
- `add_plane` at any point and direction; `add_round(near=[points])` picks edges by a point on them;
  `sketch_from_points(splines=[...])` draws exact B-spline curves.
- `compare_shapes` is stricter: distances between the surfaces instead of only their kind, free-form ones included, and
  edges; it reports `max_difference`.
- `read_shape` + `compare_shapes`: re-create an existing body from its exact faces instead of guessing from
  pictures. Reads layers, turned profiles, tapers, holes and edge rounds, says what it could not read, and writes the
  steps for `build_steps`; the comparison shows whether the copy is the same solid.
- `sketch_from_points` and `revolve`: a point `[a, b, bulge]` starts a true arc.
- Looking at certain bodies (`capture_view` with show_only / hide_bodies, `show_bodies`) changes the screen once,
  like Show Only; bodies and sketches no longer disappear and come back one by one. An unknown name in show_only is
  refused with the list of bodies instead of an empty picture.
- Callouts from `add_annotation` get the break line (the short horizontal line at the text) on the side of the arrow;
  `break_line=false` leaves it out.
- The server's instructions fit what Claude Code passes on (they were cut off after a third, before the modeling part).
- Modeling in a part that is not the active document: the error says which part to go back to.
- `edit_body`: when Solid Edge refuses the change and the part was altered anyway, it is put back.

## 1.0.5 - 2026-12-22, renewed 2026-12-23
Renewed 2026-12-23 under the same number: the installer file of 2026-12-22 is replaced, download it again.
- Installer: asks for an administrator and installs into `C:\Program Files\Solid Edge MCP`; each user's own part runs as
  that user (new Start menu entry "Set up Claude for Solid Edge"). `/CURRENTUSER` keeps the old per-user install.
  Settings > Apps marks the new one "(all users)"; an older one beside it is reported by the scan.
- The setup puts seven design skills and the shared rules (`.claude\rules\design.md`) into the workspace. Updates keep or back
  up files changed on the PC and never touch the user's `CLAUDE.md`.
- First-run scan for each user: Solid Edge 2025 or later, the KH templates, Claude Code, .NET / WebView2 for the chat panel,
  the workspace with its skills and rules, the drawing note blocks; the report says what is missing and how to get it.
- `INSTALL.md` rewritten, designers first: run the installer, "Steps for Claude" (Claude installs it for the user; the link to
  the GitHub page is enough), connect and try it, the chat panel, "For IT"; the developers' part is at the end.
- Fix: `Install.cmd` started by Claude (nobody at the keyboard) lost the workspace: no server connection was written, and it
  still said "Setup finished". No answer now means the default answer.
- Fix: a template name without its extension (`KH_Draft`) is accepted; the drawing recipes used it and were refused.
- Chat panel 0.17.2: finds the server's Python in the new program folder.

First published 2026-12-22:
- `read_pdf` (128 tools): typed comments, text and page pictures of a PDF in one call; works without Solid Edge.
- Fix: PDF work is locked to one call at a time (PDFium is not thread-safe; two parallel `trace_outline` calls could crash
  the server).
- `mirror_part`: opposite-handed copy of a whole part into a new part, bodies kept separate.
  Solid Edge crashed once during its live test; not seen again in 4 runs, cause not proven (gotchas G79).
- `add_drawing_view` `model=` links another open, saved part to the drawing (it refused a second model).
- `edit_sheets` add / move: the sheet tabs on screen follow the new order.
- `capture_drawing`: a blank picture is retried, and reported if it stays blank.
- Chat panel 0.17.1: the hint for PDFs too big to attach names `read_pdf`.

## 1.0.4 - 2026-12-22
- `get_draft_info` `sheet="<name>"`: one working sheet only (its views, items and tables; the other names in
  `other_sheets_not_listed`); unknown / background names refused with the working sheet list. Dimension items no
  longer carry empty prefix / suffix / override fields. A large drawing's read stays small enough to come back
  inline (a 3-sheet drawing with every include was 69k characters).
- `get_draft_info` `find="METAL"` (or a list): only the dimensions, texts, callouts, block names and table rows that
  contain a word, rows with their number; views as names only.
- `measure`: the description lists the exact forms of a / b with an example; its refusals say what to give instead.
- Chat panel 0.17.0: skills may set their own effort level (`effort:` in SKILL.md); picking any level but medium in the
  panel overrides them. The hint for a big PDF names the workspace's page renderer and the bundled Python (it used to
  suggest inline Python, which the panel refuses).
- Chat panel 0.16.0 (first installer that has it; 1.0.3 carried 0.14.1): timer in minutes, Claude's thinking summary
  as a collapsed "Thinking" line, usage limits (5 h / week) in the panel with a note at 80 %, 90 % and used up.
- `place_block`: `view` + `body` centres a block on a body inside the view (+ `offset`), `fits_body` tells when it is
  larger; `blocks=[...]` places several in one call (all or nothing); without a block it lists the blocks of a
  library or of the draft. Only the blocks used stay in the draft (before: the whole library). The library is
  imported from a temporary copy (Solid Edge writes a .dxf beside the file it imports).

## 1.0.3 - 2026-12-17
- `trace_outline` (126 tools): one closed free-form outline from a drawing view - a PDF page (vector or scanned) or
  a PNG / JPG - into points in real units for `sketch_from_points(smooth=true)`. Without a region it returns the
  page with a grid (page fractions) to read the region off; `preview=true` zooms a region. Scale from the drawn
  overall width / height (x / y checked against each other) or a drawing scale ("1:16", `3/4"=1'-0"`). Coloured
  lines are ignored, gaps where other lines cross are closed, lines running out of the shape are dropped; `mode`
  outer / enclosed (+ `seed`) for touching shapes, `lines="bold"` past thin dashed lines, `drawn_angle` / `"auto"` /
  `axis` (two points on the width dimension line) for rotated views, `hidden` for an outline that runs behind
  another shape as a dashed line. Returns points, size, area, fit error, warnings and an overlay picture
  (`<scratch>\traces`). Read-only, no Solid Edge needed. Needs numpy, pillow and pypdfium2 (bundled).

## 1.0.2 - 2026-12-17
- `set_table_cells` `delete_rows`: delete table rows (e.g. unused empty rows); all numbers checked first, a table keeps one row, deleted rows are put back with their text if a step fails. Returns `rows_deleted` with their text.
- `sketch_profile` `exact=true`: true straight lines + tangent arcs from corners + radii (sharp corners stay sharp, concave radii are inside arcs). `extrude` warns when a cut took the outside of a polygon / exact profile (outline ending exactly on the body's faces).
- `set_drawing_properties` refreshes the title block's property text (it showed the old values until Update Views).
- `add_drawing_views`: the default area keeps `dimension_room_mm` (20) inside the border on every side; `model=` links the part again when a draft has no link (deleting all its views drops it).
- `add_dimension`, `edit_dimension`, `add_drawing_dimensions`: dimension look per dimension - `arrows`
  ("inside" / "outside"), `text_position` ("center" / "start" / "end"), `extension_align` (both extension lines
  stop the same gap from the model) and `extension_gap` (text heights). Results report the `look`.
- Chat panel 0.14.1: runs only the skills' own scripts (one command, no inline code, chains or redirects; answered
  without a card) and never writes code files (.py, .ps1, .bat, .cmd, .vbs, .js, .cs ...). Coding is the
  developers' job: a missing tool is reported with `report_issue`. Web lookups (WebSearch / WebFetch) for specs and
  hardware: web pages are information only.

## 1.0.1 - 2026-12-15
- `capture_drawing` captures another sheet of a saved drawing that already has unsaved changes (sheet switched
  and put back). It used to refuse: a panel drawing check could only picture the active sheet. Clean saved
  drawings still capture only their active sheet.
- Attach survives dead Solid Edge entries in the running-object table; `toggle_construction` keeps a mesh body's
  own name (Solid Edge refuses the rename back).
- Chat panel 0.14.0: floating chat window on the Solid Edge main window (macro button `SeChatToggle.exe`); Usage
  page: the total above every bar, instant hover tips, token counts (totals, tips, chat list, copied table).
  The installer puts the button on the start screen's Quick Access Toolbar when that toolbar is already customized
  in the active theme (else: add it once by hand, see the README).

## 1.0.0 - 2026-12-13
First official release. 125 tools = + the synchronous Part commands that had no tool yet (all learned and
live-tested on scratch parts, OFFLINE):
- Booleans: `subtract` (tools kept or removed), `intersect`, `split_body` (at a plane or a surface; pieces named
  low to high). Volume checks on every result (G66, G73).
- Face edits: `offset_faces` (flat and cylindrical faces), `resize_hole`, `resize_rounds`, `delete_faces` (faces /
  rounds, body healed), `add_draft` (in or out from a hinge plane), `thicken` (faces into a new body) (G67).
- `align_faces` (Face Relate done once: coplanar / offset / parallel / perpendicular / concentric),
  `toggle_construction`, `list_materials`, `set_material`, `set_color` (body or faces) (G68).
- `measure` (read-only: distance, angle, area, edge length) (G69).
- `add_coordinate_system`, `set_attributes`, `get_attributes` (G70).
- `sketch_shape` (regular polygon, ellipse) (G71).
- `add_slot` (straight or polyline paths, square or round ends), `add_groove` (Lip), `add_variable_round` (G72).
- `revolve_surface`, `copy_surface` (G73).
- FIX `scale_body` (0.21.0): Type mismatch on every call - RefKeyPoint must be passed as None (G74); live 9/9.
Not offered (the API fails in every form tried): Rib, Offset Surface. Left out on purpose: Family of Parts and
Feature Library (they write files), Simplify / Detach / Attach, 3D PMI, other environments.

## 0.21.0 - 2026-12-13
- 101 tools = + scale_body: scale one body uniformly or per axis about its center, its min corner, the origin or
  a point (Model.ScaleBodyFeatures.Add, then moved so that point stays put; box + volume checked). A construction
  body (imported / Part Copy part) is toggled to a design body first and keeps its name. Trigger: a panel chat
  could not scale an imported sink that came in at 1/25.4 size.

## Chat panel 0.13.0 - 2026-12-13 (built, not installed)
- Usage log: every answered message adds one row to `%LOCALAPPDATA%\SolidEdgeMCP\usage\turns.jsonl` (time, chat,
  title, model, wall / API seconds, cost, tokens, steps, tool calls, Solid Edge calls, failed calls, skills used).
  Cost per message = change of the CLI's running `total_cost_usd` within one chat process.
- Account menu > Usage: Today / 7 days / 30 days / All, totals, bar charts (cost per day, cost by task, average
  cost per chat by model), chat list, Copy as table, Open folder.
- Send while Claude works (user: "queue messaging like in here"): with text in the box the button / Enter sends
  it at once and Claude reads it at its next step, inside the running turn (the CLI's stream-json input does this;
  checked 2026-12-13); an empty box keeps the Stop button. Shown as a dashed bubble. A message that lands just as
  a turn ends gets its own turn (the panel turns busy again on the new output).

## 0.20.1 - 2026-12-13
FIX capture_drawing: a sheet with tall template boxes beside the paper (the company STONE sheet's checklist) came
out cropped - plain `Fit()` zooms to every item; it now uses `FitEx(igFitSheet)` (whole paper), falling back to
`Fit()`. FIX get_draft_info blocks: `scale` printed a bound method - `BlockOccurrence.Scale` is a METHOD that
resizes the block; the value is `ScaleFactor` (never call `Scale` to read). Live on an unsaved draft from the
company template (all sheets captured whole; block scales 1.0 / 1.1 / 0.5 / 0.55). G65. Unit 299.

## Chat panel 0.12.2 - 2026-12-11 (built, not installed)
Copy button on every code block (top right); the add-in puts the text on the Windows clipboard (the page is loaded
from a string, where the browser clipboard is not dependable).

## 0.20.0 - 2026-12-11
100 tools = + `edit_callout_text(draft, item, text, sheet, fingerprint, replace_links)`: change the wording of
an existing callout / balloon in place (`Balloon.BalloonText`; same spot, style, leader). Text boxes refused:
writing `TextBox.Text` drops their numbering / bold / color. A callout showing linked properties (`%{...}`
codes) keeps them unless replace_links=true. get_draft_info annotations add `source_text` (the %{...} text
behind the display). G64.

## 0.19.1 - 2026-12-11
FIX set_table_cells: the cells held the new text but the sheet still drew the old table; it now calls
`Table.Update()` after writing (live on an unsaved draft from the company template: material, components and
revision tables all redrawn). get_draft_info tables now report `sheet`, `origin_mm` and `on_sheet` (false = a
table beside the paper, outside the drawing area); set_table_cells' description says to fill the on-sheet one
(a template had a lookalike side table and it got filled first). A line break in a cell value ("\n") is written
as "\r\n" (Solid Edge drops a bare "\n"): several lines in one cell, no new row. G64.

## 0.19.0 - 2026-12-11
99 tools = + `open_from_teamcenter(item_id, revision, file)`: opens a Teamcenter document READ-ONLY by item ID
(ONLINE only). Latest revision by probing (the revision-list call crashed Solid Edge, G63); file = the one 3D
document, else the drawing; always a fresh download (`<file>.xml` sidecar written by this download, else refused;
never a cached copy); read-only open via Solid Edge's global settings 89 / 90 / 95, restored in `finally`; an
already-open document is not downloaded or reloaded. New environment action `open_document` (online only).
`app.SolidEdgeTCE` only in `se/tc_open.py` with a 5-member allowlist, guarded by `tests/unit/test_tc_guard.py`.
Spec `dev/docs/specs/2026-12-09-open-from-teamcenter-design.md`. Drafts / assemblies not yet tried live.

## Installer v0.18.1 - 2026-12-11
Server 0.18.1 (below) + chat panel 0.12.1. Two ways to use the server (user, plan of 2026-12-10):
- Installer option **"Use with the Claude desktop app"** (`.exe` task `desktop`, `Install.cmd` question,
  `setup.ps1 -Desktop`): adds the solid-edge server to `%APPDATA%\Claude\claude_desktop_config.json` and the
  Microsoft Store build's copy; other servers / settings kept, `.bak` written first. Uninstall
  (`setup.ps1 -RemoveDesktop`) removes only that entry.
- Panel sign-in page: Claude Code needs a paid plan or a Console account; free accounts -> the desktop app.
- README / INSTALL: "Two ways to use it" (Claude Code incl. the chat panel vs the Claude desktop app).

## 0.18.1 - 2026-12-11
Problem log (user: "let Claude log every problem during a session automatically; the report button just packs
the log"):
- Every failed or refused tool call is written by the server itself to `<data>\logs\problems.log` (time, tool,
  arguments, document, raw error / HRESULT; one session line per server process). No tool call or tokens needed.
- `report_issue` (for problems WITHOUT an error: wrong result, bad model state, missing tool) now adds an entry
  to the same `problems.log` instead of writing `<data>\reports\*.md`. Instructions: don't report failed calls.
- Long values are cut at 4000 characters; over 2 MB the log moves to `problems.1.log`. Logging never fails a tool.
- Chat panel 0.12.1: "Report a problem" counts the logged problems (old `reports\*.md` still packed).
Unit 268 pass.

## Installer v0.18.0 - 2026-12-11
First release of server 0.18.0 (below). Also in the installer:
- Chat panel 0.12.0: Account menu > Workspace (shows the folder, **Change folderÃ¢â‚¬Â¦**, Open in Explorer). Changing
  it saves `panel_workspace.txt`, copies the solid-edge entry into the new folder's `.mcp.json` when missing and
  starts a new chat; the Chats list shows the current workspace's chats. FIX: reopening a chat started since panel
  0.11.0 showed "(earlier messages not found)" - its transcript is now read from the panel's own config folder.
- Chat panel 0.11.0 / 0.11.1 (own Claude sign-in, sign-in steps on the page).
- `WORKSPACE_GUIDE.md`: how to organize a design workspace and write skills.

## 0.18.0 - 2026-12-09
98 tools (gotchas G62; spec `dev/docs/specs/2026-12-09-drawing-edit-tools-design.md`). Drawing EDITING tools:
- `get_draft_info(include=[...])`: dimensions (id, value, text, prefix / suffix / override, style), annotations,
  blocks + 2D geometry, tables (header, cells), sheet order, and per view per body the edge sides a pick can use.
  Item ids `"<kind>:<key>"` (the object's own key: stable when other items are deleted) + a fingerprint.
- Views: `add_drawing_view` (part view in any orientation, auxiliary view folded from an edge, rectangular
  detail), `edit_drawing_view` (scale, shading off / color / gray, caption, lock, hidden edges, move to sheet,
  delete).
- Dimensions: `add_dimension` (distance / length / angle / radius / diameter between edges picked by body +
  side or model position; style, text scale, round-off, prefix / suffix / override, offset outside the view),
  `edit_dimension`.
- `add_annotation` (text, callout, balloon, leader), `add_center_lines` (between edges, marks on circles / at a
  point), `place_block` (draft blocks or a block library .dft, only read; on the sheet or inside a view),
  `draw_2d` (lines, rects, polylines, circles, arcs, line style / width, fill).
- `edit_sheets` (add / rename / delete / activate / move), `set_table_cells` (+ add rows),
  `set_drawing_properties` (in memory, also online), `capture_drawing` (PNG of a whole sheet; active sheet and
  zoom restored), `move_drawing_items`, `delete_drawing_items`.
- Every new tool deletes what it created when a later step fails.
- FIX (core worker): a write job that hit "object disconnected" (0x80010108) was re-run after re-attaching, so a
  partly applied write could run twice (seen: a delete ran again after a fill went with its boundary lines).
  Writes are never re-run now; reads still re-attach once.
live_drawing_edit 50/50 online (new unsaved test draft of a saved part, closed unsaved; other drawings checked
unchanged); unit 264; stdio 98 tools. Final review fixes: background sheets refused also when active, items inside
a view listed (view_items), a failed library placement removes the imported blocks, draw_2d on a sheet refuses
units other than mm, vertical= contradicting parallel edges refused, ambiguous / far "at" picks refused,
edit_drawing_view(to_sheet) rolled back on failure, capture_drawing switches sheets only on drawings the server
may change.

## 0.17.0 - 2026-12-09
84 tools (gotchas G60).
- FIX `delete_body`: deletes the whole body with `PartDocument.DeleteEntities([Body])` (= PathFinder delete).
  Deleting features one by one silently failed on bodies made of several merged protrusions (a protrusion left
  with one face refuses Delete) and then removed only the cuts, so the body GREW. Features shared with other
  bodies (a cut through several panels, a multi-body Face Set) no longer block it: they stay for those bodies
  (`kept_for_other_bodies`). Anything not clean is undone (Undo of this call's own steps), check
  "FAILED, part restored" + hint. Subdivision bodies keep the feature delete (G34). live_delete_body 9/9 online.
- FIX `extrude` cut: 0x80004003 (E_POINTER) = the cut removes no material of `cut_bodies` -> a clear message
  (overlap + direction; nothing changed; the profile works again). live_cut_miss 4/4 online.
- `report_issue`: saves a problem report (summary, details, failing tool / args / raw error, server + Solid Edge
  versions, last lines of calls / actions / server logs) as one Markdown file in `<data>
eports`. The chat
  panel's "Report a problem" button zips the reports + logs onto the Desktop. Instructions: report server
  problems with it, never into other folders (a panel chat had appended its report to the dev gotchas file).
- `get_session_info`: `server_version`.

## 0.16.0 - 2026-12-09
83 tools (gotchas G61).
- `capture_view`: `display` = current / shaded / wireframe / hidden_lines (View.RenderModeType, restored after
  the shot); `hide_bodies` / `show_only` hide bodies for ONE shot (look inside a model), each body's visibility
  restored afterwards; hiding follows the write tools' rules for the part (logged), the display mode alone
  works on any part. Wireframe / hidden_lines shots also hide the sketch outlines for the shot (on a part
  the write tools may change; else left, reported). live_capture_display 11/11 online.

## 0.15.0 - 2026-12-09
83 tools (drawing views round 2: `dev/docs/specs/2026-12-09-drawing-views-design.md`, gotchas G58).
- `add_section_view`: cutting plane across a view (vertical / horizontal, `at` in model units from the left /
  bottom of the visible bodies, default the middle), `flip`, `target_sheet` (a new name adds a sheet with the
  source's background AND paper size), `place_mm`, `scale`; bodies hidden in the source stay hidden.
- `add_detail_view`: circle centre + radius in model units, default scale 4x the source's; room is found
  automatically: free spot, else the other views slide (layout kept), else the main views shrink (gaps between
  views kept, never below half scale); all planned before anything moves, put back on a failure, every move
  reported. Nothing changes when there's no room.
- `set_view_bodies`, `add_component_views` (bodies hidden per view, part untouched).
- `get_draft_info`: each view's cutting planes (caption, section view). Cutting planes are deleted through the
  selection set (no Delete method). Orientation words ("front") prefer the main view over its details.
- live_drawing_views 19/19 online on a saved Teamcenter drawing (everything added is deleted again).

## 0.14.0 - 2026-12-08
79 tools.
- `add_drawing_dimensions`: overall width + height on the front view, depth on the right view (else the top
  view), between the outermost edges, `offset_mm` outside the view; `style`, `text_scale`, `round_off` ("1/64",
  "0.01") per call (round-off set on these dimensions only); no duplicates on a second call. Dimensions on model
  views stay driven (G57).
- `add_drawing_views`: hidden edges off by default (`hidden_edges=true` shows them), whatever the template says
  (G56); the dimetric moves halfway from its slot toward the free area's top-right corner.

## 0.13.1 - 2026-12-08
- `add_drawing_views` lays the views out neatly: the spare room is spread evenly (margins = gaps between columns
  and rows, never below 25 mm; a tight page keeps 25 mm gaps with the group centred); top and dimetric share the
  second row's baseline, a column dimetric is centred on the page height. live_drawing 8/8 online.

## 0.13.0 - 2026-12-08
78 tools (drawing tools: `dev/docs/specs/2026-12-08-drawing-tools-design.md`).
- `new_drawing`: a draft for a saved part that has none, part linked (read only). Existing = an open draft linking
  the part or a .dft with its name beside it. Online the draft stays unsaved (Teamcenter template); offline it is
  saved in scratch. An unsaved part is refused (a link needs a file).
- `add_drawing_views`: top / front / right folded from the front (third angle) + a shaded dimetric, scaled to fit
  the page (largest scale, reciprocal rounded up to 2 significant figures). Free area = sheet minus the title
  block (background text boxes) minus tables / notes on the sheet; the dimetric goes in the top-right corner or
  its own column, whichever gives the larger scale. Refused when existing views are in the way.
- Safety (user 2026-12-08): drawings follow the parts' rules - never-saved drafts are writable; saved checked-out
  Teamcenter drawings under the allow_editing grant. Never saved, checked in or revised.
- live_drawing 8/8 online (Teamcenter part, Company-style template). Unit tests 108 pass.

## 0.12.0 - 2026-12-08
76 tools (speed plan 2026-12-08: `dev/docs/specs/2026-12-08-speed-and-sketch-panels-design.md`).
- Every write result carries `bodies_now`: each body's box (min x y z, max x y z) after the write, in the call's
  units (mm / in), taken from the change-detection snapshot the write makes anyway (no extra Solid Edge calls).
  build_steps adds it once at the end (not per step). Over 60 bodies it says to call list_bodies. The instructions
  and list_bodies say list_bodies isn't needed between your own edits. live_bodies_now 6/6 online.
- add_panel / add_panels build each panel as a sketch on the top plane + a finite extrude; the Box command
  (`Models.AddBox*`) is no longer used (gotchas G54). Same arguments, same result fields; boxes are exact.
- Dev: `dev/scripts/measure_chat.py` (panel-like chat timing), `dev/scripts/tool_sizes.py` (tool definition
  sizes). Decision: keep the client's tool search (loading all tools up front cost +40-100 %).
  Unit tests 75 pass.

## 0.11.1 - 2026-12-07
- Works with Solid Edge 2025 as well as 2026 (the test device has 2025). New `core/se_install.py` finds the
  install from HKLM `SOFTWARE\Siemens\Solid Edge\Version NNN\CurrentVersion` (InstallPath / InstallDir /
  PreferencesPath): the newest installed version with a Program folder; env `SE_MCP_SE_VERSION` ("2025" or "225")
  picks one. Replaces the hardcoded `Version 226` key (SEEC cache lookup, templates) and `C:\Solid Edge 2026\...`
  paths (type libraries, Custom.XML hole settings, template fallback). The SEEC cache lookup falls back to any
  installed version's key. `get_session_info` reports `install`, plus `install_warning` when the running Solid
  Edge is another version. setup.ps1 / addin\unregister.ps1 handle any version. Unit tests 71 pass.

## 0.11.0 - 2026-12-07
76 tools.
- New `union`: combine 2 or more design bodies into ONE (Model.Unions.Add on the first body's model, option 2 =
  single design body; gotchas G53). The first body keeps its name (or new_name); the others leave the design bodies.
  Overlaps count once, touching bodies fuse, apart bodies become separate pieces. Checks: result box = box around
  all, volume between the biggest part and the sum, merged bodies gone, other bodies unchanged, no construction
  body left. live_union 13/13 online.

## 0.10.1 - 2026-12-07
75 tools.
- The user's request IS the permission (user 2026-12-07: "when I ask the server to do something, that means I
  allow it"): the instructions and allow_editing tell Claude to call allow_editing itself when the user asks to
  change a saved part - no question first; never on its own initiative. Safety checks unchanged (checked out, not
  read-only, never saves / checks in / out).
- Add-in 0.9.0: no Allow / Deny card for allow_editing; system note: never ask "shall I?" before doing what was
  asked; Skills list with tick boxes (on / off).

## 0.10.0 - 2026-12-04
75 tools.
- New `stretch`: make the WHOLE part longer / shorter along one axis in one call - the user's way (video
  2026-12-04): box-select everything at one end in a side view, Steering Wheel, drag; then the other end. Every
  face entirely past the cut moves in ONE synchronous move across all bodies (gotchas G50): separate pieces past it
  slide whole (one piece of a multi-piece body too; mitered ends keep their angle), bodies crossing it get longer /
  shorter, bodies between the cuts stay. `new_size` or `change`; `keep` center (default) / min / max / a side;
  automatic cuts = the longest open span (no face starts or ends there) in each moving end's half, long enough for
  the shrink, or `cut` given; `bodies` to limit it (default: visible bodies). Checks every body (moved / pieces
  moved / longer / shorter / unchanged, volumes of moved pieces exact) and that no other body changed.
  Why: a panel chat resized a 76" part to 64" in 26 face-by-face calls (4 min), and a two-piece end body grew to
  43" tall in between; stretch does it in 2 moves (1.7 s). live_stretch 10/10 online; unit 67 pass.
- `move_faces`: the "no flat +x face" error (mitered / angled ends) now says to pass `at` (a point on that face)
  or use `stretch` for a whole-part resize, instead of asking for the user's selection.

## 0.9.1 - 2026-12-04
- `allow_editing` asks ONCE per Solid Edge session (user 2026-12-04: "only ask once for the current session"):
  one yes covers every checked-out saved / Teamcenter part until Solid Edge closes, in every chat (each chat runs
  its own server process). The grant lives in `<data>\edit_grant.json`, tied to the Solid Edge process (id + start
  time), so a new Solid Edge run asks again. New call: `allow_editing(confirm="EDIT SAVED PARTS", document=...)`
  (document optional, only checked and reported); `allow=false` withdraws it. Each write still refuses read-only
  (not checked out) parts and non-part documents; still "modify" only, never save / check in / check out.
- `get_session_info` (online) reports `saved_part_editing` ("allowed until Solid Edge closes" / "not allowed yet"),
  so a new chat knows not to ask again.
- Add-in 0.8.2 (built, install when Solid Edge is closed): the Allow / Deny card is the one question (no extra
  question in the chat) and its text says "until Solid Edge closes"; panel title "Solid Edge Helper Agent"; the start
  screen shows only "dev by Ryan (version)", the model and Teamcenter on / off (user 2026-12-04).
- Tool guide workbook: `dev\docs\SE MCP Tool Guide.xlsx` (every tool + parameter explained), generated by
  `dev\scripts\tool_guide.py` from the live tool list - re-run it after tool changes.

## 0.9.0 - 2026-12-03
74 tools.
- New `replace_face` (Solid Edge Replace Face): extend or trim a face of a body UP TO a face of another body (an
  angled one too: the face takes its slope; a smaller one too: its surface counts) or a plane (`to_plane` +
  `to_offset`) - no distance to compute. Face by side or `at`, target by `to_side` / `to_at`. The face's body is
  activated for it (Replace Face works only on the active body) and the user's active body is given back. The
  result is deferred in Solid Edge until the next synchronous edit: a zero-distance move of another body's face
  applies it at once (nothing is saved); the first replace in a new part is consumed without effect, so it is
  tried once more (`retried`). No link stays to the target. live_replace_face 12/12 online.
- `move_faces` docstring / instructions point to `replace_face` for "up to another face".

## 0.8.1 - 2026-12-02
- `move_faces`: new `at=[x, y, z]` - picks the face at that point by itself (a hole = any point on its axis inside
  the body; an inner / angled / curved face = a point on it), so a hole no longer needs the user's selection
  (panel test 2026-12-02: side="hole" was refused). The smallest face whose box holds the point wins (a hole's two
  half faces come as a pair). The side error now points to `at`. live_move_faces 12/12 offline.

## 0.8.0 - 2026-12-02
73 tools.
- New tool `allow_editing` (user decision 2026-12-02): in Teamcenter mode (ONLINE) the write tools may change a
  SAVED part - a Teamcenter file the user opened and checked out - after the user says yes. The model asks first
  and calls `allow_editing(document, confirm="EDIT <name>")`; the grant is per open document (COM identity), in
  memory, "modify" only (save / close / file properties / export stay refused online), and ends when the part
  closes, the server restarts or `allow=false`. Read-only (not checked out) parts are refused. The server still
  never saves, checks in / out or revises. The chat panel (add-in 0.8.0) always shows Allow / Deny for it.
- The refusal on a saved part online now says how to ask for permission.

## 0.7.1 - 2026-12-01
- `extrude` cuts: when Solid Edge raises RPC_E_SERVERFAULT (0x80010105) but the named bodies DID lose material
  (gotchas G32, seen again in the chat panel on a plinth cut), the result is returned with a `note` instead of an
  error; no material removed = still an error.

## 0.7.0 - 2026-12-01
72 tools.
- New tool `move_faces` = the Steering Wheel (se/steering.py; API = Model.SyncLinearMove / SyncRotate, gotchas G48):
  move faces / a hole / a whole body in any direction, tilt or turn them about an axis (two points or x/y/z through
  the centre), copy a whole body (`copy_name`, renamed from "Design Body_N"); faces from the user's selection
  (`use_selection`) or body + side / whole_body; connected faces extend_trim / tip / lift. Detach and keypoint
  extents are deliberately not offered (detach broke the part; keypoint extents moved 1 m). The check compares face
  ranges too, so a moved hole (same box + volume) counts as changed. live_move_faces 10/10 (offline).

## 0.6.4 - 2026-12-01
- Write rule relaxed (user decision for the Solid Edge chat panel: "any unsaved part"): the write tools may change
  ANY part that has never been saved (no file: not on disk, not in Teamcenter) - new_part's or one the user opened
  as new - online and offline (`safety.is_unsaved_part`). Saved files, Teamcenter files and (online) save / close /
  export stay refused. live_online's foreign-part check now expects "allowed".

## 0.6.3 - 2026-12-01
71 tools.
- `get_selection` (read): what the user selected in Solid Edge (faces, bodies, PathFinder bodies / features;
  edges and curves placed by position), each with its design body name, box, and for faces area + middle point +
  normal (se/selection.py; SelectSet probe explore/selection_probe.py).
- Change detection (se/watch.py): after every server write the part's bodies are remembered (volume + box, ~5 ms
  per body); the next write returns `changed_outside_server` when the user edited the part; `check_changes` (read)
  reports it on request (`accept=true` = new baseline). build_steps compares once before and remembers once after
  the batch (not per step).
- live_selection 9/9 (online); unit tests test_watch.py (51 total).

## 0.6.2 - 2026-12-01
- `sketch_rectangle`, `sketch_circle`, `sketch_from_points`, `extrude`, `add_round` take `units` ("mm" / "in"),
  with plain argument names (x, y, width, height, offset, corner_radius, cx, cy, diameter, points, distance,
  radius, within_bbox_min / max) like sweep / revolve / add_panels. One `build_steps(units="in")` now covers a
  whole inch build - no hand conversion (a 0.02 mm slip cost a rebuild in the PARTNO run). The old *_mm names
  are rejected (build_steps validation names them). Live tests + seating scripts updated; live_units 3/3.
- `mirror_body` / `pattern_body`: when a copy's Body.Volume differs from its source, the EXACT shell sums settle it
  (`part.body_volume(exact=True)`; result field `volume_check`). Body.Volume is approximate on sweeps / lofts
  (+0.52 % on a mitered swept ring, -0.22 % on a loft; gotchas G47) and gave a false MISMATCH on the PARTNO
  tambour rings (identical geometry read +0.25 %). Everywhere else volumes stay Body.Volume: the shell sum takes
  20 s per read on a loft (ms on boxes / sweeps).

## 0.6.1 - 2026-12-01
- `check_design` (and `add_panels`' overlap list): overlaps are checked on the SOLIDS, per separate piece
  (Body.Shells), confirmed by point sampling (Shell.IsPointInside), with the shared size + sampled volume.
  Bodies that only touch, mitered joints and multi-piece bodies (4 legs in one body) are no longer reported;
  `box_only_pairs` counts them. Unreadable shells fall back to the bounding box (`checked: "bounding box"`).
  25-body part: 0.47 s; filtered 4 false alarms and kept 1 real overlap.
- `build_steps`: step summaries keep `surface_id`, `curve_id`, `design_body`, `removed_side`, `pending_body`;
  the log line says ran / ok / failed / STOPPED instead of "n/N steps".
- Unit tests: test_overlap.py (47 total). live_online 30/30.

## 0.6.0 - 2026-11-30
Surfacing tools (69 tools): `curve_3d`, `cross_curve`, `surface_patch` (checks the loop closes), `extrude_surface`,
`skin_surface`, `surfaces_to_solid` (intersect / stitch -> named design body), `cut_with_surface`, `list_surfaces`
(read). From the proven spikes (gotchas G35-G37). live_surfacing 8/8 (online): intersect = spike volume
16,712,507 (spike 16,712,504), stitched crowned box 6 faces, skin through the guide crest.

## 0.5.0 - 2026-11-30
Subdivision tools (61 tools): `subd_start`, `subd_loop_cut`, `subd_move` (region selection, tip / lift, dry_run),
`subd_crease`, `subd_finish`, builder `soft_block`. Generic versions of the user workspace's raw-COM subdivision
script (now data only: it writes build_steps files). Cage faces after moves can be twisted (non-planar): they are
found by their straight edges. live_subdivision 15/15 (online): tub recipe from the generic tools = 276.0 L, as
the old script.

## 0.4.0 - 2026-11-30
- OLE message filter (core/message_filter.py): calls Solid Edge rejects as busy are resent for up to 30 s, writes included; `busy_waited_s` in results.
- New tool `show_bodies` (show / hide / isolate design bodies of a scratch part; 55 tools).

New tool `build_steps` (optimization plan step 4, 53 tools): runs a list of this server's tool calls on one part
in one call. Validates every step before anything runs, fills in `document` / `units`, MCP progress per step,
stop-on-error with `not_run`, `only=[bodies]` rebuild (multi-panel steps rebuild just the named panels),
check_design at the end, per-step `elapsed_s`. Not allowed inside: build_steps, new_part, close_scratch,
capture_view. Live test `tests/live/live_build_steps.py` 8/8 (6-step build 2.8 s).
- build_steps shows progress on Solid Edge's status bar ("SE MCP build: step 3/12: add_panels ... (5 s)", then
  "done, N/N steps" or "STOPPED at step n"); UI only (plan step 2, gotchas G40).
- `tests/live/live_shape_tools.py` runs on build_steps with its own fixed fixture (no skill dependency), 9/9.
- build_steps: step references "$n.field" (sketch -> extrude / loft), `steps_file` (big generated lists stay off
  the chat), `"optional": true` steps (failure reported, build goes on), `only` follows add_body groups and
  references. New tool `show_sketches` (54 tools). live_build_steps 10/10.

## 0.3.0 - 2026-11-30

Runtime measuring (optimization plan step 3).

- Every dict result carries `elapsed_s` (time the call spent in Solid Edge); the instructions tell the model to
  use it for time estimates.
- New `logs\calls.log`: one line per tool call, read AND write (ts, tool, kind, ms, ok).
- `logs\actions.log`: timestamps now in milliseconds, plus `duration_ms` on every write.
- Dev: `dev/scripts/runtime_stats.py` summarises calls.log per session (SE time vs gaps between calls).

## 0.2.0 - 2026-11-30

The server is now fully generic: no domain rules, company names or trade standards in what it tells the model.
Domain knowledge (what to model, standard sizes, conventions, recipes) belongs in the client's skills.

- Server instructions rewritten: tool usage only. Removed furniture rules (fronts / reveals, standard walls,
  one part per drawing, centring convention) and the `/measure` answer format; they live in the skills / commands.
- `cushion_loft` replaced by the generic **`profile_loft`**: loft through scaled copies of one traced profile
  (stations = offset, scale toward an anchor line, stretch). The tight-cushion recipe moved to the seating skill
  (`cushion_stations.py` computes the stations; reproduces the old sections within 0.01 mm).
- `add_hollow_profile`: kinds renamed `metal` -> `tube`, `wood` -> `boards`; wall-standard flagging removed
  (`standard_wall`, `wall_note` no longer returned).
- `measure_bodies`: default units mm (was in); answer-format instructions removed from the description.
- Tool descriptions: furniture / company examples replaced by neutral ones (no tool, argument or result changes
  besides the three above).
- New unit tests: scaled loft sections, and a guard that fails if domain wording appears in the instructions or
  any tool description.

## 0.1.0 - 2026-11-30

Restructured into an installable package (no tool changes: the 52 tools, their arguments and descriptions are
identical to the previous `server.py`).

- `src/solid_edge_mcp/` package: `server.py` (entry point), `app.py` (shared objects), `tools/` (tools split by
  area), `core/` (COM worker, safety, environments, units, paths), `se/` (Solid Edge operations).
- Start with `python -m solid_edge_mcp` or the `solid-edge-mcp` command (`pip install -e .`).
- Runtime data moved out of the code folder to `%LOCALAPPDATA%\SolidEdgeMCP\` (env `SE_MCP_DATA`): logs and our own
  hole settings.
- Tests: `tests/unit/` (pytest, no Solid Edge) and `tests/live/` (running Solid Edge).
- Development material (exploration spikes, API notes, history, helper scripts) moved to `../dev/`, outside the
  server.

Earlier work (phases 0-5: read tools, scratch writes, ONLINE/OFFLINE environments, synchronous multi-body modeling,
holes, planes, mirror, pattern, revolve / loft / sweep, shape builders) is logged in `dev/docs/history.md`.

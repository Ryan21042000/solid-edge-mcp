---
name: drawings
effort: low
description: Work on Solid Edge DRAWINGS (.dft drafts) through the solid-edge MCP server - create a drawing of a part, place / move / scale / delete drawing views, section and detail views, component sheets, show or hide bodies in a view, dimensions on views, callouts, notes, balloons, leaders, center lines, blocks, 2D lines and fills, sheets (add, rename, delete, reorder), tables, title block and drawing properties, and pictures of a sheet. Use it whenever the user asks to make, change, check or clean up a drawing or a sheet, even if they never say "skill" or "drawings". Modeling the part itself is a different skill (casegoods / seating).
---

# Drawings in Solid Edge (solid-edge MCP)

The user's words in the chat win over any default here. Pick the recipe, load its tools in ONE ToolSearch
(`select:` + the names, all at once), run the calls in order, check each result, ONE picture at the end.

## Recipes (start here)

### R1 New drawing of a part (the company standard)
Tools: `select:mcp__solid-edge__new_drawing,mcp__solid-edge__add_drawing_views,mcp__solid-edge__edit_drawing_view,mcp__solid-edge__add_drawing_dimensions,mcp__solid-edge__add_dimension,mcp__solid-edge__delete_drawing_items,mcp__solid-edge__get_draft_info,mcp__solid-edge__set_drawing_properties,mcp__solid-edge__set_table_cells,mcp__solid-edge__capture_drawing`
1. `new_drawing(document=<saved part>, template="Hospitality\\KH_Draft.dft")` (ALWAYS, Teamcenter on or off; never ask). A part
   that already has a drawing returns `existing_drawing`: work in that one.
2. `add_drawing_views(draft, area_mm=[30, 30, 340, 212])` (KH_Draft B-size; the inset keeps dims inside the border).
3. Scale: if the front view's scale has decimals, `edit_drawing_view(view="front", scale="1:N")` with N rounded UP.
4. `add_drawing_dimensions(draft, style="KH_Design", text_scale=1.5, round_off="1/64", text_position="center",
   arrows="inside")`.
5. Fix to the standard layout ("Standard dimensions" below): delete the front height it put on the RIGHT, add it on
   the LEFT; top view width / depth (or Ø for a round top); the part dims.
6. Title block + revision chart (R2).
7. ONE `capture_drawing(draft)`: check overlaps, values centered, arrows inside, everything inside the border.
   Tell the user to run Update Views for the title block.

### R2 Title block + revision chart
Tools: `select:mcp__solid-edge__set_drawing_properties,mcp__solid-edge__set_table_cells,mcp__solid-edge__get_draft_info,mcp__solid-edge__get_file_properties`
- `set_drawing_properties(draft, {...})` with the fields in "Title block" below; then the REVISION CHART row
  (`get_draft_info(include=["tables"])` once to find it). Read back with `get_file_properties`, no picture.

### R3 Revise a drawing (redline done in the model)
Tools: R2's + `mcp__solid-edge__allow_editing` for a saved checked-out drawing.
- Make the changes (R4 / references), then ONE new REVISION CHART row ("Revision chart" below).

### R3b Redline TEXT changes on the drawing (table cells, callouts, notes; no dimension changes)
Tools: `select:mcp__solid-edge__allow_editing,mcp__solid-edge__get_draft_info,mcp__solid-edge__set_table_cells,mcp__solid-edge__place_block,mcp__solid-edge__add_annotation,mcp__solid-edge__edit_callout_text,mcp__solid-edge__delete_drawing_items,mcp__solid-edge__capture_drawing`
The redlines are already read (message before): act at once, no re-reading, no session check.
1. ONE step, in parallel: `allow_editing(confirm="EDIT SAVED PARTS", document=<draft>)` + `get_draft_info(<draft>,
   sheet=<the redlined sheet>, include=["tables", "annotations"])` (no "dimensions" unless a dimension changes;
   `sheet` only if the tool offers it). The tool offers `find`: give it the old wording instead,
   `find=["METAL", "VENEER"]` = only those callouts, blocks and table rows (with their row number). Blocks are found
   by NAME: the grain notes are named "VENEER HORIZONTAL WIDE" though they show "VENEER GRAIN".
2. ONE step, in parallel: every edit (`set_table_cells`, `place_block` for finish / grain notes (R6),
   `add_annotation` with `edge={"body", "side"}` for other text, `edit_callout_text`).
3. ONE `capture_drawing` of that sheet, then the reply.

### R4 Add / fix one dimension
Tools: `select:mcp__solid-edge__get_draft_info,mcp__solid-edge__add_dimension,mcp__solid-edge__edit_dimension,mcp__solid-edge__delete_drawing_items,mcp__solid-edge__capture_drawing`
- `get_draft_info(include=["edges"])` once, `add_dimension` with the look options, compare the returned value with
  the size you expect (wrong value = wrong edge: pick again, never override the text). Details:
  references/dimensions.md.

### R6 Finish / grain notes on the views (the user's "Draw in View" blocks; user 2026-12-22)
Tools: `select:mcp__solid-edge__place_block,mcp__solid-edge__get_draft_info,mcp__solid-edge__capture_drawing`
Veneer / HPL / LPL / solid wood grain, METAL, FABRIC, STONE TOP, OPEN ... are the company BLOCKS inside the view at
scale 1, NEVER text callouts. `library="<workspace>\\blocks\\KH NOTATIONS.dft"` (full path).
1. ONE call: `place_block(draft, library=..., units="in", blocks=[{"block": "VENEER VERTICAL WIDE", "view": "front",
   "body": "END LEG L"}, ...])` = centred on each body. `offset=[0, -2]` clears a pull or an opening.
   (No `body` argument in the tool = server before 1.0.4: one call per block with `at`.)
   Grain on EDGES (frame / shelf fronts, user asks "arrows on edges") = block `_ARROW`: it points UP at 0 deg (vertical
   members); horizontal members rotation_deg=-90 so it points LEFT TO RIGHT, always (user 2026-12-23).
   A back panel seen only through openings is refused as hidden: place it with `at` in an open bay, clear of dims (learned 2026-12-23).
2. `fits_body: false` = take the next smaller one (EXTRA WIDE > WIDE > NARROW > EXTRA NARROW). ONE picture.
Which block: `<MATERIAL> HORIZONTAL | VERTICAL <size>`: the grain direction of that piece from the spec / redline.
Every name: `place_block(draft, library=...)` with no block. Other libraries: references/sheets-text.md "Blocks".

### R7 Opposite-handed (mirrored) unit: part + its sheet (the user's sequence, video 2026-12-22)
Tools: `select:mcp__solid-edge__mirror_part,mcp__solid-edge__allow_editing,mcp__solid-edge__get_draft_info,mcp__solid-edge__edit_sheets,mcp__solid-edge__add_drawing_view,mcp__solid-edge__edit_drawing_view,mcp__solid-edge__place_block,mcp__solid-edge__capture_drawing`
Do every step yourself; only saving is the user's.
1. No `<item>-OPPOSITE.par` yet: `mirror_part(source=<the part>, template="Hospitality\\KH_Part.par")` (new part, Ordered, Part Copy mirrored
   left / right). Then the user saves it into Teamcenter as `<item>-OPPOSITE` (a drawing can't show an unsaved part).
   Ask them to save their open work BEFORE this call. Tool missing (older server) = the user makes this part.
2. `allow_editing` + `get_draft_info(sheet="MAIN VIEWS")`: the main view's scale and box.
3. `edit_sheets` add `LEFT UNIT` (or `RIGHT UNIT`: the hand the redline names; the side the cabinet is on in the
   mirrored view), then move it to number 2.
4. `add_drawing_view(orientation="dimetric", scale=<main view's>, model="<item>-OPPOSITE.par", sheet=<new sheet>,
   place_mm=<centre of the main view's box>)`, then `edit_drawing_view(shading="gray")`.
5. Label = the draft's own block on the SHEET: `place_block(block="__LEFT UNIT" | "__RIGHT UNIT", sheet=<new sheet>,
   place_mm=[<view centre x - 12>, <view box bottom - 10>], scale=1.25)`. Not inside the view: placed there under
   the unit it stays invisible.
6. ONE `capture_drawing` of the new sheet; ask the user to save.

### R5 Other jobs (read the one reference the job needs)
| Job | Tool | Reference |
|---|---|---|
| One more view, auxiliary, rectangular detail | `add_drawing_view` | views.md |
| Section / round detail | `add_section_view` / `add_detail_view` | views.md |
| Stone page, component sheet, bodies per view | `add_drawing_views(sheet=)` / `add_component_views` / `set_view_bodies` | views.md |
| Scale, shading, caption, lock, hidden edges, move / delete a view | `edit_drawing_view` | views.md |
| Note text, callout, balloon, leader, stone title callouts | `add_annotation` / `edit_callout_text` | sheets-text.md |
| Center lines, blocks, lines / fills | `add_center_lines` / `place_block` / `draw_2d` | sheets-text.md |
| Add / rename / delete / reorder sheets | `edit_sheets` | sheets-text.md |
| Move / delete items | `move_drawing_items` / `delete_drawing_items` | sheets-text.md |

## Rules for every job

- **Which drawing may be changed:** never-saved drafts (new_drawing's, or one the user opened); OFFLINE the
  scratch folder; ONLINE a saved, checked-out Teamcenter drawing after `allow_editing(confirm="EDIT SAVED PARTS",
  document=<draft>)` - the user's request IS the permission, call it yourself, never on your own initiative.
  Read tools work on any open drawing. Never save / close / offer to save. `set_file_property` is refused
  online: drawing properties = `set_drawing_properties` (in memory, online too).
- **Calls:** `draft` always explicit ("Draft2"). Read `get_draft_info` with only the `include` the job needs and
  (when the tool offers it) `sheet=<the sheet you work on>`, ONCE; read it again only after deletes or view moves
  (ids / boxes change). A result "too large, saved to a file" = never Grep / Read that file: call again narrower
  (one sheet, fewer include words) (learned 2026-12-22: 8 steps lost searching a 69k dump). Check every result: `moved` (other views
  slid / shrank: tell the user), `not_moved`, `failed`, values, refusals (they list the valid names: use them).
- **Pictures:** one `capture_drawing` when a round of changes is done (or the user asks), not after each call.
- **Inside the drawing area (user 2026-12-11):** views, dims, notes, blocks, table text go INSIDE the sheet border.
  The boxes BESIDE the paper ("Additional Resources" left, "Checklist" right) are the designer's reference: never
  write, move or place there - except the handed COMPONENTS CHART ("Tables"). `place_mm` stays within `size_mm`.
- **Sizes are written W X D X H (user 2026-12-11):** chart MODEL SIZE, title block UnitSize / OVERALL DIMENSIONS,
  stone size: inches, width X depth X height, upper-case X, fractions with a space - `24 X 18 X 26`,
  `20 1/2 X 18 X 3/4`. No inch marks, no W / D / H / THK. (Sizes in NOTES text: the shop-drawing skill.)
- **Leave the NOTES box alone (user 2026-12-11):** never write into a sheet's NOTES text box (main or stone page):
  the user pastes the notes (shop-drawing writes them in the chat); writing it wipes its numbering.
- **Views:** every view scale 1:WHOLE NUMBER, rounded UP (user 2026-12-13); a scale outside Solid Edge's list
  shows as a decimal in the scale box - ask the user to check it reads "1:N" (user 2026-12-14). Never delete
  EVERY view of a draft to redo them: the model link goes with the last view (learned 2026-12-17).
- **Never script Solid Edge yourself** for something the tools can't do: `report_issue` and tell the user.

## Standard dimensions (EVERY new drawing; user 2026-12-13, 12-16, 12-17)
add_drawing_dimensions alone is NOT the standard (it puts the height on the right). Style KH_Design, text_scale
1.5, round_off 1/64 on every dimension.
- **Overall dims above / left, never right:** FRONT width ABOVE + height LEFT; RIGHT depth ABOVE; TOP width above
  + depth left. Height on the left = `add_dimension(view="front", kind="distance", edges=[{"body": <top body>,
  "side": "top"}, {"body": <floor body>, "side": "bottom"}], vertical=true, offset=<negative>)`.
  `offset` is PAPER distance, not model: ~0.4 in (10 mm) off the view; 4 in lands 100 mm out, past the border (learned 2026-12-23).
- **Overall height to the FLOOR:** a unit on levelers / glides = WITH them (the leveler body's bottom edge, e.g.
  "Wood Block"); no levelers = the base / leg bottom. The title block UnitSize uses the same height. Base / leg
  part dims stay to the base bottom (user 2026-12-17).
- **Round top:** `add_dimension(kind="diameter", edges=[{"at": <point on the circle>}])` in the TOP view (Ø on a
  leader); no width / depth on the top view. Oval top: no pickable edges yet - keep width / depth on front /
  right and say so.
- **Part dims on the OTHER sides (right / below):** FRONT top thickness and base / leg height stacked on the
  RIGHT, base width BELOW, openings / gaps where they are; RIGHT view base depth BELOW.
- **Look, on EVERY add:** `text_position="center"`, `arrows="inside"`. A SHORT dim with no room between the arrows:
  `arrows="outside"`, `text_position` = the end away from its neighbor; never let values touch. Extension lines
  short and clear of the model: `extension_align=true`; when both points sit far inside (big-radius top view),
  raise `extension_gap` (~9.5) until the lines stop a few mm before the outline.

## Title block (drawing properties; user 2026-12-11, 12-14, 12-16, 12-17)
`set_drawing_properties(draft, {...})` - only EXISTING names (an unknown one is refused with the list; a value
Solid Edge won't set comes back in `failed`). Never the part's properties.
| Field | Value |
|---|---|
| Project Name (ProjectInformation) | shows as the title block DESCRIPTION: keep what is there unless the user asks (learned 2026-12-21) |
| Revision | follows Teamcenter: don't write |
| CustomerModel# | the customer's (designer's) number from the spec, e.g. its sketch / item no.; NEVER the KH model number (5147A..XX = KH Model, already in the title block) (user 2026-12-21) |
| UnitSize | W X D X H (`57 X 20 X 30`), height as in "Standard dimensions" |
| REGID | the KH Vibe task's RegID (`pm_find_tasks`) |
| Reference Unit | `-` when none |
| KH Project | the KH Vibe task's PROJECT NAME exactly as the app writes it, NOT upper case (not the customer's project number) (user 2026-12-21) |
| Project (custom) | leave alone |
The title block shows new values only after the user runs Update Views: tell them, don't re-capture to check.
Filling the properties ALWAYS includes the REVISION CHART row (new drawing: row 1 "INITIAL RELEASE").

## Tables (company template; user 2026-12-11, 12-14, 12-16)
`get_draft_info(include=["tables"])` lists index, sheet, on_sheet, header, cells. Pick by HEADER + `on_sheet: true`
(`on_sheet: false` = a side table beside the paper: never fill it), never by index alone.
`set_table_cells(draft, table, cells=[{"row": 1, "col": 2, "value": "..."}], add_rows=0)`: 1-based, row 1 = first
row under the header; `add_rows` adds rows at the end first; all or nothing. Keep cell text short (cells wrap).
- **REVISION CHART** (REV / REVISION DESCRIPTION / ENGINEER / DATE): every revision adds ONE row at the bottom
  (`add_rows=1`, then write it); earlier rows never change.
  - REV = the drawing's CURRENT revision: a RELEASED file the user revised -> the new number; not released -> the
    same number as the row above. From the title block REVISION / item revision, not the table; ask if unclear.
  - REVISION DESCRIPTION = short, UPPER CASE, what the MODEL changed (check the bodies: a shortened divider =
    "ADJUST CENTER DIVIDER", a converted part = "CHANGE ADJ SHELF TO FIXED SHELF"); several changes = several
    lines in this one cell (a real newline), never extra rows (user 2026-12-15).
  - ENGINEER = the user's initials from `user-info.md` in the workspace root; missing = ask once, write
    `initials: XX` there (personal: never in git). DATE = M/D/YY.
  - The server never revises in Teamcenter: the rev only goes up because the user revised the released file.
- **COMPONENTS CHART** (MODEL # / MODEL DESCRIPTION / MODEL SIZE) = ONLY for a K/D product: a unit that ships in
  one piece gets NO components chart (don't fill it; the user moves it off the sheet) (user 2026-12-23). K/D parts: one row per piece that
  ships separately (`-A` main unit, `-B` ...), its own W X D X H; DESCRIPTION = just the name (STONE TOP), no
  "(SHIPS SEPARATE)". The second chart beside the sheet ("MODEL # - LEFT OR RIGHT UNIT", on_sheet false) is for a
  HANDED product only, when the user asks.
- **MATERIAL SPECIFICATIONS** ("FINISH CHART"; rows VENEER, HPL, LPL, METAL, STONE, GLASS): write col 2 on the
  matching label's row; never relabel col 1 (Table Properties keeps the template labels - server bug, reported).
  The user deletes unused rows / adds a missing material in Table Properties > Data (learned 2026-12-14).
- A NEW table can't be made: only the template's tables.

## Naming and positions
| Thing | How to name it |
|---|---|
| Sheet | its name ("Sheet1"); default the active sheet |
| View | its name from get_draft_info, or "front" / "top" / "right" when only one view on the sheet has it |
| Item | id "kind:key" ("dimension:20640") from get_draft_info or the add_* result, + its `fingerprint` when editing / moving / deleting; items inside a view also need `view=` |
| Edge | `{"body": "<body>", "side": "left" / "right" / "top" / "bottom"}` (outermost straight edge on that side AS SEEN in the view) - use this first; `{"at": [x, y]}` only for a point exactly ON an edge (a guessed point misses, a corner where two bodies meet is refused as ambiguous; learned 2026-12-22) |
Keys are not in order: never guess the newest item, use the returned id.
| Position | Means | Units |
|---|---|---|
| `place_mm = [x, y]` | SHEET position from the sheet's lower-left corner | always mm |
| `at`, `rect`, edge `at`, draw_2d / place_block with `view` | MODEL position in a view, from the LEFT / BOTTOM of the bodies SHOWN there (not the part origin) | `units` |
| `offset` (dims), `dx` / `dy` (move) | a distance on the sheet; offset > 0 right / above, < 0 left / below | `units` |

## Not possible yet (say so, offer the workaround)
- A new table; change a TEXT box's wording (delete + add again; a CALLOUT: `edit_callout_text`); a dimension's
  style (delete + add with `style`); dimensions on detail views (dimension the source view); ordinate / chamfer
  dims, stacking, broken-out sections, break lines, weld / finish / GD&T symbols; updating out-of-date views
  (report `out_of_date_views`, the user updates them).

## Lessons: once, at the END of the job
When a call only worked after a failed try, a result looked wrong in the picture, or the user corrected how a tool
was used: note it, and when the job is DONE add one short rule to this skill (SKILL.md only for what every job
needs, else the matching reference), ending "(user YYYY-MM-DD)" or "(learned YYYY-MM-DD)". A new rule that
contradicts an old one REPLACES it; no part numbers or project names. Then one line in the reply: "Skill updated:
<file> - <rule>". Never edit the skill in the middle of a job.

## References (only when the job needs one)
- `references/views.md` - views, sections, details, stone page, component sheets, bodies per view.
- `references/dimensions.md` - edge picks, single dimensions, editing / moving dimensions.
- `references/sheets-text.md` - sheets, stone title callouts, text / callouts / balloons, center lines, blocks, 2D,
  moving and deleting items.
- `references/pitfalls.md` - traps and what to do about them.

# Sheets, tables, title block, notes, blocks, 2D

## Sheets
`edit_sheets(draft, action, name, ...)`, working sheets only (background / title-block sheets are never changed):
- `"add"`: new sheet `name` at the end, paper size and background copied from the active sheet; `background=` a
  background sheet by name instead (`get_draft_info(include_background=true)` lists them).
- `"rename"` (`new_name`), `"activate"`, `"move"` (`number` = position, 1 = first).
- `"delete"`: a sheet with views needs `confirm=true`; the last working sheet always stays. Confirm with the
  user before deleting a sheet that has views or items they made.
- Returns the sheet order: check it.

## Tables
- `get_draft_info(draft, include=["tables"])`: index, sheet, origin_mm, on_sheet, header, cells of each table.
  `on_sheet: false` = a template side table beside the paper: never fill it (user 2026-12-11).
- `set_table_cells(draft, table=<index or name>, cells=[{"row": 1, "col": 2, "value": "..."}], add_rows=0)`:
  1-based, row 1 = first row under the header. `add_rows` adds rows at the end first. Cells outside the table
  are refused with its size. All or nothing. The table redraws right away (server 0.19.1).
- **The company template's tables** (user 2026-12-11; the user's names in quotes):
  | Table on the sheet | Also called | Header | Index in the template |
  |---|---|---|---|
  | MATERIAL SPECIFICATIONS | "FINISH CHART" | MATERIAL / KH DESCRIPTION (rows VENEER, HPL, LPL, METAL, STONE, GLASS) | 4 |
  | COMPONENTS | "COMPONENTS CHART" | MODEL # / MODEL DESCRIPTION / MODEL SIZE (`24 X 18 X 26`) | 3 |
  | REVISIONS (title block) | "REVISION CHART" | REV / REVISION DESCRIPTION / ENGINEER / DATE | 1 |
  Indexes can change in other drawings: pick by header + `on_sheet: true`, never by index alone.
- **Revising a drawing = a new row in the REVISION CHART** (user 2026-12-11). Every revision adds ONE row at the
  bottom (`set_table_cells(..., add_rows=1)`, then write that row); earlier rows are never changed.
  | Column | What goes in |
  |---|---|
  | REV | the drawing's CURRENT revision. RELEASED file: the user revised it (in Teamcenter), so the rev number went up -> the new number. NOT released: the rev number stays -> the same number as the row above. Don't work it out from the table: take it from the title block REVISION field / the item revision, ask if unclear |
  | REVISION DESCRIPTION | short, UPPER CASE, what changed (docs-review drafts it from a redline). SEVERAL changes = several LINES in this one cell (a line break in the value, like the user's Alt+Enter), never extra rows. Describe what the MODEL actually changed, not the redline's wording: check the bodies first (a divider shortened = "ADJUST CENTER DIVIDER", not "REMOVE"; an existing part converted = "CHANGE ADJ SHELF TO FIXED SHELF", not "ADD") (user 2026-12-15) |
  | ENGINEER | the user's initials from `user-info.md` in the workspace root (see below) |
  | DATE | the date of this revision, M/D/YY (12/11/26) |
  The server never revises in Teamcenter: a rev number only goes up because the user revised the released file.
- **The user's initials (once per user, user 2026-12-11):** read `user-info.md` in the workspace root. If it is
  missing or has no initials, ask the user once, then write it (`initials: XX`) - every later chat reads it. It
  is personal: never in git (skills/.gitignore), never shipped.
- **COMPONENTS CHART = the unit's K/D parts** (user 2026-12-14): one row per piece that ships separately -
  `-A` the main unit, `-B` ... each K/D part, with its own W X D X H. MODEL DESCRIPTION = just the component's
  NAME (STONE TOP, CUSHION BOX): no "(SHIPS SEPARATE)" / "(SHIPS K/D)" remarks (user 2026-12-16).
- **The second COMPONENTS CHART beside the sheet** (in the Additional Resources box, title "MODEL # - LEFT OR
  RIGHT UNIT", `on_sheet: false`, index 2) is the SUB-TABLE for a HANDED product (left and right versions). Fill
  it only when the product has left / right units and the user asks; otherwise leave it as it is.
- MATERIAL SPECIFICATIONS: writing the MATERIAL column (col 1) changes only what the sheet shows; Table
  Properties > Data keeps the template labels (VENEER, HPL, LPL ...). Never relabel rows: write col 2 on the
  matching label's row, and have the user delete unused rows (and add a missing material like VINYL) in Table
  Properties > Data - the tool can't delete rows (learned 2026-12-14). This is a SERVER BUG (user 2026-12-14:
  a write must change both the display and the Table Properties value); reported, remove this rule once fixed.
- Cells are narrow: long text wraps and the row grows taller. Keep cell text short (initials + date in the
  revision table).
- A NEW table can't be made yet: use a table the template already has.

## Title-block callouts (stone page and others)
- Some title-block fields are CALLOUTS on the working sheet, not properties: on the STONE sheet `KH MODEL NUMBER`,
  `OVERALL DIMENSIONS` ("ENTER SIZE") and `DESCRIPTION` ("ENTER DESCRIPTION"). Change them in place with
  `edit_callout_text(draft, item="callout:<n>", text=..., sheet="STONE")` (ids from
  get_draft_info include=["annotations"]).
- `source_text` in the listing = the text behind the display. KH MODEL NUMBER is `%{Document Number}-B`: keep
  the `%{Document Number}` link and change only the suffix (`%{Document Number}-A`); the tool refuses to drop a
  link unless replace_links=true (only if the user asks).
- Sizes: `36 X 22 X 3/4` (SKILL.md "Sizes").

## Title block and drawing properties
- The title block shows the drawing's properties (`%{Property}` codes on the background sheet), so filling it =
  `set_drawing_properties(draft, {"Project": "...", "<custom name>": "..."})`. The values are written at once
  (get_file_properties shows them), but the title block shows them only after the user runs Update Views:
  tell them to, don't re-capture to check (server bug, reported) (user 2026-12-17).
- Only EXISTING properties: an unknown name is refused with the full list - pick from it, don't invent names.
  A property Solid Edge won't set comes back in `failed` (e.g. a document number Teamcenter fills).
- Check with `capture_drawing` that the title block shows the values.
- **Property Manager fields** (user 2026-12-11; drawing only - never the part's properties): Project Name
  (ProjectInformation), Revision (ProjectInformation, follows Teamcenter: don't write), and the Custom ones
  CustomerModel#, UnitSize (`57 X 20 X 30`, W X D X H), REGID, Reference Unit (`-` when none), KH Project.
  KH Project = the PROJECT NAME from the KH Vibe task's project, upper case (not the customer's project number /
  name); REGID = the task's RegID (KH Vibe `pm_find_tasks`). Leave the `Project` custom property alone
  (user 2026-12-16).
  Filling the properties ALWAYS includes the REVISION CHART: write ENGINEER (initials) + DATE on the current
  rev's row (a new drawing: row 1 "INITIAL RELEASE") (user 2026-12-14).
  `set_drawing_properties(draft, {"UnitSize": "...", ...})` writes them in memory (a saved Teamcenter drawing
  needs `allow_editing` first - the user's request is the permission); the user saves. Read back with
  `get_file_properties`.

## Text, callouts, balloons, leaders
`add_annotation(draft, kind, text, ...)`:
- `kind="text"`: a text box at `place_mm=[x, y]` (sheet). New lines with `\n`.
- `kind="callout"` (text + leader), `"balloon"` (circle with text, e.g. an item number), `"leader"` (arrow only):
  point at an edge of `view` (`edge` = body + side, or `at`); the text goes at `place_mm` (default 15 mm right /
  above the edge).
- `text_scale`, `style` (a text style of the draft). Property codes like `%{File Name}` work in the text.
- Changing existing wording: delete and add again (the id changes).
- A line break must be a REAL newline character in the text argument; a typed backslash + n shows up as a
  literal "\n" on the sheet (learned 2026-12-14).
- Company template MAIN VIEWS sheet: the MATERIAL SPECIFICATIONS + COMPONENTS tables fill the top-left band
  (sheet y above ~215 mm for x < ~200 mm); keep notes below it and left of the NOTES box (x < ~350 mm)
  (learned 2026-12-14).

## Center lines and marks
`add_center_lines(draft, view, ...)`, exactly one of: `between=[edge, edge]` (a center line between 2 straight
edges), `marks="circles"` (a mark on every circle in the view), `at=[x, y]` (one mark at a model position).

## Blocks
- `place_block(draft, block="<name>", place_mm=[x, y])` on the sheet, or `view=` + `at=[x, y]` inside a view (it
  then moves / scales with the view). `scale` matters: at 1 a label block can be large. `rotation_deg`.
- `library="<block library .dft>"` imports its blocks into the draft (the library is only read).
- An unknown name is refused with the draft's block list.

## 2D geometry and fills
- `draw_2d(draft, shapes=[...])`: `{"type": "line" | "rect" | "polyline", "points": [[x, y], ...]}`,
  `{"type": "circle", "center", "radius"}`, `{"type": "arc", "center", "start", "end"}` (counter-clockwise);
  optional `"style"` (a line type of the draft: "Phantom", "Hidden" ...) and `"width"` (mm).
- Without `view`: sheet mm. With `view`: model units inside that view.
- `fill={"style": <fill style>, "at": [x, y]}` fills the closed area around that point. All or nothing.

## Moving and deleting items
- Ids from `get_draft_info(include=["dimensions", "annotations", "blocks"])` or the add_* results; pass
  `{"id", "fingerprint"}` when the drawing may have changed since you read it.
- `move_drawing_items(draft, items, dx, dy)` (sheet distance); `delete_drawing_items(draft, items)`.
- Items placed inside a view need `view=`. Views are moved / deleted with `edit_drawing_view`, not these tools.
- Re-read ids after a delete.

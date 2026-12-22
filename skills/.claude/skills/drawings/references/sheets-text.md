# Sheets, tables, title block, notes, blocks, 2D

## Sheets
`edit_sheets(draft, action, name, ...)`, working sheets only (background / title-block sheets are never changed):
- `"add"`: new sheet `name` at the end, paper size and background copied from the active sheet; `background=` a
  background sheet by name instead (`get_draft_info(include_background=true)` lists them).
- `"rename"` (`new_name`), `"activate"`, `"move"` (`number` = position, 1 = first).
- `"delete"`: a sheet with views needs `confirm=true`; the last working sheet always stays. Confirm with the
  user before deleting a sheet that has views or items they made.
- Returns the sheet order: check it.

## Tables, title block, revision chart
In SKILL.md ("Tables", "Title block").

## Title-block callouts (stone page and others)
- Some title-block fields are CALLOUTS on the working sheet, not properties: on the STONE sheet `KH MODEL NUMBER`,
  `OVERALL DIMENSIONS` ("ENTER SIZE") and `DESCRIPTION` ("ENTER DESCRIPTION"). Change them in place with
  `edit_callout_text(draft, item="callout:<n>", text=..., sheet="STONE")` (ids from
  get_draft_info include=["annotations"]).
- "Fill stone size" = SIZE (W X D X thickness of the slab) AND DESCRIPTION ("STONE TOP") together, no question
  (user 2026-12-21).
- `source_text` in the listing = the text behind the display. KH MODEL NUMBER is `%{Document Number}-B`: keep
  the `%{Document Number}` link and change only the suffix (`%{Document Number}-A`); the tool refuses to drop a
  link unless replace_links=true (only if the user asks).
- Sizes: `36 X 22 X 3/4` (SKILL.md "Sizes").

## Text, callouts, balloons, leaders
`add_annotation(draft, kind, text, ...)`:
- `kind="text"`: a text box at `place_mm=[x, y]` (sheet). New lines with `\n`.
- `kind="callout"` (text + leader), `"balloon"` (circle with text, e.g. an item number), `"leader"` (arrow only):
  point at an edge of `view`: `edge={"body": "<body>", "side": "top"}` first time (finish / grain
  notes are blocks, not callouts: SKILL.md R6); `at` only for a point exactly ON an edge (learned 2026-12-22: 3 guessed `at` points
  failed). The text goes at `place_mm` (default 15 mm right / above the edge).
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
- `library="<block library .dft>"` brings the named block into the draft (the library is only read). The user's
  libraries are in `<workspace>\blocks\` (copied from Teamcenter "KH 2D Blocks", 2026-12-22): KH NOTATIONS (finish,
  grain, view labels), KH ELECTRIC (outlets, switches, plug), KH SCREWS. The first read takes ~6 s, later reads are
  quick. Company template drafts already hold some: no library needed for those.
- Inside a view: `view` + `body` (centred, optional `offset`), scale 1. A body hidden behind others in that view is
  refused: use another view.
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

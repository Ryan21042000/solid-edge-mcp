# Drawing tools round 3: editing a drawing set (design, 2026-12-09)

Status: tool list OK'd by the user 2026-12-09 ("OK the list, yes to both, go ahead and build them").
Basis: the live Draft command catalogue `dev/docs/draft_commands.md` (G59). Company names: placeholders only.

## Goal
Generic server tools for every Draft command family a drawing set uses (scope "B"), so Claude can do the
repetitive drafting after the views are placed. The user's drafting HABITS (which dimensions, where notes go,
which blocks) come later in a Design Engineer `drawings` skill, never in the server.

## Decisions (user, 2026-12-09)
- D1. `set_drawing_properties` writes a drawing's properties IN MEMORY, also ONLINE (never `Properties.Save`,
  never saves the draft). `set_file_property` stays refused online.
- D2. `place_block` may READ a block library `.dft`, Teamcenter's local cached copy included; the file is only
  read (its modified time must be unchanged afterwards).
- D3. Detail dimensions are in scope again (`add_dimension`, `edit_dimension`).
- Out of scope: weld symbols, surface finish, GD&T, datums; coordinate (ordinate) dimensions until a spike
  makes them work without broken leftovers.

## Common rules (every new tool)
- R1. Same document rules as the existing drawing tools: `_scratch_doc(app, draft)` + draft type check (never-
  saved drafts, scratch drafts offline, a saved checked-out Teamcenter drawing after allow_editing). Never save,
  check in, check out or revise. Every write is logged (`_write`).
- R2. Lengths in `units` ("mm" default, "in"). Sheet positions are sheet mm from the sheet's lower-left corner
  (`place_mm`); model positions are measured from the left / bottom of the bodies shown in a view (as
  add_section_view / add_detail_view do).
- R3. Edges are picked without coordinates: `{"body": <name>, "side": "left"|"right"|"top"|"bottom"}` = that
  body's outermost straight edge on that side of the view; or `{"at": [x, y]}` = the edge nearest that model
  position. The pick reports the edge it used (body, sheet mm end points). Ambiguous or empty picks are refused
  with the bodies / sides available.
- R4. Nothing half-done: a tool deletes everything it created when a later step fails (a failed creation can
  leave broken objects, G59), and reports the raw COM error.
- R5. Items on a sheet are addressed by ids from `get_draft_info` (`"<kind>:<n>"` per sheet, e.g.
  `"dimension:3"`); ids are re-read after deletes. Background sheets and template tables' structure are never
  changed (cells may be written).
- R6. Generic texts only (no company / trade words) - `test_instructions_and_tool_descriptions_are_generic`.

## Tools
1. `get_draft_info` (extended): new `include` list from "dimensions", "annotations", "blocks", "tables",
   "sheets", "edges" (default none = today's output). Dimensions: id, kind, value (units), text shown, prefix /
   suffix / override, view it measures. Annotations: id, kind (text / callout / balloon / leader), text, box.
   Blocks: id, name, position, scale. Tables: index, title / header row, rows x columns, cells. Sheets: name,
   size, background, active. Edges: per view, per body: count and the side edges R3 can pick.
2. `capture_drawing(draft, sheet)`: PNG of a whole sheet (window fit + SaveAsImage, G59); the user's active
   sheet and zoom are restored if the API allows (else: reported).
3. `add_drawing_view(draft, kind, ...)`: kind "part" (orientation front / top / right / left / back / bottom /
   iso / dimetric / trimetric, scale, place_mm or found room), "auxiliary" (fold from an R3 edge of a view),
   "detail_rect" (rectangular detail from model positions of a view). Room finding = the existing
   place_new_view logic.
4. `edit_drawing_view(draft, view, ...)`: scale, shading ("off" | "color" | "gray"), caption text and display,
   lock, hidden_edges, move to sheet, delete (a section's details go with it: reported).
5. `add_dimension(draft, view, kind, edges, ...)`: kind "distance" (two edges), "length" (one edge), "angle",
   "radius", "diameter" (the last three only once verified live); vertical / horizontal; style (made Active
   before creating), text_scale, round_off, prefix, suffix, override, offset from the view (placed outside it).
6. `edit_dimension(draft, item, ...)`: prefix, suffix, override ("" clears), text_scale, round_off, offset.
   Style change of an existing dimension fails in the API (G59): refused with "delete and add again".
7. `add_annotation(draft, kind, text, ...)`: "text" (place_mm), "callout" / "balloon" / "leader" (to an R3
   edge, text at place_mm via leader vertex); text_scale; text style made Active first.
8. `add_center_lines(draft, view, ...)`: between two R3 edges; or marks on every circle of a view / at a model
   position.
9. `place_block(draft, block, library, ...)`: a block of the draft or from a library `.dft` (D2: imported, the
   wrapper block deleted, file untouched); on the sheet at place_mm, or inside a view at a model position;
   scale, rotation_deg.
10. `draw_2d(draft, shapes, fill, ...)`: lines, rectangles, polylines, circles, arcs on a sheet (sheet mm) or in
    a view (model mm); line style name / width; optional fill (fill style + a point inside).
11. `edit_sheets(draft, action, ...)`: add (size + background copied from the active sheet), rename, delete
    (refused if it has views unless confirm), activate. Reorder only if a live spike finds the API.
12. `set_table_cells(draft, table, cells, add_rows)`: write cells of a draft table (index or title); add rows
    only if verified live.
13. `set_drawing_properties(draft, properties)`: name -> value on the drawing's existing properties (any
    property set; unknown names refused with the list) - D1.
14. `move_drawing_items` / `delete_drawing_items(draft, items, ...)`: move by dx / dy (sheet mm) or delete
    dimensions, annotations, blocks, 2D items, center lines by id. Views: use edit_drawing_view.

## Tests
- Unit (no Solid Edge): edge choice (R3), item ids, argument checks, unit conversion, generic-text guard,
  tool count.
- Live ONLINE on a NEW unsaved draft of a saved part (new_drawing + add_drawing_views first), everything
  deleted / closed unsaved at the end; the user's own drawings are never touched; the library file's mtime is
  checked unchanged.

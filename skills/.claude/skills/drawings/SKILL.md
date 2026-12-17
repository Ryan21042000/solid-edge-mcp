---
name: drawings
description: Work on Solid Edge DRAWINGS (.dft drafts) through the solid-edge MCP server - create a drawing of a part, place / move / scale / delete drawing views, section and detail views, component sheets, show or hide bodies in a view, dimensions on views, callouts, notes, balloons, leaders, center lines, blocks, 2D lines and fills, sheets (add, rename, delete, reorder), tables, title block and drawing properties, and pictures of a sheet. Use it whenever the user asks to make, change, check or clean up a drawing or a sheet, even if they never say "skill" or "drawings". Modeling the part itself is a different skill (casegoods / seating).
---

# Drawings in Solid Edge (solid-edge MCP)

This skill teaches HOW to use the drawing tools correctly: which tool does what, how to name a view, edge, item
or sheet, how to check the result, and the traps. It holds no drawing style (which views, where dimensions go,
note wording): that comes from the user's words in the chat and the workspace CLAUDE.md, and wins over any
default here.

## Keep this skill learning (update it in the same chat, without asking)

- **When:** a tool call only worked after a failed try, a result looked wrong in `capture_drawing`, or the user
  corrects how a tool was used. Not for one-off values of a drawing.
- **Where:** this skill's own folder = the Skill tool's "Base directory". SKILL.md only for what EVERY drawing job
  needs; the rest in the matching `references/` file.
- **How:** one short rule per lesson, in the section it belongs to, ending "(user YYYY-MM-DD)" or "(learned
  YYYY-MM-DD)". A new rule that contradicts an old one REPLACES it. No part numbers or project names. Then add one
  line to the reply: "Skill updated: <file> - <rule>".

## Which drawing may be changed

- Read tools (`get_draft_info`, `capture_drawing` on the active sheet) work on ANY open drawing.
- Write tools change: a drawing that was never saved (new_drawing's, or a new one the user opened); OFFLINE a
  drawing in the scratch folder; ONLINE a saved, checked-out Teamcenter drawing after
  `allow_editing(confirm="EDIT SAVED PARTS", document=<draft>)`. The user's request to change their drawing IS the
  permission: call allow_editing yourself, never on your own initiative.
- The server never saves, checks in or closes a drawing: the user does. Never offer to save.
- `set_drawing_properties` writes in memory, online too. `set_file_property` is refused online: don't use it for
  drawings.

## The working loop (every job)

1. **Read first.** `get_draft_info(document=<draft>, include=[...])` with only what the job needs: "sheets",
   "dimensions", "annotations", "blocks", "tables", "edges". It gives view names, sheet sizes, view boxes on the
   sheet, item ids and the edge sides a pick can use.
2. **One change per call**, `draft` always passed explicitly (the name or path the tools returned, e.g. "Draft2").
3. **Read the result.** Check `moved` (other views slid or shrank to make room), `not_moved`, `failed`, the
   dimension `value`, and refusals (they list the valid names: use them, don't guess again).
4. **Look.** After a round of edits, `capture_drawing(draft, sheet)` and check the picture: overlaps, text off
   the sheet, a dimension on the wrong edge, a view crossing the title block.
5. **Re-read after deletes or view moves** before using ids or boxes again.

## Work inside the drawing area (user 2026-12-11)
Everything goes INSIDE the sheet border: views, dimensions, notes, blocks, table text. The template keeps boxes
BESIDE the paper (an "Additional Resources" box on the left with lookalike tables and view links, the
"Checklist" box on the right): they are the designer's reference, never write, move or place anything there -
except the side COMPONENTS CHART for a handed (left / right) product, see references/sheets-text.md "Tables".
- Tables: of two with the same header, fill the one with `on_sheet: true` in get_draft_info. Names and the
  company template's tables: references/sheets-text.md "Tables".
- A position from `place_mm` / a move must stay within the sheet's `size_mm`; check the picture afterwards.

## Sizes are written W X D X H (user 2026-12-11)
Every size (components chart MODEL SIZE, title block OVERALL DIMENSIONS, stone size): numbers only, inches,
width X depth X height, upper-case X, fractions with a space - `24 X 18 X 26`, `20 1/2 X 18 X 3/4`. No inch
marks ("), no W / D / H / THK letters. (Dimensions in NOTES text follow the shop-drawing skill.)

## Standard view dimensions = EVERY new drawing (user 2026-12-13, repeated 2026-12-16)
add_drawing_dimensions alone is NOT the standard (it puts the height on the RIGHT).
After it, ALWAYS fix to this layout (style KH_Design, text_scale 1.5, round_off 1/64), details in
references/dimensions.md "Overall sizes":
- FRONT: width ABOVE, height on the LEFT (never right). RIGHT: depth ABOVE. Vertical dims always left.
- OVERALL height to the FLOOR: a unit on LEVELERS / glides = WITH the levelers (pick the leveler body's bottom
  edge, e.g. "Wood Block"); no levelers = the base / leg bottom. Top edge = the top body's top. The title block
  UnitSize uses the same height (user 2026-12-17, replaces the 12/16 "never the glides" rule).
- ROUND / circular top: a DIAMETER dimension (prefix symbol, leader) on the circle in the TOP view; no width /
  depth on the top view. Rectangular top: top view width above + depth left.
- PART dimensions on the OTHER sides: OVERALL dims above / left, part dims right / below. FRONT: top thickness
  (e.g. 2) and base / leg height (28) stacked on the RIGHT, base width BELOW, openings / gaps (5 7/8) where they
  are. RIGHT view: base depth BELOW.
- Check the picture: values centered, arrows inside ("Dimension look").
- Dimensions must stay INSIDE the border: call add_drawing_views with `area_mm` inset ~20 mm from the border on
  the dimensioned sides (KH_Draft B-size: [30, 30, 340, 212]); the default area puts the left / bottom dims on
  the border (user 2026-12-17). Never delete EVERY view of a draft to redo them: the model link goes with the
  last view and add_drawing_views is refused (then new_drawing makes a new draft) (learned 2026-12-17).

## Leave the NOTES box alone (user 2026-12-11)
Never write into a sheet's NOTES text box (main sheet or stone page): the user pastes the notes (the shop-drawing
skill writes them in the chat). Writing a text box also wipes its numbering / formatting.

## Naming things

| Thing | How to name it |
|---|---|
| Drawing | `draft` = its name ("Draft2") or full path |
| Sheet | its name ("Sheet1"); default = the active sheet |
| View | its name from get_draft_info, or its orientation ("front", "top", "right") when only one view on the sheet has it |
| Item (dimension, text, callout, block, line, fill, center line) | id "kind:key" ("dimension:20640") from get_draft_info or the add_* result; pass its `fingerprint` too when editing / moving / deleting |
| Item placed INSIDE a view (blocks, 2D, marks drawn in a view) | its id plus `view=` in move / delete |
| Edge of a view | `{"body": "<body name>", "side": "left" / "right" / "top" / "bottom"}` = that body's outermost straight edge on that side, or `{"at": [x, y]}` = the edge nearest that model position |
| Body | the part's design body names (a wrong one is refused with the list) |

Never guess the "newest" item from its key: keys are not in order. Use the id a tool returned.

## Three kinds of position (the most common mistake)

| Argument | Means | Units |
|---|---|---|
| `place_mm = [x, y]` | SHEET position from the sheet's lower-left corner | always mm |
| `at`, `rect`, edge `at`, draw_2d / place_block with `view` | MODEL position inside a view, from the LEFT / BOTTOM of the outline of the bodies shown in that view (not the part origin) | `units` ("mm" / "in") |
| `offset` (dimensions), `dx` / `dy` (move) | a distance on the sheet | `units` |

A view box from get_draft_info (`box_mm` = x0, y0, x1, y1 on the sheet) is how to work out a free sheet spot.

## Which tool

| Job | Tool | Details |
|---|---|---|
| New drawing of a saved part | `new_drawing(document=<part>, template)` | views.md |
| Standard views (top / front / right + shaded dimetric) | `add_drawing_views` | views.md |
| One more view, auxiliary view, rectangular detail | `add_drawing_view` | views.md |
| Section / round detail | `add_section_view` / `add_detail_view` | views.md |
| Sheet with chosen bodies only | `add_component_views` | views.md |
| Bodies shown in one view | `set_view_bodies` | views.md |
| Scale, shading, caption, lock, hidden edges, move to sheet, delete a view | `edit_drawing_view` | views.md |
| Overall width / height / depth | `add_drawing_dimensions` | dimensions.md |
| One dimension (distance, length, angle, radius, diameter) | `add_dimension` | dimensions.md |
| Change a dimension's text, round-off, scale, position | `edit_dimension` / `move_drawing_items` | dimensions.md |
| Note text, callout, balloon, leader | `add_annotation` | sheets-text.md |
| Center lines / marks | `add_center_lines` | sheets-text.md |
| Symbol / label block | `place_block` | sheets-text.md |
| Lines, rectangles, circles, arcs, fills | `draw_2d` | sheets-text.md |
| Add / rename / delete / activate / reorder sheets | `edit_sheets` | sheets-text.md |
| Table cells, add rows | `set_table_cells` | sheets-text.md |
| Title block values | `set_drawing_properties` | sheets-text.md |
| Move / delete items | `move_drawing_items` / `delete_drawing_items` | sheets-text.md |
| See a sheet | `capture_drawing` | above |

## Not possible yet (say so, offer the workaround)

- **Create a new table**: only existing tables (from the template) can be filled and get rows.
- **Change the wording of an existing TEXT box**: delete it and add it again (the id changes). A CALLOUT's wording:
  `edit_callout_text` (in place).
- **Change the style of an existing dimension**: delete it and add it again with `style`.
- **Dimension a detail view**: the tools' detail views draw the source's geometry and have no edges of their own
  (check with `get_draft_info(include=["edges"])`); dimension the feature in its source view instead.
- Ordinate (coordinate) dimensions, chamfer dimensions, arranging / stacking dimensions, broken-out sections,
  break lines, weld / surface finish / GD&T symbols.
- Updating out-of-date views: report them (`out_of_date_views`); the user updates them in Solid Edge.

## References (read the one the job needs)

- `references/views.md` - views, sections, details, component sheets, bodies per view.
- `references/dimensions.md` - edge picks, overall and single dimensions, editing, placement.
- `references/sheets-text.md` - sheets, tables, title block, text / callouts / balloons, blocks, 2D, moving and
  deleting items.
- `references/pitfalls.md` - known traps and what to do about them.

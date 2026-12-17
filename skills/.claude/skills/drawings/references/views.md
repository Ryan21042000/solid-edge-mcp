# Drawing views

## Create the drawing
- `new_drawing(document=<saved part>, template=<draft template>)`. Without `template` it returns the template list
  (the workspace may name a default: use it, don't ask). A part that was never saved is refused: the user saves it
  first (a drawing links to a file).
- If the part already has a drawing (open, or a .dft with the part's name beside it), nothing is created and
  `existing_drawing` names it: work in that one.
- ONLINE the new draft stays unsaved in memory ("Draft2"); OFFLINE it is saved in the scratch folder (full path).
- The linked part must stay OPEN while views are placed (its size is read; never changed).

## Standard views
- `add_drawing_views(draft, views=["top", "front", "right", "dimetric"])`: third-angle layout (front bottom-left,
  top above, right to its right, shaded dimetric top-right), scaled to fit the free area beside the title block and
  clear of tables. Every view scale = 1:WHOLE NUMBER (1:1, 1:2, 1:3, ... 1:11, 1:12; any whole number is fine),
  never a decimal like "1:7.4": if the auto scale has decimals, round it UP to the next whole number and pass it
  (`scale="1:8"` on add_drawing_views, or edit_drawing_view on the front view; folded views follow). Pictorials
  too (user 2026-12-13). A whole-number scale that is not in Solid Edge's scale list (e.g. 1:18) shows in the
  view's scale box as a decimal ("0.055556:1"); the user wants the box to READ "1:18" (user 2026-12-14). After
  add_drawing_views, set `edit_drawing_view(scale="1:N")` on the front view and ask the user to check the box;
  the dimetric's scale can't be set by the tool (refused as "takes its scale from its parent").
- `area_mm=[x0, y0, x1, y1]` limits where they go (sheet mm). `hidden_edges=true` shows dashed edges (default off).
- Refused when views are already in the way: it reports their boxes. Use another sheet or move / delete those.

## One view at a time
- `add_drawing_view(draft, kind="part", orientation="left" | "back" | "bottom" | "iso" | "trimetric" ...)`:
  default scale = the largest view's on the sheet; pictorials come shaded.
- `kind="auxiliary"`: folded from a straight edge of `view` (edge = body + side, or `at`).
- `kind="detail_rect"`: rectangular detail, `rect=[x0, y0, x1, y1]` model units in `view`; default 4x scale.
- Placement: free room found automatically (other views slide, then shrink; every move in `moved`), or
  `place_mm=[x, y]` = its centre on the sheet. `sheet=` adds it on another sheet.

## Sections and details
- `add_section_view(draft, view, cut="vertical" | "horizontal", at=<model position>)`: `at` from the left
  (vertical cut) or bottom (horizontal cut) of the bodies shown; default the middle. `flip=true` looks the other
  way. Solid Edge letters it ("SECTION A-A"). Bodies hidden in the source stay hidden in the section.
- A section on the SAME sheet stays aligned with its source: it can only slide along the alignment line. To place
  it freely, use `target_sheet=` (a new name adds a sheet with the same background).
- `add_detail_view(draft, view, at=[x, y], radius=r)`: round detail, default 4x the source scale, `scale="1:2"`
  overrides. Works on section views too. When no room can be made, nothing changes: use `target_sheet`.
- Deleting a section also deletes the details taken from it (reported).

## Component sheets and bodies per view
- `add_component_views(draft, bodies=[...], views=["top", "front"], sheet_name=...)`: a new sheet showing only
  those bodies, scaled to them. Then `add_section_view` on one of its views if needed.
- STONE PAGE (template has a STONE sheet): `add_drawing_views(sheet="STONE", views=["top", "front", "right"],
  area_mm=[30, 30, 340, 250])`, then `set_view_bodies(only=[<stone body>])` per view; dims: top width / depth +
  corner R, front thickness; title callouts ENTER SIZE / ENTER DESCRIPTION via edit_callout_text.
  add_component_views makes a NEW sheet with the Main Sheet background and fills to the border - not for the
  stone page (learned 2026-12-17).
- `set_view_bodies(draft, view, only=[...])` or `show=[...]` / `hide=[...]`: changes that one view only; the part
  and other views are untouched.

## Change a view
`edit_drawing_view(draft, view, ...)`, one purpose per call:
- `scale="1:8"` (folded views follow their parent: scale the parent).
- `shading="off" | "color" | "gray"`, `hidden_edges=true/false`.
- `caption="..."` (codes like %VS allowed), `show_caption=true/false`, `lock=true/false`.
- `to_sheet="<sheet>"`: moves it (a new name adds a sheet), placed in free room there.
- `delete=true` alone: details made from it go too.
- Moving a view to an exact spot: there is no move-view argument; delete and re-add with `place_mm`, or let the
  placement find room. (`move_drawing_items` does not move views.)

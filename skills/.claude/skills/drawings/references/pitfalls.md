# Drawing pitfalls (what goes wrong and what to do)

- **Model vs sheet positions mixed up**: `place_mm` is the sheet (mm from its lower-left corner); `at` / `rect`
  are model positions inside a view from the left / bottom of the bodies SHOWN there. Hiding bodies in a view
  changes where "left / bottom" is.
- **Edge sides are as seen in the view**: "top" in the right view is the part's top, in the top view it is the
  back. Check `get_draft_info(include=["edges"])` and the edges a dimension reports.
- **Views moved without asking**: adding a view, section or detail can slide or shrink other views to make room.
  Read `moved` and tell the user what moved; if they don't want that, use `target_sheet` / another sheet.
- **Folded views follow their parent**: scale the front (parent), not the top / right.
- **Section on the same sheet is aligned** to its source: it can't be placed anywhere. Use another sheet for a free
  spot.
- **Detail views have no edges**: dimension in the source view.
- **Deleting a section deletes its details**; deleting a view or sheet changes other ids: re-read before the next
  call.
- **Item keys are not in order**: never take the highest key as the newest item; use the returned id.
- **Dimensions move only across their line** (move_drawing_items reports the rest as not applied); a dimension's
  style can't change after creation.
- **Overriding a wrong value hides a wrong pick**: fix the edge, not the text.
- **Hidden edges**: tool-made views have them off; the template's own setting does not reach them. Use
  `hidden_edges=true` when the user wants dashed lines.
- **Out-of-date views** (`out_of_date_views`, after the part changed): the tools never update them; tell the user.
- **Unknown names** (styles, blocks, properties, bodies, sheets) are refused with the valid list: pick from it.
- **Drawing not writable** (a saved drawing, not checked out, or no allow_editing yet): the refusal names why.
  Online, the user's request is the permission for allow_editing; a read-only (checked-in) drawing must be checked
  out by the user.
- **Never save**: the user saves into Teamcenter (online) or wherever they want.

# Dimensions on drawing views

## Picking edges
- First `get_draft_info(draft, include=["edges"])`: per view, per body, the edge count and the sides a pick can
  use. A view with no edges (detail views) can't be dimensioned.
- `{"body": "SIDE L", "side": "left"}` = that body's outermost straight edge on that side of the VIEW (left / right
  / top / bottom as seen on the sheet, not model X / Y / Z).
- `{"at": [x, y]}` = the edge nearest that model position, from the left / bottom of the bodies shown in the view.
  Use it for inner edges (a shelf, a rail, a hole edge).
- The result lists the edges actually used: check them against what you meant.

## Overall sizes
- `add_drawing_dimensions(draft, style, text_scale, round_off, offset_mm=10)`: width above and height right of the
  front view, depth above the right view (else right of the top view). Values already on the sheet are skipped.

## One dimension
`add_dimension(draft, view, kind, edges, ...)`:
- `kind="distance"`, 2 edges: the gap between them. `vertical=true / false` forces the direction when the edges
  allow both.
- `kind="length"`, 1 straight edge. `kind="angle"`, 2 edges (reports the inner angle). `kind="radius"` /
  `"diameter"`, 1 arc or circle (use `at` on the arc).
- `style` (a dimension style of the draft), `text_scale`, `round_off` ("1/64", "1/16", "0.01"): set on this
  dimension only; the draft's styles and its active style are left as they were.
- `prefix` / `suffix` / `override` text, e.g. prefix "(2X) ", override "TYP.".
- `offset` (units): puts the dimension line that far OUTSIDE the view, > 0 right / above, < 0 left / below.
  Without it a new dimension sits inside the view.
- Returns `id` + `fingerprint` (keep them for edits), the value in `units`.
- Dimensions on model views are driven: they show the model, they never change it.

## Check the value
- Compare the returned value with the size you expected. A wrong value means a wrong edge: delete the dimension
  and pick again (another side, or `at`), don't override the text to hide it.

## Edit / move / delete
- `edit_dimension(draft, item, fingerprint, prefix=..., suffix=..., override=..., text_scale=..., round_off=...,
  offset=...)`: "" clears a text. `offset` moves the line that far outside the nearest view, on its side.
- A different style can't be set on an existing dimension: delete and add again with `style`.
- `move_drawing_items(draft, items=[...], dx, dy)`: dimensions only move ACROSS their line (a horizontal
  dimension moves up / down); the part along the line is reported as not applied.
- `delete_drawing_items(draft, items=[...])`: all ids checked first; if one is missing nothing is deleted.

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
- **Company layout (user 2026-12-13): horizontal overall dims ABOVE the view, vertical overall dims on the LEFT
  of the view - never on the right.** FRONT: width above, height left. TOP: width above, depth left. RIGHT: depth
  above. add_drawing_dimensions puts the height on the right: delete it and add it again with `add_dimension`
  (`kind="distance"`, edges = [{"body": <top body>, "side": "top"}, {"body": <base / leg body>, "side":
  "bottom"}], `vertical=true`, `offset` < 0 = left); add the top view's width (offset > 0) and depth (vertical,
  offset < 0) the same way. Then fix arrows / centered text ("Dimension look").
- Overall height = top of the top to the FLOOR: WITH the levelers / glides when the unit has them (edge =
  the leveler body's bottom), else the base / leg bottom (user 2026-12-17, replaces the 12/16 rule). Base / leg
  part dims stay to the base bottom.
- ROUND top: `add_dimension(kind="diameter", edges=[{"at": <a point on the circle>}])` in the TOP view (shows
  "Ø 48" on a leader); the top view gets no width / depth then (user 2026-12-16).

- OVAL (ellipse) top: the top view has no pickable edges yet (reported); keep the overall width / depth on the
  front and right views and say so (learned 2026-12-17).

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

## Dimension look (user 2026-12-13)
Options on `add_dimension`, `edit_dimension` and `add_drawing_dimensions` (this dimension only):
`arrows` "inside" / "outside", `text_position` "center" / "start" / "end", `extension_align` true,
`extension_gap` (text heights, Solid Edge default 0.5). The result's `look` says what the dimension has now.
- Every dimension: `text_position="center"`, `arrows="inside"` (like a normal width dimension). Pass them on
  EVERY add (vertical dims come with the text at the end otherwise, user 2026-12-17); check in `capture_drawing`.
- SHORT dimension with no room between the arrows (a 3" top thickness stacked on the 27 base):
  `arrows="outside"`, `text_position` = the end AWAY from its neighbor dimension ("end" = past the top / right
  end, "start" = the other end). Never let a value touch or crowd another dimension (user 2026-12-17).
- EXTENSION (projection) lines short and clear of the model (user 2026-12-17): never let one run across the view
  to a far edge (e.g. the height's floor line from a base deep inside the view): `extension_align=true`. If both
  picked points sit far inside (top view of a big-radius top), also raise `extension_gap` (~9.5 = ~23 mm at
  1:13) until the lines stop a few mm before the outline. Check the capture.
- Never script Solid Edge yourself for a look the tools can't give: `report_issue` and tell the user.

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

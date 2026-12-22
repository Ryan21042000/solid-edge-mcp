# Reading a casegood drawing (generic - learned on real pieces)

Open this when the user attaches a drawing / PDF.

## 1. Reading the drawing

- COMPONENTS table = the model sizes (case W x D x H, top W x D x thickness); the elevations' overall height
  includes the top. Case depth usually INCLUDES the doors / drawer fronts.
- Top vs case: the top's overhang = (top - case) / 2 per side unless a detail says otherwise; a top flush at the
  back of a wall unit is common (top depth - case depth = front overhang only).
- Spec sheet text vs the drawing's callouts (e.g. "side walls: quartz" vs "MEDIUM OAK WOOD" on the side): the
  DRAWING callout wins; flag the conflict in the report, never take the spec text silently (user 2026-12-22).
- Member thickness: from the "doors removed" view chain (n openings + (n+1) members = case width) and the small
  dims at the case corners. If the chain is off by a fraction (e.g. 1/32), keep the overall size and say so.
- EXPOSED members: in the front elevation, a strip of side / divider visible between doors = that member comes
  to the front face (flush) and the doors are INSET between them; a member hidden behind a door pair = it stops at
  the door back (door stop). Dividers that run down to the case bottom split the bottom panel (look at where each
  divider ends in the doors-removed view).
- Mitered corners show as 45 deg lines at the case's top corners in the elevations / doors-removed view.
- Section through the case: front member line = door thickness; back = back panel (often inset 3/4) + wall /
  hanging rails behind it; bottom and plinth heights; interior clear depth / height check the chain.
- Detail views give the top build-up (stone slab + mitered apron, subtop layers, gaps) and door edge profiles.
  ZOOM (crop) EVERY edge / section detail BEFORE building and take member thicknesses from it (metal leg plates,
  frames, glass, bevels); a plan "4'-1" / 4'-0"" pair is often outer edge / inside the bevel. Never guess a plate
  thickness from a small plan (user 2026-12-18: legs were 1-1/2", built at 1/2").
- Outlines of lines + arcs (curved leg edges, R6 feet): sketch_profile(exact=true) with corners + radius = true
  lines and tangent arcs, no facets. Never a point polygon (faceted, user 2026-12-18) nor smooth=true + split_at
  (overshoots the points).
- Concentric square door faces = applied TAMBOUR strips (user 2026-11-29: semi-circle tambours, not grooves): the
  detail shows the strip profile (e.g. 1" wide half-round) on a flat-backed door panel. Scale the inner panel from
  its two dims, count the rings to the door edge (whole strip widths, e.g. 9 x 1"), mitered at the corners; a pair
  shares one pattern split at the centre gap; the inner panel is the bare (recessed) door face. Door panel thickness
  = drawn door depth - strip projection, so the tambour front lands on the drawn door face.
- Dashed diagonal lines on doors = swing / hinge side indication, not geometry. "PUSH TO OPEN" = no handles.
- FRAMED (5-piece look) doors: an inner rectangle on the door with stile / rail dims (e.g. 2" frame) + a top-rail
  detail = recessed centre panel. Model as ONE slab per door: front recess (detail, e.g. 1/4 deep) inside the frame,
  back recess where the detail shows the panel thinner than the frame (e.g. 1/4 panel); beads not modeled.
- Undimensioned gaps: when the door / opening chain leaves a remainder (e.g. 90 - (3/4 + 20-3/32 + 48 + 20-3/32 +
  3/4) = 5/16 -> 5/32 per side), that remainder IS the reveal; keep the dimensioned sizes and say so.
- Unequal end overhangs in one plan chain (e.g. 7-1/4 + 42 + 10-1/4) while the other views show the base centered:
  keep the base span, center it (no asymmetric base) (user 2026-12-17).
- An R dimension at a base / pedestal corner in an ELEVATION = a rounded corner CUT to that shape through the
  member, not an edge round (user 2026-12-17).
- Round shapes = TRUE arcs / circles (sketch_shape ellipse, sketch_rectangle corner_radius), never a polygon of
  many short lines (facets = risky geometry); many points only when no true-arc way exists. Corner-arc cut
  = the user's shape: ONE sketch on the end face plane, 2 straight lines along the corner edges + 1 true arc
  R tangent to the member faces, extrude cut. The server has no line + arc sketch yet (reported): use a
  square tool body at the corner, cut it with the R circle (sketch_shape), `subtract` the tool from the
  member; mirror for the pair (user 2026-12-17).
- FREE-FORM / organic outlines (pebble, kidney, stone tops, curved panels; no corner + radius chain): never guess
  corners + radii off the picture. `trace_outline(source, page)` shows the page with a grid -> `trace_outline(...,
  region, width / height = the drawn overall dimensions)` -> check the overlay -> `sketch_from_points(points,
  smooth=true, units)`. Rotated view: `axis` = two points on the width dimension line. A top partly under another
  with its end drawn dashed: `hidden={behind, through}` (2026-12-17).
- C / U-shaped bases (plan view): concentric corner rounds, outer R = inner R + wall. Build box -> pocket cut ->
  INNER round -> OUTER round (outer first breaks into the pocket and the inner round fails). Outer R near 2/3 of
  the arm length matches the spec look (9" arm: R6 / R4-1/2) (user 2026-12-17).
- Doors that are flush with the exposed end sides but LAP OVER an interior divider (open centre section): the
  door's inner edge is flush with the opening face of the divider; the divider front stops at the door back.


# Casegood design rules (generic - learned on real pieces, no piece stored)

## 1. Reading the drawing

- COMPONENTS table = the model sizes (case W x D x H, top W x D x thickness); the elevations' overall height
  includes the top. Case depth usually INCLUDES the doors / drawer fronts.
- Top vs case: the top's overhang = (top - case) / 2 per side unless a detail says otherwise; a top flush at the
  back of a wall unit is common (top depth - case depth = front overhang only).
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
- Concentric square door faces = applied TAMBOUR strips (user 2026-11-29: semi-circle tambours, not grooves): the
  detail shows the strip profile (e.g. 1" wide half-round) on a flat-backed door panel. Scale the inner panel from
  its two dims, count the rings to the door edge (whole strip widths, e.g. 9 x 1"), mitered at the corners; a pair
  shares one pattern split at the centre gap; the inner panel is the bare (recessed) door face. Door panel thickness
  = drawn door depth - strip projection, so the tambour front lands on the drawn door face.
- Dashed diagonal lines on doors = swing / hinge side indication, not geometry. "PUSH TO OPEN" = no handles.

## 2. Construction patterns

- Fronts (doors / drawers) 1/8" (named reveal) from case edges and other fronts ONLY where a moving front is next
  to something it could hit; a front covering a panel edge with nothing beyond runs FLUSH (e.g. door bottom over
  a recessed plinth, door under a case top that overhangs it gets 1/8 above).
- Inset door pairs between exposed members: door width = (opening span - 3 x reveal) / 2, meeting over the
  intermediate (hidden) divider.
- Drawers: front + simple box (2 sides, front, back, bottom).
- Built-up STONE TOP (e.g. 2" edge from a 3/4 slab): one body = full block minus an underside POCKET leaving the
  3/4 aprons on all four sides; SUBTOP (plywood layers, e.g. 2 x 5/8) fills the pocket with a 1/4 gap to the
  aprons and sits on the case top.
- Case top + sides mitered (1" members): add_panels boxes overlapping at the corner, then cut each with a front-
  plane triangle through all: side loses (outer top, inner top, inner bottom-of-top), top loses (outer top, outer
  bottom, inner bottom).
- Recessed PLINTH: 4-sided box (front, back, 2 sides, 3/4) set back from the case front and sides (e.g. 2"); the
  case bottom sits on it; levelers inside (not modeled).
- Wall-hung units: back panel inset 3/4; TOP (and bottom) BACK RAIL 3/4 x 3 behind it between the sides.
- DOORS: build them equal (EQ) - same width for every door in a run; prioritise equal doors over member spacing.
- PUSH-TO-OPEN latches need space behind the door: back the hidden members (dividers behind doors, bottom
  panels) off the door back by 3/16-1/4" (default 1/4, named parameter). Exposed members stay flush.
- BACK PANEL covers EVERYTHING inside: dividers and bottoms stop at the back panel's front face; one back panel
  spans between the sides (bottom of the case to the top) so no divider edge shows from the back.
- LONG units (roughly > 48-60"): add CENTER PLINTH supports (3/4, front to back inside the plinth box) under the
  full-height dividers / load points.
- FRONT and BACK BRACES (construction suggestion, user 2026-11-29): 2" x 3/4 panels lying FLAT under the case top
  (front one just behind the doors / latch gap, back one just in front of the back panel); they stiffen the unit
  against racking. NOT full length (cost + warping): one short brace PER SECTION, fitted between the adjacent
  side / divider faces, so dividers run solid to the top (no notches). Name them FRONT BRACE n / BACK BRACE n.
- Hollow wood frame wall 3/4" (1" or 1/2" per project); metal tube walls 1/16, 1/8, 3/16, 1/4, 1/2". Propose a
  standard wall when the drawing gives none (the server accepts any wall and no longer flags non-standard ones).
  Server tool: `add_hollow_profile` - kind "boards" = hollow wood frame (4 board bodies), kind "tube" = metal
  tube (one body, optional corner radius).

## 3. Verification

1. Every cut: volume change = hand value (triangle prism, pocket).
2. check_design: envelope = components table overall; reveals of every door to side / door / divider / top.
3. Front capture vs the elevation: exposed strips, gaps, miters, plinth set-back; iso for the top overhang.

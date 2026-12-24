# Casegood construction (generic - learned on real pieces, no piece stored)

Open this when the user didn't give a construction detail (doors, drawers, backs, plinths, tops, braces,
wall hanging, tables) or when building hidden construction / decorative fronts.

## Hidden construction and decorative fronts (from SKILL.md DESIGNING step 3)

3. Construction the drawing doesn't show but the shop needs (construction patterns below): latch gaps, one covering back
   panel, center plinths on long units, sectional front / back braces. Build them as defaults and list them in the report.
   Decorative fronts: ask/read whether the pattern is CUT into the front (grooves) or APPLIED (tambours, mouldings
   = separate bodies on a thinner door panel, overall front kept). Detail ONE front, then mirror_body for its pair
   and pattern_body for the rest. Front face sketches: front plane offset +|y of face| mm, cut direction "reverse"
   (other combos raise 0x80004003 = cut missed the body).
   Semi-circle TAMBOUR rings (mitered U around a panel): sweep a full CIRCLE (sketch_circle on the right plane at the
   path start; sweep sections must be lines/arcs/circles, not splines) along an open U polyline (bend 0 = mitered
   corners) centred on the door face, all rings into one "DOOR n TAMBOUR" body, then ONE cut removes the back halves.
   Adjacent rings that only TOUCH fail silently (volume 0) - make R 1% bigger (0.51 for 1" strips) so they overlap.
   Sketch each section right before its sweep (earlier profiles go stale after a sweep).
   Avoid cuts that span several bodies when a body may still change: undoing such a cut means filling back with
   extrude-add per body (sketch on the body's face plane, distance = thickness). (delete_body handles them since
   server 0.17.0: the shared cut stays for the other bodies.)
   (2026-12-07) A groove cut shared by several bodies also makes pattern_body REFUSE them - copy those with
   move_faces(whole_body, copy_name=..., direction, distance) instead (works, check ok).
   MOVING pattern_body COPIES DRAGS THE SOURCE: edit_body move on "X 2" / "X 3" also moved "X 1" (check MISMATCH,
   other_bodies_changed = [X 1]). Moving the whole piece: move the SOURCE only, or re-check and reset the source
   with edit_body new_min/new_max afterwards. Run such moves one at a time, not in parallel. Give edit_body
   targets with 5 decimals (4-decimal rounding left a 5/32 panel 0.00005" thin).
   UNITE bodies (e.g. "unite the drawer box"): `union(document, bodies=[...], new_name=..., units="in")` - one
   call, first body keeps / gets the name; needs check "ok", empty bodies_not_merged / other_bodies_changed
   (2026-12-07: 4 DRAWER BOX bodies -> DRAWER BOX, 17 x 16 x 5-1/16, 1 piece, 1 s). Can't be split again.
   If the user may want one body later (drawer box!), build it as ONE body from the start (pieces extrude-added
   into one body) and cut grooves per body, not across bodies.

## 2. Construction patterns

- Fronts: doors 1/8" (named reveal; KH standard, user 2026-12-07); drawers per Drawers 101 - 3/32" to side /
  divider panels, 1/8" top / bottom / between (user 2026-12-13, see SKILL.md Company standards, DRAWERS) - from
  case edges and other fronts ONLY where a moving front is next
  to something it could hit; a front covering a panel edge with nothing beyond runs FLUSH (e.g. door bottom over
  a recessed plinth, door under a case top that overhangs it gets 1/8 above).
- Inset door pairs between exposed members: door width = (opening span - 3 x reveal) / 2, meeting over the
  intermediate (hidden) divider.
- Drawers: front + simple box (2 sides, front, back, bottom).
- FAUX PANEL (fixed false front, user 2026-12-04): flush with the frame face; attached with 3/4 x 3/4 WOOD
  CLEATS on its back - FAUX CLEAT END (one body, 2 pieces) against each end panel, full faux-panel height, and
  FAUX CLEAT TOP under the top between them. No horizontal panel behind it (the user removed it).
- BUILT-UP PARTS SHOW NO SEAM LINES (user rule 2026-11-30): the customer doesn't want to see the joint between
  build-up panels (e.g. a 3/4 top + 3/4 edge band = 1-1/2 look). Model them as ONE piece at the full thickness,
  hollowed inside (thin_wall with the hidden face open, or an underside pocket), OR with MITERED edges where the
  members must stay separate. Never stacked boxes with visible seams.
  Free-form (spline) outline: thin_wall refuses open faces and offset_faces refuses spline faces - extrude the
  outline from Z = -wall up to the full top, thin_wall closed shell, then extrude-cut a big rectangle on the top
  plane "reverse" by the wall: open bottom, even walls. Split a multi-piece top AFTER hollowing (2026-12-17). Hidden structure inside the hollow (cleats,
  subtops) stays separate bodies. Ask only when it's unclear which way the shop builds it.
- Built-up STONE TOP (e.g. 2" edge from a 3/4 slab): one body = full block minus an underside POCKET leaving the
  3/4 aprons on all four sides; SUBTOP (plywood layers, e.g. 2 x 5/8) fills the pocket with a 1/4 gap to the
  aprons and sits on the case top. Variant "STONE SPACER" (callout in the sections): one spacer body at the pocket
  height (e.g. 1-1/4 under a 3/4 slab), same 1/4 gap to the aprons, on the case top; a pocket open at a wall-side
  back (aprons on 3 sides only = dashed lines on 3 sides in the plan) runs out through the back.
- STONE INSET IN THE WOOD TOP (user 2026-12-07: "stone sits 1/2" proud of wood frame, recessed 1/4" each side"):
  pocket the case top (and the mitered sides' corners) to stone size x (stone thickness - proud), stone drops in,
  wood lip 1/4 around it. Keep the stone (first body) on Z = 0: raise the case instead of lowering the stone.
  **2CM QUARTZ / STONE = STANDARD 3/4" THICK (KH standard, user 2026-12-07) - never 0.7874".** Other stone
  thicknesses: no KH standard known yet. 3/4" stone, 1/2" proud -> pocket 1/4" deep.
- Case top + sides mitered (1" members): add_panels boxes overlapping at the corner, then cut each with a front-
  plane triangle through all: side loses (outer top, inner top, inner bottom-of-top), top loses (outer top, outer
  bottom, inner bottom).
- Recessed PLINTH: 4-sided box (front, back, 2 sides, 3/4) set back from the case front and sides (e.g. 2"); the
  case bottom sits on it; levelers inside (not modeled).
  MITERED PLINTH ("miter the base", 2026-12-04): replace_face each side piece's ends out to the front / back
  board's outer face (at=[x, y, z] per face, multi-piece body fine), then one 45 deg triangle per board per corner
  on the TOP plane (z = 0, above the plinth), extrude cut direction "reverse" through_all, cut_bodies = that board.
  Oversize the triangles past the corner (along the miter line); each removes t x t / 2 x plinth height.
  LEVELER BLOCKS (user 2026-12-04, design traced 2026-12-24): the user pastes THEIR standard leveler block - use
  it, don't build one. THE DESIGN (one body): wood block 1-1/2 x 1-1/2 (library height 2-7/16) + leveler foot
  1/2" below it, centered (7/8" dia washer, hex 23/32" across flats, round pad 1-1/8" dia with a full-round rim). Library body
  = 2-15/16" overall (3/4 of it below the block's own origin); fits a 3" base with the block 1/16" short.
  Block height in place = floor to case-bottom underside - 1/2. PLACES: every inside corner of the plinth +
  front and back beside each PLINTH SUPPORT (long units: 8 for 3 sections), all ONE body (union).
  It arrives as a CONSTRUCTION body ("Solid Body_1"): toggle_construction(to="design") + rename_body to
  LEVELER BLOCK yourself. Move = `move_faces whole_body` one axis per step (edit_body on it was refused and
  the rollback deleted it, 2026-12-24); top short of the case bottom = a pad (add_panels) + union. Copies =
  move_faces copy_name, then union; check volume = n x one. Blocks + leveler carry the overall height; the
  plinth (and metal band) stays 1/4 off the floor. Color "Black (dull)".
  NO PASTED BLOCK = build it (exact sizes read from the library block's faces 2026-12-24; the copy matched face by
  face, volume 95505 mm3). Top-plane sketches, z from the floor, each its own add_body + extrude "normal", overlapping
  a little so the union fuses: BLOCK 1-1/2 x 1-1/2, z 0.5 to 2.9375; WASHER dia 0.875, z 0.43125 to 0.6; HEX
  0.71875 across flats (corner to corner 0.82994, corners on the X axis), z 0.1 to 0.45; PAD dia 1.1245, z 0 to 0.238,
  then add_round 0.119 on both circle edges. Union all into the block.
- Wall-hung units: back panel inset 3/4; TOP (and bottom) BACK RAIL 3/4 x 3 behind it between the sides.
  Floor units (nightstand, user 2026-12-04): "add back rail" = ONE top BACK RAIL 3/4 x 2" H behind the inset back,
  under the top, flush with the case back.
- WARDROBE / CLOSET words (user 2026-12-02): "divider panel" = VERTICAL divider (full height, behind the door
  joint, 1/8 off the door back), one clothes rod per section; "full width base" = plinth flush with the case
  sides (front set-back only).
- DOORS: build them equal (EQ) - same width for every door in a run; prioritise equal doors over member spacing.
- PUSH-TO-OPEN latches need space behind the door: back the hidden members (dividers behind doors, bottom
  panels) off the door back by 3/16-1/4" (default 1/4, named parameter). Exposed members stay flush.
- BACK PANEL THICKNESS = 1/2", 5/8" or 3/4" (KH standard, user 2026-12-07: "1/4 is too thin") - default 1/2";
  never 1/4".
- BACK PANEL covers EVERYTHING inside: dividers and bottoms stop at the back panel's front face; one back panel
  spans between the sides (bottom of the case to the top) so no divider edge shows from the back.
- SUBTOP: 3/4" unless the spec gives another thickness; one per section, under the top between the sides /
  dividers (user 2026-12-24).
- LONG units (roughly > 48-60"): add CENTER PLINTH supports (3/4, front to back inside the plinth box) under the
  full-height dividers / load points.
- FRONT and BACK BRACES (construction suggestion, user 2026-11-29): 2" x 3/4 panels lying FLAT under the case top
  (front one just behind the doors / latch gap, back one just in front of the back panel); they stiffen the unit
  against racking. NOT full length (cost + warping): one short brace PER SECTION, fitted between the adjacent
  side / divider faces, so dividers run solid to the top (no notches). Name them FRONT BRACE n / BACK BRACE n.
- METAL-WRAPPED legs / parts = 1/16" metal wrap over a WOOD CORE: model only the core, 1/16" smaller on every face
  (top, bottom, sides, ends, radii -1/16); the user makes the wrap. A leveler wood block below the core stays
  separate (user 2026-12-18).
- Hollow wood frame wall 3/4" (1" or 1/2" per project); metal tube walls 1/16, 1/8, 3/16, 1/4, 1/2". Propose a
  standard wall when the drawing gives none (the server accepts any wall and no longer flags non-standard ones).
  Server tool: `add_hollow_profile` - kind "boards" = hollow wood frame (4 board bodies), kind "tube" = metal
  tube (one body, optional corner radius).
- Fix a SIZE without changing the SHAPE (user 2026-11-30, A07HXX: "first time you created it was correct, then you
  redesigned it"). The X-base from its elevation outline (`profile_body`, arms sloping down to rounded tips) was
  right; swapping it for boxes + rounds to hit 30" exactly was wrong. The overshoot (bars 30.05 long, 0.12 below the
  floor) was a server spline-spacing bug, fixed in the server (now within 0.001"); r = 0 corners still bulge
  ~0.01", so give corners that set an overall size a small radius (0.15") and re-check the body box - keep the
  method. Pedestal table = TOP panel (R1/8 corners + edges),
  MOUNTING PLATE panel, POST add_rod + revolved collar flare into the same body, X bars from the elevation outline
  crossing at the centre + hub (the crossing overlap is intended).
- TRESTLE / LEG TABLE with a hollowed top (learned from the user's own model, 2026-11-30): CONNECTION PANEL = 3/4
  pads inside the top's hollow over each leg pair (one body for all pads); APRON = a full frame (long rails + end
  rails across the leg tops), the frame rails run UP INTO the hollow instead of stopping at the top's underside -
  no filler blocks where the drawing shows an apron; legs on levelers stop above the floor by the leveler height
  (keep the space; levelers are hardware, NOT modeled - the user's model showed them for reference only).
- DECORATIVE details the views show are modeled, e.g. a half-round PROTRUSION on the leg tops = faux wood log end
  (decorative pattern). Ask what an unexplained detail is before writing a rule about it.
- ROUND PEDESTAL TABLES (cone base, 2026-12-01): every part = ONE `revolve` of its half-section from SECTION A-A
  (front plane, axis [[0,0],[0,1]], units "in"): stone top (bevel / chamfer edge as a polygon corner), conical
  skirt under the top (top dia -> bottom flat dia over its height), conical shell (wall 3/4 measured square to the
  slope: horizontal offset = 3/4 / sin(angle)), inset top / bottom plates touching the shell's inner face, a metal
  band = thin ring flush with the shell (shell recessed by the band thickness in that zone). "Metal" over a 3/4
  shell (Chemetal etc.) = laminate: keep the 3/4 shell. Eased edges on revolved discs: add_round on the circle
  edges (whole-body bbox selector) works. Levelers 3/8-1/2 below the base = keep the space.
- HOLLOW PANEL LEGS / closed boxes (3/4 walls all round): sleeve = add_panels box + top-plane rectangle cut through
  all (direction "reverse" from Z = 0); top and bottom = separate inset panels between the walls; identical legs in
  ONE body (second leg = sketch_rectangle at its bottom z + extrude add, then its own hollow cut).
- TAMBOUR rings exact to the drawing: centre the circle 0.01" IN FRONT of the door face (front lands on the drawn
  door face) with R = 0.51, and space the ring centrelines so the outer ring's edge sits on the door edge and the
  last ring's inner edge on the drawn inner panel (1" strips, 9 rings: d = 0.51 + i x 0.9975) - rings still overlap.


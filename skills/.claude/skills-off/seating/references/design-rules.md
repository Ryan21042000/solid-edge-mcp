# Seating design rules (generic - how to build ANY seating design idea)

No piece is stored here on purpose (user rule 2026-11-28: "we shouldn't keep any specific sofa/seating model
design; what we should learn is how to build any design idea"). Every rule below was learned on real pieces and
generalised. Add new rules the same way: the lesson, not the piece.

## 1. Reading a drawing (do all of it before the design sheet)

- Overall W x D x H from the TITLE BLOCK size line - PDF dimension text comes out in random order.
- Read EVERY small dimension: an odd value (e.g. a bottom depth shorter than the overall depth) usually means a
  LEANING face; thickness dims on backs / frames give member sizes; SH is measured to the cushion CROWN.
- Hidden lines in the front / plan views are real members (cross rails, deck supports): place them where they show.
- A side view's INNER rounded outline inside the upholstery outline = the end frame / side panel; where two rounded
  outlines meet, they are SEPARATE pieces (seat cushion, back cushion, frame). Decide the parts the way the shop
  builds them and put the split on the design sheet.
- Trace every visible curve: write each profile as SHARP CORNERS + RADIUS and OVERLAY it on the rendered view
  (scale from two dimensions) before building. Small curves (waterfall fronts, junctions): zoom the drawing 6x with
  a 10 px grid and read points - a 2x overlay hides 0.5" errors.
- CALIBRATE the scale from the dimension EXTENSION LINES (scan the page image for the long thin lines), one scale
  for both axes, and the floor from a labelled HEIGHT line - drawn casters / glides can be off (a desk chair's
  casters were drawn 0.66" short: the floor line gave a 2% wrong vertical scale and every traced height was off).
- A shell chair with a stitched seat panel and wings is often ONE upholstered piece (molded plywood under foam):
  the stitching is a seam on one body, not a part split - ask when the drawing doesn't say.
- A designer STEP (learning only): `step_dna.py <file>=H` for the bodies; numbers about crowned / rolled surfaces
  come from SECTIONS (step_slice / compare_step), never from vertex boxes (they understate crowns by ~1.5").
- A designer STEP also shows HOW it was surfaced: its FACE / EDGE layout is the designer's curve network (patch
  boundaries = the curves they drew; joins measured as tangent vs crease tell seams from smooth splits). Plot it in
  3 views before planning a surface build (scratchpad method: patch_layout.py + patch_plot.py over step_slice.Face).

## 2. Typical proportions (defaults for what a drawing leaves out - state them on the design sheet)

Inches. Ranges, not a piece.
- Seat height (to the crown): dining 18, lounge 17-18.5, sofa 19, desk 17.75-20.75 (gas lift), counter stool 24
  (36" counter), bar stool 30 (42" bar).
- Seat depth: dining / stool / desk 18, lounge 18-21.5, sofa 22.5.
- Back angle to the seat: dining / stool ~100 deg, lounge ~105, sofa 95-110; loose back cushions lean 20-26 deg off
  vertical. Overall height: lounge ~28-32, sofa 33-35.
- Arms (sofa): 4-4.5 wide, top = SH + 5-7. Inside width = W - 2 x arm.
- Loose cushions: sofa seat 4-6.5 thick, crown 1-1.2; back 6-9 thick, crown 1.5; width = inside width / count;
  seat cushions ~0.3-1" proud of the frame front. Deck = SH - seat cushion thickness (+ ~0.4 compression).
- Tight cushions: crown ~5 % of the thickness across the width, soft edges ~1".
- Upholstered case: 1" shell (7/8" plywood + padding); a sleeper needs an open bottom the full mechanism width.
- Legs: sofa square 3.5-4, 2-3.2 high, inset ~0.5-0.7 at the sides, ~1-1.5 at the front; lounge wood legs ~1.5 sq;
  stool legs ~1 sq + footrest ring at ~6. Glides 1/4-0.3 count in the overall height (shorten the legs).
- Metal: tube bases 1" (16 ga), stretchers dia 0.75, round bars dia 2; walls 1/16, 1/8, 3/16, 1/4, 1/2.

## 3. Construction patterns (how parts meet)

- Tight seat + back between END FRAMES: the cushions fill the space between the frames (sides TOUCH the frames);
  only their visible edges are rounded (~1"); the flat part of a cushion's side stays BELOW the frame's top edge
  (a flat strip above it reads as a trench).
- Seat / back junction: the back cushion does not sit on the seat; each cushion ROUNDS DOWN INTO THE CORNER crease.
  The back cushion comes down to the frame bottom behind the seat (no overhang, no hollow under it).
- Waterfall front: ONE convex curve (frontmost at mid-height, leaning back ~10 deg into an R ~2.5 top roll), never a
  vertical line + corner arc; frame fronts beside it lean back the same way.
- Upholstery looks SOFT: no flat visible faces, no knife edges, convex corner radii >= 1.5 x any edge round.
- Sofa case: side outline (deck, knee, inside-back lean, back top, leaning back face) extruded; 1" shell = closed
  cavity cut + separate bottom opening (sleeper); arms close the sides when the opening is the full inside width.
- Purchased hardware (sleeper mechanisms, gas lifts, casters) is not modeled; keep the space it needs.
- TAILORED one-piece shell (molded plywood + foam, stitched; numbers from a designer shell): the look comes from
  PANELS meeting at SEAMS, not one blended surface (one smooth skin = "bucket"). Seat panel crowned ~1" front to
  back (peak ~1/3 depth), rolls 0.3-0.8" into the side seams and ~1" down into the rear crease; side seams 2-2.5"
  inside the max width, moving inward toward the back. Wing bolster rises STEEP (~55 deg) from the seam, convex to
  a crest ~0.6" inside the max width; crest ~0.4" above the panel at the front growing to ~2.5" at the back, then
  turns up the back as its rim. Back face wraps ~1-1.5" in plan (more, ~2.4", low down where it meets the wings);
  the wing / back seam is the stitch arc; rims and top rounded ~0.5-0.7".
- How a designer SURFACES such a shell (SolidWorks STEP, read as a patch layout): mirrored halves; INSIDE = 4 big
  patches per half (seat panel, seat wing, back centre panel, back wing), OUTSIDE = 3 (back outer, underside, outer
  side), all near-tangent to each other; joins: seat / wing and seat / back = deep V creases (normals 115-160 deg apart
  = the panel rolls INTO the seam), back centre / back wing = a straight front-view split line (x = const, 2-10 deg),
  seat wing / back wing = tangent with stitch dimples. EDGE = a narrow ~4 mm rim band at ~90 deg to both skins where
  the inside and outside skins meet (thin lens edge), not a big round. The seat panel boundary (side seams + rear
  crease) is almost FLAT (one height) - a pillow dome inside a planar U.

## 4. Method choice (element -> tool / method)

Industry workflow for seating shells (user, SolidWorks): sketch the shape in the 3 primary views (top, front,
side) -> 3D sketches as guides -> SURFACES from these sketches -> refine + stitch (knit) -> solid. Plan free-form
pieces the same way in Solid Edge (3-view silhouettes, keypoint-curve guides, BlueSurf / bounded surfaces, then
booleans / stitch to a solid) rather than carving with many lofts.

| Element | Method | Status |
|---|---|---|
| Body defined by a side view (end frames, track arms, tailored panels, sofa case outline) | `profile_body` tool: traced corners [a, b, r] -> extrude -> side-face rounds -> mirror | proven |
| Tight seat / back cushion | `cushion_stations.py` -> `profile_loft` tool (server stays generic; the recipe lives here): traced side profile, crown, smooth 1" end closure toward a hidden face (k_min ~0.55) | proven, user-accepted |
| Loose box cushion / pillow (rectangular, soft) | server tool `soft_block` (support loops, dome, bulge, taper, pitched / tilted frame; rows via `subd_kit.py cushions`) or the cushion recipe (`cushion_stations.py` -> `profile_loft`) | proven |
| Free-form shell / tub matching a reference (STEP) | loft playbook (SKILL.md): shaped sections + `loft_sections.py` | proven, user-accepted |
| One-piece shell (seat + back + wings) from a DRAWING | `sections_kit.three_view_sections`: side silhouette (corners) clipped per station by the front-view and plan silhouettes (`smooth_closed` traced points), `cut(x)` for seat crown / wing BOLSTER cross-section at every depth / back dish / leaning rear U -> side-to-side loft (`loft_sections.py`), anchored points, smoothed corners, pillow tips | proven (3-view overlay + designer front sections); user: wings must be round bolsters, not flat ramps |
| Free-form shell without a reference | subdivision tub (`subd_kit.py tub --out` -> build_steps; or the subd_* tools directly) from plan / side outlines | built, arm-front fold open |
| Flared / rolled arm (front-view curve) | `sofa_kit.arm_profile` + front-view `profile_body`/extrude, end rounds, mirror | proven |
| Whole sofa from numbers | `sofa_kit.py <spec.json> --out steps.json` -> `build_steps(steps_file=...)` (case, arms, legs, glides; ~8 s), then `subd_kit.py cushions <spec> --out` -> `build_steps` (cushion rows) | proven |
| Round legs / tubes / bars, vertical or leaning | `add_rod` tool | proven |
| Square / tapered legs, rails | `add_panels` (+ small rounds); taper = loft of 2 squares | square proven |
| Splayed / turned-45 legs, X-rails | `add_plane` (tilt) -> profile -> symmetric extrude -> mirror | proven |
| Turned legs, glides, bun feet | `revolve` | proven |
| Bent tube sled / frame | `sweep` (polyline path + bend radius) | to prove |
| 5-star base | revolve hub + one spoke -> `pattern_body` circular | to prove |
| Surfacing build (BlueSurf + guides, bounded caps, stitch) | spikes only (gotchas G29) | to prove |
| SURFACE NETWORK -> solid (user's SolidWorks workflow) | SERVER TOOLS since 2026-11-30 (0.6.0): `cross_curve` (2 view outlines) / `curve_3d` -> `surface_patch` (closed loop, `guides` = crown wires) / `extrude_surface` (wall tube from a sketch profile) / `skin_surface` (2 sections + guides) -> `surfaces_to_solid` (method intersect = oversized crossing surfaces, stitch = exact closed set; named design body) or `cut_with_surface(body, surface, remove_toward)`. No raw COM. Background: gotchas G35-G37 | FIRST BUILD 2026-12-01 (SG-301 V16, 11 steps, 2.4 s): working order = `skin_surface` FIRST (it fails once a body exists) -> front-view outline `extrude` (solid blank, symmetric) -> plan tube + side tube each `cut_with_surface` (remove_toward = the tube's reported normal when it points OUT) -> skin cut. Traps: `surfaces_to_solid` intersect with several closed tubes keeps only one tube + flat caps (box); two outlines on the same line (top 32.25 in both views, front Y = -12 in plan and side) = coincident faces -> COM failure: let ONE view own each extreme, push the others 0.3-0.5" past it; `extrude_surface` symmetric distance = TOTAL; cutting the reverse side of a closed tube failed. Sharp intersect edges -> `add_round` 4 mm |
| TAILORED upholstered shell (seat panel + wing bolsters + recessed back face, stitched seams) | SHELL = BLANK - CAVITY. BLANK = three-view loft of the OUTER form (side / front / plan silhouettes, shoulder, underside, leaning rear U; seat top raised to the crest plateau, back front pushed ~1.4" forward so the back face cuts out to the sides, outer 1" capped at the crest -> rim line). CAVITY = box minus the side below / behind each PANEL SURFACE (one BlueSurf each: seat panel, wing L / R, back face; 2 sections outside the piece + 5-7 guides). Seams = where two panel surfaces meet (crisp V); crests / rims / nose = panel x blank -> rounds. Recipe + traps: gotchas G35 / G36, dev/explore/v15_build.py, v15_edges.py | proven 2026-11-28 (seams match the designer's cusps, back dish on the designer's); rounds only 6-7 mm so far, front corners pinch where the seam meets the nose |
| HYBRID seating surface (surfacing + solid, user 2026-11-28 "collaborate surfacing with solid tools") | BlueSurf SKIN: 2 sketch-spline sections (front plane ahead of the piece, top plane above the back) + up to 5 keypoint-curve guides (centre / seams / crests, turning up the back), wider than the piece -> SPLIT a lofted BLANK (seat top raised, back front pushed forward) -> keep the lower body, hide the cut-off piece -> rounds on the skin edge. Recipe + traps: gotchas G35, dev/explore/surf_lib.py | proven to the split (seating surface = 1 smooth face); open: rims only round 4 mm, blank's side band, removing the cut-off piece |

## 5. Verification before showing (every piece)

1. Overlay the traced profiles on the drawing (side view; fronts at 6x).
2. check_design: envelope vs the drawing.
3. `compare_views.py`: model edges over the drawing's front / side / top views.
4. Full-view captures from the user's angles (front, side, 3/4, low front): hunt flats, strips, trenches, edgy corners.
5. When a fix changes one part, re-check the neighbours (a lowered frame exposed a cushion's side strip).
6. When one technique stalls, change the STRUCTURE (loft direction, how ends close, how parts split), not the numbers;
   study a failure in isolation (pairs, single steps) before redesigning.
7. Lofts: before lofting, PLOT the point correspondence (same indices joined across sections) - zigzags = ripples.
   After lofting, zoom crops of full captures on junctions and ends. Compare the volume with the previous run: a jump
   with no geometry reason = a folded loft (SE volumes on spline bodies are rough, but a 5% jump is real).

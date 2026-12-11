# Subdivision modeling in Solid Edge - design logic + API (STARTED 2026-11-28, learning)

Status: the API toolkit is mapped (`dev/docs/gotchas.md` G31, `dev/explore/subd_spike*.py`). The design
logic below comes from two Siemens-partner webinars the user downloaded (`../_reference/vid1`, `vid2`: frames +
captions studied 2026-11-28) plus Blender / OpenSubdiv practice (SE's subdivision is OpenSubdiv Catmull-Clark).
It still has to be proven on real pieces. Use subdivision for organic seating shells, poufs, arm pads, soft lounge
forms; the loft playbook (SKILL.md) stays the proven route for free-form shell upholstery until this is.

## Server tools (since 2026-11-30, server 0.5.0) - use these, no raw COM

| Tool | Does |
|---|---|
| `soft_block(document, name, corner, size, u_dir, v_dir, loops, dome, dome_extra_v0, bulge_u/v0/v1, taper, taper_side, units)` | the whole soft box (cushion method below) in one call, ~10 s |
| `subd_start(document, center, size, u_dir, v_dir)` | smooth cube cage; returns the feature name |
| `subd_loop_cut(document, axis, at=[...])` | closed edge loops at exact positions (x/y/z or a vector) |
| `subd_move(document, select=[regions], direction, distance, kind faces/edges, mode tip/lift, dry_run)` | shape (tip) or extrude (lift); regions `{"x": [min, max], "y": ..., "z": ...}`, `[v, v]` = on a plane; dry_run lists the pick |
| `subd_crease(document, select, value 0-3)` | edge sharpness |
| `subd_finish(document, name)` | smooth body -> named design body |
Recipes as steps files: `scripts/subd_kit.py tub|cushions --out` -> `build_steps`. Tub verified 276.0 L, 58 quads.

## How subdivision thinks

- You don't model the surface; you model a coarse CAGE (control polyhedron). The smooth body is computed from it
  and lies INSIDE the cage (like a sphere inside a cube). Moving cage faces / edges / vertices pulls the body.
  To make the body touch an outline, push the cage BEYOND it.
- Few cage faces = smooth, calm surface. Every extra loop adds control AND the chance of lumps: add detail only
  where the shape needs it. (Webinar razor handle: ~3 cage segments along its length; device body: a 3 x 3 top.)
- Sharpness comes from (a) SUPPORT LOOPS - a loop placed close to an edge tightens it (closer = sharper; the band
  width ~ the edge radius), or (b) CREASES - SE edge blend 0 = sharp, 3 = smooth, 1 / 2 in between (SE tooltip:
  "Use the slider to adjust the blend values from zero (sharp) to three (smooth)").
- Quads everywhere: 4-sided cage faces subdivide cleanly. Triangles / n-gons and "poles" (vertices with 3 or 5+
  edges) make small irregular patches - put them where the surface is flat or hidden, never on a visible curve.
- Edge flow follows the form: loops run along the shape's main curves (around a tub's rim, along a cushion).
- Model one half with SYMMETRY on the centre plane; turn it off only at the end.

## The designer's workflow (from the webinars)

1. **Reference first.** Put the design on the planes (the webinar inserted the design images on the front / top
   planes and traced them). For us: the drawing's outline as sketches on the planes, or target dimensions per view.
2. **Pick the primitive closest to the final topology** - "think about the overall design and guess the easiest
   base shape to modify": sphere = blobs, handles, cushions (smooth cube cage); torus = rings, loops, hoops (set
   the segment counts: 4 x 4 for a simple ring, 12 where the shape needs more control); box = slabs (UI box has
   X / Y / Z segment counts); cylinder = posts, round poufs. Several primitives for several parts.
3. **Size it roughly, then drag in orthographic views.** Front / top / side view: drag cage FACES and EDGES with
   the steering wheel until the body meets the outline. Use QuickPick to grab the right edge.
4. **Split only to get a sub-area you can select** ("if I select the top face, all of it moves; to move part of it
   I split it first"). Split by 2 is often enough.
5. **Scale faces to taper**: scale an end face down (0.2-0.3) -> the body narrows to a nose / tip. Scale modes:
   3-axis, planar (X key picks the plane), linear (Z key picks the axis).
6. **Lift = extrude**: "add material while the other faces stay where they are" - drag a face with Lift on: new
   side faces, the face moves out (the razor's neck; arms / back of a tub). The webinar: "this one is still set as
   lift, I have to change it back to TIP to move it" - Lift and Tip are the two drag modes (API: connected-face
   type 2 / 1). Dragging in Lift by mistake adds walls everywhere (spike 9's lumpy blob).
7. **Several bodies in one feature**, each from its own primitive, moved / rotated into place; later toggled to
   design bodies and UNIONED (or connected inside subdivision with BRIDGE).
8. **Bridge** (SE 2022+): connect a face/edge chain of one cage to another (same or another body): posts between
   two rings, beams across a ring, a hole THROUGH a part (bridge two inner faces). Segments = control (2 = soft and
   round; more = follows the guide better). Watch the start/end vertex preview: diagonal = twist. A SHAPE CURVE
   (3D sketch) guides the bridge's path (a curved bottom rail, a hook).
9. **Symmetry**: start symmetry on the centre plane, work on one side; DELETE cage faces that are unwanted (inside
   or open ends), FILL (pick the boundary edges) to close an opening, then BLEND the closing edges (1 = moderately
   sharp) to control how round the end is. Stop symmetry when done.
10. **Split with offset + Offset = a lip / bezel**: inset the faces (split with offset ~0.2) to get a border loop,
    then OFFSET that ring of faces outward (15-25 mm) -> a raised rim; edit later by dragging the ring's edges.
11. **Close subdivision -> toggle to design body -> union -> normal features** (rounds, cutouts) for the details.

## Furniture recipes

- **Tub chair shell - WORKS (spikes 11-12, `scripts/subd_kit.py tub`, ~20 s):** smooth cube cage W x D x seat
  height -> edge LOOPS (not insets): x = +-(W/2 - arm), y = +-(D/2 - back) -> a 3 x 3 top grid; a floor support
  loop 40 mm up (tight floor edge, flat bottom) -> LIFT the U (back row + both arm columns = 7 cells) to the rim
  height in ONE move (region extrude, +16 faces) -> TIP moves: back rim cells rearward 60 (tilt), front arm cells
  down 80 (arms slope to the front), the back corner vertical EDGES 90 diagonally inward (rounds the plan into a
  horseshoe). 58 cage faces, all quads. 720 x 700 x 750 -> 276 L.
  Known flaw: a small fold at the inner front corner of each arm (irregular vertex where the lifted arm end meets
  the front rail) - next: a support loop / move that vertex, or end the arms with a rounded front.
  SWIVEL TUB (2026-12-03, round plan, 32.5 x 33.5 x 29"): `--front-round 110 --round 150` rounds the plan at the
  front too. Limit surface vs cage: cage 833 x 830 x 722 -> body 825 x 849 (with tilt 60) x 706 (height ~ -16, width
  ~ -8): size the cage that much over the target. Build at z = 0, then move_faces whole_body up onto the base.
  SEAT CUSHION in a tub (soft_block): the tub's deck surface rises well above the cage seat height (the lifted U pulls
  it up), so a cushion sized from the cage deck ends up >50 % inside the shell (check_design overlap 19 L of 37 L);
  its front must sit ~25 mm BEHIND the shell's front at the cushion height or it overhangs a slot (side view). Open:
  measure the real deck height first, or make the seat part of the shell (front rail edge up + crown).
- **Soft box CUSHION - WORKS (2026-11-28, `subd_kit.build_cushion`, ~10 s per cushion):** smooth cube cage = the target box (the body sits ON the
  cage plane where a face's 3 x 3 grid is flat) -> support loops 1" from the side edges, 0.6" at the base (sits flat
  on the deck), 0.8-1.0" under the crown -> the CROWN face keeps its centre at full height while its perimeter ring
  of 12 edges tips down by `crown` (seat 1.2", back 1.6"; + 0.4" more on a back cushion's bottom tuck) -> a dome that
  rounds into the sides at the welt height -> the side faces' CENTRE cells tip out 0.2-0.25" (soft boxing; shrink the
  cage by the bulge so the bulged sides land on the target outline) -> a TAPER by per-row edge moves (the outer band's
  edge rows move inward by taper x (1 - v/V): back cushion widening toward the top with the arm flare). Tilted cushions:
  build the cage in a right-handed frame (u x v = w; the left cushion's outer side is then u = 0). 54 quads, all
  regular except the 8 corners. User standard met in captures: domed tops, bulged sides, round corners, no flats.
  Seat 23 x 26.3 x 6.75 crown: 61.7 L; back 25 x 15.4 x 6: 32.6 L.
- **Round pouf (to prove)**: cylinder primitive (radial segments 8) or a smooth cube cage with the 4 vertical corner
  edges moved in (like the tub's back corners); support loops near top and bottom; crown on top.

Order that worked: proportions of the cube -> ALL loops first (exact positions) -> lift -> TIP fine-shaping (faces,
then edges). Loops after a lift would have to cross the new walls too.

## SE API map (verified unless marked)

| Operation | Call (see G31 for details) |
|---|---|
| Smooth cube cage | `Constructions.SubdivisionFeatures.AddSphere(center, X, Y, Z, L, W, H, level=1)` |
| Other primitives | AddBox(..., segX, segY, segZ) (API result sharp), AddCylinder (sharp ends), AddTorus (smooth) |
| Another body in the same feature | `feature.AddBox / AddSphere / AddCylinder / AddTorus` (same args) - UNVERIFIED |
| Move faces (TIP = plain) | `feature.Parent.SyncLinearMove(n, [feature faces], 1, 0, None, 0,0,0, dx,dy,dz, None, d_m, False, False)` |
| Extrude (LIFT) | the same with MoveConnectedFaceType **2** (several faces = one region; segments: `SetSubdivisionLiftSegmentCount(1, n>=1)`) |
| Move edges | the same TIP call with feature EDGES (`feature.Edges(1)`, filter by range) - works (spike 12) |
| Scale / push | `feature.Parent.CageScale(n, faces, cx,cy,cz, d1, d2, d3, s1, s2, s3)` / `CageOffset(n, faces, d_m, type 1 tip / 2 lift, segments)` |
| Edge loops | `feature.SplitFacesNonUniform(n, faces, start_edges, end_edges, n_cuts, xyz on first start edge, xyz on first end edge)` over the whole CHAIN of faces (`subd_kit.loop_cut`); `SplitFacesUniform(n_cuts, nf, faces, starts, ends)` = n_cuts + 1 equal strips |
| (avoid) | `SplitFacesWithOffset` on a smooth cube face = 4 triangles around a centre pole, any percent |
| Crease / smooth | `feature.SetBlendValue(edge, 0.0 / 3.0)` - re-fetch edges after every change |
| Delete / fill | `feature.DeleteCageElements(n, elements)` / `feature.FillCage(edges)` - UNVERIFIED |
| Bridge | `feature.CreateBridge(n_src, src, start_vertex, n_tgt, tgt, end_vertex, n_guide, guide, segments)` - UNVERIFIED |
| Align to curve | `feature.AlignCageVerticesToCurve(n, vertices, dir xyz, plane root xyz, plane normal xyz, n_curves, curves)` - UNVERIFIED |
| Symmetry | `feature.StartSymmetry(RefPlane, 0)` ... `StopSymmetry()` |
| To design body | `Models.ToggleToDesigns.Add(1, [subdivision body])` (feature stays) |

Faces for moves must come from `feature.Faces(1)` (cage faces = the planar ones); cage-body faces are refused.

## Open (next to learn)

- 2026-11-28: PROFILE ROWS (`build_cushion(extra_v_loops=, w_rows=)`, move the crown-face edges of a v loop
  along w to follow a drawing profile) - rows 1-2 move, the 3rd raises E_FAIL (live rules OFF, top-face-only edge
  filter, loops cut one at a time - still fails). Unresolved; the user then asked for other surfacing tools.
  Also learned: 6 v-loops in ONE SplitFacesNonUniform call fail (cut one at a time); always SuspendLiveRules(True).

- DONE 2026-11-28: cushions (one feature per cushion) + toggle to NAMED design bodies (ToggleToDesigns moves the
  subdivision body; rename with BodyName; the cage stays hidden). Still open: the tub's arm-front fold; welts/piping.
- Vertex moves; AlignCageVerticesToCurve (match a drawing's outline); Bridge; Fill / Delete; Symmetry on a real piece.
- The user's verdict on the first tub (spike 12, 2026-11-28).

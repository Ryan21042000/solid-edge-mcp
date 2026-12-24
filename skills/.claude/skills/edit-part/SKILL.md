---
name: edit-part
effort: low
description: Change an EXISTING Solid Edge part through the solid-edge MCP server - move, resize, stretch ("make it 64 wide", "2 in taller"), extend a body to another face, tilt / turn, move a hole, place a standard part the user pulled in with Part Copy, remove a piece, or study a finished body (sizes, sections). Works on any part: casegoods, seating, the user's saved Teamcenter parts, library parts. Use it whenever the user asks to change, fix, correct, move, resize or place something in a model that already exists, even if they never say "skill". Building a new piece = casegoods / seating; drawings = drawings.
---

# Edit an existing part (solid-edge MCP)

Changes to a model that already exists. The rule of this skill: **steer the existing geometry, never rebuild it.**
Server facts (environments, permission, reconnect, reporting bugs): `<workspace>\connectors\solid-edge.md`, read
only when a call is refused or a tool is missing. A casegoods piece: also `casegoods\references\fixes.md` for the
casegoods-only edits (pulls, levelers, pocket floors).

## Recipes (start here)
Load the tools in ONE ToolSearch (`select:` + all names you will use), make independent calls in the same step,
and end with ONE check.

| Request | Calls |
|---|---|
| Resize the whole piece ("64 wide", "2 in taller") | `stretch` (one call per axis) -> `check_design` + `measure_bodies` |
| ONE body / face / hole change | the tool from "Which tool" -> `check_design` |
| SEVERAL changes (relocate bolts, make them symmetric, move 4 legs, adjust a leg + a panel) | work out every new position first, then ONE `build_steps` with the edits as steps (`move_faces`, `edit_body`, `replace_face`, `align_faces`, `mirror_body`, `delete_body` ...) -> `check_design`. Never one call per body. |
| Place a standard part | "Placing a standard part" below |
Typical load: `select:mcp__solid-edge__get_selection,mcp__solid-edge__move_faces,mcp__solid-edge__edit_body,mcp__solid-edge__build_steps,mcp__solid-edge__check_design,mcp__solid-edge__measure`
(+ `allow_editing` for a saved part, `stretch` / `replace_face` when the request needs them).

## Keep this skill learning (once, at the END of the job, without asking)

When the user corrects an edit method or a method only worked after a failed try: note it, and when the job is
done write one short rule in the section it belongs to, ending "(user YYYY-MM-DD)", replacing any older rule it
contradicts. Never edit the skill in the middle of an edit job. Generic only: no part numbers or piece stories.
Then one line in the reply: "Skill updated: edit-part - <rule>". File = this skill's Base directory (in a git
worktree: the same file in the main workspace).

## Before the first edit

- **Saved part:** the user's request to change it IS the permission (user 2026-12-07): call
  `allow_editing(confirm="EDIT SAVED PARTS", document=<part>)` yourself, no question, then edit. Never on your own
  initiative. Never save, check in or check out.
- **"This / the selected one"** -> `get_selection` (body names, face position + normal).
- **No list_bodies / check_changes before an edit** (2026-12-08): go straight to the edit; every write result
  carries `bodies_now` (every body's box after the write) and `changed_outside_server`. If that flag is set, the
  user changed the part: take their change as the new truth, never undo it without asking.
- Work in the user's units (`units="in"` and every value in inches when they speak inches; never convert by hand).

## Which tool

| The user wants | Tool | Notes |
|---|---|---|
| Whole piece wider / taller / deeper | `stretch(document, axis, new_size \| change, units, keep)` | ONE call (user 2026-12-04). `keep="center"` default = half off each end; `"left"` / `"bottom"` ... = that end stays. Everything past each cut moves; members crossing it get shorter; a middle divider stays whole. Refused cut (no open span) -> show the spans it lists, ask where to cut. |
| One body in the wrong place | `move_faces(body, whole_body=true, ...)` | Steering Wheel FIRST (user 2026-12-02). Plain box: `edit_body` move also fine. |
| One body the wrong size | `move_faces` on that side / `edit_body` set sides | |
| Taper, tilt, turn | `move_faces` (angle, axis) | Never rebuild a body for a move, taper or turn. |
| A hole, notch or inner face | `move_faces(body, at=[x, y, z])` | A point on the hole's axis inside the body / on that face. Don't ask the user to select it (2026-12-02: `side="hole"` failed, then 16 min waiting for a selection). |
| Grow / trim a body up to another face | `replace_face(body, side \| at, to_body, to_side \| to_at)` or `to_plane` + `to_offset` | User 2026-12-03, instead of computing distances. Angled and smaller targets work; no link stays. Needs check "ok". |
| Copy a body | `move_faces(..., copy_name=...)` | Then `union` when the copies are one BOM item. |
| Remove a piece | `delete_body` (dry run first) | Never cut it away. One piece of a multi-piece body: delete that body, rebuild it with the pieces that stay (user 2026-12-01). |
| A body at the wrong SCALE (imported part, inch data read as mm) | `scale_body(body, factor, about)` | One call, also on a CONSTRUCTION body (it becomes a design body, same name). 25.4 = inch-as-mm; `about="center"` default, `"min"` = sits on the floor. Compare the result with the maker's sheet (2026-12-13: a sink came in 19.8 x 15.6 x 6.7 MM). |
| Cut one body out of another / keep only the overlap | `subtract(targets, tools, keep_tools)` / `intersect` | Real Boolean, e.g. a notch shaped by another body. |
| Cut a body into pieces | `split_body(body, plane \| surface_id, at, names)` | Pieces named low to high along the cut. |
| A face or a round bar thicker / thinner | `offset_faces(body, distance, side \| at)` | Moves along the face's own normal (angled and round faces too). A hole: `resize_hole`. |
| Bigger / smaller rounds, remove rounds or faces | `resize_rounds` / `delete_faces` | The body heals. Removing HOLES: ONE hole per call with every face of it (counterbore: points on the bore axis, the pilot axis, the shoulder and the bottom); many holes in one call fails (2026-12-13). |
| Line two faces up (flush, offset, parallel, square, concentric) | `align_faces` | Moves once; no relationship stays. |
| Draft, thicken a face into a new body | `add_draft` / `thicken` | |
| Slot, groove, round with two radii | `add_slot` / `add_groove` / `add_variable_round` | |
| Cut with a profile of lines + true arcs (rounded corner cut, notch with radii) | `sketch_profile(corners=[[a, b, r], ...], exact=true)` then `extrude(mode="cut", cut_bodies=[...])` | Run the outline ~0.5 mm PAST the body's faces, never ending exactly on them (tangent ends cut the wrong side; extrude then warns "WRONG SIDE": tell the user to press Undo once). |
| Material, color | `set_material` (`list_materials`) / `set_color` | |
| Place a standard part | see below | |

**Stretch on a body with a cutout / hole inside (top with a sink cutout):** the default cut can fall INSIDE the
cutout, which then slides or grows with the edge. Look at the body first (top capture) and pass `cut=` in the
solid strip between the cutout and that edge; if the edge's corner rounds leave no open span there, move only the
edge face (`move_faces side=...`). Undo a wrong stretch with the SAME cut values (2026-12-13).
**Top overhangs the case (vanity, table):** the default cut lands in the overhang, so only the top grows. Pass
`cut=[-c, c]` INSIDE the case, between the sink / center details and the end panels. Leave out bodies the user
says to ignore with `bodies=`. An undo that shrinks by exactly the open span is refused: do it in two calls
(2026-12-21).

**Order when a tool fails:** show the error, then `edit_body`; delete + rebuild only as the LAST resort, and say
so before doing it. NEVER resize body by body or face by face (2026-12-04: 26 calls, 4 min, a panel blew up to 43"
tall between face moves). A tool not listed = server not reconnected: say so and ask before falling back.

## Placing a standard part (user 2026-12-04)

The USER pulls it from the Teamcenter library into the model with Solid Edge's Part Copy; then "place it". Never
search or copy from Teamcenter yourself.
1. Find the new body: `get_selection` if selected, else `check_changes` / `list_bodies` (a new body, often
   "Design Body_N" or the library part's first body name; a multi-body library part arrives as ONE body).
   `rename_body` only to the user's name. Arrived as a CONSTRUCTION body ("Solid Body_N", only in
   list_bodies include_construction): `toggle_construction(to="design")` first - rename / move refuse it
   until then (user 2026-12-17).
   Size far off (about 1/25.4 or 25.4 times the maker's sizes): `scale_body` first.
2. Check its orientation first: `show_bodies` only + a right / iso capture.
3. Move / turn the WHOLE body: `move_faces(body, whole_body=true, angle=90, axis="z")` turns it about its centre;
   `edit_body new_min / new_max` puts its box against a face; `edit_body move` shifts it. Never move single faces
   of it or rebuild it.
   Circular pattern ("pattern around"): `move_faces(whole_body, angle=k x 360/n, axis_start=[0,0,0],
   axis_end=[0,0,1], copy_name=...)` per copy, then `union` into the original (one BOM body); check volume = n x
   one (user 2026-12-16).
   Bolts / screws joining a base to a top: head on the SUBTOP UNDERSIDE, shank up through the subtop into the top
   (build-up), placed in the subtop field - not in the base wall tops (user 2026-12-17).
   Every bolt head must be REACHABLE from below (open air, a wrench fits): never inside a panel or a closed leg.
   Metal plate on a base: head on the plate UNDERSIDE in the plate's overhang OUTSIDE the legs and sub panel,
   spread evenly around the rim (e.g. 2 per long side + 1 at each end), shank up into the subtop (user 2026-12-21). To get one piece back
   from a merged multi-copy body: copy the body (mirror_body on its symmetry plane), then extrude-cut the other
   copies away (through_all, cut_bodies = the copy only); a box + `intersect` also works when add_panels does
   (it failed on a hand-edited saved part 2026-12-17; build_steps can't pass intersect's `tool` argument).
   A fastener's HEAD must sit ON the part it holds (no gap, no copying another fastener's Z): measure the
   head face to that face (`measure` distance, a = {body, at: point on the head face}) and move by that
   distance (user 2026-12-17). `measure` forms (no others): distance a / b = {body} | {body, side: "+z"} |
   {body, at: [x, y, z]} - or BOTH {point}; a point to a body is refused, use {body, at} instead. `at` must lie
   ON the face / edge: take the exact coordinate from bodies_now (e.g. the head's min_z), never a guess inside
   the body; a flat face of a box = `side` is simplest.
   A PASTED non-box part (leveler block with a turned foot): move it with `move_faces(whole_body=true)` ONE AXIS
   per step (distance = target min - its current min from list_bodies), NEVER `edit_body`: Solid Edge refused
   the edit_body move and the rollback DELETED the pasted body. Height short of a face (block top 1/16 under
   the case bottom): add_panels a pad of the missing height on top + `union`, no face move (user 2026-12-24).
   ORDER: LOCATE first (absolute `edit_body new_min / new_max` on box bodies, not a relative move: the user may have dragged
   it meanwhile), copies + union, THEN adjust the size (`stretch bodies=[it]`, cut in its stud / shank span).
   Leveler in a metal leg: the LEVELER only (no block), its top against the BOTTOM PANEL UNDERSIDE, foot below
   the leg; never stretch a stud through the panel (user 2026-12-21).
4. A later `stretch` must report it "moved" / "unchanged", never "longer" / "shorter" (else pass `cut=` elsewhere).
5. `check_design`: an overlap with the panel it fastens into can be intended - say so instead of "fixing" it.
   One capture at the end.

## Refused edits (2026-12-07)

A refused `move_faces` ROLLED BACK every edit of that turn (18 body moves). After ANY refusal run `check_design` /
`list_bodies` before going on. An extrude-add whose start face lies ON an existing face fails (0x80004005): start
the sketch inside the body's own material.
Face moves (edit_body, move_faces, stretch) are refused while ANOTHER window is active (e.g. the part's draft):
when the reply shows the active document is not the part, ask the user to switch to the part window first; only
then fall back to delete + add_panels + union (same volume) (user 2026-12-23).

## Studying a finished body (2026-12-07)

E.g. a library drawer = one merged body: `list_bodies` (volume differences between variants show which part
changed), `show_bodies` only=[one], high-res `capture_view` (3200 x 2000) back / right / bottom, in inches. Then a
SECTION: `move_faces(whole_body, copy_name="PROBE")` + a cut through_all on the copy only, capture the cut face;
read edge positions from the PNG with a small PIL script (dark-pixel lines, scale from the body's known box).
Delete the copy with `delete_body` (if it reports "FAILED, part restored": hide it, ask the user to delete it in
PathFinder).

## After the edit

`check_design` (overall size, overlaps) - plus `measure_bodies` after a stretch. A capture only when the user asks
or the change is a shape, not a size. Report in one or two lines: what moved, the new overall `W x D x H`.

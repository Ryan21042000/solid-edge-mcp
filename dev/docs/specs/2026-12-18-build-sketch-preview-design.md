# Build sketch: preview a build plan before it is built (design, 2026-12-18)

Status: DESIGN, waiting for the user's OK. Branch when built: `build-sketch` (user: "do this on a test branch").

## Intent
The user wants to SEE Claude's plan before anything happens in Solid Edge: a wireframe sketch of the piece "like
the trace preview", so they can say "go" or "the drawers are wrong" first. It is an OPTION: sketch first, or just
build as today (user: "give user option to use sketch before build or just plain build").
Demo seen 2026-12-18 (a replay of real `bodies_now` boxes in a browser page): the look was accepted as a start;
the user chose "sketch the plan before building" over "watch the live build".

## Goals
- `build_steps(..., preview=true)`: the SAME steps list Claude would build, drawn as a wireframe picture, returned
  into the chat (like `trace_outline`'s preview). Nothing in Solid Edge is touched; no part needs to exist.
- The picture: a 3D wireframe view + front and side views, a grid in the build's units, overall W / D / H, body
  names. Readable at the chat's size (one PNG, about 1500 px wide).
- A short text summary with it: every body with its box (min / max), the overall size, and the steps the sketch
  could NOT draw (by tool and label), so nothing looks more certain than it is.
- Skills: before a build, sketch first when the user asks for it; else build as today. After a sketch, wait for the
  user's go, then run `build_steps` with the same steps (same list = the build matches what was approved).

## Non-goals
- No booleans: a cut is drawn as its own dashed outline, not subtracted. No rounds, chamfers, holes, face moves,
  surfaces, subdivision.
- No hidden-line removal (plain wireframe, as asked: "just wireframe lines, do not need detailed").
- No chat-panel change, no animation (option B "panel draws it" stays for later).
- Not a check of the design (check_design stays the check after the build).

## Anti-goals (a failure even if it "works")
- A sketch that silently differs from the build: anything not drawn must be listed, never guessed.
- A slow or costly preview: it must run in well under a second for ~100 steps and cost one picture.
- Touching Solid Edge or a document in preview mode.

## Approaches
- **A. `build_steps(preview=true)` on the server (PICKED by the user 2026-12-18).** Pure Python simulation of the
  steps + a Pillow drawing, returned as an Image like trace_outline. Works in the panel and the desktop app, no
  panel install. Costs one picture (~1-2k tokens) per sketch.
- B. The chat panel draws the plan (animated, rotatable, no image tokens). Panel only, needs a panel install with
  SE closed, more work. Later, if wanted.
- (Dropped) A separate `preview_build` tool: same work as A but a second list of arguments to keep in step with
  build_steps; the flag on build_steps can't drift from the build.

## The user's choice (sketch first / plain build) - MY CALL, user to confirm
- In the request: "sketch it first", "show me the plan", "preview" = sketch first; otherwise plain build (today's
  behaviour, no extra step). A standing preference ("always sketch first") goes in `skills\CLAUDE.md` when the user
  says so.
- Later, with a panel update: a "Sketch first" switch in the panel that adds the request to each message.

## What the sketch draws (from the steps; tool counts = 1112 real steps in panel chats, 12/2026)
Supported, exact boxes / prisms:
- add_body (starts a body), add_panel, add_panels (boxes), add_rod (cylinder between two points)
- sketch_rectangle (incl. corner_radius), sketch_circle, sketch_shape (polygon / ellipse), sketch_from_points
  (polygon; smooth=true drawn through the points), sketch_profile (corners + radii: lines + sampled arcs) on
  planes top / front / right with offset, then extrude mode="add" (distance, normal / reverse / symmetric) into
  the new body or `body`
- extrude mode="cut": the cut prism drawn DASHED red on the bodies it cuts (through_all = through the cut bodies'
  extent along the normal); not subtracted
- mirror_body, pattern_body (copies), edit_body move, move_faces whole_body (move / rotate, copy_name), delete_body,
  rename_body, union (bodies keep their outlines, one name), show_sketches / set_color (no drawing change)
- "$n.field" references (profile_id, plane_id) resolved inside the simulation
Listed as "not drawn" (count by tool + labels): add_round, resize_rounds, add_chamfer, add_holes / hole features,
replace_face, move_faces on faces, offset_faces, split_body (drawn whole), add_plane planes (sketches on them are
listed, not drawn), revolve, loft, sweep, surfaces, subdivision, anything else.

## The picture
- One PNG, ~1500 x 900 px, white background (prints and reads like the trace preview).
- Left 60 %: 3D view (the same dimetric as the drawings: from front-left, above), all bodies as wireframe; labels
  with the body names (shortened, no overlaps: skip a label that would cover another).
- Right: front view (X-Z) above, right-side view (Y-Z) below; light grid with labelled lines (inches: every 1",
  labels every 6"; mm: 25 / 100 mm, chosen from the overall size); overall W, H, D dimension lines in the units.
- Colours: bodies dark grey, the bodies of the last steps darker; cuts dashed red; a legend line at the bottom with
  "N bodies, W x D x H, M steps not drawn: add_round x5, ...".

## Output of preview=true
`{"preview": true, "units", "bodies": {name: [min xyz, max xyz]}, "overall": [W, D, H], "drawn_steps": n,
"not_drawn": [{"n", "tool", "label"}], "problems": [...validation...], "note"}` + the Image. Validation is the
same `_prepare` as today (bad lists are reported, nothing drawn). `steps_file` works as for a build. The PNG is
saved in `<data>\previews\` (MY CALL; old ones pruned after 14 days, like attachments) and its path is in the
result.

## Where it lives
- `solid_edge_mcp/preview/`: `simulate.py` (steps -> bodies of prisms / boxes / cylinders, pure Python, mm
  inside), `render.py` (Pillow drawing), `__init__.py`. No COM, no Solid Edge import. Runs in a thread like trace.
- `tools/batch.py`: `preview: bool = False` on build_steps; preview skips the document checks (document may be
  empty) and never calls the worker.
- Docs: build_steps docstring (one paragraph), README tool list line, CHANGELOG, tool guide, gotchas if anything
  is learned. Skills: casegoods + seating + edit-part one short rule each ("sketch first" on request).

## Tests
- Unit (no Solid Edge): simulation of a generic nightstand steps list (panels, a sketch + extrude, a mirror, a
  cut, a round) -> body boxes exact, cut listed as cut, round in not_drawn; units in / mm; "$n" references;
  unsupported plane_id sketch listed; empty / bad list -> problems; render writes a PNG of the right size.
- The generic guard test (`test_instructions_and_tool_descriptions_are_generic`) must still pass.
- Live: none needed for the preview itself (it never touches SE); one panel try by the user on a real job.

## Left to the builder
Exact dimetric angles (reuse the drawing tools' if easy), label placement rules, grid step table, line widths,
how arcs are sampled (enough points to look round), the summary's wording.

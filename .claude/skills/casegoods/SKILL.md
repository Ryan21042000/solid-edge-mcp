---
name: casegoods
description: Model CASEGOODS in Solid Edge through the solid-edge MCP server - credenzas, sideboards, cabinets, dressers, nightstands, vanities, desks, wardrobes, closets, bookcases, media units and tables with case construction (sides, tops, dividers, bottoms, backs, rails, plinths / toe kicks, doors, drawers, stone or wood tops, subtops). Use it whenever the user asks to model, build, rebuild, test or correct a casegood from a shop drawing, PDF, sketch or spec, even if they never say "skill" or "casegoods". Seating (chairs, sofas, upholstery) is a different skill.
---

# Casegoods in Solid Edge (solid-edge MCP)

Casegoods are panel construction: most bodies are boxes, so the work is READING the drawing right (which member
runs through, what is exposed, where the gaps are) and placing every panel exactly. GENERIC methods only - pieces
are teaching material; no piece specs or per-piece scripts are kept here (user rule 2026-11-28).

**Whenever you learn something new about casegoods, update this skill** (the lesson, not the piece):
SKILL.md (workflow) and `references/design-rules.md` (reading, construction, defaults, verification).

## The user's workspace comes first

This skill works inside whatever workspace the user opens (their CLAUDE.md, knowledge files, skills, memory).
Before the design sheet, look there for the company's standards: panel / wall thicknesses, reveals, plinth and
toe-kick sizes, templates, naming, drawing conventions, hardware. Precedence:
1. The user's explicit words in this conversation.
2. The workspace's rules and standards (CLAUDE.md, knowledge / standards files, the user's own skills).
3. This skill's defaults (`references/design-rules.md`) - only where 1 and 2 say nothing; name them as defaults in
   the design sheet so the user can correct them.
The workspace's working style applies too (how to reply, what to ask, where files may be written). Where it
conflicts with this skill on HOW to model, follow the workspace and say so once. The server's safety rules are
never overridden. Lessons go into this skill only when generic; company facts stay in the user's workspace.

## Ground rules (from the user)

- Server environment rules apply (OFFLINE scratch / ONLINE unsaved new parts; never Recompute; synchronous only;
  no generic COM). The user picks the TEMPLATE every time (the workspace may name a standard one) - ask.
- ONE part per drawing; never a new file for a correction (fix with edit_body). Every piece a named body, names
  from the drawing / BOM, else logical (LEFT SIDE, DIVIDER 2, BACK PANEL 3, DOOR 1, PLINTH FRONT).
- Axes: center on X = 0, floor Z = 0, front = -Y; case BACK at Y = 0 when front/back is not symmetric.
- Model only what the views show; account for every outline in every view; read sections for how parts meet.
  Hardware (hinges, push latches, slides, levelers) is NOT modeled - keep its space.
- Thicknesses / reveals / plinth heights are named parameters: I propose, the user adjusts.
- Drawings (2D) are done by the user - don't offer automated drafting unless asked.

## Workflow: think briefly, then build

**THINKING** (ask for effort MEDIUM): one message.
1. `pdf_text.py <pdf> --render <dir>` (seating/scripts) -> all text + page PNGs; read EVERY page (components
   table = model sizes, elevations, sections, details, doors-removed view).
2. Derive every member from the dimension chains (design-rules section 1) and check the chains add up; say where
   they don't and what you kept.
3. Send the **body list**: name, W x D x H, position (Z range, set-backs), construction; defaults; max 3 questions
   with my default. Decorative patterns (door reeds, grooves) = revise version unless the user wants them first.
4. User says go (and picks the template).

**DESIGNING** (ask for EXTRA HIGH). Method (user 2026-11-29: "combine many Solid commands, don't just extrude"):
build in ASSEMBLY ORDER in small checked groups (case box -> interior -> base -> top -> fronts -> construction);
pick the command per part - mirror_body for left/right pairs, pattern_body for equal doors / dividers / braces
(keeps them equal and linked), thin_wall for shells (stone top aprons), add_round / add_chamfer for eased edges,
holes for hardware; add_panels for a group of plain boxes, not the whole piece in one shot.
1. `new_part(template)` -> ONE `add_panels` call with every box (units "in" for inch drawings).
2. Shaped details by sketch + extrude CUT on the named bodies only: miters (triangle on the front plane, through
   all), pockets (stone top underside), notches. Check each cut's volume change against the hand value.
   `through_all` cuts go ONE way from the sketch plane: put the sketch on a plane OUTSIDE the piece (e.g. right
   plane offset past the left end) so it crosses every body. Sketch axes: front plane (x, z), right plane (y, z).
3. Construction the drawing doesn't show but the shop needs (design-rules sec 2): latch gaps, one covering back
   panel, center plinths on long units, sectional front / back braces. Propose them on the body list as suggestions.
   Decorative fronts: ask/read whether the pattern is CUT into the front (grooves) or APPLIED (tambours, mouldings
   = separate bodies on a thinner door panel, overall front kept). Detail ONE front, then mirror_body for its pair
   and pattern_body for the rest. Front face sketches: front plane offset +|y of face| mm, cut direction "reverse"
   (other combos raise 0x80004003 = cut missed the body).
   Semi-circle TAMBOUR rings (mitered U around a panel): sweep a full CIRCLE (sketch_circle on the right plane at the
   path start; sweep sections must be lines/arcs/circles, not splines) along an open U polyline (bend 0 = mitered
   corners) centred on the door face, all rings into one "DOOR n TAMBOUR" body, then ONE cut removes the back halves.
   Adjacent rings that only TOUCH fail silently (volume 0) - make R 1% bigger (0.51 for 1" strips) so they overlap.
   Sketch each section right before its sweep (earlier profiles go stale after a sweep).
   Avoid cuts that span several bodies when a body may still change: delete_body then refuses (shared feature) and
   undoing means filling back with extrude-add per body (sketch on the body's face plane, distance = thickness).
4. `check_design(expected_size, pairs=[door/side, door/door, door/top ...])`: envelope, reveals (+0.125), and
   overlaps - bounding-box overlaps of mitered / pocketed bodies are FALSE positives (confirm by volume).
5. Captures: iso + front (compare with the elevation), then show the user. Fix only what they flag.

## References

- `references/design-rules.md` - **read first**: reading a casegood drawing, construction patterns (doors,
  drawers, tops, plinths, backs, wall hanging), default sizes, verification.

---
name: seating
description: Model SEATING furniture in Solid Edge through the solid-edge MCP server - lounge / club / dining / side chairs, sofas, sleeper sofas, settees, benches, ottomans, stools, barstools - with upholstered shells and tubs, tight and loose cushions, waterfall fronts, end frames, pillow sides, tufting, wood or metal bases, splayed legs, X-rails, tube stretchers and glides. Use it whenever the user asks to model, build, rebuild, test or improve a seating piece from a drawing, PDF, sketch, concept or designer STEP, or says upholstery looks faceted, flat, stiff, sharp, edgy, banded or not smooth/round enough - even if they never say "skill" or "seating". Casegoods (cabinets, dressers, nightstands, vanities, closets) are a different skill.
---

# Seating in Solid Edge (solid-edge MCP)

Seating is harder than casegoods: shells and cushions are free-form and the user judges them by eye - curves and
surfaces first, then dimensions. This skill holds GENERIC methods only: practical projects are teaching material,
their lessons are distilled here and improved; no specific piece design is stored (user rule 2026-11-28).

**Whenever you learn something new about designing seating, update this skill** - the lesson, not the piece:
SKILL.md (workflow, checklist), `references/` (rules, recipes), `scripts/` and server tools (methods).

## The user's workspace comes first

This skill works inside whatever workspace the user opens (their CLAUDE.md, knowledge files, skills, memory).
Before the design sheet, look there for the company's standards: seat heights / depths, foam and frame specs,
leg and glide types, templates, naming, drawing conventions. Precedence:
1. The user's explicit words in this conversation.
2. The workspace's rules and standards (CLAUDE.md, knowledge / standards files, the user's own skills).
3. This skill's defaults (`references/design-rules.md` section 2) - only where 1 and 2 say nothing; name them as
   defaults in the design sheet so the user can correct them.
The workspace's working style applies too (how to reply, what to ask, where files may be written). Where it
conflicts with this skill on HOW to model, follow the workspace and say so once. The server's safety rules are
never overridden. Lessons go into this skill only when generic; company facts stay in the user's workspace.

## Ground rules (from the user)

- Server environment rules apply (scratch offline / unsaved new parts online; never Recompute; synchronous only;
  no generic COM; Design Intent OFF). ONE part per drawing, every piece a named design body (names from the
  drawing / BOM: SEAT CUSHION, END FRAME R, LEG FL ...). Center on X = 0, floor at Z = 0, front = -Y side.
- **Curves and surfaces are the most important**: meet the drawing's shape as closely as possible; verify against
  the drawing's views before presenting.
- **Improvise within the design intent**: real thickness and rounds - no knife edges, flat caps, facets, flat strips.
- Overall dimensions come from the drawing; when inputs disagree, say what you chose; ask when it is a real choice.
- The user likes to WATCH builds: no automatic zoom. Full-view captures for studying are fine (fit=true).
- Experiment on scratch parts; failures are learning. Report results honestly; combine methods.
- **No per-piece code or data in the skill.** A piece is built from its drawing with the generic tools; new code
  only for a genuinely new METHOD (explore once, then make it a tool / builder).

## Two stages: think briefly, then build

**THINKING** (ask the user to set effort MEDIUM), one message:
1. Read the drawing (`pdf_text.py --render`) and every view - `references/design-rules.md` section 1 (title block,
   small dims, hidden lines, inner outlines = frames, parts split like the shop builds them).
2. Trace the profiles as corners [a, b, radius]; overlay them on the rendered views.
3. Send the **design sheet**:
   ```
   PIECE   type, W x D x H, SH, SD, back angle, arm height
   PARTS   name - method (design-rules section 4) - key numbers / traced profile
   DEFAULTS I CHOSE (design-rules section 2)
   QUESTIONS (max 3, each with my default)
   ```
4. The user says go.

**DESIGNING** (ask for EXTRA HIGH): call the tools in order (directly over MCP, or a temporary spec of tool calls
run by `build_piece.py` in the scratch / work area - never saved in the skill), then verify (design-rules section 5:
overlay, check_design, `compare_views.py`, captures from the user's angles), show the FIRST COMPLETE version early,
fix only what the user flags, re-check neighbours after each fix, and write the lesson into the skill.

Learning from a designer STEP: build blind from the drawing first, then `export` and `compare_step.py`; keep the
differences as generic rules.

## Upholstery playbook (lofted shells and cushions)

**Design the SECTIONS, not the surface.** A loft only interpolates, so every quality - round front, thick lip,
rounded top, closed sides - must be inside each section. Details: `references/upholstery-recipes.md`.

1. **Loft direction puts the end caps where they can be closed or hidden.** Shells (U tubs with arms): front-to-back
   sections, the front end closed as a nose. Cushions: SIDE TO SIDE (right-plane side profiles) - the rounded front /
   top is in every section, caps at the sides. One-piece L shells (seat + back + wings, no arms): SIDE TO SIDE
   sections cut from the three silhouettes (`three_view_sections`), closed at the wing bulge with pillow tips.
2. **Shape each section**: traced profile (corners + radii) or reference slices (`sections_kit`: `round_convex`,
   `thicken_band`, `bullnose`); keep seams / tufts that are design intent.
3. **Loft-ready points**: same count (72), adaptive spacing, same start / direction, a split at matching points
   (cushions: front-most / back-most; shells: bottom + deck centre), sketched as ONE closed spline split at points
   (smooth joints).
4. **Close the ends without flat caps** - scale toward a hidden face, smooth k = k_min + (1 - k_min) sqrt(1 - f^2)
   (never a plateau), graded station spacing; shells: `nose_end`. Offsets / domes break lofts.
5. **One body, one loft** (tight cushions: `cushion_stations.py` -> `profile_loft` tool, or a `"tool": "cushion"` step in build_piece; `loft_sections.py` for custom sections). Lofts
   fail silently (the server checks volume); diagnose by lofting neighbouring pairs.
6. Check sections before a run (counts, self-intersection, duplicates, monotonic stations).

Doesn't work (don't retry unless something changed): tangent relations between open spline pieces; lofted SURFACES
(ordered) with bounded caps; rounds on thin loft caps; offset domes; subdivision cage row moves beyond 2 rows.

## Quality checklist (what the user looks at)

- No facets, no crease lines, no flat visible faces, no flat strips or trenches next to frames.
- Fronts and junctions follow the drawing's curves (convex waterfall, cushions rounding into the corner crease).
- Corners rounded in plan and front view; cushions touch their frames; nothing overhangs over a hollow.
- Overall size and seat height vs the drawing; legs seated; nothing floating.

## Scripts (`scripts/`) - generic tools only

| Script | Python | What it does |
|---|---|---|
| `build_piece.py <spec.json> [--doc part --only "A,B"]` | server venv | Runs a TEMPORARY spec = list of server tool calls (`profile_loft`, `profile_body`, `add_rod`, `add_panels`, `add_round`, `mirror_body` ...) in-process, logged; `--only` rebuilds named bodies in the same part; a `"tool": "cushion"` step expands the skill's cushion recipe into `profile_loft`. Specs live with the work, not in the skill. |
| `cushion_stations.py` | any (stdlib) | TIGHT CUSHION recipe (crown, smooth end roll toward the hidden face, graded stations) -> `anchor` + `stations` for the generic `profile_loft` tool. |
| `sofa_kit.py <spec.json>` | server venv | Sofa builders: `side_outline`, `case` (shell, sleeper opening, no-side-wall case), `arm_profile` / `arm` / `arm_side`, `legs`, `glides`, `cushion_row` (subdivision cushions across the inside width), `build_sofa`. |
| `subd_kit.py` | server venv | Subdivision cage helpers (`loop_cut_frame`, `move`, `Frame`), soft box `build_cushion`, tub recipe. |
| `sections_kit.py` + `loft_sections.py` | system (shapely) + server venv | Custom loft sections (from reference slices or profiles) and lofting them in one body. `three_view_sections` = a one-piece body (shell chair) from the drawing's side / front / plan silhouettes; `points_anchored` = several anchors per section (no sliding points -> no ripples); `--split` lists are passed through. |
| `compare_views.py config.json out.png` | system | THREE-VIEW CHECK: model captures scaled onto the drawing's views, edges in red (the coordinate triad is ignored). |
| `compare_step.py ref.step mine.stp\|outlines.json --at X` | system | Learning: side-section overlay against a designer STEP. |
| `pdf_text.py <pdf> [--render dir]` | system | All drawing text + page images. |
| `step_dna.py`, `step_bodies.py`, `step_assembly.py`, `step_nurbs.py`, `step_slice.py` | any | Reading designer STEPs (bodies, instances, NURBS, trimmed sections). |

System Python = `C:\Users\tadoan\AppData\Local\Programs\Python\Python311\python.exe -I` (numpy, shapely, PIL,
pypdfium2). Server venv = `c:\RYAN\SE MCP\solid-edge-mcp\.venv\Scripts\python.exe`.

Server tools for shapes (no point lists): `sketch_profile`, `profile_body`, `profile_loft`, `add_rod` - plus the
standard ones (add_panels, extrude, loft, revolve, sweep, add_round, mirror_body, add_plane ...).

## References (`references/`)

- `design-rules.md` - **read first**: reading drawings, typical proportions, construction patterns, METHOD CHOICE
  per element, verification steps.
- `upholstery-recipes.md` - section-shaping recipes, failure catalog, loft diagnosis.
- `base-construction.md` - legs (splayed, turned, square), rails, X-rails, stretchers, glides.
- `subdivision-modeling.md` - cage modeling logic, verified API map, soft box cushion / tub recipes, open items.

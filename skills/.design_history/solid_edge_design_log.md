# Solid Edge design work - learning log (moved from SE MCP\dev\CLAUDE.md on 2026-11-30, verbatim)

Projects used as teaching material for the casegoods / seating skills (`.claude\skills\`). The skills keep only the
GENERIC lessons; this log keeps what happened on each learning piece. Scratch parts named here may already be
deleted (the user clears `C:\SE_MCP_Scratch`). Server-side API notes: `C:\RYAN\SE MCP\dev\docs\gotchas.md` (Gnn).

- Seating tests: SG-102 lounge chair v13 ACCEPTED (reference model); GR-100 sleeper sofa built + drawing
  (awaiting review). 2026-11-28: sofa builders `seating/scripts/sofa_kit.py` (spec JSON -> whole sofa, ~45 s;
  GR-100 rebuilt to 0.01"); SG-310 sleeper sofa BLIND build from the PDF (`specs/sg310.json`,
  `C:\SE_MCP_Scratch\20261128_150229_SG-310 Sleeper Sofa.par`, 15 bodies) within 0.25" of the designer STEP
  except the back cushion (compare_step.py); user: "well done". SG-307 armless lounge chair BLIND build
  (`seating/scripts/example_sg307.py`, `C:\SE_MCP_Scratch\20261128_151905_SG-307 Lounge Chair.par`, 16 bodies,
  13 s) within ~0.3" of the STEP; cross rails corrected with edit_body; G33 (spline-round volumes lie, left/back
  named views fail). User review: junction wrong, "too stiff", and it is 3 parts (seat cushion, back cushion,
  end frame) -> replaced in the same part (`example_sg307.py --replace <part>`), 17 bodies. Then "cushions need
  smooth curve surfaces, too flat and edge" -> cushions re-made as side-to-side lofts with crown + pillow ends
  (`example_sg307_cushions.py`, affine scaling, one loft each). Then user: "try subdivision, rectangular shape" ->
  cushions = subdivision soft boxes (pitched seat, leaning back; `example_sg307_subd.py`), checked against the
  PDF's 3 views with `compare_views.py` (on the lines). Then user: back cushion overhang/gap + end-frame gaps ->
  v5 cushions = side-to-side lofts of the re-traced profiles (both round into the corner crease, back down to the
  frame bottom, tight 1" end closure touching the end frames, graded stations). USER: "good. this is better now".
  v6 (user: "the front is not a straight edge, it's curve and lean backward"): seat + end-frame fronts re-traced
  on a 6x drawing zoom -> convex leaning fronts, waterfall top 0.5" lower, end-frame seat edge 0.4" lower.
  v7 (user: "it was good before the fix. what is this trench?"): the cushions' flat side faces (k_min 0.8 plateau)
  showed above the lowered end frames as a channel -> smooth closure, k_min 0.55 (side face below the frame top).
  USER 2026-11-28: "the result is good" -> SG-307 v7 ACCEPTED.
- RESTRUCTURE 2026-11-28 (user: per-piece Python "not very optimized" -> "do the restructure"): new server tools
  `sketch_profile`, `profile_body`, `cushion_loft`, `add_rod` (math in `se/shapes.py`, no shapely); a piece = ONE
  JSON spec of tool calls run by `seating/scripts/build_piece.py` (`--only` = in-part correction, delete-first);
  verified by rebuilding SG-307's 17 bodies identically (25 s). (2026-11-30: `cushion_loft` replaced by the generic
  `profile_loft` + the skill's `cushion_stations.py`.)
- GENERIC ONLY (user 2026-11-28: "we shouldn't keep any specific sofa/seating model design ... I'm teaching you
  through practical projects ... learn from them and improve them"): all piece specs, per-piece scripts, the SG-102
  case study and the per-piece proportion table were DELETED from the skill; lessons rewritten as generic rules in
  `seating/references/design-rules.md`; SKILL.md rewritten generic. Specs for a project are temporary work files,
  never kept in the skill.
  SG-301 desk chair 2026-11-28 (blind, base not modeled, user: "1 piece"): ONE body SHELL from the drawing's three
  silhouettes - new generic method `sections_kit.three_view_sections` + `points_anchored` + pillow tips (9 lofts to
  clean: ripples -> anchors, crease wrinkles -> crease anchor, side slot -> bowed plan + tips); silhouettes on the
  drawing lines in all 3 views; `C:\SE_MCP_Scratch\20261128_170332_SG-301 Desk Chair.par`. Review: wings "rectangular
  flat" -> V14 = bolster cross-section at every depth (from the designer STEP front sections), leaning rear U,
  smooth_outline rounding. User: "use surfacing tools / collaborate with solid tools" -> HYBRID test part
  `C:\SE_MCP_Scratch\20261128_182117_surf_skin_fresh.par`: BlueSurf skin (2 sections + 5 keypoint guides) split a
  lofted blank -> SHELL with a 1-face seating surface; rim round only 4 mm so far (gotchas G35, explore/surf_lib.py).
  User: "still not close to the sketch" (one smooth skin = bucket) -> V15 TAILORED-PANEL shell
  `C:\SE_MCP_Scratch\20261128_224157_SG-301 V15.par`: SHELL = three-view BLANK - CAVITY, cavity = box minus 4
  BlueSurf panel surfaces (seat, wings, back face) via synchronous Subtracts (gotchas G36) -> crisp seams on the
  designer's cusps, back dish on the designer's; rounds 6-7 mm (explore/v15_build.py, v15_edges.py).
  User's SolidWorks workflow (3-view sketches -> 3D guides -> surfaces -> stitch -> solid) recorded in the skill.
  User on V15: "overall shape looks good, finish not as expected" -> NEXT (approved): rebuild with that workflow -
  read the designer's patch layout from the SolidWorks STEP, spike CrossCurves / tangent bounded surfaces /
  stitch-to-solid, then build (V15 shapes = targets). 2026-11-29: patch layout read (design-rules sec 1/3) and every
  API step proven (gotchas G37: cross curves, guided / tangent bounded patches, stitch -> solid, Intersect auto-trim
  -> solid); shell build waiting for the user's go. PAUSED 2026-11-29 (user: casegoods today).
- CASEGOODS 2026-11-29: credenza 5235A01FXX blind build (`C:\SE_MCP_Scratch\20261129_195102_5235A01FXX
  Credenza.par`, envelope 106 x 18 x 36 exact). User feedback applied (center plinths, latch gaps, one back panel,
  sectional braces, semi-circle tambour doors) -> USER: "good job". Skill `casegoods` holds the lessons;
  gotchas G37 (surface network), G38 (pattern links: API Break impossible -> pattern_body now one feature per copy,
  copies independently deletable).
  Surfacing is still explore-only: no server tools yet (make them once the method is accepted).
  Next (user): try other methods (surfacing) as a learning spike in a separate test part. Remaining learning STEP:
  SG-302 counter stool. **Designer STEP files are learning aids only**: real projects come with a drawing/concept and
  no STEP - build blind from the drawing first, then compare with the STEP, keep the lessons (proportions,
  construction, method choice) in the skill.
- SG-301 V16 2026-12-01 (runtime test of the 0.6.0 surfacing tools, blind, base not modeled, ONE body SHELL):
  `C:\SE_MCP_Scratch\20261201_123600_SG-301 V16 surf.par`. Three-view blank (front-view solid extrude, plan + side
  tubes via cut_with_surface) cut by one guided skin (2 sections + 5 guides) + 4 mm rounds; 21.75 x 24.02 x 17.63
  (Z 14.62-32.25). Final build 11 steps in 2.4 s; whole session 70 write calls / 8.2 min wall (V15: 311 / 17 min);
  12 failed calls on the way (server issues below). Not yet reviewed by Tai; seams / wing bolsters simpler than V15.
  Server issues for the SE MCP workspace: surfaces_to_solid intersect ignores extra closed tubes (box result, 50 s);
  skin_surface COM failure once a design body exists; cut_with_surface on the reverse side of a closed tube fails;
  extrude(mode=cut, through_all) from an offset front plane failed both directions; build_steps result summaries
  drop surface_id (only list_surfaces shows it).
  USER 2026-12-01: "seatings/sofas are complicated" -> seating skill UNDER CONSTRUCTION / NOT AVAILABLE; move on.
- CASEGOODS RUNTIME 2026-12-01: cabinet 5235A01GXX (`_sketch\casegoods\5235A01GXX_Rev_2_Drawing_1.pdf`) blind build,
  `C:\SE_MCP_Scratch\20261201_125435_5235A01GXX Cabinet.par` (KH_Part.par, offline). 11 bodies, one per BOM item
  (SIDE / DIVIDER / DOOR = 2 pieces each in one body), ONE build_steps call: 20 steps, 5.4 s, 0 failed; envelope
  90 x 19 x 32 exact, every volume = hand value. runtime_stats --since 12:47:29: 26 calls (22 write incl. the 20
  batch steps, 2 write round trips), 1.6 min logged wall, SE 0.2 min; session start -> capture ~8 min (drawing
  read + body list ~6 min, Tai's go < 1 min). Credenza 5235A01FXX old way: 159 write calls / 71 min (27 bodies, incl.
  review rounds). Not yet reviewed by Tai. No server issue this run. Not modeled: pulls, hinges, levelers + blocks,
  metal brackets, back cleats, door back bead; stone spacer = one panel (B-B shows only a front strip - open question).

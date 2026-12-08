# Project history (moved from CLAUDE.md on 2026-11-28)

Full status log, user decisions and test results, verbatim. CLAUDE.md keeps only the short current state and the standing rules.

## Status

- Phase 0 (study): done, reviewed.
- Phase 1 (connection spike): done 2026-11-22, approved. Teamcenter detection is still untested with TC on (the user had TC off).
- Phase 2 (read-only tools): 10 tools in `server.py`. Tested live on an assembly (`tests/live_tools.py`) and over real stdio (`tests/stdio_smoke.py`). Registered in `%APPDATA%\Claude\claude_desktop_config.json` (backup `.bak-20261122_204124`). Part tools tested on `#LEG.par` (sync, Part Copy, CompanyPart template). **Verified in Claude desktop 2026-11-22** (get_session_info answered correctly). Phase 2 done, awaiting user OK for Phase 3. Open item: list_features failed/suppressed states unverified (no part with a real feature tree tested yet).
- User's material library "Ryan", material "STANDARD PANEL", has density 45 lbm/in³ (likely meant lb/ft³). Reported to the user; not ours to fix.
- Phase 3 (scratch-only writes): 10 write tools in `server.py`. `tests/live_phase3.py` passes 25/25: safety refusals on user docs, a 600×450×18 panel with a 6×9 rabbet (volume = hand calc), variables, properties, STEP export, rounds, save/close. Sketch-axis mapping in `tests/plane_axes_probe.py`. New findings in `docs/gotchas.md` G16. Done 2026-11-22, awaiting user OK. Write tools are disabled while SE is in Teamcenter mode (caption check), pending user decision.
- Teamcenter detection verified live 2026-11-23 (`tests/tc_mode_check.py`): a SEEC-cache part was flagged managed, the caption shows "Solid Edge 2026 - Teamcenter", and new_part was refused in TC mode.
- The user doesn't rely on ordered feature history (holes/cutouts are synchronous), so don't invest in list_features failed/suppressed states.
- **The user mostly works with multi-body parts, rarely assemblies.** Design bodies = `PartDocument.Models` with a `Body`; construction bodies = `PartDocument.Constructions` with a `Body` (verified 1:1 against PathFinder). The real name is `BodyName` (Models are all named "Design Model"). Entries without a `Body` are invisible leftovers: skip and count them. No per-body stored mass or material. Prioritize body-level tools over assembly tools.
- In Teamcenter mode, SE can't create parts/drawings from LOCAL templates; it uses Teamcenter-stored templates (user, 2026-11-23). New docs in TC mode would become TC items, which is forbidden, so new_part/create_drawing stay TC-off only (enforced by the caption guard).
  UPDATE 2026-11-27 (user-approved spike `explore/tc_new_part_spike.py`): via the API, `Documents.Add("SolidEdge.PartDocument", <local CompanyPart.par>)` WORKS in TC mode: no dialog, "Part1" in memory, synchronous, no path, Document Number / Revision empty, not dirty, not under the SEEC cache. Nothing reaches Teamcenter until a save. **User 2026-11-27: "Saving documents is my responsibility"**: in TC mode never save or close the doc; the user saves it (into Teamcenter) themselves. Modeling tools on such an unsaved doc are NOT enabled yet (guards still require a scratch path and TC off): needs a user decision.
  **User rule 2026-11-27: in TC mode, prioritize the TEAMCENTER-STORED templates.** SE caches them locally (read-only use):
  `<SEEC cache>\tc_server\tadoan\Admin\Solid Edge Templates\` (Company\CompanyPart.par, CompanyAssembly.asm,
  CompanyDraft.dft, Part.par, KO and NOF\..., Obsolete\...; each file has a `.xml` sidecar with its Teamcenter file UID).
  TC defaults are in HKCU `...\Version 226\Global\Templates` (`TCPartTradTemplate` = ...\Solid Edge Templates\Part.par;
  non-TC ones = `PartTradTemplate` etc.). The TC Company\CompanyPart.par is byte-identical to the local one (SHA-256).
  `Documents.Add` with the TC-cached CompanyPart.par works in TC mode (Part2, same results as above); the template file
  stays unchanged.
  **BUILT 2026-11-27 (user: "go"): Teamcenter-mode modeling.** `se/templates.py` (TC root from the registry, list,
  resolve: full path / relative / unique name). In TC mode: `list_templates` = TC-stored templates (Obsolete skipped);
  `new_part` refuses LOCAL templates (names the TC equivalent), creates from the TC template IN MEMORY, never saves,
  returns the name ("Part3"); `require_scratch` lets write tools change only an unsaved part new_part created in THIS
  server process (`safety._TC_NEW_DOCS`, same COM object by `_oleobj_` identity, no Path); save_scratch /
  close_scratch / set_file_property (PropertySets.Save) / export stay refused. Saved by the user -> path under the
  SEEC cache -> refused like any TC file. Server restart = those parts can't be changed any more. session info shows
  `server_created_unsaved`. Test 17/17 (TC on). The Claude Code MCP server must be reconnected (/mcp) to load
  server changes (and a reconnect = restart: parts created before can't be changed any more).
  2026-11-27 **two environments BUILT** (user: "rule the mcp to have 2 working environments, online and offline";
  names kept): `se/environment.py`, guards rebuilt on it, `environment` / `environment_rules` in get_session_info,
  `server_may_modify` per document, `environment` in every write result + actions.log, refusals name ONLINE/OFFLINE.
  `tests/live_online.py` 21/21 (TC on); cross-process write refused live (a part is writable only by the server
  process that created it). OFFLINE regression NOT yet run: needs Teamcenter off (rerun live_phase3 / live_design_tools).
  2026-11-27 first TC-mode build through the MCP tools: Dresser PARTNO rebuilt on "Part4" (TC CompanyPart.par,
  unsaved, left for the user): centered on X = 0, 26 panels in one add_panels call + RIGHT SIDE by mirror_body,
  drawer boxes per Section B-B (17.442 deep, .808 behind the case front, 2.000 clear of the back). check_design:
  54 x 23.75 x 36.875 ok, no overlaps, reveals .135 / .125 / .130 top, fronts cover the bottom's edge. Awaiting review.
- SESDK.chm: the user can't get it (Siemens download procedure too complicated). Don't ask again; keep verifying on scratch docs.
- Phase 4 (2026-11-23): only `get_draft_info` (read-only, tested on TC drawing PARTNO.dft) remains. `create_drawing` / `update_views` were built and tested, then **dropped by the user: drawings are done manually to ensure accuracy. Don't propose automated drawing creation again** unless the user asks. Draft API notes kept in gotchas G18.
- 2026-11-23: the user said modeling is "not ready to go" without **multi-body creation**. A spike proved it works (gotchas G19): AddBody + next base feature = new named body, in both ordered and synchronous mode. Phase 5 APPROVED: **always synchronous** modeling (never switch to ordered); tools mirror the user's workflow (Add Body → type name → create geometry); build the tools first, then test with the user's sketch. Body names come from the user/sketch; ask instead of inventing.
- Phase 5 BUILT 2026-11-23: `add_body`, `add_panel`, `rename_body`, `list_bodies`, `sketch_circle`, rounded-corner `sketch_rectangle`; `extrude(body=…, cut_bodies=[…])`; `add_round(body=…)`. `tests/live_phase5.py` 18/18 (exact volumes, targeted cuts only touch named bodies). Old ordered-mode extrude path removed. **Next:** the user sends a sketch; build it as a real-world test.
- 2026-11-23 "rotate the model" = **orbit the VIEW** (middle-mouse drag, all bodies together), not moving geometry. `rotate_view` tool: `View.RotateCamera(angle_DEGREES, center, axis)` about the center of all bodies; doesn't set Dirty; works on any 3D doc (camera only, logged). `tests/live_rotate_view.py` 6/6. Also verified (`explore/rotation_spike.py`): rotated boxes (`AddBoxByTwoPoints` dAngle pivots on the first point; `part.add_panel(angle_deg=)`) - **CANCELLED by the user 2026-11-24** ("doesn't help the work much"; don't expose or propose); tilted sketch planes became `add_plane` (2026-11-24).
- 2026-11-23 first real-world test: King Nightstand Left (`../_sketch/PARTNO...pdf`, 9 sheets, inches) built by `tests/build_nightstand.py` through the MCP tools: 7 bodies named from the BOM, holes ignored per user, cord-exit and power-unit cutouts included. 12/12 checks (exact volumes, targeted cuts, 19.125×18.125×29 envelope, no overlaps). Positions derived from the dowel-hole tables on the side/back sheets. Awaiting user review.
- 2026-11-23 real-world test 2: 52" Vanity Base Sink Left (`../_sketch/PARTNO...pdf`, 16 sheets) by `tests/build_vanity.py`: 13 bodies (10 wood panels, quartz top + splash, frame as solid 1.5" bars), sink cutout. 17/17 checks. Assumed: removable panel front face 9.000 back from the side front (side view dim), quartz flush at the back with 0.5 front overhang, frame legs end 0.276 above the floor (leveler gap). Awaiting user review.
- 2026-11-23 real-world test 3 (first concept drawing, overall dims only): Dresser Base w/ Door, 3 Drawers (`../_sketch/PARTNO...pdf`, sheet 1 only) by `tests/build_dresser.py`, construction proposed by me and approved ("go"). 27 bodies, all sizes are parameters at the top of the script. 31/31 checks incl. reveals measured on the model. Found while building: with inset fronts the divider and subtop must sit behind the fronts (Y from 0.75). User corrections (2 rounds): (1) gap under the fronts (bottom recessed 2", top at 3.558); (2) per Section A-A the bottom is .750, its UNDERSIDE is at the 4" kick line, its front edge sits BEHIND the fronts and the door/drawer front (bottom at 4.125) COVERS that edge. Kickplate below, set back 2". Lessons: read the section views for how panels meet, not just the dimension text; fronts cover case edges (bottom, divider, subtop all start behind the fronts); never leave an open pocket behind a front.
- 2026-11-23 test 4: Closet, Panel Right (`tests/build_closet.py`). User corrections: I added a BOTTOM the drawing doesn't show, and missed the short LEFT END PANEL (box height) visible in the front view; then a FASCIA/apron the drawing doesn't have either (open front). Lessons: **model only what the views show** (don't add "typical" parts like a bottom); account for every outline in every view, especially short pieces at the ends; an open-bottom box with a rod is a normal closet top.
- 2026-11-23 BUILT roadmap items 1/2/3/5: `add_panels` (whole panel list in one call, units mm|in), `edit_body` (move / set sides in place via `Model.SyncLinearMove`, verified other bodies untouched), `check_design` (read-only: envelope, overlaps, pair gaps), `show_dimensions` (PMI.ShowDimensions; hidden automatically after add_panel/add_panels). `tests/live_design_tools.py` 15/15 (27-panel dresser in one call, 15 s). Docs: README tables, gotchas G20. From now on: build with add_panels, correct with edit_body (never rebuild), verify with check_design.
- 2026-11-23 the server is also registered for **Claude Code** via `.mcp.json` in this folder (project scope). When the `mcp__solid-edge__*` tools are available, build/edit/check drawings by calling them directly (logged like Claude desktop) instead of writing build scripts. Claude desktop instructions to paste into a Claude Project: `docs/claude_project_instructions.txt`.
- **Roadmap decided by the user 2026-11-23:**
  - BUILD NOW: (1) `edit_body` resize/move a body in place; (2) `add_panels` batch-build a panel list in one call; (3) `check_design` overlaps / envelope / gaps as a tool. Then (5) hide the synchronous live dimensions on the boxes. (8) keep docs current.
  - Hollow profile tool must grow to cover more profile shapes ("we'll figure it out on the path", user 2026-11-23): add shapes (round first) as drawings need them. Round post test: built with sketch_circle (outer) + cut (inner) into one body. User wants caps INSIDE the ring (Ø13.5 x 3/4 caps fitted in both ends, ring full 20"); final part `20261123_235748_Round_Wood_Post.par`.
  - **Work with Design Intent (live rules) OFF** (user recommendation 2026-11-23): edit_body suspends live rules (`PartDocument.SuspendLiveRules`) for each edit and suppresses popups. Growing a round body's end face still fails (see gotchas G20): use delete + recreate (replacement FIRST, never delete the last body) or add + re-cut.
  - `delete_body` BUILT 2026-11-23 (dry run default, per-feature ownership via faces, refuses shared features and the last body). `tests/live_delete_body.py` 6/6.
  - (7) hollow profiles: BUILT 2026-11-23, `add_hollow_profile`, `tests/live_hollow.py` 13/13 (metal along x/y/z incl. corner radii, wood 4-board frames, non-standard wall flagged, edit_body stretches a tube, all in one part). LATER: (9) holes: wait.
  - CANCELLED: (4) angled/tilted panel tools (code stays in part.py, unexposed); (6) per-body properties; (10) batch export.
  - ON HOLD: (11) read-only Teamcenter queries.
- **Design rules for concept / shop drawings (overall dims only), user 2026-11-23:**
  - Panel thicknesses and base type "depend": I propose them, the user adjusts to spec. Keep every thickness / reveal / base height as a named parameter at the top of the build script so a change is a one-line edit + rebuild.
  - Construction method: I suggest it in the design (state it in the panel list); the user corrects it if needed.
  - Drawers: model the most basic concept: drawer front + simple box (2 sides, front, back, bottom). **Drawer fronts always 1/8" (3.175 mm) from case edges and from other drawer fronts.**
  - **Reveals are clearance for moving parts** (user 2026-11-23): the 1/8" gap exists so doors/drawers move without colliding. Apply it only where a moving front is next to something it could hit (sides it sits between, other fronts, a top above it). Where a front COVERS a panel edge with nothing beyond it (e.g. door overlapping the bottom panel, nothing underneath), no gap: the front runs flush to that panel's outer face. Equal ("EQ") fronts share the reclaimed height.
  - Body names: no convention; name them logically (LEFT SIDE, TOP, SHELF 1, DRAWER 1 FRONT ...).
  - Modeling method is my choice (user 2026-11-23: "use anything that you feel suitable"): `add_panel` (Box) for plain rectangular panels (one call, built-in placement check, live 3D dims); sketch + extrude for anything shaped (cutouts, notches, angled/profiled parts) or multi-piece bodies (frames).
  - **Hollow profiles standards (user 2026-11-23):** hollow WOOD frame wall = 3/4" for standard panels; 1" or 1/2" depending on the project. Hollow METAL tube wall = 1/16", 1/8", 3/16", 1/4" or 1/2". Tool: `add_hollow_profile` (metal = 1 body, outer minus inner, optional corner radius; wood = 4 board bodies). Non-standard walls are flagged, not refused.
  - **ONE part file per drawing** (user rule 2026-11-23): every body of the piece goes into that single .par as a design body, however many bodies there are. Never split into several parts/files, and never create a new file to apply a correction: fix the same part with edit_body.
  - Workflow: send the panel list (sizes + positions + assumptions) for confirmation BEFORE building.
  - **Improvise within the design intent** (user rule 2026-11-27, MODEL feedback): "you don't need to follow 100%
    the sketch (drawing / designer STEP). You can improv it a little bit, as long as it still matches the shape and
    the design intent." Upholstery: no knife edges or flat end caps; give edges real thickness and rounds (MODEL
    feedback: "front of cushion and shell too sharp and flat, should be more round and thicker"; "too many facets").
  - **Center the model on the origin** (user rule 2026-11-24): width centered on X = 0 (and depth on Y = 0 when the piece is symmetric front/back), so mirrors use the default planes (Right plane x=0 for left/right). Bottom stays at Z = 0.
- 2026-11-24 `measure_bodies` BUILT (read-only, any part incl. Teamcenter): bounding box per body of the bodies SHOWN on screen (`Body.Visible`; hidden ones listed in hidden_skipped), inches with 1/32" fractions or mm, envelope of the measured bodies, optional name filter. Tested on PARTNO.par (28 bodies). `explore/visible_probe.py` reads visibility.
  2026-11-25: Claude desktop has no `/measure` (that's a Claude Code command file) and answered with a long per-body report ("too much information", user). Now the result carries `reply` = the user's short W/D/H table (`design.size_reply`), and the docstring + server INSTRUCTIONS say to answer with `reply` only. `tests/live_measure_reply.py` 5/5 + live on PARTNO.par.
- **Roadmap update, user 2026-11-24:**
  - Lengthening bodies = the user's way: drag an end face along its axis, or type in the PMI dimension box with direction buttons (left/right = grow from one end per arrow, middle = symmetric). BUILT 2026-11-24 `set_length` (length + grow end/start/symmetric, auto axis = longest) on top of edit_body face moves; works on round + hollow bodies now (live rules suspended). `tests/live_length.py` 12/13 (the 1 fail = check_design bbox false overlap: caps inside a ring). PMI dimension route returned None; not needed. gotchas G20 update.
  - Holes: basic way FIRST (sketch circle + extrude cut). BUILT 2026-11-24 `add_holes` (body + face incl. inside/outside + positions in model coords, blind depth or through, one cut for many holes, volume check). `tests/live_holes.py` 13/13 (all 6 face directions). SE Hole command BUILT 2026-11-24 `add_hole_feature` (simple / counterbore / countersink, flat or drill-point bottom, blind or through, same face/positions rules). `tests/live_hole_feature.py` 11/11. gotchas G22. Tapped/threaded holes not done (not asked).
  - **Hole settings profile** (user request 2026-11-24 "create your own hole setting profile"): OUR presets in `hole_settings.json` (mm/deg), seeded from the user's SE Hole "Saved Settings" = `C:\Solid Edge 2026\Preferences\Custom.XML` `<SavedHole>` (56; READ ONLY, never write it). Through Next -> through; CounterDrill unsupported. Tools: `list_hole_settings`, `save_hole_setting` (our file only), `add_hole_feature(setting=...)`. Re-import: `hole_settings.import_from_solid_edge()` (keeps our own entries). `tests/live_hole_settings.py` 15/15 (runs on a copy).
  - Angled/tilted panels: UN-CANCELLED. Right way = a reference plane at the angle/orientation, then model on it. BUILT 2026-11-24 `add_plane` (base + offset as model coordinate + tilt about a hinge line) -> plane_id usable by the sketch tools; returns the exact sketch frame (origin, sketch_x, sketch_y, normal). `tests/live_angled_plane.py` 12/12 (back leaning 10 deg, side splayed 15 deg, exact volumes). gotchas G23. extrude now hides live dimensions too.
  - Round hollow profiles: both methods, cut-through (manual) and **Thin Wall** (the user's most common way); pick per case. 2026-11-24 spikes: Thin Wall needs the body ACTIVE (user rule). **Thinwalls.Add WITH open faces crashed Solid Edge (heap corruption) - never call it again** (gotchas G24). BUILT 2026-11-24 `thin_wall(body, thickness, open_faces)` (user chose the safe workaround): closed shell = real Thin Wall on the activated body; open faces = one pocket cut of the inside region (same shape, no exceptions). Boxes: any faces; round posts: end faces. `tests/live_thin_wall.py` 6/6. Extrude-with-thin-wall option (exact, G24): **CANCELLED by the user 2026-11-24** (don't expose or propose).
  - **Mirror: PRIORITY** (smoothest workflow). BUILT 2026-11-24 `mirror_body` (user's way: Detach Faces on, Persist off, then Toggle Design/Construction, rename). `tests/live_mirror.py` 12/12. gotchas G21.
  - Revolve / sweep / loft: BUILT 2026-11-24 (user: "try them now"). `revolve` (outline + axis, angle, add/cut, Pappus check), `loft` (through sketch_* profile_ids), `sweep` (polyline path + bend radius, section profile_id). `tests/live_revolve.py` 6/6, `tests/live_loft_sweep.py` 8/8. Body boxes now use the EXACT range (GetRange is loose on lofted/spline faces). gotchas G25.
  - Chamfer: BUILT 2026-11-24 `add_chamfer` (equal / unequal / setback+angle; edges by on_face, parallel_to, bbox; dry run default; exact volume check for outer straight edges incl. corners and circle rims). `tests/live_chamfer.py` 12/12. gotchas G26.
  - Pattern: BUILT 2026-11-24 (user: both features and bodies). `pattern_features` (rectangular 1-2 directions / circular, feature names from add_holes/add_hole_feature 'features_created' or list_features; copies stay in the body) and `pattern_body` (N named design bodies along an axis: pattern merged, then Detach + Toggle Design/Construction per copy, like mirror). `tests/live_pattern.py` 11/11. gotchas G27.
  - Tapped holes: DROPPED by the user 2026-11-24 ("we can ignore tapped holes, it doesn't affect my work") after 6 unsuccessful spikes (gotchas G28). Thread plan **CANCELLED** by the user 2026-11-24. Don't build or propose them unless the user asks again.
  - **Surfacing: STARTED 2026-11-24** (user: "start learning Surfacing"). API map (makepy Part typelib): surfaces under `PartDocument.Constructions` (ExtrudedSurfaces, RevolvedSurfaces incl. *Sync variants, LoftedSurfaces, SweptSurfaces, BlueSurfs, SurfaceByBoundaries = Bounded, OffsetSurfaces, CopySurfaces, StitchSurfaces, RuledSurfaces, KeyPointCurves, IntersectionCurves, ProjectCurves); solid-side under `Model` (Thickens.Add/AddSync, Splits, SplitFaces, ReplaceFaces, RedefineFaces, DeleteFaces, Intersects, TrimExtendCollection); `Models.AddThickenFeature` = surface -> body. Status per command in gotchas G29.
    Spikes 1-5 (2026-11-24): WORK with exact area/volume checks: Extruded surface, Revolved surface (AddFinite, not
    AddFiniteSync), Bounded, Stitch, Offset, Lofted, Thicken -> new named body (both sides), Replace Face. Thicken /
    Replace Face results appear only after doc.Save(). Offset / Lofted / Replace Face report ModelingModeType 2
    (ordered?) - hybrid-part question closed 2026-11-27 (ordered parts not used). NO tools built yet.
    BlueSurf (user: "try again with the blue surf before proceeding others"): WORKS with 2 sections, with or without
    guide curves (spikes 6-10, recipe from the SE 107 API example: sections = Profile.CurveBody.Curves, origins =
    CurveVertices.Item(1)). 3+ sections fail in 12 variants (E_FAIL); use Lofted surface or guides instead (G29).
    User 2026-11-24: "BlueSurf is good for now, we'll figure out more in the future" - 3+ sections DEFERRED; don't
    spend more on it unless asked. Next: Split, Trim / Extend, curves (intersection / project / keypoint), then tools.
    Spikes 11-13 (2026-11-24): WORK - Split body by surface (both pieces exact, new piece "Design Body_2"),
    Intersection curve, Project curve, Keypoint curve (all exact). FAIL - Trim and Extend surface (E_NOINTERFACE in
    every variant; likely ordered-only; not pursued). Learning round DONE; tools not built yet (awaiting user OK).
    Trim UPDATE (user demo 2026-11-24: target surface + TOOL SURFACE + pick the region): WORKS via
    `TrimSurfaces.AddByPointOnFace` (spike 14, exact areas; the picked region is REMOVED; direction = face normal).
    Curve-based Trim and Extend still fail (ask the user to show Extend the same way if needed).
    Extend CONFIRMED API limitation (user UI demo 2026-11-24): the UI's synchronous "Extend Surface_1" sits in
    Constructions.Item(1).ExtendSurfaces, but even READING its Distance/Type via the API gives E_NOINTERFACE, the
    same error as creating one. Don't retry; workaround = make surfaces the final size, or oversized + Trim.
  - **Surfacing: STOPPED by the user 2026-11-27** ("stop for now")... then RESUMED the same day for MODEL as a
    LEARNING goal: "try combining as much surfacing method as possible. This is your learning. Don't worry if it
    fails." Combine lofts, BlueSurf + guides, bounded / stitch / thicken, split, trim, rounds, replace face; spike on
    scratch parts, report each result, keep the best (memory: surfacing-combine-methods).
  - **Subdivision modeling: STARTED 2026-11-28** (user: "approach an advanced surfacing method: Subdivision
    Modeling in the Surfacing tab"; "the most important thing is the DESIGNING LOGIC, quite similar to Blender
    subdivision"; casegoods skill postponed: "simple, later"). Spikes 1-5 + read-only probe: gotchas G31 (create
    box/cyl/sphere/torus, drag via SyncLinearMove on feature faces, CageScale, CageOffset, inset, to design body
    work). Spikes 6-8 (user: "find more sources, difficult but worth studying"; Siemens fact sheet read):
    blend 3 = smooth, 0 = sharp; the BOX primitive is sharp by design -> start from AddSphere level 1 (smooth cube
    cage); lift (extrude) works; crease works (re-fetch edges); symmetry works; loops work (uneven). Skill reference
    `seating/references/subdivision-modeling.md` (design logic + API map). The user downloaded 2 webinars
    (`../_reference/vid1` PROLIM SE2022, `vid2` SE2021: mp4 + captions; studied via condensed captions + OpenCV
    scene frames) -> the designer's workflow is in the skill reference. User: "try again after you finish
    learning" -> spikes 9-12 (G31 corrections): MoveConnectedFaceType 1 = TIP / 2 = LIFT (I had extruded on every
    move), exact quad loops = SplitFacesNonUniform over a face CHAIN, TIP edge moves work. **First real piece:
    TUB CHAIR SHELL** `C:\SE_MCP_Scratch\20261128_120141_subd_spike12_tub_round.par` (one cube cage, 58 quads,
    720 x 700 x 750, rebuild = `.claude/skills/seating/scripts/subd_kit.py tub`). Awaiting the user's verdict.
    Known flaw: small fold at the inner front corner of each arm. Next: that fold, a seat cushion, design bodies,
    then align-to-curve / bridge / fill.
    User 2026-11-28 (no verdict on the tub): "nothing is better than learning through a real test" -> the user
    sends MORE SEATING drawings to learn from. Per piece: read every view (+ STEP), pick loft playbook vs
    subdivision and say why, send the body list for OK before building, hold it to the MODEL detail standard,
    fold every lesson into the seating skill.
    **Test 6 (2026-11-28): GR-100 Kinetic Sleeper Sofa** (`../_sketch/seatings/GR-100-Kinetic- Sleeper Sofa -
    L54075-SP/`: 1-sheet PDF + SolidWorks STEP ASSEMBLY, 9 instances). User: "I'll let you decide the best approach".
    Built OFFLINE in ONE part `C:\SE_MCP_Scratch\20261128_135254_GR-100 Kinetic Sleeper Sofa.par` (15 bodies, saved):
    FRAME (side-outline extrusion, 1" shell, 44" open bottom), RIGHT/LEFT ARM (STEP front outline, smooth spline,
    1/4" end rounds, mirror), 4 LEGS 3.5 sq x 2.8 + 4 GLIDES (MODEL rule: frame bottom stays at 3"), 4 SUBDIVISION
    cushions (`example_gr100_cushions.py --doc`: domed crowns, bulged sides, back cushions tilted 26 deg and tapering
    with the arm flare). check_design 54.00 x 37.28 (seat overhang, as the STEP) x 32.97. Sleeper mechanism not
    modeled. Found + FIXED a server bug: CW cut outlines removed the wrong region (gotchas G32, tests/live_cut_winding.py
    3/3; /mcp reconnect needed). Skill tools added: step_assembly.py, analytic faces in step_slice.py, BREP_WITH_VOIDS.
    Then the user asked for a DRAWING ("let's try create draft file for the sofa"): `explore/make_draft.py` ->
    `C:\SE_MCP_Scratch\20261128_141214_GR-100 Kinetic Sleeper Sofa.dft` (CompanyDraft, MAIN VIEWS, front/top/right third
    angle + dimetric, 1:11.6 fit-to-page, hidden + tangent edges off). **User: don't try hard on hidden edges / tangent
    lines - they do that hand work.** No dimensions / title block yet. Awaiting the user's review of sofa + drawing.
  - Ordered / hybrid parts: **CANCELLED 2026-11-27** (user: "we don't use ordered part"). Don't plan or build for them.
  - Model reviews (real-world drawing tests) resume only once all the SE commands are developed (user 2026-11-27).
  - **NEXT PHASE: learn to MODEL and DESIGN** (user 2026-11-27: "you're just at first step of learning how to use
    tools and command, I need you to learn how to model and design next"). Knowing the commands = step 1 only.
    Plan proposed 2026-11-27, awaiting the user's OK: (1) study the user's finished parts read-only against their
    drawings (`C:\RYAN\Design Engineer\.drawing_ref\`, 35 Company drawings); (2) write a construction / modeling
    playbook per product type; (3) practice: design (construction + reasons, options A/B/C) BEFORE modeling,
    every correction becomes a rule; blind tests scored by comparing my part with the user's part (read tools).
    Design facts already available: `C:\RYAN\Design Engineer\.knowledge\DE_knowledge.md` and
    `shop_drawing_notes_library.md` (slides, drawer box heights, hinges, notes).
  - 2026-11-27 ability test 5 (user: "test your ability"): **MODEL Lounge Chair** (`../_sketch/MODEL-Lounge Chair/`,
    1-sheet PDF + designer SolidWorks STEP, 15 bodies, inches). Built OFFLINE in one part
    `C:\SE_MCP_Scratch\20261127_220304_MODEL Lounge Chair.par` (15 bodies, saved). User decisions (my defaults, "go"):
    legs shortened 1/4" so 32" overall stays true with the 1/4" glides; seat follows the STEP; tube wall 1/16"
    (STEP had 1 mm); STEP geometry used. Base EXACT from STEP faces: splayed 45deg-turned legs = profile on a vertical
    diagonal plane (add_plane right, tilt -45 about z, hinge y=-3") + symmetric extrude + mirror; X-brace half-lap
    (my addition); Ø3/4 tube stretchers seated into the legs; revolved glides. Upholstery (shell, back, seat) = lofts
    through 15-23 cross-sections of 64-point polygons sliced from the STEP B-spline faces (`explore/step_sections/`:
    pure-Python NURBS + trim via uv inversion, ring-surface unwrap) - loft volumes within 0.5% of the STEP slices.
    Learned: front-plane sketch offset +d = plane y = -d ("reverse" extrudes +Y); extrude symmetric distance = TOTAL;
    loft handles 23 x 64-segment sections fine. Found in the designer STEP: seat cushion overlaps the shell ~160 in3
    (~3/4" at mid deck, up to ~3" vertically at its back edge), back cushion ~24 in3; drawing SH 18.50 vs STEP ~18.15,
    11.50 / 14.00 don't match the STEP. Gaps shown: no STEP import tool, no spline sketch, no loft cut, check_design is
    bounding-box only (no true interference check). Awaiting user review.
    User feedback (2026-11-27): too many facets; cushion / shell FRONTS too sharp and flat (rounder, thicker); "use
    more surfacing tools", "combine as many methods as possible"; improvising within the design intent is OK. The
    user DELETED the test part (scratch cleared) - rebuild needed anyway. Smoothing work (explore/spline_loft_spike*.py,
    explore/step_sections/build_*.py, gotchas to add):
    - WORKS: sections as closed B-splines (`BSplineCurves2d.AddByPointsWithCloseOption(4, n, pts, True)`) -> smooth
      loft (seat / back = 3 faces). A B-spline's keypoints are its FIT POINTS: end = index n-1 (index 1 -> End -103).
      Deep U shell sections: split each into 2 open splines at the x = 0 crossings (bottom / deck centre) -> the
      21-section main shell lofts; one closed spline folds there. Lofts often fail SILENTLY (no body, no error).
    - FAILS / rejected: lofted SURFACE = ordered (mode 2) + bounded caps on its edges fail; Round on a loft end cap
      fails on a single closed spline edge (works on 2-piece cap edges at a clear angle, e.g. seat R15 mm).
    - User verdicts: v5 (`C:\SE_MCP_Scratch\20261127_224945_smooth_chair_v5.par`: main shell loft + 8 PAIR lofts at
      the lip + seat bullnose loft) = "overall good, arm and back shell smooth, FRONT still needs work" (bands at the
      lip, line across the seat front). v6 (`..._230748_smooth_chair_v6.par`: one-loft shell with a generated
      elliptical nose + seat stopped early + Round) = "WORSE than last time": seat front became a flat panel with a
      rounded border; shell nose HOOKS downward in side view; back top still a flat oval.
    - 2026-11-28 (spikes 14-22, gotchas G30): BEST SO FAR = v10 `C:\SE_MCP_Scratch\20261128_093312_smooth_chair_v10.par`
      (shell + seat + back, each ONE loft; USER VERDICT 2026-11-28: "this is excellent" -> upholstery recipe ACCEPTED). Recipe: shell = front_v4.json shell_v4
      (build_front_v4.py: nose rim descends like the STEP, mid-line kept, round tip, last cap ~1" x 1/8" -> v6 hook
      gone); seat = front_v6.json seat_x6, back = back_x6b (build_front_v6.py: lofted SIDE TO SIDE, rounded front /
      top inside every section, PILLOW sides = thickness scaled about the mid-line); all sections split at matching
      points with SMOOTH joints (one closed spline + SplitAtPoints -> no crease lines). Remaining: thin lens seam on
      the cushion sides, tiny dash at the nose tip.
      **v11 = COMPLETE MODEL in ONE part** `C:\SE_MCP_Scratch\20261128_093850_MODEL Lounge Chair.par` (15 bodies):
      v10 upholstery (back = back_x6c: the STEP back tops out at 32.22" > the drawing's 32.00, compressed 1.44 %
      about its bottom -> 32.01 overall) + the 2026-11-27 base replayed from logs/actions.log
      (explore/replay_base.py, volumes identical). check_design 27.15 x 28.09 x 32.01 in (STEP width/depth).
      Rebuild = `spline_loft_spike22.py "MODEL Lounge Chair" back_x6c` + `replay_base.py <doc>`.
      USER REVIEW 2026-11-28: "you did a great move, congrats" but still to improve: (1) pillow CORNERS must be
      ROUNDED, not edgy; (2) flat surfaces still on the SIDES of the seat cushion (the pillow-side lens caps) and
      1 small flat surface on the FRONT of the shell (nose tip cap). NEXT: fix these.
      **v12** (2026-11-28, built with the seating-skill kit, `C:\SE_MCP_Scratch\20261128_095959_MODEL Lounge
      Chair.par`, 15 bodies, 27 5/32 x 28 3/32 x 32): corners rounded (pillow_end corner_mm seat 60 / back 45),
      back notch fill + cap closed toward the rear (hidden), nose tip cap -> ~12 x 1 mm dot. Seat side lens smaller
      (224 x 10 mm, starts ~2" behind the front) but its front still shows above the low arm front. Found: ONE loft
      closes a pillow side only to f ~0.993 (thinner fails though every pair lofts; tip lofts into the body fail);
      seat toward-bottom fails (bullnose). Server: a loft that RAISES now clears the pending body too. Skill
      updated (SKILL.md known gaps, recipes, case study, example = v12 recipe).
      User on v12 (picture): back pillow corner still tight; seat side lens still flat ("the sides of seat cushion
      have to be round/curve surface"; the user wants these tiny details perfect). **v13**
      `C:\SE_MCP_Scratch\20261128_101241_MODEL Lounge Chair.par` (15 bodies): seat BOTH-direction closure
      (corner_mm 190 ~ half the section length: curved sides, cap = 17 mm dot), back pillow from x 6.5 with
      corner_mm 130 (round corners). Variants compared side by side (build_v13_variants.py). Skill updated
      (example = v13 recipe). **USER VERDICT 2026-11-28: "well done. this is a fantastic work ... you have been
      upgraded" -> MODEL v13 ACCEPTED** (ability test 5 done). v13 = the reference model for seating.
  - **SKILLS (user 2026-11-28)**: compile the learning into 2 skills: CASEGOODS and SEATING. I do SEATING first
    ("more complicated than the casegoods"). Seating skill = upholstery modeling playbook (sections, lofts, G30).
    WHERE (user rule 2026-11-28): this MCP server project holds ONLY the DESIGNING skills, in
    `c:\RYAN\SE MCP\.claude\skills\` (seating, casegoods; next to commands\measure.md). The skills in the
    Design Engineer workspace are for ENGINEERING work (wider than designing): never put design skills there.
    **Keep them current (user 2026-11-28): whenever I learn something new about designing, update the skill**
    (SKILL.md / references / scripts); project history stays here and in docs/gotchas.md.
    SEATING skill v1 BUILT 2026-11-28: SKILL.md (rules, workflow, upholstery playbook, quality checklist, KNOWN GAPS
    = the user's 3 open review points), references/ (upholstery-recipes, base-construction, MODEL-case-study),
    scripts/ (step_bodies, sections_kit, loft_sections [in-process server, --diagnose], example_MODEL_cushions,
    step_nurbs, step_slice). Verified: kit example rebuilt the MODEL seat + back, each ONE loft (seat 24.36M,
    back 10.75M mm3; v11 24.80M / 10.30M - the kit keeps the LARGEST slice loop). No subagent evals (they would
    model in the user's live SE at once); the next real seating drawing is the test. Casegoods skill: later.
      Server changes 2026-11-28 (tests/live_smooth_loft.py 10/10): split_at = closed spline split (smooth joints,
      3+ pieces OK); a failed loft clears the pending body and says to call add_body again (SE spends it). The
      Claude Code MCP server needs a /mcp reconnect to load them. Bug found: delete_body on multi-feature LOFT bodies
      leaves Face Sets + the body (G30) - fix later. AUTO_FIT off verified.
  - **Sharing with others: LATER, when the server is ready** (user 2026-11-27). Chosen format: a **portable Python
    folder** (official python.org *embeddable* Python 3.11 + mcp / pywin32 / comtypes pre-installed + our code), so the
    recipient needs no Python install, pip, proxy or certificate steps. Chosen over a PyInstaller `server.exe`
    (unsigned exes get blocked by company antivirus; the folder's signed python.exe rarely is; updates = only the code
    files). Share kit to build then: portable folder, `requirements.txt` (pinned mcp 2.3.0, pywin32 312, comtypes
    1.5.0), `install.ps1` (writes the Claude desktop config / `.mcp.json` with the recipient's paths), clean-zip script
    (leave out .venv, logs, .certs, __pycache__, .mcp.json, our CLAUDE.md, ../_sketch), cleaned notes for the recipient.
    Test on this PC first, then on a PC WITHOUT Python (this PC's Python can hide missing pieces). Hard-coded SE
    version/folder to make one setting first: `safety.SE_VERSION_KEY`, `util.SE_PROGRAM`, `templates.LOCAL_FALLBACK`,
    `hole_settings.SE_CUSTOM_XML`. Option for people allowed to install: per-user Python 3.11 from python.org (no admin).
    Also: `C:\RYAN\Design Engineer\.mcp.json` registers this server for that workspace (added 2026-11-27).
- **2026-11-24 user: the MCP server is still under construction, NOT ready to use; "a lot more to do as an MCP server".** Report tools as built/tested, never the server as done or ready.
- The user reports SE lags often. Close scratch docs after tests (`tests/close_scratch_docs.py`).
- **The user clears `C:\SE_MCP_Scratch` themselves** (2026-11-27: deleted every file incl. the MODEL test part while
  I worked, "is that a problem to you?" - no). Scratch files are disposable: keep everything needed to rebuild
  (numbers, section data, scripts) in the project, never only in a scratch .par. If a scratch file vanishes, rebuild.
- **Camera: leave it alone - NO automatic zoom-to-fit** (user 2026-11-27, watching a build: "don't need to zoom to
  fit anymore, I'm starting dizzy, let it be as normal"). `server.AUTO_FIT = False` (the old 2026-11-24 rule "every
  write ends with View.Fit" is superseded; `se_doc.fit_view` stays for explicit use). Explore spikes: no camera
  changes either. The user likes to WATCH builds live: keep steps visible (short pauses are fine), don't zoom.
  capture_view with view="current", fit=false screenshots exactly what the user sees without moving the camera.
  **Full-view screenshots ARE allowed for studying results** (user 2026-11-28: "you can perform Full-view
  screenshots to collect the finest result for your studying"): capture_view iso/front/right/... with fit=true
  (camera restored afterwards). Only the automatic zoom after every write stays off.
- Original Phase 4 scope (approved 2026-11-23, later reduced as above): `get_draft_info` (read), `create_drawing` (front/top/right, third angle, scratch), `update_views` (scratch). Dropped: list_bodies, parts lists, batch_export (on hold). (docs/phase4_plan.md removed 2026-12-08, in git history.)


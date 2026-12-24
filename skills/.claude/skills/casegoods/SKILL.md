---
name: casegoods
effort: medium
description: Model CASEGOODS in Solid Edge through the solid-edge MCP server - credenzas, sideboards, cabinets, dressers, nightstands, vanities, desks, wardrobes, closets, bookcases, media units and tables with case construction (sides, tops, dividers, bottoms, backs, rails, plinths / toe kicks, doors, drawers, stone or wood tops, subtops). Use it whenever the user asks to model, build, rebuild, test or correct a casegood - usually from a plain description in words (sizes, doors, base, top), sometimes from a shop drawing, PDF, sketch or photo - even if they never say "skill" or "casegoods". Seating (chairs, sofas, upholstery) is a different skill.
---

# Casegoods in Solid Edge (solid-edge MCP)

Casegoods are panel construction: most bodies are boxes, so the work is reading the piece right (which member runs
through, what is exposed, where the gaps are) and placing every panel exactly. GENERIC methods only: no piece specs
or per-piece scripts are kept here (user 2026-11-28).

## Recipes (start here)
Load the recipe's tools in ONE ToolSearch (`select:` + all names), make independent calls in the SAME step (in
parallel), one capture at the end. The rules below say how to fill the numbers in.

| Request | Calls, in order |
|---|---|
| **Build from words** ("credenza 72 x 20 x 30, 4 doors, plinth") | load `select:mcp__solid-edge__new_part,mcp__solid-edge__add_panels,mcp__solid-edge__build_steps,mcp__solid-edge__check_design,mcp__solid-edge__capture_view` -> `new_part(template="Hospitality\\KH_Part.par")` (skip in the user's open unsaved part) -> ONE `add_panels` (every box body, TOP first) -> ONE `build_steps` (all shaped work) -> `check_design` -> ONE `capture_view` -> report |
| **Build from a drawing / PDF** | the same, but FIRST in one step (parallel): `read_pdf(<pdf>)` (comments + page pictures), `scripts/drawing_read.py`, Read `references/reading-drawings.md`. Page kind "scan" = the script finds no dimensions there: take them from the picture. No `read_pdf` (older server) = glance at each `pageN.png` once |
| **Job named, not attached** (DR / model number) | `pm_job_brief` AND `new_part` in the same step (workflow 0), then the drawing recipe |
| **Drawers** | inside the same add_panels / build_steps (Company standards "DRAWERS"), bottom gap, then `union` per drawer in the build_steps |
| **Change an existing model** | the `edit-part` skill (+ `references/fixes.md` for pulls, levelers, pocket floors) |

## Keep this skill learning (once, at the END of the job, without asking)

- **When:** the user corrects a default or a result ("no, the back is 1/2"), states a rule ("always...", "the
  standard is...", "from now on..."), or a method only worked after a failed try. Not for one-off sizes of a piece.
  Note it during the job; write it when the job is done (never edit the skill in the middle of a build).
- **Where:** this skill's own folder = the Skill tool's "Base directory" (`<workspace>\.claude\skills\casegoods\`,
  the workspace = the folder this chat runs in). If that folder is inside a git worktree, edit the same file in
  the main workspace (worktree edits get lost on a side branch). SKILL.md only for what EVERY build needs
  (workflow, ground rules, Company standards, verification); everything else in the matching `references/` file
  (see References at the end).
- **How:** one short rule per lesson, in the section it belongs to, ending "(user YYYY-MM-DD)". A new rule that
  contradicts an old one REPLACES it (never two versions). No piece stories, part numbers or project names. Do it
  after the model work, then add one line to the reply: "Skill updated: <file> - <rule>".
- **A new company standard** also goes as one dated line under "For the knowledge base" at the end of this file;
  a shop-drawing session copies it into `.knowledge\KH_DE_knowledge.md` and removes the line here.

## Scope and precedence

- **Read only this skill, its `references/`, the drawing and (for edits) the `edit-part` skill** (user
  2026-12-01): no design log, `.knowledge`
  files, other skills, server code / docs or script sources. Run the scripts below, don't read them.
- Precedence: 1. the user's words in this chat; 2. Company standards (below) and the workspace CLAUDE.md;
  3. this skill's defaults (`references/construction.md`) - name them as defaults in the report.
- The CLAUDE.md shop-drawing rules (read-then-wait, A/B/C options, ask when unclear) do NOT apply to modeling.
  The server's safety rules are never overridden.

## Ground rules (from the user)

- Server rules apply (offline scratch / online unsaved new parts; synchronous only). Template = ALWAYS KH_Part
  (`template="Hospitality\\KH_Part.par"`, Teamcenter on or off) unless the user names
  another; don't ask. Building in the user's open unsaved part needs no template.
- ONE part per piece; never a new file for a correction. Every piece a named body: names from the drawing / BOM,
  else logical (LEFT SIDE, DIVIDER 2, BACK PANEL 3, DOOR 1, PLINTH FRONT).
- Repeated identical pieces = ONE body per BOM item (4 legs in LEG, 2 rods in STRETCHER); separate bodies only
  where pieces differ. Method: first piece in add_panels, each other piece = sketch_rectangle on the right plane at
  its X + extrude(mode="add", body=NAME). Disjoint pieces in one body are fine (check_design checks solids per
  piece).
- **FIRST BODY = THE TOP** (user 2026-12-01): its underside on the top plane (Z = 0), extruding +Z, centered on
  the origin. Everything else hangs below (floor at Z = -(H - top thickness)). Stepped tops: the highest main top.
- **SYMMETRY first** (user 2026-11-30): default planes on the symmetry planes so halves mirror (mirror_body at=0).
  X = 0 at the center, front = -Y; Y = 0 at the center when front/back is symmetric, else at the case back.
- With a drawing: model only what the views show, account for every outline, read sections for how parts meet.
  Without one: what the user describes + standard construction (`references/construction.md`, Company standards).
- Hardware (hinges, latches, slides, levelers) is NOT modeled - keep its space.
  Hinge space on the hinge side of a door bay: inset 47 mm, full overlay 29 mm, half overlay 32 mm. Size an
  appliance bay (minibar, safe, microwave) so the appliance passes bay width - hinge space (user 2026-12-16).
- Thicknesses / reveals / plinth heights are named parameters: I propose, the user adjusts.
- 2D drawings are the user's job - don't offer drafting. Never polish hidden / tangent edges.
- Method is my choice (add_panels for boxes, sketch + extrude for shaped parts, combine commands). No per-piece
  Python, no stored designs; new code only for a genuinely new method.
- Designer STEP files are learning aids: build blind from the drawing first, then compare.

## Session rules

- The solid-edge server is still under construction - never call it done or ready. **Never change server
  code from here**: report server bugs / missing tools with the server's `report_issue` tool (saved on this PC;
  the user sends them with the panel's "Report a problem"). Never write reports or notes into the server's own
  folders or docs. After a fix: `/mcp` reconnect (parts made before can't be changed any more).
- The server enforces its own safety; `get_session_info` shows the environment. Never ask to start Solid Edge.
- **Progress** (user 2026-12-08): no plan line, no per-body lines; at most one line per call ("7 panels built
  (0:20)"). Captures only at the end.
- Scratch files are disposable; close scratch docs after tests (SE lags).
- Camera: no automatic zoom; a capture_view with fit=true is fine.
- Measurements: zero tolerance, keep the unit, inch format `3-1/2"`, overall sizes as `W x D x H` with labels.

## Scripts

Run with the Solid Edge MCP Python `%LOCALAPPDATA%\Programs\Solid Edge MCP\python\python.exe -I` (it carries
pypdfium2, pillow, numpy; `python` / `py` may not be on PATH). "No module named pypdfium2" = an install older than
2026-12-08: tell the user to reinstall Solid Edge MCP (any Python with those three packages works meanwhile).
runtime_stats is for the server developer only (it runs from the SE MCP source folder).

| Script | What it does |
|---|---|
| `scripts/drawing_read.py <pdf> <dir>` | **THE FIRST READ (~1 s).** Title block (overall W x D x H, description, model, project), components table (W x D x H each), materials, notes; per page every VIEW (V1, V2 ... with its label) with dimensions split `across` / `up/down` and the CHAINS that add up (marked when they match an overall). Writes `<dir>\pageN.png` (views boxed + numbered) and `<dir>\read.json`. "direction unclear" = check that number on the image. |
| `scripts/pdf_text.py <pdf> [--render <dir>]` | Raw text + plain page PNGs (fallback). |
| `<workspace>\.claude\scripts\render_pages.py "<pdf>" "<dir>" [pages] [scale] [crop]` | Page PNG / crop of one area. |
| `C:\RYAN\SE MCP\dev\scripts\runtime_stats.py --since <ISO time>` | Runtime report, when the user asks (developer PC only: needs the project folder). |

## Workflow: act at once (user 2026-12-01: "No build planning, just take quick action")

No body list or design sheet for OK, no approval gate, no long silent thinking: build first, the user corrects
after. **Input is usually words only** (user 2026-12-02), e.g. "credenza 72 x 20 x 30, 4 doors, plinth base,
stone top"; a drawing is optional.
- No drawing: take every size / feature named; fill the rest from `references/construction.md` and Company
  standards. NEVER stop to ask, not even for a missing overall size: pick the typical size, say it in the first
  line ("No size given - building 60 x 24 x 84 in"), build. No AskUserQuestion.
- Units as the user writes them (inch when unstated and the numbers look like inches).
- A photo / sketch: proportions from the image, sizes from the user's words.

0. **Job named, not attached** ("model the DR-17683 - 5147A07DXX.pdf", a DR number, a model number): the file is
   in the KH Vibe app - `pm_job_brief(task="DR-17683 - 5147A07DXX.pdf")` = file path + note + Model Log size in
   one call; never search the disk
   (`kh-vibe` skill has the full recipe). In the SAME turn call `new_part` (KH_Part.par) when no unsaved part is open,
   so the blank part appears at once (user 2026-12-16).
1. **Drawing given:** open `references/reading-drawings.md`, run `drawing_read.py` (title-block overall =
   `expected_size`) with `read_pdf` in the same step; its page pictures show how parts meet (no `read_pdf`: glance once at
   each `pageN.png`). A typed comment overrides the drawing. Numbers come from the table, not the image (zoom only for
   "direction unclear"); a scanned page has no table: read them from the picture, zoomed with `region=` where small. Where a chain doesn't add up, pick and note it.
2. **BUILD IN AS FEW CALLS AS POSSIBLE** (user 2026-12-08: "we definitely can get rid of the watching"): new_part
   (or the user's open unsaved part) -> ONE add_panels with EVERY box body (TOP first) -> ONE build_steps for all
   shaped work (cuts, miters, mirror_body, pattern_body, rounds, holes) -> check_design + one capture. Work each
   body's numbers out quickly and write them straight into the call. A failed step: fix only that part (rerun with
   `only=[...]`). Questions never stop the build: default, build, list afterwards. Decorative patterns (reeds,
   grooves) may be a second build_steps.
3. **Report after the build:** a short table of bodies (size, position), the defaults chosen, at most 3
   questions. Fix only what the user flags.
4. **Fixes / edits on an existing model -> the `edit-part` skill** (selection, move_faces, stretch, replace_face,
   placing standard parts, refused edits, removing a piece) + `references/fixes.md` for pulls, levelers, pocket
   floors.

## Designing

Combine commands, don't just extrude (user 2026-11-29). Order = assembly order: top -> case -> interior -> base ->
fronts -> construction. mirror_body for left/right pairs (or both boxes in the add_panels), pattern_body for equal
doors / dividers / braces, thin_wall for shells (stone top aprons), add_round / add_chamfer for eased edges, holes
for hardware. Corrections: edit_body.
- **Stone edges stay square** unless the user asks for an edge profile, even when the spec says "eased edge"; plan
  corner radii the drawing dimensions are still modeled (user 2026-12-13).
- **Reference colors** ("add color"): set_color per body; dark wood (walnut, ebony, blackened) = style
  "Black (dull)", light wood = rgb [222, 200, 168] (user 2026-12-21). Defaults used without complaint: cream quartz / stone
  rgb [236, 228, 214], brass metal rgb [201, 162, 74], levelers "Black (dull)", hidden wood subs = light wood
  (2026-12-21).
1. **Inch work: units="in" and EVERY value in inches** (add_panels, sketch_*, extrude, add_round take `units`).
   NEVER convert to mm by hand (2026-12-01: a 0.02 mm slip cost a rebuild).
2. Shaped details = sketch + extrude CUT on the named bodies only: miters (triangle on the front plane, through
   all), pockets (stone top underside), notches. Sketch axes: front plane (x, z), right plane (y, z).
   - `through_all` cuts go ONE way: sketch on a plane OUTSIDE the piece (e.g. right plane past the left end).
   - Back-face recess (framed door back): front plane just behind the panel (offset = |y|), direction "normal"
     (-Y), distance = gap + recess depth.
   - L-section part (shelf + front edge, no seam): add_body, sketch_from_points of the L on the right plane at
     its left end, extrude add the length.
3. Construction the shop needs but nobody showed, decorative fronts, tambours, cuts across bodies, pattern / union
   rules -> **open `references/construction.md`** ("Hidden construction and decorative fronts"); build them as
   defaults and list them.
4. `check_design(expected_size, pairs=[door/side, door/door, door/top ...])`: envelope, reveals (doors +0.125; drawer
   fronts +0.09375 to side / divider panels, +0.125 top / bottom / between),
   overlaps. Every overlap with `checked: "solid"` is REAL - fix it (edit_body / a cut); `box_only_pairs` =
   touching / mitered / multi-piece, fine; only `checked: "bounding box"` may be false (confirm by volume).
5. Capture: iso; add a front view when comparing with a drawing's elevation.

## Verification

1. Every cut: volume change = hand value (triangle prism, pocket).
2. check_design envelope = the overall size; reveals of every door to side / door / divider / top. Read EVERY
   body box to 4 decimals against the hand values (a hand inch -> mm slip shows only there: 56.9367 vs 56.9375).
3. Front capture vs the elevation: exposed strips, gaps, miters, plinth set-back; iso for the top overhang.

## Company standards for modeling (KH; shared with `.knowledge\KH_DE_knowledge.md` - sync: "Keep this skill learning" above)

- Units hang 1/8" off the wall (wall units, TV panels). On glides / levelers: measure from the floor.
- Wall base notch at the back bottom: typical 6" H x 1" D (hotel bases: rubber/vinyl cove 4" H x 1/8"; wood
  3-1/2"-5-1/2" H x 1/2"-3/4"; tall wood 6"-7-1/4" - estimates, the drawing wins).
- Drawer front height = (H - top - plinth - case bottom - gaps) / n; aim for clean fractions (SE's 1/64 rounding,
  8-23/24 -> 8-61/64, is fine).
- **DRAWERS = TWO KH TYPES** (user's library, 2026-12-07). Ask nothing: "drawer" = SIMPLE, "HOST drawer" /
  "HOST standard" = HOST. Each is SIDE MOUNT or UNDER MOUNT x INSET or OVERLAY (default side mount + whatever the
  case uses: overlay for flush-face cases, inset inside a frame). The box is the same in all 4 variants of a type;
  only the front width changes.
  * FRONT 3/4". Box top 1" below the front top, box bottom 3/4" above the front bottom (box H = front H - 1-3/4"),
    centered left/right, fixed to the front's back face.
  * Box W from the opening W: SIDE MOUNT = opening - 1" (1/2" slide each side); UNDER MOUNT = opening - 11/16".
  * INSET front GAPS = Drawers 101 (user 2026-12-13, replaces the 1/8 all-round + top-drawer 3/32 rules):
    3/32" to end / divider panels (left / right; urethane fronts 1/8"), 1/8" between side-by-side drawers with
    no divider, 1/8" horizontal (top, bottom, between stacked fronts). One drawer between panels: W = opening W -
    3/16; n stacked: H = (opening H - (n+1) x 1/8) / n. Tolerance +/- 1/32. Doors keep the 1/8 reveal.
  * OVERLAY front = opening + 1-1/2" (3/4" each side). Library check (12" box): SM 14-1/2, UM 14-3/16.
  * Depth = longest standard slide behind the front (library: SIMPLE 16", HOST 16-3/16").
  * SIMPLE box: sides, front, back 7/16" (11.1 mm; sides full depth, front / back between); bottom 5/32" in a
    1/4" deep groove all round, its underside 1/2" above the box bottom edge. Library: 6-3/4" front, 12 x 16 x 5"
    box.
  * HOST box: sides, front, back 1/2"; bottom 5/32" on 3/8" x 2" RUNNERS full inside depth (one at each side, one
    on the center line), runner underside 1/2" above the box bottom (bottom underside 7/8" up); 4 CORNER BLOCKS =
    45 deg triangles, 2" legs, 3/8" thick, both sides of the center runner at front and back. Library: 5" front,
    16 x 16-3/16 x 3-1/4" box.
  * **BOTTOM PANEL GAP** (user 2026-12-07): a 0.001" gap all round so the bottom stays a separate panel after a
    union (touching faces fuse). Part of every box build, before any union:
    - SIMPLE: a 0.001" SLIT through the bottom thickness, outer edge on the box INSIDE line, 0.001" toward the
      center, cut on DRAWER BOX BOTTOM only. One ring profile (inside rectangle + one 0.001" inside it) if the
      sketch takes two loops, else 4 thin strips overlapping at the corners. The rim stays in the groove.
    - HOST: no cut - bottom 0.002" smaller in W and D (0.001" off each edge, centered).
    - Already united: the same slit on the united body (sketch on the bottom's top face, ring cut through the
      bottom thickness).
    - Check: removed volume = inner perimeter x 0.001" x thickness (SIMPLE example: 2 x (16-1/8 + 15-1/8) x
      0.001 x 5/32 in = 160 mm3).
  * Bodies: DRAWER FRONT, DRAWER BOX SIDE (both, one body), DRAWER BOX FRONT, DRAWER BOX BACK, DRAWER BOX BOTTOM;
    HOST adds DRAWER RUNNER (3, one body) + DRAWER CORNER BLOCK (4, one body: sketch_from_points triangle on the
    top plane + extrude 3/8"). No slides, pulls or joinery.
  * **ALWAYS UNITE each drawer** (user 2026-12-13): after the bottom panel gap, `union` the front + every box body
    into ONE body per drawer named DRAWER (DRAWER 1, 2 ... when several), like the library drawers.
  * Teamcenter library versions exist (one body each): if the user Part Copies one in, place it
    (`edit-part` skill, "Placing a standard part") instead of building.
- **Door FINGER GROOVE** (spec "FINGERPULL" at the door top, no pulls): a COVE R1/2" centered on the door's
  TOP-BACK edge, full door width (1/2" off the top face and the back face; the front 1/4" of the top edge stays).
  Method (worked 2026-12-24): sketch_circle diameter 1" on the right plane (offset 0), center (y, z) = the door's
  back face / top face, extrude cut through_all direction "normal" (+X doors) and a 2nd circle + cut "reverse"
  (-X doors), cut_bodies = the doors. Check: removed = pi x 0.5^2 / 4 x door W per door (user 2026-12-24).
- Drawer fronts in a frame: recessed overlay = 1/4"-3/8" behind the frame face (true inset only when the drawing
  says so). Radius-corner fronts: frame inside radius = front radius + gap, plus a black rail / backer behind the
  curve.
- TV panel with cord space: 1-1/2" face + 1-1/2" french-cleat space = 3" D, 1/8" off the wall, cutout for the TV
  mount; cleats / blocking by others (not modeled).
- **Wall-mount panel / headboard** (user 2026-12-03): 3/4 face + 3/4 END PANELS full depth mitered to the face;
  top + bottom 3/4 full depth, mitered to face AND ends (closed mitered box, no center stile). Method: extend every
  member to the full outer box, then cut each with 45 deg triangle prisms (through all): face/top on the right
  plane, top/end + face/end on front / top planes; 3-way corners come out clean.
  * FRENCH CLEAT = ONE 3/4 board ripped at 45 deg (pair = 3/4 deep, both modeled): headboard cleat under the top
    rail, bevel down to the wall; wall cleat 1" shorter each end. Gap between cleat and face-panel back = SPACER,
    2" wide, thickness = depth left (keep the overall depth; 2" D -> 1/2 spacer).
  * STANDARD WALL CLEAT SHAPE: 3/4 thick, 45 deg bevel on top sloping to the wall, tip cut FLAT 1/4" (section y,z,
    wall at y=0: (-3/4,0) (0,0) (0,2) (-1/2,2-1/2) (-3/4,2-1/2) -> front face 2-1/2" H, wall face 2" H). Leaves a
    small relief void under the headboard cleat tip; the bevels still mate on the 45 deg line. Wall cleat in 3
    pieces (3 x 19" for 76"); cleat spacer in 3 pieces with 4" gaps.
- Hollow wood frame wall 3/4" (1" or 1/2" per project); metal tube walls 1/16, 1/8, 3/16, 1/4, 1/2".
- No long metal subtop: a subtop spanning between bases / legs is WOOD (3/4" default), even when the spec asks
  for "metal structural support as subtop" (user 2026-12-17).
- Thick wood tops (block look, e.g. 6"): HOLLOW closed box, 3/4" walls, veneered, BUTT joints (no miters):
  top + bottom full size, front / back aprons full length between them, ends between the aprons, then ONE body
  (union, named TOP PANEL) + SUPPORT BLOCK (one body): 3/4" vertical cross blocks full inside depth x height,
  3 equally spaced (more on long tops). "Edges eased" stays square. Glides are placed by the user (user 2026-12-21).
- STONE SLAB = 3/4" thick, always (never 1"); a thicker drawn edge = 3/4 slab + built-up (laminated) apron to the
  drawn edge height (user 2026-12-22).
- Stone top on a metal base: a METAL PLATE (1/8" thick first choice for support plates) on top of the base joins the base pieces and connects to the top; a
  SUB PANEL (wood) under the stone sits BETWEEN the legs (in plan); fit both in the drawn top/base reveal, keep
  the overall height (user 2026-12-21).
- Dining tables mostly 30" H (34" stone-top / communal); nightstands ~24" W x 20" D x 27" H (ADA 23" H).

## References (open only when the situation says so)

- `references/reading-drawings.md` - a drawing / PDF is attached: components table, overhangs, member thickness
  from chains, exposed vs hidden members, sections / details, tambour and framed doors, reveals.
- `references/construction.md` - a construction detail the user didn't give (fronts / reveals, inset door pairs,
  drawers, faux panels, built-up / stone tops, stone insets, miters, plinths, levelers, wall-hung units, backs,
  braces, hollow frames, tables, tambours) and hidden construction / decorative fronts.
- `references/fixes.md` - casegoods-only edits (pulls, levelers, pocket floors); every other change to an
  existing model = the `edit-part` skill.

## For the knowledge base

New company standards learned while modeling, waiting to be copied into `.knowledge\KH_DE_knowledge.md` by a
shop-drawing session (one dated line each; the copying session removes them). Empty = nothing waiting.
- Hinge opening takes up space: inset door = 47 mm, full overlay = 29 mm, half overlay = 32 mm (2026-12-16).
- No long metal subtop between bases: use a wood subtop (2026-12-17).
- Metal-wrapped legs = 1/16" metal wrap over a wood core (2026-12-18).
- Thick wood tops = hollow 3/4" veneered box, butt joints, no miters (2026-12-21).
- Stone slab standard thickness = 3/4"; thicker edges are built up (2026-12-22).
- Door finger groove = R1/2" cove on the door's top-back edge, full width (2026-12-24).

# Solid Edge MCP Server

Local stdio MCP server (Python, FastMCP) that drives Siemens Solid Edge 2026 through COM for the Claude desktop app.
Full plan and phases: `../SOLID EDGE MCP PLAN.md`. API study: `docs/object_model.md`, `docs/gotchas.md`, `docs/tool_plan.md`
(paths in this file are relative to `dev/` unless they start with `solid-edge-mcp/`).

## Project layout (restructured 2026-11-30; backup `c:\RYAN\SE MCP backup 2026-11-30 pre-restructure.zip`)

```
SE MCP/
  solid-edge-mcp/          THE SERVER ONLY (shippable): pyproject.toml, README.md, CHANGELOG.md, .venv
    src/solid_edge_mcp/    server.py (entry: python -m solid_edge_mcp), app.py (mcp, worker, INSTRUCTIONS, helpers),
                           tools/ (MCP tools by area), core/ (com_worker, safety, environment, units, paths, util),
                           se/ (Solid Edge operations: part, design, shapes, document, draft, session, ...)
    tests/unit/            pytest, no Solid Edge (`.venv\Scripts\python.exe -m pytest`)
    tests/live/            live-session tests
  dev/                     NEVER shipped: this CLAUDE.md, docs/ (gotchas, history, plans), explore/ (spikes),
                           scripts/ (token_usage, se_connect, close_scratch_docs), archive/, data/ (hole_settings
                           backup), certs/
  .claude/skills/          design knowledge (seating, casegoods)
  _reference/ _sketch/     drawings / designer files (never in git)
```
- **The server is FULLY GENERIC** (user 2026-11-30: "keep the server fully generic, not built for any specific
  purposes"): tools + tool-usage instructions only. No domain rules, trade standards, company names/templates or
  answer formats in the instructions or tool descriptions; domain knowledge and recipes go in `.claude/skills`
  (e.g. cushion recipe = seating `cushion_stations.py` -> generic `profile_loft`). Guard:
  `tests/unit/test_server.py::test_instructions_and_tool_descriptions_are_generic`.
- The package is installed editable in the venv, so every script just does `from solid_edge_mcp... import ...`
  (no sys.path hacks). New tool = add it to the right `tools/<area>.py`; new module in `core/` or `se/`.
- **The server collaborates with the USER'S workspace** (user 2026-11-30): users open their own workspace (own
  CLAUDE.md, standards, skills); server = tools, domain skills = methods + defaults, workspace = company standards
  (precedence: user's words > workspace > skill defaults, written in both skills). Claude Code registration =
  PROJECT scope, `SE MCP\.mcp.json` only (user chose B 2026-11-30: DE sessions don't load the tools; user-scope
  registration was tried and removed; no .mcp.json in solid-edge-mcp\ or Design Engineer). Approval of the
  project server is the USER's action (writing enabledMcpjsonServers was blocked). CLI = the VS Code extension's
  `resources\native-binary\claude.exe` (not on PATH). Plugin = later, for releasing to other users.
  **DECISION (user 2026-11-30): keep SE MCP and the Design Engineer workspace SEPARATE.** SE MCP (server + casegoods
  / seating skills, kept here in `.claude/skills`, NOT moved to user level / plugin) does the DESIGN work; the DE
  workspace (redline / spec / design-helper, Company knowledge) does its own work. Don't merge, don't propose junctions or a
  plugin unless the user asks. Still open (low priority): seating scripts stop importing server internals
  (data-only scripts like cushion_stations.py, or new generic tools; drop their hard-coded Company template).
- Runtime data: `%LOCALAPPDATA%\SolidEdgeMCP\` (env `SE_MCP_DATA`): `logs\server.log`, `logs\actions.log`,
  `hole_settings.json`. Old `solid-edge-mcp\logs\` = pre-restructure copy, delete after the /mcp reconnect.
- Version control: local git repo at `SE MCP\` (branch main, first commit 2026-11-30). Git = Portable Git at
  `C:\Users\tadoan\AppData\Local\Programs\Git\cmd\git.exe` (on the user PATH; older shells need the full path).
  Commit after each finished step. No remote: never push to GitHub without the user's explicit OK (company code;
  drawings never).

## Safety rules (non-negotiable, from the plan)

1. **Never** call Teamcenter/SEEC write operations: check-in, check-out, revise, save to Teamcenter, delete. Read-only TC queries only later, with user approval.
2. **Never save over an existing file.** Writes go to the scratch folder (`C:\SE_MCP_Scratch\`, env `SE_MCP_SCRATCH`) or Save As with a new name.
3. Modeling tools run only on documents the server created, or that the user explicitly marked as scratch.
4. Every tool that changes geometry or properties logs tool name, args, document path and timestamp to `<data>\logs\actions.log`.
5. If unsure whether a call modifies data, treat it as a write and ask the user.

**Two working environments (user rule 2026-11-27)**, defined ONLY in `core/environment.py` (POLICY), enforced by
`core/safety.py` (`require_allowed`, `require_scratch(action=...)`) - both in `solid-edge-mcp/src/solid_edge_mcp/`:
- **ONLINE** = Teamcenter on (SE caption shows "Teamcenter"; unreadable caption -> online). Teamcenter-stored
  templates; new_part keeps the part UNSAVED in memory; write tools modify only unsaved parts new_part created in
  this server process; save / close / file properties / export refused ("saving documents is my responsibility").
- **OFFLINE** = Teamcenter off. Local templates; new_part saves into the scratch folder; write tools change only
  scratch files; save / close / file properties / export available.
- Both: never change Teamcenter files or the user's documents. Session info + every write result report
  `environment`; refusals name the environment that allows the action. Add a new write action = add it to POLICY.

Hard bans found in Phase 0:
- Never access `app.SolidEdgeTCE`, `SEECEvents`, any `*BIDM` method, `RunMacro`, `StartCommand`, `Application.Quit`, or `Documents.Close()` (it closes ALL docs).
- **Never call `PartDocument.Recompute()` at all, not even on scratch parts: it wipes synchronous geometry** (gotchas G29).
- Calls that write even though they sound like reads: `Recompute`, `ComputePhysicalProperties*`, `PhysicalProperties.Update`, `DrawingView.Update/ForceUpdate`, `DraftDocument.UpdateAll`, `PartsList.Update`, `PropertySets/Properties.Save`, `SeekWriteAccess`, `Dirty`/`Status` put. Any of these on a non-scratch doc counts as a write.
- Teamcenter docs report `ReadOnly=False` when checked out. **`ReadOnly` is not a safety signal.** A doc is Teamcenter-managed if its path is under the SEEC cache (`HKCU\Software\Siemens\Solid Edge\Version 226\General\SEEC cache`, currently `%APPDATA%\Siemens\Solid Edge\SEEC`). See `core/safety.py`.
- Exports use `SaveCopyAs` (doesn't re-point the open doc), into scratch only.
- **Never start Solid Edge.** Attach with `GetActiveObject` only. No `Dispatch`/`EnsureDispatch("SolidEdge.Application")`, because that may launch a second instance and trigger a Teamcenter login.
- No generic "run arbitrary COM/Python" tool.

## Environment

- Windows corporate laptop, SSL-inspecting proxy. Use the project venv: `solid-edge-mcp\.venv\Scripts\python.exe` (Python 3.11.4, mcp 2.3.0, pywin32 312, comtypes 1.5.0, pytest 9; solid-edge-mcp installed editable).
- pip 26 in the venv uses the Windows cert store, so plain `pip install` works. If the venv is ever rebuilt with an old pip, bootstrap with `--cert dev\certs\windows-ca-bundle.pem` (exported Windows root/CA certs). Never disable SSL or use `--trusted-host`.
- Solid Edge 2026 (v226, build 226.00.07.004) at `C:\Solid Edge 2026\`. Type libraries are in `Program\*.tlb`. makepy cache is in `%TEMP%\gen_py\3.11` (regenerated at worker start).
- The SolidWorks translator is installed (`Program\SW.dll`, `SW2SE.exe`, `SWDataMigration.exe`): SE opens .sldprt /
  .sldasm. The server has NO open/import tool yet (2026-11-28); a designer STEP feeds `seating/scripts` directly.
- Templates: `C:\Solid Edge 2026\Template\`; company ones are in `Template\Company\` (CompanyPart.par, CompanyAssembly.asm, CompanyDraft.dft). **No default template: the user chooses each time** (`new_part` without a template returns the list).
- User works interactively in the same SE session (synchronous parts, Teamcenter). Resolve docs by `FullName` per job; never assume the active doc is stable.
- `SESDK.chm` not available yet (user waiting on Siemens Support Center access). Verify API behavior empirically on scratch docs.

## Architecture

- `core/com_worker.py`: the one STA thread that owns all COM. Tools call `await worker.run(fn)`, where `fn(app)` returns **plain Python data only**; COM objects never leave the thread. Busy HRESULTs are retried only for read jobs (`retry_busy=False` for writes). Proposed: an OLE message filter (SDK recommendation) so writes survive busy too.
- `core/units.py`: the only place for mm/deg ↔ m/rad conversion. Tool args and returns use mm, deg, kg, with units in field names (`length_mm`).
- `se/session.py`: read-only session/document queries. `core/safety.py`: TC detection, scratch enforcement, action log. `core/paths.py`: data folder.
- `app.py`: `_run` (read jobs), `_write` (write jobs: logged, never retried), `_scratch_doc` (environment rules).
- Out-params in pywin32: pure `[out]` scalars come back as a tuple with no args passed. `[in,out] SAFEARRAY` args must be seeded (`body.GetRange([0.0]*3, [0.0]*3)`).

## Working style

- Work phase by phase. **Stop at the end of each phase**, summarize, and wait for the user's OK.
- Small, verifiable steps. Run against the live Solid Edge session and show the output.
- When a COM call fails, show the raw error (HRESULT + message) before trying a fix.
- Clear, boring code. Type hints. Docstrings on every MCP tool (Claude reads them).
- Exploration scripts go in `dev/explore/`; live-session tests in `solid-edge-mcp/tests/live/`; tests without
  Solid Edge in `solid-edge-mcp/tests/unit/` (run them after every server change).

## Status (short; full log + every past decision: `docs/history.md`, read it only when a detail is needed)

- **The server is still under construction, NOT ready** (user 2026-11-24). Report tools as built/tested, never the
  server as done/ready. Sharing with others = later (portable Python folder; plan in history.md).
- Phases 0-5 done: read tools, scratch writes, ONLINE/OFFLINE environments, multi-body synchronous modeling, panels,
  edit_body, check_design, measure_bodies, holes + hole settings, planes, mirror, pattern, revolve/loft/sweep,
  chamfer, thin_wall, split_at smooth lofts. Tool list = `tools/` / README. API findings = `docs/gotchas.md`.
- Server changes need a **/mcp reconnect** (= restart: parts created before can't be changed any more).
  0.2.0 is loaded (reconnected 2026-11-30). OFFLINE regression 2026-11-30 all pass: live_hollow 13/13,
  live_shape_tools 8/8 (after an SE restart, G39), live_phase3 14/14, live_design_tools 15/15,
  live_measure_reply 5/5. Known bug: delete_body on multi-feature loft bodies (G30).
- **Current phase: learn to MODEL and DESIGN.** Design knowledge lives in the skills
  `c:\RYAN\SE MCP\.claude\skills\` (seating done v1; casegoods later) - ONLY there, never in the Design Engineer
  workspace. Update the skill with every design lesson.
- Seating tests: MODEL lounge chair v13 ACCEPTED (reference model); GR-100 sleeper sofa built + drawing
  (awaiting review). 2026-11-28: sofa builders `seating/scripts/sofa_kit.py` (spec JSON -> whole sofa, ~45 s;
  GR-100 rebuilt to 0.01"); MODEL sleeper sofa BLIND build from the PDF (`specs/MODEL.json`,
  `C:\SE_MCP_Scratch\20261128_150229_MODEL Sleeper Sofa.par`, 15 bodies) within 0.25" of the designer STEP
  except the back cushion (compare_step.py); user: "well done". MODEL armless lounge chair BLIND build
  (`seating/scripts/example_MODEL.py`, `C:\SE_MCP_Scratch\20261128_151905_MODEL Lounge Chair.par`, 16 bodies,
  13 s) within ~0.3" of the STEP; cross rails corrected with edit_body; G33 (spline-round volumes lie, left/back
  named views fail). User review: junction wrong, "too stiff", and it is 3 parts (seat cushion, back cushion,
  end frame) -> replaced in the same part (`example_MODEL.py --replace <part>`), 17 bodies. Then "cushions need
  smooth curve surfaces, too flat and edge" -> cushions re-made as side-to-side lofts with crown + pillow ends
  (`example_MODEL_cushions.py`, affine scaling, one loft each). Then user: "try subdivision, rectangular shape" ->
  cushions = subdivision soft boxes (pitched seat, leaning back; `example_MODEL_subd.py`), checked against the
  PDF's 3 views with `compare_views.py` (on the lines). Then user: back cushion overhang/gap + end-frame gaps ->
  v5 cushions = side-to-side lofts of the re-traced profiles (both round into the corner crease, back down to the
  frame bottom, tight 1" end closure touching the end frames, graded stations). USER: "good. this is better now".
  v6 (user: "the front is not a straight edge, it's curve and lean backward"): seat + end-frame fronts re-traced
  on a 6x drawing zoom -> convex leaning fronts, waterfall top 0.5" lower, end-frame seat edge 0.4" lower.
  v7 (user: "it was good before the fix. what is this trench?"): the cushions' flat side faces (k_min 0.8 plateau)
  showed above the lowered end frames as a channel -> smooth closure, k_min 0.55 (side face below the frame top).
  USER 2026-11-28: "the result is good" -> MODEL v7 ACCEPTED.
- RESTRUCTURE 2026-11-28 (user: per-piece Python "not very optimized" -> "do the restructure"): new server tools
  `sketch_profile`, `profile_body`, `cushion_loft`, `add_rod` (math in `se/shapes.py`, no shapely); a piece = ONE
  JSON spec of tool calls run by `seating/scripts/build_piece.py` (`--only` = in-part correction, delete-first);
  verified by rebuilding MODEL's 17 bodies identically (25 s). Claude Code needs a /mcp reconnect for the tools.
- GENERIC ONLY (user 2026-11-28: "we shouldn't keep any specific sofa/seating model design ... I'm teaching you
  through practical projects ... learn from them and improve them"): all piece specs, per-piece scripts, the MODEL
  case study and the per-piece proportion table were DELETED from the skill; lessons rewritten as generic rules in
  `seating/references/design-rules.md`; SKILL.md rewritten generic; `tests/live_shape_tools.py` uses a synthetic
  fixture (8/8). Specs for a project are temporary work files, never kept in the skill.
  MODEL desk chair 2026-11-28 (blind, base not modeled, user: "1 piece"): ONE body SHELL from the drawing's three
  silhouettes - new generic method `sections_kit.three_view_sections` + `points_anchored` + pillow tips (9 lofts to
  clean: ripples -> anchors, crease wrinkles -> crease anchor, side slot -> bowed plan + tips); silhouettes on the
  drawing lines in all 3 views; `C:\SE_MCP_Scratch\20261128_170332_MODEL Desk Chair.par`. Review: wings "rectangular
  flat" -> V14 = bolster cross-section at every depth (from the designer STEP front sections), leaning rear U,
  smooth_outline rounding. User: "use surfacing tools / collaborate with solid tools" -> HYBRID test part
  `C:\SE_MCP_Scratch\20261128_182117_surf_skin_fresh.par`: BlueSurf skin (2 sections + 5 keypoint guides) split a
  lofted blank -> SHELL with a 1-face seating surface; rim round only 4 mm so far (gotchas G35, explore/surf_lib.py).
  User: "still not close to the sketch" (one smooth skin = bucket) -> V15 TAILORED-PANEL shell
  `C:\SE_MCP_Scratch\20261128_224157_MODEL V15.par`: SHELL = three-view BLANK - CAVITY, cavity = box minus 4
  BlueSurf panel surfaces (seat, wings, back face) via synchronous Subtracts (gotchas G36) -> crisp seams on the
  designer's cusps, back dish on the designer's; rounds 6-7 mm (explore/v15_build.py, v15_edges.py).
  User's SolidWorks workflow (3-view sketches -> 3D guides -> surfaces -> stitch -> solid) recorded in the skill.
  User on V15: "overall shape looks good, finish not as expected" -> NEXT (approved): rebuild with that workflow -
  read the designer's patch layout from the SolidWorks STEP, spike CrossCurves / tangent bounded surfaces /
  stitch-to-solid, then build (V15 shapes = targets). 2026-11-29: patch layout read (design-rules sec 1/3) and every
  API step proven (gotchas G37: cross curves, guided / tangent bounded patches, stitch -> solid, Intersect auto-trim
  -> solid); shell build waiting for the user's go. PAUSED 2026-11-29 (user: casegoods today).
- CASEGOODS 2026-11-29: credenza PARTNO blind build (`C:\SE_MCP_Scratch\20261129_195102_PARTNO
  Credenza.par`, envelope 106 x 18 x 36 exact). User feedback applied (center plinths, latch gaps, one back panel,
  sectional braces, semi-circle tambour doors) -> USER: "good job". Skill `.claude/skills/casegoods` holds the lessons;
  gotchas G37 (surface network), G38 (pattern links: API Break impossible -> pattern_body now one feature per copy,
  copies independently deletable; needs /mcp reconnect).
  Surfacing is still explore-only: no server tools yet (make them once the method is accepted).
  Next (user): try other methods (surfacing) as a learning spike in a separate test part. Remaining learning STEP: MODEL counter stool. **Designer STEP files are learning aids only**: real projects come with a drawing/concept and
  no STEP - build blind from the drawing first, then compare with the STEP, keep the lessons (proportions,
  construction, method choice) in the skill.

## Standing user rules (still in force)

Process
- Two stages: THINKING (ask the user to set effort MEDIUM) -> one short design sheet, <= 3 questions, defaults
  stated, user says go; DESIGNING (ask for EXTRA HIGH) -> build fast, show the first complete version early,
  polish only on feedback.
- Send the body/panel list (sizes, positions, assumptions, construction) for OK before building.
- NO per-piece Python and NO stored piece designs (user 2026-11-28): build each piece from its drawing with the
  generic tools (direct tool calls, or a temporary spec run by build_piece.py); after each project distil the
  lessons into generic rules / methods / tools and improve them; new code only for a genuinely new method.
- ONE part file per drawing; never a new file for a correction (fix with edit_body). Build with add_panels,
  correct with edit_body, verify with check_design. Always synchronous; ordered parts are never used.
- Center on X = 0 (Y = 0 if front/back symmetric), bottom at Z = 0; mirror on the default planes.
- Body names: logical (LEFT SIDE, TOP, DRAWER 1 FRONT); names from the drawing/BOM when given.
- Scratch files are disposable (the user clears `C:\SE_MCP_Scratch`): keep everything needed to rebuild in the project.
- Camera: no automatic zoom (AUTO_FIT off). Full-view capture_view with fit=true is fine for studying results.
- The user likes to watch builds live. SE lags: close scratch docs after tests.
- Drawings are done manually by the user; don't propose automated drawing creation unless asked (GR-100 draft was
  on request). Never polish hidden/tangent edges - the user's hand work.
- Don't ask for SESDK.chm again; verify API on scratch docs.

Design (casegoods)
- Model only what the views show; account for every outline in every view; read sections for how parts meet.
- Thicknesses / reveals / base heights = named parameters (I propose, the user adjusts). Construction: I suggest.
- Drawers: front + simple box. Fronts 1/8" from case edges and other fronts - only where a moving front could hit
  something; a front covering a panel edge with nothing beyond runs flush. Fronts cover case edges.
- Hollow wood frame wall 3/4" (1" or 1/2" per project); metal tube wall 1/16, 1/8, 3/16, 1/4, 1/2".
- Modeling method is my choice (add_panel for plain boxes, sketch + extrude for shaped parts).

Design (seating / upholstery)
- Improvise within the design intent; no knife edges, flat caps, facets or edgy corners; hunt them myself in full
  views before presenting (the user checks tiny details on purpose).
- Use and combine surfacing / subdivision methods; failures while learning are OK.

Cancelled / dropped (don't build or propose): tilted-box add_panel angle, per-body properties, batch export,
tapped holes / threads, extrude thin-wall option, ordered/hybrid parts, BlueSurf 3+ sections, Extend surface
(API limit), Thinwalls.Add with open faces (crashes SE). On hold: read-only Teamcenter queries.

## mcp 2.x notes (installed 2.3.0)

- FastMCP was renamed: `from mcp.server.mcpserver import MCPServer, Image`. `mcp.server.fastmcp` raises on import.
- `ToolError` is in `mcp.server.mcpserver.exceptions`; `ToolAnnotations(read_only_hint=...)` is in `mcp.types` (snake_case).
- Client-side result fields are snake_case (`init.server_info`, `res.is_error`).
- In-process `mcp.call_tool()` raises `ToolError`; over stdio the client gets `is_error=True`.

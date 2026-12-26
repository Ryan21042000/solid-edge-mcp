# Solid Edge MCP Server

Local stdio MCP server (Python, FastMCP) that drives Siemens Solid Edge 2026 through COM for the Claude desktop app.
API study: `docs/object_model.md`, `docs/gotchas.md`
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
  _reference/ _sketch/     drawings / designer files (never in git)
```
- **The server is FULLY GENERIC** (user 2026-11-30: "keep the server fully generic, not built for any specific
  purposes"): tools + tool-usage instructions only. No domain rules, trade standards, company names/templates or
  answer formats in the instructions or tool descriptions; domain knowledge and recipes go in the USER'S workspace
  skills (e.g. cushion recipe = seating `cushion_stations.py` -> generic `profile_loft`). Guard:
  `tests/unit/test_server.py::test_instructions_and_tool_descriptions_are_generic`.
- The package is installed editable in the venv, so every script just does `from solid_edge_mcp... import ...`
  (no sys.path hacks). New tool = add it to the right `tools/<area>.py`; new module in `core/` or `se/`.
- **SKILLS WORK MOVED to its own workspace (user 2026-12-24): `C:\RYAN\kh-design-engineer`** = KH Design Engineer, public GitHub repo,
  release 1.0: KH Standards on top + the KH editions of casegoods, edit-part, drawings, drawing-check, shop-drawing, docs-review; its own
  `CLAUDE.md`, and design, plan, tests and handoff in its `dev/`. Don't develop skills here. `SE MCP\skills` (next point) = the OLD
  set, frozen: the installer still ships it and the user's panel still reads it, until the user switches. Only the panel's lessons in it
  are committed here ("Panel lessons <date>"); the KH workspace copies them over. Its tests use `installer\workspace_setup.py`,
  `dev\scripts\measure_chat.py` (find_claude), `addin\SeChatAddIn\SkillStore.cs` + `ClaudeSession.cs` (SystemNote), the tool files
  and `skills\`: a rename here breaks them there.
- **Design skills = `SE MCP\skills\` (user decision 2026-12-10, replaces the 2026-11-30 "skills in Design
  Engineer" rule):** casegoods, seating, drawings, `/measure`, render_pages.py, the design log and the modeling
  rules (its CLAUDE.md) moved from Design Engineer into this subfolder, its OWN workspace (open it in VS Code for
  design / skill sessions; `.mcp.json` = the INSTALLED server since 1.0.5, was the dev venv). Planned: shipped in the installer as pre-built skills
  (user: "these skills are not used by the dev workspace, they are used by the server"). **Since 2026-12-11 `skills/` is TRACKED in this
  public repo (user: "just push skills to github. it's nothing confidential anymore")**; its old local git history
  is in `c:\RYAN\SE MCP backup 2026-12-11 skills-git.zip`. The company-data rule still holds for the rest of
  the repo (server, tests, dev docs). The SERVER code / instructions stay fully
  generic (guard test unchanged). This dev workspace never loads them (they are in `skills\.claude`). Design
  Engineer = shop drawings only now (no solid-edge server).
- **Shareable setup (2026-12-07, for IT):** root `README.md` (front door) + `Install.cmd` (double-click; runs `installer/setup.ps1 -Ask`: workspace folder picker, panel y/N, silent per-user Python 3.11.9 install if missing, signature checked; venv, pip bootstrap via the
  Windows certs, unit tests, writes / merges `.mcp.json`, `-Workspace`, `-AddIn`; tested on a fresh copy). **Installer .exe (2026-12-08, Inno Setup 7.1.1 at `%LOCALAPPDATA%\Programs\Inno Setup 7`):** `installer\build_exe.ps1` -> `dist\SolidEdgeMCP-Setup-<ver>.exe` (21 MB). PRIVATE offline Python (user 2026-12-08): python.org 3.11.9 embeddable zip in `build\bundle\python`, `python311._pth` + `import site` (pywin32 .pth), server + mcp + pywin32 by the venv's `pip --target`; server runs as `python.exe -s -m solid_edge_mcp` (`-s`: the embeddable build would otherwise load the user's `%APPDATA%\Python\Python311` packages). Per user in `%LOCALAPPDATA%\Programs\Solid Edge MCP`; workspace page, chatpanel task (prebuilt panel), `/WORKSPACE=` for silent; setup.ps1 sees `<app>\python` and only self-checks; uninstall unregisters the panel only if it installed it. Tested: silent install 12 s with no Python on PATH, stdio 76 tools, uninstall; wizard clicks, panel task and a PC without Python not yet.
  `.mcp.json` is GENERATED now (untracked, gitignored). Add-in 0.9.1: no personal paths - workspace from env
  SE_CHAT_CWD > `<data>\panel_workspace.txt` (register.ps1 -Workspace; ours = Design Engineer) > Documents\Solid
  Edge Claude. **Add-in 0.9.2 INSTALLED 2026-12-07:** PDF attachments (picker / paste / drop, 3 per message; saved
  in `<data>\attachments` 14 days, `--add-dir`; inline document block if <= 5 MB / 30 pages and the chat's inline
  total <= 12 MB / 60 pages, else path only + a hint naming a Python with pypdfium2 / pypdf: Read's pages option
  needs pdftoppm, missing here) and ALL Bash / PowerShell allowed in the panel (user: "approve once for all"; also
  in DE settings.local.json). Tested with a console harness (scratch `pdftest`) + WebView2 page test. **VERIFIED in
  Solid Edge 2026-12-07 (user: "worked great")**: a 2-page drawing PDF went inline, Claude called allow_editing
  itself, one stretch + check_design, reply in ~43 s, no Allow cards (the 0.9.0 session before had 6 Bash cards).
- Registration: project `.mcp.json` in BOTH workspaces (SE MCP for live tests, `SE MCP\skills` for design work;
  Design Engineer has none since 2026-12-10);
  the user approves each once (writing enabledMcpjsonServers myself was blocked). User-scope registration was
  tried and removed. CLI = the VS Code extension's `resources\native-binary\claude.exe` (not on PATH).
- OPEN (before any release): (a) 2026-11-30: `sofa_kit.py`, `loft_sections.py`, `cushion_stations.py` are now
  DATA ONLY (write build_steps steps files; build_piece.py retired). DONE 2026-11-30: `subd_kit.py` is data only
  too (server 0.5.0 subdivision tools; sofa_kit emits the cushion rows as soft_block steps); (b) DONE 2026-11-30: live_shape_tools uses build_steps with its
  own fixed fixture (9/9); (c) RUNTIME OPTIMIZATION (user 2026-11-30): `docs/optimization_plan.md` - steps 1-4
  done (0.4.0); next: re-measure a real build, then step 5 with the surfacing work.
- SE add-in DROPPED (user 2026-12-01: little value without Claude embedded; a chat panel would need an API key /
  Agent SDK). Release later, if ever = portable folder or a Claude Code plugin (memory se-addin-plan keeps notes).
- Runtime data: `%LOCALAPPDATA%\SolidEdgeMCP\` (env `SE_MCP_DATA`): `logs\server.log`, `logs\actions.log`,
  `hole_settings.json`. Old `solid-edge-mcp\logs\` = pre-restructure copy, delete after the /mcp reconnect.
- **KH Vibe = second working folder (user 2026-12-18: "collab with the KH_Vibe workspace")**:
  `c:\RYAN\Py Projects\KH_Vibe` (the user's KH DE Helper app + the kh-vibe MCP connector) is open beside SE MCP
  (VS Code multi-root + `.claude\settings.local.json` additionalDirectories). Before editing there, read ITS
  `CLAUDE.md` and follow its rules (surgical changes, real data in OneDrive never touched, test on copies, own
  HISTORY.md / releases). The connector (`kh_vibe\mcp\`) runs from source: a change is live in the next new chat.
  Own git repo (origin = GitHub KH_Vibe, NO auto-push): commit there separately, push only when the user says.
  Cross-project change (e.g. a kh-vibe tool + the SE skills' kh-vibe recipe) = one commit in each repo.
- Version control: local git repo at `SE MCP\` (branch main, first commit 2026-11-30). Git = Portable Git at
  `C:\Users\tadoan\AppData\Local\Programs\Git\cmd\git.exe` (on the user PATH; older shells need the full path).
  Commit after each finished step. **Branches (user 2026-12-18):** small fixes / docs / handoffs go straight on
  main; a BIGGER or risky piece of work (a new update, new tools, a rewrite - e.g. mesh_to_design) starts on its
  own branch (`git switch -c <short-name>`, e.g. `mesh-to-design`), main stays the working released version;
  merge into main (`git switch main; git merge --no-ff <branch>`) only when done + tested and the user OKs it,
  then delete the branch (local + `git push origin --delete <branch>`); a failed attempt = delete the branch.
  Releases / exe builds are made from main only. **The version number goes up only when the user says so** (2026-12-17 "we are
  not hitting the 1.1.0 yet", 2026-12-23 "update the current version. don't go up yet"): otherwise renew the current release
  under its number (old exe kept in `dist`, tag moved, asset replaced, notes say "renewed"). Backup remote `origin` = PRIVATE GitHub repo
  https://github.com/Ryan21042000/solid-edge-mcp (first push 2026-12-04, user's request). **Auto-push
  (user 2026-12-06; every branch since 2026-12-18): `.git\hooks\post-commit` pushes each commit to origin on its
  own branch** (not versioned; a failed push keeps the commit, push later). So never commit company data: drawings, part numbers, template / company names
  (company policy, 2026-12-06). **The repo is PUBLIC (seen 2026-12-09; user: "public is fine" when publishing
  0.17.0)** - code, history and release downloads are visible to anyone, so the no-company-data rule matters even more. **History SCRUBBED 2026-12-08 (user request; git-filter-repo,
  force-pushed main + tags; backup bundle in `c:\RYAN\SE MCP backup 2026-12-08 pre-scrub\`, never push it):**
  tracked files use placeholders (CompanyPart / CompanyDraft / CompanyDimStyle, `Template\Company\`, PARTNO,
  MODEL); the real names are in `dev/local/company.md` (gitignored, loaded by the root CLAUDE.md); live tests read
  templates from `tests/live/local_templates.json` (gitignored). Write new docs / tests that way. Pushing from this tool's shell needs
  `$env:GCM_INTERACTIVE='auto'` (the shell sets `never`); the GitHub login is cached in Git Credential Manager.

## Safety rules (non-negotiable, from the plan)

1. **Never** call Teamcenter/SEEC write operations: check-in, check-out, revise, save to Teamcenter, delete. Read-only TC queries only later, with user approval.
   **Teamcenter save + close CANCELLED (user 2026-12-11, same day it was asked: "abort the close or saving the
   document. search and open is all good").** Rule 1 stands as written; open_from_teamcenter (read-only) is the
   whole Teamcenter integration.
2. **Never save over an existing file.** Writes go to the scratch folder (`C:\SE_MCP_Scratch\`, env `SE_MCP_SCRATCH`) or Save As with a new name.
3. Modeling tools run only on documents the server created, or that the user explicitly marked as scratch.
   **User decision 2026-12-01 (chat panel): also ANY part that has never been saved** (no file: a new part the user
   opened). Saved files and Teamcenter files stay off-limits (`safety.is_unsaved_part`).
   **User decision 2026-12-02 (server 0.8.0): ONLINE, a saved / Teamcenter part (checked out, not read-only) may be
   modified after the user's explicit yes** = `allow_editing(confirm="EDIT SAVED PARTS", document=...)`. **Since
   2026-12-04 (0.9.1, user: "only ask once for the current session") ONE yes per Solid Edge session** covers every
   checked-out saved part in every chat until Solid Edge closes (grant file `<data>\edit_grant.json` tied to the SE
   process id + start time; `safety.edit_grant`); each write still refuses read-only / non-part docs. In memory,
   "modify" only. The server still never saves, checks in / out or revises.
   **User decision 2026-12-07 (server 0.10.1 / 0.11.0, add-in 0.9.0): "when I ask the server to do something, that means I
   allow it" - the user's request to change a saved part IS the yes**: Claude calls allow_editing itself (no
   question, no panel card); never on its own initiative. The skills workspace allows all `mcp__solid-edge` tools.
   **User decision 2026-12-08 (server 0.13.0, "I grant you the permission to execute on TC saved files"): DRAWINGS
   follow the same rules** - never-saved drafts are writable; saved checked-out Teamcenter drawings under the same
   allow_editing grant (add_drawing_views). Never saved / checked in / revised.
   **User decisions 2026-12-09 (drawing tools round 3, list OK'd): (a) set_drawing_properties may write a
   drawing's properties IN MEMORY while ONLINE (set_file_property stays refused online); (b) place_block may READ
   a block library .dft, Teamcenter's local cached copy included (file only read, mtime unchanged). Detail
   dimensions (add_dimension / edit_dimension) are back in scope (the 12/4 cancel is lifted by the OK'd list).**
4. Every tool that changes geometry or properties logs tool name, args, document path and timestamp to `<data>\logs\actions.log`.
5. If unsure whether a call modifies data, treat it as a write and ask the user.

**Two working environments (user rule 2026-11-27)**, defined ONLY in `core/environment.py` (POLICY), enforced by
`core/safety.py` (`require_allowed`, `require_scratch(action=...)`) - both in `solid-edge-mcp/src/solid_edge_mcp/`:
- **ONLINE** = Teamcenter on (SE caption shows "Teamcenter"; unreadable caption -> online). Teamcenter-stored
  templates; new_part keeps the part UNSAVED in memory; write tools modify only unsaved parts new_part created in
  this server process; save / close / file properties / export refused ("saving documents is my responsibility").
- **OFFLINE** = Teamcenter off. Local templates; new_part saves into the scratch folder; write tools change only
  scratch files; save / close / file properties / export available.
- Both: never change Teamcenter files or the user's documents without permission (only allow_editing, online). Session info + every write result report
  `environment`; refusals name the environment that allows the action. Add a new write action = add it to POLICY.

Hard bans found in Phase 0:
- Never access `app.SolidEdgeTCE` (EXCEPT `se/tc_open.py`, 0.19.0: only GetTeamCenterMode, GetPDMCachePath,
  DoesTeamCenterFileExists, GetListOfFilesFromTeamcenterServer, DownladDocumentsFromServerWithOptions;
  `tests/unit/test_tc_guard.py`), `SEECEvents`, any `*BIDM` method, `RunMacro`, `StartCommand`, `Application.Quit`, or `Documents.Close()` (it closes ALL docs).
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
  .sldasm. Server: `open_3d_file` (branch shape-copy, 2026-12-25).
- Templates: `C:\Solid Edge 2026\Template\`; company ones are in `Template\Company\` (CompanyPart.par, CompanyAssembly.asm, CompanyDraft.dft). **Default template = CompanyPart** (user rule 2026-12-01; was "user chooses each time"); the rule lives in the
  skills workspace (`skills\CLAUDE.md` + casegoods skill), never in the server (`new_part` without a template still
  returns the list). Live tests here use CompanyPart too.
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
  0.4.0 is loaded (reconnected 2026-11-30 evening): timing (elapsed_s, calls.log), build_steps (refs, steps_file,
  optional, only), show_sketches, 2 mm sketch_profile spacing (G42); 54 tools; live_build_steps 10/10. OFFLINE regression 2026-11-30 all pass: live_hollow 13/13,
  live_shape_tools 8/8 (after an SE restart, G39), live_phase3 14/14, live_design_tools 15/15,
  live_measure_reply 5/5. Known bug: delete_body on multi-feature loft bodies (G30).
  After that (not yet reconnected at the time): show_bodies (55 tools), OLE message filter (G44). ONLINE regression
  2026-11-30 (TC on, in-process with these): live_online 30/30 incl. build_steps + thin_wall + show_bodies online
  and refusals on a foreign unsaved part.
  **0.6.0 loaded (reconnected 2026-11-30 late): 69 tools** = + subdivision (0.5.0: subd_start / subd_loop_cut /
  subd_move / subd_crease / subd_finish / soft_block) + surfacing (0.6.0: curve_3d, cross_curve, surface_patch,
  extrude_surface, skin_surface, surfaces_to_solid, cut_with_surface, list_surfaces). Regression 2026-11-30:
  ONLINE live_online 30/30, live_subdivision 15/15, live_surfacing 8/8; OFFLINE live_subdivision 15/15,
  live_surfacing 8/8, live_build_steps 10/10, live_hollow 13/13, live_shape_tools 9/9, live_phase3 14/14,
  live_design_tools 15/15, live_measure_reply 5/5. 2026-12-01 MODEL V16 test (DE): 70 write calls / 8.2 min
  (V15: 311 / 17 min), 5 server issues PARKED in gotchas G45. User then PARKED SEATING ("seatings/sofas are
  complicated"): the DE seating skill is marked UNDER CONSTRUCTION / NOT AVAILABLE; work continues on other items.
  **0.6.1 LOADED (reconnected 2026-12-01, verified on Part8: box_only_pairs 4, 1 real overlap, 0.38 s):** check_design real solid overlaps per piece
  (G46), build_steps summaries keep surface_id + clearer log line; unit 47 pass, live_online 30/30 in-process.
  Casegoods runs 2026-12-01 (DE, no-planning workflow): PARTNO 9 min, PARTNO 1.5 min, PARTNO 3.4 min.
  **0.7.0 LOADED (reconnected 2026-12-01): 72 tools** = + move_faces (the Steering
  Wheel, se/steering.py, G48); live_move_faces 10/10 offline. Add-in 0.4.0 installed 2026-12-01 (docked EdgeBar +
  start-screen window).
  **0.9.1 2026-12-04: allow_editing once per Solid Edge session (all saved parts, all chats); get_session_info
  saved_part_editing; unit 56 pass; live check of the grant against the running SE (temp grant file) OK; not yet
  tried on a real checked-out part. Loaded by the panel chats since the SE restart 2026-12-04 (first grant used
  13:19, PARTNO). Add-in 0.8.2 INSTALLED 2026-12-04 (card = the one question; title "Solid Edge Helper Agent"; start
  screen = "dev by Ryan (version)" / model / Teamcenter on-off). Tool guide: `docs\SE MCP Tool Guide.xlsx`,
  regenerate with `scripts\tool_guide.py` (system Python, openpyxl) after tool changes.**
  **0.10.0 2026-12-04: 75 tools = + stretch (whole-part resize in one call = the user's box-select + Steering
  Wheel drag per end, video 2026-12-04; one SyncLinearMove across bodies, G50). Trigger: a panel chat resized a
  76" headboard to 64" face by face (26 calls, 4 min, a piece blew up to 43" tall in between). live_stretch 10/10
  online, unit 67 pass. NOT YET LOADED (new panel chat / /mcp reconnect).**
  **FULL REGRESSION 0.10.0, 2026-12-04 (code on disk, in-process): unit 67 pass; ONLINE 8 tests 96/96 (live_online
  27, units 3, move_faces 12, replace_face 12, selection 9, stretch 10, subdivision 15, surfacing 8) + stdio smoke
  (75 tools); OFFLINE 30 tests 300/302 - the only 2 fails are live_fit_view's "already fitted" checks, obsolete
  since AUTO_FIT is off by user rule (test kept as is). The user switches Teamcenter on/off (no allowed API).**
  **0.11.0 2026-12-07: 76 tools = + union (combine bodies into one, Model.Unions.Add option 2, G53); live_union 13/13
  online; unit 67 pass; 0.10.1 = the user's request is the permission (allow_editing without a question). Add-in
  0.9.0 (skill tick boxes, no allow_editing card) INSTALLED 2026-12-07; server 0.11.0 LOADED (/mcp reconnect
  2026-12-07).**
  **FULL REGRESSION 0.11.0, 2026-12-07 (in-process): unit 67 pass; ONLINE 9 tests 109/109 (live_online 27, units 3,
  move_faces 12, replace_face 12, selection 9, stretch 10, subdivision 15, surfacing 8, union 13) + stdio smoke (76
  tools); OFFLINE 31 tests 313/315 - only the 2 obsolete live_fit_view "already fitted" checks fail (AUTO_FIT off).**
  **0.12.0 2026-12-08 (speed plan, `docs/specs/2026-12-08-speed-and-sketch-panels-design.md`): 76 tools; every
  write result carries `bodies_now` (no list_bodies between edits); add_panel(s) = sketch + extrude, the Box
  command is never used (G54). Tool loading: keep tool search (all tools up front / alwaysLoad cost +40-100 %).
  Measure with `scripts/measure_chat.py` (results `docs/specs/2026-12-08-speed-measurements.md`): build prompt
  0.72 -> 0.44 USD; the rest is Claude's thinking. DE side (uncommitted, backups beside the workspace): casegoods
  split into core + references, few-calls build rule, core 22.5 -> 16.4 KB, fixes.md without check_changes.
  REGRESSION 2026-12-08 (in-process): unit 75; ONLINE 10 tests all pass except live_online 28/29 (an unsaved
  measurement part was open = environment) + stdio 76 tools; OFFLINE 33 tests all pass except the 2 obsolete
  live_fit_view checks. NOT YET LOADED: new panel chat / /mcp reconnect. Exe 0.12.0 on GitHub Release v0.12.0
  (38 MB): the private Python also carries pypdfium2 / pillow / numpy for the user's drawing scripts (casegoods
  runs them with `%LOCALAPPDATA%\Programs\Solid Edge MCP\python\python.exe -I`; copied into this PC's install
  too). LATER (user 2026-12-08, "when we work on it"): seating skill still names the system Python and needs
  shapely - add shapely to the bundle then.**
  **0.13.0 2026-12-08 (drawing tools; spec `docs/specs/2026-12-08-drawing-tools-design.md`, plan
  `archive/plans/2026-12-08-drawing-tools.md`): 78 tools = + new_drawing (draft for a saved part that has none, part
  linked) + add_drawing_views (top / front / right + shaded dimetric, scaled to FIT THE PAGE - user: no standard
  scales; free area beside the title block and clear of tables, G55). Default template CompanyDraft = the user's
  workspace rule (DE), not the server. live_drawing 8/8 ONLINE; unit 108; stdio 78. NOT YET: grant path on a
  saved TC drawing, offline run; NOT YET LOADED (/mcp reconnect / new panel chat).**
  **0.14.0 2026-12-08 (user: "organize the views nice and neat", hidden edges off, "put on some dimensions"):
  79 tools = + add_drawing_dimensions (overall W / H on the front, D on the right / top view; style, text_scale,
  round_off per call - the user's standard style / 1.5 / 1/64 lives in DE, not the server; dims on model views
  stay DRIVEN, G57). add_drawing_views: spare room spread evenly (0.13.1), dimetric nudged halfway to the top-right
  corner, hidden edges OFF by default (hidden_edges option; G56: both member flags toggled, twice). live_drawing
  14/14 ONLINE; unit 124. NOT YET LOADED.**
  **0.15.0 2026-12-09 (drawing views round 2; spec `docs/specs/2026-12-09-drawing-views-design.md`, plan
  `archive/plans/2026-12-09-drawing-views.md`, G58): 83 tools = + add_section_view, add_detail_view (finds room:
  slide, then shrink keeping the gaps; plan first, all or nothing), set_view_bodies (per-view body hide, part
  untouched), add_component_views (new sheet, chosen bodies). live_drawing_views 24/24 ONLINE on the user's open
  saved TC drawing (everything deleted again, user's views unmoved, never saved); unit 174; fresh final review
  fixed (slide bounds, aligned sections, checked cut-line removal). NOT YET LOADED (/mcp reconnect / new panel
  chat). Exe 0.15.0 = GitHub PRE-RELEASE v0.15.0 (2026-12-09; REST API + the Git Credential Manager token).
  GitHub CLI 2.106.1 installed 2026-12-09 (portable, `%LOCALAPPDATA%\Programs\GitHub CLIin`, user PATH; older
  shells need the full path); releases via `gh release create` after the user's `gh auth login`. Next: sub-project 2 (information: title-block properties, tables, notes, callouts), then 3 (reorganize
  + DE drawings skill; the user offered to demonstrate how they place / label sections).**
  **0.16.0 2026-12-09 (user: check models in wireframe, hide bodies to see inside): capture_view display
  (shaded / wireframe / hidden_lines; sketches hidden for edge shots) + hide_bodies / show_only for one shot,
  all restored (G61); live_capture_display 11/11 ONLINE; unit 181.**
  **0.17.0 2026-12-09: 84 tools = + report_issue (reports in `<data>
eports`, never in dev docs: a panel chat had
  appended its bug report to gotchas.md); get_session_info server_version; FIX delete_body = DeleteEntities([Body])
  (merged bodies grew before; shared features kept for the other bodies; undo if not clean) and extrude cut
  E_POINTER = clear "removes no material" (G60). Chat panel 0.10.0 (built, NOT INSTALLED while SE runs): start
  screen shows the SERVER version, Account menu "Report a problem" = zip of reports + logs on the Desktop.
  ONLINE regression 2026-12-09: delete_body 9/9, cut_miss 4/4, capture_display 11/11, online 26/28 (2 = the user's
  saved part open with the edit grant; test now skips that refusal check), units, move_faces, replace_face,
  selection, stretch, subdivision, surfacing, union, bodies_now all pass; unit 183; stdio OK.
  2026-12-09 after SE closed: panel 0.10.0 INSTALLED (register.ps1); exe 0.17.0 built (38.2 MB) and installed here
  silently with /TASKS=chatpanel (19 s, exit 0; private Python = server 0.17.0; panel lookup reads v0.17.0 from the
  panel workspace = Documents\Solid Edge Claude, which uses the INSTALLED server). GitHub PRE-RELEASE v0.17.0
  published with `gh` (title, CHANGELOG notes, exe 38.2 MB, sha256 checked). Not yet checked inside SE:
  start-screen version, Report button.**
  **0.18.0 2026-12-09 (drawing tools round 3 = EDITING; spec `docs/specs/2026-12-09-drawing-edit-tools-design.md`,
  plan `archive/plans/2026-12-09-drawing-edit-tools.md`, G62): 98 tools = + add_drawing_view, edit_drawing_view,
  add_dimension, edit_dimension, add_annotation, add_center_lines, place_block, draw_2d, edit_sheets,
  set_table_cells, set_drawing_properties, capture_drawing, move_drawing_items, delete_drawing_items;
  get_draft_info include=[...] (item ids "<kind>:<key>"). CORE FIX: the COM worker no longer re-runs a WRITE job
  after 0x80010108 (it did: a delete ran twice). live_drawing_edit 50/50 ONLINE (own unsaved test draft of the
  user's saved part, closed unsaved; other drawings checked unchanged); unit 264; stdio 98; final review fixed. NOT YET LOADED (/mcp
  reconnect / new panel chat); exe not built.**
  **0.9.0 2026-12-03: 74 tools = + replace_face (Replace Face: extend / trim a face up to another body's face or a
  plane, G49); live_replace_face 12/12 online. Loaded 2026-12-04.**
  **0.8.1 2026-12-02: move_faces at=[x,y,z] (hole / inner face without a selection); live_move_faces 12/12
  offline.** Panel steering test 2026-12-02 (0.8.0): 10/10 steps exact, the hole needed the user's selection.
  **0.8.0 written 2026-12-02, NOT YET LOADED (needs /mcp reconnect / new panel chat): 73 tools** = + allow_editing
  (edit saved / Teamcenter parts after the user's yes); unit 53 pass; not live-tested on a Teamcenter part yet.
  Add-in 0.8.0 built (not installed while SE runs): header logo/name removed, images (attach / paste / drop, 5 max,
  scaled to 1568 px), allow_editing Allow / Deny card.
  **0.6.3 written 2026-12-01, NOT YET LOADED (needs /mcp reconnect): 71 tools** = + get_selection, check_changes,
  changed_outside_server on writes (se/selection.py, se/watch.py); live_selection 9/9 online.
  0.6.2 (loaded + online regression 2026-12-01: live_online 27/27, units 3/3, subdivision 15/15, surfacing 8/8):
  sketch_rectangle / sketch_circle /
  sketch_from_points / extrude / add_round take `units` with plain arg names (old *_mm names rejected);
  mirror_body / pattern_body settle a volume mismatch with exact shell sums (G47: Body.Volume approximate on
  sweeps / lofts; Shell.Volume 20 s on a loft, so never by default). live_units 3/3.
  **Panel 0.11.0 2026-12-10 (user: "login with their own account, no need to link with vscode"): own sign-in via
  CLAUDE_CONFIG_DIR = `<data>\claude` (first use copies user MCP servers + workspace chats, never the sign-in);
  INSTALLED. 0.11.1 (sign-in steps on the page) built, NOT INSTALLED (SE open); exe 0.18.0 has 0.11.0, rebuild.
  OPEN ISSUE: free Claude accounts can't use the panel (Claude Code needs a paid plan / API billing); desktop app
  can't be embedded; proposals waiting for OK: `docs/specs/2026-12-10-panel-sign-in-plans.md`.**
  **2026-12-11: GitHub PRE-RELEASE v0.18.0 published (exe 38.3 MB = server 0.18.0, 98 tools + panel 0.12.0 +
  WORKSPACE_GUIDE.md).** Panel 0.12.0: Account menu > Workspace > Change folder (panel_workspace.txt, copies the
  solid-edge .mcp.json entry, new chat; chats listed per workspace) + FIX reopened chats read the transcript from
  the panel's config folder. Built, NOT INSTALLED here (SE was open; register.ps1 / the exe after SE closes).
  **2026-12-11 later: PRE-RELEASE v0.18.1 published** = server 0.18.1 (automatic problem log: every failed /
  refused call -> `<data>\logs\problems.log`; report_issue appends there, no more reports\*.md) + panel 0.12.1
  (report counts logged problems; sign-in page points free accounts to the desktop app) + installer option
  "Use with the Claude desktop app" (setup.ps1 -Desktop / -RemoveDesktop; tested on throwaway config files only).
  Unit 268. Not installed here yet (SE open).
  **0.19.0 2026-12-11: 99 tools = + open_from_teamcenter (read-only open by item ID, latest revision, fresh
  download; plan `archive/plans/2026-12-09-open-from-teamcenter.md`); SolidEdgeTCE allowlist only in se/tc_open.py
  (test_tc_guard.py). Unit 290. LOADED (/mcp reconnect 2026-12-11); live_tc_open 5/5 on a part item (read-only, 28.6 s); drafts /
  assemblies untried.
  Teamcenter save / close: CANCELLED (user 2026-12-11).**
  **0.19.1 / 0.20.0 2026-12-11 (drawing tables / stone page with the user): 100 tools = + edit_callout_text;
  set_table_cells redraws (Table.Update) + \n -> \r\n; tables report sheet / origin_mm / on_sheet; annotations
  source_text; G64. Unit 297. Live on the user's unsaved test draft (in-process). NOT YET LOADED.**
  **0.20.1 2026-12-13: FIX capture_drawing fits the paper (FitEx igFitSheet; STONE sheet was cropped) + block
  scale = ScaleFactor (Scale() RESIZES), G65; unit 299. GitHub PRE-RELEASE v0.20.1 (exe 38.3 MB); INSTALLED
  here 12/13 (server only, panel 0.12.2 kept). Week of 12/14: measuring plan `docs/plans/2026-12-14-measuring-plan.md`, version frozen.**
  **Panel 0.13.0 2026-12-13 (built, NOT INSTALLED: needs SE closed): usage log `<data>\usage\turns.jsonl` + Account >
  Usage page with charts; `scripts/panel_usage.py` (weekly record), `scripts/measure_chat.py --task T0-T5 --model`.**
  **1.0.0 2026-12-13 = FIRST OFFICIAL RELEASE (user: "release the first official version, hide all the
  pre-release"): 125 tools = + the remaining synchronous Part commands (plan `archive/plans/2026-12-13-part-commands.md`,
  G66-G74; subtract / intersect / split_body, face edits, align_faces, materials / colors, measure, coordinate
  systems / attributes, sketch_shape, slot / groove / variable round, revolve / copy surface) + scale_body fix.
  All live tests OFFLINE on scratch parts; online not run for these. Unit 299. Earlier pre-releases -> drafts.
  INSTALLED here 2026-12-13 (silent, exit 0; private Python = 1.0.0, 125 tools) + chat panel 0.13.0 (/TASKS=chatpanel).**
  **Panel 0.14.0 2026-12-15 (user: build it before the other updates): floating chat window on the MAIN window only,
  toggled by a macro button (SeChatToggle.exe in C:\SE_AddIn); hides when a file opens (chat goes on docked), back
  when the last file closes; plan `archive/plans/2026-12-15-floating-chat-window.md`. + Usage page totals / hover / tokens. INSTALLED here 2026-12-15 (register.ps1); not yet tried inside SE.**
  **1.0.1 2026-12-15: GitHub release v1.0.1 = Latest (exe 38.4 MB, sha256 4bb604d6..., rebuilt with qat_button.ps1, tag moved to 1331926) = capture_drawing sheet on a
  Dirty saved drawing + attach / toggle_construction fixes + chat panel 0.14.0. Installed here: panel only.**
  **1.0.2 2026-12-17: GitHub release v1.0.2 = Latest (exe 38.4 MB, sha256 7375ba53...; a v1.1.0 release was published and deleted the same day, user: "we are not hitting the 1.1.0 yet") = dimension look options (arrows / text_position / extension_align / extension_gap, G75), title block refresh (G76), add_drawing_views dimension_room_mm + model= relink, sketch_profile exact=true + wrong-side cut warning (G77), set_table_cells delete_rows; chat panel 0.14.1 = CommandPolicy (only the skills' own scripts, no code files; user: "all the coding things should be done by the author/developer team") + web lookups. Live tests online on own test parts / drafts. NOT INSTALLED here (the user installs it); panel policy not yet tried inside SE.**
  **1.0.3 2026-12-17: 126 tools = + trace_outline (spec `docs/specs/2026-12-17-trace-outline-design.md`): a closed
  free-form outline from a drawing (PDF vector / scanned, PNG / JPG) -> points for sketch_from_points(smooth=true);
  package `trace/` (numpy / pillow / pypdfium2, no COM, in a thread). Unit 332; the six spike drawings re-run
  through it (pebbles, kidney, rotated metal top, stone scan, leather top with its hidden dashed end). Exe 1.0.3
  = GitHub release v1.0.3, Latest (38.4 MB, sha256 44b79cfa...); INSTALLED here 2026-12-17 (silent, /TASKS=desktop: server + desktop app;
  panel 0.14.1 kept; the desktop app's leftover processes ended first, user OK).**
  **Branch `skill-upgrade` 2026-12-18 (plan `docs/plans/2026-12-21-skill-upgrade.md`, test week of 12/21): panel 0.16.0 =
  timer in minutes + Claude's thinking summary as a collapsed "Thinking" line (`showThinkingSummaries` in
  panel_settings.json; without it the CLI returns empty thinking) + usage limits from the CLI's rate_limit_event (pill
  "5 h 22% · week 75%", a note in the chat at 80 % / 90 % / used up, once per window). INSTALLED 2026-12-18. Skills rewritten as recipes the same day (`docs/specs/2026-12-21-step-breakdown.md`"Done");
  test in the panel next week, then rerun `scripts/step_breakdown.py` and compare.**
  **2026-12-21: `skill-upgrade` MERGED into main (user; branch deleted). Old skills = tag `skills-before-upgrade`
  (main f58f7ee) + `c:\RYAN\SE MCP backup 2026-12-21 skills-before-upgrade.zip`. Day 1 of the new skills: same
  "model to match spec" job $9.18 / 24.8 min -> $3.46 / 9.2 min. Friday 12/25: full comparison, then exe 1.0.4 +
  the "learn from the user's manual edits" upgrade (plan 2026-12-21-skill-upgrade.md).**
  **1.0.4 2026-12-22: GitHub release v1.0.4 = Latest (exe 38.7 MB, sha256 5eb4bb49...; server 1.0.4 + panel 0.17.0): get_draft_info `sheet=` / `find=`,
  place_block by body / several / library list (G78), clearer `measure` text, panel 0.17.0 = effort per skill (`effort:`
  in SKILL.md, no prompt-cache cost, measured; a panel pick other than medium wins through CLAUDE_CODE_EFFORT_LEVEL) +
  big-PDF hint = the exact render_pages.py command. Unit 342. NOT INSTALLED here (the user installs it). Model per task
  type: open, waits for the Friday comparison.**
  **1.0.5 2026-12-22: GitHub release v1.0.5 = Latest (exe 38.7 MB, sha256 64033b8c...; server 1.0.5, 128 tools + panel 0.17.1),
  INSTALLED here 2026-12-22 by the user (per user). = + mirror_part (opposite-handed unit, the
  user's video; drawings recipe R7; G79) + add_drawing_view links a second model + sheet tabs redrawn after add / move (G80) +
  blank sheet pictures retried. live_mirror_part 3/3 online; one Solid Edge crash earlier that day, cause not proven: live tests
  only with the user's work saved. + read_pdf (package `pdf/`, G81: comments word for word, text, page
  pictures; no COM) + one lock for all PDFium use; skills use it first with the old way as fallback; panel 0.17.1 = big-PDF
  hint names read_pdf. Unit 367; read_pdf not yet tried in the panel: compare PDF rounds per job afterwards.**
  **1.0.5 RENEWED 2026-12-23 UNDER THE SAME NUMBER (user: "Merge and update the current version. don't go up yet"; first built as
  1.0.6, never published): merged into main (863a139), branch deleted; GitHub release v1.0.5 = Latest, exe 38.8 MB, sha256 6d3ab64d...,
  tag moved f513a34 -> 863a139. The file of 12/22 is kept: `dist\SolidEdgeMCP-Setup-1.0.5-2026-12-22.exe` (sha256 64033b8c...).**
  User's list: the exe asks for an
  ADMINISTRATOR (IT involvement), every user gets a first-run scan, the setup puts the skills into the workspace, Claude can
  install it for a user, skill rules always name the KH template. Program in `C:\Program Files\Solid Edge MCP`; the user's part
  (`installer\setup.ps1`: workspace, `workspace_setup.py` = 7 skills + rules, `setup_check.py` = scan -> `<data>\setup_report.txt`)
  runs as the user who STARTED the exe (ExecAsOriginalUser), or from Start menu > Set up Claude for Solid Edge. `/CURRENTUSER` =
  per-user install without admin (this PC). Shared design rules moved from `skills\CLAUDE.md` to `skills\.claude\rules\design.md`
  (Claude Code loads it by itself, checked with the CLI; it ignores CLAUDE.md inside a session scratchpad: test elsewhere).
  `workspace_setup.py` never writes into `SE MCP\skills`. FIX: template names without extension (`KH_Draft`) were refused.
  **A colleague pasted only the GitHub link into Claude Code (12/22):** the README's top note now sends that Claude to INSTALL.md
  "Steps for Claude". FIX: `Install.cmd` without a keyboard (started by Claude) lost the workspace and still said "finished".
  Scan also: Solid Edge < 2025, Claude Code inside the desktop app (its Code tab reads the workspace), note blocks (`company.json`).
  Same number twice = Settings > Apps marks the new one "(all users)", the scan names the old one to remove. INSTALL.md rewritten:
  designers first, developers' part last.
  Unit 387; setup.ps1 run from the built files (install / update / failure). NOT tested: the exe with a real administrator prompt,
  uninstall, panel registration from Program Files. SmartScreen here = Block without "Run anyway": IT must sign / approve the exe
  (request text in `dev/local/`); never work around it.
- Design work runs in the panel on `SE MCP\skills` (the old set, until the switch to KH Design Engineer): modeling is
  SELF-CONTAINED in its `casegoods` / `seating` / `drawings` skills; learning log in
  `dev\docs\solid_edge_design_log.md` (local only, not in git). Here: build the tools those sessions ask for.
- **`read-shape` MERGED into main 2026-12-24 (user OK; branch deleted; not released, version still 1.0.5) (user: "this is a very important tool in the future"): 130 tools = + read_shape (reverse
  engineering: exact layers / turned / taper / holes / rounds from the faces, volume self-check, steps file) + compare_shapes;
  true arcs [a, b, bulge] in sketch_from_points / revolve (G82). Geometry in `se/shape_geom.py`, COM in `se/shape_read.py`. Unit
  407; read-only on a real 31-body part: all complete. `live_read_shape.py` 10/10 online. NOT YET: release.**
  **Same branch, same day (user: "try using the Show Only option"): bodies / sketches for capture_view, show_bodies and
  show_sketches are switched behind a paused screen (`safety.screen_paused`) = one redraw, looks like Show Only; Solid Edge's own
  ShowOnly takes only features and hides planes too (G83). live_capture_display 17/17 online, unit 424. Open: modeling in a part
  that is not the active document fails with a bare 0x80004005 (G85).**
- **Branch `shape-copy` 2026-12-25 (contains `panel-lessons`; user: "imitate the ability of the 3D Build artifact ... on this
  server", "we will merge after everything is OK"): 133 tools = + open_3d_file, recreate_shape, spline_surface** (spec
  `docs/specs/2026-12-25-exact-shape-copy-design.md`, G87-G92): a 3D file or any body -> native editable geometry + a comparison that
  proves it; too sculpted = copied exactly and reported. Unit 574. Live OFFLINE: 18 practice parts, 37 real files. NOT YET: Teamcenter
  on, merge, release. **SEATING IS ON AGAIN (user 2026-12-25): next branch, padded blocks from crowned faces (`se/crown.py`,
  `se/dome.py`), then the seating skill in the KH workspace.**
- **Branch `seating` 2026-12-25/26 (contains `shape-copy`; user: "I want real design work inside of SE instead of using third party
  software"): 140 tools = + section_outlines (cuts through a mesh or body -> outlines as numbers, `se/section.py`, G99), soft_block rebuilt with crowned faces, dome_face, pad_face, add_bar, section_body, cut_boxes, measure_drawing;
  recreate_shape also turns MESH bodies (Blender) into real geometry** (`se/mesh_faces.py`, `mesh_grid.py`, `mesh_copy.py`; crowns
  `se/crown.py`, `dome.py`, `pads.py`; bars `se/bars.py`; `trace/measure.py`). G93 - G98. add_panels about 6x faster, subtract cuts with
  all tools at once; 12/26: whole builds twice as fast (DelayCompute while a tool in `app.DELAYED` works, `part.only_new`; a new tool goes on
  that list only after its bodies were compared with a plain build). Practice (scratch parts, never in git): 2 chairs, 15 casegoods and 12 seats built from the drawing alone, each compared
  with the real model; copies by read-shape. Everything OFFLINE: Teamcenter on = not tried. **The seating skill = `seating/` in the KH
  workspace, branch `ryan/seating` (merge there: next week, user). It needs the release after 1.0.5.**
- **1.1.0 2026-12-26 (user: "build and publish new server version"): `seating` (with `shape-copy` and `panel-lessons`) merged into main; 140 tools;
  SEATING = a new feature, STILL UNDER DEVELOPMENT (say so everywhere it is shown; not in the tool descriptions). Unit 1253; live tests offline +
  the online rules as a stand-in (`environment.from_caption` patched); Teamcenter really on = still to do. The KH seating skill comes later.**
- **Branch `subdivision` 2026-12-26 (user: "master the subdivision modelling on a new branch"; NOT released, version stays 1.1.0): 144 tools = +
  subd_points / subd_place / subd_edit / subd_fit, more start cages (sheet, cylinder, torus, bar along a path), shells with a thickness (G100); writes into
  a part behind an open drawing (`core/front.py`, G85); break line on existing callouts (G86). Login rule: the server never handles a Teamcenter login
  or password (guard test); Claude tests only on the TEST server, reading its name first. Unit 1290, live offline; ONLINE round 2026-12-26 (Teamcenter really on, user's OK): online 27/27,
  union 13, subdivision 11, surfacing 8, subd_numbers 14, soft_shapes 12, read_shape 10, tc_open 5 (two parts), window 11, dimension_look 10, mirror_part 3,
  drawing_edit 49/50 (the one = the test part's broken top edge). Found: caption behind the real mode (G101, fixed). Not run online: drawing_views, new_drawing.
  NOT YET: merge (user 12/26: "dont need to merge by now"), release. Fewer faces on soft bodies + matte colors: G104. **145 tools = + import_mesh** (a Blender .obj -> native named bodies, G102; live offline 5/5;
  plan `docs/plans/2026-12-26-mesh-file-to-bodies.md`). **146 tools = + add_seam** (seams / piping, G107); bodies from a cage become normal ones before a cut,
  hole, union or copy (G106: a new cutting tool goes into `cage_bodies.TOOLS`); recreate_shape: eased wood frames as real steps (G105). Unit 1,427.**
- **Branch `panel-lessons` 2026-12-24: server instructions 11,767 -> 3,399 characters (Claude Code passes on only 4,096, G84;
  keep them below, details go in the tool descriptions), a clear error for a part that is not active (G85), callout break line
  on by default + edit_body puts the part back after a refusal (G86). Unit 438. NOT YET: live check, merge, release.**

## Standing user rules (server development; the DESIGN rules live in `skills\CLAUDE.md`)

- Scratch files are disposable (the user clears `C:\SE_MCP_Scratch`). SE lags: close scratch docs after tests.
- Camera: no automatic zoom (AUTO_FIT off) - the user watches builds live.
- Always synchronous parts; ordered parts are never used.
- Don't ask for SESDK.chm again; verify API on scratch docs.

Cancelled / dropped (don't build or propose): tilted-box add_panel angle, per-body properties, batch export,
tapped holes / threads, extrude thin-wall option, build sketch / "sketch first" preview (build_steps preview=true +
panel popup with chat box; user 2026-12-18 after trying it: "drop sketch-first entirely"; branch `build-sketch`
deleted 2026-12-22 on the user's request, last commit e2c1a19, never merged; panel 0.15.0 installed for the test -> replace it with 0.16.0 (no preview) once SE
is closed; 0.14.1 backup in `<data>\addin_backup_0.14.1`), ordered/hybrid parts, BlueSurf 3+ sections, Extend surface
(API limit), Thinwalls.Add with open faces (crashes SE), a part_copy tool / Teamcenter library search (user 2026-12-04: the user pulls standard parts in with Part Copy, the server only places them; G51), Teamcenter save / close of finished work (user 2026-12-11; read-only open stays), drawing DETAIL-dimension tools (user 2026-12-04; G52; drawing CREATION + standard views came back 2026-12-08
as new_drawing / add_drawing_views, OVERALL dimensions as add_drawing_dimensions on the user's request). On hold: read-only Teamcenter queries.

## mcp 2.x notes (installed 2.3.0)

- FastMCP was renamed: `from mcp.server.mcpserver import MCPServer, Image`. `mcp.server.fastmcp` raises on import.
- `ToolError` is in `mcp.server.mcpserver.exceptions`; `ToolAnnotations(read_only_hint=...)` is in `mcp.types` (snake_case).
- Client-side result fields are snake_case (`init.server_info`, `res.is_error`).
- In-process `mcp.call_tool()` raises `ToolError`; over stdio the client gets `is_error=True`.

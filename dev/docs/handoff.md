# Handoff: speed work, sketch panels, skill split, drawing libraries in the exe (as of 2026-12-08)

## 1. The goal
"Push the limit of this server to the max" (user). Agreed order:
1. Speed: tool search, skill reading, list_bodies round trips - DONE.
2. Panels by sketch + extrude instead of the Box command - DONE.
3. Drafting - ON HOLD, the user will describe the scope ("I'll talk about it later").
4. Assemblies + deeper Teamcenter - LAST; needs a safety-rule review first.
Seating / sofas on hold. The server stays generic (tools only) and is still under construction: never call it done.

## 2. Current state
- **Server 0.12.0** (code on disk, 76 tools, 75 unit tests). Every write result carries `bodies_now`;
  add_panel(s) = sketch + extrude (G54). NOT YET LOADED in this workspace (`/mcp` reconnect) - panel chats load it
  on a new chat.
- **Regression 2026-12-08, all pass** except known items: ONLINE 10 tests (live_online 28/29: an unsaved
  measurement part was open = environment), OFFLINE 33 tests (2 obsolete live_fit_view checks, AUTO_FIT off),
  stdio smoke 76 tools.
- **Exe** `dist\SolidEdgeMCP-Setup-0.12.0.exe` (38.1 MB) on GitHub pre-release v0.12.0 (replaced once today: the
  first upload, 21 MB, had no drawing libraries). Private Python carries pypdfium2 5.15.0 / pillow 12.2.0 /
  numpy 2.4.6 for the user's drawing scripts. NOT installed anywhere from the exe yet.
- **This PC's installed copy** (`%LOCALAPPDATA%\Programs\Solid Edge MCP`): the three libraries copied in by hand;
  drawing_read.py output identical to the system Python; server there reports 0.12.0 / 76 tools.
- **Chat panel add-in** unchanged at 0.9.2 (its start screen shows the PANEL version, not the server's).
- **Design Engineer** (casegoods skill): split + few-calls rule + shorter core + learning rule + relative paths.
  Untested in a real panel chat: whether Claude actually writes a lesson into the skill when corrected.
- **Git:** SE MCP main, last commit 6ca707a, pushed (auto-push hook). Design Engineer (local only, no remote):
  a01c22b; the user's own uncommitted changes there (seating, redline deleted, `.knowledge`, `skills-off/`) were
  left alone on purpose.

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/se/watch.py`: `remember()` returns the snapshot; `shape_bodies_now()`
  (mm / in, cap 60 bodies). `app.py` `_write` adds `bodies_now`; `tools/batch.py` adds it once per build_steps.
- `solid-edge-mcp/src/solid_edge_mcp/se/part.py` `add_panel`: ring of 4 corners -> profile on the top plane at z
  -> `AddFiniteExtrudedProtrusion`.
- `solid-edge-mcp/tests/live/live_bodies_now.py` (6 checks; passes CompanyPart template in both environments).
- `installer/build_exe.ps1`: now also pip-installs the drawing libraries and checks they import.
- `dev/scripts/measure_chat.py` (panel-like chat timing), `dev/scripts/tool_sizes.py` (tool text sizes).
- `dev/docs/specs/2026-12-08-speed-and-sketch-panels-design.md` (design), `dev/docs/plans/2026-12-08-speed-and-sketch-panels.md`
  (plan), `dev/docs/specs/2026-12-08-speed-measurements.md` (every run + readings).
- `C:\RYAN\Design Engineer\.claude\skills\casegoods\SKILL.md` (core, 17.6 KB) + `references/` (`fixes.md`,
  `construction.md`, `reading-drawings.md`). Design Engineer `CLAUDE.md`: knowledge-base sync rule.
- Backups beside Design Engineer: `... backup 2026-12-08 pre-skill-split`, `pre-core-shorten`, `pre-learning-rule`.

## 4. What changed (this session)
- Server 0.12.0: bodies_now; sketch panels; CHANGELOG, version, tool guide, dev/CLAUDE.md status.
- Casegoods skill: core + references split (option A: company standards stay in the core); ONE add_panels + ONE
  build_steps per build, no per-body progress; wording pass 22.5 -> 16.4 KB with four contradictions settled;
  fixes.md: no check_changes before an edit; "Keep this skill learning" (when / where / how, dated rules, "Skill
  updated" line, "For the knowledge base" hand-off); paths via `<workspace>` / the skill's Base directory;
  drawing scripts run with `%LOCALAPPDATA%\Programs\Solid Edge MCP\python\python.exe -I`.
- Measurements: build prompt 0.72 -> 0.43-0.44 USD, 39 s -> 33-37 s, 4 SE calls; edit prompt 4 calls / 0.62 USD.
  The remaining time is Claude's thinking (~16 s before the first SE call).
- Releases: v0.11.1 (for the colleague), v0.12.0 (exe with drawing libraries).
- Memories: close my own unsaved test parts online without saving (per doc, never saved / TC files);
  no hardcoded workspace paths.

## 5. What failed and why (don't retry)
- **`ENABLE_TOOL_SEARCH=false`** (all tools up front): ~2x cost. **`.mcp.json` `"alwaysLoad": true`**: +40-70 %
  cost. Tool search stays; `.mcp.json` restored.
- **measure_chat.py with `BUN_INSPECT` inherited** from the IDE shell: the CLI dies at once (debugger port in use).
  The script pops it.
- **A single measurement run**: cold prompt cache doubles cost and adds ~13 s (run `short-core` discarded); runs
  swing +-4 s. Compare several runs.
- **The shorter core pointing clearly at fixes.md** surfaced an old "check_changes before a fix" rule (edit got
  slower) - fixed in fixes.md; watch for other stale rules in references when the core changes.
- **live_bodies_now online with template=None**: online new_part without a template only lists templates.
- **GitHub release body via shell quoting** -> "Problems parsing JSON": write JSON to a file, `--data-binary @file`;
  parse API answers with Python, not grep.
- Online the server refuses close_scratch (by design); close test parts with per-document `doc.Close(False)`,
  never `Documents.Close()`.

## 6. Next step
1. User: `/mcp` reconnect here (or a new panel chat) to load 0.12.0; try a real casegoods request in the panel and
   correct something, to see the skill write a dated lesson + "Skill updated" line.
2. User: give the colleague the v0.12.0 exe (repo is private: access or send the file). When reinstalling on this
   PC, don't pick `C:\RYAN\Design Engineer` as the workspace and leave the panel unticked (it would replace the dev
   setup / `.mcp.json`).
3. User: describe the drafting scope; Claude then brainstorms -> design -> plan before any code.
4. Later, Claude with the user: assemblies + deeper Teamcenter, starting with a safety-rule review.
5. Later (when seating resumes): add shapely to the exe bundle and point the seating skill at the bundled Python.
6. Still open from before: Solid Edge 2025 test device run (`install` = 225, no `install_warning`).

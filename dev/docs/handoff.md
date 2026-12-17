# Handoff: 1.0.2 released (dimension look, exact sketches, table rows, panel can't code) (as of 2026-12-17)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking (memory `no-confidentiality-checks`).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code or the chat panel inside Solid Edge, plus the design /
documentation skills in `SE MCP\skills`. Build the tools the panel chats ask for (`problems.log`, `report_issue`).
Week of 12/14: measuring (`dev/docs/plans/2026-12-14-measuring-plan.md`). Never call the server done / ready.

## 2. Current state
- **1.0.2 = GitHub release v1.0.2, Latest** (`dist\SolidEdgeMCP-Setup-1.0.2.exe`, 38.4 MB, sha256 7375ba53...,
  125 tools, chat panel 0.14.1). A v1.0.1-style v1.1.0 was published and DELETED the same day (user: "we are not
  hitting the 1.1.0 yet") - keep version bumps small.
- **NOT installed here: the user installs it himself** (user 2026-12-17). Installed private Python is still 1.0.0;
  the panel chats run THAT server (3 `python.exe -s -m solid_edge_mcp` processes from
  `%LOCALAPPDATA%\Programs\Solid Edge MCP` were running) - so the panel only gets the new tools after the install.
- Live-tested ONLINE on my own unsaved test parts / drafts (closed unsaved; the user's 5147A15DXX.par / .dft untouched):
  `live_dimension_look` 10/10, `live_sketch_exact` 4/4, `live_table_rows` 8/8. Unit 308.
- Untested: the panel CommandPolicy inside Solid Edge (ask rule "Bash"/"PowerShell" -> can_use_tool -> auto
  allow / deny; only tested as a C# unit via Add-Type + the CLI deny rule `Edit(//**/*.py)`); title block refresh
  by eye; `dimension_room_mm` layout by eye.
- Git: last commit a52c4b4 (plans cleanup) + this handoff; pushed by the post-commit hook. Left alone: the user's /
  panel skill edits (`skills/...` M files), `skills/.reference docs/`, the SOW .docx in the root.

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/se/draft_dims.py` - `_look` / `look_of` / `check_look` (dimension look, G75).
- `se/draft_dimension.py`, `tools/drawing_edit.py`, `tools/drawings.py` - the look options on add / edit / overall dims.
- `se/draft_sheets.py` - `set_properties` refresh (G76); `set_table_cells` delete_rows + `_restore_row`.
- `se/draft.py` - `relink` / `pick_link(app)`, `add_views(dimension_room_mm)`; `se/draft_layout.py` `inset`.
- `se/sketch_exact.py` - exact lines + arcs; `se/part.py` `_PROFILE_AREA`, `_check_cut_side` (G77).
- `addin/SeChatAddIn/CommandPolicy.cs` (new) + `ClaudeSession.cs` - panel command policy, deny rules, SystemNote.
- `skills/.claude/skills/drawings/references/dimensions.md` (look via the options), `edit-part/SKILL.md` (exact cut).
- Tests: `tests/live/live_dimension_look.py`, `live_sketch_exact.py`, `live_table_rows.py`; unit `test_sketch_exact.py`.
- `dev/docs/gotchas.md` G75-G77; spikes `dev/explore/exact_cut_side.py`, `exact_tangent_cut.py`, `table_rows_spike.py`.

## 4. What changed (this session)
- Read the panel log: a chat had written + run its own COM scripts (dimension look) past the server's checks.
  User: "all the coding things should be done by the author/developer team" -> panel 0.14.1 CommandPolicy (memory
  `panel-no-coding`).
- New: dimension look options; title block refresh; add_drawing_views room for dims + model= relink;
  sketch_profile exact=true + extrude wrong-side warning; set_table_cells delete_rows (the panel had said it can't).
- Released 1.0.2; finished plans moved to `dev/archive/plans/`.
- User rule: ask before live Solid Edge tests while the user works in it.

## 5. What failed and why (ruled out)
- In-process `mcp.call_tool` hangs without `worker.start()` (looked like Solid Edge being busy).
- Cut with an outline ending EXACTLY on the body's faces (corner arc tangent to both faces) = wrong side / 0x80004005;
  `ExtrudedCutout.Delete()` on a sync part does NOT bring material back -> no automatic redo, only the warning.
  Working recipe: outline ~0.5 mm past the faces.
- `Write(...)` deny rules don't match file checks in Claude Code: use `Edit(//**/*.ext)` (covers Write too).
- Running the installer while panel chats use the installed Python: not done (it replaces `{app}\python`).
- PowerShell `Set-Content -Encoding utf8` adds a BOM to .py files; write with `[IO.File]::WriteAllText`.

## 6. Next step
1. **User:** close Solid Edge, run `SolidEdgeMCP-Setup-1.0.2.exe` with the chat panel ticked.
2. **User:** in a new panel chat: a skill script still runs (drawing PDF read), anything else is blocked; ask it to
   restyle the dimensions on 5147A15DXX.dft with the new options; check the title block refresh.
3. **Claude:** fix what step 2 finds (`C:\SE_AddIn\addin.log` lines "command allowed / denied").
4. **Open:** ellipse edge pick for add_dimension (needs a saved oval part open, e.g. 5147A07DXX - ask the user
   first); `mesh_to_design` postponed (user); measuring week, then the skill upgrade (week of 12/21).

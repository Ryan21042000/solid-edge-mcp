# Handoff: panel-lessons waits for its live check; free-form shapes are being built on shape-copy (as of 2026-12-25, 09:45)

**TWO SESSIONS SHARE THIS FOLDER.** "Claude 3D build availability" works on branch `shape-copy` with uncommitted files. Check
ListAgents and `git status` first. Don't switch branches, stash or commit its files while it runs.

Skills work: own workspace `C:\RYAN\kh-design-engineer`, handoff in its `dev\docs\handoff.md`. Company names here are placeholders
(real ones: `dev/local/company.md`). Never commit drawings / CAD files. The repo is public, every commit is pushed.

## 1. The goal
A generic Solid Edge MCP server (tools only), the chat panel inside Solid Edge and an installer that colleagues or their Claude can
run. Now also: re-create any existing shape exactly (user: "a very important tool in the future"; it may bring back the parked
seating work), and practise modeling on real parts. Never call the server done / ready.

## 2. Current state
- **Published:** GitHub release v1.0.5 = Latest (renewed 12/23, sha256 6d3ab64d..., tag 863a139). Nothing of 12/24 - 12/25 is in it.
- **On this PC:** the panel runs the installed 1.0.5 of 12/22 (panel 0.17.1), so it has none of the work below. VS Code chats use the
  dev venv (`.mcp.json`): code on disk after a /mcp reconnect.
- **main (59d7c87, pushed):** `read_shape` + `compare_shapes` (130 tools), true arcs, bodies / sketches shown and hidden in one redraw.
  Live online: live_read_shape 10/10, live_capture_display 17/17. Unit 424.
- **panel-lessons (e479546, pushed, NOT merged):** section 4. Unit 438. NOT tried in Solid Edge.
- **shape-copy (starts at e479546, so it contains panel-lessons; other session):** user's request of 12/25: match what the "3D Builds"
  artifact does (3D file or body -> exact editable model). In progress; its own notes at 09:37: 198 of 479 pieces of the seating
  test files read completely. Ask that session for its state.
- **Solid Edge (12/25, 09:40):** Teamcenter OFF, no document open. The user gave Solid Edge to the other session for testing.
- **Uncommitted, not ours to mix in:** six files in `skills/` = the panel's lessons of 12/24 (commit alone, as "Panel lessons").
  Never commit: the SOW .docx, `OPPOSITE HANDED UNIT.mp4`.
- **Untested:** the exe with a real administrator prompt, uninstall, panel from Program Files; `read_pdf` / `mirror_part` in the panel.

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/app.py`: INSTRUCTIONS (keep below 4,096 characters), `_not_active_note`.
- `core/safety.py` `screen_paused`; `se/visibility.py`; `se/document.py` capture_view; `se/design.py` edit_body + `_undo_failed_edit`.
- `se/draft_annot.py` `set_break_line`, `tools/drawing_edit.py` add_annotation.
- `se/shape_geom.py`, `se/shape_read.py`: read_shape. Other session: `nurbs.py`, `shape_curve.py`, `shape_cuts.py`, `shape_features.py`.
- Tests: `tests/unit/test_panel_lessons.py`, `test_capture_display.py`; `tests/live/live_read_shape.py`, `live_capture_display.py`.
- `dev/docs/gotchas.md` G82 - G86, `dev/CLAUDE.md` status, `solid-edge-mcp/CHANGELOG.md` ("Not released yet").
- Spikes (local only): `dev/explore/show_only_forms.py`, `show_only_features.py`, `screen_pause.py`, `capture_paused.py`,
  `inactive_extrude.py`.
- Installer: `installer/` (SolidEdgeMCP.iss, setup.ps1, workspace_setup.py, setup_check.py, build_exe.ps1), `INSTALL.md`,
  `dev/local/IT request - Claude for Solid Edge.txt`, `dist/SolidEdgeMCP-Setup-1.0.5-2026-12-22.exe` (to go back).
- Panel logs: `%LOCALAPPDATA%\SolidEdgeMCP\logs\problems.log`; chats under `...\claude\projects\C--RYAN-SE-MCP-skills`.

## 4. What changed (12/24)
- Bodies are switched behind a paused screen: 17 bodies in 0.05 s instead of 0.74 s, one redraw. read-shape merged.
- panel-lessons: instructions 11,767 -> 3,399 characters; an error that names the part to make active again; callout break line on by
  default (values read from the user's own callouts; new callouts only); edit_body undoes its own steps after a refusal that changed
  the part, or names the lost bodies.
- User's corrections on the nightstand job of 12/24: base twice, drawer box attachment twice, drawer slides note missing, no K/D note
  for a stone top only, "TO MATCH" in material descriptions. The drawing rules are in the panel's skills; modeling is the weak side.

## 5. What failed and why (ruled out)
- **Solid Edge's ShowOnly / Show / Hide:** ignore Model and Body objects without an error, ShowOnly then hides everything. Features
  work, but ShowOnly also hides planes and matching features to bodies is slow (G83).
- **Pausing the screen for the whole capture:** wireframe / hidden-line pictures come out different. Pause only while switching.
- **Modeling in a part that is not active:** E_FAIL 0x80004005 (G85). Tests with two parts must activate the right one.
- **The lost leveler block (12/24 10:17):** cause unknown, never reproduced; the undo is a safety net, not a proven cure.
- **Colleague's install of 12/22:** the real error was never seen. SmartScreen blocks the unsigned exe on company PCs: IT must sign
  or approve it, never work around it. No "Run as administrator" (the setup then skips the user's part).
- `git merge` doesn't run the auto-push hook: push main by hand. `python -` without input hangs: always `</dev/null`.
- Solid Edge crashed once in a live test (12/22): live tests only with the user's work saved.

## 6. Next step
1. **User:** OK for the live check of panel-lessons (asked 12/24, not answered), at a moment when the other session isn't testing.
2. **Claude, after that:** on own test documents, closed unsaved: a callout with the text left and right of the arrow, the message for
   an inactive part, edit_body after a refusal. Correct G86.
3. **User OK, then Claude:** merge panel-lessons into main. shape-copy already contains it: agree with that session on the order.
4. **Other session:** finish and commit shape-copy, live tests, merge after the user's OK.
5. **User:** about 5 finished parts to practise on, easy to hard, one curved or upholstered, with drawing / PDF. The nightstand of 12/24
   is a good first one. **Claude:** build from the drawing without looking at the model, compare, write down each lesson.
6. **Claude:** commit the panel's lessons in `skills/` on their own once the folder is free; the KH workspace copies them.
7. **User decides:** a renewed 1.0.5 exe so the panel gets all this. Then: old exe kept under its date, build from main, push, move the
   tag, `gh release upload --clobber`, notes, new SHA-256 in the IT request.
8. **User + IT:** send the IT request, try the exe on ONE PC (administrator window, report, Start menu, panel, uninstall).
9. **Claude, Friday 12/25:** weekly report (`step_breakdown.py` since 2026-12-18T06:25 against the baseline, `panel_usage.py`, PDF rounds
   before / after `read_pdf`) into `dev/docs/plans/2026-12-14-measuring-plan.md`. Then the user decides the model per task type and how
   the two skill sets become one.
10. **Claude, later:** the failed calls of 12/22 (skill-upgrade plan), "learn from the user's manual edits" (spec with the user first).

Parked, don't start unasked: note library for other users, `mesh_to_design`, slow server tools.

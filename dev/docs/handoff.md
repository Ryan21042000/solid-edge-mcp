# Handoff: drawing views round 2 done (0.15.0), as of 2026-12-09

Company names in this file are placeholders (CompanyDraft, CompanyDimStyle, PARTNO, "Company"); the real names are
in `dev/local/company.md` (gitignored).

## 1. The goal
Build the drafting tools with the user so a drawing set comes out like the user's real ones. The server stays
GENERIC (tools only); the drawing workflow / rules go in a Design Engineer (DE) `drawings` skill. Three
sub-projects, one at a time: (1) VIEWS - done this session; (2) INFORMATION: title-block properties, table rows,
notes, callouts; (3) REORGANIZE the drafting code + write the DE `drawings` skill. Server still under
construction: never call it done.

## 2. Current state
- Server 0.15.0, 83 tools, code on disk, all committed and auto-pushed (last commit = this handoff, on top of
  4caacf8). Unit 174 pass; `tests/live/live_drawing_views.py` 24/24 ONLINE on the user's open saved Teamcenter
  drawing of PARTNO (adds, checks, deletes everything; the user's views verified unmoved; never saved).
- Drawing tools now: new_drawing, add_drawing_views, add_drawing_dimensions, add_section_view, add_detail_view,
  set_view_bodies, add_component_views, get_draft_info (+ cutting planes). Fresh final review (opus) done; its
  Critical / Important findings fixed with tests.
- LOADED here: this Claude Code session lists the 4 new tools (reconnected). The DE workspace's `.mcp.json` runs
  the DEV venv (editable install), so a new panel chat gets 0.15.0 too.
- The INSTALLED copy (`%LOCALAPPDATA%\Programs\Solid Edge MCP`, from the exe) is still 0.12.0; `dist\` has
  Setup-0.11.1 / 0.12.0 only. GitHub Release latest = v0.12.0.
- Untested: a detail moved to another sheet live; component page with a `background` other than the active
  sheet's; drawing tools OFFLINE.
- Open in Solid Edge: PARTNO.par + its TC drawing PARTNO.dft, marked dirty by the tests (content as before;
  the user moved the shaded view themselves).

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/se/draft_views.py` (new): find view (name / orientation word, main view
  preferred), visible outline (member GetRange2d + ViewToSheet), set_bodies, target_sheet (copies size +
  background), place_new_view (plan_room + apply_moves + undo, alignment lock, drag / dims report),
  add_section, add_detail, add_component, cutting-plane removal through the SelectSet.
- `se/draft_layout.py`: + find_spot (lock), slide_plan (never further out of the area), shrink_steps,
  scale_group (keeps gaps / alignment), cut_line, plan_room. `se/draft.py`: sheet_area, body filter in
  add_views, cutting planes in get_draft_info. `tools/drawings.py`: the 4 tool wrappers.
- Tests: `tests/unit/test_draft_views.py`, `test_draft_layout.py`, `test_drawing_tools.py`;
  `tests/live/live_drawing_views.py <draft> [main sheet] [empty sheet]` (needs the linked part OPEN).
- Docs: spec `dev/docs/specs/2026-12-09-drawing-views-design.md`, plan `dev/docs/plans/2026-12-09-drawing-views.md`,
  API facts `dev/docs/gotchas.md` G58, spikes `dev/explore/views_*.py`, tool guide xlsx regenerated.
- Installer: `installer/build_exe.ps1` (version from pyproject, unit tests, private Python, prebuilt panel,
  Inno Setup) -> `dist\SolidEdgeMCP-Setup-<ver>.exe`; `installer/SolidEdgeMCP.iss`, `installer/setup.ps1`.

## 4. What changed (this session)
- Spike on the user's open drawing: section = `CuttingPlanes.Add` -> `Profile.Lines2d.AddBy2Points` (sheet m) ->
  `CreateView(0)`; detail = `AddDetailView`; per-view body hide = body member `DisplayPart` (option B, part never
  touched); another sheet = `view.Sheet = sheet` (the user's View Properties > Sheet tip).
- User decisions: views tool set = approach A (one tool per job); making room = slide first, shrink only if it
  still doesn't fit; test on the open document; the user will RECORD a full drawing set to develop the skill.
- Built 0.15.0 (4 tools), live-tested, reviewed, fixed: slides never push views off the area, no overlap after
  a shrink, gaps kept for dimensions, aligned same-sheet sections keep their line, all-or-nothing placement.

## 5. What failed and why (don't retry)
- `CuttingPlane.Delete()` does not exist: spike cleanups in try/except left 3 orphan cut lines on the user's
  front view (removed via SelectSet). Always delete cut lines via the selection set, and check the count.
- Holding lists of sheets / views across deletes -> "object invoked has disconnected": deleting a section deletes
  its details and internal sheets; re-read after every delete.
- New sheets from `Sheets.AddSheet` come out A2 (594 x 420): copy SheetSetup from the source sheet.
- Moving an aligned same-sheet section across its alignment line drags the source view.
- Scaling view positions proportionally on a shrink squeezed the 25 mm dimension gaps to 11 mm (replaced).

## 6. Next step
1. Claude: prepare the install of 0.15.0 (user's request): `powershell -ExecutionPolicy Bypass -File
   installer\build_exe.ps1` -> `dist\SolidEdgeMCP-Setup-0.15.0.exe`; check it (stdio 83 tools from the private
   Python). The panel add-in is rebuilt by the script; installing over a running Solid Edge may be blocked (close
   SE first - the user does that).
2. User: run the installer (or Claude silently with `/WORKSPACE=` after the user closes Solid Edge), then a new
   panel chat; optional GitHub Release v0.15.0 if the user wants it.
3. User: record a full drawing set (a different product than PARTNO), saying WHY at each choice.
4. Claude: from the recording, brainstorm sub-project 2 (information: title block `%{...}` properties, material /
   components tables, notes, component-page callouts), then sub-project 3 (reorganize + DE `drawings` skill).
5. Deferred minors (pick up when touching the code): detail at [0, 0] refused; `flip` doesn't change placement
   side; component page size from the active sheet, not `background`; detail on another sheet untested live;
   get_draft_info `detail_of`; one domain-flavoured example ("STONE TOP") in an error text.

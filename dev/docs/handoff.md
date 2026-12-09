# Handoff: 0.18.0 drawing EDITING tools built, reviewed, live-tested (as of 2026-12-09)

Company names in this file are placeholders (PARTNO, "Company"); the real names are in `dev/local/company.md`
(gitignored).

## 1. The goal
A generic Solid Edge MCP server (tools only; domain rules live in the user's Design Engineer (DE) skills) that
the user and colleagues run from the chat panel inside Solid Edge. This session: drawing tools round 3 = let
Claude EDIT a drawing set (views, detail dimensions, notes / callouts / balloons, center lines, blocks, 2D,
sheets, tables, title-block properties, move / delete items, a picture of a sheet). The user OK'd the 14-tool
list and decisions D1 (drawing properties in memory online) + D2 (block library .dft read-only). Server still
under construction: never call it done.

## 2. Current state
- Server **0.18.0, 98 tools**, all committed and pushed (last commit 67dd5c2, main == origin/main via the
  post-commit hook). NOT released, exe NOT built, NOT loaded in any chat (needs /mcp reconnect / new panel chat).
- Installed on this PC is still 0.17.0 (exe + panel 0.10.0, released as GitHub pre-release v0.17.0).
- Tests: unit 264 pass; stdio smoke 98 tools; **live_drawing_edit 50/50 ONLINE** (own unsaved test draft of the
  user's open saved part, made from the Teamcenter draft template + linked, closed unsaved; the user's open
  drawing checked unchanged). Radius / diameter verified on VIEW arcs (exact).
- NOT re-run for 0.18.0: live_drawing (needs a saved part WITHOUT a drawing), live_drawing_views (writes into
  the user's open saved drawing - ask first), the parts regression (the core worker change touches every write),
  OFFLINE runs.
- FINAL REVIEW DONE (fresh opus reviewer): no critical; 7 important + 1 promoted minor FIXED (commit fcb050f),
  each with a failing unit test first: background sheets refused (also when active), in-view items listed as
  view_items, failed library placement removes imported blocks, draw_2d on a sheet refuses units != mm,
  contradicting vertical= refused, ambiguous / far "at" picks refused, edit_drawing_view(to_sheet) rolled back,
  capture_drawing switches sheets only on drawings the server may change. Unit 264, live 50/50.
  15 deferred minors are listed in the final chat message (and below in 6).
- Still unchecked from 0.17.0: panel start screen "server v0.17.0" and "Report a problem" inside Solid Edge.

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/se/draft_items.py` - item ids `"<kind>:<key>"` (object Key; Name =
  "Dimension 20640"), fingerprint (kind + box), `created()` cleanup, inventory, get_draft_info `include`,
  move / delete (fills first; dimensions move by TrackDistance).
- `se/draft_edges.py` - edge picks `{"body","side"}` / `{"at":[x,y]}` (model mm from the visible outline).
- `se/draft_dimension.py`, `se/draft_annot.py`, `se/draft_blocks.py`, `se/draft_2d.py`, `se/draft_sheets.py`,
  `se/draft_views.py` (add_view / edit_view appended) - the tool logic.
- `tools/drawing_edit.py` - the 14 MCP tools; `tools/info.py` get_draft_info(include, units).
- `core/com_worker.py` - FIX: a write job is never re-run after RPC_E_DISCONNECTED (reads re-attach once).
- Tests: `tests/unit/test_draft_{edges,items,views,dimension,annot,blocks,2d,sheets}.py`,
  `test_com_worker_gone.py`; live `tests/live/live_drawing_edit.py <part name>` (template from
  local_templates.json `tc_draft`).
- Docs: spec `dev/docs/specs/2026-12-09-drawing-edit-tools-design.md`, plan `dev/docs/plans/2026-12-09-drawing-
  edit-tools.md`, gotchas G62, `dev/docs/draft_commands.md`, CHANGELOG 0.18.0, README drawing table, app.py
  instructions, `dev/docs/SE MCP Tool Guide.xlsx` (regenerated; `dev/scripts/tool_guide.py` has texts for all 98).

## 4. What changed (this session)
- Pre-work earlier today: 0.16.0 (wireframe / hidden-line captures, hide bodies), 0.17.0 (report_issue, panel
  server version + report zip, delete_body / extrude-cut fixes) released; gh CLI installed; DE casegoods skill
  committed and zipped for internal testing (`Desktop\Reference skills\casegoods-skill.zip`).
- Round 3 drawing tools (plan Tasks 1-10, one commit each): spike round 3, edge picking, ids / inventory, views,
  dimensions, annotations / center lines, blocks / 2D, sheets / tables / properties / capture, move / delete,
  live test + docs + version 0.18.0.
- Rulings taken without asking (full list in the ledger): 98 tools not 97 (move + delete = 2 tools); offset sign
  = side (> 0 right / above); items inside a view addressed with view=; capture_drawing is a READ tool; default
  part-view scale = the largest view's scale on the sheet; pictorial views shaded; center marks via
  CenterMarks.Add at circle centres.

## 5. What failed and why (don't retry)
- `Dimension.Move(...)` -> E_NOINTERFACE: use TrackDistance (across the line only). A dimension's Range spans
  its extension lines: check the line key points, not the box.
- Object keys are not increasing: never infer "newest" from a key.
- Deleting a fill's boundary lines removes the fill; a later fill.Delete() -> 0x80010108 (which made the old
  worker re-run the whole delete). Fixed by fills-first order + the worker change.
- `Sheets.AddSheet(..., after)` follows collection order, not Sheet.Number: add after the highest Number.
- First live-test script hung: in-process scripts must call `worker.start()` before `mcp.call_tool`.
- Don't run `python -` without stdin in a shell command (it waits forever).

## 6. Next step
1. User: /mcp reconnect (or a new panel chat) to load 0.18.0; try e.g. "dimension the gap between the legs",
   "add a callout on the top", "show me the drawing" on a test drawing; check the 0.17.0 panel start screen /
   Report button.
2. Claude (ask the user first): parts regression ONLINE (live_online, stretch, move_faces, union ...) because the
   worker change touches every write; live_drawing_views on a drawing the user names; live checks of
   units="in", hidden-body picks, in-view positions and a block library import.
3. Claude, when asked: the deferred minors (Key read via safe, partial delete report, unverified moves, arcs as
   full circles in picks, arc terminator point, balloon style, fill fallback, duplicate property names, unreadable
   cell restore, capture file name characters, "view it measures" on dimensions, edges include speed, first write
   after an SE restart).
4. Claude, only on request: exe 0.18.0 + GitHub pre-release; DE `drawings` skill (the casegoods line "2D
   drawings are the user's job - don't offer drafting" now conflicts with the drawing tools - user decides).

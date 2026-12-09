# Handoff: Draft commands learned, tool list proposed (as of 2026-12-09)

Company names in this file are placeholders (CompanyDraft, CompanyDimStyle, PARTNO, "Company"); the real names are
in `dev/local/company.md` (gitignored).

## 1. The goal
Make drawing sets the way the user draws them, with Claude doing the repetitive drafting. The user's video
WORKFLOW.mp4 (2026-12-09) showed the AI modeling worked; the manual drafting after it is repetitive. Split agreed
by the user: the SERVER gets generic tools for every Draft command family a drawing set uses (scope "B"); the
user's drafting HABITS go in a Design Engineer (DE) `drawings` skill afterwards. Order: (1) learn the Draft
commands - DONE; (2) compile them into tools - NEXT, waiting for the user's OK on the tool list; (3) the DE
drawings skill. Server still under construction: never call it done.

## 2. Current state
- Server 0.15.0, 83 tools (drawing tools: new_drawing, add_drawing_views, add_drawing_dimensions,
  add_section_view, add_detail_view, set_view_bodies, add_component_views, get_draft_info). No server code
  changed this session.
- Exe 0.15.0 built (`dist\SolidEdgeMCP-Setup-0.15.0.exe`, 38.2 MB, bundled Python over stdio: 83 tools) and on
  GitHub as PRE-RELEASE v0.15.0 (tag on 5d08020; REST API + the Git Credential Manager token, no `gh`). The
  INSTALLED copy on this PC is still 0.12.0; the DE `.mcp.json` runs the dev venv (0.15.0).
- Learning phase done: every scope-B family tried live (ONLINE) on a new UNSAVED drawing, results in
  `dev/docs/draft_commands.md`. Not tried yet: angle / radius / diameter / chamfer dimensions, arrange
  dimensions, broken-out section, break lines, empty draft view, table add row / column, block move / explode.
  Coordinate dimensions FAILED (see 5).
- Open in Solid Edge: `Draft3` = the spike's own unsaved draft (test objects on it; close with the spike's
  `cleanup` stage, never save). The user's own drawing was not touched.
- Git: last commit 54cfaba "Draft command catalogue (learned live)" + this handoff, all pushed (main ==
  origin/main).

## 3. Files involved
- `dev/docs/draft_commands.md` (new): the command catalogue - API, OK / FAIL / not tried, notes per family:
  0 basics, 1 views, 2 dimensions, 3 annotations, 4 blocks, 5 2D + fills, 6 sheets / tables / title block.
- `dev/explore/draft_cmd_spike.py` (new): staged spike `python draft_cmd_spike.py <stage> [args]`; stages setup
  (part name, template) / inventory / views / views2 / picture / shot / dims / annots / blocks (library .dft,
  label, grain, arrow block names) / rest / cleanup. State in `C:\SE_MCP_Scratch\draft_spike_state.json`;
  `mine()` refuses any saved doc.
- `dev/docs/gotchas.md` G59: pointer to the catalogue + the traps found.
- Existing drawing code to extend: `solid-edge-mcp/src/solid_edge_mcp/se/draft.py`, `draft_views.py`,
  `draft_layout.py`, `draft_dims.py`; wrappers `tools/drawings.py`.
- Not in git (scratchpad, may be gone): type-library dumps (draft.tlb 197 interfaces, fwksupp.tlb 228,
  constant.tlb 745 enums; `tlb_dump.py`), video frames / contact sheets of WORKFLOW.mp4.

## 4. What changed (this session)
- Exe 0.15.0 built + checked; GitHub pre-release v0.15.0; notes in CLAUDE.md (commit 409f5b8).
- Watched WORKFLOW.mp4 (frames only, no audio): hybrid AI modeling + manual drafting.
- Learned the Draft API live (catalogue + spike + G59). Key facts: section types 0-4; view orientations
  (top 1, right 2, left 3, front 4, bottom 5, back 6, iso 9, dimetric 17, trimetric 25); rectangular detail
  via the envelope Profile edit; edges know their body (`ModelMember.ComponentName`); style via
  `DimensionStyles.Active`; callout = Balloons.AddByTerminator + Callout + Leader + AddVertex; library blocks
  via `Blocks.AddBlockByFile`; fills via `Boundaries2d.AddByObjects(n, objs, x, y)`; title block = draft
  properties shown through `%{...}` callouts on the background; sheet picture via window `SaveAsImage`.
- Proposed tool list (waiting for OK): extend get_draft_info (dims, notes, blocks, tables, sheets, edges per
  body); add_drawing_view; edit_drawing_view; add_dimension; edit_dimension; add_annotation; add_center_lines;
  place_block; draw_2d; edit_sheets; set_table_cells; set_drawing_properties; move_drawing_items /
  delete_drawing_items; capture_drawing. Edges picked by body + side or a model position (like the section
  tool). Same drawing rules; every tool cleans up what it made when a step fails.

## 5. What failed and why (don't retry)
- Coordinate dimensions `AddCoordinateOrigin` + `AddCoordinate` with the tried args: 0x80020009, and they left
  two broken dimensions (one 3 m off the sheet, Value 0). Needs a fresh look before any tool uses them.
- `dimension.Style = DimensionStyles.Item(...)`: 0x80020009. Use `doc.DimensionStyles.Active` before creating.
- `Sheet.CopyEMFToClipboard`: picture without the drawing views. A screen grab showed VS Code. Use the draft
  window's `View.Fit()` + `SaveAsImage`.
- `ModelMember.Name` does not exist: use `ComponentName`.
- `BlockOccurrences.Add(name, x, y, None, scale, rot)`: fails; the block view name ("View1") is required.
  `BlockOccurrence.Scale` is a method, not a property.
- `Boundaries2d.AddByObjects(4, lines)`: "Parameter not optional" - the flood point x, y is required.
- Callout `Move`: the text doesn't move; place it with `Leader = True` + `AddVertex`.
- Dependent detail views have no edges (looked "empty"): use `independent=True` to dimension a detail.
- Picking "top" / "right" by orientation alone grabbed the independent detail: pick by alignment with the front.

## 6. Next step
1. User: answer the open questions: (a) OK the tool list; (b) `set_drawing_properties` writes the drawing's
   properties in memory ONLINE (today `set_file_property` is refused online); (c) `place_block` may READ a block
   library .dft, including Teamcenter's local cached copy (file only read, mtime unchanged).
2. Claude: close `Draft3` with `draft_cmd_spike.py cleanup` (unless the user wants to look at it first).
3. Claude: spec -> builder check -> plan -> build the tools (unit tests + live tests on a new unsaved draft);
   try the untried families (angle / radius dims, break lines, broken-out section, table rows) along the way.
4. User: install 0.15.0 (close Solid Edge, run the exe) and open a new panel chat, when convenient.
5. Then: the DE `drawings` skill from the user's habits (the WORKFLOW.mp4 steps + a recording with reasons).
6. Deferred minors from 0.15.0 (when touching the code): detail at [0, 0] refused; `flip` doesn't change
   placement side; component page size from the active sheet, not `background`; detail on another sheet
   untested live; get_draft_info `detail_of`; one domain-flavoured example in an error text.

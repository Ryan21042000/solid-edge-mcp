# Drawing tools round 3 (editing a drawing set) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 13 new MCP tools + an extended `get_draft_info` so Claude can dimension, annotate, block, draw, and
manage sheets / tables / title block of a drawing (server 0.18.0).

**Architecture:** Pure helpers (edge choice, item ids, argument checks) in small modules with unit tests; COM
work in `se/draft_*.py` run on the COM worker; thin MCP wrappers in a new `tools/drawing_edit.py` using the
existing `_write` / `_scratch_doc` / draft type check. Every creating function records what it made and deletes
it on failure.

**Tech Stack:** Python 3.11, pywin32 COM, mcp 2.3 (`MCPServer`), pytest; Solid Edge 2026 Draft API.

**Spec:** `dev/docs/specs/2026-12-09-drawing-edit-tools-design.md` (rules R1-R6, decisions D1-D3).
API facts: `dev/docs/draft_commands.md` + gotchas G56-G59.

## Global Constraints
- API lengths are METRES; tool args `units` "mm" (default) / "in"; sheet mm from the sheet's lower-left.
- Never call Save / CheckIn / CheckOut / Revise, `PropertySets.Save`, `DraftDocument.UpdateAll`, `StartCommand`.
- Dimension style: set `doc.DimensionStyles.Active = name` BEFORE creating; never `d.Style = obj` (0x80020009).
- Text style: `doc.TextStyles.Active` before creating text.
- Blocks: `BlockOccurrences.Add(name, x, y, "View1"|block.DefaultView, scale, rotation_rad)`.
- Fill: `Boundaries2d.AddByObjects(n, objs, x_flood, y_flood)`.
- Library `.dft` (D2): read only; assert `os.path.getmtime` unchanged after import.
- Tool texts generic (no company / trade words); tool count test updated each task that adds tools.
- Commit after each task; unit tests (`.venv\Scripts\python.exe -m pytest -q tests/unit`) green before commit.

## Review Focus
- Edge pick on a body that is HIDDEN in that view, or a body name in other case ("apron" vs "APRON"): expect a
  case-insensitive match and a refusal naming the visible bodies (Task 2 test).
- Ids after a delete: deleting `dimension:2` then using a stale `dimension:3` must be refused, not hit another
  item (Task 3: items carry a fingerprint = kind + rounded box; mismatch -> "re-read get_draft_info").
- `units="in"` on every length (offset, place_mm in a view, radius rectangle corners): Task 5 / 7 tests convert.
- A tool failing halfway (e.g. second edge not found after the first dimension object exists): nothing left on
  the sheet (Task 5 live check + `created()` unit test in Task 3).
- Background sheet / template table structure: delete or move of an item on a background sheet refused (Task 9).

---

### Task 1: Live spike of the untried commands
**Files:** Create `dev/explore/draft_edit_spike.py`; Modify `dev/docs/draft_commands.md` (status column).
- [ ] Step 1: spike stages on a NEW unsaved draft of an open saved part with arcs (new_drawing + add_views):
  `AddAngle` / `AddAngleBetweenObjects` / `AddRadius` / `AddCircularDiameter` on DVArcs2d / DVCircles2d;
  `Rows.Add` / `Columns.Add` on a template table; a sheet-order property or method on `Sheet` / `Sheets`;
  2D window zoom save / restore (`Window.View` methods for a draft window); a stable per-object key
  (`GetReferenceKey` / `Key` / `Name`) on Dimension, TextBox, Balloon, BlockOccurrence.
- [ ] Step 2: run each stage, record OK / FAIL + raw HRESULT in `draft_commands.md`; close the draft unsaved.
- [ ] Step 3: commit ("Draft spike round 3: angle / radius dims, table rows, sheet order, zoom, item keys").
Outcome feeds Tasks 3, 5, 8, 11: a FAIL removes that option from the tool (spec says "only once verified").

### Task 2: Edge picking (R3)
**Files:** Create `src/solid_edge_mcp/se/draft_edges.py`; Test `tests/unit/test_draft_edges.py`.
**Interfaces:** Produces `EdgeInfo = dict(body: str, kind: "line"|"arc"|"circle", start_mm, end_mm, center_mm,
radius_mm)` (sheet mm); `list_edges(view) -> list[tuple[EdgeInfo, Any]]`; `choose_edge(edges: list[EdgeInfo],
spec: dict, origin_mm: tuple[float, float], f: float) -> int` (index; raises ValueError); `pick_edge(view, spec,
units) -> tuple[Any, EdgeInfo]`; `side_edges(edges) -> dict[str, list[str]]` (body -> sides available).
- [ ] Step 1: tests: `choose_edge` with `{"body":"Apron","side":"bottom"}` picks the lowest horizontal line of
  body "APRON" (case-insensitive); `{"at":[10,5]}` with f=25.4 picks the nearest edge to origin+(254,127) mm;
  unknown body -> ValueError listing bodies; side with no straight edge -> ValueError; tie within 0.05 mm ->
  the longer edge.
- [ ] Step 2: run, expect FAIL (module missing).
- [ ] Step 3: implement; `list_edges` reads `view.DVLines2d` / `DVArcs2d` / `DVCircles2d`, body =
  `edge.ModelMember.ComponentName`, points via `GetStartPoint`/`GetEndPoint` + `view.ViewToSheet` (x1000);
  skip bodies hidden in the view (`draft_views.body_members` DisplayPart False).
- [ ] Step 4: run tests, PASS. Step 5: commit.

### Task 3: Item inventory, ids, cleanup; `get_draft_info(include=...)`
**Files:** Create `src/solid_edge_mcp/se/draft_items.py`; Modify `se/draft.py` (`draft_info`),
`tools/info.py` (`get_draft_info` signature); Test `tests/unit/test_draft_items.py`.
**Interfaces:** `KINDS = ("dimension", "text", "callout", "balloon", "leader", "block", "line", "circle", "arc",
"fill", "centerline", "centermark")`; `inventory(sheet, units) -> list[dict(id, kind, fingerprint, ...)]`;
`find_item(sheet, item_id: str, fingerprint: str | None) -> Any` (raises ValueError "re-read get_draft_info");
`@contextmanager created() -> list` (append made objects; on exception `Delete()` each, newest first, then
re-raise); `tables_info(doc)`, `sheets_info(doc)`, `edges_info(view)` (uses Task 2 `side_edges`).
`draft_info(doc, include_background=False, include: list[str] | None = None, units="mm")`.
- [ ] Step 1: tests: `parse_id("dimension:3") == ("dimension", 3)`; bad id -> ValueError; `fingerprint` of the
  same box/kind equal, moved by 1 mm differs; `created()` with fakes: exception after 2 appends deletes both,
  newest first, re-raises; `include` unknown word -> ValueError naming the allowed words.
- [ ] Step 2: FAIL. Step 3: implement (Balloons split into callout / balloon by `.Callout`; ids are 1-based per
  kind per sheet; use Task 1's stable key if one was found, else index + fingerprint).
- [ ] Step 4: PASS. Step 5: commit.

### Task 4: Views - `add_drawing_view`, `edit_drawing_view`
**Files:** Create `src/solid_edge_mcp/tools/drawing_edit.py` (register in `tools/__init__.py`); Modify
`se/draft_views.py` (`add_view`, `edit_view`); Tests `tests/unit/test_draft_views.py`,
`tests/unit/test_server.py` (count 86).
**Interfaces:** `add_view(app, doc, kind: str, view: str | None, orientation: str | None, scale, edge: dict |
None, rect: list[float] | None, place_mm, sheet, units) -> dict`; `edit_view(doc, view, scale=None,
shading=None, caption=None, show_caption=None, lock=None, hidden_edges=None, to_sheet=None, delete=False) ->
dict`. ORIENTATIONS = {"top":1,"right":2,"left":3,"front":4,"bottom":5,"back":6,"iso":9,"dimetric":17,
"trimetric":25}.
- [ ] Step 1: tests: orientation word -> code; shading "gray" -> (Shading True, ShadingGrayscale True); kind
  "auxiliary" without edge -> ValueError; rect with x0>=x1 -> ValueError; delete + any other change ->
  ValueError.
- [ ] Step 2: FAIL. Step 3: implement (part view `AddPartView(link, orient, scale, x, y, 0)` then
  `place_new_view`; auxiliary `AddByAuxiliaryFold` with the picked edge's two sheet points + placement;
  detail_rect = circle detail then envelope profile edit per catalogue; wrappers call `_write(job,
  "<tool>", args)` with `_scratch_doc` + `_require_type(doc, DRAFT_TYPES, ...)`).
- [ ] Step 4: PASS. Step 5: commit.

### Task 5: Dimensions - `add_dimension`, `edit_dimension`
**Files:** Create `src/solid_edge_mcp/se/draft_dimension.py`; Modify `tools/drawing_edit.py`; Test
`tests/unit/test_draft_dimension.py`; reuse `draft_dims.round_off_code`, `_active_style`, `_format`, `_place`.
**Interfaces:** `add_dimension(doc, view, kind, edges: list[dict], vertical: bool | None, style, text_scale,
round_off, prefix, suffix, override, offset, units) -> dict(id, value, text, edges_used)`;
`edit_dimension(doc, item, sheet, prefix=None, suffix=None, override=None, text_scale=None, round_off=None,
offset=None, units="mm", style=None) -> dict`.
- [ ] Step 1: tests: kind "distance" needs exactly 2 edges, "length" 1, else ValueError; offset 0.5 in -> 12.7
  mm; `style` on edit -> ValueError "delete and add again"; kinds failed in Task 1 rejected with a clear text.
- [ ] Step 2: FAIL. Step 3: implement inside `created()`; value cross-check: a distance whose value disagrees
  with the edge gap flips `MeasurementAxisDirection` once (G57).
- [ ] Step 4: PASS. Step 5: commit (count 88).

### Task 6: Annotations + center lines - `add_annotation`, `add_center_lines`
**Files:** Create `src/solid_edge_mcp/se/draft_annot.py`; Modify `tools/drawing_edit.py`; Test
`tests/unit/test_draft_annot.py`.
**Interfaces:** `add_annotation(doc, kind, text, place_mm, view=None, edge=None, sheet=None, text_scale=None,
style=None, units="mm") -> dict(id)`; `add_center_lines(doc, view, between: list[dict] | None, marks: str |
None ("circles"), at: list[float] | None, units) -> dict(created: list[id])`.
- [ ] Step 1: tests: "text" without place_mm -> ValueError; "callout" without view/edge -> ValueError; multi-
  line text `"a\nb"` -> `"a\r\nb"`; center lines: exactly one of between / marks / at.
- [ ] Step 2: FAIL. Step 3: implement (callout = `Balloons.AddByTerminator` + Callout + Leader + AddVertex).
- [ ] Step 4: PASS. Step 5: commit (count 90).

### Task 7: Blocks + 2D - `place_block`, `draw_2d`
**Files:** Create `src/solid_edge_mcp/se/draft_blocks.py`, `se/draft_2d.py`; Modify `tools/drawing_edit.py`;
Tests `tests/unit/test_draft_blocks.py`, `test_draft_2d.py`.
**Interfaces:** `place_block(doc, block, library=None, sheet=None, place_mm=None, view=None, at=None,
scale=1.0, rotation_deg=0.0, units="mm") -> dict(id, imported: list[str], library_unchanged: bool)`;
`draw_2d(doc, shapes: list[dict], fill: dict | None, sheet=None, view=None, units="mm") -> dict(created)`;
shape dict: `{"type": "line"|"rect"|"polyline"|"circle"|"arc", "points"|"center"+"radius"(+"start","end"),
"style": str | None, "width": float | None}`.
- [ ] Step 1: tests: library not ending in .dft or missing -> ValueError; exactly one of place_mm / (view+at);
  shape validation per type; rect -> 4 lines; fill needs "style" + "at".
- [ ] Step 2: FAIL. Step 3: implement (library: `Blocks.AddBlockByFile`, delete wrapper block, compare mtime
  before / after -> `library_unchanged`; refuse result if changed).
- [ ] Step 4: PASS. Step 5: commit (count 92).

### Task 8: Sheets, tables, properties, picture
**Files:** Create `src/solid_edge_mcp/se/draft_sheets.py`; Modify `tools/drawing_edit.py`, `core/environment.py`
only if a new action is needed (D1 uses "modify": no Save call); Test `tests/unit/test_draft_sheets.py`.
**Interfaces:** `edit_sheets(doc, action: "add"|"rename"|"delete"|"activate", name, new_name=None,
background=None, confirm=False) -> dict`; `set_table_cells(doc, table: int | str, cells: list[dict(row, col,
value)], add_rows: int = 0) -> dict`; `set_properties(doc, properties: dict[str, str]) -> dict(set, unknown)`;
`capture(doc, sheet=None) -> dict(path, restored)`.
- [ ] Step 1: tests: delete of a sheet with views without confirm -> ValueError; unknown action -> ValueError;
  cells outside the table -> ValueError naming its size; unknown property names refused with the available list.
- [ ] Step 2: FAIL. Step 3: implement (add: `AddSheet(name, 0)` + SheetSetup size + Background from the active
  sheet; properties across `doc.Properties` sets by name, never `.Save`; capture: remember active sheet + zoom
  (Task 1), Activate, Fit, SaveAsImage to `<scratch>\captures`, restore).
- [ ] Step 4: PASS. Step 5: commit (count 96).

### Task 9: `move_drawing_items`, `delete_drawing_items`
**Files:** Modify `se/draft_items.py`, `tools/drawing_edit.py`; Test `tests/unit/test_draft_items.py`.
**Interfaces:** `move_items(doc, sheet, items: list[str], dx, dy, units) -> dict(moved)`; `delete_items(doc,
sheet, items: list[str]) -> dict(deleted)`; deletes in descending id order; background sheet refused; callouts
move via their last leader vertex (catalogue: `Move` doesn't move the text).
- [ ] Step 1: tests: background sheet name -> ValueError; duplicate ids -> ValueError; order of deletion
  descending (fakes).
- [ ] Step 2: FAIL. Step 3: implement. Step 4: PASS. Step 5: commit (count 97).

### Task 10: Live test, regression, docs, release prep
**Files:** Create `tests/live/live_drawing_edit.py`; Modify `CHANGELOG.md` (0.18.0), `pyproject.toml` +
`__init__.py` (0.18.0), `dev/docs/gotchas.md` (G62), `dev/CLAUDE.md` status, `README.md` tool list if it has
one; regenerate `dev/docs/SE MCP Tool Guide.xlsx` (`scripts/tool_guide.py`, system Python).
- [ ] Step 1: live test (ONLINE, open saved part from `local_templates.json` key `drawing_part` or the active
  saved part): new_drawing + add_drawing_views, then every tool once with a read-back check (value, text,
  count), a failing call that must leave nothing (item count unchanged), library mtime unchanged, cleanup =
  close the draft unsaved. Expected: all PASS.
- [ ] Step 2: run unit + live_drawing + live_drawing_views + live_drawing_edit + stdio smoke (97 tools).
- [ ] Step 3: docs + version; commit; tell the user: /mcp reconnect or new panel chat; exe build is a separate
  step on request.

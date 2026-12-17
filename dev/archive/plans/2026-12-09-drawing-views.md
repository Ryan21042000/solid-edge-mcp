# Drawing views round 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Four drawing tools: add_section_view, add_detail_view (with make-room), add_component_views,
set_view_bodies; get_draft_info reads cutting planes / details.

**Architecture:** Pure layout maths in `se/draft_layout.py` (unit tested, no COM). COM operations in a new
`se/draft_views.py` (view lookup, view <-> model mm mapping, body members, sheet target, placement). MCP wrappers
in `tools/drawings.py` with the same `_write` + `_scratch_doc(action="modify")` path as add_drawing_views.

**Tech Stack:** Python 3.11, pywin32 (gen_py draft typelib), mcp 2.3 MCPServer, pytest.

**Spec:** `dev/docs/specs/2026-12-09-drawing-views-design.md` (API facts: `dev/docs/gotchas.md` G55-G58).

## Global Constraints
- Server generic: no Company names / layout rules in tool text (`test_instructions_and_tool_descriptions_are_generic`).
- Never save, check in / out, revise. Writes only on drafts `_scratch_doc(app, draft)` clears ("modify" action:
  no new POLICY action needed - my call, same as add_drawing_views).
- Lengths: mm (units "mm" / "in" via `core/units.py`), sheet coordinates in COM are metres.
- Hidden edges off on every new view (`draft.set_hidden_edges(view, False)`).
- Live tests run on the user's OPEN drawing; delete everything added, restore moved views; never save.
- Version 0.15.0, 83 tools.

## Review Focus
1. `view` names a view on another sheet than the active one -> found via `sheet` or by searching all working sheets.
2. `at` outside the visible outline (or radius 0 / negative) -> ValueError naming the outline size, nothing created.
3. Make-room fails -> sheet untouched (plan first); partial COM failure -> moved views restored.
4. `bodies` with a name that is not a design body -> ValueError listing the body names, no sheet added.
5. `target_sheet` = the source sheet name or a background sheet name -> treated as same sheet / refused.

---

### Task 1: Layout maths for placement and cuts

**Files:** Modify `src/solid_edge_mcp/se/draft_layout.py`; Test `tests/unit/test_draft_layout.py`

**Interfaces (Produces):**
- `find_spot(area: Box, obstacles: list[Box], size: tuple[float, float], near: tuple[float, float], gap: float = GAP) -> tuple[float, float] | None` - centre of a `size` box inside `area`, >= `gap` from every obstacle, nearest to `near`; candidate x / y = area edges and obstacle edges +/- gap.
- `slide_plan(area: Box, group: dict[str, Box], fixed: list[Box], size: tuple[float, float], near: tuple[float, float], gap: float = GAP) -> dict | None` - try shifting the whole `group` (rigid) to each of the area's 4 edges / corners (dx, dy) so the group stays inside `area` clear of `fixed`; returns `{"dx": .., "dy": .., "center": (x, y)}` for the first shift (smallest move) after which `find_spot` succeeds, else None.
- `shrink_steps(scale: float, floor: float) -> list[float]` - successive `fit_scale(scale * k)` values for k = 0.9, 0.8, ... strictly decreasing, stopping at >= floor.
- `scale_group(group: dict[str, Box], anchor: tuple[float, float], f: float) -> dict[str, Box]` - boxes scaled about `anchor` (centres and sizes, border 12.7 kept).
- `cut_line(outline: Box, cut: str, at: float | None, overhang: float = 5.0) -> tuple[float, float, float, float]` - sheet mm line; `at` in sheet mm from left/bottom of outline, None = middle; error if outside.

- [ ] Step 1: tests: `find_spot` returns None when the area is full, returns the nearest spot to `near` beside one obstacle with >= 25 mm gap; `slide_plan` opens room by moving a 2-view group to the left edge (dx < 0, dy 0) and returns None when even the moved group leaves no room; `shrink_steps(1/11, 1/22)` decreasing, first < 1/11, last >= 1/22; `cut_line((0,0,100,200),"vertical",None)` == (50, -5, 50, 205); `cut_line(..., "horizontal", 250)` raises ValueError.
- [ ] Step 2: run `.venv\Scripts\python.exe -m pytest tests/unit/test_draft_layout.py -q` -> new tests FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: tests PASS (whole unit suite still green).
- [ ] Step 5: commit "Drawing layout: free-spot search, slide / shrink planning, cut lines".

### Task 2: draft_views core + set_view_bodies

**Files:** Create `src/solid_edge_mcp/se/draft_views.py`; Modify `tools/drawings.py`, `app.py` INSTRUCTIONS; Test `tests/unit/test_draft_views.py`

**Interfaces (Produces):**
- `find_view(doc, view: str, sheet: str | None) -> tuple[sheet, DrawingView]` - by name, else orientation word (`_view_info` orientation, ig prefix stripped, lower case) unique among the working sheet's views; searches the active sheet, else all working sheets when `sheet` None; errors list candidates.
- `body_members(v) -> dict[str, member]` - children of `v.ModelMembers.Item(1)` with ComponentType 7.
- `visible_outline_mm(v) -> Box` - sheet-mm box of the visible bodies (union of member `GetRange2d` converted with `ViewToSheet`, or the view's 2D edge extents; builder verifies live which is right, falling back to `Range()` inset by 6.35).
- `model_to_sheet(v, outline: Box, xy_model_mm) -> (x, y)` sheet mm = outline min + model mm * ScaleFactor.
- `set_bodies(v, show=None, hide=None, only=None) -> dict` - sets DisplayPart, `Update`, returns `{"shown": [...], "hidden": [...], "box_mm": [...]}`; unknown names -> ValueError listing bodies.
- `target_sheet(doc, name: str | None, source_sheet) -> sheet` - None / same name -> source; existing working sheet; background / internal names -> ValueError; new name -> `doc.Sheets.AddSheet(...)` (verify signature in gen_py) with the source sheet's background, named `name`.
- MCP tool `set_view_bodies(draft, view, show=None, hide=None, only=None, sheet=None)`.

- [ ] Step 1: unit tests with fake views (SimpleNamespace members): find_view by name, by orientation, ambiguous orientation error lists both names; set_bodies only=["B"] hides A, unknown name error lists ["A","B"]; target_sheet refuses a background sheet name.
- [ ] Step 2: run -> FAIL. Step 3: implement. Step 4: PASS + `test_server.py` (tool registered, generic text).
- [ ] Step 5: commit.

### Task 3: add_section_view

**Files:** Modify `se/draft_views.py`, `tools/drawings.py`; Test `tests/unit/test_draft_views.py`

**Interfaces:** `add_section(app, doc, view, cut="vertical", at=None, flip=False, target_sheet=None, place_mm=None, scale=None, sheet=None, units="mm") -> dict` (result keys: view, caption, sheet, scale, box_mm, moved). Uses Task 1 `cut_line`, Task 4 `place_view` (build Task 4's placement first if convenient; Task 3's live check can use place_mm).
- Line in sheet m via `CuttingPlanes.Add().Profile.Lines2d.AddBy2Points`; `CreateView(0)`; flip -> `ViewSide` other value (record both values in G58); other sheet -> `sv.Sheet = target`; hidden bodies of the source copied to the section (`set_bodies`) if not inherited; hidden edges off.
- [ ] Unit tests: `at` converts with units "in" (25.4); `at` outside outline -> ValueError, no COM call made (fake raises if Add called).
- [ ] Implement, PASS, commit.

### Task 4: add_detail_view + make room

**Files:** Modify `se/draft_views.py`, `tools/drawings.py`; Test `tests/unit/test_draft_views.py`

**Interfaces:**
- `place_view(app, doc, sheet, new_view, near, group_names=None) -> list[dict]` - shared by sections / details: free area (reuse `draft.add_views` area code, factored into `draft.free_area_on(sheet) -> Box`), obstacles = all other view boxes + tables + text boxes; `find_spot` -> move; else `slide_plan` on the sheet's main group (part views + folds + same-sheet sections) -> apply via `SetOrigin` deltas; else `shrink_steps` (floor = half the current scale) re-scaling the group (`ScaleFactor`) about the area's bottom-left, re-plan; all planned BEFORE touching views (box sizes scale linearly); failure -> restore the recorded origins / scales, raise ValueError naming the size needed. Returns the moves list.
- `add_detail(app, doc, view, at, radius, scale=None, target_sheet=None, place_mm=None, sheet=None, units="mm") -> dict`; default scale = `fit_scale(4 * source scale)` computed after any shrink (the new view's size is known from radius * scale * 2 + border).
- [ ] Unit tests (fake sheet with boxes): plan-first - when neither slide nor shrink fits, no fake view's SetOrigin / ScaleFactor was touched; restore path - a fake that raises on the 2nd SetOrigin leaves origins as before.
- [ ] Implement, PASS, commit.

### Task 5: add_component_views

**Files:** Modify `se/draft_views.py`, `se/draft.py` (let `add_views` take `size_mm` override + `bodies` to hide), `tools/drawings.py`; Test unit.

**Interfaces:** `add_component(app, doc, bodies: list[str], views=["top","front"], sheet_name=None, background=None, scale=None, model=None) -> dict` - validates bodies against the part's design bodies (open part, `part._design_models`) BEFORE adding the sheet; size = union of those bodies' ranges; new sheet via `target_sheet`; `draft.add_views(..., sheet=new, size_mm=..., only_bodies=bodies)`; every view `set_bodies(only=bodies)`.
- [ ] Unit test: unknown body -> ValueError listing names, no AddSheet call.
- [ ] Implement, PASS, commit.

### Task 6: get_draft_info reads sections / details; docs; version

**Files:** `se/draft.py` `_view_info` (+ `cutting_planes: [{caption, section_view}]`, `detail_of` for type 5 views where readable), `app.py` INSTRUCTIONS drawing paragraph, `README.md` tool list, `CHANGELOG.md` 0.15.0, `pyproject.toml` 0.15.0, `dev/CLAUDE.md` status, `dev/scripts/tool_guide.py` regenerate.
- [ ] Unit suite PASS; stdio smoke lists 83 tools. Commit.

### Task 7: Live test on the open drawing

**Files:** Create `tests/live/live_drawing_views.py <draft name>`
- Adds on the active sheet: a section (middle, vertical) -> checks caption "SECTION", type 4, box inside the sheet; flip; a section to "SECTION VIEWS" (target sheet views +1); a detail with place_mm; set_view_bodies only=[first body] on a test view; component views of one body on a new sheet; make-room on a THROWAWAY sheet holding a copy of the main views. Deletes every view / sheet it added (by name recorded), restores, prints PASS/FAIL count; draft never saved.
- [ ] Run ONLINE on the user's open draft, all PASS; record findings in G58; commit.

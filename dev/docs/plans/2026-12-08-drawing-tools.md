# Drawing tools (new_drawing + add_drawing_views) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Two MCP tools: `new_drawing` creates a draft for a saved part that has none (part linked), and
`add_drawing_views` places top / front / right + a shaded dimetric at a standard scale on a draft's active sheet.

**Architecture:** Pure layout maths (scale, free area, view centres) in a new `se/draft_layout.py` (unit-tested
without Solid Edge); COM work in `se/draft.py` (next to the existing draft reads); tools in a new
`tools/drawings.py`; the safety rules widened in `core/environment.py` + `core/safety.py`.

**Tech Stack:** Python 3.11, mcp 2.3 (`MCPServer`), pywin32 COM on the worker thread, pytest.

**Spec:** `dev/docs/specs/2026-12-08-drawing-tools-design.md`

## Global Constraints
- Paths below are relative to `solid-edge-mcp/`. Unit tests: `.venv\Scripts\python.exe -m pytest tests/unit -q`.
- Never `Save`, `Close`, check in / out a draft online; offline only `SaveAs` to a NEW scratch path
  (`unique_scratch_path`). Never `Recompute`, `UpdateAll`, `Documents.Close()`.
- Generic: no "Company", template names or company layout numbers in server code, instructions or tool descriptions
  (`test_instructions_and_tool_descriptions_are_generic`).
- Tool args / returns in mm; scales as text "1:8" plus factor 0.125.
- Every COM call on the worker thread; tool jobs return plain data. Writes go through `_write` (logged).
- Online `Documents.Add` runs with alerts ON (as new_part) so Teamcenter dialogs reach the user.
- Version 0.13.0, 78 tools.

## Review Focus
- Part not saved (online new part) -> new_drawing refuses with "save the part first", creates nothing.
- Part already has a drawing open / beside it -> `created: false` with the drawing named; no second draft.
- Very large or very small part -> scale still standard, views inside the free area (fallback 2 sig figs).
- Saved Teamcenter draft that is read-only (not checked out) or without the edit grant -> refused, nothing placed.
- Draft with several model links and no `model` arg -> error listing the links.

---

### Task 1: Layout maths (`se/draft_layout.py`)

**Files:**
- Create: `src/solid_edge_mcp/se/draft_layout.py`
- Test: `tests/unit/test_draft_layout.py`

**Interfaces:**
- Produces:
  - `STANDARD_SCALES: tuple[float, ...]` = reciprocals of 1, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 16, 20, 24, 25, 30,
    40, 48, 50, 100 (as factors 1.0, 0.5, ...).
  - `standard_scale(fit: float) -> float`: largest standard factor <= fit; above 1 -> 1.0; below 1/100 ->
    `1 / ceil_2sig(1 / fit)` (1/137 -> 1/140).
  - `parse_scale(scale: str | float) -> float`: "1:8" -> 0.125, "2:1" -> 2.0, 0.125 -> 0.125; bad text -> ValueError.
  - `scale_text(factor: float) -> str`: reuse/move `draft._scale_text` here (draft.py imports it).
  - `free_area(sheet_w: float, sheet_h: float, title_boxes: list[tuple[float,float,float,float]], margin: float = 10.0) -> tuple[float,float,float,float]`
    (mm). No boxes -> sheet minus margin. Else U = union box of title_boxes; the candidates are the four strips
    of the margin-reduced sheet outside U (left: x1 = U.x0 - margin; right: x0 = U.x1 + margin; below:
    y1 = U.y0 - margin; above: y0 = U.y1 + margin); return the one with the largest area.
  - `plan_views(size_mm: tuple[float,float,float], area: tuple, views: list[str], scale: float | None = None, gap: float = 25.0, border: float = 12.7) -> dict`
    -> `{"scale": f, "dimetric_scale": f2 | None, "centers": {"front": (x, y), "top": ..., "right": ..., "dimetric": ...}}`
    in sheet mm. size = (W along X, D along Y, H along Z). View boxes (incl. 12.7 border): front W*s x H*s,
    top W*s x D*s, right D*s x H*s. Front box bottom-left at (area.x0, area.y0); top above front (+gap);
    right to the right of front (+gap). Fit: s_fit = min((aw - gap*k_w - border*n_w) / sum widths, same for h)
    over the views present; s = standard_scale(s_fit) unless `scale` given. Dimetric corner = right of the top
    view's column and above the right view (x from right box x0 or front x1+gap, y from max(front,right) top + gap)
    to area top-right; dimetric span estimate 0.94W+0.47D wide, 0.97H+0.35(W+D) high (make_draft.py);
    dimetric_scale = standard_scale(fit in corner), capped at s. Views list must contain "front" if it contains
    "top" or "right" -> ValueError otherwise. Unknown view name -> ValueError.

- [ ] **Step 1: Write the failing tests**

```python
from solid_edge_mcp.se import draft_layout as L

def test_standard_scale_rounds_down():
    assert L.standard_scale(0.13) == 0.125
    assert L.standard_scale(0.125) == 0.125
    assert L.standard_scale(0.11) == 0.1
    assert L.standard_scale(3.0) == 1.0
    assert abs(1 / L.standard_scale(1 / 137) - 140) < 1e-6

def test_parse_and_text():
    assert L.parse_scale("1:8") == 0.125 and L.parse_scale("2:1") == 2.0 and L.parse_scale(0.2) == 0.2
    assert L.scale_text(0.125) == "1:8" and L.scale_text(0.4) == "1:2.5"
    with pytest.raises(ValueError):
        L.parse_scale("eight")

def test_free_area_right_title_strip():   # spike numbers: sheet 431.8 x 279.4, title text x 355-425
    a = L.free_area(431.8, 279.4, [(355.5, 9.6, 425.4, 249.9), (413.0, 9.6, 425.4, 11.6)])
    assert a == pytest.approx((10, 10, 345.5, 269.4))

def test_free_area_no_title():
    assert L.free_area(431.8, 279.4, []) == pytest.approx((10, 10, 421.8, 269.4))

def test_plan_nightstand_fits_at_standard_scale():   # 20 x 19 x 28 in (reference drawing ~1:8)
    area = (10, 10, 345.5, 269.4)
    p = L.plan_views((508, 482.6, 711.2), area, ["top", "front", "right", "dimetric"])
    assert p["scale"] in L.STANDARD_SCALES
    boxes = L.view_boxes((508, 482.6, 711.2), p)       # helper: centre + size -> (x0,y0,x1,y1) per view
    for b in boxes.values():
        assert area[0] - 0.01 <= b[0] and b[2] <= area[2] + 0.01 and area[1] - 0.01 <= b[1] and b[3] <= area[3] + 0.01
    assert not L.overlaps(list(boxes.values()))
    assert boxes["top"][1] > boxes["front"][3] and boxes["right"][0] > boxes["front"][2]

def test_plan_given_scale_and_subset():
    p = L.plan_views((508, 482.6, 711.2), (10, 10, 345.5, 269.4), ["front", "dimetric"], scale=0.1)
    assert p["scale"] == 0.1 and set(p["centers"]) == {"front", "dimetric"}

def test_plan_needs_front_for_folds():
    with pytest.raises(ValueError):
        L.plan_views((500, 500, 500), (10, 10, 345, 269), ["top"])

def test_plan_huge_part_still_inside():   # 5 m long
    area = (10, 10, 345.5, 269.4)
    p = L.plan_views((5000, 900, 800), area, ["top", "front", "right", "dimetric"])
    for b in L.view_boxes((5000, 900, 800), p).values():
        assert b[2] <= area[2] + 0.01 and b[3] <= area[3] + 0.01
```
(`view_boxes(size, plan) -> dict[str, tuple]` and `overlaps(boxes) -> bool` are part of the module's interface.)

- [ ] **Step 2: Run** `.venv\Scripts\python.exe -m pytest tests/unit/test_draft_layout.py -q` -> FAIL (module missing).
- [ ] **Step 3: Implement** the interface above in `se/draft_layout.py`; make `se/draft.py` import `scale_text`.
- [ ] **Step 4: Run** the new tests and the whole unit suite -> all pass.
- [ ] **Step 5: Commit** `git commit -m "Drawing layout maths: standard scales, free area, view plan"`

### Task 2: Safety: `new_drawing` action, drafts under the rules

**Files:**
- Modify: `src/solid_edge_mcp/core/environment.py` (ACTIONS + both POLICY "allowed" dicts + "server_may_modify" text)
- Modify: `src/solid_edge_mcp/core/safety.py` (`is_unsaved_draft`, `edit_problem`, `require_scratch`, docstrings)
- Modify: `src/solid_edge_mcp/tools/files.py` (allow_editing docstring: saved parts AND drawings)
- Test: `tests/unit/test_environment.py`, new `tests/unit/test_safety_drafts.py`

**Interfaces:**
- Produces: action `"new_drawing"` allowed ONLINE and OFFLINE; `safety.is_unsaved_draft(doc) -> bool` (no path,
  Type 2); `edit_problem(app, doc)` accepts Type 2 (draft) like parts; `require_scratch(app, doc, "modify")`
  accepts unsaved drafts (both environments) and, online with the grant, checked-out saved drafts. The confirm
  string stays "EDIT SAVED PARTS" (compatibility); text says "parts and drawings".

- [ ] **Step 1: Failing tests** with fake objects (`_App` already in test_environment for captions; add a fake
  doc `SimpleNamespace(Path="", FullName="Draft3", Name="Draft3", Type=2, ReadOnly=False)` and a fake app with
  `Caption="Solid Edge 2026 - Teamcenter"`):
  - `env.allowed(env.ONLINE, "new_drawing") and env.allowed(env.OFFLINE, "new_drawing")`
  - `safety.is_unsaved_draft(unsaved_draft)` True; False for a draft with Path set, False for Type 1.
  - `require_scratch(online_app, unsaved_draft)` returns "Draft3".
  - saved draft (Path set, under a monkeypatched `seec_cache_path`), no grant -> `WriteRefused`;
    with `has_edit_grant` monkeypatched True -> returns FullName; same but `ReadOnly=True` -> `WriteRefused`.
  - type 3 (assembly) saved with grant -> `WriteRefused` ("not a part or drawing").
- [ ] **Step 2: Run** -> FAIL.
- [ ] **Step 3: Implement.** Keep the parts behaviour byte-for-byte; add drafts beside it.
- [ ] **Step 4: Run** whole unit suite -> pass.
- [ ] **Step 5: Commit** `git commit -m "Safety: new_drawing action; drafts under the unsaved / edit-grant rules (user 2026-12-08)"`

### Task 3: `new_drawing` (se + tool)

**Files:**
- Modify: `src/solid_edge_mcp/se/draft.py` (add `existing_drawing`, `new_drawing`)
- Create: `src/solid_edge_mcp/tools/drawings.py`; Modify: `src/solid_edge_mcp/tools/__init__.py` (import it)
- Modify: `tests/unit/test_server.py` (tool count 77)

**Interfaces:**
- Consumes: Task 2 action; `templates.resolve_template`, `register_tc_new_doc`, `unique_scratch_path`.
- Produces:
  - `draft.existing_drawing(app, part) -> dict | None`: `{"source": "open", "document": name}` for an open draft
    (Type 2) whose `ModelLinks` FileName equals the part FullName (case-insensitive), else
    `{"source": "file", "path": ...}` for `<part dir>/<part stem>.dft` on disk, else None.
  - `draft.new_drawing(app, part, template: str) -> dict`: refuses non-part (`PART_TYPES`) and unsaved part
    (`ValueError("... has never been saved: a drawing links to a file. Save the part first.")`); existing ->
    `{"created": False, "existing_drawing": ..., "part": FullName}`; else `require_allowed(app, "new_drawing")`,
    template must be `.dft`, `Documents.Add("SolidEdge.DraftDocument", path)`, online `register_tc_new_doc`,
    offline `SaveAs(unique_scratch_path("", part stem, ".dft"))` under `quiet_alerts`; `ModelLinks.Add(FullName)`.
    Returns `{"created": True, "document": name-or-path, "saved": bool, "template", "part", "active_sheet",
    "working_sheets": [...], "next": "add_drawing_views(draft=...)"}`.
  - Tool `new_drawing(document: str | None = None, template: str | None = None) -> dict` (WRITE): no template ->
    `{"needs_template": True, "templates": list_templates("draft")}` (like new_part). Logged via `_write`.

- [ ] **Step 1:** update tool count to 77 and add `"new_drawing"` to any expected-name list in test_server.
- [ ] **Step 2: Run** unit -> FAIL.
- [ ] **Step 3: Implement.** Docstring generic; says online the draft stays unsaved for the user, offline it is in scratch.
- [ ] **Step 4: Run** unit -> pass (incl. generic-words test).
- [ ] **Step 5: Commit** `git commit -m "new_drawing: draft for a saved part that has none, part linked"`

### Task 4: `add_drawing_views` (se + tool)

**Files:**
- Modify: `src/solid_edge_mcp/se/draft.py` (add `add_views`)
- Modify: `src/solid_edge_mcp/tools/drawings.py`; `tests/unit/test_server.py` (78)

**Interfaces:**
- Consumes: Task 1 `free_area`, `plan_views`, `parse_scale`, `scale_text`, `view_boxes`, `overlaps`; Task 2 guards.
- Produces: `draft.add_views(app, doc, views: list[str], scale, model: str | None, area_mm: list | None, sheet: str | None) -> dict`
  and tool `add_drawing_views(draft: str, views: list[str] = ["top","front","right","dimetric"], scale: str | float | None = None, model: str | None = None, area_mm: list[float] | None = None, sheet: str | None = None) -> dict`
  (job: `doc = _scratch_doc(app, draft)` then `_require_type(doc, DRAFT_TYPES, ...)`).
- Steps inside `add_views`: pick link (only one / match `model` by file name / error listing links); pick sheet
  (active or by name, working sheets only); model size = linked part's design-body exact range union if the part
  is open (found by FullName), else ValueError "open the part so its size can be read"; title
  boxes = `sheet.Background.TextBoxes` ranges; area = `area_mm` or `free_area`; existing view boxes on the sheet
  -> if the planned boxes overlap any, raise ValueError naming them; place with `AddPartView` (orientation 4 front,
  17 dimetric; type 0) and `AddByFold(front, 1 up / 3 right, x, y)`; move each to its planned centre with
  `Range()` + `SetOrigin` (G18 `move_to`); dimetric `Shading = True`; `quiet_alerts` around the adds.
  Return `{"draft", "sheet", "scale": "1:8", "scale_factor", "dimetric_scale", "area_mm", "views": {name: {"box_mm": [...]}}, "outside_area": [...]}`.

- [ ] **Step 1:** tool count 78. **Step 2:** run -> FAIL. **Step 3:** implement. **Step 4:** unit -> pass.
- [ ] **Step 5: Commit** `git commit -m "add_drawing_views: top / front / right + shaded dimetric at a standard scale"`

### Task 5: Live test, docs, version

**Files:**
- Create: `tests/live/live_drawing.py` (pattern of live_union.py: in-process `worker.start()`, `mcp.call_tool`)
- Modify: `pyproject.toml` (0.13.0), `CHANGELOG.md`, `README.md` tool list, `app.py` INSTRUCTIONS (one generic
  line: new_drawing then add_drawing_views), `dev/docs/gotchas.md` (G55 from the spike + live results),
  `dev/CLAUDE.md` (status + safety rule 3 user decision 2026-12-08), tool guide (`dev/scripts/tool_guide.py`).

- [ ] **Step 1: Live checks ONLINE** on the open saved part (arg: part name): new_drawing without template ->
  needs_template; with the Teamcenter draft template -> created, unsaved, link = part path; second call ->
  created False (open draft found); add_drawing_views -> 4 views, standard scale, all inside area, no overlaps,
  dimetric shaded (read back `get_draft_info`); add_drawing_views again on the same sheet -> refused (overlap);
  unsaved new part -> new_drawing refused "Save the part first".
- [ ] **Step 2: Live checks OFFLINE** (when the user switches Teamcenter off): scratch part via new_part +
  add_panels -> new_drawing saved in scratch -> add_drawing_views ok; a non-scratch saved draft -> refused.
- [ ] **Step 3:** unit suite + `tests/live/stdio_smoke.py` (78 tools) -> pass.
- [ ] **Step 4:** close own unsaved test drafts online (memory rule close-test-parts-online), docs above.
- [ ] **Step 5: Commit** `git commit -m "0.13.0: drawing tools; live_drawing; docs"`

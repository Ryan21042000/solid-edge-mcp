# Build Sketch Preview Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `build_steps(..., preview=true)` draws the planned build as a wireframe picture (3D + front + side, grid,
overall size, body names) without touching Solid Edge, and lists every step it could not draw.

**Architecture:** New COM-free package `solid_edge_mcp/preview/`: `simulate.py` turns the validated step list into
bodies made of prisms (outline loop + extrusion vector, mm), `render.py` draws them with Pillow into
`<data>\previews\`. `tools/batch.py` gains `preview: bool = False`; preview runs `_prepare` then the simulation in a
thread (like `trace_outline`) and returns `[Image, json text]`.

**Tech Stack:** Python 3.11, mcp 2.3 (`mcp.server.mcpserver.Image`), Pillow (already bundled for trace), pytest.

**Spec:** `dev/docs/specs/2026-12-18-build-sketch-preview-design.md`

## Global Constraints
- Branch `build-sketch` (user: "do this on a test branch"); merge to main only after the user's OK.
- Preview never calls the COM worker, never opens / changes a document; `document` may be "" in preview.
- No numpy needed (Pillow + math only); Pillow imported inside `render.py` only.
- Tool descriptions stay generic (guard `tests/unit/test_server.py::test_instructions_and_tool_descriptions_are_generic`).
- Lengths in steps are in each step's `units` (filled from build `units` by `_prepare`), mm inside the simulation,
  results in the build's units (`units` arg, default "mm"); `add_panel` takes `*_mm` always.
- Plane mapping (from sketch_rectangle's docstring): top (a, b) -> (a, b, off), normal +Z; front (a, b) ->
  (a, -off, b), normal -Y; right (a, b) -> (off, a, b), normal +X.
- Picture ~1500 x 900 px, white background; saved as `<data>\previews\preview_<yyyymmdd-hhmmss>.png`; files there
  older than 14 days deleted on each preview.
- Run unit tests with `.venv\Scripts\python.exe -m pytest tests/unit -q` from `solid-edge-mcp\`.

## Review Focus
- A step referencing a body that doesn't exist yet (typo, or created by a not-drawn step): goes to `not_drawn`
  with reason "body '<name>' not drawn", never a crash. Test in Task 2.
- `$n.profile_id` pointing at a sketch on an `add_plane` plane id: sketch AND its extrude land in `not_drawn`.
  Test in Task 1.
- Inch build with mixed steps (`add_panel` in mm + `add_panels` in inches): boxes come out consistent in the
  build's units. Test in Task 2.
- A preview of 0 drawable bodies (only rounds / holes): still returns a picture with "nothing to draw" and the full
  not_drawn list. Test in Task 3.
- `steps_file` with `preview=true`: same as `steps`. Test in Task 4.

---

### Task 1: Simulation core - sketches, planes, extrude add / cut, references

**Files:**
- Create: `src/solid_edge_mcp/preview/__init__.py` (empty docstring), `src/solid_edge_mcp/preview/simulate.py`
- Test: `tests/unit/test_preview_simulate.py`

**Interfaces:**
- Consumes: the `calls` list from `tools/batch.py::_prepare` (dicts with `n`, `tool`, `label`, `args`, `owner`).
- Produces:
  - `@dataclass Solid: loop: list[tuple[float,float,float]]; vec: tuple[float,float,float]; cut: bool = False`
    (mm; a prism = the loop and the loop + vec, joined).
  - `@dataclass Body: name: str; solids: list[Solid]` and `def box(self) -> tuple[float,...] | None` (min xyz,
    max xyz over non-cut solids, mm).
  - `@dataclass Sim: bodies: dict[str, Body]; cuts: list[tuple[str, Solid]]; not_drawn: list[dict]; drawn: int`
  - `def simulate(calls: list[dict]) -> Sim`
  - `def to_units(v: float, units: str) -> float` / `from_units` (mm <-> "in"/"mm").

- [ ] **Step 1: Create branch** `git switch -c build-sketch` (in `c:\RYAN\SE MCP`).
- [ ] **Step 2: Write failing tests**

```python
def calls(*steps):  # helper: run the real _prepare with every tool schema, document "P"
    ...
def test_rectangle_extrude_add_top_inches():
    s = simulate(calls({"tool": "add_body", "name": "TOP"},
                       {"tool": "sketch_rectangle", "plane": "top", "offset": 30, "x": -12, "y": -10,
                        "width": 24, "height": 20, "units": "in"},
                       {"tool": "extrude", "profile_id": "$2.profile_id", "distance": 1, "units": "in"}))
    assert approx_box(s.bodies["TOP"], "in") == [-12, -10, 30, 12, 10, 31]
def test_front_plane_maps_to_minus_y_and_reverse_direction(): ...   # front offset 2 -> y = -2, reverse = +Y
def test_symmetric_extrude_centres_on_plane(): ...
def test_cut_is_kept_as_cut_not_subtracted():  # cut through_all on TOP -> s.cuts == [("TOP", solid)], TOP box unchanged
def test_circle_and_shape_and_points_outlines(): ...  # circle d=2 box 2x2; ellipse 4x2; polygon points box
def test_sketch_profile_corners_with_radius_box(): ...  # corners [[-5,-5,1],[5,-5,1],[5,5,1],[-5,5,1]] -> box 10x10
def test_sketch_on_add_plane_id_not_drawn():
    # add_plane step + sketch on "$1.plane_id" + extrude -> both in not_drawn (reason mentions the plane), no body
```

- [ ] **Step 3: Run** `pytest tests/unit/test_preview_simulate.py -q` -> FAIL (module missing).
- [ ] **Step 4: Implement `simulate.py`.** One handler per tool in a dict `HANDLERS[tool](sim, call, state)`;
  `state` keeps `profiles: {step n: (loop, normal)}` and `owner`. A `"$n.profile_id"` arg resolves to step n's
  stored profile (store under the step number; no fake ids). Arcs / circles / ellipses sampled at 32 points per
  full turn; `sketch_from_points(smooth=true)` drawn through its points as a polygon; `sketch_profile` corners:
  fillet arc of radius r at each corner (8 points per arc), r = 0 sharp. Extrude add: target = `args["body"]` or the
  call's `owner`; cut: one Solid with `cut=True` per name in `cut_bodies`, through_all = from the plane through
  the far side of that body's box along the normal (both directions if the plane lies inside the box).
  Anything not handled -> `not_drawn.append({"n", "tool", "label", "reason"})`.
- [ ] **Step 5: Run** the tests -> PASS.
- [ ] **Step 6: Commit** `feat(preview): simulate sketches + extrude for build sketch`.

### Task 2: Simulation - boxes, rods and body operations

**Files:**
- Modify: `src/solid_edge_mcp/preview/simulate.py`
- Test: `tests/unit/test_preview_simulate.py`

**Interfaces:**
- Produces: handlers for `add_panel`, `add_panels`, `add_rod`, `mirror_body`, `pattern_body`, `edit_body`,
  `move_faces` (whole_body only), `delete_body` (dry_run=false only; dry_run true = no change), `rename_body`,
  `union`, and no-change tools `show_sketches`, `set_color`, `set_material`, `toggle_construction`, `list_*`,
  `get_*`, `measure*`, `check_design` (counted as drawn, nothing to draw).

- [ ] **Step 1: Write failing tests**

```python
def test_panels_inch_and_panel_mm_mix(): ...   # add_panels (in) + add_body/add_panel (mm) -> both boxes right in "in"
def test_mirror_right_at_zero_flips_x(): ...   # LEFT box [-26.5..-22.25] -> RIGHT [22.25..26.5]
def test_pattern_body_copies_named(): ...      # count 3, spacing 10 along x, names ["B2","B3"] -> 3 bodies
def test_edit_body_move_and_new_max(): ...     # move [0,0,2]; new_max [None, None, 40] stretches z
def test_move_faces_whole_body_rotate_copy(): ...  # angle 90 about z through origin, copy_name -> new body box rotated
def test_delete_rename_union(): ...            # union keeps first name (or new_name) with all solids
def test_step_on_missing_body_goes_to_not_drawn():  # mirror_body of "NOPE" -> not_drawn reason "body 'NOPE' not drawn"
def test_add_round_and_holes_listed(): ...     # add_round, add_holes -> not_drawn with their labels; boxes unchanged
```

- [ ] **Step 2: Run** -> FAIL.
- [ ] **Step 3: Implement.** Rod = 32-point circle loop square to start->end, vec = end - start. `edit_body`
  new_min / new_max: map the body's old box to the new box per axis (linear) on every point; `move` adds the
  vector. `move_faces` whole_body: `direction`+`distance` translate, `angle`+`axis`/`axis_start`/`axis_end`
  rotate (degrees, right-hand rule); `copy_name` makes a new body instead of moving. Units per call
  (`args.get("units", "mm")`).
- [ ] **Step 4: Run** -> PASS. **Step 5: Commit** `feat(preview): body operations in build sketch`.

### Task 3: The picture

**Files:**
- Create: `src/solid_edge_mcp/preview/render.py`
- Test: `tests/unit/test_preview_render.py`

**Interfaces:**
- Consumes: `Sim` (Task 1), `core.paths.DATA_DIR`.
- Produces: `def render(sim: Sim, units: str, out_dir: Path | None = None, title: str = "") -> tuple[Path, dict]`
  -> (png path, summary dict `{"bodies": {name: [6 numbers in units]}, "overall": [W, D, H], "drawn_steps",
  "not_drawn", "picture"}`); `def prune(folder: Path, days: int = 14) -> int`.

- [ ] **Step 1: Write failing tests**

```python
def test_render_writes_png_of_size(tmp_path):   # a 2-body sim -> PNG exists, Image.open(p).size == (1500, 900)
def test_summary_overall_in_inches(tmp_path):    # overall == [24, 20, 31] for the Task 1 nightstand top + base
def test_nothing_to_draw_still_pictures(tmp_path):  # sim with only not_drawn -> PNG written, summary bodies == {}
def test_prune_removes_old_only(tmp_path):        # one file mtime 15 days ago, one new -> prune returns 1
```

- [ ] **Step 2: Run** -> FAIL.
- [ ] **Step 3: Implement.** Layout: 3D view left (x 0-900), front view top right, right-side view bottom right.
  3D projection: dimetric from front-left above (yaw -30 deg, pitch 20 deg; viewer at -Y); each view scaled to fit
  its frame with 8 % margin. Edges of a prism: loop segments at both ends + one line per loop vertex when the
  loop has <= 8 points, else 4 evenly spaced (round outlines stay clean). Bodies dark grey (#333), lines 2 px; cuts
  red (#d22) dashed (8 px on / 6 off); grid light (#e4e4e4) with labelled lines in the side views: inches step 1
  with labels every 6 (or 2 / 12 when the overall size > 120"), mm step 25 / labels 100 (or 100 / 500 > 3000 mm);
  overall W / D / H as dimension lines with arrowheads and text in units (inches to 1/16 as `24 1/2"`). Body name
  labels on the 3D view at each body's box centre, skipped when a label box would overlap one already placed.
  Bottom line: "N bodies, W x D x H <units>, M steps not drawn: add_round x5, ...". Font = the trace overlay's
  `_font` (import from `..trace.overlay`).
- [ ] **Step 4: Run** -> PASS; open one PNG with Read and look at it (lines visible, labels readable).
- [ ] **Step 5: Commit** `feat(preview): wireframe picture for build sketch`.

### Task 4: `build_steps(preview=true)`

**Files:**
- Modify: `src/solid_edge_mcp/tools/batch.py` (signature, docstring, preview branch at the top of `build_steps`)
- Test: `tests/unit/test_build_steps.py`

**Interfaces:**
- Consumes: `simulate(calls)` (Task 1), `render(sim, units, title=...)` (Task 3).
- Produces: `build_steps(..., preview: bool = False)`; decorator `@mcp.tool(annotations=WRITE, structured_output=False)`;
  preview returns `[Image(path=...), json.dumps(summary | {"preview": True, "units": ..., "note": ...})]`; a normal
  build still returns its dict (check the client still gets the same JSON text, see Step 1 last test).

- [ ] **Step 1: Write failing tests**

```python
def test_preview_draws_and_never_touches_solid_edge(monkeypatch):
    # monkeypatch app.worker.run to raise; build_steps(document="", steps=[...nightstand...], units="in", preview=True)
    # -> list of 2; json part has preview True, bodies, not_drawn
def test_preview_with_steps_file(tmp_path): ...       # same steps from a .json file -> same bodies
def test_preview_bad_list_reports_problems(): ...     # unknown tool -> json has problems, no Image, nothing drawn
def test_normal_build_result_unchanged_over_mcp(): ... # mcp.call_tool("build_steps", validate_only=True ...) text
                                                      # content parses to the same dict keys as before
```

- [ ] **Step 2: Run** -> FAIL.
- [ ] **Step 3: Implement.** Preview branch right after `_prepare`: problems -> return `[json.dumps(...)]`;
  else `sim = await asyncio.to_thread(simulate, calls)`, `path, summary = await asyncio.to_thread(render, sim,
  units or "mm", None, title)`; log with `_log_call("build_steps", "read", ...)`. `document` required only when
  not preview (preview: `document: str = ""` default). Docstring paragraph (generic wording):
  "preview=true: nothing is built and Solid Edge is not touched - the steps are drawn as a wireframe picture (3D,
  front and side views, grid, overall size, body names) and returned with each body's box and the steps that
  could not be drawn (rounds, holes, face edits ... are listed, cuts drawn dashed, not subtracted). Show it, and
  build with the same steps after the user's go."
- [ ] **Step 4: Run** `pytest tests/unit -q` -> all pass (incl. the generic guard).
- [ ] **Step 5: Commit** `feat: build_steps preview=true (build sketch)`.

### Task 5: Docs, skills, tool guide

**Files:**
- Modify: `solid-edge-mcp/README.md` (build_steps line), `solid-edge-mcp/CHANGELOG.md` (Unreleased: build sketch),
  `skills/.claude/skills/casegoods/SKILL.md`, `skills/.claude/skills/edit-part/SKILL.md`,
  `skills/.claude/skills-off/seating/SKILL.md` (one rule each), `dev/docs/SE MCP Tool Guide.xlsx` (regenerate
  with `scripts/tool_guide.py`, system Python), `dev/CLAUDE.md` status line.

- [ ] **Step 1:** Skill rule (same text in each): "**Sketch first (on request):** when the user asks to sketch /
  preview / see the plan first, call `build_steps(..., preview=true)` with the exact steps, show the picture, list
  what it could not draw, and wait for their go; then `build_steps` with the SAME steps. Otherwise build directly."
- [ ] **Step 2:** README / CHANGELOG / status lines; regenerate the tool guide.
- [ ] **Step 3:** `pytest tests/unit -q` -> pass. **Commit** `docs: build sketch preview`.

### Task 6: Branch check

- [ ] **Step 1:** stdio smoke: start the server over stdio, list tools (126), call `build_steps` preview with the
  nightstand steps -> image + json content.
- [ ] **Step 2:** Replay 3 real steps files from this week's panel chats (local copies, not committed) through
  preview; look at each PNG; note anything misdrawn in the spec's "Built" section.
- [ ] **Step 3:** Whole-branch review; push the branch (`git push -u origin build-sketch`); report to the user:
  how to try it (needs the dev server: a new chat in `SE MCP\skills`), what it draws, merge on their OK.

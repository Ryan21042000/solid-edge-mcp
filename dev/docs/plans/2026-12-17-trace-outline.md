# trace_outline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A read-only server tool `trace_outline` that turns one closed outline in a drawing (PDF page or image) into
model-ready points for `sketch_from_points(smooth=true)`, with an overlay picture and self-checks.

**Architecture:** Pure numpy / pillow / pypdfium2 package `solid_edge_mcp/trace/` (no COM), called from
`tools/trace.py` in a thread (`asyncio.to_thread`), never on the COM worker. The algorithm is the 2026-12-17 spike
(`dev/explore/trace_outline_spike.py`, `trace_hidden_spike.py`) made into functions.

**Tech Stack:** Python 3.11, numpy 2.4.6, pillow 12.2.0, pypdfium2 5.15.0, mcp 2.x MCPServer, pytest.

**Spec:** `dev/docs/specs/2026-12-17-trace-outline-design.md`

## Global Constraints
- Server stays generic: no domain words in the description / INSTRUCTIONS (guard test `DOMAIN_WORDS`).
- Read-only: never touches Solid Edge or the source; writes only PNGs into `<scratch>\traces\`.
- Dependencies pinned as in `installer/build_exe.ps1`: `pypdfium2==5.15.0`, `pillow==12.2.0`, `numpy==2.4.6`;
  imported lazily (server start must not need them; a missing one = a clear ToolError).
- No scipy / OpenCV; no per-pixel Python loops (row runs + numpy).
- Version bump small: 1.0.2 -> 1.0.3 (user: "we are not hitting the 1.1.0 yet").
- Coordinates in the tool args: page fractions of the displayed page (rotation applied), top-left origin.

## Review Focus
1. A PDF page with /Rotate 90 (the real CAD drawings): region / seed fractions must match the page as displayed
   -> test with a rotated synthetic PDF.
2. A region that holds text and dimension numbers next to the outline: text must not become the shape -> the
   busy-drawing test has text-like blobs inside the region.
3. The user passes width AND height that disagree (blank size vs drawn outline): result still returned with a
   warning, never an error -> test_xy_mismatch_warns.
4. A huge page (36 x 24 in) at 300 dpi: render only the region and cap ~12 MP -> test_region_pixel_cap.
5. Seed placed on the line itself (Claude's rough click): nearest closed area, not an error -> test_seed_on_line.

---

### Task 1: dependencies + loading (`trace/load.py`, `trace/scale.py`)

**Files:** Create `src/solid_edge_mcp/trace/__init__.py`, `trace/load.py`, `trace/scale.py`;
modify `pyproject.toml` (deps); test `tests/unit/test_trace.py`.

**Interfaces (produces):**
- `class TraceError(ValueError)` in `trace/__init__.py` (message = reason + fix).
- `@dataclass Region: rgb (H,W,3 uint8), origin (x0, y0) px in the full rendered page, page_px (W, H),
  dpi (float | None for images), page_count, page_size_in (w, h) | None` + `to_px(fx, fy) -> (x, y)` region px.
- `load_region(source: str, page: int, region: list[float] | None, dpi: float = 300, max_px: float = 12e6) -> Region`
  (region None = whole page; PDF rendered for the region only, dpi lowered to stay under max_px).
- `parse_scale(text: str) -> float` = real length per paper length (`"1:16"` -> 16, `"3/4\"=1'-0\""` -> 16,
  `"1 1/2\"=1'-0\""` -> 8); TraceError for "NTS" / garbage.

- [ ] Tests: `test_parse_scale` (the three values above + error), `test_load_png_region`, `test_load_pdf_rotated`
  (pillow PDF, rotated page via pypdfium2 `set_rotation(90)` saved, fractions match the displayed page),
  `test_bad_page` (TraceError naming the page count), `test_region_pixel_cap`.
- [ ] Install the three pins into the dev venv; implement; tests pass; commit.

### Task 2: outline (`trace/outline.py`)

**Interfaces (produces):** `trace(region: Region, *, width=None, height=None, scale=None, units="in",
drawn_angle: float | str = 0, axis=None, seed=None, mode="outer", lines="all", points=60, hidden=None) -> dict`
with keys `points, size, area, perimeter, px_per_unit, xy_scale_ratio?, drawn_angle_deg, fit_mean, fit_max,
settings, warnings, curve_px, points_px` (the last two in region px, for the overlay). Helpers from the spike:
`ink_levels`, `grow` / `shrink` (shift_or / shift_and), `label`, `contour`, `smooth_closed`, `find_shape`,
`refine`, `place`, `resample`, `fit_error`.

Settings order (spike): thresholds 100 then 170, gap closing 1, 2, 4, 6, 9 px; neutral ink = chroma <= 60;
bold = opening by 1 px; spur removal = opening by gap + 3; notch closing gap + 3; outlier clamp 2 px from a
6-neighbour smoothing; resample weight `seg * (1 + 2 * min(turn / mean_turn, 4))`; fit = closed Catmull-Rom.
Accept a shape when > 3 % of the region and not touching the border. Angle: drawn_angle CCW +, output rotated by
-drawn_angle; "auto" = min-area rectangle with the long side horizontal; `axis` = two page points -> angle,
normalised to (-90, 90]. Width / height -> separate x / y scale, warning when |ratio - 1| > 0.5 %.

- [ ] Tests (synthetic pillow drawings, ~1200 x 900 px, 3 px black outline): `test_ellipse_size_area`
  (size within 0.5 %, area within 1 %), `test_concave_blob`, `test_busy_drawing` (tangent thin extension lines,
  teal / orange dimension lines, an orange line crossing the outline, a split line running out of the region,
  text-like blobs), `test_bold_ignores_inner_thin_line`, `test_rotated_auto_and_given`, `test_two_overlapping_seed`,
  `test_tapered_axis`, `test_xy_mismatch_warns`, `test_seed_on_line`, `test_scale_string_pdf`,
  errors: `test_open_outline_error`, `test_region_cuts_outline_error`, `test_seed_outside_error`.
- [ ] Implement; tests pass; commit.

### Task 3: hidden completion (`trace/hidden.py`)

**Interfaces:** `complete_hidden(a, bold, thin, S_mask, O_mask, through_px) -> np.ndarray` dense contour px
(visible part + snapped bridge); used by `trace()` when `hidden={"behind": [x, y], "through": [[x, y], ...]}`.
Spike values: "against O" = S contour within 14 px of O; back off 12 contour px each end; tangents from 40 px
back; L1, L2 grid 0.2-4.0 x chord (39 steps); score = coverage of thin ink grown 2 px (ends 20 samples cut) -
0.05 * sum(max(guide_dist - 8, 0)); snap windows 6, 4, 3, 3 px, darkness `140 - a` on thin ink, 3 smoothing
passes each, ends fixed.

- [ ] Test `test_hidden_with_decoy`: shape S whose right end runs dashed (thin) behind a bold shape O, a denser
  decoy dashed circle inside O near the hidden arc; with one `through` point on the true arc the size is within
  1 % of S's true size; error when `through` is missing.
- [ ] Implement; tests pass; commit.

### Task 4: overlay + preview (`trace/overlay.py`) and the tool (`tools/trace.py`)

**Interfaces:** `save_overlay(region, curve_px, points_px) -> Path`, `save_preview(region, region_fracs | None)
-> Path` (grid: 10 % on a page, a finer nice step 0.01 / 0.02 / 0.05 on a zoom; labels in page fractions);
`trace_outline(...)` async tool (READ_ONLY, structured_output=False) -> `[Image(path), json]`.
Preview when `region` is None or `preview=true`. `next` = one line naming sketch_from_points(..., smooth=true,
units). Errors: TraceError -> ToolError; logged like other reads (`_log_call`, `_log_problem`).

- [ ] Tests: `test_preview_page_grid`, `test_preview_zoom`, tool-level `test_tool_returns_image_and_json`
  (in-process `server.mcp.call_tool`), `test_server.py`: tool count 126, `trace_outline` in READ_TOOLS, guard green.
- [ ] Implement; INSTRUCTIONS line in `app.py`; version 1.0.3; tests pass; commit.

### Task 5: docs, real drawings, install
- [ ] Re-run the five spike drawings through the tool (local script `dev/explore/trace_outline_real.py`,
  gitignored; results like the spike's).
- [ ] README tool list, CHANGELOG 1.0.3, tool guide xlsx, gotchas / CLAUDE.md status line; skills: one line in
  casegoods `references/reading-drawings.md` (separate commit; the panel's pending lessons committed first).
- [ ] Build the exe (`installer/build_exe.ps1`) and install it here silently (server only, panel untouched:
  `/VERYSILENT /WORKSPACE="C:\RYAN\SE MCP\skills" /TASKS="desktop"`), after checking no chat runs the installed
  Python; verify the installed server lists 126 tools.

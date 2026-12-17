# Faster chats + panels from sketches: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure and cut the time a panel chat spends before / between Solid Edge actions, and build panels with
sketch + extrude instead of the Box command.

**Architecture:** A dev script drives claude.exe like the panel does and records timings and call counts. Speed
changes: tool search off (panel env + Design Engineer settings), shorter tool descriptions, split skills (Design
Engineer repo), `bodies_now` in write results (`app._write`). Panels: `se/part.add_panel` draws a closed 4-point
polygon profile and extrudes it into the pending body.

**Tech Stack:** Python 3.11 (server venv), pywin32 COM, mcp 2.3.0, C# add-in (.NET Framework), Claude Code CLI
2.1.337 (`%USERPROFILE%\.vscode\extensions\anthropic.claude-code-*\resources\native-binary\claude.exe`).

**Spec:** `dev/docs/specs/2026-12-08-speed-and-sketch-panels-design.md`

## Global Constraints
- Never use the Box command (`Models.AddBox*`) in the server. Subdivision `AddBox` is a different command: keep it.
- Tool names and arguments do not change.
- The server stays generic: `tests/unit/test_server.py::test_instructions_and_tool_descriptions_are_generic` passes.
- Never `Recompute()`; never start Solid Edge; measurement runs only create new / unsaved parts.
- Unit tests after every server change: `solid-edge-mcp\.venv\Scripts\python.exe -m pytest` (in `solid-edge-mcp`).
- Commit after each task (SE MCP auto-pushes on commit; Design Engineer is its own git repo).
- Release: server 0.12.0 in CHANGELOG; add-in version bump; no exe rebuild unless the user asks.

## Review Focus
1. A turned panel (`angle_deg` != 0) must land on the same corners as today - Task 5 live check compares with the
   expected_min / max the tool already computes.
2. A user's manual edit between two messages: `bodies_now` must not hide it - Task 4 keeps `changed_outside_server`
   and the instructions still say "list_bodies when it is set".
3. Parts with more than 60 bodies: `bodies_now` is replaced by a note - Task 4 unit test.
4. build_steps: steps run with IN_BATCH; `bodies_now` once at the end of the batch, not per step - Task 4 unit/live.
5. Tool search off makes every chat start bigger: Task 2 records start tokens and reverts if a chat costs more overall.

---

### Task 1: Measurement script + baseline

**Files:**
- Create: `dev/scripts/measure_chat.py`
- Create: `dev/docs/specs/2026-12-08-speed-measurements.md` (results table)

**Interfaces:**
- Produces: `python dev\scripts\measure_chat.py --label baseline [--env KEY=VALUE ...]` -> appends one table block to
  the results file and prints it.

- [ ] **Step 1: Write the script.** Runs claude.exe with the panel's flags (`-p --output-format stream-json --verbose
  --permission-mode acceptEdits --allowedTools <panel list> --disallowedTools AskUserQuestion --append-system-prompt
  <panel SystemNote>`), cwd `C:\RYAN\Design Engineer`, three prompts in one conversation (prompts 2-3 via `--resume
  <session_id>`):
  1. "What Solid Edge session is open?"
  2. "New part. Build an open bookcase in inches: 36 wide, 12 deep, 48 tall, 3/4 thick panels: Side L, Side R, Top,
     Bottom, Shelf 1, Shelf 2, and a 1/4 Back. Check it."
  3. "Make it 30 wide, then move Shelf 1 up 2 inches."
  Per prompt from the stream events (timed on arrival): seconds to the first `mcp__solid-edge__*` tool_use, total
  seconds, count of ToolSearch / Skill / Read / mcp tool calls / list_bodies, input + cache tokens of the first turn,
  total tokens (`result` event usage), cost if reported.
- [ ] **Step 2: Run the baseline** with Solid Edge open (note online / offline and model). Expected: three rows
  written. Leave the built part open for the user to inspect; no save.
- [ ] **Step 3: Commit** script + results.

### Task 2: Tools loaded up front + shorter descriptions

**Files:**
- Modify: `addin/SeChatAddIn/ClaudeSession.cs` (Start(): `psi.EnvironmentVariables["ENABLE_TOOL_SEARCH"] = "false"`)
- Create/modify: `C:\RYAN\Design Engineer\.claude\settings.json` (`{"env": {"ENABLE_TOOL_SEARCH": "false"}}`)
- Modify: `solid-edge-mcp/src/solid_edge_mcp/tools/*.py` (descriptions only)
- Create: `dev/scripts/tool_sizes.py` (lists tools over stdio, prints JSON size per tool and total, largest first)

- [ ] **Step 1:** `measure_chat.py --label tools-upfront --env ENABLE_TOOL_SEARCH=false`. Expected: 0 ToolSearch calls.
- [ ] **Step 2:** `tool_sizes.py`; trim descriptions of the largest tools (history, repeats of the server
  instructions); keep every rule a caller needs. Unit tests pass.
- [ ] **Step 3:** Re-measure (`--label tools-trimmed`). Keep the setting only if the totals improve; record numbers.
- [ ] **Step 4:** Add the env line to the panel and DE settings; build the add-in (version bump); commit both repos.

### Task 3: Split the skills (Design Engineer)

**Files:**
- Modify: `C:\RYAN\Design Engineer\.claude\skills\casegoods\SKILL.md` (core, target < 8 KB)
- Create: `C:\RYAN\Design Engineer\.claude\skills\casegoods\references\<topic>.md` (one per detail topic)

- [ ] **Step 1:** Map every section of SKILL.md to "core" or a named reference; show the map to the user before
  moving text.
- [ ] **Step 2:** Move text; each reference gets one line in SKILL.md: "Open references/X.md when <situation>".
- [ ] **Step 3:** Check: every old line is in the core or a reference (diff of sorted lines, ignoring moved headers).
- [ ] **Step 4:** Re-measure (`--label skills-split`); commit in Design Engineer.

### Task 4: `bodies_now` in write results

**Files:**
- Modify: `solid-edge-mcp/src/solid_edge_mcp/se/watch.py` (new pure function), `app.py` (`_write`, INSTRUCTIONS
  line ~99), `tools/bodies.py` (list_bodies description), `tools/batch.py` (build_steps: once at the end)
- Test: `solid-edge-mcp/tests/unit/test_watch.py`

**Interfaces:**
- Produces: `shape_bodies_now(boxes: dict[str, tuple[list[float], list[float], float]], units: str = "mm",
  cap: int = 60) -> dict` - input = `design._all_boxes(doc)` (mm). Output `{"units": u, "<name>": [minx, miny, minz,
  maxx, maxy, maxz], ...}`, rounded 0.1 for mm / 0.001 for in; over `cap` bodies -> `{"units": u, "count": n,
  "note": "more than 60 bodies: call list_bodies"}`.

- [ ] **Step 1: Failing tests** in test_watch.py: `test_bodies_now_mm` (one box (0,0,0)-(914.4,304.8,19.05) ->
  `[0.0, 0.0, 0.0, 914.4, 304.8, 19.1]`), `test_bodies_now_inches` (same box, units "in" -> `[0, 0, 0, 36.0, 12.0,
  0.75]`), `test_bodies_now_cap` (61 bodies -> `count == 61` and no body keys).
- [ ] **Step 2:** Run, expect FAIL (name not defined). Implement; run, expect PASS.
- [ ] **Step 3:** `_write`: when not batch and the result dict's document is a part, add
  `out["bodies_now"] = shape_bodies_now(_all_boxes(doc), args.get("units", "mm"))`. build_steps adds it once after
  the batch. Wrap in `safe` - a failure here must never fail the write.
- [ ] **Step 4:** INSTRUCTIONS + list_bodies description: "Each write result carries bodies_now (all bodies' boxes).
  Call list_bodies at the start of a chat or when a result has changed_outside_server; otherwise use bodies_now."
- [ ] **Step 5:** Unit tests pass; `tests/live/live_stretch.py` online passes; result shows bodies_now. Commit.

### Task 5: Panels from sketches

**Files:**
- Modify: `solid-edge-mcp/src/solid_edge_mcp/se/part.py:476-510` (`add_panel`)
- Modify: `dev/docs/gotchas.md` (new G-entry), `dev/CLAUDE.md` status

**Interfaces:**
- Consumes: `_polygon_profile(doc, "top", z_mm, pts_mm)` (part.py:538), the extrude add path
  (`doc.Models.AddFiniteExtrudedProtrusion(1, [prof], side, depth)` + `_consume_pending`).
- Produces: `add_panel(...)` with the same signature and result dict as today.

- [ ] **Step 1:** `grep -rn "AddBox" src` - list every Box command use (expected: only add_panel; subdivision ones
  stay).
- [ ] **Step 2:** Replace AddBoxByTwoPoints: profile = the 4 corners already computed (`corners`, in order around
  the rectangle) on the top plane at z; extrude `height_mm` toward +Z (check the side constant against the plane's
  normal the same way `extrude(direction="normal")` does). Keep `PMI.ShowDimensions=False`, expected_min / max check.
- [ ] **Step 3:** Live: `tests/live/live_design_tools.py`, `live_phase3.py`, `live_build_steps.py` OFFLINE; then a
  quick script: add_panel with angle_deg 0 / 30 / -45 and a z offset, compare `placement_check`. Expected: all pass,
  boxes equal to the expected corners within 0.01 mm.
- [ ] **Step 4:** Commit.

### Task 6: Full regression + release notes

- [ ] **Step 1:** Unit tests; ONLINE: live_online, live_units, live_move_faces, live_replace_face, live_selection,
  live_stretch, live_subdivision, live_surfacing, live_union + stdio_smoke; OFFLINE: every live test (as 2026-12-07:
  313/315 expected, the 2 live_fit_view "already fitted" checks are obsolete). The user switches Teamcenter on/off.
- [ ] **Step 2:** Final `measure_chat.py --label final`; summary table baseline vs final to the user.
- [ ] **Step 3:** CHANGELOG 0.12.0, pyproject version, dev/CLAUDE.md status, `scripts\tool_guide.py` if descriptions
  changed. Commit.

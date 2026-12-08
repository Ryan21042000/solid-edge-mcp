# Design: faster chats + panels from sketches (2026-12-08)

Approved approach: the user's picks from the 2026-12-08 planning chat. Later work, in this order: drafting (scope
still open, the user will describe it), then assemblies + deeper Teamcenter work (needs a review of the safety rules).

## Why
After the 2026-12-07 demo the user wants to push the server to its limit. Three things hold chats back today:
1. **Tool lookups.** The panel starts Claude Code with 76 solid-edge tools; Claude Code defers them, so Claude has to
   run ToolSearch before it can call a tool it has not loaded yet. Each lookup is a round trip.
2. **Skill reading.** Design Engineer's skills are big (casegoods SKILL.md 22.7 KB + references; ~57 KB of skills and
   CLAUDE.md together). Claude reads a lot before the first action.
3. **list_bodies before edits.** Claude calls list_bodies on its own before most edits to learn the current state
   (3rd most-called tool: 520 calls; 12 times right before stretch on 12-07/08). The server never requires it.

Separately, a colleague considers Solid Edge's Box command risky. User decision: **never use the Box command**;
panels are drawn as a sketch and extruded.

## Goals
- Less time from the user's message to the first Solid Edge action, and fewer calls per edit request, measured.
- add_panel / add_panels build with sketch + extrude; results identical to today (bodies, positions, sizes, names).

## Non-goals
- No change to how tools are called (names, arguments) - the skills and steps files keep working.
- No merging of tools (picked A over B for now; B only if loading all tools turns out heavy).
- Drafting, assemblies, Teamcenter: later projects.

## Anti-goals (a failure even if it "works")
- A panel that ends up a different size / place / body than today, or edits (stretch, move_faces, edit_body,
  replace_face, union, holes) that behave differently on the new panels.
- Claude acting on a stale picture of the part (skipping list_bodies when the user changed the part by hand).
- Domain rules leaking into the server (it stays generic; the skill split happens in Design Engineer).
- Chats getting slower or much more expensive overall because the tool list is loaded up front.

## Approaches considered
Tool loading: (A) load all tools at chat start with `ENABLE_TOOL_SEARCH=false` - **picked**, plus shorter tool
descriptions where they are long; (B) shrink / merge tools until Claude Code loads them on its own - more work, changes
tool calls; (C) keep lookups, the skill loads its whole tool set in one ToolSearch call - still one round trip.
Skills: (A) split each skill into a short core + reference files read only when a step needs them - **picked**, keeps
the panel's skill tick boxes; (B) move the core rules into Design Engineer's CLAUDE.md - always loaded, but in every
chat and no longer switchable.
Body state: one sensible way - write results carry the current body state.
Panels: one sensible way - sketch_rectangle-style profile + finite extrude (the server already does both).

## Design

### 0. Baseline measurement (first, before any change)
- A repeatable run: claude.exe (the VS Code extension's `native-binary\claude.exe`) in print mode with stream-json,
  in Design Engineer, the same settings the panel uses, a fixed set of prompts on a scratch / unsaved part:
  (1) "what's open", (2) build a simple multi-panel piece, (3) a stretch + a move edit on it.
- Record per prompt: seconds to first solid-edge call, total seconds, number of ToolSearch / Skill / Read /
  list_bodies calls, tokens (`dev/scripts/token_usage`). Save the numbers in `dev/docs/specs/` next to this file.
- Re-run after each step below; keep a change only if it helps.

### 1. Load all tools up front
- Panel: `ClaudeSession.cs` sets `ENABLE_TOOL_SEARCH=false` in the claude.exe process environment (setting exists in
  the installed CLI 2.1.337; verify the exact behavior in the run). Design Engineer: same via `.claude/settings.json`
  `env`, so VS Code chats there match.
- Measure the size of the 76 tool schemas. Trim descriptions that repeat the server instructions or carry history
  (the guard test `test_instructions_and_tool_descriptions_are_generic` must still pass).
- Add-in version bump; installed while Solid Edge is closed (user does it).

### 2. Split the skills (Design Engineer, mainly casegoods)
- SKILL.md = the core every build needs (workflow, units, naming, the checks), target well under 8 KB.
- Details move to `references/*.md` with one line each in SKILL.md saying when to open them (e.g. drawers, holes,
  resizing a piece, learning from a finished body).
- Same treatment for seating (parked, so low priority), spec and design-helper if the measurement shows they are read.
- No rule is lost: every rule in the old file is either in the core or in a named reference (checked line by line).

### 3. Body state in write results (server)
- Every write that changes geometry adds a compact `bodies_now`: per design body its name and box (min / max) in the
  call's units, rounded, plus the existing `changed_outside_server` flag. The snapshot already exists
  (`_all_boxes` / `_bodies_snapshot`); no extra COM cost beyond what writes already do where possible.
- Server instructions + list_bodies description: call list_bodies at the start of a chat or when a write reports
  `changed_outside_server`; otherwise use `bodies_now` from the last write. Same line in the casegoods core.
- Builder's call: a cap for very large parts (e.g. above ~60 bodies send only changed bodies + a count).

### 4. Panels from sketches (server)
- add_panel (and add_panels, which builds on it) draws a closed rectangle on the top plane at z (the existing
  resolve_plane / offset plane), turned by angle_deg about the corner (same math as today's corner list), and
  extrudes it height upward into the pending body (`AddFiniteExtrudedProtrusion`, the path extrude already uses).
- Same result dict as today (expected_min / max check, body info). Live 3D dimensions stay hidden as today.
- Search the server for any other Box command use (Models.AddBox*); replace it the same way. Subdivision `AddBox`
  (subd_start / soft_block) is a different command (subdivision cage), not the Box command - leave it.
- Gotcha entry: panels no longer use AddBoxByTwoPoints (G-number next free), and why.

## Testing
- Unit tests (no Solid Edge) after every server change; new unit tests for `bodies_now` shaping.
- Live: every test that builds panels, ONLINE and OFFLINE (live_online, live_stretch, live_move_faces,
  live_replace_face, live_union, live_build_steps, live_phase3, live_design_tools, ...) - full regression as on
  2026-12-07. Plus a turned panel (angle_deg) check.
- The measurement run before / after, numbers reported to the user.

## Left to the builder
- Exact trimming of tool descriptions; the measurement prompts' wording; the bodies_now cap and rounding; the order
  of steps 1-3 after the baseline (each is measured on its own).

## Delivery
Server version 0.12.0 (CHANGELOG), add-in version bump, dev/CLAUDE.md status, rebuilt exe only when the user asks.
Server changes need a new panel chat / /mcp reconnect to load.

# Handoff: 1.0.3 released + installed (trace_outline) (as of 2026-12-17)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking (memory `no-confidentiality-checks`).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code, the Claude desktop app or the chat panel inside
Solid Edge, plus the design / documentation skills in `SE MCP\skills`. Build the tools the panel chats ask for
(`problems.log`, `report_issue`). This round: when a user meets an ORGANIC / free-form outline in a drawing (stone
top, pebble, kidney table, leather top), the server traces it into points for `sketch_from_points` instead of
Claude guessing corners + radii. Never call the server done / ready.

## 2. Current state
- **1.0.3 = GitHub release v1.0.3, Latest** (`dist\SolidEdgeMCP-Setup-1.0.3.exe`, 38.4 MB, sha256 44b79cfa...,
  downloaded back and checked; tag v1.0.3 = e462732). 126 tools = 1.0.2 + `trace_outline`. 1.0.2 stays listed.
- **INSTALLED here 2026-12-17** (silent, `/TASKS=desktop`: server + desktop-app registration; chat panel 0.14.1
  kept). The installed private Python reports 1.0.3 / 126 tools. Before it, the desktop app's leftover tray
  processes (5 claude.exe + 2 python.exe) were ended with the user's OK. New panel chats and a restarted desktop
  app get the new tool; `.mcp.json` in `SE MCP\skills` was rewritten by the installer.
- Tested: unit 332 (test_trace 24); stdio smoke (preview + a trace in 0.38 s); the six real drawings through the
  tool: pebbles 41 x 26 / 33 x 24, kidney 127 x 50, rotated metal top 120 x 48 (9.78 deg), stone scan 64.75 x 36,
  leather top with its hidden dashed end 95 x 47.35 (coverage 0.42).
- **Untested:** `trace_outline` called by a real panel / desktop chat end to end (preview -> region -> trace ->
  `sketch_from_points` in Solid Edge); `units="mm"`; PNG / JPG drawings other than the unit-test images; hidden
  mode on anything but the leather top. Still untested from 1.0.2: panel CommandPolicy inside Solid Edge, title
  block refresh and `dimension_room_mm` by eye.
- Capability overview ("let users know what the server can provide"): DROPPED by the user, nothing built.
- Git: last commit 6839802 "Status: v1.0.3 released" (+ this handoff), pushed (origin/main = HEAD). Left alone:
  the SOW .docx in the root, `skills/.reference docs/`.

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/trace/` (new, numpy / pillow / pypdfium2, no COM):
  `load.py` (PDF / image region render, dpi cap, /Rotate), `outline.py` (ink, labelling, `find_shape`, contour,
  `refine`, rotate / auto angle, scale, resample, `trace`), `hidden.py` (`complete_hidden`: Hermite bridge snapped
  to the dashed line), `scale.py` (`parse_scale`), `overlay.py` (overlay + preview grid, `<scratch>\traces`),
  `api.py` (`run`: argument checks, preview / trace info).
- `tools/trace.py` - the MCP tool (lazy import, `asyncio.to_thread`, problems.log); `app.py` INSTRUCTIONS line.
- `tests/unit/test_trace.py` (24), `tests/unit/test_server.py` (126 tools, read-only).
- Spec `dev/docs/specs/2026-12-17-trace-outline-design.md`, plan `dev/docs/plans/2026-12-17-trace-outline.md`.
- `skills/.claude/skills/casegoods/references/reading-drawings.md` - free-form outlines -> trace_outline recipe.
- `dev/scripts/tool_guide.py` + `dev/docs/SE MCP Tool Guide.xlsx` (1.0.3); CHANGELOG / READMEs.
- Scratch: `scratchpad/tproto/tool_real.py` (real drawings through the tool), outputs in `tproto/tool_out`.

## 4. What changed (this session)
- Spike on the DR-17683 stone, then four more drawings; design doc approved; `trace_outline` built (server 1.0.3).
- Built the exe, installed it here, released v1.0.3 as Latest.
- Explained to the user: how the server connects to Claude, how the panel sits in Solid Edge, how it learns, and
  the list of scripts.
- Committed the panel chats' lessons (13 skills files) as they were.

## 5. What failed and why (ruled out)
- One ink threshold (100) misses faint scan lines; 170 alone lets grey extension lines close corner triangles
  (stone traced 6.7 % too big) -> the escalating 100 / 130 / 170 tiers stay.
- Hidden end: using any non-thin ink near the covering shape as the guide pulled the bridge onto a solid line
  (47.8 instead of 47.35) -> thin ink first, the band fallback only when a through point has no thin ink nearby.
  The covering mask needs `fill_holes` (dashes leave holes). A decoy touching the covering line splits the run ->
  circular closing of breaks.
- Bridge points straight from the Hermite samples crowd -> `uniform()` re-spacing.
- Auto angle on an ellipse is flat near the optimum: tolerance 1 deg, not tighter.
- Installer while anything runs the installed python.exe: it replaces `{app}\python` - end those first (the desktop
  app keeps running in the tray after its window closes).
- PIL saving a PDF in tests needs `Image.init()`; in-process `mcp.call_tool` returns a result object (`.content`).

## 6. Next step
1. **User:** restart the desktop app or open a new panel chat and give it an organic drawing (e.g. the DR-17683
   stone, or the leather top with `hidden`): check the overlay, then let it sketch the points in Solid Edge.
2. **Claude:** fix what step 1 finds (`<data>\logs\problems.log`, calls.log, the overlay images in
   `C:\SE_MCP_Scratch\traces`).
3. **User decides:** remove the two outdated panel lessons in the skills (table rows can now be deleted; the title
   block refreshes since 1.0.2)?
4. **Open:** panel CommandPolicy check inside Solid Edge; ellipse edge pick for add_dimension (ask before opening
   a saved oval part); `mesh_to_design` = next update; measuring week, then the skill upgrade (week of 12/21).

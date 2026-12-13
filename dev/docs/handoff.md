# Handoff: 1.0.0 released + installed (125 tools, panel 0.13.0) (as of 2026-12-13 evening)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking (memory `no-confidentiality-checks`).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code or the chat panel inside Solid Edge, plus the design /
documentation skills in `SE MCP\skills`. **Week of 12/14: measure** - cost per task / session, model comparison
(Opus / Sonnet / Haiku - no Fable), weekly record + proposed updates (`dev/docs/plans/2026-12-14-measuring-plan.md`).
Version under test for that week = 1.0.0 + panel 0.13.0 (blocking fixes only). Never call the server done / ready.

## 2. Current state
- **Server 1.0.0 = first official release** (user 2026-12-13: build the remaining Part commands, "release the first
  official version, hide all the pre-release"). 125 tools; unit 299 pass. GitHub release v1.0.0 = Latest (exe 38.4
  MB, sha256 e41b988a..., rebuilt 12/13 evening; tag v1.0.0 moved to 23435ba); v0.11.1 .. v0.20.1 converted to DRAFTS (hidden, reversible).
- **Installed here 2026-12-13** (silent, `/TASKS="chatpanel"`, `/WORKSPACE="C:\RYAN\SE MCP\skills"`): private Python
  = 1.0.0 / 125 tools; `C:\SE_AddIn\SeChatAddIn.dll` 0.13.0. Panel workspace unchanged (`C:\RYAN\SE MCP\skills`).
- New tools (plan `dev/docs/plans/2026-12-13-part-commands.md`, gotchas G66-G74): subtract, intersect, split_body,
  scale_body (fixed: RefKeyPoint=None), offset_faces, resize_hole, resize_rounds, delete_faces, add_draft, thicken,
  align_faces, toggle_construction, list_materials, set_material, set_color, measure, add_coordinate_system,
  set_attributes, get_attributes, sketch_shape, add_slot, add_groove, add_variable_round, revolve_surface,
  copy_surface. Live-tested OFFLINE on scratch parts only (booleans 10/10, faces 13/13, relate 12/12, measure 7/7,
  reference 4/4, features 5/5, surfaces2 3/3, scale 9/9). Online not run.
- Skills updated: edit-part tool table, connectors/solid-edge.md. The USER's own uncommitted change in
  `skills/.claude/skills/casegoods/SKILL.md` is left alone.
- **Untested inside Solid Edge:** panel start screen showing 1.0.0, Account > Usage, sending while Claude works.
- **Loaded:** VS Code chats need a /mcp reconnect for the 1.0.0 tools; new panel chats load them (skills `.mcp.json`
  = dev venv).
- Git: last commit df0072b (docs for 1.0.0) + this handoff, pushed (auto-push hook; main = origin/main).

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/tools/modify.py` - most new tools; `se/booleans.py`, `se/faces.py`,
  `se/relate.py`, `se/appearance.py`, `se/measure.py`, `se/reference.py`, `se/features.py`, `se/sketch_shapes.py`,
  `se/surfacing.py` (revolve / copy surface), `se/design.py` (scale_body).
- `tests/live/live_{booleans,faces,relate,measure,reference,features,surfaces2,scale}.py` (all offline, close their part).
- `CHANGELOG.md` 1.0.0, both READMEs, `dev/docs/SE MCP Tool Guide.xlsx` (all 125 tools + every parameter explained; script `dev/scripts/tool_guide.py`).

## 4. What changed (this session, 12/13 afternoon / evening)
- Built the remaining Part commands in 8 steps (commits 0bcd2f2 .. 58d48f8), one spike per API in `dev/explore`.
- Fixed scale_body (0.21.0 had never worked: Type mismatch) and its live test (worker.start, offline template).
- Released 1.0.0: version bump, CHANGELOG, READMEs, tool guide, exe, GitHub release, pre-releases -> drafts.
- Installed 1.0.0 + chat panel 0.13.0 on this PC; updated handoff, measuring plan, edit-part skill, connector page.

## 5. What failed and why (ruled out)
- Rib (`Ribs.Add`, every form E_FAIL), Offset Surface (E_INVALIDARG), Lip type 1 (E_NOINTERFACE): not offered.
- Deferred face features need ActivateBody + a zero move of another body to apply (G67); E_NOINTERFACE can be
  raised although the feature worked - judge by volume.
- `ScaleBodyFeatures.Add` without RefKeyPoint = Type mismatch; pass None (G74).
- A live test that never calls `worker.start()` hangs silently.
- Split by a surface: the surface must pass right through; volumes differ ~0.01 % (tolerance 0.1 %).

## 6. Next step
1. **User:** open Solid Edge; check the panel start screen (1.0.0), Account > Usage, a message while Claude works.
2. **User (Mon):** sample spec PDF + 5-10 line answer key; a saved test part for T3 (else the mirror-panel part).
3. **Claude (Tue-Wed):** comparison runs with `measure_chat.py` (T1-T5 x 3 models x 2), new unsaved docs only.
4. **User (Thu):** blind rating T4 / T5; **Claude (Fri):** weekly report via `panel_usage.py` + up to 5 proposals.
5. Possible later round (not tried): fill / duplicate / curve patterns, helix, emboss, web network, vent, swept /
   trim / intersect surfaces.
- Skipped by the user (don't propose): Copy button check by eye, tip check on a real piece, extra regression tests.

`skills\.mcp.json` (untracked): `{"mcpServers": {"solid-edge": {"type": "stdio", "command":
"C:\\RYAN\\SE MCP\\solid-edge-mcp\\.venv\\Scripts\\python.exe", "args": ["-m", "solid_edge_mcp"]}}}`

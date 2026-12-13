# Handoff: panel 0.13.0 installed (usage page, send while working), server 0.21.0 scale_body (as of 2026-12-13 pm)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking (memory `no-confidentiality-checks`).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code or the chat panel inside Solid Edge, plus the design /
documentation skills in `SE MCP\skills`. **Week of 12/14: measure** - cost per task / session, model comparison
(Opus / Sonnet / Haiku - no Fable), weekly record + proposed updates (`dev/docs/plans/2026-12-14-measuring-plan.md`).
Version under test is FROZEN for that week (blocking fixes only). Server still under construction: never call it done.

## 2. Current state
- **Server 0.21.0 (101 tools), unit 299 pass** = 0.20.1 + `scale_body`. NOT live-tested (`tests/live/live_scale.py`
  written, never run: Solid Edge was busy, then closed). Not released, no exe. Loaded by: new panel chats
  (`skills\.mcp.json` = dev venv); VS Code chats need /mcp reconnect. The INSTALLED server
  (`%LOCALAPPDATA%\Programs\Solid Edge MCP`) is still 0.20.1.
- **Chat panel 0.13.0 INSTALLED 2026-12-13** (`addin\register.ps1`, exit 0, `C:\SE_AddIn\SeChatAddIn.dll`
  Version 0.13.0.0; checked: the DLL contains the Usage page + mid-turn code). Panel workspace = `C:\RYAN\SE MCP\skills`.
  Solid Edge was force-closed first at the user's request (Stop-Process, nothing saved; unsaved Part3 lost).
- **Untested inside Solid Edge:** Account > Usage page, sending while Claude works, cost of the first message in a
  reopened chat (baseline = last logged `cost_total`).
- Measuring tools ready: `measure_chat.py` T0 real run on Haiku OK (0.011 USD, row in
  `dev/docs/specs/2026-12-14-model-comparison.md`); `panel_usage.py` checked on synthetic data only.
- Git: last commit 80ff35e (server 0.21.0), pushed (auto-push hook) + this handoff. Uncommitted: the USER's own
  change in `skills/.claude/skills/casegoods/SKILL.md` (not mine, left alone).

## 3. Files involved
- `addin/SeChatAddIn/UsageLog.cs` - usage log `<data>\usage\turns.jsonl` (Append, Read(days), LastTotal(session)).
- `addin/SeChatAddIn/ClaudeSession.cs` - per-turn usage row (cost = change in `total_cost_usd`; resumed chats
  baseline from the log, null if the chat predates it); mid-turn send (`youq`, BeginTurn on stream events).
- `addin/SeChatAddIn/WebChatPanel.cs` - `usage` / `usageopen` messages.
- `addin/SeChatAddIn/ui/chat.html` - Usage page (cost per day, by task, avg per chat by model, chat table, Copy as
  table, Open folder); queued bubble (dashed), Send/Stop button logic.
- `solid-edge-mcp/src/solid_edge_mcp/se/design.py` - `scale_body` (construction body: ToggleToDesigns first, name
  kept; ScaleBodyFeatures.Add, then moved back so the fixed point stays; box / volume / other bodies checked).
- `solid-edge-mcp/src/solid_edge_mcp/tools/bodies.py` - `scale_body` tool. `tests/live/live_scale.py` - its live test.
- `skills/.claude/skills/edit-part/SKILL.md` - wrong-scale row (25.4 = inch read as mm).
- `dev/scripts/measure_chat.py` (T0-T5, `--model`, `--run`), `dev/scripts/panel_usage.py` (weekly record).
- `solid-edge-mcp/CHANGELOG.md` - 0.21.0 + panel 0.13.0 entries. `dev/explore/scale_spike.py` (gitignored spike).

## 4. What changed (this session, 12/13 afternoon)
- Panel: per-message usage log + Usage page with charts (user: "inside of the panel", "graph").
- Panel: send messages while Claude works (user: "queue messaging like in here"); read at its next step.
- Server 0.21.0: `scale_body` (trigger: a panel chat could not fix a sink imported 1/25.4 size, construction body).
- Measuring scripts rewritten / new; measuring plan Mon row marked done.
- Solid Edge closed without saving + panel 0.13.0 installed (user: "go").

## 5. What failed and why (ruled out)
- Assuming `--resume` restarts `total_cost_usd`: wrong, it RESTORES the session total (verified 0.01165 -> 0.01215
  -> 0.01265). So the first message after reopening must use the logged baseline, not 0.
- The CLI sends NO echo event for a message injected mid-turn; the panel shows its own bubble. The answer comes in
  the same turn/result.
- `ConstructionModel` has no `ScaleBodyFeatures`: toggle to design first (`Models.ToggleToDesigns.Add`).
- Headless Edge screenshot with the user's profile hangs: use `--user-data-dir` in the scratchpad + timeout.
- Fixed-height SVG charts don't fill the panel: size to the popup width (`chartW()`).
- `git add` of `dev/explore/*` fails (gitignored) - commit without it.
- Earlier ruled-out items (FitEx vs Fit, ZoomArea pixels, BlockOccurrence.Scale resizes, panel DLL locked while
  SE runs, source conflicts quartz 152 / STURDY loaded / safe 15-48): see git history of this file (ec87ff7).

## 6. Next step
1. **User:** open Solid Edge; check Account > Usage and send a message while Claude works; optionally ask a panel
   chat to scale the sink by 25.4 again.
2. **Claude, when the user says they are away from Solid Edge:** run `tests/live/live_scale.py` (own new unsaved part,
   closed unsaved); fix if needed, then mark 0.21.0 live-tested in CHANGELOG / dev/CLAUDE.md.
3. **User (Mon):** sample spec PDF + 5-10 line answer key; a saved test part for T3 (else the mirror-panel part).
4. **Claude (Tue-Wed):** comparison runs with `measure_chat.py` (T1-T5 x 3 models x 2), Solid Edge open, new
   unsaved docs only.
5. **User (Thu):** blind rating T4 / T5; **Claude (Fri):** weekly report via `panel_usage.py` + up to 5 proposals.
6. Only if asked: build exe / GitHub release with server 0.21.0 + panel 0.13.0.
- Skipped by the user (don't propose): Copy button check by eye, tip check on a real piece, extra regression tests.

`skills\.mcp.json` (untracked): `{"mcpServers": {"solid-edge": {"type": "stdio", "command":
"C:\\RYAN\\SE MCP\\solid-edge-mcp\\.venv\\Scripts\\python.exe", "args": ["-m", "solid_edge_mcp"]}}}`

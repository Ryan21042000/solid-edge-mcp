# Handoff: SE MCP server (as of 2026-12-06)

## 1. The goal
Prepare and run a ~20 min demonstration of the Solid Edge MCP server (via the Solid Edge Helper Agent chat panel) for a
colleague / the company. The server itself stays "under construction" (never call it done or ready).

## 2. Current state
- Server 0.10.0 on disk: 75 tools (latest addition `stretch`). Full regression 2026-12-04 passed:
  unit 67 pass; ONLINE 8 tests 96/96 + stdio smoke (75 tools); OFFLINE 30 tests 300/302 (2 obsolete
  live_fit_view checks, AUTO_FIT off by user rule).
- Demo runbook written and committed: `dev/docs/demo_runbook.md` (commit ea4fad5).
- Git: branch main, working tree clean before this file. 6 local commits NOT pushed (844d1ef, 7a42ec7, 7eecfef,
  997ef3b, 64c1172, ea4fad5); origin/main = 6fd6dbc. Push only when the user asks.
- Teamcenter was left OFF after the offline test run; no scratch documents open.
- `stretch` is not yet loaded in any panel chat (needs a NEW Solid Edge Helper Agent chat) and has not been used on a
  real job yet.

## 3. Files involved
- `dev/docs/demo_runbook.md` - presenter script, checklist, likely questions, recovery plan.
- `dev/CLAUDE.md` - status (FULL REGRESSION 0.10.0 entry), do-not-build list (drafting dropped).
- `dev/docs/optimization_plan.md` - source of the timing records quoted in the demo (PARTNO 1.5 min,
  PARTNO 3.4 min).
- `dev/docs/gotchas.md` - G50 (stretch), G51 (Part Copy), G52 (drawing-dimension spike, note only).
- `solid-edge-mcp/tests/live/` - live tests; `dev/scripts/close_scratch_docs.py` - closes scratch docs (offline).

## 4. What changed (this session)
- 0.10.0 `stretch` tool + tool guide workbook; pushed to GitHub up to 6fd6dbc.
- Part Copy trial (G51) -> decision: no part_copy tool, no Teamcenter library access.
- Drawing-dimension spike (G52) -> drafting tools dropped by the user.
- Full regression run and recorded in dev/CLAUDE.md.
- Demo runbook written.

## 5. What failed and why (Dead end: Ruled out)
- Toggling Teamcenter on/off from code - only possible via `SolidEdgeTCE` / `StartCommand`, both hard-banned.
  Ruled out: the user switches Teamcenter manually.
- live_fit_view 3/5 - test checks automatic zoom, which is off by user rule. Ruled out as a server bug; test kept.
- part_copy tool / Teamcenter library search - user decision: the user pulls parts in with Part Copy. Ruled out.
- Drafting / drawing-dimension tools - user: "just ignore the drafting skills". Ruled out.

## 6. Next step
1. User: switch Teamcenter back ON, open a NEW Solid Edge Helper Agent chat (loads `stretch`), do a full dry run of the
   runbook and screen-record it as a backup; check the company AI/data policy (which Claude plan applies).
2. Optional (on request): tighten the script for the audience/length; make a few slides for "why / safety /
   status"; push the 6 local commits.

# Speed measurements (plan 2026-12-08)

Prompts: see dev/scripts/measure_chat.py. first_se_s = seconds to the first solid-edge call; first_turn_ctx = tokens in the first request's context.

## baseline (2026-12-08 14:59; env: default; CLI anthropic.claude-code-2.1.337-win32-x64)

| prompt | first_se_s | total_s | ToolSearch | Skill | Read | solid-edge | list_bodies | other | first_turn_ctx | tokens_in | tokens_out | cost_usd | turns | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 4.5 | 6.9 | 1 | 0 | 0 | 1 | 0 | 0 | 46594 | 140745 | 181 | 0.4006231 | 3 | True |
| 2 | 16.3 | 39.2 | 1 | 1 | 0 | 6 | 0 | 1 | 47823 | 481806 | 3275 | 0.7223629 | 11 | True |
| 3 | 5.4 | 19.5 | 1 | 0 | 0 | 5 | 0 | 0 | 68460 | 437058 | 1270 | 0.9155949 | 7 | True |

Log: `data\measure_logs\20261208-145903-baseline.log`

## tools-upfront (2026-12-08 15:04; env: ENABLE_TOOL_SEARCH=false; CLI anthropic.claude-code-2.1.337-win32-x64)

| prompt | first_se_s | total_s | ToolSearch | Skill | Read | solid-edge | list_bodies | other | first_turn_ctx | tokens_in | tokens_out | cost_usd | turns | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 7.0 | 10.7 | 0 | 0 | 0 | 1 | 0 | 0 | 123737 | 247865 | 121 | 1.0203165 | 2 | True |
| 2 | 7.8 | 48.5 | 0 | 1 | 0 | 9 | 0 | 1 | 124302 | 1360184 | 3250 | 1.5058903 | 13 | True |
| 3 | 5.0 | 17.2 | 0 | 0 | 0 | 3 | 0 | 0 | 143684 | 580708 | 738 | 1.6666143 | 4 | True |

Log: `data\measure_logs\20261208-150447-tools-upfront.log`

## se-alwaysload (2026-12-08 15:06; env: default; CLI anthropic.claude-code-2.1.337-win32-x64)

| prompt | first_se_s | total_s | ToolSearch | Skill | Read | solid-edge | list_bodies | other | first_turn_ctx | tokens_in | tokens_out | cost_usd | turns | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 5.4 | 8.4 | 0 | 0 | 0 | 1 | 0 | 0 | 81388 | 163344 | 140 | 0.6748507 | 2 | True |
| 2 | 10.5 | 44.7 | 0 | 1 | 1 | 6 | 0 | 1 | 82149 | 739470 | 3155 | 1.0213405 | 11 | True |
| 3 | 5.5 | 18.3 | 0 | 0 | 0 | 3 | 0 | 0 | 99960 | 405679 | 813 | 1.1493035 | 4 | True |

Log: `data\measure_logs\20261208-150629-se-alwaysload.log`

## Decision on tool loading (2026-12-08)
- `ENABLE_TOOL_SEARCH=false` loads EVERY connector's tools (artifacts, docs, design-helper ...): first request 47k -> 124k
  tokens, cost about x2. Rejected.
- `"alwaysLoad": true` on the solid-edge entry of `.mcp.json` (Claude Code per-server option) loads only the 76
  server tools (~19.5k tokens of definitions): first request 47k -> 81k, cost +40-70 %, first build action 6 s
  sooner but totals flat / slower. Rejected for now: a lookup costs only 1-2 s per prompt, and Claude already
  batches the tools it needs into one lookup.
- Kept: tool search as is. Shorter tool descriptions still help (smaller lookup results); revisit alwaysLoad if the
  definitions shrink a lot.


## after-split-bodiesnow-sketchpanels (2026-12-08 15:15; env: default; CLI anthropic.claude-code-2.1.337-win32-x64)

| prompt | first_se_s | total_s | ToolSearch | Skill | Read | solid-edge | list_bodies | other | first_turn_ctx | tokens_in | tokens_out | cost_usd | turns | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 7.0 | 10.4 | 1 | 0 | 0 | 1 | 0 | 0 | 46662 | 141329 | 221 | 0.2336995 | 3 | True |
| 2 | 15.5 | 42.6 | 1 | 1 | 0 | 7 | 0 | 1 | 48105 | 547001 | 3231 | 0.5726368999999999 | 12 | True |
| 3 | 8.2 | 21.1 | 1 | 0 | 0 | 3 | 0 | 1 | 69375 | 372221 | 1279 | 0.7443302999999999 | 6 | True |

Log: `data\measure_logs\20261208-151544-after-split-bodiesnow-sketchpanels.log`

## Reading the after-split run (2026-12-08)
- Times are within run-to-run noise of the baseline (single runs, +-5 s); cost per prompt down 20-40 %
  (0.23 / 0.57 / 0.74 vs 0.40 / 0.72 / 0.92 USD).
- Edit prompt: 3 solid-edge calls instead of 5 (no check_changes before the stretch: bodies_now carried the state).
- Claude found the fix rules by Grep in the skill folder instead of opening references/fixes.md - worked.
- The remaining time is Claude's own thinking: ~7 s before the first build call, ~3-4 s between calls. The build
  is 4 add_panels calls because the skill asks for body-by-body progress (user 2026-12-02).

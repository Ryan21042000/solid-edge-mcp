# Speed measurements (plan 2026-12-08)

Prompts: see dev/scripts/measure_chat.py. first_se_s = seconds to the first solid-edge call; first_turn_ctx = tokens in the first request's context.

## baseline (2026-12-08 14:59; env: default; CLI anthropic.claude-code-2.1.337-win32-x64)

| prompt | first_se_s | total_s | ToolSearch | Skill | Read | solid-edge | list_bodies | other | first_turn_ctx | tokens_in | tokens_out | cost_usd | turns | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 4.5 | 6.9 | 1 | 0 | 0 | 1 | 0 | 0 | 46594 | 140745 | 181 | 0.4006231 | 3 | True |
| 2 | 16.3 | 39.2 | 1 | 1 | 0 | 6 | 0 | 1 | 47823 | 481806 | 3275 | 0.7223629 | 11 | True |
| 3 | 5.4 | 19.5 | 1 | 0 | 0 | 5 | 0 | 0 | 68460 | 437058 | 1270 | 0.9155949 | 7 | True |

Log: `data\measure_logs\20261208-145903-baseline.log`

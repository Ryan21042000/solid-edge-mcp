# Model comparison (measuring plan 2026-12-14)

One row per measured prompt, written by dev/scripts/measure_chat.py. cost_usd = this prompt only; first_se_s = seconds to the first solid-edge call. Quality is rated separately (replies in dev/data/measure_logs/*.reply.md).

| when | task | model | effort | run | first_se_s | total_s | solid-edge | failed | ToolSearch | Skill | Read | other | skills | tokens_in | tokens_out | cost_usd | steps | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-13 11:24 | T0 | haiku | default | 1 | 6.7 | 9.0 | 1 | 0 | 1 | 0 | 0 | 0 | - | 142835 | 469 | 0.011 | 3 | True |

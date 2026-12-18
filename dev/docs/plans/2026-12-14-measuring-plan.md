# Measuring plan - week of 2026-12-14

Three goals (user, 2026-12-11): (1) cost per task / session, (2) model comparison Opus / Sonnet / Haiku (no
Fable), (3) a weekly record with proposed updates. Version under test: **server 1.0.0 + panel 0.13.0**
(GitHub release v1.0.0, installed 2026-12-13; was 0.20.1 + panel 0.12.2 until then). **Freeze for the week:** only blocking bug fixes, so the numbers stay comparable;
skill lessons the panel writes are fine (they are part of what we measure).

## 1. Cost per task - from your real panel chats (passive, all week)
Every panel chat is already recorded (`%LOCALAPPDATA%\SolidEdgeMCP\claude\projects\C--RYAN-SE-MCP-skills\*.jsonl`),
and the server logs every call (`calls.log`) and every failure (`problems.log`). Nothing changes in how you work.

**Done 2026-12-13 (user: "inside of the panel addin"):** chat panel 0.13.0 logs one row per answered message to
`%LOCALAPPDATA%\SolidEdgeMCP\usage\turns.jsonl` (time, chat, title, model, effort, seconds, cost, tokens, steps,
tool / SE / failed calls, skills). Cost = the CLI's own `total_cost_usd` (no price table): its change per message;
a reopened chat continues from its last logged total (`--resume` restores the running total, checked 2026-12-13).
- Account menu > **Usage**: Today / 7 / 30 days / All, totals, bar charts (cost per day, cost by task, average cost
  per chat by model), chat list, Copy as table.
- **Task type** from the skills used: Build (casegoods / seating), Edit (edit-part), Drawing, Review (docs-review),
  Notes (shop-drawing), QC (drawing-check), Standards, Other.
- `dev\scripts\panel_usage.py` writes the same numbers as a markdown record (`dev\docs\specs\usage-<date>.md`).
- Needs panel 0.13.0 INSTALLED before Monday (Solid Edge closed: `addin\register.ps1`); this is the frozen version.
- Your part: work as usual. If a chat mixes two tasks, start a new chat per task when convenient (cleaner rows).

## 2. Model comparison (active, Tuesday - Wednesday)
`dev\scripts\measure_chat.py` runs the CLI exactly like the panel (same flags, cwd = `SE MCP\skills`), now with
`--model opus|sonnet|haiku` and a fixed task set. Each task x 3 models x 2 runs (runs vary +-5 s) = 30 runs,
about 2-3 hours in total, Solid Edge open, only NEW unsaved parts / drawings (closed unsaved after).

| # | Task (fixed prompt) | Pass checklist (scored by script + me) |
|---|---|---|
| T1 | Build a casegood from words (nightstand 24 W x 20 D x 27 H, 2 drawers, plinth) | envelope exact, drawer gaps per Drawers 101, no real overlaps, body names |
| T2 | Edit it: "make it 30 wide" | stretch used, all bodies follow, envelope exact, calls <= 3 |
| T3 | Drawing of a saved test part: views + overall dimensions | 4 views on the page, KH dim style, W / D / H correct |
| T4 | Spec review of one sample spec PDF | requirements complete (vs your answer key), no invented values, open items sensible |
| T5 | NOTES block for the same spec | company wording, right notes present, no wrong hardware |
- Measured per run: pass items, total seconds, seconds to first Solid Edge action, cost, calls, errors.
- **Quality of T4 / T5:** you rate 1-5 without knowing which model wrote it (I shuffle and hide the model).
- **Needed from you (Monday):** one sample spec PDF (a finished job you know well) + its key requirements as an
  answer key (5-10 lines), and one saved test part for T3 (or I use the mirror-panel test part).

**Decision rule (Thursday):** per task type, the cheapest model whose checklist score equals Opus and whose
blind rating is within 0.5 of Opus. Any dimension error = fail, whatever the price. Result = a recommendation
"panel default model + when to switch", for your OK.

## 3. Weekly record + proposals (Friday, then every week)
You say "weekly report" in a dev chat. I run panel_usage + runtime_stats + problems.log since the last report and
write `dev\docs\measure\weekly-YYYY-MM-DD.md`:
1. Week in numbers: tasks per type, cost and minutes per task, total cost, trend vs last week.
2. Where time and money went: the 3 slowest / most expensive steps, with the chat they came from.
3. Failures: every logged problem, grouped (same bug = one line), fixed or open.
4. What the skills learned: the panel's own rule updates this week (git log of `skills\`).
5. **Proposals (max 5)**, each with the evidence and the expected saving: skill rule, server fix, new tool,
   model choice. You pick; nothing changes without your OK.

## Week at a glance
| Day | Who | What |
|---|---|---|
| Mon | me | DONE 12/13: panel usage log + panel_usage.py; measure_chat.py (`--task T0-T5 --model --run --part --spec`, T0 dry run 1 cent); you send the spec + answer key |
| Tue - Wed | me (Solid Edge open, ideally while you're away from it) | 30 comparison runs |
| Thu | you (15 min) + me | blind rating of T4 / T5; model recommendation |
| Fri | me | first weekly report + proposals |
| all week | you | normal work in the panel (that is the real-use data) |

## Next
After this week: `2026-12-21-skill-upgrade.md` (skills as recipes, effort / model per task, fewer steps).

## Week of 2026-12-21 (user 2026-12-18)
Model comparison on the user's REAL tasks, begin to complete, run by the user in the panel (not measure_chat.py).
- One chat = one job, start to finished result (follow-up fixes included); the user picks the model per chat and
  runs comparable jobs on Opus / Sonnet / Haiku through the week.
- Measured from the existing usage log (`usage\turns.jsonl`, one row per message): per chat = model, task type,
  minutes, cost, tokens, messages (corrections = messages after the first), SE / failed calls. No Finish task
  button (user: not needed).
- Friday: `panel_usage.py` record + weekly report with the model comparison per task type.

**Under test = the NEW skills (user 2026-12-18: "apply new skill to test too"):** panel 0.16.0 + the skills
rewritten as recipes on branch `skill-upgrade` (the panel reads `SE MCP\skills` as checked out, so keep that
branch checked out all week). Baseline = the old skills, 2026-12-13 to the rewrite (2026-12-18T06:25 UTC, 12/18); the user uses the new skills from 12/18 on (`docs/specs/2026-12-21-step-breakdown.md`).
- Friday also: `dev\scripts\step_breakdown.py <panel projects>\C--RYAN-SE-MCP-skills 2026-12-18T06:25` (new skills from the rewrite, today included) vs the baseline table
  in the step-breakdown spec (old skills, 12/13-12/18): steps per message, Claude's time, output tokens, and the new rules' rates per message:
  ToolSearch calls (goal: <= 1 per job), pictures (one per round), several edits in ONE build_steps (edit-part),
  skill edits in the middle of a job (goal: 0, lessons at the end).
- Per task type: the cheapest model that does the job right with the new skills; if a recipe is not followed
  (the rates above), fix the skill wording, not the model choice.
- Freeze for the week again: only blocking fixes, skill lessons the panel writes are fine (at the end of jobs).

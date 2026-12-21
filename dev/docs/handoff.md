# Handoff: new skills merged into main, test week measuring (as of 2026-12-21 evening)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking (memory `no-confidentiality-checks`).

## 1. The goal
A generic Solid Edge MCP server (tools only) + the design / documentation skills in `SE MCP\skills`, used mostly
from the chat panel inside Solid Edge. This week: measure the recipe-style skills (rewritten 2026-12-18) against
the old ones, so panel jobs get FASTER and CHEAPER (fewer steps, less thinking). Never call the server done / ready.

## 2. Current state
- **`skill-upgrade` MERGED into main 2026-12-21** (user's request; merge 9313693, branch deleted local + GitHub).
  Main is checked out, so the panel reads the new skills. Old skills backed up: git tag `skills-before-upgrade`
  (= main f58f7ee, on GitHub) + `c:\RYAN\SE MCP backup 2026-12-21 skills-before-upgrade.zip` (72 MB).
- Installed: server 1.0.3 (126 tools) from the exe; chat panel 0.16.0 (timer in minutes, Thinking line, usage
  pill). The panel's Thinking line / timer / pill are still NOT confirmed inside Solid Edge by the user.
- Day 1 of the new skills (12/21, 7 panel chats, all Opus medium), from `panel_tasks.py`:
  per message $0.33 / 0.87 min / 7.5 steps / 2.9k output tokens vs baseline $0.50 / 1.21 min / 9.2 / 3.8k;
  "model to match spec" chats $3.46 / 9.2 min each vs baseline $7.33 / 19.6 min (4 chats each).
  Recipe rules: 7 messages with 2+ ToolSearch, 2 with skill edits mid-job, 0 with 4+ single edits.
- Monitoring: a session-only cron job `83e8abd7` (weekdays ~17:43, first run 12/22) runs the daily check and on
  Friday the weekly report. It dies when this Claude session closes: in a new session, run the check by hand.
- Git: main, last commit = this handoff (after 6eff3a9 panel_tasks.py), pushed. Left alone: the SOW .docx in
  the repo root (untracked).

## 3. Files involved
- `dev/scripts/panel_tasks.py [day] [--since day]` - NEW: per-task table (one chat = one job: minutes, cost,
  steps, SE calls, failed calls, model, skills) + new vs baseline + the failed calls from the transcripts.
  Baseline = 2026-12-13 .. 2026-12-18 13:25 local (the rewrite).
- `dev/scripts/step_breakdown.py <panel projects>\C--RYAN-SE-MCP-skills <since UTC> [--until]` - steps by kind,
  files read, recipe-rule rates.
- `dev/scripts/panel_usage.py` - weekly usage report (task types, models).
- `dev/docs/plans/2026-12-21-skill-upgrade.md` - the plan + NEW "Upgrade note - learn from the user's manual
  edits" (end of this week).
- `dev/docs/specs/2026-12-21-step-breakdown.md` - baseline table; `dev/docs/plans/2026-12-14-measuring-plan.md`
  "Week of 2026-12-21" = where the weekly report goes.
- Panel data: `%LOCALAPPDATA%\SolidEdgeMCP\usage\turns.jsonl` (one row per message),
  `...\claude\projects\C--RYAN-SE-MCP-skills\*.jsonl` (transcripts), `...\logs\actions.log`, `edit_grant.json`.
- Skills changed today: `edit-part/SKILL.md` (measure forms), casegoods / drawings / drawing-check /
  sheets-text (panel lessons).

## 4. What changed (this session)
- Measured today's 5 drawing jobs (the table above).
- `edit-part/SKILL.md`: the `measure` forms (no point-to-body; `at` ON the face from bodies_now, or `side`) after
  6 failed measure calls in the 5147A15GXX chat.
- Committed the panel's lessons of 12/21: reference colors, thick wood tops = hollow butt-jointed 3/4" box,
  stone top on a metal base = metal plate + wood sub panel, title block fields (Project Name, CustomerModel#,
  KH Project case), stone size + description, "update where needed" after a check = drawing only.
- Plan: "learn from the user's manual edits" upgrade note; user: do it at the end of this week.
- Merge + backup (section 2); `panel_tasks.py`; dev/CLAUDE.md status line.

## 5. What failed and why (ruled out)
- The 13:02 "permission" refusal (5147A16DXX) was NOT a skill problem: Solid Edge restarted at 12:52, and the edit
  grant ends with the Solid Edge process; Claude re-granted within 3 s. Left as is.
- Stone top resize refusals (DR-17749): Solid Edge's own design-intent rules + stretch's "faces would pass each
  other" check; not a server bug.
- `git push` from PowerShell may return exit 255 even when it worked: check with `git ls-remote origin main`.
- A cloud schedule can't read the panel logs (they are local); only a session cron or a manual run works.

## 6. Next step
1. **User:** keep using the panel this week, one new chat per job; try Sonnet / Haiku on some small jobs so the
   model comparison has data. Check the Thinking line, the minutes timer and the usage pill inside Solid Edge.
2. **Claude, each weekday evening** (cron, or by hand in a new session): `panel_tasks.py` + step_breakdown's
   recipe block for the day; report; propose skill wording fixes (no skill edits without the user's OK).
3. **Claude, Friday 12/25** (or the next working day): weekly report = step_breakdown since 2026-12-18T06:25 vs
   the baseline table + `panel_usage.py` + the model comparison per task type, written into the measuring plan.
4. **User decides** after the numbers: exe 1.0.4 (from main: + clearer `measure` docstring, panel big-PDF hint ->
   the private Python, model / effort per task type).
5. **End of this week:** the "learn from the user's manual edits" upgrade - brainstorm + spec with the user
   first (open questions: which jobs first; Claude writes lessons straight in or a list the user OKs), then build
   on its own branch.
6. Later: slow server tools (pattern_body, "add mounting panel" 9 min, "create drawing" ~20 min), `mesh_to_design`.

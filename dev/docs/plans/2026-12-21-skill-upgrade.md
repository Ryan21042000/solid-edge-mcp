# Skill upgrade plan - week of 2026-12-21 (after the measuring week)

Goal (user, 2026-12-16): commands feel slow and cost too much per small task. Make Claude jump straight to the
right tool calls with less thinking and fewer steps. The Python core stays (decision 2026-12-16; C# / hybrid
dropped: Solid Edge tool time = ~11% of panel time, 401 s of 3,584 s over 72 messages, 12/13-12/16).

Starts only after the measuring week (`2026-12-14-measuring-plan.md`) is done, so its numbers are the baseline.

## Why Claude is slow today (panel usage 12/13-12/16)
- Cost per message = steps x chat size: every step resends the whole chat. A 14-message chat reached 3-4 M input
  tokens for one small edit.
- Many steps are not Solid Edge calls: reading skill references, scripts, tool lookups (e.g. 16 of 19 tool calls
  in one 72 s sink edit; Solid Edge time 0.3 s).
- Every message ran on Opus, medium effort, whatever the task.

## Step 1 - Step breakdown (read-only, ~half a day)
From the panel transcripts (`%LOCALAPPDATA%\SolidEdgeMCP\claude\projects\*\*.jsonl`) + `usage\turns.jsonl`:
- For each message: every step, its tool (Read / Grep / Bash / ToolSearch / Skill / solid-edge), the file it read,
  thinking tokens before it.
- Rank: which skill files are read most, which reads happen on every task, which rules Claude rereads or
  reasons about at length, where it explores the document before acting.
- Output: `dev\docs\specs\2026-12-21-step-breakdown.md` + a short list of sections to rewrite. User OKs the list.

## Step 2 - Rewrite the skills as recipes (per skill, user OK each)
Current sizes: casegoods 19.0 KB (+3 refs), drawings 10.4 KB (+4), docs-review 8.8 KB, edit-part 8.7 KB,
shop-drawing 6.9 KB (+2), drawing-check 6.3 KB, standards 5.3 KB (+4), skills\CLAUDE.md 4.4 KB.
- Top of each SKILL.md: a request -> tool calls table ("resize = stretch(...) then check_design, done").
- Move what every task needs from references\ into SKILL.md; leave only rare cases in references.
- Remove repeated / overlapping rules (one place per rule); replace "consider / check / depending on" with a
  direct rule or a default.
- Keep the domain knowledge; only the shape changes. Order: the skills the breakdown shows costing the most
  (likely edit-part, drawings, casegoods).

## Step 3 - Effort and model per task (panel)
- Use the measuring week's model comparison: which tasks pass on Sonnet / low effort.
- Proposal: the panel picks model + effort from the task type (small edit / open / notes = low effort or
  Sonnet; build from spec / drawing check = Opus medium), user can override. Panel change, needs Solid Edge
  closed to install.
- Panel hint to start a new chat per task (long chats make every step cost more).
- FIX in the same panel build (found 2026-12-17, checking a PC without Python): for a PDF not sent inline
  (> 5 MB / 30 pages) the panel's read hint (`Attachments.cs` `FindPdfPython`) searches only the usual Python
  folders + PATH, not the installer's private Python `%LOCALAPPDATA%\Programs\Solid Edge MCP\python` (has
  pypdfium2): search it first. Then a new exe (1.0.4).

## Step 4 - Fewer exploring steps (server, only where the breakdown shows it)
- Candidates, decided from the breakdown: a "current state" in the first result (document, bodies,
  selection) so Claude doesn't look around; bigger tools that finish a whole job (change + check + summary) where
  Claude now chains 3+ calls; fewer capture_view shots per edit (each ~2 s + image tokens).
- Slow tools to fix in Python: pattern_body (one call 43 s), steady ~2.0 s delete_faces / ~4.0 s move_faces,
  open_from_teamcenter 17-18 s, the ~11 s reads (likely a busy wait on an open dialog).

## Step 5 - Measure again
- Same fixed tasks as the measuring week (`measure_chat.py --task T1-T5`) + one week of normal panel use.
- Compare steps, seconds and cost per task type with the measuring-week baseline; keep what helps, revert what
  doesn't. Report in the weekly record.

## Step 6 - Share the format with other users (only if step 5 wins)
User 2026-12-16: if the recipe format clearly wins, make it usable by others. Options to decide then:
- **Skill-writing helper**: a skill that turns a user's notes / existing skill into the recipe format
  (request -> tool calls table, defaults instead of "consider", one place per rule) and checks it (size, repeated
  rules, references every task needs).
- **Claude Code plugin**: the helper + a generic starter skill set (no company rules or names), installable with
  `claude plugin install`; the installer could offer it too.
- Keep the server generic as today: the format and the helper live in skills / the plugin, never in the server.
- Sharing today (checked 2026-12-17): the 1.0.3 exe runs on a PC without Python, but the skills are copied by
  hand (`skills\CLAUDE.md`, `skills\.claude` and `skills\.reference docs` into the workspace), and the
  exe is unsigned (SmartScreen "More info > Run anyway"). Shipping the skills in the installer = the planned
  pre-built skills.
- Decide scope with the user after step 5's numbers (what counts as a "win": e.g. clearly fewer steps and lower
  cost per task at the same pass rate).

## Upgrade note - learn from the user's manual edits (user 2026-12-21)
User: "let Claude learn the design when user manually edited it after a first glance design of Claude". Claude
builds a first version; the user fixes it by hand in Solid Edge; Claude should see WHAT the user changed and turn
it into a lesson, so the next build of that kind comes out right the first time.
- Have today: `check_changes` / `changed_outside_server` on every write = bodies added / removed / moved /
  resized since the server's last write (volume + box per body). Gap: the baseline is in the server PROCESS only
  (`se/watch.py` `_KNOWN`), so it is gone in a new chat - and the user usually edits after the chat ends.
- Server (generic): keep the snapshot of the last server write per part in `<data>` (survives chats and Solid
  Edge restarts, keyed by the file / part name) + a read tool that diffs the part now against it (body by body:
  size / position change in the part's units, new / removed bodies, faces moved; holes / rounds later).
- Skills: a "learn from my edits" recipe (or at the start of an edit job on a part Claude built before): diff ->
  name each change in design words ("toe kick 4 -> 3 1/2 in", "drawer front gap 1/8 -> 3/32", "added a back
  rail") -> ask ONCE which are a rule and which are one-off for this job -> rules go into the right skill's
  lessons / standard (at the end of the job, as now); one-offs go nowhere.
- Open questions for the user: which jobs first (casegoods builds?), whether Claude asks or just writes the
  lessons, and whether a lesson goes into the skill straight away or into a "proposed lessons" list the user OKs.
- WHEN: end of this week (user 2026-12-21: "these can be upgraded at the end of this week"), after the Friday
  12/25 comparison; settle the open questions with the user then (brainstorm + spec first).

## Not in this plan
C# / hybrid core (dropped 2026-12-16). Skill content changes beyond shape (domain rules stay the user's call).

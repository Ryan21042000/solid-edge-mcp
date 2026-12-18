# Handoff: skill upgrade + panel 0.16.0 on branch `skill-upgrade`, user testing (as of 2026-12-18)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking (memory `no-confidentiality-checks`).

## 1. The goal
A generic Solid Edge MCP server (tools only) + the design / documentation skills in `SE MCP\skills`, used mostly
from the chat panel inside Solid Edge. Now: make panel jobs FASTER and CHEAPER (fewer steps, less thinking) with
the skill upgrade (`dev/docs/plans/2026-12-21-skill-upgrade.md`), and measure old vs new skills. Never call the
server done / ready.

## 2. Current state
- **Branch `skill-upgrade` is CHECKED OUT** (from main at f58f7ee). The panel reads `SE MCP\skills` as checked out,
  so it runs the NEW skills: keep this branch checked out until the comparison is done. Not merged into main.
- **Chat panel 0.16.0 INSTALLED 2026-12-18** (register.ps1, SE closed; dll FileVersion 0.16.0.0): timer in minutes,
  Claude's thinking summary as a collapsed "Thinking" line, usage limits (pill "5 h 22% · week 75%" + an amber
  note in the chat at 80 % / 90 % / used up, once per window). Tested in a WebView2 host with fake messages and the
  limit logic with real-format `rate_limit_event` lines; NOT yet seen inside Solid Edge.
- **Skills rewritten as recipes (12/18, 1:23-1:25 PM)** - see section 4. Not yet used in a panel chat.
- Server: installed 1.0.3 (126 tools); `skills\.mcp.json` points to the INSTALLED server again (restored from
  `<data>\skills_mcp_json.installed-backup`).
- **Build sketch / "sketch first" preview: DROPPED** (user 2026-12-18). Branch `build-sketch` kept on GitHub, never
  merged; recorded in dev/CLAUDE.md "Cancelled".
- Git: last commit f3dac26 on `skill-upgrade` + this handoff, auto-pushed (post-commit hook pushes every branch).
  Left alone: the SOW .docx in the root.

## 3. Files involved
- `addin/SeChatAddIn/ClaudeSession.cs` - `showThinkingSummaries` in panel_settings.json, ThinkDelta event,
  thinking blocks in the transcript / reopened chats, `OnRateLimit` + `ResetText` (usage limits), Limits property.
- `addin/SeChatAddIn/WebChatPanel.cs` - posts `think` / `limits` to the page (+ limits in init).
- `addin/SeChatAddIn/ui/chat.html` - `fmtSecs` (minutes), `thinkBox` / `thinkDelta`, `limit` notes, usage pill in
  `renderCtx`. `ChatPanel.cs` (no-WebView2 fallback): timer in minutes.
- `skills/.claude/skills/drawings/SKILL.md` - recipes R1-R5 + every-job rules (standard dimensions, title block,
  tables / revision chart); references trimmed (`dimensions.md`, `sheets-text.md`).
- `skills/.claude/skills/casegoods/SKILL.md`, `edit-part/SKILL.md` - recipe tables (edit-part: several edits = ONE
  build_steps). `shop-drawing/SKILL.md` - section 5 = the standard notes (`references/notes.md` deleted).
- `skills/CLAUDE.md` - "Fewer steps, every job" (one ToolSearch, parallel calls, one picture, lessons at the end).
- `dev/docs/specs/2026-12-21-step-breakdown.md` - breakdown of the old skills + rewrite list + "Done" + BASELINE table.
- `dev/scripts/step_breakdown.py <projects>\C--RYAN-SE-MCP-skills <since> [--until]` - steps / time / tokens +
  recipe-rule rates (ToolSearch, pictures, 4+ single edits, skill edits mid-job).
- `dev/docs/plans/2026-12-14-measuring-plan.md` - "Week of 2026-12-21": the test = new skills vs baseline.

## 4. What changed (this session, after the build-sketch work)
- Why turns were slow: the 153 s nightstand turn = ~70 s network retries (ENOTFOUND api.anthropic.com) + 5-hour
  limit hit; not thinking. Failed DNS requests cost no tokens; thinking costs output tokens.
- Panel 0.16.0 (timer, thinking, usage limits), built, tested, installed.
- Skill upgrade step 1 (breakdown of 183 panel messages 12/13-12/18) and step 2 (all 7 rewrite items; user: "do as
  you find it's appropriate and best for me"). Casegoods: fixed a broken line in the drawers standard.
- Test plan: baseline = old skills 2026-12-13 .. 2026-12-18T06:25 UTC (the rewrite); new skills from then on
  (user: "let me use the new skill today", today counts as new).
  Baseline: 7.2 steps / message, Claude 68 % of the time, 3.6 k output tokens / message, ToolSearch 0.82 / message,
  pictures 0.75, 5 messages with 4+ single edits, 6 with skill edits mid-job.

## 5. What failed and why (ruled out)
- Build sketch preview (server preview, Edge popup, panel popup with chat box): built + tried, user dropped it.
- Thinking text without `showThinkingSummaries`: the CLI returns empty thinking + a signature - nothing to show.
- Headless Edge screenshots (`msedge --headless --screenshot`) hang on this PC: use the WebView2 host
  `scratchpad\wvshot` (loads a page, `CapturePreviewAsync`).
- Sonnet on a simple prompt does not think at all: test thinking with Opus + a harder prompt.
- PowerShell `[IO.File]` paths are relative to the .NET current folder, not `cd`: use absolute paths.
- Transcript usage repeats per content block: count output tokens once per message id.

## 6. Next step
1. **User:** use the panel with the new skills (today + next week), one new chat per job; pick Opus / Sonnet / Haiku
   per chat to compare. Check the Thinking line, the minutes timer and the usage pill inside Solid Edge.
2. **Claude (any time the user reports):** if a recipe is not followed or a job goes wrong, read the panel chat
   (`%LOCALAPPDATA%\SolidEdgeMCP\claude\projects\C--RYAN-SE-MCP-skills\*.jsonl`) and fix the skill wording.
3. **Claude, Friday of the test week:** `step_breakdown.py ... 2026-12-18T06:25` vs the baseline table +
   `panel_usage.py` + weekly report with the model comparison per task type.
4. **User decides** after the numbers: merge `skill-upgrade` into main (`git switch main; git merge --no-ff
   skill-upgrade`, delete the branch), then Claude builds exe 1.0.4 from main (+ plan step 3: panel big-PDF hint ->
   the private Python; effort / model per task).
5. Later (plan): step 4 server fixes (slow tools: one 9 min call in "add mounting panel", ~20 min in "create
   drawing"); `mesh_to_design`.

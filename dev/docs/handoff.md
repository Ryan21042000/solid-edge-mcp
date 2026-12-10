# Handoff: design skills moved into SE MCP\skills; tool guide has Solid Edge commands (as of 2026-12-10)

Company names in this file are placeholders; the real names are in `dev/local/company.md` (gitignored).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code or the chat panel inside Solid Edge, plus design
skills (casegoods, seating, drawings) that will later ship in the installer as pre-built skills. Server still under
construction: never call it done.

## 2. Current state
- Server code = **0.18.0, 98 tools** (unchanged this session). Not loaded in any chat (needs /mcp reconnect / new
  panel chat). Installed on this PC: 0.17.0 exe; panel 0.11.0 installed, 0.11.1 built not installed.
- **Design skills now live in `C:\RYAN\SE MCP\skills\`** = their own workspace (open it in VS Code for design /
  skill sessions; the solid-edge server must be approved there once - not done yet). Gitignored in SE MCP; its own
  LOCAL-ONLY git repo (first commit b264f9a, no remote). Not tried in a session yet.
- Design Engineer = shop drawings only (spec, kh-vibe; no solid-edge server, no permission). Committed in DE's local
  repo (3354de6). The user's own uncommitted DE changes were left alone (KH_DE_knowledge.md, redline -> skills-off).
- Panel workspace (`OneDrive\Documents\Solid Edge Claude`, its own older casegoods + spec copies) left as is (user).
- Git SE MCP: last commits c44429d (tool guide), 08ae6b1 (skills workspace), this handoff; all auto-pushed (repo is
  PUBLIC). `dev/docs/~$SE MCP Tool Guide.xlsx` = Excel lock file (the user had the guide open), not committed.
- Open-from-Teamcenter: spike / design / plan from 2026-12-09 still waiting (no server code;
  `docs/plans/2026-12-09-open-from-teamcenter.md`, notes in gotchas G63).
- Panel sign-in issue (free accounts) still waiting for the user's OK on `docs/specs/2026-12-10-panel-sign-in-plans.md`.

## 3. Files involved
- `skills/CLAUDE.md` - skills workspace guide + the modeling rules moved from DE (templates, dim standard, origin
  + symmetry, company-data warning). `skills/.claude/skills/{casegoods,seating,drawings}`, `.claude/commands/measure.md`,
  `.claude/scripts/render_pages.py`, `.design_history/`, `.mcp.json` (dev venv server), `.claude/settings.local.json`.
- `dev/scripts/tool_guide.py` - new `SE_CMD` dict (closest Solid Edge command per tool); Tools sheet column D.
- `dev/docs/SE MCP Tool Guide.xlsx` - regenerated (0.18.0, 98 tools, all mapped).
- `dev/CLAUDE.md` - skills rule replaced (2026-12-10 decision), stale Design Engineer lines updated.
- `.gitignore` - `skills/`.

## 4. What changed (this session)
- Summaries for the user (project, shapely item, drawing commands not built yet: broken-out section / break
  lines, draft view, chamfer dim, arrange dims, ordinate dims (spike failed), SectionOnly, table columns, Unblock,
  polylines, parts list / BOM, assembly drawings).
- Tool guide: "Solid Edge command (closest)" column (names from memory of the SE 2026 UI, not checked live).
- Skills moved DE -> `SE MCP\skills` (copy verified with diff, then removed from DE); seating `sections_kit.py`
  hardcoded DE path -> the skill's Base directory. Memory `server-tools-only-skills-in-workspace` rewritten.

## 5. What failed and why (don't retry)
- A shell `python -` without its heredoc hung on stdin (the system `python` alias); use the full system Python path
  `%LOCALAPPDATA%\Programs\Python\Python311\python.exe -I` with a script file.
- `git rm` with several paths aborts entirely if one is untracked (drawings was never committed in DE) - stage the
  tracked ones with `git add -u <paths>`.
- Committing the skills to SE MCP is NOT an option: they hold company data and the repo is public + auto-push.

## 6. Next step
1. User: open `C:\RYAN\SE MCP\skills` in VS Code, approve the solid-edge server, try one casegood build there.
2. User: decide whether the panel should use the new skills (copy them into the panel workspace, or point
   `panel_workspace.txt` at `SE MCP\skills`) - Claude does it on request.
3. Claude (when asked): generic, company-free versions of the skills (placeholders + user-supplied standards file)
   before the installer packs them; add shapely to the bundle then (seating).
4. Still waiting on the user: open-from-Teamcenter plan execution method; panel sign-in proposal; /mcp reconnect
   for 0.18.0; drawing gaps to pick (or the user's section-placement demo).

No extra regression / live test rounds unless the user asks (user 2026-12-09).

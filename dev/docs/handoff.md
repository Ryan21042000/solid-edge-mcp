# Handoff: 1.0.5 renewed and published, waiting for the administrator test with IT (as of 2026-12-23, 12:59)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking. Still never commit drawings / CAD files.

## 1. The goal
A generic Solid Edge MCP server (tools only) + the KH design / documentation skills in `SE MCP\skills`, used mostly from the
chat panel inside Solid Edge. Two things now:
- colleagues install it themselves, or let Claude do it from the GitHub link, with IT involved;
- panel jobs FASTER and CHEAPER ("I prefer Claude to jump right into action instead of long time thinking"), measured this
  week against the old skills.

Never call the server done / ready.

## 2. Current state
- **Published:** GitHub release v1.0.5 = Latest, renewed 2026-12-23 under the same number (user: "update the current version.
  don't go up yet"). Exe 38.8 MB, sha256 6d3ab64d...: server 1.0.5 (128 tools), panel 0.17.2, 7 skills, KH rules, first-run
  scan; asks for an administrator.
- **On this PC:** still the 1.0.5 of 2026-12-22, per user (panel 0.17.1). The user installs new versions themselves. The panel
  reads the skills live from this working tree.
- **Checked for the renewed 1.0.5:** 387 unit tests; the user's part run from the built files in throwaway folders (skills,
  rules, report); download + checksum from the live page; two new Claude chats with only the GitHub link planned the right steps
  (they only read, one sample each).
- **Untested:** the exe with a real administrator window, the part that then runs as the designer, Start menu entry, uninstall,
  panel from Program Files, the desktop app's Code tab with the workspace; panel 0.17.1 / 0.17.2, `read_pdf` and `mirror_part`
  in a panel chat. No full live regression for 1.0.4 / 1.0.5 (own live tests of the new tools passed on 12/22).
- **IT request:** the text has the right file name + SHA-256; not known here whether the user has sent it.
- **Test week, 12/22 only** (`panel_tasks.py`): 22 messages, $0.37 / 0.78 min each (old skills $0.50 / 1.21 min); the one "model
  to match spec" chat $2.51 / 6.6 min (old $7.33 / 19.6 min). Small sample.
- **Git:** only `main`, local = GitHub. Tag v1.0.5 = 863a139 = what the exe was built from; after it only docs in `dev/`.
  Untracked in the root, leave alone, never commit: the SOW .docx and `OPPOSITE HANDED UNIT.mp4`.

## 3. Files involved
Installer:
- `installer/SolidEdgeMCP.iss`: the exe (administrator, Program Files; Settings > Apps marks it "(all users)").
- `installer/setup.ps1`: each user's part (workspace, server connection, skills, panel, scan). Run by the exe as the designer, by
  Start menu > Set up Claude for Solid Edge, and by `Install.cmd` (developers).
- `installer/workspace_setup.py`: skills + rules into a workspace; keeps or backs up changed files; never writes into
  `SE MCP\skills`.
- `installer/setup_check.py` + `company.json`: the scan; the KH template and note block names. Report: `<data>\setup_report.txt`.
- `installer/build_exe.ps1`: tests + build, 80 s. Tests: `solid-edge-mcp/tests/unit/test_installer_scripts.py`.
- `INSTALL.md` (designers first, "Steps for Claude", "For IT", developers last), the note at the top of `README.md`.
- `dev/local/IT request - Claude for Solid Edge.txt` (local only). `dist/SolidEdgeMCP-Setup-1.0.5-2026-12-22.exe` = the old
  file, kept to go back.

Skills, server, measuring:
- `skills/.claude/rules/design.md`: the rules of every chat (KH templates ALWAYS, PDFs, origin); shipped. `skills/CLAUDE.md` = this
  development workspace only. `skills/blocks/*.dft`: the user's note blocks (local only, not in git, not in the exe).
- `dev/CLAUDE.md` status, `dev/docs/gotchas.md` (G78 - G81 = 12/22), `solid-edge-mcp/CHANGELOG.md`.
- `dev/scripts/panel_tasks.py [day]`, `step_breakdown.py`, `panel_usage.py`; `dev/docs/plans/2026-12-14-measuring-plan.md` (weekly
  report goes there), `2026-12-21-skill-upgrade.md` (plan + failed calls to fix).

## 4. What changed (this session, 2026-12-23)
- From the 12/22 meeting (cmd failed, exe without administrator, skills folder hard to set up, KH template not used): the exe asks
  for an administrator, every user gets a first-run scan, the setup brings the skills + KH rules, Claude can install it for a
  user, the rules always name the KH template.
- The GitHub link alone is enough: `README.md` sends Claude to "Steps for Claude" in `INSTALL.md`.
- Fixed: `Install.cmd` with nobody at the keyboard lost the workspace and still said "finished"; template names without extension
  were refused; the scan accepted Solid Edge before 2025, missed Claude Code inside the desktop app and the note blocks.
- `INSTALL.md` rewritten. Branch `installer-skills` merged and deleted. First built as 1.0.6: never published, file deleted
  (user). New rule in `dev/CLAUDE.md`: the version number goes up only when the user says so.

## 5. What failed and why (ruled out)
- **The colleague's install on 12/22:** the real error was never seen. Known: the old page sent Claude to the old exe (no skills, no
  KH rule), and `Install.cmd` had the keyboard problem above. Started inside the ZIP window it can't find its files.
- **SmartScreen on company PCs = Block, no "Run anyway":** the exe isn't signed, IT must sign or approve it. Never work around it.
- **"Run as administrator" / `-Verb RunAs`:** the setup then sees the administrator instead of the designer and skips the user's
  part. Start it with a normal double-click.
- PowerShell `Read-Host` without a keyboard returns nothing, and `[string]` of that is still `$null`: only `"$(...)"` makes it text.
- `cmd /c Install.cmd` from Claude's shell = "not recognized": give the full path. Claude Code ignores `CLAUDE.md` inside a session
  scratchpad: test skills / rules in another temp folder.
- `git merge` doesn't run the auto-push hook: push main by hand after a merge.
- Git for Windows is optional for Claude Code (its docs), so the scan doesn't ask for it.
- From 12/22, still true: Solid Edge crashed once in live_mirror_part (cause not proven): live tests only with the user's work
  saved, ask first. Mirrored copies G79, sheet tabs G80. OCR on scans misreads fractions: Claude reads the picture.

## 6. Next step
1. **User:** send IT the request text (it replaces any earlier copy; the 1.0.6 file is gone).
2. **User + IT:** try the exe on ONE PC: administrator window, report, Start menu entry, chat panel, uninstall. Only then the other
   colleagues. Whoever has the 1.0.5 file from before 12/23 downloads it again (same name).
3. **User:** ask the colleague what failed on 12/22 (their chat in Claude Code) and paste it here.
4. **Claude, if step 2 fails:** fix and renew (step 5), or go back: upload the old file under the release's file name
   (`gh release upload v1.0.5 <file> --clobber`), tag back to f513a34. Main keeps the work, but README and `INSTALL.md` describe
   the new file: correct them too.
5. **Claude, for every change to a shipped file** (`installer/`, README, INSTALL, WORKSPACE_GUIDE, skills, server, panel):
   keep the old exe under its date, build from main with the same number, push main, move the tag, `gh release upload
   --clobber`, notes, then the new SHA-256 into the IT request; the user sends it again. So collect small changes.
6. **User:** in the panel, try a redline PDF ("list every comment") and an opposite unit (save open work first). One new chat per
   job; some small jobs on Sonnet / Haiku for the comparison.
7. **Claude, Friday 12/25:** weekly report (step_breakdown since 2026-12-18T06:25 vs the baseline, panel_usage, model per job type,
   PDF rounds before / after `read_pdf`; before: 3 to 9) into the measuring plan. The daily check is on hold.
8. **User, after the report:** model per task type; skills cleanup yes / no (casegoods build sequence written twice, drawings recipe
   order, lessons section at the end everywhere; asked 12/23, no answer yet).
9. **Claude, after that:** the failed calls of 12/22 (list in the skill-upgrade plan, nothing built), then "learn from the user's
   manual edits" (brainstorm + spec with the user first, own branch).
10. **Claude, when the version number goes up:** take the "before 23 December 2026" notes out of `INSTALL.md`.

Parked, don't start unasked: a note library for other users (colleagues have no note blocks: the scan tells them to copy them from
Teamcenter; in the exe they would be public on GitHub), `mesh_to_design`, slow server tools. Don't ask again: the swatch label
wording on 5265A05AXX.

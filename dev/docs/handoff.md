# Handoff: SE MCP server + chat panel (as of 2026-12-07)

## 1. The goal
Keep building the Solid Edge MCP server (generic tools only) and its Solid Edge chat panel add-in ("Company Helper
Agent") for the user's design work in `C:\RYAN\Design Engineer`. The project should be easy to share with IT
(README + setup.ps1). The server is still "under construction": never call it done or ready. The demo is paused.

## 2. Current state
- **Server 0.11.0, LOADED** (/mcp reconnect 2026-12-07): 76 tools, newest = `union` (G53). FULL regression passed
  2026-12-07 (see Next step 2).
- **Add-in 0.9.2, INSTALLED 2026-12-07** in `C:\SE_AddIn` (register.ps1, Solid Edge closed). Panel workspace =
  `C:\RYAN\Design Engineer` (saved in `%LOCALAPPDATA%\SolidEdgeMCP\panel_workspace.txt`). New in 0.9.x:
  - 0.9.0: skill tick boxes (off = folder moved to `.claude\skills-off`), no allow_editing card.
  - 0.9.1: no personal paths (workspace from env SE_CHAT_CWD > panel_workspace.txt > Documents\Solid Edge Claude).
  - 0.9.2: PDF attachments + every Bash / PowerShell command allowed without an Allow card.
  Tested outside Solid Edge with a console harness that drives ClaudeSession by reflection (real claude.exe) and
  a WebView2 page test of chat.html; then **verified in Solid Edge on 2026-12-07** (small PDF inline, no cards).
- **Request = permission** (user 2026-12-07): Claude calls allow_editing itself for a change the user asked for;
  never on its own initiative. Memory `request-is-permission.md`; dev/CLAUDE.md safety rule 3.
- `C:\RYAN\Design Engineer\.claude\settings.local.json` allows `mcp__design-helper`, `mcp__solid-edge`, `Bash`,
  `PowerShell` (outside this repo).
- **IT sharing**: root `README.md` (front door) and `setup.ps1` (venv, proxy-safe pip, unit tests, `.mcp.json`
  generate / merge, `-Workspace`, `-AddIn`). Tested on a fresh copy (2 runs + stdio smoke with 76 tools). The
  `-AddIn` path was NOT run end to end, because it would overwrite the installed panel. `.mcp.json` is generated
  and gitignored. Skills are not shipped (user: "No skills").
- **Demo material** is up to date for 0.11.0: `dev/docs/SE MCP Demo.pptx` (15 slides, built by
  `dev/scripts/demo_deck.py`), `demo_speech.md`, `demo_runbook.md`. The demo itself is paused.
- Git: main, last commit fb65be1 (pushed by the post-commit hook). Its subject starts with an invisible UTF-8 BOM
  (commit message file written with Out-File); harmless, so it was not force-pushed. Untracked
  `dev/docs/~$SE MCP Demo.pptx` = PowerPoint's lock file (the deck is open); never commit it.

## 3. Files involved
- `addin/SeChatAddIn/Attachments.cs` (new): SavePdf (checks `%PDF-`, saves to `<data>\attachments`, deletes copies
  older than 14 days), CountPages (inflates object streams too; matched pypdf on 5 PDFs), ReadHint / FindPdfPython
  (folder checks for pypdfium2 / PyMuPDF / pypdf; nothing is started).
- `addin/SeChatAddIn/ClaudeSession.cs`: `Allowed` (+ Bash, PowerShell); `Send(text, context, images, pdfs)`
  inlines PDFs as document blocks if one is <= 5 MB / 30 pages and the chat's inline total stays <= 12 MB / 60
  pages (unknown page count: <= 2 MB, counted as 10 pages); otherwise sends only the path plus the read hint.
  Message order = context line, PDF notes, user text (LoadHistory relies on it and shows `[PDF: name]`).
  New / Open reset the totals; LoadHistory recounts a reopened chat's inline PDFs. Start() adds
  `--add-dir <attachments>`.
- `addin/SeChatAddIn/WebChatPanel.cs`: "send" reads `pdfs: [{name, data}]`.
- `addin/SeChatAddIn/ui/chat.html`: the picker accepts PDFs; PDF chips; paste / drop; at most 3 PDFs of 30 MB each.
- `addin/register.ps1` (-Workspace), `addin/SeChatAddIn/SkillStore.cs` (tick boxes).
- Server: `se/design.py` (`union`), `tools/bodies.py`, `app.py` INSTRUCTIONS, `tools/files.py` (allow_editing),
  `core/environment.py`; `tests/live/live_union.py`; `dev/explore/union_spike.py`; gotchas G53.
- `README.md`, `setup.ps1`, `.gitignore`, `dev/CLAUDE.md` (status + Shareable setup bullet).
- Scratch test tools, not in the repo (`C:\Users\tadoan\AppData\Local\Temp\claude\s\699142836969\scratchpad\`):
  `pdftest\` (`pdftest.exe <SeChatAddIn.dll> <pdf|-> "<text>" ...`), `wvtest\` (`wvtest.exe <page.html> <out.txt>`;
  the page posts `{t:"__result"}` to quit), `deckenv\` (python-pptx, pypdf).

## 4. What changed (this session)
- Add-in 0.9.0: skill tick boxes. Server 0.10.1: the user's request is the permission. Server 0.11.0: `union`.
- Demo deck rebuilt (15 slides: setup slide, rules and skills, 0.11.0); the "List first, then build" tip dropped.
- IT sharing: README.md + setup.ps1; add-in 0.9.1 without personal paths; `.mcp.json` untracked.
- Add-in 0.9.2: PDF attachments; all Bash / PowerShell allowed (panel + Design Engineer settings). Installed.

## 5. What failed and why (dead ends: ruled out)
- Hiding a skill with a deny rule (`--disallowedTools "Skill(x)"`): the skill is still listed. Ruled out; skills
  are switched off by moving their folder.
- Claude Code's Read tool with `pages` on a PDF: "pdftoppm is not installed" (poppler missing). Claude then spent
  5-6 commands finding a Python with a PDF library. Fixed with ReadHint, which names that Python: 1 command, 6 s.
  Installing poppler on the corporate PC: not attempted.
- Headless Edge (`msedge --headless --dump-dom`): exit 21, no output (probably a policy). Use the WebView2 harness.
- union_spike hung silently: in-process scripts must call `worker.start()`.
- pip behind the proxy "upgraded" with exit 0 and changed nothing: setup.ps1 checks pip >= 24.2, then retries with
  `dev\certs\windows-ca-bundle.pem`.
- PowerShell `git commit -F -` with a here-string: the text goes in as a pathspec. Write the message to a file
  (UTF-8 without BOM).

## 6. Next step
1. DONE 2026-12-07 (user: "new update worked great"): a 2-page drawing PDF went inline, Claude called
   allow_editing itself, one stretch + check_design, ~43 s, no Allow cards. Not tried in Solid Edge yet: a big PDF
   (> 30 pages, the path-only route). `C:\SE_AddIn\addin.log` has lines like
   `pdf <name>: <KB>, pages <n>, inline|path only, saved <path>`.
2. DONE 2026-12-07: full regression on 0.11.0 = unit 67; ONLINE 9 tests 109/109 + stdio smoke (76 tools);
   OFFLINE 31 tests 313/315 (only the 2 obsolete live_fit_view checks). Teamcenter left OFF, scratch docs closed.
   Still before sharing with IT: run `setup.ps1 -AddIn` once on a machine or account without the panel installed.
3. Still open (dev/CLAUDE.md): runtime optimization (re-measure a real build); seating parked; the company's AI /
   data-policy question (which Claude plan) is open.

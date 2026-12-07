# Handoff: SE MCP server + chat panel (as of 2026-12-07, end of day)

## 1. The goal
Keep building the Solid Edge MCP server (generic tools only) and its Solid Edge chat panel add-in for the user's
design work in `C:\RYAN\Design Engineer`, and keep the project ready to hand to IT (README, INSTALL.md, setup.ps1).
The server is still "under construction": never call it done or ready. The demo is paused.

## 2. Current state
- **Server 0.11.0, loaded**: 76 tools, newest = `union`. **Full regression passed on 2026-12-07**:
  - unit tests 67 pass;
  - online, 9 tests 109/109, plus stdio smoke (76 tools);
  - offline, 31 tests 313/315. The only failures are the 2 obsolete `live_fit_view` auto-zoom checks.
- **Add-in 0.9.2, installed and verified in Solid Edge** (user: "worked great"). A 2-page drawing PDF went inline;
  Claude called `allow_editing` itself; the edit took ~43 s with no Allow cards. It contains:
  - PDF attachments;
  - all Bash / PowerShell commands allowed without asking;
  - skill tick boxes (since 0.9.0);
  - no personal paths (since 0.9.1).
- **Untested:**
  - a big PDF (over 5 MB / 30 pages = the path-only route) inside Solid Edge (only tested in the console harness);
  - INSTALL.md followed on a fresh PC;
  - `setup.ps1 -AddIn` end to end (it would overwrite the installed panel here).
- **Finding:** headless `claude -p` (what the panel runs) loads a workspace's `.mcp.json` servers without any
  approval. Interactive Claude Code (VS Code / terminal) asks once per workspace.
- **Request = permission** (user rule): Claude calls `allow_editing` itself for a change the user asked for, never
  on its own initiative.
- **Environment:** Solid Edge running with Teamcenter OFF (offline); no scratch documents open.
- **Git:** main, clean, in sync with origin (post-commit hook auto-pushes). Last commit before this handoff:
  `b1d2ae4` (INSTALL.md). Commit `fb65be1` has an invisible BOM at the start of its subject; it is harmless and was
  not rewritten.

## 3. Files involved
- `INSTALL.md` (new): the step-by-step guide for a new PC. Covers prerequisites with checks, getting the code, the
  workspace, `setup.ps1`, connecting Claude (VS Code / CLI / desktop app), a first test, the chat panel, rules and
  skills, updating, uninstalling and troubleshooting.
- `README.md`: the front door for IT, with configuration, panel features and permissions, and the last full run.
  `setup.ps1` is the one-command setup.
- `addin/SeChatAddIn/Attachments.cs` (new):
  - saves and checks PDFs into `<data>\attachments` (kept 14 days);
  - counts pages, including compressed object streams;
  - `ReadHint` names a Python that has pypdfium2 / PyMuPDF / pypdf.
- `addin/SeChatAddIn/ClaudeSession.cs`:
  - the `Allowed` tool list (includes Bash, PowerShell);
  - `Send(...)` with the inline PDF limits: 5 MB / 30 pages per PDF, 12 MB / 60 pages per chat;
  - `LoadHistory` shows `[PDF: name]` and recounts the chat's PDFs;
  - `--add-dir` for the attachments folder.
- `addin/SeChatAddIn/WebChatPanel.cs` ("send" reads the `pdfs` list), `ui/chat.html` (PDF chips, picker, paste /
  drop).
- `addin/register.ps1` (`-Workspace`), `addin/unregister.ps1`.
- `dev/CLAUDE.md`: status, including the add-in 0.9.2 and full-regression 0.11.0 entries.
- Server: `se/design.py` (`union`), `tools/bodies.py`, `core/safety.py` (unsaved parts are editable after a server
  restart, line ~267), `tests/live/live_*.py`.
- Scratch test tools, not in the repo (`C:\Users\tadoan\AppData\Local\Temp\claude\s\699142836969\scratchpad\`):
  - `pdftest\`: drives ClaudeSession by reflection with real claude.exe;
  - `wvtest\`: loads a page in WebView2 and prints its web messages;
  - `regr_online\`, `regr_offline\`: today's regression logs.

## 4. What changed (this session)
- Add-in 0.9.0: skill tick boxes. Server 0.10.1: the user's request is the permission. Server 0.11.0: `union`.
- Demo deck rebuilt (15 slides).
- IT sharing: README, `setup.ps1`, add-in 0.9.1 without personal paths.
- Add-in 0.9.2: PDF attachments and all Bash / PowerShell allowed. Installed and verified in Solid Edge.
- Full regression on 0.11.0 (results above).
- INSTALL.md written; README links it.

## 5. What failed and why (dead ends: ruled out)
- **Hiding a skill with a deny rule**: the skill is still listed. Switching a skill off moves its folder instead.
- **Read tool with `pages` on a PDF**: fails with "pdftoppm is not installed" (poppler missing). Fixed with
  `ReadHint`, which names a Python with a PDF library. Installing poppler was not attempted.
- **Headless Edge (`msedge --headless --dump-dom`)**: exit 21, no output (likely a policy). Use the WebView2 harness.
- **No node.js on this PC**: JavaScript is checked in WebView2 instead.
- **union_spike hung silently**: in-process scripts must call `server.worker.start()`.
- **pip behind the proxy**: reports success without upgrading. `setup.ps1` checks the pip version, then retries
  with the Windows certificates.
- **PowerShell `git commit -F -` with a here-string**: becomes a pathspec. Write the message to a file (UTF-8
  without BOM). In double-quoted PowerShell strings `"\n"` is literal; use `` `n ``.
- **A stray "N" in a WebView2 test**: the hidden test window took focus while the user typed. Don't run UI
  harnesses while the user types.
- **Not a project problem**: the auto-mode command check sometimes gives no verdict. Retry later instead of looping.

## 6. Next step
1. **User**: once, attach a big PDF (over 30 pages) in the panel to try the path-only route in Solid Edge. Check
   `C:\SE_AddIn\addin.log` for `pdf <name>: ... path only`.
2. **User / IT**, when sharing: follow INSTALL.md on a fresh PC or account, including `setup.ps1 -AddIn`, and note
   every place it is unclear or fails. **Claude** then fixes the guide and `setup.ps1`.
3. **Still open** (dev/CLAUDE.md):
   - the company AI / data-policy decision (user);
   - re-measuring a real build for the runtime optimization (Claude, on request);
   - seating is parked.

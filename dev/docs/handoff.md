# Handoff: 1.0.1 released (panel 0.14.0: floating window + Usage fixes) (as of 2026-12-15 afternoon)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking (memory `no-confidentiality-checks`).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code or the chat panel inside Solid Edge, plus the design /
documentation skills in `SE MCP\skills`. **Week of 12/14: measure** - cost per task / session, model comparison
(Opus / Sonnet / Haiku - no Fable), weekly record + proposals (`dev/docs/plans/2026-12-14-measuring-plan.md`).
User 12/15: installing panel 0.14.0 this week "would not affect my testing record". Never call the server done / ready.

## 2. Current state
- **1.0.1 RELEASED 2026-12-15** = GitHub release v1.0.1 (Latest; exe 38.4 MB, sha256 4bb604d6..., rebuilt with qat_button.ps1, tag moved to 1331926; v1.0.0 kept as an
  older release). Installed private Python here still = 1.0.0 (the exe was not run here). 1.0.1 =
  attach survives dead ROT entries, toggle_construction
  keeps mesh names, **capture_drawing captures another sheet of a saved drawing that is already Dirty** (switch +
  put back). Panel chats use the dev venv (`skills\.mcp.json`), so a NEW panel chat has these; unit 299 pass.
- **Chat panel 0.14.0 INSTALLED 2026-12-15** (`register.ps1`; `C:\SE_AddIn`: SeChatAddIn.dll 0.14.0 +
  SeChatToggle.exe), Solid Edge was closed. NOT yet tried inside Solid Edge:
  - floating chat window on the MAIN window only (no file open), toggled by the macro button; hides when a file
    opens (chat goes on docked, a reply in progress shown via PartialReply), back when the last file closes if it
    was showing; with a file open the button brings the docked page to the front (SetActivePage);
  - Usage page: total above every bar (all bars when slot >= 30 px, else the highest only), hover fix (bars and
    labels `pointer-events: none`, tip on mouseenter), token counts (totals tile, tips, Tokens column, copied table).
- Tested: build; SeChatToggle.exe -> stand-in listener window 2/2; page JS parses. Headless Edge crashes on this PC
  (no screenshot of the Usage page).
- Today's panel log (`C:\SE_AddIn\addin.log`): no errors. Today's chats: one failure = capture_drawing sheet refusal
  (now fixed above).
- Git: last commit 5225d0b (1.0.1) + this handoff, pushed (auto-push hook). Left alone: the user's uncommitted skill edits
  (8 files under `skills/.claude/skills/`), `skills/.reference docs/`, `RENOVATION PLAN.md` (root, untracked).

## 3. Files involved
- `addin/SeChatAddIn/FloatingWindow.cs` - FloatingWindow (owned by SE main window, place in `<data>\panel_window.txt`)
  + ToggleWindow (message-only window "SeChatAddIn.Toggle", WM_APP+0x51).
- `addin/SeChatAddIn/AddIn.cs` - hand-over rules (AddPage / RemovePage / Toggle, `_restoreFloating`).
- `addin/SeChatToggle/` - the macro exe (finds the toggle window of the foreground SE process); built by
  `SeChatAddIn.csproj` target BuildToggleMacro into its bin folder; shipped by `register.ps1` + `installer/SolidEdgeMCP.iss`.
- `addin/SeChatAddIn/ClaudeSession.cs` (`_reply` locked, `PartialReply`), `WebChatPanel.cs` (SendInit posts it).
- `addin/SeChatAddIn/ui/chat.html` - Usage page (`colChart`, `hitBar`, `toks`, `rowToks`, `showUsage`).
- `solid-edge-mcp/src/solid_edge_mcp/tools/drawing_edit.py` - capture_drawing `may_switch` (Dirty check);
  `se/draft_sheets.py` capture().
- Plans: `dev/docs/plans/2026-12-15-floating-chat-window.md` (done + status), `2026-12-14-mesh-to-design.md` (next).
- README (panel features bullet + Quick Access Toolbar steps), `solid-edge-mcp/CHANGELOG.md` Unreleased.

## 4. What changed (this session, 12/15)
- Planned + built the floating chat window (user's design: start screen only, docked panel once a file opens;
  my addition: comes back when the last file closes). User: build it before other updates.
- Usage page fixes from the user's screenshot (totals on every bar, hover delay, tokens).
- Read today's panel log + chats; fixed the capture_drawing refusal on an already-changed saved drawing.
- Installed panel 0.14.0 here (user changed "next week" to "today").

## 5. What failed and why (ruled out)
- Headless Edge screenshots (`msedge --headless --screenshot`) crash here (GPU / network service); check pages in SE.
- The old 0.4.0 floating window (auto-shown, Ctrl+Alt+C keyboard hook) was removed by the user on 12-01; the new one
  starts hidden and only the macro button toggles it - don't bring the hook back.
- A "UnicodeEncodeError" seen while reading today's transcript was my own console script (cp1252), not the chat.

- 2026-12-15 later: `addin/qat_button.ps1` = the installer adds the start-screen toolbar button (run by
  register.ps1, removed by unregister.ps1); tested on copies of the theme files only; IN the rebuilt 1.0.1 exe.

## 6. Next step
1. **User:** open Solid Edge; add the button (Quick Access Toolbar > Customize > Macros >
   `C:\SE_AddIn\SeChatToggle.exe`; menu names not yet confirmed); click it on the start screen; open / close a part
   (hand-over both ways); Account > Usage by eye (labels, hover, tokens). Report what differs.
2. **Claude:** fix whatever step 1 finds (`C:\SE_AddIn\addin.log` lines "toggle:", "floating window").
3. **Measuring week:** user sample spec PDF + answer key, test part for T3; Claude comparison runs
   (`measure_chat.py`, T1-T5 x 3 models x 2); user blind rating Thu; Claude weekly report Fri (`panel_usage.py`).
4. **Next update (Claude):** `mesh_to_design` (plan `2026-12-14-mesh-to-design.md`, spikes first: mesh scale, mesh move).
- Skipped by the user (don't propose): Copy button check by eye, tip checks, extra regression tests.

`skills\.mcp.json` (untracked): `{"mcpServers": {"solid-edge": {"type": "stdio", "command":
"C:\\RYAN\\SE MCP\\solid-edge-mcp\\.venv\\Scripts\\python.exe", "args": ["-m", "solid_edge_mcp"]}}}`

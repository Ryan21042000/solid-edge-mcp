# Handoff: 1.0.1 released (panel 0.14.0 floating window + toolbar button, Usage fixes) (as of 2026-12-15 evening)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking (memory `no-confidentiality-checks`).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code or the chat panel inside Solid Edge, plus the design /
documentation skills in `SE MCP\skills`. **Week of 12/14: measure** - cost per task / session, model comparison
(Opus / Sonnet / Haiku - no Fable), weekly record + proposals (`dev/docs/plans/2026-12-14-measuring-plan.md`).
User 12/15: installing panel 0.14.0 this week "would not affect my testing record". Never call the server done / ready.

## 2. Current state
- **1.0.1 = GitHub release v1.0.1, Latest** (exe 38.4 MB, sha256 4bb604d6..., REBUILT once with qat_button.ps1;
  tag v1.0.1 moved to 1331926; the first upload, sha256 50a185d3..., lacked the script). v1.0.0 kept as older
  release. 1.0.1 = capture_drawing captures another sheet of a saved drawing that is already Dirty (switch + put
  back), attach survives dead ROT entries, toggle_construction keeps mesh names, chat panel 0.14.0, installer adds
  the start-screen toolbar button. Unit 299 pass.
- **Installed here:** panel 0.14.0 (`register.ps1`, `C:\SE_AddIn`: dll + SeChatToggle.exe). Private Python still
  1.0.0 (the 1.0.1 exe was not run here); panel chats use the dev venv (`skills\.mcp.json`), so new panel chats
  have the 1.0.1 server code. The user had already added the toolbar button by hand (theme "Solid Edge DE",
  Application environment, Id 62003, 14:26).
- **Not yet tried inside Solid Edge:**
  - floating chat window (start screen only; hides when a file opens, chat goes on docked incl. a reply in
    progress via PartialReply; back when the last file closes if it was showing; with a file open the button
    brings the docked page to the front);
  - Usage page: total above every bar (all when slot >= 30 px, else the highest), hover fix (bars / labels
    `pointer-events: none`, tip on mouseenter), token counts (tile, tips, Tokens column, copied table);
  - Solid Edge loading a button written by `qat_button.ps1` (tested on copies of the theme files only: add /
    already there / remove = original / default theme left alone / SE running = skipped).
- Git: last commit 9973800 + this handoff, pushed (auto-push hook). Left alone: the user's uncommitted skill edits
  (8 files under `skills/.claude/skills/`), `skills/.reference docs/`, `RENOVATION PLAN.md` (root, untracked).

## 3. Files involved
- `addin/SeChatAddIn/FloatingWindow.cs` - FloatingWindow (owned by SE main window, place in `<data>\panel_window.txt`)
  + ToggleWindow (message-only window "SeChatAddIn.Toggle", WM_APP+0x51).
- `addin/SeChatAddIn/AddIn.cs` - hand-over rules (AddPage / RemovePage / Toggle, `_restoreFloating`).
- `addin/SeChatToggle/` - the macro exe (posts to the toggle window of the foreground SE process); built by
  `SeChatAddIn.csproj` target BuildToggleMacro into its bin folder.
- `addin/qat_button.ps1` - adds / `-Remove`s the Run Macro control in
  `%APPDATA%\Siemens\Solid Edge\Version <n>\Customization\<theme>\<theme>-QATCustom.xml`, Environment
  "Application"; theme = `HKCU\...\Version <n>\PrefSets\CustomizationOptions` "Active Theme"; backup
  `<file>.before-sechat`; `-QatFile` for tests. Run by `register.ps1`, `-Remove` by `unregister.ps1`; shipped by
  `installer/SolidEdgeMCP.iss`.
- `addin/SeChatAddIn/ClaudeSession.cs` (`_reply` locked, `PartialReply`), `WebChatPanel.cs` (SendInit posts it).
- `addin/SeChatAddIn/ui/chat.html` - Usage page (`colChart`, `hitBar`, `toks`, `rowToks`, `showUsage`).
- `solid-edge-mcp/src/solid_edge_mcp/tools/drawing_edit.py` - capture_drawing `may_switch` (Dirty check).
- Plans: `dev/docs/plans/2026-12-15-floating-chat-window.md` (done + status), `2026-12-14-mesh-to-design.md` (next).
- README (panel features bullet: floating window + toolbar button), `solid-edge-mcp/CHANGELOG.md` 1.0.1.

## 4. What changed (this session, 12/15)
- Planned + built the floating chat window (user's design: start screen only, docked panel once a file opens;
  my addition: comes back when the last file closes). User: build it before other updates.
- Usage page fixes from the user's screenshot (totals on every bar, hover delay, tokens).
- Read today's panel log (no errors) + chats; fixed the capture_drawing refusal on an already-changed saved drawing.
- Installed panel 0.14.0 here; released 1.0.1 (version bump, CHANGELOG, READMEs, exe, GitHub Latest).
- Researched the toolbar storage, wrote qat_button.ps1, rebuilt the 1.0.1 exe and replaced the release asset
  (user: "just rebuild the 1.0.1", not 1.0.2).

## 5. What failed and why (ruled out)
- Headless Edge screenshots (`msedge --headless --screenshot`) crash here (GPU / network service); check pages in SE.
- The old 0.4.0 floating window (auto-shown, Ctrl+Alt+C hook) was removed by the user on 12-01; the new one starts
  hidden and only the macro button toggles it - don't bring the hook back.
- Writing a start-screen toolbar list into a theme that has none: not done on purpose - it would replace the
  default buttons (a fresh theme's QATCustom.xml holds only the Theme element). Those users add the button by hand.
- `gh release create --target <short sha>` = HTTP 422; use the full sha. PowerShell 5.1 + `2>&1` on build_exe.ps1
  aborts on pip's stderr notice; run it without the redirect. `gh release view` has no `isLatest` field.
- A "UnicodeEncodeError" seen while reading today's transcript was my own console script (cp1252), not the chat.

## 6. Next step
1. **User:** open Solid Edge; click the toolbar button on the start screen; open / close a part (hand-over both
   ways); Account > Usage by eye (labels, hover, tokens). Report what differs.
2. **Claude:** fix whatever step 1 finds (`C:\SE_AddIn\addin.log` lines "toggle:", "floating window").
3. **First install on another PC:** check the button appears (qat_button.ps1 output in the install log) or the
   "add it by hand" message.
4. **Measuring week:** user sample spec PDF + answer key, test part for T3; Claude comparison runs
   (`measure_chat.py`, T1-T5 x 3 models x 2); user blind rating Thu; Claude weekly report Fri (`panel_usage.py`).
5. **Next update (Claude):** `mesh_to_design` (plan `2026-12-14-mesh-to-design.md`, spikes first: mesh scale, mesh move).
- Skipped by the user (don't propose): Copy button check by eye, tip checks, extra regression tests.

`skills\.mcp.json` (untracked): `{"mcpServers": {"solid-edge": {"type": "stdio", "command":
"C:\\RYAN\\SE MCP\\solid-edge-mcp\\.venv\\Scripts\\python.exe", "args": ["-m", "solid_edge_mcp"]}}}`

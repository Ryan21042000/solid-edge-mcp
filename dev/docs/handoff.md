# Handoff: new design skills, panel 0.12.0 (workspace folder), release v0.18.0 (as of 2026-12-11)

Company names in this file are placeholders; the real names are in `dev/local/company.md` (gitignored).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code or the chat panel inside Solid Edge, plus design /
documentation skills in `SE MCP\skills` that the panel uses (later shipped in the installer as pre-built skills).
Server still under construction: never call it done.

## 2. Current state
- **GitHub PRE-RELEASE v0.18.0 published** (exe 38.3 MB, sha256 4e7ddfb5...5d75): server 0.18.0 (98 tools, first
  release of the drawing editing tools) + chat panel 0.12.0 + `WORKSPACE_GUIDE.md`. Unit 264 pass in the build.
- **Panel 0.12.0 built, NOT INSTALLED on this PC** (Solid Edge was open; `C:\SE_AddIn` is locked). Never tried
  inside Solid Edge. Installed here: exe 0.17.0, panel 0.11.0.
- **Panel workspace** (`OneDrive\Documents\Solid Edge Claude`) skills, copied from `SE MCP\skills` today:
  casegoods, docs-review, drawing-check, drawings, edit-part, shop-drawing (on); seating (off, the user unticked
  it). Plus `connectors\`, `.claude\commands\measure.md`, `.claude\scripts\render_pages.py`. No CLAUDE.md there
  (user declined adding one). The panel copies are COPIES: diff + pull back lessons before re-shipping (memory
  `panel-skills-are-copies`).
- Old panel skills (spec, redline, company-app skill, old casegoods / seating) backed up in
  `<data>\panel-skills-backup-2026-12-11.zip`.
- New skills untested on real jobs: edit-part, docs-review, shop-drawing. drawing-check was used once by the user
  in the panel (old Excel version; its `reports\` files left in the panel workspace).
- Git SE MCP: last commit d07e0d2 (notes), all pushed (PUBLIC repo, auto-push). Tag v0.18.0 pushed.
  Git skills (local only, no remote): last commit ea9f72f.
- Still waiting from earlier: open-from-Teamcenter plan (`docs/plans/2026-12-09-open-from-teamcenter.md`), panel
  sign-in for free accounts (`docs/specs/2026-12-10-panel-sign-in-plans.md`).

## 3. Files involved
- `skills/.claude/skills/edit-part/SKILL.md` - changes to any existing part (stretch, move_faces, replace_face,
  placing standard parts, refused edits, studying a body); casegoods `references/fixes.md` keeps only pulls /
  levelers / pocket floors.
- `skills/.claude/skills/docs-review/SKILL.md` - spec + redline analysis from documents attached in the chat
  (replaces spec / redline; no paths, no checklist, no model log).
- `skills/.claude/skills/drawing-check/SKILL.md` - drawing package QC (dims, model #, content, spelling, redline
  tracking, stone page, company checklist, severity); report in the chat only.
- `skills/.claude/skills/shop-drawing/` - SKILL.md (NOTES block + view notes + new power strip recipe; text the
  user copies); `references/notes.md` + `power-strips.md` = the team workbook's two "(New Template)" sheets, word
  for word (typos fixed, fractions `1 1/2"`, sheet errors fixed: 3T-AEA, USN3, seat cushion, glide labels).
- `skills/connectors/` - one note per MCP server (solid-edge, design-helper); `skills/CLAUDE.md` lists everything.
- `addin/SeChatAddIn/ClaudeSession.cs` - `SetWorkspace` + `CopyServerEntry`, `TranscriptPath`, chats.txt 4th column
  (workspace), RecentChats per workspace. `WebChatPanel.cs` - `ChangeWorkspace` (folder picker), init sends
  workspace. `ui/chat.html` - Account menu Workspace section.
- `WORKSPACE_GUIDE.md` (root, shipped by the installer) - generic guide for organizing a design workspace.
- `solid-edge-mcp/CHANGELOG.md` - "Installer v0.18.0" section; README / INSTALL - panel workspace setting.

## 4. What changed (this session)
- Workspace layout ideas adopted: edit-part skill split from casegoods; `connectors\` notes; WORKSPACE_GUIDE.md.
- Panel skills folder cleared (backup zip) and refilled from `SE MCP\skills`.
- New skills docs-review, drawing-check, shop-drawing (user's answers: notes grouped, typos corrected, spaced
  fractions, user pastes the notes; drawing-check: no Excel report).
- Panel 0.12.0: change workspace from the panel; FIX reopened chats since 0.11.0 showed "(earlier messages not
  found)" (transcript now read from `<data>\claude\projects` first).
- Release v0.18.0 built and published.

## 5. What failed and why (ruled out)
- Excel report for drawing-check: built (stdlib xlsx writer, opened fine in Excel) then dropped by the user - don't
  bring it back.
- Pointing the panel at `SE MCP\skills` directly: user said no; keep copies.
- `python -` in Git Bash hangs (Store alias waits on stdin); use the venv python or the Edit tool.
- `-I` ignores PYTHONIOENCODING: use `sys.stdout.reconfigure(encoding="utf-8")` for pypdfium2 text dumps.
- The installed private Python has no openpyxl; read .xlsm with zipfile + XML (scratch script pattern).
- `mv` / `rmdir` of a folder fails while it is the shell's cwd ("Device or resource busy").

## 6. Next step
1. User: close Solid Edge, run `SolidEdgeMCP-Setup-0.18.0.exe` (or `addin\register.ps1`) to install panel
   0.12.0 + server 0.18.0; then check in Solid Edge: Account > Workspace (show, change, open), reopen an old chat.
2. User: try the new skills in a new panel chat: a spec / redline (docs-review), a finished drawing (drawing-check),
   "generate notes" / a new power strip cut sheet (shop-drawing), "make it 2 in taller" (edit-part).
3. Claude: fold the user's corrections into the skills in `SE MCP\skills` (diff the panel copies first), commit
   locally, re-ship to the panel.
4. Later (user's call): open-from-Teamcenter plan; panel sign-in plan.

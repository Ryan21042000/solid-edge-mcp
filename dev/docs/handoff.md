# Handoff: server 0.20.0 (Teamcenter open, drawing tables / callouts), skills public, panel 0.12.2 (as of 2026-12-11 evening)

Company names in this file are placeholders; the real names are in `dev/local/company.md` (gitignored).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code or the chat panel inside Solid Edge, plus the design /
documentation skills in `SE MCP\skills`. This week: teach the drawing and shop-drawing skills during real work.
Next week (user's plan): cost per task / session, model comparison (Opus / Sonnet / Haiku - no Fable), weekly
"record and propose updates". Server still under construction: never call it done.

## 2. Current state
- **Server 0.20.0 (100 tools), unit 297 pass, committed and pushed.** Check which version a chat runs with
  get_session_info `server_version` (/mcp reconnect after a change).
  - 0.19.0 `open_from_teamcenter` (read-only, latest revision, fresh download): live 5/5 on a part item. Drawing /
    assembly items untried.
  - 0.19.1 `set_table_cells` redraws (Table.Update) + `\n` -> `\r\n` (line break in a cell); tables report
    `sheet` / `origin_mm` / `on_sheet`.
  - 0.20.0 `edit_callout_text` (in place; keeps `%{...}` property links unless replace_links); annotations show
    `source_text`. Text boxes refused (writing them wipes numbering / formatting).
- **Installer `dist\SolidEdgeMCP-Setup-0.20.0.exe` built** (38.3 MB, server 0.20.0 + panel 0.12.2), NOT published.
  **INSTALLED here 2026-12-11 20:33** after Solid Edge closed (silent, `/WORKSPACE="C:\RYAN\SE MCP\skills"
  /TASKS="chatpanel"`, exit 0, 21 s): installed server 0.20.0, panel DLL 0.12.2.0, panel workspace still
  `C:\RYAN\SE MCP\skills`, `skills\.mcp.json` restored to the dev venv server (untracked; content at the end).
  Not yet seen inside Solid Edge (start screen version, Copy button).
- **Panel 0.12.2** = Copy button on code blocks (text goes to the Windows clipboard through the add-in). Not yet
  seen inside Solid Edge.
- **Panel workspace = `C:\RYAN\SE MCP\skills`** (panel_workspace.txt): the panel runs on the repo's skills; lessons
  it writes show up as uncommitted changes in `skills/` (review + commit). `skills\user-info.md` (gitignored) holds
  the user's initials.
- **skills/ is now TRACKED in the public repo** (user: not confidential any more). Old local skills history:
  `c:\RYAN\SE MCP backup 2026-12-11 skills-git.zip`. Repo cleanup: dev/explore, dev/archive, demo material, old
  notes, hole_settings backup, the design log (now `dev/docs/solid_edge_design_log.md`) are local-only (ignored).
- **Teamcenter save / close: CANCELLED** (user). Rule 1 stands; read-only open is the whole Teamcenter integration.
- Git: last commit = this handoff, all pushed (auto-push). Releases on GitHub: v0.18.0, v0.18.1 (pre-releases).

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/se/tc_open.py` - open_from_teamcenter (the only SolidEdgeTCE user, 5-member
  allowlist; guard `tests/unit/test_tc_guard.py`). Spec / plan: `dev/docs/specs|plans/2026-12-09-open-from-teamcenter*`.
- `se/draft_sheets.py` set_table_cells (Update, CRLF); `se/draft_items.py` tables_info placement, `_annotation`
  source_text; `se/draft_annot.py` edit_callout_text; tools in `tools/files.py`, `tools/drawing_edit.py`.
- `dev/docs/gotchas.md` G63 (Teamcenter open, live result), G64 (tables, callouts, text boxes).
- `skills/.claude/skills/drawings/SKILL.md` - new sections: work inside the drawing area, sizes W X D X H (numbers
  only), leave NOTES alone. `references/sheets-text.md` - template tables (finish chart, components chart, handed
  sub-table, revision chart rule), title-block callouts (stone page), Property Manager fields of the drawing.
- `skills/.claude/skills/shop-drawing/SKILL.md` - NOTES output = one code block, plain lines, no numbers.
- `addin/SeChatAddIn/ui/chat.html` + `WebChatPanel.cs` - Copy button (`t: "copy"` message -> Clipboard.SetText).
- `installer/SolidEdgeMCP.iss` - task labels shortened (professional text: memory `professional-installer-text`).

## 4. What changed (this session, after the v0.18.1 release)
- Installer labels shortened; repo cleanup; skills pushed; README (skills table, numbers).
- open_from_teamcenter built from the 12/9 plan and live-tested; save / close cancelled the same day.
- Drawing work with the user on test drafts: tables (redraw fix, on-sheet table, names, handed sub-table, revision
  chart rule, line breaks), stone page title callouts (edit_callout_text), Property Manager fields (drawing only,
  set_drawing_properties works on a saved TC drawing after allow_editing).
- Shop-drawing: first notes generated for the user's desk (plain lines); minibar / microwave size typos fixed.
- Panel 0.12.2 Copy button; installer 0.20.0 built.

## 5. What failed and why (ruled out)
- A bare `\n` in a table cell is dropped by Solid Edge ("AB"); `\r\n` works.
- Writing `TextBox.Text` wipes per-paragraph formatting (numbered list, color): user said leave NOTES alone - the
  user pastes notes. TextEdit (SetSelect / SetNumberList) could restore it; not built.
- Overwriting a callout that holds `%{Document Number}-B` replaced the property link with plain text (restored);
  the tool now refuses that.
- Table `GetOrigin` corner follows AnchorPoint and is not fully worked out (revision table); on_sheet uses the
  origin only.
- Unsaved documents report FullName = their name ("Draft1"), not "": check for a path separator instead.
- Teamcenter save / close: cancelled by the user - don't propose it again.
- Known small bugs, not fixed: capture_drawing of the template's STONE sheet comes out cropped; get_draft_info
  block `scale` prints a bound method (Scale is a method).

## 6. Next step (updated 2026-12-13)
Done 12/13: standards skill (STURDY / table tip calc ON REQUEST only, ADA, construction defaults; learned from
`_Training Material`, gitignored); drawer gaps per Drawers 101; 0.20.1 (STONE capture crop, block ScaleFactor);
GitHub pre-release v0.20.1 (exe sha256 622328d7...6daa). INSTALLED here 2026-12-13 (silent, server only `/TASKS=""` - SE was open, panel unchanged at 0.12.2;
note: uninstall now won't unregister the panel, run addin\unregister.ps1 by hand if ever needed); installed
server 0.20.1 / 100 tools; `skills\.mcp.json` restored to the dev venv (also 0.20.1). Panel 0.12.2 loads from C:\SE_AddIn (registry text says 0.11.0.0: stale, harmless).
1. Week of 12/14 = `dev/docs/plans/2026-12-14-measuring-plan.md` (version FROZEN except blocking fixes):
   Mon panel_usage.py + measure_chat.py (workspace -> SE MCP\skills, --model, T1-T5), user sends a spec PDF +
   answer key; Tue-Wed 30 comparison runs; Thu blind rating + model pick; Fri first weekly report.
2. User skipped: Copy button check by eye, tip check on a real piece (never suggest it), drawing views parking.

`skills\.mcp.json` (untracked) for the dev workspace:
`{"mcpServers": {"solid-edge": {"type": "stdio", "command": "C:\\RYAN\\SE MCP\\solid-edge-mcp\\.venv\\Scripts\\python.exe", "args": ["-m", "solid_edge_mcp"]}}}`

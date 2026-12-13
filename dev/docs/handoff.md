# Handoff: server 0.20.1 released + installed, standards skill, measuring week ahead (as of 2026-12-13)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking (memory `no-confidentiality-checks`).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code or the chat panel inside Solid Edge, plus the design /
documentation skills in `SE MCP\skills`. **Week of 12/14: measure** - cost per task / session, model comparison
(Opus / Sonnet / Haiku - no Fable), weekly record + proposed updates (`dev/docs/plans/2026-12-14-measuring-plan.md`).
Version under test is FROZEN for that week (blocking fixes only). Server still under construction: never call it done.

## 2. Current state
- **Server 0.20.1 (100 tools), unit 299 pass.** GitHub PRE-RELEASE v0.20.1 (exe 38.3 MB, sha256 622328d7...6daa,
  server 0.20.1 + panel 0.12.2).
- **Installed here 2026-12-13**, silent, server only (`/TASKS=""`, Solid Edge was open): installed server 0.20.1 /
  100 tools; panel untouched = 0.12.2 in `C:\SE_AddIn` (registry Assembly text says 0.11.0.0: stale, harmless - not
  strong-named). Side effect: uninstall won't unregister the panel (run `addin\unregister.ps1` by hand if needed).
- `skills\.mcp.json` (untracked) = the dev venv server (also 0.20.1); content at the end.
- VS Code chats need **/mcp reconnect** to load 0.20.1; new panel chats start it automatically.
- Verified from files only: panel 0.12.2 loads, the 12/12 panel chat ran server 0.20.0 on Opus 5.5. The Copy button
  was never seen by eye (user skipped it).
- **Untested:** standards `stability_check.py` on a real model (only synthetic cases, hand-checked); doors are not in
  its STURDY calc.
- Git: last commit = this handoff, all pushed (auto-push hook), working tree clean except untracked local files.

## 3. Files involved
- `skills/.claude/skills/standards/` - NEW skill: `SKILL.md` (which standard applies, answer format; runs ONLY when
  the user asks), `references/sturdy.md` (ASTM F2057-23 scope / tests / label, carpet test LOADED),
  `stability.md` (company WI method, densities: quartz 152), `ada.md` (2010 ADA + CSA B651 + California; safe
  15-48 in., 9 in. min special cases), `furniture-101.md` (drawers, slides, gaps, tops, edges, glass, stone,
  minibar), `scripts/stability_check.py` (`csu` = STURDY 9.2.1-9.2.3, `table` = 125 lb 1 in. inside the edge;
  input from get_mass_properties; stdlib only).
- `skills/.claude/skills/casegoods/SKILL.md` + `references/construction.md` - drawer gaps per Drawers 101.
- `skills/.claude/skills/docs-review/SKILL.md` - ADA flag on ADA jobs only; tipping only if asked.
- `solid-edge-mcp/src/solid_edge_mcp/se/draft_sheets.py` - `fit_sheet()` (FitEx igFitSheet) used by capture.
- `solid-edge-mcp/src/solid_edge_mcp/se/draft_items.py` - `_block` reads `ScaleFactor`.
- `dev/docs/gotchas.md` G65 (window fit, ZoomArea pixels vs ZoomAreaEx meters, Scale() resizes).
- `installer/build_exe.ps1` - pip stderr warning no longer stops the build.
- `dev/docs/plans/2026-12-14-measuring-plan.md` - the week's plan.
- `_Training Material/` (gitignored, local) - the source PDFs / decks; text extracts were in a session scratchpad.
- Local spikes (gitignored): `dev/explore/capture_stone_crop.py`, `capture_zoomarea.py`, `verify_capture_blocks.py`.

## 4. What changed (this session, 12/13)
- Read all training material (ADA, Furniture 101, STURDY, 2 stability WIs) -> `standards` skill; `_Training
  Material/` added to .gitignore.
- User decisions: quartz 152; STURDY carpet test with drawers loaded; drawer gaps = Drawers 101 (3/32 to side /
  divider panels, 1/8 top / bottom / between; replaces 1/8 all round + top-drawer 3/32); safe 15-48 in., 9 in. min.
- docs-review connected to standards, then trimmed: never raise tipping / STURDY unless asked (memory
  `no-unasked-tip-checks`).
- 0.20.1: STONE sheet capture no longer cropped; block scale fixed. Released + installed.
- shop-drawing: view notes only when asked (the user's own edit, committed).
- Measuring plan for 12/14 written.

## 5. What failed and why (ruled out)
- `SheetWindow.Fit()` zooms to every item incl. template boxes beside the paper -> cropped captures. Use FitEx(4).
- `SheetWindow.ZoomArea(x1..y2)` takes window PIXELS: sheet meters -> 0x80070057. `ZoomAreaEx` takes meters.
- `BlockOccurrence.Scale(...)` RESIZES the block - never call it to read; use `ScaleFactor`.
- Build on Windows PowerShell 5.1 with `$ErrorActionPreference = "Stop"`: pip's stderr warning ("site-packages\bin
  already exists") became a terminating error. Fixed in build_exe.ps1 (Continue around that pip call).
- Installing the panel task while Solid Edge runs: the DLL in `C:\SE_AddIn` is locked - install server only, or
  close Solid Edge first.
- Seeing the panel UI: a desktop screenshot only shows what is in front (VS Code / browser); don't take over the
  user's screen - verify from installed files / transcripts instead.
- Source conflicts settled (don't re-ask): quartz 144 vs 152 -> 152; STURDY 9.2.3 empty vs loaded -> loaded;
  safe 9 vs 15 in. -> 15-48, 9 min special cases. Steel 488 vs 489 -> 489 (not asked).
- Archived 1991 ADA standard / DOJ lodging checklist: superseded by 2010 (e.g. 54 in. side reach is old).

## 6. Next step
1. **User (Mon):** send one sample spec PDF you know well + a 5-10 line answer key; name a saved test part for T3
   (or Claude uses the mirror-panel test part).
2. **Claude (Mon):** `dev/scripts/panel_usage.py` (panel transcripts -> cost / minutes / tokens per task, price
   table from the current Anthropic price list); update `measure_chat.py` (workspace `SE MCP\skills`, `--model`,
   tasks T1-T5); one dry run.
3. **Claude (Tue-Wed):** 30 comparison runs (5 tasks x 3 models x 2), Solid Edge open, only new unsaved docs,
   ideally while the user is away from Solid Edge.
4. **User (Thu, 15 min):** blind rating of T4 / T5; Claude: model recommendation for the user's OK.
5. **Claude (Fri):** first weekly report `dev/docs/measure/weekly-2026-12-18.md` + up to 5 proposals.
6. **User, all week:** normal work in the panel (= the real-use data). One task per chat where convenient.
- Skipped by the user (don't propose): Copy button check by eye, tip check on a real piece, drawing views /
  dimensions / stone markers (parked until the next drawing), scrubbing old commits.

`skills\.mcp.json` (untracked) for the dev workspace:
`{"mcpServers": {"solid-edge": {"type": "stdio", "command": "C:\\RYAN\\SE MCP\\solid-edge-mcp\\.venv\\Scripts\\python.exe", "args": ["-m", "solid_edge_mcp"]}}}`

# Handoff: 1.0.3 released + installed (trace_outline); checked for a PC without Python (as of 2026-12-17)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking (memory `no-confidentiality-checks`).

## 1. The goal
A generic Solid Edge MCP server (tools only), run from VS Code, the Claude desktop app or the chat panel inside
Solid Edge, plus the design / documentation skills in `SE MCP\skills`. Build the tools the panel chats ask for
(`problems.log`, `report_issue`). Now: the user is SHARING the project with a colleague who has no Python.
Never call the server done / ready.

## 2. Current state
- **1.0.3 = GitHub release v1.0.3, Latest** (`dist\SolidEdgeMCP-Setup-1.0.3.exe`, 38.4 MB, sha256 44b79cfa...;
  tag v1.0.3 = e462732). 126 tools = 1.0.2 + `trace_outline`. INSTALLED here (server + desktop app; panel 0.14.1).
- **PC without Python: confirmed for the server** (no Windows Sandbox here, so no real clean-PC install).
  The installed bundle: `python311._pth` only, no editable links, nothing loaded from outside the app folder, the
  only non-shipped DLL (MSVCP140) is used by pywin32's MAPI modules only. Run with PATH = Windows only and fresh
  data / scratch / temp folders: 126 tools, makepy wrappers built from scratch, `trace_outline` pebble 41 x 26 in
  0.7 s, errors logged. No Solid Edge call. setup.ps1 never looks for a system Python when `<app>\python` exists.
- What the colleague gets / needs: the exe (unsigned: SmartScreen "More info > Run anyway"); the skills are NOT
  in the exe: copy `skills\CLAUDE.md`, `skills\.claude` and `skills\.reference docs` into the workspace; Solid
  Edge 2025 / 2026; Claude Code (paid plan) for the panel + skills, or the desktop app (any account, no skills);
  the KH Vibe app only for the kh-vibe skill.
- **Known gap (noted in the update plan, not fixed):** the panel's read hint for PDFs not sent inline (> 5 MB /
  30 pages) doesn't search the installer's private Python -> on a PC without Python it names none.
- Untested: `trace_outline` end to end from a real chat (preview -> trace -> `sketch_from_points` in SE);
  `units="mm"`; hidden mode beyond the leather top; panel CommandPolicy inside SE.
- Git: last commit ac59620 (reference docs) + this handoff, pushed (origin/main = HEAD). Left alone: the SOW
  .docx in the root.

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/trace/` (load, outline, hidden, scale, overlay, api) + `tools/trace.py`:
  the trace tool; `tests/unit/test_trace.py` (24).
- `installer/SolidEdgeMCP.iss`, `installer/setup.ps1` (bundled branch = self-check only), `build_exe.ps1`.
- `addin/SeChatAddIn/Attachments.cs` `FindPdfPython` - the big-PDF hint (the gap above).
- `skills/.claude/skills/standards/SKILL.md` + `references/stability.md` - now run with the private Python.
- `skills/.claude/skills/shop-drawing/SKILL.md` - `<workspace>\.reference docs`.
- `skills/.reference docs/` (new in git): Metro LED pricing (58 MB), SELF configurator (10 MB), Shop Drawing Notes.
- `dev/docs/plans/2026-12-21-skill-upgrade.md` - step 3 panel hint fix (-> 1.0.4), step 6 sharing notes.
- Scratch checks: `scratchpad/cleanpc/bundle_check.py` (paths + DLL imports), `cleanpc/clean_run.py` (stripped env).

## 4. What changed (this session)
- Built `trace_outline` (1.0.3), installed it, released it; explained the server / panel / learning and scripts.
- Checked the installer for a PC without Python (above). Fixed: standards ran `python` bare; shop-drawing and
  casegoods had `C:\RYAN` paths (runtime_stats marked developer-PC only); README status -> 1.0.3.
- Pushed `skills/.reference docs` (user: "that's fine"; repo is public, so the Metro prices are public too;
  GitHub warned > 50 MB, accepted; +70 MB for every clone).

## 5. What failed and why (ruled out)
- Windows Sandbox: not on this laptop -> clean-PC check done with a stripped environment instead.
- `C:\Windows\py.exe` (this PC's launcher) is on a Windows-only PATH: drop `%SystemRoot%` from PATH in such checks.
- Trace dead ends: one ink threshold misses faint scans / 170 alone closes corner triangles (tiers 100/130/170
  stay); a hidden-end guide from any non-thin ink snaps onto solid lines (thin first, band fallback); raw Hermite
  samples crowd (re-space); auto angle tolerance 1 deg.
- Installer while the installed python.exe runs: it replaces `{app}\python` - end those first (the desktop app
  stays in the tray after its window closes).

## 6. Next step
1. **User:** share the release link + the three skills folders with the colleague; they install with the exe and
   pick a workspace.
2. **User:** try `trace_outline` from a chat on an organic drawing, check the overlay, sketch it in SE.
3. **Claude:** fix what steps 1-2 find (`<data>\logs\problems.log`, calls.log, `C:\SE_MCP_Scratch\traces`).
4. **Next update (week of 12/21, plan `2026-12-21-skill-upgrade.md`):** panel big-PDF hint -> private Python
   (1.0.4 exe), skill recipes, model / effort per task; `mesh_to_design`; later ship the skills in the installer.
5. **User decides:** remove the two outdated panel lessons (table rows deletable, title block refresh since 1.0.2).

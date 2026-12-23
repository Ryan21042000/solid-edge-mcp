# Solid Edge design skills - development workspace

The design skills that go with the solid-edge MCP server (shipped by the installer since 2026-12-23: list in `..\installer\workspace_setup.py`).
Open THIS folder in VS Code to develop and test them against a live Solid Edge session. The server code lives one
level up (`..\solid-edge-mcp`, developed from the `SE MCP` workspace); this workspace only USES it.

- `.claude\rules\design.md` - **the rules of every chat** (KH templates, fewer steps, PDFs, origin; loaded by Claude Code by
  itself). Shared rules go THERE: the installer ships it with the skills. This file = this development workspace only.
- `.claude\skills\casegoods` - casegoods modeling (active).
- `.claude\skills\seating` - seating modeling (still learning).
- `.claude\skills\drawings` - drawings (.dft) work (written 12/9/26, still learning).
- `.claude\skills\edit-part` - changes to an existing part, any kind (move, stretch, extend, place, remove);
  split out of casegoods `fixes.md` on 12/11/26 (casegoods-only edits stay there).
- `.claude\skills\docs-review` - spec / redline analysis from documents attached in the chat (12/11/26; replaces
  the old `spec` + `redline` skills, backup in `%LOCALAPPDATA%\SolidEdgeMCP\panel-skills-backup-2026-12-11.zip`).
- `.claude\skills\drawing-check` - QC of a drawing package (+ redline comparison, company checklist), report in the chat (12/11/26).
- `.claude\skills\shop-drawing` - NOTES section + view notes in the company wording; references = the workbook's
  "Notes (New Template)" + "POWER STRIPS (New Template)" sheets (12/11/26; in the panel).
- `.claude\skills\standards` - stability / STURDY tip calc from the model (`scripts\stability_check.py`), ADA /
  CSA B651 / California dimensions, company construction defaults; learned from `..\_Training Material`
  (gitignored) on 12/13/26.
- `.claude\skills\kh-vibe` - find a job's files / specs in the KH Vibe app from a DR number, a "<task> - <file>"
  line or a model number (never search the disk), end-of-job notes / status / Model Log (12/16/26; was
  `connectors\kh-vibe.md`).
- `connectors\` - one note per MCP server (`solid-edge.md`, `kh-vibe.md`): what it is for, environments /
  permission, what to do when a call is refused. Read only when a call fails or a tool is missing.
- `.claude\commands\measure.md` - `/measure`.
- `.claude\scripts\render_pages.py` - PDF pages -> PNG (+ crop), used by casegoods (fallback for the server's `read_pdf`).
- Moved here from `C:\RYAN\Design Engineer` on 2026-12-10 (user). Design Engineer is shop drawings only now.

## Version control
This folder is part of the SE MCP repo (PUBLIC on GitHub, auto-push) since 2026-12-11 (user: the skills are not
confidential anymore). Drawings, PDFs, images and CAD files never go in (skills/.gitignore).

## Company standards
- Company standards learned while modeling: casegoods keeps them under "For the knowledge base" at the end of its
  SKILL.md; the user copies them to the shop-drawing knowledge base (Design Engineer) when wanted.

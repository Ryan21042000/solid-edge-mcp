# Handoff: 1.0.5 published (mirror tool, read PDF), test week running (as of 2026-12-22, 15:40)

Company names in tracked files are placeholders; the real names are in `dev/local/company.md` (gitignored). User
2026-12-13: nothing is confidential - commit / push without asking. Still never commit drawings / CAD files.

## 1. The goal
A generic Solid Edge MCP server (tools only) + the design / documentation skills in `SE MCP\skills`, used mostly from the
chat panel inside Solid Edge. Now: panel jobs FASTER and CHEAPER ("I prefer Claude to jump right into action instead of
long time thinking"), measured this week against the old skills. Never call the server done / ready.

## 2. Current state
- **Published:** GitHub release v1.0.5 = Latest (exe 38.7 MB, sha256 64033b8c...): server 1.0.5 (128 tools) + panel 0.17.1.
- **Installed on this PC: server 1.0.4 + panel 0.17.0.** The user installs 1.0.5 themselves. Until then the panel has no
  `mirror_part`, no `read_pdf`, and can't link a second model to a drawing; the skills (read live from this working
  tree) have a fallback for PDFs and tell the user to make the mirrored part.
- **Works (live, own test documents):** `mirror_part` 18 of 18 bodies, ordered + synchronous, about 2 s; LEFT UNIT sheet with
  the opposite part; sheet tabs redrawn after a move. Block notes confirmed by the user's own panel job (5147A01AXX).
- **`read_pdf`:** 16 PDFs of DR-17683, 57 comments, under 0.3 s each, also through the installer's bundled server.
- **Untested:** the 1.0.5 installer itself, panel 0.17.1 inside Solid Edge, `read_pdf` / `mirror_part` in a panel chat.
- 367 unit tests pass. No full live regression was run for 1.0.4 / 1.0.5.
- Test week, 12/22 so far (`panel_tasks.py`): 22 messages, $0.37 / 0.78 min each (old skills $0.50 / 1.21 min); the one
  "model to match spec" chat $2.51 / 6.6 min (old $7.33 / 19.6 min). Small sample.
- Git: only `main` (local + GitHub), code at f513a34 = tag v1.0.5, then this handoff; pushed. Untracked in the root, leave
  alone, never commit: the SOW .docx and `OPPOSITE HANDED UNIT.mp4`.

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/se/mirror_part.py`: mirrored copy of a whole part + check against the source.
- `.../pdf/read.py`, `pdf/__init__.py` (LOCK for every PDFium use), `tools/pdf.py`: `read_pdf`.
- `.../se/draft_sheets.py`: `refresh_tabs`, `save_picture` (blank picture retry). `.../se/draft_blocks.py`: block notes.
- `solid-edge-mcp/tests/live/live_mirror_part.py <source> [<opposite>] [--allow-dirty]`: refuses to start while an open document
  has unsaved changes; `--allow-dirty` only after the user's OK.
- `skills/.claude/skills/drawings/SKILL.md`: R6 block notes, R7 opposite-handed unit. `skills/CLAUDE.md`: PDF rules.
- `skills/blocks/*.dft`: the user's block libraries (local only, gitignored, not in the installer).
- `addin/SeChatAddIn/Attachments.cs`: the hint for PDFs too big to attach.
- `dev/docs/gotchas.md` G78 - G81; `solid-edge-mcp/CHANGELOG.md` 1.0.4 / 1.0.5; `dev/CLAUDE.md` status.
- Measuring: `dev/scripts/panel_tasks.py [day]`, `step_breakdown.py`, `panel_usage.py`;
  `dev/docs/plans/2026-12-14-measuring-plan.md` (weekly report goes there), `2026-12-21-skill-upgrade.md` (plan).
- Build: `installer\build_exe.ps1` (75 s), then `gh release create`.

## 4. What changed (this session, 2026-12-22)
- 1.0.4: `find=` / `sheet=` in get_draft_info, block notes, clearer `measure`, effort per skill, panel 0.17.0.
- 1.0.5: `mirror_part`, `model=` links a second part, sheet tab redraw, blank picture retry, `read_pdf`, PDF lock, panel 0.17.1.
- The user's drawing 5265A05AXX: changes redone after the crash, LEFT UNIT sheet added next to MAIN VIEWS; saved by the user.
- Branches `block-notes`, `v1-0-4`, `opposite-unit`, `pdf-read` merged and deleted; `build-sketch` (cancelled) deleted, last
  commit e2c1a19.
- ffmpeg and Poppler installed for this user (on PATH after a VS Code restart).

## 5. What failed and why (ruled out)
- **Solid Edge crashed once** (13:51, mshtml.dll) in the second run of live_mirror_part; the user lost unsaved drawing changes.
  4 later runs: no crash. The dump points at window handling, no part-copy code seen; cause NOT proven. Live tests only
  with the user's work saved, and ask first.
- `Models.AddCopiedPart(Ex)` with a mirror plane always merges the bodies: use CopyConstructions + ToggleToDesigns (G79).
- `Sheet.Number` alone, activating the sheet and `DisplaySheetTabs` off / on don't redraw the tabs (G80). `capture_drawing`
  doesn't show tabs: check them on a picture of the window.
- A saved document can turn "changed" without an edit, so asking the user to save again and again doesn't help.
- OCR (Windows built-in) for dimensions on scans: 1 1/2 read as 1/2, some lost. Claude reads them from the picture.
- Upgrading the PDF engine (pypdfium2 5.15.0): not needed, 47 pages without a failure.
- "Pictures over ~1568 px are shrunk" in `skills/CLAUDE.md` looks outdated (a page arrived at 2380 px in VS Code); not
  confirmed in the panel, so the rule is unchanged.

## 6. Next step
0. **PAUSED 2026-12-23 (PC restart), waiting for the user's yes: build 1.0.6 + write the IT request.** Issues from the
   2026-12-22 meeting (colleagues installing): `Install.cmd` failed (message never seen; a clean copy installs fine
   here, 367 tests), the exe was stopped at an admin / security prompt, skills hard to set up, KH template not used.
   - Found: the exe never asks for admin (asInvoker) but is UNSIGNED, and Windows here blocks unknown downloaded
     programs without "Run anyway" (colleagues' PCs: probably the same, not checked). IT must approve or sign it; don't
     work around the block. The installer ships no skills and no CLAUDE.md, so the KH_Part / KH_Draft rule is missing too.
   - Proposed 1.0.6 (own branch): (1) the exe puts seven skills + the KH rules into the workspace (not kh-vibe, not
     seating); (2) an update backs up changed skills, never overwrites the user's own CLAUDE.md; (3) a generic default
     template setting on the server, names filled in by the installer (the desktop app doesn't read the workspace);
     (4) INSTALL.md: exe only for colleagues, no "Run anyway" advice.
   - Also proposed: skills cleanup after the Friday comparison (casegoods build sequence written twice, drawings recipe
     order, lessons section at the end everywhere). No answer yet.
1. **User:** close Solid Edge, install 1.0.5 (tick "Install the chat panel inside Solid Edge"), check that the start screen
   says server v1.0.5. Then try a redline PDF ("list every comment") and an opposite unit (save open work first).
2. **User:** keep one new chat per job; some small jobs on Sonnet / Haiku for the model comparison.
3. **Claude, when the user asks (daily check is on hold):** `panel_tasks.py`; compare PDF rounds per job before / after
   `read_pdf` (before: 3 to 9). Failed calls 12/22 (10, not 6) = fix list in
   `docs/plans/2026-12-21-skill-upgrade.md` "Failed calls to fix in the next update"; not built yet.
4. **Claude, Friday 12/25:** weekly report (step_breakdown since 2026-12-18T06:25 vs the baseline, panel_usage, model per job
   type) into the measuring plan; then the user decides on the model per task type.
5. **After that:** the "learn from the user's manual edits" upgrade: brainstorm + spec with the user first, own branch.
6. Swatch label wording on 5265A05AXX MAIN VIEWS: asked, user "no need now". Don't ask again.
7. **Parked ("not now", 2026-12-22):** a note library for other users (shared folder setting, blocks picked by name, drawings
   skill in the installer). Don't start it unasked. Later: `mesh_to_design`, slow server tools.

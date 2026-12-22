# Solid Edge design skills - development workspace

The design skills that go with the solid-edge MCP server (planned: shipped in the installer as pre-built skills).
Open THIS folder in VS Code to develop and test them against a live Solid Edge session. The server code lives one
level up (`..\solid-edge-mcp`, developed from the `SE MCP` workspace); this workspace only USES it.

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

## Fewer steps, every job (skill upgrade 12/18/26)
Every step resends the whole chat, so steps cost more than words.
- **Act first (user 12/22/26):** after the first read go straight to the tool calls. No long planning, no status
  lines between steps ("Mapping the dimensions..."), one short reply at the end. Stop to ask only when a missing
  answer would change the result. Still check each call's result, and say what failed or was not done.
- **Effort per skill (12/22/26):** `effort:` in each SKILL.md header. low = edits, drawings, notes, file lookup; medium =
  builds, spec / redline review, checks, standards. Every skill sets one: a skill without it keeps the level of the
  skill loaded before it. A level picked in the panel other than medium wins.
- Start from the skill's **Recipes** table; load ALL the tools the recipe names in ONE ToolSearch (`select:a,b,c`).
- Calls that don't depend on each other go in the SAME step (in parallel): a script + the reference it needs,
  `pm_job_brief` + `new_part`, several reads.
- Several edits = ONE `build_steps`, not one call per body.
- ONE picture (`capture_view` / `capture_drawing`) when a round of work is done, not after each call.
- Skill lessons: once, at the END of the job (never edit a skill in the middle of one).

## PDFs and pictures: read each page ONCE (user 12/18/26)
Every page picture stays in the chat and is re-read with EVERY later message (long chats cost most).
- **`read_pdf` (solid-edge server) = the ONE call for a PDF** (12/22/26): typed comments word for word, text and a sharp
  picture per page; `region=` zooms, `pages=` picks. Comments override the print under them: go through ALL of them by
  id. Marks without text (arrows, clouds, handwriting) = look at the picture. Tool missing (server 1.0.4 or older) = the
  ways below.
- **PDF attached in the panel** = already in the chat (inline): read it from there, plus ONE `read_pdf(<the saved copy's
  path>, pictures=false)` for the comments (they are easy to overlook in the pages). Do NOT render the same pages
  again with `pdf_page_images` / `render_pages.py`; render only a page that is unreadable inline (no inline copy:
  the panel said "path only"), or zoom into one area.
- **Zoom = crop, not a bigger page:** pictures over ~1568 px are shrunk before Claude sees them, so size 2000+
  adds nothing. For a small dimension, the title block or one view: `pdf_page_images(..., crop="x0,y0,x1,y1")`
  (fractions of the page from the top-left, e.g. "0.6,0.7,1,1" = bottom-right) or `render_pages.py ... crop`.
- Render only the pages the task needs (`pages="2"`), never the same page twice at another size.
- Job named, not attached (DR number, model number) = the `kh-vibe` skill finds the file; never Glob / search the
  disk or the panel's attachments folder for it.

## Version control
This folder is part of the SE MCP repo (PUBLIC on GitHub, auto-push) since 2026-12-11 (user: the skills are not
confidential anymore). Drawings, PDFs, images and CAD files never go in (skills/.gitignore).

## Solid Edge 3D modeling
Modeling sessions are run ENTIRELY by the design skills: `casegoods` (active), `seating` (active again 12/3/26,
still learning) + `/measure`. Their process, standards and rules live in the skill files, not here.
A modeling session reads only its skill + the drawing.
- **Default part template = KH_Part** (user rule 12/1/26): every `new_part` uses KH_Part unless the user names
  another; never ask which template. In the user's open UNSAVED part, build there (no new_part).
- **Default drawing template = KH_Draft** (user rule 12/8/26): every `new_drawing` uses KH_Draft
  (`Hospitality\KH_Draft.dft`; online the Teamcenter-stored KH_Draft from list_templates) unless the user names
  another; never ask. Then `add_drawing_views` (top / front / right + shaded dimetric, fit to page, no hidden
  edges), then `add_drawing_dimensions` with the company DIMENSION STANDARD (user rule 12/8/26): style
  `KH_Design`, text_scale 1.5, round_off "1/64" (Smart Dimension: driving - Solid Edge keeps dimensions on model
  views driven, nothing to set), THEN the standard layout from the drawings skill ("Standard view dimensions":
  height on the LEFT, levelers INCLUDED when the unit has them (user 12/17/26), round top = Ø on the top view). Any other drawing work (views, sections, details, dimensions, notes, sheets,
  tables, title block) = the `drawings` skill.
- **Origin + symmetry, EVERY design (user rule 12/6/26):** the FIRST body is centered on the origin (X = 0 across
  its width, Y = 0 / Z = 0 on default planes), so the piece is symmetric about the default planes and later
  adjustments stay symmetric. Build every left/right pair ONCE and mirror it about X = 0; front = -Y. The skill
  says which body is first and where Y = 0 / Z = 0 sit (casegoods: the Top, underside on Z = 0, Y = 0 at the
  case back). No skill rule may move the first body off the origin. Prompts for other chats state the rule.
- Company standards learned while modeling: casegoods keeps them under "For the knowledge base" at the end of its
  SKILL.md; the user copies them to the shop-drawing knowledge base (Design Engineer) when wanted.

---
name: kh-vibe
effort: low
description: Find a job's files and specs in the user's KH Vibe app (kh-vibe MCP tools) - task folders DR-xxxxx, "<task> - <file name>" lines copied from the app, RegIDs, model numbers (e.g. 5147A07DXX), job notes and status. Use it whenever the user names a task, a DR number, a job file or a model number instead of attaching the file ("model the DR-17683 - 5147A07DXX.pdf", "review DR-17175", "notes for 5176A23"), and when they ask to add a note, set a status or update the Model Log at the end of a job - even if they never say "KH Vibe". Never search the disk for job files: the app knows where they are.
---

# KH Vibe: job files in 1 call

The app knows every job folder. A named job = ask the app, never Glob / Bash / dir the disk or the panel's
attachments folder (user 2026-12-16: a chat searched the disk for minutes before trying the app). The file isn't
in the task = say so and ask for it; still no disk search.

If the `mcp__kh-vibe__*` tools are missing (another PC), say so in one line and ask for the file path.

## Recipe: the user names a job

| The user wrote | Call (load the tools with ONE ToolSearch first, see below) |
|---|---|
| `DR-17683 - 5147A07DXX.pdf` (app's "Copy Task - Name": task, then a file in it) | `pm_job_brief(task="DR-17683 - 5147A07DXX.pdf")` -> `file` (full path), `note`, `model` (Model Log size) in ONE call |
| `DR-17683` only | `pm_job_brief(task="DR-17683")` -> newest PDF; with `pick_note` (several models in the task) say which file you took, or ask when the request names none |
| a project name, RegID or other text | `pm_find_tasks(query=...)` -> `pm_job_brief` on the match |
| a model number only (`5147A07DXX`) | `ml_find_models(query=...)` -> size L x D x H (inches) + tags; `ml_get_model` for accessories, only if needed |

- `pm_job_brief` replaces `pm_get_task` + `ml_find_models`; use those two only if it is missing (older app) or
  for a second look (`pm_get_task` lists sub-folders, `ml_get_model` the accessories).
- **One ToolSearch** for everything the task needs, e.g. for a build from a job drawing:
  `select:mcp__kh-vibe__pm_job_brief,mcp__solid-edge__get_session_info,mcp__solid-edge__new_part,mcp__solid-edge__add_panels,mcp__solid-edge__build_steps,mcp__solid-edge__check_design,mcp__solid-edge__capture_view`
- `model: null` = the model isn't in the Model Log: work from the drawing, don't search for it.
- The task's note may hold the user's instructions (finishes, changes): read it in the `pm_job_brief` result, no
  extra call.

## Then hand over to the task's skill
- **Model it** (casegoods / seating): in the same turn as the lookup, if no unsaved part is open, call
  `new_part` (template `Hospitality\KH_Part.par`) so the user sees the blank part at once; then read the PDF with the casegoods
  reader (`scripts/drawing_read.py`) + `read_pdf(<path>)` in the same step, NOT `pdf_page_images`. Model Log size = check against the title block; the drawing wins, note a mismatch.
- **Review / notes / QC** (docs-review, shop-drawing, drawing-check): `read_pdf(source=<path>)` = comments, text and
  the page pictures in one call. No `read_pdf` (older server): `pdf_page_images(source_path=<path>)` -> Read the pages. Default size is enough (bigger is shrunk anyway); for a
  detail use `crop` on that page, never a re-render of the whole page (rules: `.claude\rules\design.md` "PDFs and pictures").
- **Drawing work** (.dft named in the task): open it with the drawings skill's steps.

## End of a job (only when the user asks, or proposes it and they say yes)
- `pm_append_note`: one short dated line (what was done, what is left). `pm_set_note` only to rewrite on request.
- `pm_set_status` when the user says the state changed ("on hold" = None, "active" = In progress).
- Model Log: `ml_set_model` / `ml_set_accessory` / `ml_add_tag` / `ml_add_image` when the built model's specs
  differ or the user asks.

## The app's rules (keep them)
- One item per call, named exactly as the lookup returned it.
- Deletes are soft and need the confirm string `DELETE <name>`, only when the user asks; `dry_run` first on move /
  rename / delete, say what will change.
- `pdf_` tools only make new files; never save into the skills folder. Job data (PDFs, notes, model numbers)
  never goes into this repo.

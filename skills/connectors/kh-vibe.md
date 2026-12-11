# Connector: kh-vibe (the user's KH DE Helper app)

Optional: not in this workspace's `.mcp.json`; available only where the user has it connected. Its tools are
`mcp__kh-vibe__*`. The design skills don't need it to model.

## What it is for here
- **Finding a job's files:** `pm_find_tasks` / `pm_get_task` (projects > tasks named DR-xxxxx, with their files:
  drawings, PDFs, STEP). Use it when the user names a task or RegID instead of giving a file path.
- **PDF pages as pictures:** `pdf_page_images` when a drawing has no text layer. For casegoods drawings the skill's
  own `drawing_read.py` comes first (it reads text, views and chains); kh-vibe is the fallback.
- **Model Log:** `ml_find_models` / `ml_get_model` to look up a model's specs (sizes, accessories) before modeling.

## Rules
- READ ONLY from a design session (find, get, page images). Any change to projects, tasks, notes, status or the
  Model Log only when the user asks, one item per call, named exactly; deletes need the confirm string.
- `pdf_` tools only make NEW files next to the source; never inside the skills folder.

# Connector: kh-vibe (the user's job-tracking app)

Optional: not in this workspace's `.mcp.json`; available only on a PC where the user has it connected (its tools
are `mcp__kh-vibe__*`). The design skills never need it to model. If the tools are missing, carry on without it
and ask for file paths instead.

Permission: where it is connected, the user allows all its tools without asking (local settings). The user's
request is the permission - don't ask "shall I?" before a call they asked for.

## What it knows
- **Project Manager:** projects > tasks (job folders) with status, RegID, quantity, notes and files (drawings,
  redlines, specs, PDFs, STEP). Names are `Project\Task` (+ `\sub folder\file`).
- **Model Log:** model specs (size, unit type, tags, accessories, up to 3 images).
- **PDF tools:** page pictures, split, extract pages.

## Start of a job: find the files
- The user names a task, a RegID, a model number, or pastes a line like `<task> - <item name>` (the app's
  "Copy Task - Name": task folder name, then the folder or file inside it). Look it up with `pm_find_tasks`,
  then `pm_get_task` for its files; use the file paths it returns. Don't ask for a path when the task is named.
- Model number given: `ml_find_models` / `ml_get_model` for sizes and accessories before modeling;
  `ml_get_image` to look at its pictures.
- Drawing PDFs: the skill's own reader comes first (casegoods `drawing_read.py`: text, views, chains);
  `pdf_page_images` + Read when a page has no text layer.
- `pm_open_task` / `ml_open_model` show the item in the app (view only) - handy when the user wants to look too.

## End of a job: write back (when the user asks, or proposes it and they say yes)
- `pm_append_note`: a short dated line of what was done (which part / drawing, what changed, what is left).
  Never `pm_set_note` replace unless asked to rewrite the note.
- `pm_set_status` when the user says the job's state changed.
- New files (exports, split PDFs): make them next to the job's files, then `pm_add_file` only if they were made
  elsewhere.
- Model Log: `ml_set_model` / `ml_set_accessory` / `ml_add_tag` / `ml_add_image` when the built model's specs
  differ from the log or the user asks.

## Rules (the app's own safety; keep them)
- One item per call, named exactly as the lookup returned it. Never a change across several models / tasks in
  one call.
- Deletes are soft (app trash, undo with `pm_restore` / `ml_restore`) and need the confirm string
  (`DELETE <name>`); only when the user asks for that delete. Use `dry_run` first on move / rename / delete and
  say what will change.
- `pdf_` tools only make NEW files (never overwrite, never change the source); never save into the skills folder.
- Job data (PDFs, notes, model numbers) never goes into this repo.
- The app keeps its own safety copies and logs; after a change it refreshes itself (or call `app_refresh`).

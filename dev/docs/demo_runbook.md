# Demo runbook: Solid Edge MCP server (chat panel)

About 20 minutes plus questions. This sheet is for the presenter; nothing here is shown to the audience.

## The message in one line
"I describe the furniture piece in plain words or hand Claude the drawing. Claude builds the multi-body Solid Edge
part in front of us, checks it, and resizes or edits it on request. It never saves or touches Teamcenter on its own."

## Setup (once per laptop; slide 5 shows the same steps)
1. Install the server: Python 3.11, then `pip install -e .` in the server folder (its own `.venv`).
2. Register it with Claude: `.mcp.json` in the design workspace folder:
   `{"mcpServers": {"solid-edge": {"type": "stdio", "command": "<server>\\.venv\\Scripts\\python.exe",
   "args": ["-m", "solid_edge_mcp"]}}}`. Approve it once in Claude Code; `/mcp` shows it connected.
   Claude desktop app: the same entry in `%APPDATA%\Claude\claude_desktop_config.json`, then quit and restart it.
3. Add the chat panel: close Solid Edge, run `addin\register.ps1` (per user, no admin), start Solid Edge.
4. Sign in with the Claude login in the panel; ask "What Solid Edge session is open?" (lists the documents and
   says online / offline = connected).

## Before the demo (day before + 15 min before)
- [ ] Dry run the whole script once, start to finish, on the demo laptop.
- [ ] Solid Edge open, **Teamcenter ON** (the real working mode), logged in. Nothing else open but what the demo needs.
- [ ] Close all old test parts (Part1, Part2, ...) without saving.
- [ ] Open a **NEW** chat in the Solid Edge chat panel (a new chat loads server 0.11.0 with `stretch` and `union`).
      Ask it "what Solid Edge session is open?" once, so the first answer during the demo is not the slow start.
- [ ] Check the panel's Skills list: the skills you want are ticked (unticked ones aren't used).
- [ ] Have ready: the drawing PDF / screenshot of a SIMPLE piece (a 7-body test piece built in 1.5 min on
      2026-12-01), and one saved part that is NOT checked out, to show the refusal (optional).
- [ ] Backup: screen-record the dry run. If the live run stalls, play the recording and keep talking.
- [ ] Turn off notifications / Teams pop-ups. Increase the panel font if the room screen is small.

## Script

### 1. Why (2 min)
- Modeling routine casegoods is repetitive: panels, offsets, reveals, resizing for a new size.
- This is a local connector between Claude and our own Solid Edge: Claude uses 76 tools that click the same
  commands we use (Add Body, Steering Wheel, Replace Face, holes, mirror, pattern...).

### 2. Read the model (2 min) - safe opener, read only
Open an existing part. Type:
> "What's in this part? List the bodies with their sizes in inches."

Point out: it reads the real model; read tools never change anything.

### 3. Build from a drawing (5 min) - the main moment
New part (company part template), attach the drawing image. Type:
> "Build this table from the drawing." (or the piece's spec in words: overall W x D x H, top thickness, legs, apron)

While it builds: the bodies appear live, named like our BOM. At the end it runs `check_design` (overall size,
overlaps, gaps) and takes a screenshot. Mention typical results from many test cases: a simple 7-body piece in 1.5 minutes start to finish;
a larger piece of about 20 bodies in 3.4 minutes. Never name the test pieces (company policy).

### 4. Change it like a designer (4 min)
Pick two or three:
> "Make the whole piece 64 inches wide." (`stretch`: end pieces slide, panels get longer, one call, about 2 s)
> "Move the shelf down 2 inches." / "Make the top overhang 1 inch on the front." (`move_faces`)
> "Extend the back panel up to the underside of the top." (`replace_face`)
> "Check it for overlaps." (`check_design`)

### 5. Safety (3 min) - the part management will ask about
- Never saves, checks in, checks out or revises. Saving into Teamcenter stays with us.
- Works on new unsaved parts; a saved / Teamcenter part (checked out) only when I ask it to change that part: my
  request is the permission, no extra question or card. Read-only (not checked out) parts are always refused.
- Every change is logged (tool, values, part, time) in a local action log.
- Never starts Solid Edge and has no "run any code" tool; it only has its own fixed tools.
- Optional: ask it to change a saved part that is NOT checked out -> show the refusal.

### 6. Honest status (2 min)
- Under construction, used by me only. Not ready for others yet: no installer, tied to my laptop.
- Tested: today's full test run passed (online 96/96, offline 300/302; the 2 are an obsolete zoom check).
- Not covered on purpose: drawings / dimensions, assemblies, the Teamcenter library (I bring standard parts in with
  Part Copy, Claude places them), seating / upholstery (parked: too complex for now).

### 7. Questions (rest)

## Likely questions - short answers
- **Where does our data go?** The chat (my words, images and the tool results such as body names and sizes) goes to
  Claude through my Claude login; the model files stay on this laptop and in Teamcenter. *Check the company's AI
  policy / approved Claude plan before the demo, and say which one applies.*
- **Can it break a released part?** It can't save, so nothing reaches Teamcenter unless I save it myself.
  It changes a saved part only when I ask it to; parts that aren't checked out are always refused.
- **How hard is it to set up?** Four manual steps (see Setup above); an installer is part of the packaging work.
- **Does it work for everyone?** Not yet; it needs packaging and a Claude account per user. That's the next decision.
- **Does it replace designers?** No: it's a fast assistant for the repetitive modeling; I decide, check and save.
- **What does it cost?** A Claude subscription per user; the server itself is our own code.
- **Is it accurate?** It builds to exact numbers and reports the measured sizes; check_design flags overlaps.
- **Why not a macro / iLogic-style script?** Scripts do one fixed piece; this takes any drawing or a sentence.

## If something goes wrong live
- Slow answer: keep talking about what it's doing (it's reading the drawing / planning the bodies).
- Wrong result: say "this is why I check and save myself", then ask it to fix it in words (shows the edit loop).
- Tool error / Solid Edge busy: wait for it to finish; don't click in Solid Edge while it works.
- Hard stall: switch to the recording.

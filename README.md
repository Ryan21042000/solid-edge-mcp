# Claude in Solid Edge: MCP server + chat panel

> **Installing it on a designer's PC?** Use the installer of the
> [latest release](https://github.com/Ryan21042000/solid-edge-mcp/releases/latest), not a copy of this repository:
> - **With Claude Code** (the link to this page is enough): ["Steps for Claude" in INSTALL.md](INSTALL.md#steps-for-claude)
>   ([plain text](https://raw.githubusercontent.com/Ryan21042000/solid-edge-mcp/main/INSTALL.md)). They already say which
>   version, folder and options to take, so there is nothing to ask about those.
> - **By hand:** [Run the installer](INSTALL.md#1-run-the-installer).
>
> Cloning the repository and `Install.cmd` are for the developers of this project.

Lets Claude (Anthropic's AI assistant) read, build and edit parts in a **running Siemens Solid Edge 2025 or 2026** session.
A designer describes a piece in words or attaches a drawing; Claude builds the multi-body synchronous part live,
checks it (overall size, overlaps between bodies), and edits it on request (Steering Wheel moves, Replace Face,
stretch, mirror, pattern, union ...). It never saves and never writes to Teamcenter.

Two parts:

- **`solid-edge-mcp/`**: the MCP server (Python). 140 tools that drive Solid Edge through its COM automation API.
  Works with any MCP client: Claude Code, the Claude desktop app, or the chat panel below.
- **`addin/`**: an optional Solid Edge add-in (C#, .NET Framework 4.8) that docks a chat panel inside Solid Edge.
  The panel runs Claude Code in the background with the designer's own Claude login.

> **Status: 1.1.0 (2026-12-26; 1.0.0 = the first official release, 2026-12-13).** Server 1.1.0 (140 tools), chat panel
> 0.17.2, used day to day by one designer since November 2026. **New: exact copies of 3D files, and seating (still under
> development).** Installer `.exe` on the GitHub releases page (Latest); not reviewed by IT yet. See
> [Status and known limits](#status-and-known-limits).

## Two ways to use it

| | **Claude Code** (VS Code, the CLI, the desktop app's **Code** tab, or the chat panel inside Solid Edge) | **Claude desktop app**, normal chat |
|---|---|---|
| Claude account | Paid plan (Pro, Max, Team, Enterprise) or an Anthropic Console account (API billing) | Any, **free accounts too** (free usage limits run out fast on long modeling work) |
| Where you chat | Docked in Solid Edge (chat panel) or in VS Code | The desktop app's own window, beside Solid Edge |
| The design skills and rules (`.claude\`, your `CLAUDE.md`) | Used | Not read from the workspace |
| Attach PDFs / images, current-document context, Report a problem | In the chat panel | PDFs and images in the app; no Solid Edge context or report button |
| Set up by the installer | Workspace `.mcp.json` (+ the chat panel option) | Option **"Use with the Claude desktop app"** |

Both use the same server, tools and safety rules, and can be set up on the same PC.

---

## Contents of this repo

| Path | What it is |
|---|---|
| `INSTALL.md` | **Step-by-step install guide for a new PC** (prerequisites, checks, updating, uninstalling, troubleshooting) |
| `Install.cmd` | Install from a copy of this repo, for developers. Designers use the `.exe` |
| `installer/` | `setup.ps1` (each user's setup: what `Install.cmd`, the `.exe` and the Start menu entry run), `workspace_setup.py` (skills and rules into the workspace), `setup_check.py` (the scan), `SolidEdgeMCP.iss` + `build_exe.ps1` (build the `.exe`) |
| `solid-edge-mcp/` | The server: `src/solid_edge_mcp/`, unit + live tests, its own [README](solid-edge-mcp/README.md) (tool reference) and [CHANGELOG](solid-edge-mcp/CHANGELOG.md) |
| `addin/` | The chat panel add-in: `SeChatAddIn/` (C# + `ui/chat.html`), `register.ps1` / `unregister.ps1` |
| `skills/` | **The design skills** (a design workspace of their own: `CLAUDE.md`, `.claude\skills`, connector notes; see [Rules and skills](#rules-and-skills-teaching-it)) |
| `dev/` | Development material, not needed to run anything: docs and scripts (details below) |
| `CLAUDE.md`, `dev/CLAUDE.md` | Working notes and rules for Claude Code when developing in this repo (written for the original laptop; adjust paths) |

## Requirements

| Needed for | What |
|---|---|
| Everything | Windows 10 / 11, **Solid Edge 2025 or 2026** (found automatically; tested on 2026 build 226.00.07.004, 2025 not yet) |
| The server | Nothing with the `.exe`: it brings its own Python and packages. From a copy of this repo: **Python 3.11+** and the packages (`mcp`, `pywin32`, `numpy`, `pillow`, `pypdfium2`), all installed by `Install.cmd` |
| Using it | A **Claude account** per user, and one client: **Claude Code** (CLI, VS Code extension or the chat panel; paid plan or API account) or the **Claude desktop app** (any account) |
| The chat panel | .NET Framework 4.8 and the WebView2 runtime (both part of Windows 11), Claude Code installed (CLI or VS Code extension); it has its own sign-in. From a copy of this repo also a **.NET SDK** (any current one, to build it) |

The `.exe` asks for an administrator (it installs into Program Files); each user's own part needs none. Step-by-step: [INSTALL.md](INSTALL.md).

## Quick start

Full step-by-step guide with a check after each step: **[INSTALL.md](INSTALL.md)**.

**On a user's PC:** run `SolidEdgeMCP-Setup-<version>.exe` ([latest release](https://github.com/Ryan21042000/solid-edge-mcp/releases/latest)).
It asks for an administrator, brings its own Python, the design skills and the chat panel, downloads nothing, and ends
with a report of anything the PC still needs. **Or let Claude do it:** paste this into Claude Code (the link to this page
alone works too):

```text
Install Claude for Solid Edge for me. Follow the section "Steps for Claude" in
https://raw.githubusercontent.com/Ryan21042000/solid-edge-mcp/main/INSTALL.md
```

**From a copy of this repo (developers):**

1. Get the project folder (`git clone <this repo> "C:\Tools\solid-edge-mcp"`, or download and unzip it).
2. **Double-click `Install.cmd`** in it. Pick your design workspace in the folder picker, answer whether to install
   the chat panel (close Solid Edge first if yes) and whether to use the Claude desktop app, and wait for
   **Setup finished**.

No questions (IT, scripted installs): `Install.cmd -Workspace "D:\Design Work" -AddIn -Desktop`. The `.exe`:
`/VERYSILENT /TASKS=chatpanel,desktop`, and `/WORKSPACE="D:\Design Work"` for another folder than the standard one.

`Install.cmd` does the following, and is safe to run again (that is also how you update):
1. Finds Python 3.11+; if missing, installs Python 3.11.9 for this user, silently (official python.org installer,
   signature checked).
2. Creates `solid-edge-mcp\.venv` and installs the server. Behind an SSL-inspecting proxy it bootstraps pip once
   with the Windows certificate store; it never disables SSL checks.
3. Runs the unit tests.
4. Writes or merges `.mcp.json` (the Claude Code registration) in the repo and in the workspace, puts the design skills and
   rules into the workspace, and scans the PC for everything needed.
5. If you chose the chat panel, builds it and registers it for the current user.
6. If you chose the desktop app, adds the `solid-edge` server to its settings
   (`%APPDATA%\Claude\claude_desktop_config.json`, and the Microsoft Store build's copy; other servers kept, a
   `.bak` written first). Uninstalling takes only that entry out again.

Then:
1. **Start Solid Edge.** The server attaches to the running session; it never starts Solid Edge.
2. **Claude Code:** open the workspace folder and approve the `solid-edge` server when asked (or run `/mcp`).
   Try: *"What Solid Edge session is open?"*
3. **Claude desktop app:** quit it from the tray icon and start it again (the installer option added the server).
   Ask *"What Solid Edge session is open?"* in a new chat. By hand instead: add this entry to
   `%APPDATA%\Claude\claude_desktop_config.json`:
   ```json
   { "mcpServers": { "solid-edge": {
       "command": "C:\\Tools\\solid-edge-mcp\\solid-edge-mcp\\.venv\\Scripts\\python.exe",
       "args": ["-s", "-m", "solid_edge_mcp"] } } }
   ```
4. **Chat panel:** start Solid Edge. The panel docks on the side (Add-In Manager lists it). Sign in once with
   the Claude login, then ask *"What Solid Edge session is open?"*

After changing server code, reconnect: `/mcp` in Claude Code, or a **new chat** in the panel.

## How it works

```
 Designer ──> Claude (chat panel / Claude Code / desktop app)
                 │  tool call over MCP (stdio)
                 v
          solid-edge-mcp  (Python, this PC)  ── safety rules, action log
                 │  COM automation API (like any add-in or macro)
                 v
          Solid Edge 2025 / 2026  (the session already open)
```

- **One COM thread** (`core/com_worker.py`): a single STA thread owns every COM object. Tools submit
  `fn(app)` jobs that return plain Python data; COM objects never leave that thread. Read jobs are retried while
  Solid Edge is busy; write jobs never are (an OLE message filter resends calls Solid Edge rejected as busy).
- **Attach only**: `GetActiveObject("SolidEdge.Application")`. It never launches Solid Edge, which could start a
  second instance and a Teamcenter login.
- **Units**: tool arguments and results are mm / degrees / kg (or inches where a tool takes `units`).
  `core/units.py` is the only place that converts to Solid Edge's meters and radians.
- **Synchronous, multi-body parts only.** The tools mirror the designer's own commands: Add Body, Steering Wheel,
  Replace Face, Mirror with Detach, Union.

Code map (`solid-edge-mcp/src/solid_edge_mcp/`):

| Folder | Contents |
|---|---|
| `server.py`, `app.py` | Entry point (`python -m solid_edge_mcp`); the MCP app, server instructions, `_run` (reads) / `_write` (writes: logged, change detection) |
| `tools/` | The MCP tools by area: `info`, `bodies`, `sketches`, `builders`, `holes`, `finishing`, `modify` (booleans, face edits, materials, features), `surfacing`, `subdivision`, `view`, `files`, `batch` |
| `se/` | Solid Edge operations (run on the COM thread): `part`, `design`, `steering`, `shapes`, `surfacing`, `subdivision`, `document`, `session`, ... |
| `core/` | `com_worker`, `safety` (what may be changed), `environment` (online / offline policy), `units`, `paths`, `message_filter`, `util` |

## Safety model

The server modifies only what it is allowed to, and refuses everything else with a clear message:

- **Never saves, checks in, checks out or revises** anything in Teamcenter, and never saves over an existing file.
- **What it may change:**
  - parts that have never been saved: ones it created, or a new part the user opened;
  - offline, files in the scratch folder;
  - online, a saved part that is **checked out**, and only for a change the user asked for (`allow_editing`, which
    lasts for one Solid Edge session).

  Read-only (not checked out) parts are always refused.
- **Two environments**, detected from the Solid Edge title bar and defined only in `core/environment.py`:
  - **ONLINE** (Teamcenter on): new parts stay unsaved in memory, and saving is the user's job.
  - **OFFLINE**: new parts are saved in the scratch folder, and save / close / export are allowed there.
- **Every write is logged**: tool, arguments, document and time go to `%LOCALAPPDATA%\SolidEdgeMCP\logs\actions.log`.
- **Fixed tools only**: there is no "run any code" tool.
- **Banned API calls.** Never used: Teamcenter / SEEC write APIs, `RunMacro`, `StartCommand`, `Application.Quit`,
  `Documents.Close()` (it closes every document), and `PartDocument.Recompute()`, which wipes synchronous
  geometry. See `dev/docs/gotchas.md`.
- **Data**: the chat and the tool results (body names, sizes, screenshots) go to Anthropic under the user's Claude
  account. Model files stay on the PC and in Teamcenter. Which Claude plan and data terms apply is a company
  policy decision, still open.

## Configuration

| Setting | Default | Change with |
|---|---|---|
| Scratch folder (offline part files, exports) | `C:\SE_MCP_Scratch` | env `SE_MCP_SCRATCH` |
| Data folder (logs, settings) | `%LOCALAPPDATA%\SolidEdgeMCP` | env `SE_MCP_DATA` |
| Saved hole presets | `<data>\hole_settings.json` | env `SE_MCP_HOLE_SETTINGS` |
| Panel's design workspace | `Documents\Solid Edge Claude` | `register.ps1 -Workspace <folder>` (saved in `<data>\panel_workspace.txt`), env `SE_CHAT_CWD` |

Files in the data folder:

| File | Contents |
|---|---|
| `logs\server.log` | Server log |
| `logs\actions.log` | Every write |
| `logs\calls.log` | Every call, with timing |
| `edit_grant.json` | The current session's saved-part permission |
| `chat_settings.txt`, `chats.txt` | Panel settings and chat list |
| `panel_settings.json` | Permission rules for the panel's Claude |
| `attachments\` | PDFs attached in the panel (kept 14 days) |

The add-in's own log is `C:\SE_AddIn\addin.log`.

## The chat panel add-in

- **Install:** tick it in the `.exe`, or Start menu > Set up Claude for Solid Edge. From a copy of this repo: `Install.cmd` (answer y
  to the panel question), or `addin\register.ps1 -Workspace <folder>` after a `dotnet build -c Release`.
  It copies the DLL to `C:\SE_AddIn` (the path must have no spaces) and registers it per user (HKCU).
  **Solid Edge must be closed**, because the DLL is locked while Solid Edge runs. Remove it with
  `addin\unregister.ps1`.
- **How it works:** it finds `claude.exe` (standalone Claude Code, or the VS Code extension's copy) and runs it
  headless with stream-json in the design workspace. That workspace's `.mcp.json` starts this server, and its
  `CLAUDE.md` and `.claude\skills` hold the user's rules and skills.
- **Sign-in:** the panel has its OWN Claude sign-in (add-in 0.11.0): it runs `claude.exe` with `CLAUDE_CONFIG_DIR`
  = `%LOCALAPPDATA%\SolidEdgeMCP\claude`, so signing in or out in the panel never touches VS Code's / the CLI's
  Claude. On first use it copies the user-scope MCP servers and the workspace's chat history from `~\.claude`
  (never the sign-in).
- **Permissions:** the panel's Claude runs the solid-edge tools, file reads and searches, and the skills with their own
  scripts (`CommandPolicy.cs`). Every other command and every code file is refused; other file edits in the workspace
  are accepted (`acceptEdits`). Anything else shows an Allow / Deny card.
- **Features:**
  - sign-in page;
  - streaming replies with a line per tool call;
  - model and effort choice;
  - saved chats;
  - images (attach, paste or drop);
  - PDFs (attach, paste or drop, up to 3 per message): small ones (up to 5 MB / 30 pages) go into the message,
    bigger ones are saved under `<data>\attachments` and Claude reads the pages it needs from there with the server's
    `read_pdf`;
  - light and dark theme;
  - a Skills list: import from a folder or `.zip`, and tick each skill on or off (off = moved to
    `.claude\skills-off`);
  - **workspace folder** (add-in 0.12.0): Account menu > Workspace shows the folder Claude works in, with
    **Change folder…** (saved in `<data>\panel_workspace.txt`; the new folder gets the solid-edge entry in its
    `.mcp.json` if it has none, and a new chat starts) and **Open in Explorer**. The Chats list shows the chats of
    the current workspace (a chat can only be resumed in the folder it ran in).
  - **floating window on the main screen** (add-in 0.14.0): with no file open (start screen, Teamcenter home
    page) a macro button shows / hides a chat window over Solid Edge. When a file opens it hides and the chat goes
    on in the docked panel; when the last file closes it comes back. With a file open, the button brings the
    docked panel to the front. The installer puts the button on the start screen's Quick Access Toolbar of the
    active theme (`addin\qat_button.ps1`, Solid Edge closed; uninstall removes it). If the theme's start-screen
    toolbar was never customized it leaves it alone; then add it once by hand: Quick Access Toolbar > Customize >
    commands from **Macros** > `C:\SE_AddIn\SeChatToggle.exe` > Add. The window remembers its place
    (`<data>\panel_window.txt`).

## Rules and skills (teaching it)

The server is **deliberately generic**: tools and how to use them, with no trade rules, standards or company
specifics. A unit test guards this: `test_instructions_and_tool_descriptions_are_generic`. Domain knowledge belongs
in each user's **design workspace**:

| | What | Where |
|---|---|---|
| **Rule** | A short "always / never" line; read at the start of every chat | The workspace's `CLAUDE.md` |
| **Skill** | A recipe for one kind of job (process, standards, small scripts); loaded when the job matches or by `/name` | `.claude\skills\<name>\SKILL.md` (+ files) |
| **Server safety** | In the code, always on | `core/safety.py`, `core/environment.py` |

The designer's own skills are in [`skills/`](skills/), a complete design workspace (open that folder in Claude
Code for design work). The installer puts them, with the shared rules (`.claude\rules\design.md`), into each user's
workspace:

| Skill | What it does |
|---|---|
| `casegoods` | Models case goods (dressers, nightstands, vanities, closets, panels) from drawings |
| `edit-part` | Changes existing parts: resize, move faces, extend / trim, delete or combine bodies, place standard parts |
| `drawings` | Makes and edits Solid Edge drawings: views, sections, details, dimensions, notes, title block |
| `drawing-check` | Checks a finished drawing against the redline, the spec and the company checklist; reports in the chat |
| `docs-review` | Reads a spec or a redlined drawing and lists what to change, one item at a time |
| `shop-drawing` | Writes copy-ready drawing notes and power strip notes from the standard note library |
| `seating` (in `skills-off`) | An older seating recipe, switched off. The server's seating tools are new in 1.1.0 and **still under development**; a new skill for them follows |

Their standards are this company's: adapt them to yours. How to organize a design workspace (layout, one skill per
job, writing SKILL.md): [WORKSPACE_GUIDE.md](WORKSPACE_GUIDE.md).

## Development

- **Unit tests** (no Solid Edge): `cd solid-edge-mcp; .venv\Scripts\python.exe -m pytest`. 1,253 tests; run them after
  every change.
- **Building the installer:** `powershell -ExecutionPolicy Bypass -File installer\build_exe.ps1` (needs Inno Setup
  6 or 7, the .NET SDK and the project venv). It runs the unit tests, then builds the private Python in
  `build\bundle\python`: the python.org 3.11.9 embeddable zip (downloaded once into `installer\`, `python.exe` /
  `python311.dll` signatures checked), its `python311._pth` set to load `Lib\site-packages`, and the server + `mcp`
  + `pywin32` installed there by the venv's pip (`--target`, same 3.11 ABI). It then self-checks the server with
  that Python alone, builds the chat panel and writes `dist\SolidEdgeMCP-Setup-<version>.exe` (about 40 MB;
  `build\` and `dist\` are not in git). The version comes from `solid-edge-mcp\pyproject.toml`. The installed
  server runs as `python.exe -s -m solid_edge_mcp` (`-s`: ignore the user's own per-user Python packages).
- **Live tests** (Solid Edge running): `.venv\Scripts\python.exe tests\live\live_<area>.py`. Each one creates its
  own new part.
  - Online, that part stays unsaved: close it without saving afterwards. Offline, it goes to the scratch folder
    and is closed at the end.
  - They use the company part template: if yours differs, change the `.par` path in the test.
  - Last full run (7 Dec 2026, 0.11.0): 109/109 online and 313/315 offline. The 2 failures are an obsolete
    auto-zoom check.
- **Adding a tool:**
  1. Write the Solid Edge code in `se/<module>.py`. It runs on the COM thread and returns plain data.
  2. Prove any new API on a scratch part first with a small spike script (kept out of the repo).
  3. Expose it in `tools/<area>.py` with `@mcp.tool(annotations=WRITE)`, wrapped in
     `_write(lambda app: ...(_scratch_doc(app, document), ...))`. A new kind of write action goes into
     `core/environment.py` POLICY.
  4. Update the tool count in `tests/unit/test_server.py`, add `tests/live/live_<tool>.py`, the README tool table,
     the CHANGELOG, a `dev/docs/gotchas.md` entry for API findings, and regenerate the tool guide
     (`dev/scripts/tool_guide.py`).
- **Docs worth reading first:**

  | File | Contents |
  |---|---|
  | [`dev/docs/gotchas.md`](dev/docs/gotchas.md) | **The Solid Edge API findings** (G1-G63): what works, what crashes, exact call signatures. The most valuable file here |
  | [`dev/docs/object_model.md`](dev/docs/object_model.md) | The Solid Edge object model as used here |
  | [`dev/docs/SE MCP Tool Guide.xlsx`](dev/docs/) | Every tool in plain language, with examples |
  | [`dev/docs/history.md`](dev/docs/history.md) | Decisions and their reasons, phase by phase |
  | [`dev/docs/optimization_plan.md`](dev/docs/optimization_plan.md) | Measured build times and what made them fast |
  | [`dev/docs/specs/`](dev/docs/specs/), [`dev/docs/plans/`](dev/docs/plans/) | Design specs and build plans of the newer tool rounds |
  | `dev/scripts/` | Helpers: runtime statistics, tool guide, chat measurement, scratch clean-up |

## Status and known limits

- **Stable and used on real work:** building casegoods-style multi-body parts, in-place edits, mirror / pattern,
  design checks, reading any open part, and drawings (views, sections, details, dimensions, tables).
- **New in 1.0.0, tested on scratch parts only:** subtract / intersect / split, face edits (offset, resize hole and
  rounds, delete faces, draft, thicken), Face Relate as one-shot moves, materials and colors, measure, coordinate
  systems, attributes, polygons / ellipses, slot / groove / variable round, revolved and copied surfaces.
- **New in 1.1.0, tested on scratch parts with Teamcenter off, not yet with it on:** 3D files opened and modeled again with
  native features (`open_3d_file`, `read_shape`, `recreate_shape`, `compare_shapes`), meshes made into real geometry,
  outlines cut through any body (`section_outlines`), sizes measured in a PDF drawing (`measure_drawing`).
- **Still under development: seating.** The tools for crowned cushions, pads, bent and tapered legs and shells
  (`soft_block`, `dome_face`, `pad_face`, `add_bar`, `section_body`) work, and 14 practice seats were built with them.
  Check every size against the drawing. Channels, tufting, welts and seams are not covered.
- **Experimental:** subdivision (`subd_...`) and free-form surfacing.
- **Not covered:**
  - assemblies (read only);
  - saving and Teamcenter operations;
  - ordered / hybrid parts;
  - threads;
  - rib and offset surface (Solid Edge's API fails on them).
- **Known limits:**
  - Deleting loft and subdivision bodies is unreliable.
  - A Solid Edge session that has been open for a long time can break lofts: restart Solid Edge.
  - Reading a drawing is the slow part of a build.
- **Not done yet for wider use:**
  - a review of the company AI / data policy;
  - per-user Claude accounts;
  - an IT security review.

## Troubleshooting

| Symptom | Fix |
|---|---|
| pip SSL / certificate errors | Run `Install.cmd`; it bootstraps pip with the Windows certificates. Never use `--trusted-host` |
| `solid-edge` server not connected | Approve it in Claude Code (`/mcp`); check the `.mcp.json` path; see `<data>\logs\server.log` |
| "Solid Edge is not running" | Start Solid Edge first; the server only attaches |
| "Refused by safety rule ..." | Working as designed: the message says which document or environment allows the action |
| New or changed tools not visible | Reconnect (`/mcp`) or start a new panel chat |
| Panel missing in Solid Edge | Close Solid Edge, run `addin\register.ps1` again, and check the Add-In Manager and `C:\SE_AddIn\addin.log` |

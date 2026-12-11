# Installing the Solid Edge MCP server on a new PC

This guide takes a Windows PC from nothing to a working setup: Claude reading and building parts in the running
Solid Edge 2025 or 2026 session. It covers the server (required), connecting Claude to it, and the optional chat panel
inside Solid Edge. Each step ends with a **Check** so you know it worked before going on.

- **Time:** about 20 minutes, plus downloads.
- **Admin rights:** not needed. Everything installs for the current Windows user, Python included.
- **The short version:** run **`SolidEdgeMCP-Setup-<version>.exe`** (next section). Working from a copy of the
  project instead? Double-click `Install.cmd` in it (steps 1 to 3). The rest of this guide explains each part and
  what to do when something stops.

---

## The installer: SolidEdgeMCP-Setup.exe

One file, about 21 MB. It contains the server with its **own private Python** (nothing to install separately,
nothing downloaded, works offline) and the prebuilt chat panel. The PC needs no Python, no .NET SDK, no internet
access and no copy of the project. You still need Solid Edge, a Claude account and Claude Code (step 0, items 2,
6 and 7).

1. Double-click `SolidEdgeMCP-Setup-<version>.exe`. The file isn't signed with a company certificate yet, so
   Windows may show *Windows protected your PC*: click **More info > Run anyway**.
2. **Install folder:** keep the default, `%LOCALAPPDATA%\Programs\Solid Edge MCP`.
3. **Design workspace:** the folder you work in with Claude (step 2 explains it). Click **Browse** to pick it,
   or keep the default, `Documents\Solid Edge Claude`.
4. **Options:** **Chat panel** = Claude inside Solid Edge (Claude Code, paid plan; close Solid Edge first, setup
   checks). **Use with the Claude desktop app** = adds the server to the desktop app (any account, free ones too).
5. **Install.** It copies the files, checks that the server starts and registers it in the workspace: about 15
   seconds. The last page says what to do next.

**Check:** **Settings > Apps** lists *Solid Edge MCP*, and the workspace has a `.mcp.json` file. Then go on with
step 4 (connect Claude) and step 5 (first test).

- **Updating:** run the new version's `.exe`. It remembers the workspace.
- **Another workspace later:** in the chat panel, Account menu > Workspace > **Change folder…**. The
  panel sets the new folder up for the Solid Edge tools and starts a new chat there.
- **Uninstalling:** **Settings > Apps > Solid Edge MCP > Uninstall** (close Solid Edge first). It removes the
  program folder (its private Python included) and, if it installed it, the chat panel. It keeps your workspace
  (delete its `.mcp.json` by hand) and `%LOCALAPPDATA%\SolidEdgeMCP` (logs, settings).
- **The private Python** is in `%LOCALAPPDATA%\Programs\Solid Edge MCP\python`. It is the official python.org
  3.11.9 build for embedding in apps. It doesn't appear in Settings > Apps, isn't on the PATH, and ignores any
  other Python on the PC (and that Python's packages).
- **Silent / IT install:** `SolidEdgeMCP-Setup-<version>.exe /VERYSILENT /WORKSPACE="D:\Design Work"`, plus
  `/TASKS="chatpanel"` for the chat panel.
- **If setup stops**, a message gives the reason and the full log is
  `%LOCALAPPDATA%\Programs\Solid Edge MCP\install.log`. Fix it and run the `.exe` again. The reasons are the same
  as in [Troubleshooting](#troubleshooting).

---

## What gets installed where

| What | Where | Made by |
|---|---|---|
| **With the `.exe`:** the server and its private Python | `%LOCALAPPDATA%\Programs\Solid Edge MCP` | The `.exe` |
| **With `Install.cmd`:** the project (code, scripts, docs) | The folder you clone into, e.g. `C:\Tools\solid-edge-mcp` | You (step 1) |
| Python 3.11, only if no Python 3.11+ is found | `%LOCALAPPDATA%\Programs\Python\Python311` (per user) | `Install.cmd` |
| The server's own Python environment | `<project>\solid-edge-mcp\.venv` | `Install.cmd` |
| Claude's registration of the server | `.mcp.json` in the project folder and in your design workspace | `Install.cmd` |
| Logs, settings, panel chats, attached PDFs | `%LOCALAPPDATA%\SolidEdgeMCP` | The server and the panel, at first use |
| Offline part files and exports | `C:\SE_MCP_Scratch` | The server, at first use |
| The chat panel add-in (optional) | `C:\SE_AddIn` + per-user registry keys (`HKCU`) | `Install.cmd` (answer **y** to the panel question) |

Nothing is written to Teamcenter, to Solid Edge's program folder, or to `HKLM`.

---

## Step 0. Prerequisites

Check each item. "How to check" commands go in a **new** PowerShell window (Start menu > Windows PowerShell).

| # | Item | Needed for | How to check | How to get it |
|---|---|---|---|---|
| 1 | Windows 10 or 11, 64-bit | Everything | - | - |
| 2 | **Solid Edge 2025 or 2026**, licensed, started at least once by this user | Everything | `Get-ChildItem "HKCU:\Software\Siemens\Solid Edge"` lists `Version 225` (2025) or `Version 226` (2026) | Your Solid Edge installation |
| 3 | **Python 3.11 or newer** (3.11 is the tested version) | Only `Install.cmd` (the `.exe` has its own) | Nothing to do | **Installed by `Install.cmd`** when missing: the official python.org 3.11.9 installer, for this user only, silent, signature checked. Offline PC: put `python-3.11.9-amd64.exe` (from python.org) in the project's `installer\` folder first |
| 4 | **Git for Windows** | Getting the code; Claude Code uses its Bash | `git --version` | git-scm.com. Or download the repo as a ZIP instead (step 1) |
| 5 | **Access to the repository** | Getting the code | You can open the repo page on GitHub | Ask the repo owner to add your GitHub account (the repo is private) |
| 6 | **A Claude account** for each person who will use it | Using it | You can sign in at claude.ai | The company's Claude plan (see *Data* at the end) |
| 7 | **Claude Code**: the VS Code extension and / or the standalone CLI | Using it; the chat panel needs one of them | VS Code: the Claude icon in the side bar. CLI: `claude --version` | VS Code > Extensions > search "Claude Code" (publisher Anthropic). CLI: `irm https://claude.ai/install.ps1 \| iex` in PowerShell, which installs `claude.exe` in `%USERPROFILE%\.local\bin` |
| 8 | **.NET SDK** (any current version, e.g. 8 or 10) | Only the chat panel with `Install.cmd` (the `.exe` ships it prebuilt) | `dotnet --list-sdks` shows a line | dotnet.microsoft.com > Download > SDK. The installer needs admin rights, so IT may have to install it |
| 9 | **WebView2 runtime** | Only the chat panel | Already part of Windows 11 and of Microsoft Edge | developer.microsoft.com/microsoft-edge/webview2 (Evergreen) |
| 10 | Internet access to **pypi.org**, **files.pythonhosted.org** and (if Python is missing) **python.org** | Only `Install.cmd` (installs Python and its packages; the `.exe` needs none) | Step 3 tells you | A corporate SSL-inspecting proxy is fine: the setup uses the Windows certificate store |

> **Two ways to use it.** **Claude Code** (VS Code, the CLI or the chat panel inside Solid Edge) needs a paid
> Claude plan or an Anthropic Console account, and uses your workspace's rules and skills. The **Claude desktop
> app** works with any Claude account, free ones too, in its own window beside Solid Edge (step 4C). Both can be
> set up on the same PC; the chat panel always needs Claude Code.

---

## Step 1. Get the code

Steps 1 to 3 are for installing from a copy of the project. With the `.exe`, skip to step 4.

Pick a folder for the project. A short path is easiest, for example `C:\Tools\solid-edge-mcp` (spaces are fine).

**With Git:**
```powershell
git clone https://github.com/<owner>/solid-edge-mcp.git C:\Tools\solid-edge-mcp
cd C:\Tools\solid-edge-mcp
```
The first clone of a private repo opens a GitHub sign-in window (Git Credential Manager).

**Without Git:** on the GitHub repo page, **Code > Download ZIP**, then unzip it to `C:\Tools\solid-edge-mcp`. In
Explorer, right-click the ZIP > Properties > tick **Unblock** first, or Windows may block the scripts.

**Check:** the folder contains `Install.cmd`, `INSTALL.md`, `README.md`, `installer\`, `solid-edge-mcp\` and
`addin\`.

---

## Step 2. Decide on a design workspace

The **design workspace** is the folder you work in with Claude: your rules (`CLAUDE.md`) and skills
(`.claude\skills\`) live there, and the chat panel's Claude runs in it. Keep it separate from the project folder,
for example `D:\Design Work` or `Documents\Solid Edge Claude` (the default).

- You pick it in step 3, in a folder picker window (it has a **Make New Folder** button).
- It can be an existing folder; the setup only adds a `.mcp.json` file to it (and keeps any other servers in it).

---

## Step 3. Run Install.cmd

In the project folder, **double-click `Install.cmd`**. A console window opens and:

1. A **folder picker** opens: choose your design workspace and click OK. Cancel uses the default,
   `Documents\Solid Edge Claude`.
2. It asks **"Install the chat panel? [y/N]"**: type `y` and Enter for the chat panel inside Solid Edge (close
   Solid Edge first and have the .NET SDK installed), or just Enter to skip it. You can add it later (step 6).
3. It installs and prints each stage, then **Setup finished.** Press any key to close the window.

If Windows shows *Windows protected your PC* (SmartScreen, for a ZIP download), click **More info > Run anyway**,
or unblock the ZIP first (step 1).

No questions (IT, scripted installs): give the answers as options, for example
`Install.cmd -Workspace "D:\Design Work" -AddIn`. Other option: `-SkipTests` (skip the unit tests).

What it does, in order:

1. **Prerequisites:** finds Python 3.11+ (the `py` launcher, then `python` on PATH, then the per-user Python
   3.11 folder). If there is none, installs Python 3.11.9 for this user, silently: the official python.org
   installer (`installer\python-3.11.9-amd64.exe` if it is there, else downloaded), run only if its Python
   Software Foundation signature is valid. Checks that Solid Edge 2025 or later is known for this user (a
   warning only).
2. **Server:** creates `solid-edge-mcp\.venv` and installs the server with its packages (`mcp`, `pywin32`,
   `pytest`). If pip can't reach the package index because of an SSL-inspecting proxy, it exports the Windows
   root certificates once and upgrades pip with them; newer pip then uses the Windows certificate store itself.
   SSL checks are never switched off.
3. **Unit tests:** about 70 tests that don't need Solid Edge (a second or two).
4. **Registration:** writes or merges the `solid-edge` entry into `.mcp.json` in the project folder and the
   workspace. Other servers in those files are kept.
5. **Chat panel (if you answered y):** builds the chat panel and registers it for this user (details in step 6).

Expected output (shortened):
```
Design workspace = the folder you work in with Claude (your rules and skills go there).
  Choose it in the window that opens (Cancel = C:\Users\<you>\Documents\Solid Edge Claude).
  Workspace: D:\Design Work
Chat panel inside Solid Edge (optional; needs the .NET SDK and Solid Edge closed).
  Install the chat panel? [y/N]: n
== Checking prerequisites
  Python: C:\Users\<you>\AppData\Local\Programs\Python\Python311\python.exe
  Solid Edge: found 2026 (the server uses 2026; set SE_MCP_SE_VERSION to pick another)
== Installing the server into solid-edge-mcp\.venv
  solid-edge-mcp 0.11.1 installed
== Unit tests (no Solid Edge needed)
  ...  71 passed
== Registering the server with Claude Code (.mcp.json)
  C:\Tools\solid-edge-mcp\.mcp.json
  D:\Design Work\.mcp.json
== Done. Next:
```

If it stops, it prints `SETUP STOPPED:` and the reason. Fix that and double-click `Install.cmd` again: it is **safe
to run again** (it reuses the environment and only updates the `solid-edge` entry). See [Troubleshooting](#troubleshooting).

**Check:** `D:\Design Work\.mcp.json` contains a `solid-edge` entry whose `command` is
`<project>\solid-edge-mcp\.venv\Scripts\python.exe`, and that file exists.

---

## Step 4. Connect Claude to the server

Use one of these. 4A is the usual one.

### 4A. Claude Code in VS Code

1. VS Code > **File > Open Folder** > your design workspace (`D:\Design Work`).
2. Open the Claude Code panel and sign in with your Claude account if asked.
3. Claude Code finds `.mcp.json` and asks whether to use the **solid-edge** server: approve it. This is asked once
   per workspace. If you missed it, type `/mcp` in the Claude prompt, select `solid-edge` and enable it.

### 4B. Claude Code in a terminal

```powershell
cd "D:\Design Work"
claude
```
Approve the `solid-edge` server when asked (or `/mcp`).

### 4C. Claude desktop app (any Claude account, free ones too)

**With the installer:** tick **Use with the Claude desktop app** (the `.exe`), or answer **y** to the desktop
question (`Install.cmd`; scripted: `-Desktop`). It adds the `solid-edge` server to the app's settings
(`%APPDATA%\Claude\claude_desktop_config.json`, and the Microsoft Store build's copy), keeps every other server
and setting, and writes a `.bak` first. Uninstalling takes only that entry out. Then quit the app from the system
tray (closing the window is not enough) and start it again.

The desktop app doesn't read the workspace's `CLAUDE.md` or `.claude\skills`; chat in its window beside Solid
Edge.

**By hand** instead: add this to `%APPDATA%\Claude\claude_desktop_config.json` (create the file if it doesn't
exist; keep other entries in `mcpServers`), with your project path and the backslashes doubled (installed with
the `.exe`: `%LOCALAPPDATA%\Programs\Solid Edge MCP\python\python.exe`):
```json
{
  "mcpServers": {
    "solid-edge": {
      "command": "C:\\Tools\\solid-edge-mcp\\solid-edge-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-s", "-m", "solid_edge_mcp"]
    }
  }
}
```
Then quit the app from the system tray (closing the window is not enough) and start it again.

**Check:** `/mcp` (Claude Code) or the app's connectors / tools list shows **solid-edge** as connected.

---

## Step 5. First test with Solid Edge

1. **Start Solid Edge yourself**, the normal way, and log in to Teamcenter if you use it. The server only
   attaches to a running Solid Edge; it never starts one. Start Solid Edge and Claude at the same privilege level:
   if one runs *as administrator* and the other doesn't, they can't see each other.
2. In Claude, ask: **"What Solid Edge session is open?"**
3. Claude answers with the Solid Edge version, the **environment** and the open documents:
   - **online** = Teamcenter is on (the Solid Edge title bar says *Teamcenter*). New parts stay unsaved in memory,
     and saving them is your job. Saved Teamcenter parts are changed only when you ask for a change to one, and
     only if it is checked out.
   - **offline** = Teamcenter is off. New parts are saved at once in `C:\SE_MCP_Scratch`, and the server may save,
     close and export there.
4. Try a small build, for example: **"Make a new part with one 600 x 400 x 18 mm panel named TOP."** If your
   workspace rules don't name a part template, the server gives Claude the list of templates it finds, and Claude
   asks you or picks one. Then it builds the part while you watch.

**Check:** the part appears in Solid Edge with a body named TOP, and `%LOCALAPPDATA%\SolidEdgeMCP\logs\actions.log`
has a line for each change.

The server is working at this point. Steps 6 and 7 are optional.

---

## Step 6. Optional: the chat panel inside Solid Edge

The panel docks a Claude chat in Solid Edge. It runs Claude Code in the background, in your design workspace, with
your own Claude login. It needs Claude Code (step 0, item 7) and the .NET SDK (item 8).

### Install

1. **Close Solid Edge.** Its process is `Edge.exe` (not Microsoft Edge): check Task Manager if unsure. While it
   runs, the add-in file is locked.
2. Double-click `Install.cmd`, pick the same workspace, and answer `y` to the chat panel question.
   Or, if the server is already set up: `dotnet build addin\SeChatAddIn\SeChatAddIn.csproj -c Release`, then
   `powershell -ExecutionPolicy Bypass -File .\addin\register.ps1 -Workspace "D:\Design Work"`.
3. What `register.ps1` does: copies the add-in and its WebView2 files to `C:\SE_AddIn` (a path without spaces,
   which Solid Edge needs), registers it for this user only (`HKCU`, no admin), and saves the workspace in
   `%LOCALAPPDATA%\SolidEdgeMCP\panel_workspace.txt`. It warns if the workspace has no `.mcp.json`.

No .NET SDK on this PC? Build on a PC that has one, copy the folder `addin\SeChatAddIn\bin\Release\net48` to the
same place in the project here, then run only `addin\register.ps1` (step 2, second form).

### First start

1. Start Solid Edge and open or create a part. The panel appears as a page of the **EdgeBar** (the docked pane at
   the side). If it doesn't, see Troubleshooting. Its name in the Add-In Manager is the one set in
   `addin\register.ps1`.
2. **Sign in** on the panel's sign-in page: **Sign in with Claude** (a Claude plan), **Single sign-on (SSO)**, or
   an Anthropic Console account (API billing). The browser opens to finish. If Claude Code is already signed in on this PC, the panel is signed in too:
   they share the login.
3. Ask **"What Solid Edge session is open?"**

**Check:** the answer lists your session; `C:\SE_AddIn\addin.log` shows `claude started ... cwd=<your workspace>`.

### What to know about the panel

- **Attachments:** images and PDFs (attach, paste or drop). Small PDFs go into the message; big ones (over 5 MB
  or 30 pages) are saved under `%LOCALAPPDATA%\SolidEdgeMCP\attachments` (kept 14 days) and Claude reads them from
  there with a Python that has `pypdfium2` or `pypdf`, if the PC has one.
- **Permissions:** the panel's Claude runs the Solid Edge tools, file reads and searches, skills and **all Bash /
  PowerShell commands without asking**, and accepts file edits in the workspace. Anything else shows an Allow /
  Deny card. Review this with IT if that is too broad for the PC (the list is `Allowed` in
  `addin\SeChatAddIn\ClaudeSession.cs`).
- **Model, effort, theme, saved chats** are in the panel header. A **new chat** restarts the server, which picks up
  server updates.
- **Skills list:** import a skill from a folder or a `.zip`, and tick skills on or off.

---

## Step 7. Optional: teach it your way (rules and skills)

The server is deliberately generic: it has tools, no trade rules. What Claude should know about your work goes in
the design workspace:

- **`CLAUDE.md`** (rules, read at the start of every chat). Short "always / never" lines, for example which
  template to use for new parts, your units, naming of bodies, standard thicknesses.
- **`.claude\skills\<name>\SKILL.md`** (skills, loaded when a job matches or with `/name`): a recipe for one kind
  of job, optionally with scripts and reference files.

No rules or skills come with the project. Copy your team's skills into the workspace (or import them in the
panel's Skills list). How to organize the workspace and write skills that work well: `WORKSPACE_GUIDE.md`.

---

## Updating to a new version

1. Get the new code: `git pull` in the project folder (or download and unzip the new ZIP over it).
2. Double-click `Install.cmd` again and pick the same workspace. Answer `y` to the panel question (with Solid
   Edge closed) if the panel changed; `CHANGELOG.md` and the commit messages say what changed.
3. Restart the server: `/mcp` > reconnect in Claude Code, restart the desktop app, or start a **new chat** in the
   panel. Do it between jobs rather than in the middle of a build.

---

## Uninstalling

1. Chat panel: close Solid Edge, run `addin\unregister.ps1`, then delete `C:\SE_AddIn`.
2. Remove the `solid-edge` entry from `.mcp.json` in your workspace (delete the file if it has nothing else), and
   from `claude_desktop_config.json` if you used the desktop app.
3. Delete the project folder (this removes the server and its Python environment).
4. Optional: delete `%LOCALAPPDATA%\SolidEdgeMCP` (logs, panel chats list, settings, attached PDFs) and
   `C:\SE_MCP_Scratch` (offline test parts).

Your design workspace, its rules and skills, and Claude Code itself are not touched.

---

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| *running scripts is disabled on this system* | Use `Install.cmd` (it bypasses the policy for this run only), not `installer\setup.ps1` directly. For a ZIP download, also unblock the ZIP before unzipping (step 1) |
| *Windows protected your PC* when starting `Install.cmd` | **More info > Run anyway**, or unblock the ZIP before unzipping (step 1) |
| `Could not download Python` | No internet access to python.org: download `python-3.11.9-amd64.exe` from python.org on another PC, put it in the project's `installer\` folder, and run `Install.cmd` again |
| `Python was installed but can't be found` | Close the window and double-click `Install.cmd` again |
| `pip upgrade failed even with the Windows certificates` | The network blocks the package index. Ask IT to allow `pypi.org` and `files.pythonhosted.org`. Never use `--trusted-host` or switch SSL checks off |
| `Unit tests failed` | Run `solid-edge-mcp\.venv\Scripts\python.exe -m pytest` in `solid-edge-mcp\` and send the output to the maintainer |
| `Could not update ...\.mcp.json` | That file isn't valid JSON: fix it, or rename it and run the setup again |
| `.NET SDK not found` | Install the SDK (step 0, item 8) and open a new PowerShell window. Or use a prebuilt add-in (step 6) |
| `Solid Edge is running: close it` | Close Solid Edge; check Task Manager for `Edge.exe` |
| Claude Code doesn't show **solid-edge** | Open the **workspace** folder (the one with `.mcp.json`), then `/mcp`. Check that the `command` path in `.mcp.json` exists. Server errors are in `%LOCALAPPDATA%\SolidEdgeMCP\logs\server.log` |
| Claude says *Solid Edge is not running* | Start Solid Edge first. Run Solid Edge and Claude at the same privilege level (neither *as administrator*) |
| *Refused by safety rule ...* | Working as designed: the message says what is allowed where (online / offline, saved / unsaved, checked out) |
| New tools or fixes don't appear | Restart the server: `/mcp` reconnect, or a new chat in the panel |
| Panel not in Solid Edge | Open a part (the panel is an EdgeBar page). Check the Solid Edge Add-In Manager lists it and it is ticked. Close Solid Edge and run `addin\register.ps1` again. Look at `C:\SE_AddIn\addin.log` |
| Panel says `claude.exe not found` | Install Claude Code: the CLI (`%USERPROFILE%\.local\bin\claude.exe`) or the VS Code extension |
| Panel stays on the sign-in page | Finish the sign-in in the browser; or sign in once with `claude` in a terminal |
| Panel's Claude doesn't know the Solid Edge tools | The workspace in `%LOCALAPPDATA%\SolidEdgeMCP\panel_workspace.txt` has no `.mcp.json`: run `Install.cmd` again and pick that folder |

Logs, in the order worth checking: `%LOCALAPPDATA%\SolidEdgeMCP\logs\server.log` (server), `...\calls.log` (every
tool call with its time), `...\actions.log` (every change), `C:\SE_AddIn\addin.log` (panel).

---

## Data and policy

The chat, and what the tools return (body names, sizes, screenshots of the model), go to Anthropic under the
user's Claude account. Model files stay on the PC and in Teamcenter; the server never uploads files. Which Claude
plan and data terms apply is a company decision: settle it before rolling this out. More on safety and
configuration: [README.md](README.md).

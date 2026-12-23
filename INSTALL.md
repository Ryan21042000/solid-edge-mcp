# Installing Claude for Solid Edge

Takes a Windows PC from nothing to a working setup: Claude reading and building parts in the running Solid Edge 2025 or
2026 session, with the KH design skills and templates. Three ways, same result:

| You are | Do this |
|---|---|
| A designer | [Run the installer](#1-run-the-installer), or [let Claude do it](#2-let-claude-install-it) |
| IT | [For IT](#3-for-it) |
| A developer of this project | [From a copy of the project](#from-a-copy-of-the-project-developers) (`Install.cmd`; not for designers) |

You need Solid Edge, a Claude account and Claude Code (or the Claude desktop app). The setup checks all of it and tells
you what is missing.

---

## 1. Run the installer

`SolidEdgeMCP-Setup-<version>.exe` ([latest release](https://github.com/Ryan21042000/solid-edge-mcp/releases/latest),
about 40 MB) contains everything: the server with its own Python, the design skills and the chat panel. It downloads
nothing.

1. **Double-click the file.** Don't use *Run as administrator*: the setup must know which user you are.
2. **Windows asks for an administrator.** If you aren't one, IT types their name and password there.
   If Windows blocks the file instead (*Windows protected your PC*, *blocked by your administrator*), stop and send IT the
   [For IT](#3-for-it) section. Don't try to get around the block.
3. **Options:** *Install the chat panel inside Solid Edge* (close Solid Edge first), *Use with the Claude desktop app*.
4. **Choose your design workspace** in the folder window: the folder you work in with Claude. Cancel = the standard
   folder, `Documents\Solid Edge Claude`. The skills and the KH rules are put in it.
5. **Read the report** that opens. It names your workspace and lists anything still missing, with how to get it.

**Check:** nothing in the report is marked MISSING. Then go on with step 4 (connect Claude).

- **Another user on the same PC, a new scan, or another workspace:** Start menu > **Set up Claude for Solid Edge**. It
  needs no administrator.
- **Updating:** run the new version's `.exe`. It offers the same workspace again. Skills are updated; files you (or
  Claude) changed are kept, or copied to `.claude\skills-backup` first when the update changed them too. Your
  `CLAUDE.md` is never changed.
- **A version before 1.0.6** was installed for one user only. The report tells you if it is still there: remove it in
  Settings > Apps, then run the setup once more.
- **Uninstalling:** Settings > Apps > Solid Edge MCP (close Solid Edge first). It keeps your workspace and
  `%LOCALAPPDATA%\SolidEdgeMCP` (logs, settings).
- **If the setup stops:** the reason is in `%LOCALAPPDATA%\SolidEdgeMCP\setup_report.txt`, the full log in
  `logs\setup.log` beside it.

### What the setup checks on your PC

Every user gets this check at the end of their first setup, and again each time the setup runs.

| Checked | Needed for | When it isn't there |
|---|---|---|
| Solid Edge 2025 or later, started at least once by you | Everything | IT installs it; start it once |
| The KH templates (`KH_Part.par`, `KH_Draft.dft`): Teamcenter's copy and the local one | New parts and drawings | Teamcenter's: File > New once in Solid Edge downloads them. Local: copy them into Solid Edge's Template folder |
| Claude Code (command line, VS Code, or the desktop app's Code tab) | The chat, with the skills and rules | Install it; it needs a paid Claude plan or an API account |
| .NET Framework 4.8 and WebView2, only if you chose the chat panel | The chat panel | IT; Windows 11 normally has both |
| Your workspace: Claude can write there, the server connection, the skills, the KH rules | Everything | Run the setup again and choose the folder |
| The note blocks (`KH NOTATIONS`, `KH ELECTRIC`, `KH SCREWS`) in the workspace's `blocks` folder | Finish and grain notes on drawings | Copy them from Teamcenter |
| A version from before 1.0.6 | - | Remove it in Settings > Apps, then run the setup again |

The check only looks. It installs nothing, changes nothing and sends nothing. Python and its packages are inside the
installer, so they can't be missing. It can't see whether you are signed in to Claude and on which plan, whether you are
logged in to Teamcenter, or your Solid Edge license.

---

## 2. Let Claude install it

Save your work and close Solid Edge, then paste this into Claude Code (only the link to the GitHub page works too):

```text
Install Claude for Solid Edge for me. Follow the section "Steps for Claude" in
https://raw.githubusercontent.com/Ryan21042000/solid-edge-mcp/main/INSTALL.md
```

Windows asks for an administrator during the installation; you or IT answer that window. At the end Claude tells you
where your workspace is.

### Steps for Claude

You are installing for the person you are talking to, also when they gave you nothing but the link to this project. Don't
ask which folder, version or options to use: take the ones below and say at the end what you chose; the user can change it
later in Start menu > **Set up Claude for Solid Edge**. You need the user for two things only: Solid Edge closed (step 1)
and somebody who can answer the administrator window (step 5). Use the `.exe` of the release. A copy of the repository and
`Install.cmd` are for developers.

1. **Solid Edge must be closed** for the chat panel (`Get-Process Edge -ErrorAction SilentlyContinue`; that is Solid Edge,
   the browser is `msedge`). Running: ask the user to save and close it. Never close it yourself.
2. **Already installed by IT?** If `C:\Program Files\Solid Edge MCP\installer\setup.ps1` exists and the user didn't ask for an
   update, only the user's part is missing (no administrator): run
   `powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Program Files\Solid Edge MCP\installer\setup.ps1" -AddIn` and go to step 6.
3. **Download and check** the latest release. The last line must say `True`; otherwise stop.
   ```powershell
   $r = Invoke-RestMethod https://api.github.com/repos/Ryan21042000/solid-edge-mcp/releases/latest
   $a = $r.assets | Where-Object name -like 'SolidEdgeMCP-Setup-*.exe'
   $exe = Join-Path $env:TEMP $a.name
   Invoke-WebRequest $a.browser_download_url -OutFile $exe -UseBasicParsing
   ('sha256:' + (Get-FileHash $exe).Hash.ToLower()) -eq $a.digest
   ```
4. **Workspace:** you pick it, don't ask. Leave it out of the command: the setup uses the workspace of the last setup, or
   `Documents\Solid Edge Claude`, creates the folder and puts the skills and the KH rules in it. Only if the user already
   named a folder: add `/WORKSPACE="<folder>"` in step 5 (`-Workspace "<folder>"` in step 2).
5. **Install.** First tell the user that Windows will ask for an administrator, and wait until somebody with the password
   (often IT) is at the PC: the window may close by itself when nobody answers. Then run this with a time limit of 10 minutes,
   and without `-Verb RunAs` (the setup would take the administrator for the user):
   ```powershell
   $p = Start-Process $exe -ArgumentList '/VERYSILENT','/TASKS=chatpanel' -Wait -PassThru; $p.ExitCode
   ```
   Not 0 because nobody answered the administrator window: nothing is installed, run it again when somebody is there.
   Not 0 for another reason, or Windows or the security software blocks the file: stop, say so, and point the user to IT
   with the "For IT" section of this page. Don't unblock the file, don't use another install method or option to avoid the
   administrator.
6. **Read the report** `%LOCALAPPDATA%\SolidEdgeMCP\setup_report.txt`. No report from this run: run the command of step 2.
   It says `SETUP STOPPED`: fix the reason it gives, then run the command of step 2. Otherwise tell the user:
   - **where the workspace is** (the full path) and which skills are in it;
   - every line marked MISSING or CHECK, with its fix. Offer to do the fixes that need no administrator.
7. **Next for the user:** open the workspace folder in Claude Code, approve the `solid-edge` server, start Solid Edge, ask
   *"What Solid Edge session is open?"*

---

## 3. For IT

| Question | Answer |
|---|---|
| What is it? | A local server that lets Claude (Anthropic) use a running Solid Edge through its automation interface, plus an optional chat panel. Source: this repository |
| Is it signed? | **Not yet.** SmartScreen policies that block unknown programs stop it. Please sign the `.exe` with the company certificate, or approve it by its SHA-256 (on the release page; it changes with every version) |
| Rights | The `.exe` asks for an administrator and installs into `C:\Program Files\Solid Edge MCP`. No service, no driver, no scheduled task. Everything after that runs as the user |
| Per user | The design workspace (`.mcp.json`, `.claude\`), `%LOCALAPPDATA%\SolidEdgeMCP` (logs, settings), `C:\SE_AddIn` and `HKCU` keys for the chat panel, `C:\SE_MCP_Scratch` (test parts) |
| What runs | `python.exe` 3.11.9 (signed by the Python Software Foundation) with the server; `setup.ps1` with `-ExecutionPolicy Bypass` for that run only |
| Network | The installer and the server make no connections. Claude Code or the desktop app talks to Anthropic |
| Data | The chat, attached files and tool results (sizes, body names, pictures of the model) go to Anthropic under the user's Claude account. Model files stay on the PC. See [Data and policy](#data-and-policy) |
| Teamcenter | Never saves, checks in, checks out or revises |
| Deployment | `SolidEdgeMCP-Setup-<version>.exe /VERYSILENT`, as SYSTEM or an administrator. Each user then runs Start menu > **Set up Claude for Solid Edge** once |

When a designer starts the `.exe` and IT types the password, the user's part is set up for the designer, not for the
administrator. This needs a normal start: with *Run as administrator* the user's part is skipped, and the designer uses
the Start menu entry.

---

## What gets installed where

| What | Where | Made by |
|---|---|---|
| **With the `.exe`:** the server, its private Python and the skills to copy | `C:\Program Files\Solid Edge MCP` | The `.exe` (administrator) |
| The design skills and KH rules | `.claude\` in your design workspace | The setup, for each user |
| **With `Install.cmd`:** the project (code, scripts, docs) | The folder you clone into, e.g. `C:\Tools\solid-edge-mcp` | You (step 1) |
| Python 3.11, only if no Python 3.11+ is found | `%LOCALAPPDATA%\Programs\Python\Python311` (per user) | `Install.cmd` |
| The server's own Python environment | `<project>\solid-edge-mcp\.venv` | `Install.cmd` |
| Claude's registration of the server | `.mcp.json` in the project folder and in your design workspace | `Install.cmd` |
| Logs, settings, panel chats, attached PDFs | `%LOCALAPPDATA%\SolidEdgeMCP` | The server and the panel, at first use |
| Offline part files and exports | `C:\SE_MCP_Scratch` | The server, at first use |
| The chat panel add-in (optional) | `C:\SE_AddIn` + per-user registry keys (`HKCU`) | The setup (chat panel option) |

Nothing is written to Teamcenter or to Solid Edge's program folder.

---

## From a copy of the project (developers)

Steps 0 to 3 are for people who work on the project itself. Designers use the `.exe` (above) and go on with
[step 4](#step-4-connect-claude-to-the-server).

## Step 0. Prerequisites

Check each item. "How to check" commands go in a **new** PowerShell window (Start menu > Windows PowerShell).

| # | Item | Needed for | How to check | How to get it |
|---|---|---|---|---|
| 1 | Windows 10 or 11, 64-bit | Everything | - | - |
| 2 | **Solid Edge 2025 or 2026**, licensed, started at least once by this user | Everything | `Get-ChildItem "HKCU:\Software\Siemens\Solid Edge"` lists `Version 225` (2025) or `Version 226` (2026) | Your Solid Edge installation |
| 3 | **Python 3.11 or newer** (3.11 is the tested version) | Only `Install.cmd` (the `.exe` has its own) | Nothing to do | **Installed by `Install.cmd`** when missing: the official python.org 3.11.9 installer, for this user only, silent, signature checked. Offline PC: put `python-3.11.9-amd64.exe` (from python.org) in the project's `installer\` folder first |
| 4 | **Git for Windows** | Getting the code; Claude Code uses its Bash | `git --version` | git-scm.com. Or download the repo as a ZIP instead (step 1) |
| 5 | **Access to the repository** | Getting the code | You can open the repo page on GitHub | The repository is public |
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

**Without Git:** on the GitHub repo page, **Code > Download ZIP**, then unzip ALL of it to `C:\Tools\solid-edge-mcp`
(started from inside the ZIP window, `Install.cmd` can't find its files).

**Check:** the folder contains `Install.cmd`, `INSTALL.md`, `README.md`, `installer\`, `solid-edge-mcp\` and
`addin\`.

---

## Step 2. Decide on a design workspace

The **design workspace** is the folder you work in with Claude: your rules (`CLAUDE.md`) and skills
(`.claude\skills\`) live there, and the chat panel's Claude runs in it. Keep it separate from the project folder,
for example `D:\Design Work` or `Documents\Solid Edge Claude` (the default).

- You pick it in step 3, in a folder picker window (it has a **Make New Folder** button).
- It can be an existing folder; the setup adds the server to `.mcp.json` (other servers are kept) and the skills and rules
  under `.claude\`. Your own `CLAUDE.md` and skills stay as they are.

---

## Step 3. Run Install.cmd

In the project folder, **double-click `Install.cmd`**. A console window opens and:

1. A **folder picker** opens: choose your design workspace and click OK. Cancel uses the default,
   `Documents\Solid Edge Claude`.
2. It asks **"Install the chat panel? [y/N]"**: type `y` and Enter for the chat panel inside Solid Edge (close
   Solid Edge first and have the .NET SDK installed), or just Enter to skip it. You can add it later (step 6).
3. It installs and prints each stage, then **Setup finished.** Press any key to close the window.

If Windows blocks `Install.cmd` (*Windows protected your PC*), it is a company policy: ask IT.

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
5. **Skills and rules:** puts the KH design skills into the workspace, then scans the PC for everything needed.
6. **Chat panel (if you answered y):** builds the chat panel and registers it for this user (details in step 6).

Expected output (shortened):
```
Design workspace = the folder you work in with Claude (the company skills go there).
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

### 4B. Claude Code in a terminal or in the Claude desktop app

```powershell
cd "D:\Design Work"
claude
```
In the desktop app: open the **Code** tab and choose your design workspace as the folder.
Approve the `solid-edge` server when asked (or `/mcp`).

### 4C. The normal chat of the Claude desktop app (any Claude account, free ones too)

**With the installer:** tick **Use with the Claude desktop app** (the `.exe`), or answer **y** to the desktop
question (`Install.cmd`; scripted: `-Desktop`). It adds the `solid-edge` server to the app's settings
(`%APPDATA%\Claude\claude_desktop_config.json`, and the Microsoft Store build's copy), keeps every other server
and setting, and writes a `.bak` first. Uninstalling takes only that entry out. Then quit the app from the system
tray (closing the window is not enough) and start it again.

The normal chat doesn't read the workspace: no design skills, no KH rules, no default KH template (name the template
yourself). The app's **Code** tab does (4B). Chat in its window beside Solid Edge.

**By hand** instead: add this to `%APPDATA%\Claude\claude_desktop_config.json` (create the file if it doesn't
exist; keep other entries in `mcpServers`), with your project path and the backslashes doubled (installed with
the `.exe`: `C:\Program Files\Solid Edge MCP\python\python.exe`):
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
- **Permissions:** the panel's Claude runs the Solid Edge tools, file reads and searches, and the skills with their own
  scripts. Every other command and every code file is refused. Other tools show an Allow / Deny card.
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

The setup brings the KH skills (`casegoods`, `edit-part`, `drawings`, `drawing-check`, `docs-review`, `shop-drawing`,
`standards`) and the KH rules (`.claude\rules\design.md`). Your own rules go in `CLAUDE.md`, your own skills beside the
others (or import them in the panel's Skills list). How to organize the workspace and write skills that work well: `WORKSPACE_GUIDE.md`.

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
| *running scripts is disabled on this system* | Company policy: ask IT. (From a copy of the project: use `Install.cmd`, not `installer\setup.ps1` directly) |
| *Windows protected your PC*, or the `.exe` is blocked | Company policy for programs that aren't signed: send IT the [For IT](#3-for-it) section |
| The setup report shows the wrong user, or no workspace was made | The `.exe` was started with *Run as administrator*, or IT installed it: Start menu > **Set up Claude for Solid Edge** |
| `setup.ps1 to the -File parameter does not exist` | `Install.cmd` was started inside the ZIP: unzip everything first |
| Claude asks which template to use, or uses another one | The KH rules aren't in this workspace: Start menu > **Set up Claude for Solid Edge**, choose this folder. `Template KH_Part.par` MISSING in the report: with Teamcenter on, open File > New once in Solid Edge |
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

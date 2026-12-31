# Installing Claude for Solid Edge

Takes a Windows PC from nothing to a working setup: Claude reading and building parts in the running Solid Edge 2025 or
2026 session, with the KH rules and templates.

| You are | Do this |
|---|---|
| A designer | [1. Run the installer](#1-run-the-installer) or [2. Let Claude install it](#2-let-claude-install-it), then [3. Connect Claude and try it](#3-connect-claude-and-try-it) |
| IT | [For IT](#for-it) |

You need Solid Edge, a Claude account and Claude Code (or the Claude desktop app). The setup checks all of it and tells
you what is missing.

---

## 1. Run the installer

`SolidEdgeMCP-Setup-<version>.exe` ([latest release](https://github.com/Ryan21042000/solid-edge-mcp/releases/latest),
about 40 MB) contains everything: the server with its own Python and the chat panel. The design skills come separately ([part 5](#5-your-own-rules-and-skills)). It downloads
nothing.

> **Already have 1.0.5 or older?** Run the new file: your workspace and your own rules are kept (see *Updating* below).

1. **Double-click the file.** Don't use *Run as administrator*: the setup must know which user you are.
2. **Windows asks for an administrator.** If you aren't one, IT types their name and password there.
   If Windows blocks the file instead (*Windows protected your PC*, *blocked by your administrator*), stop and send IT the
   [For IT](#for-it) section. Don't try to get around the block.
3. **Options:** *Install the chat panel inside Solid Edge* (close Solid Edge first), *Use with the Claude desktop app*.
4. **Choose your design workspace** in the folder window: the folder you work in with Claude. Cancel = the standard
   folder, `Documents\Solid Edge Claude`. The KH rules are put in it.
5. **Read the report** that opens. It names your workspace and lists anything still missing, with how to get it.

**Check:** nothing in the report is marked MISSING. Then go on with [part 3](#3-connect-claude-and-try-it).

- **Another user on the same PC, a new check, or another workspace:** Start menu > **Set up Claude for Solid Edge**. It
  needs no administrator.
- **Updating from 1.2.0 or older:** run the newest `.exe` once more. It offers the same workspace again. Your skills and your
  `CLAUDE.md` are never changed.
- **Updating a newer version:** no `.exe` and no administrator. Whichever of these you have:
  - **In any chat** (desktop app, VS Code, chat panel): say *"Update the Solid Edge server"*. Claude also tells you when a version is ready.
  - **Chat panel:** press **Update** when the card appears, or Account menu > **Check for updates**.
  - **Without a chat:** Start menu > **Update Claude for Solid Edge**.

  New chats use the new version; Solid Edge can stay open. The chat panel itself changes the next time you close Solid Edge.
  Trouble with the new version? Say *"Go back to the version before"*.
- **An older installation** (from before 23 December 2026, for one user only) stays beside the new one. The report tells
  you if there is one. In Settings > Apps remove the *Solid Edge MCP* entry that is **not** marked *(all users)*. Then run
  Start menu > **Set up Claude for Solid Edge** again and answer `y` to the chat panel, because removing the old one takes
  the panel away.
- **You tried `Install.cmd` from an earlier copy of the project?** Nothing to repair: the installer doesn't need it. You can
  delete that project folder.
- **Uninstalling:** Settings > Apps > Solid Edge MCP (close Solid Edge first). It keeps your workspace and
  `%LOCALAPPDATA%\SolidEdgeMCP` (logs, settings); newer versions from updates are removed.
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
| No older installation for one user only | Knowing which one you use | Remove it, see above |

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
where your workspace is. Then go on with [part 3](#3-connect-claude-and-try-it).

### Steps for Claude

You are installing for the person you are talking to, also when they gave you nothing but the link to this project. Don't
ask which folder, version or options to use: take the ones below and say at the end what you chose; the user can change it
later in Start menu > **Set up Claude for Solid Edge**. You need the user for two things only: Solid Edge closed (step 1)
and somebody who can answer the administrator window (step 5). Use the `.exe` of the release: there is
nothing to build or run from a copy of this repository.

1. **Solid Edge must be closed** for the chat panel (`Get-Process Edge -ErrorAction SilentlyContinue`; that is Solid Edge,
   the browser is `msedge`). Running: ask the user to save and close it. Never close it yourself.
2. **Already installed?**
   - The user asked for an update and `C:\Program Files\Solid Edge MCP\build.json` exists: no download, no administrator. Run
     `& "C:\Program Files\Solid Edge MCP\python\python.exe" -s -m solid_edge_mcp.update install`, tell the user what it answers, done.
     Without `build.json` the version is too old for that: go on with step 3.
   - `C:\Program Files\Solid Edge MCP\installer\setup.ps1` exists (IT installed it) and the user didn't ask for an update:
     only the user's part is missing (no administrator). Run
     `powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Program Files\Solid Edge MCP\installer\setup.ps1" -AddIn` and go to step 6.
   - Only `%LOCALAPPDATA%\Programs\Solid Edge MCP` exists: that is the old kind. Go on with step 3, **also
     when it has the same version number as the release**.
3. **Download and check** the latest release. The last line must say `True`; otherwise stop.
   ```powershell
   $r = Invoke-RestMethod https://api.github.com/repos/Ryan21042000/solid-edge-mcp/releases/latest
   $a = $r.assets | Where-Object name -like 'SolidEdgeMCP-Setup-*.exe'
   $exe = Join-Path $env:TEMP $a.name
   Invoke-WebRequest $a.browser_download_url -OutFile $exe -UseBasicParsing
   ('sha256:' + (Get-FileHash $exe).Hash.ToLower()) -eq $a.digest
   ```
4. **Workspace:** you pick it, don't ask. Leave it out of the command: the setup uses the workspace of the last setup, or
   `Documents\Solid Edge Claude`, creates the folder and puts the KH rules in it. Only if the user already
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
   - **where the workspace is** (the full path) and which skills are in it. None there is normal: they come as a `.zip` from their administrator (part 5);
   - every line marked MISSING or CHECK, with its fix. Offer to do the fixes that need no administrator.
7. **Next for the user:** open the workspace folder in Claude Code, approve the `solid-edge` server, start Solid Edge, ask
   *"What Solid Edge session is open?"*

---

## 3. Connect Claude and try it

1. **Open your design workspace in Claude Code** and sign in with your Claude account if it asks:
   - **VS Code** (the usual way): File > Open Folder > your workspace, then open the Claude Code panel. Not there yet?
     Extensions > search *Claude Code* (publisher Anthropic) > Install.
   - **Claude desktop app:** the **Code** tab, with your workspace as the folder.
   - **Terminal:** `cd "<your workspace>"`, then `claude`.
   - **Inside Solid Edge:** the [chat panel](#4-the-chat-panel-inside-solid-edge). It opens your workspace by itself and
     needs no approval (skip step 2).
2. **Approve the `solid-edge` server** when Claude Code asks. It asks once per workspace. Missed it? Type `/mcp`, select
   `solid-edge` and enable it.
3. **Start Solid Edge yourself**, the normal way, and log in to Teamcenter if you use it. The server only attaches to a
   running Solid Edge; it never starts one. If one of the two runs *as administrator* and the other doesn't, they can't
   see each other.
4. Ask: **"What Solid Edge session is open?"** Claude answers with the Solid Edge version, the open documents and the
   **environment**:
   - **online** = Teamcenter is on (the Solid Edge title bar says *Teamcenter*). New parts stay unsaved in memory, and
     saving them is your job. Saved Teamcenter parts are changed only when you ask for a change to one, and only if it
     is checked out.
   - **offline** = Teamcenter is off. New parts are saved at once in `C:\SE_MCP_Scratch`, and the server may save, close
     and export there.
5. Try a small build: **"Make a new part with one 600 x 400 x 18 mm panel named TOP."** Claude takes the KH part template
   without asking, and you watch the part being built.

**Check:** the part appears in Solid Edge with a body named TOP, and `%LOCALAPPDATA%\SolidEdgeMCP\logs\actions.log` has a
line for each change.

### The normal chat of the Claude desktop app (any Claude account, free ones too)

Tick **Use with the Claude desktop app** in the installer, or answer `y` to that question in Start menu > **Set up Claude
for Solid Edge**. It adds the `solid-edge` server to the app's settings (`%APPDATA%\Claude\claude_desktop_config.json`, and
the Microsoft Store build's copy), keeps every other server and setting, and writes a `.bak` first. Uninstalling takes only
that entry out. Then quit the app from the system tray (closing the window is not enough) and start it again. The app's
tools list shows **solid-edge**.

The normal chat doesn't read the workspace: no design skills, no KH rules, no default KH template (name the template
yourself). The app's **Code** tab does. Chat in its window beside Solid Edge.

**By hand** instead: add this to `claude_desktop_config.json` (create the file if it doesn't exist; keep the other entries
in `mcpServers`):
```json
{
  "mcpServers": {
    "solid-edge": {
      "command": "C:\\Program Files\\Solid Edge MCP\\python\\python.exe",
      "args": ["-s", "-m", "solid_edge_mcp"]
    }
  }
}
```

---

## 4. The chat panel inside Solid Edge

Optional. The panel docks a Claude chat in Solid Edge and works in your design workspace. It needs a paid Claude plan or an
API account, and Claude Code on the PC: the VS Code extension or the command line version. The copy inside the Claude
desktop app isn't enough.

**Install:** tick *Install the chat panel inside Solid Edge* in the installer. Later: close Solid Edge, run Start menu >
**Set up Claude for Solid Edge** and answer `y` to the chat panel.

**First start:**

1. Start Solid Edge and open or create a part. The panel is a page of the **EdgeBar** (the docked pane at the side).
2. **Sign in** on the panel's page: **Sign in with Claude** (a Claude plan), **Company single sign-on (SSO)**, or an
   Anthropic Console account (API billing). The browser opens to finish. The panel has its own sign-in: do this once, also
   when you are already signed in to Claude in VS Code.
3. Ask **"What Solid Edge session is open?"**

**Check:** the answer lists your session. `C:\SE_AddIn\addin.log` shows `claude started ... cwd=<your workspace>`.

**Good to know:**

- **Attachments:** images and PDFs (attach, paste or drop). Small PDFs go into the message. Big ones (over 5 MB or 30
  pages) are saved under `%LOCALAPPDATA%\SolidEdgeMCP\attachments` (kept 14 days), and Claude reads the pages it needs from
  there.
- **Permissions:** the panel's Claude runs the Solid Edge tools, file reads and searches, and the skills with their own
  scripts. Every other command and every code file is refused. Other tools show an Allow / Deny card.
- **Model, effort, earlier chats** are in the panel header. A **new chat** restarts the server, which picks up server
  updates.
- **Skills list:** import a skill from a folder or a `.zip`, and tick skills on or off.
- **Account menu:** light or dark, change the workspace folder, see your usage, **Check for updates**, and **Report a problem** (packs the problem
  log into a zip on your Desktop, to send to the maintainer).

---

## 5. Your own rules and skills

Optional. The server itself is generic: it has tools, no trade rules. What Claude knows about your work is in the design
workspace:

- **`CLAUDE.md`** (rules, read at the start of every chat). Short "always / never" lines, for example your units, naming
  of bodies, standard thicknesses.
- **`.claude\skills\<name>\SKILL.md`** (skills, loaded when a job matches or with `/name`): a recipe for one kind
  of job, optionally with scripts and reference files.

The setup brings the KH rules (`.claude\rules\design.md`, with the KH templates), but no skills. Your own rules go in `CLAUDE.md`, your own
skills beside the others (or import them in the panel's Skills list). How to organize the workspace and write skills that
work well: `WORKSPACE_GUIDE.md` in the program folder, `C:\Program Files\Solid Edge MCP`.

**The KH skills** come as a `.zip` from your administrator, not from this page. In the chat panel: **Skills > Import .zip**,
**Replace** what is already there (the old one goes to `.claude\skills-backup`), untick a skill that a new one replaces under
another name, and start a new chat. With Claude's help, by hand, or your own skill:
[Design skills](https://ryan21042000.github.io/solid-edge-mcp/skills.html).

---

## For IT

| Question | Answer |
|---|---|
| What is it? | A local server that lets Claude (Anthropic) use a running Solid Edge through its automation interface, plus an optional chat panel. The source code is private; IT can ask the maintainer to see it |
| Is it signed? | **Not yet.** SmartScreen policies that block unknown programs stop it. Please sign the `.exe` with the company certificate, or approve it by its SHA-256 (on the release page). It changes with every new file, sometimes also under the same version number |
| Rights | The `.exe` asks for an administrator and installs into `C:\Program Files\Solid Edge MCP`. No service, no driver, no scheduled task. Everything after that runs as the user |
| Per user | The design workspace (`.mcp.json`, `.claude\`), `%LOCALAPPDATA%\SolidEdgeMCP` (logs, settings), `C:\SE_AddIn` and `HKCU` keys for the chat panel, `C:\SE_MCP_Scratch` (test parts) |
| What runs | `python.exe` 3.11.9 (signed by the Python Software Foundation) with the server; `setup.ps1` with `-ExecutionPolicy Bypass` for that run only |
| Network | The installer makes no connections. The server of 1.2.0 makes none either; newer ones look once a day for a new version on this project's GitHub release page (`github.com`, `*.githubusercontent.com`) and send nothing about the user. Claude Code or the desktop app talks to Anthropic |
| Updates (newer than 1.2.0) | Installed when the user asks for it, as the user, in `%LOCALAPPDATA%\SolidEdgeMCP\program`; `C:\Program Files` is not changed. Each package is signed by the maintainer (Ed25519) and refused if the signature is wrong. Switch it off for the whole PC: `HKLM\SOFTWARE\Policies\SolidEdgeMCP`, `Updates` (DWORD) = `0`; the version from the `.exe` is used then |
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
| The server, its private Python and the rules to copy | `C:\Program Files\Solid Edge MCP` | The `.exe` (administrator) |
| The KH rules, Claude's connection to the server (`.mcp.json`) | Your design workspace | The setup, for each user |
| The chat panel add-in (optional) | `C:\SE_AddIn` + per-user registry keys (`HKCU`) | The setup (chat panel option) |
| Logs, settings, panel chats, attached PDFs, newer versions from updates | `%LOCALAPPDATA%\SolidEdgeMCP` | The setup, the server and the panel |
| Offline part files and exports | `C:\SE_MCP_Scratch` | The server, at first use |

Nothing is written to Teamcenter or to Solid Edge's program folder.

---

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| *Windows protected your PC*, or the `.exe` is blocked | Company policy for programs that aren't signed: send IT the [For IT](#for-it) section |
| No administrator window | The file from before 23 December 2026: download the installer again |
| The setup report shows the wrong user, or no workspace was made | The `.exe` was started with *Run as administrator*, or IT installed it: Start menu > **Set up Claude for Solid Edge** |
| Claude asks which template to use, or uses another one | The KH rules aren't in this workspace: Start menu > **Set up Claude for Solid Edge**, choose this folder. `Template KH_Part.par` MISSING in the report: with Teamcenter on, open File > New once in Solid Edge |
| Claude Code doesn't show **solid-edge** | Open the **workspace** folder (the one with `.mcp.json`), then `/mcp`. Check that the `command` path in `.mcp.json` exists. Server errors are in `%LOCALAPPDATA%\SolidEdgeMCP\logs\server.log` |
| Claude says *Solid Edge is not running* | Start Solid Edge first. Run Solid Edge and Claude at the same privilege level (neither *as administrator*) |
| *Refused by safety rule ...* | Working as designed: the message says what is allowed where (online / offline, saved / unsaved, checked out) |
| New tools or fixes don't appear | Restart the server: `/mcp` reconnect, or a new chat in the panel |
| `Solid Edge is running: close it` | Close Solid Edge; check Task Manager for `Edge.exe` (Microsoft Edge is `msedge.exe`) |
| `Could not update ...\.mcp.json` | That file isn't valid JSON: fix it, or rename it and run the setup again |
| *running scripts is disabled on this system* | Company policy: ask IT |
| Panel not in Solid Edge | Open a part (the panel is an EdgeBar page). Check that the Solid Edge Add-In Manager lists *Solid Edge Helper Agent* and it is ticked. Otherwise close Solid Edge, run Start menu > **Set up Claude for Solid Edge** and answer `y` to the chat panel. Log: `C:\SE_AddIn\addin.log` |
| Panel says `claude.exe not found` | Install Claude Code: the VS Code extension, or the command line version |
| Panel stays on the sign-in page | Finish the sign-in in the browser. Being signed in to Claude in VS Code or a terminal doesn't sign in the panel |
| Panel's Claude doesn't know the Solid Edge tools | Its workspace has no server connection: Start menu > **Set up Claude for Solid Edge**, choose that folder |

Logs, in the order worth checking: `%LOCALAPPDATA%\SolidEdgeMCP\logs\server.log` (server), `...\calls.log` (every
tool call with its time), `...\actions.log` (every change), `C:\SE_AddIn\addin.log` (panel).

---

## Data and policy

The chat, and what the tools return (body names, sizes, screenshots of the model), go to Anthropic under the
user's Claude account. Model files stay on the PC and in Teamcenter; the server never uploads files. Which Claude
plan and data terms apply is a company decision: settle it before rolling this out. More on safety and
configuration: [README.md](README.md).

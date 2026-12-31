# Claude for Solid Edge

Describe a piece in plain words or attach a drawing, and Claude builds it in your open Siemens Solid Edge: cabinets and other
parts with many bodies, changes to existing parts, checks and drawings. You watch it being built, and the result is a normal
part that you can edit.

**[See it on the website](https://ryan21042000.github.io/solid-edge-mcp/):** pictures, examples, and what still needs work.

> **Installing it on a designer's PC?** Use the installer of the
> [latest release](https://github.com/Ryan21042000/solid-edge-mcp/releases/latest):
> - **With Claude Code** (the link to this page is enough): ["Steps for Claude" in INSTALL.md](INSTALL.md#steps-for-claude)
>   ([plain text](https://raw.githubusercontent.com/Ryan21042000/solid-edge-mcp/main/INSTALL.md)). They already say which
>   version, folder and options to take, so there is nothing to ask about those.
> - **By hand:** [Run the installer](INSTALL.md#1-run-the-installer).
> - **IT:** the installer needs an administrator and isn't signed yet. See [For IT](INSTALL.md#for-it).

![Armchair built by Claude in Solid Edge](https://ryan21042000.github.io/solid-edge-mcp/img/share.png)

## Let Claude install it

Save your work, close Solid Edge, and paste this into Claude Code:

```text
Install Claude for Solid Edge for me. Follow the section "Steps for Claude" in
https://raw.githubusercontent.com/Ryan21042000/solid-edge-mcp/main/INSTALL.md
```

## What you need

- **Solid Edge 2025 or 2026** on Windows 10 or 11 (tested on 2026; 2025 not yet).
- **A Claude account and one of these:**

| | Claude Code (VS Code, command line, the desktop app's **Code** tab, or the chat panel inside Solid Edge) | Claude desktop app, normal chat |
|---|---|---|
| Account | Paid plan, or an Anthropic Console account (API billing) | Any, free ones too (long modeling work uses up the free limits fast) |
| Where you chat | Inside Solid Edge or in VS Code | The app's own window, beside Solid Edge |
| The design skills and your own rules | Used | Not read |

- **An administrator for the installation**, usually IT. Python is inside the installer; Claude Code, the Claude desktop app and
  the design skills are not.

## What it may change

- It never saves, checks in, checks out or revises anything in Teamcenter, and never saves over an existing file.
- It changes new parts that were never saved. A saved part it changes only when you ask for it, only if it is checked out, and
  only in the open window: saving stays your job.
- With Teamcenter off, new parts go to `C:\SE_MCP_Scratch`, and Claude may save, close and export there.
- STEP, SolidWorks and Revit files open only with Teamcenter off: Solid Edge opens no files from your disk while it is on. .fbx and .obj files work both ways.
- Every change is written to `%LOCALAPPDATA%\SolidEdgeMCP\logs\actions.log`, with the time, the tool and the document.
- It never starts or closes Solid Edge and never handles your Teamcenter password.
- The chat and what the tools return (body names, sizes, pictures of the model) go to Anthropic under your Claude account.
  Model files stay on your PC. See [Data and policy](INSTALL.md#data-and-policy).

## Settings

| What | Standard | Change it with |
|---|---|---|
| Your design workspace (rules, skills, Claude's connection) | `Documents\Solid Edge Claude` | Start menu > **Set up Claude for Solid Edge**, or Account menu > Workspace in the chat panel |
| Folder for parts and exports while Teamcenter is off | `C:\SE_MCP_Scratch` | Environment variable `SE_MCP_SCRATCH` |
| Logs and settings | `%LOCALAPPDATA%\SolidEdgeMCP` | Environment variable `SE_MCP_DATA` |
| Daily look for a new version | On | Environment variable `SE_MCP_UPDATES` = `off` |

How to import design skills or make your own: [Design skills](https://ryan21042000.github.io/solid-edge-mcp/skills.html). How to organize
the workspace: `WORKSPACE_GUIDE.md` in the program folder.

## Where it stands

- **In daily use** by one designer since November 2026: cabinets and other parts with many bodies, changes in place, checks.
- **Officially released:** seating (chairs, stools, benches, sofas) and the soft shapes it uses. Check every size against your drawing.
- **Still under development:** drafting, and solids from .fbx and .obj files.
- **New in 1.3.0:** hardware copied out of Teamcenter by its name, the model laid over the picture it was built from, lost textures
  repaired, better tables, notes and dimensions in drawings, and updates without the installer. Coming from 1.2.0 or older: download
  the installer and run it one last time.
- **New in 1.2.0:** Revit families and projects open as exact solids (needs Solid Edge 2026); soft pieces from .fbx and .obj files become
  solids (still under development); subdivision modeling, seams and pillows.
- **Not covered:** assemblies (reading only), ordered features, threads, ribs, saving, and anything that writes to Teamcenter.

## Something wrong?

Chat panel: Account menu > **Report a problem** packs the problem log into a zip on your Desktop; send it to the maintainer.
You can also [open an issue here](https://github.com/Ryan21042000/solid-edge-mcp/issues). Issues are public: no drawings, part
numbers or customer names, please.

## What is in this repository

The installer (under [Releases](https://github.com/Ryan21042000/solid-edge-mcp/releases)), the installation guide and the
website (`docs/`). The source code is kept in a private repository.

This is an independent project. It uses the automation interface of Solid Edge and Anthropic's Claude; Siemens and Anthropic
have no part in it.

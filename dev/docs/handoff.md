# Handoff: SE MCP server, Solid Edge 2025 support, installers (as of 2026-12-08)

## 1. The goal
Keep building the generic Solid Edge MCP server (tools only) and its chat panel add-in for design work in
`C:\RYAN\Design Engineer`. Make it installable on other PCs, starting with a test device that runs **Solid Edge
2025**. The server is still under construction: never call it done or ready.

## 2. Current state
- **Server 0.11.1** (code on disk; this PC's chats still load the dev venv copy). It has 76 tools and 71 passing
  unit tests. It finds the Solid Edge version from the registry: it picks the newest installed version, and
  `SE_MCP_SE_VERSION=2025` overrides that choice.
- **Two install routes, both tested on this PC:**
  - `Install.cmd`: double-click it. It opens a workspace folder picker and asks about the panel (y/N). It installs
    Python 3.11.9 if Python is missing, then sets up the venv, runs the tests and writes `.mcp.json`.
  - `dist\SolidEdgeMCP-Setup-0.11.1.exe` (21 MB, built by `installer\build_exe.ps1`): it bundles a private offline
    Python. It installs per user, has a workspace page and an optional chat panel task, and takes ~12 s silently.
    Over stdio the server lists 76 tools. The user clicked through the wizard ("it installed fine"), and it has
    since been uninstalled. Uninstalling left the user's own panel registration alone.
- **Untested:**
  - Solid Edge 2025 itself (the test device);
  - the exe's chat panel task;
  - a real PC with no Python at all;
  - the `install_warning` in get_session_info when the registry version and the running Solid Edge differ.
- **Git:** main, last commit 2213093 (pushed), tree clean apart from untracked generated files (`build\`,
  `dist\`, `installer\python-*`).

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/core/se_install.py`: finds the installed Solid Edge versions in the registry
  and picks one. It gives the install, Program and Preferences folders.
- The modules that use it:
  - `core/safety.py`: the version key and the SEEC cache (it tries every installed version);
  - `core/util.py`: `SE_PROGRAM`;
  - `se/templates.py`: the local Template folder;
  - `se/hole_settings.py`: `Custom.XML`;
  - `se/session.py`: `install` and `install_warning`.
- `tests/unit/test_se_install.py`: 4 tests.
- `Install.cmd` calls `installer/setup.ps1` (`-Workspace -AddIn -SkipTests -Ask -LogFile`). setup.ps1 switches to
  bundled mode when `<root>\python\python.exe` exists: in that mode it only runs a self-check.
- `installer/SolidEdgeMCP.iss` is the Inno Setup script: workspace page, chatpanel task, Solid Edge running checks,
  and an uninstall gated on the task. `installer/build_exe.ps1` builds the exe: unit tests, the embeddable Python,
  `pip --target`, the panel build, then ISCC.
- `INSTALL.md` (exe section plus Install.cmd steps), `README.md`, `solid-edge-mcp/README.md`, `CHANGELOG.md`
  (0.11.1), `.gitattributes` (CRLF for .cmd).

## 4. What changed (this session)
- Solid Edge 2025 support: no hard-coded 226 / `C:\Solid Edge 2026` paths left in the server. Docs say
  2025 or 2026.
- Install.cmd with a folder picker. setup.ps1 moved into `installer\`.
- An Inno Setup exe, first with a downloaded Python and then with a private offline Python. The server runs as
  `python.exe -s -m solid_edge_mcp`.
- `addin/unregister.ps1` now cleans every `Version *` key.
- Imperial demo prompts (a nightstand and a credenza) were given in chat only. By the user's request they are not
  in any doc.

## 5. What failed and why (don't retry)
- **Embeddable Python without `-s`** loads the user's `%APPDATA%\Python\Python311` packages. Always pass `-s`.
- **Uninstalling without the `chatpanel` task gate** unregistered the user's own dev panel. Keep the
  `Tasks: chatpanel` gating.
- PowerShell 5.1 `Set-Content` adds a BOM. Use the Edit tool or WriteAllText.
- `git add` with an old, moved path fails the whole add. Commit a892b61 only got the rename; pushed history is not
  rewritten (92069c1 holds the rest).
- `python -` without stdin hangs the shell.

## 6. Next step
1. User: on the Solid Edge 2025 test device, run `SolidEdgeMCP-Setup-0.11.1.exe`. Pick the real workspace and
   tick the chat panel if wanted. Then in a chat, run get_session_info and check that `install` shows version 225
   with no `install_warning`.
2. User: report any failure along with `%LOCALAPPDATA%\Programs\Solid Edge MCP\install.log`. Claude fixes the
   problem, rebuilds with `installer\build_exe.ps1` and commits.
3. Claude, after a good 2025 run: note the result in dev/CLAUDE.md (the installer's "not yet tested" list) and
   bump the version for the next exe.
4. On this PC, if the exe is reinstalled: don't pick `C:\RYAN\Design Engineer` as the workspace, and leave the
   panel unticked (both would replace the dev setup).

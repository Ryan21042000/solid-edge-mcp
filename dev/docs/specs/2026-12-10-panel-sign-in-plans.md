# Chat panel sign-in: free Claude accounts can't use the panel (open issue, 2026-12-10)

## What happened
- Panel 0.11.0 gave the panel its own Claude sign-in (`CLAUDE_CONFIG_DIR` = `%LOCALAPPDATA%\SolidEdgeMCP\claude`),
  separate from VS Code / the CLI. 0.11.1 shows the steps on the sign-in page (authorize in the browser, paste the
  code back, Send) and a reopen link.
- The user tried a second Claude account with no paid plan. The browser stopped at "Choose a plan to use Claude
  Code" (Pro, Max, Ultra; or API usage), gave no code, so the panel never signed in.
- SSO is only for company accounts with single sign-on; a personal account can't use it.

## Why
- The panel runs Claude Code (`claude.exe` headless). Claude Code needs a paid plan (Pro / Max / Ultra, Team /
  Enterprise seat) or an Anthropic Console account (API billing). A free claude.ai account is refused by Anthropic;
  the panel can't change that.
- The panel needs an agent, not plain chat: it calls the local solid-edge MCP server, the workspace skills and
  scripts, reads files / PDFs, and runs many steps per reply. claude.ai web chat can't reach the PC.

## Options for a free user
1. Claude desktop app + the solid-edge server: works on a free account (free usage limits, which a long modeling
   session uses up fast). Chat runs in the desktop window, beside Solid Edge.
2. API billing (Console account): sign in in the panel with "Use an Anthropic Console account"; pay per use.
3. Rebuild the panel on the Claude API (own tool loop + API key): still API billing, big rework. Not planned.

## Claude desktop can't be embedded in the add-in
- The desktop app has no API to host its chat window in another program or send it messages, so the add-in can't
  show or drive it. Only Claude Code can be run headless and driven by the add-in.
- Side by side works: the desktop app loads the same solid-edge server and changes Solid Edge like the panel.
  Lost vs the panel: chat inside Solid Edge, the workspace skills, PDF drop, active-document context, Report a
  problem.

## Proposed (not built, waiting for the user's OK)
- Installer: option to add the solid-edge server to the Claude desktop app's config
  (`%APPDATA%\Claude\claude_desktop_config.json`, merge, never overwrite other servers).
- Panel menu: "Open Claude desktop" (start or focus the app).
- Sign-in page: say that a paid plan or a Console account is needed, and point free users to the desktop app.

## State
- 2026-12-11 (user: "imply 2 usages of the server"): BUILT the installer desktop option (setup.ps1 -Desktop /
  -RemoveDesktop, .exe task `desktop`) and the sign-in page note; README / INSTALL "Two ways to use it".
  NOT built: a panel menu "Open Claude desktop" (no API to drive the app; low value). Installer v0.18.1.
- Panel 0.11.1 built + committed, NOT INSTALLED (Solid Edge was open); installed one = 0.11.0.
- Installer exe `dist\SolidEdgeMCP-Setup-0.18.0.exe` was built with panel 0.11.0: rebuild after installing 0.11.1.

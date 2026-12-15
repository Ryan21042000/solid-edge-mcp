# Floating chat window on the start screen (planned for the NEXT update; user 2026-12-15)

## Why
The chat panel is an EdgeBar page per document (`AddIn.AddPage`), so on the Solid Edge main / start screen
(no document open, e.g. the Teamcenter home page) there is no chat. The user wants to chat from there too
(e.g. "open item X from Teamcenter", then work in it).

## What
- A FLOATING chat window (top-level, owned by the Solid Edge main window so it stays above it and minimizes with
  it; not always-on-top over other apps). Same WebView2 panel (`PanelFactory.Create`), same shared Claude session
  (`ClaudeSession.Shared`), so the chat carries on when a document opens.
- TOGGLED by a macro button: the user adds a macro to the Quick Access Toolbar (Customize > Macros) that shows /
  hides the window. First click = show, second = hide; size and position remembered in `<data>\panel_window.json`.
- Works with and without a document open; with a document open the docked EdgeBar page stays as it is.

## How (spike first)
1. Toggle signal: the macro is a tiny exe shipped with the add-in (`SeChatToggle.exe`, no window) that signals
   the running add-in - a named event / registered window message to a hidden message window the add-in creates
   in OnConnection. Alternative to check: an add-in command button in the start-screen environment
   (`OnConnectToEnvironment` + command bar), if Solid Edge offers one there - the user asked for a macro button,
   so the macro stays the default.
2. Owner = `Application.hWnd` main window; WinForms Form with `Owner` set via NativeWindow; WebView2 user data
   folder shared with the docked pages (one browser process).
3. DECIDED (user 2026-12-15): the floating window lives ONLY on the main SE window (no document open). When a
   file opens, it hides and the chat continues in the docked EdgeBar panel as usual - the SAME conversation
   (shared session), including a reply still streaming (e.g. the chat that just ran open_from_teamcenter).
   Added: when the last document closes, the floating window comes back by itself if it was showing when the
   first document opened (the macro button still hides / shows it by hand).
4. Installer: copy SeChatToggle.exe next to SeChatAddIn.dll; WORKSPACE_GUIDE / README: how to add the macro to
   the Quick Access Toolbar (professional short text in the installer, steps in the docs).

## Test
Solid Edge closed for install (register.ps1 / the exe). Inside Solid Edge: toggle on the start screen,
Teamcenter home page, with a part open, after the part closes; position remembered after a restart.

## Status 2026-12-15 (user: "execute this update first")
BUILT as panel 0.14.0: `FloatingWindow.cs` (window + ToggleWindow, a message-only window "SeChatAddIn.Toggle"),
`addin/SeChatToggle/` (the macro exe, built by SeChatAddIn.csproj into its bin folder), AddIn.cs hand-over rules,
ClaudeSession.PartialReply (a panel opened mid-reply shows the streamed text so far). With a file open the button
brings the docked panel to the front (SetActivePage). register.ps1 + SolidEdgeMCP.iss ship SeChatToggle.exe.
Tested: build; SeChatToggle.exe -> a stand-in listener window, 2 / 2 toggles received. NOT INSTALLED (Solid Edge
was open); not yet tried inside Solid Edge; the Quick Access Toolbar > Customize > Macros steps (README) are
still to confirm.
User 2026-12-15: install it NEXT WEEK (week of 12/21), after the measuring week; this week stays on panel 0.13.0.

Later 2026-12-15: user changed it - install TODAY (it does not affect the week's record). Added to 0.14.0: Usage page
(total above every bar while labels fit ~30 px, hover fix = bars let the mouse through, token counts) + server
capture_drawing other sheet on a saved drawing that is already Dirty (from today's drawing-check chat).
INSTALLED 2026-12-15 14:2x (register.ps1, C:\SE_AddIn: dll 0.14.0 + SeChatToggle.exe). Not yet tried inside Solid Edge.

2026-12-15 later: the installer adds the toolbar button itself = addin/qat_button.ps1 (run by register.ps1, -Remove by
unregister.ps1). Theme from HKCU ...\Version 226\PrefSets\CustomizationOptions "Active Theme"; file
%APPDATA%\Siemens\Solid Edge\Version 226\Customization\<theme>\<theme>-QATCustom.xml, Environment "Application".
Not customized start-screen toolbar = left alone (by hand). Tested on copies only; not yet in an exe (1.0.1 lacks it).

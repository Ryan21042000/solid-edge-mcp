; Solid Edge MCP server - Windows installer (Inno Setup). Build it with installer\build_exe.ps1, which passes the
; version and makes sure the bundled Python installer and the prebuilt chat panel are there.
;
; Asks for an ADMINISTRATOR (user 2026-12-23: so IT can be involved) and installs into C:\Program Files\Solid Edge MCP.
; Everything that belongs to a person (workspace, skills, chat panel registration, scan) is done by installer\setup.ps1
; as the user who STARTED the installer, not as the administrator who typed the password. Other users of the PC, or
; everyone when IT pushes the .exe: Start menu > Set up Claude for Solid Edge. /CURRENTUSER = the old per-user install
; without an administrator (developer PC). It carries a
; PRIVATE Python (python\: the python.org embeddable build with the server, mcp and pywin32 already installed), so
; the PC needs no Python and nothing is downloaded. Then installer\setup.ps1 (the same script as Install.cmd)
; self-checks the server, writes .mcp.json in the chosen design workspace and optionally registers the chat panel
; (prebuilt, no .NET SDK needed).
; Uninstall (Settings > Apps) removes the program folder and, for every signed-in user, the chat panel and the desktop
; app's entry; workspaces and %LOCALAPPDATA%\SolidEdgeMCP (logs, settings) are kept.
; Silent: SolidEdgeMCP-Setup-<ver>.exe /VERYSILENT [/WORKSPACE="D:\Design Work"] [/TASKS="chatpanel"]

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{941CE416-1214-4B16-B9A9-F8460E6CE44B}
AppName=Solid Edge MCP
AppVersion={#AppVersion}
AppVerName=Solid Edge MCP {#AppVersion}
AppPublisher=Solid Edge MCP (internal, under construction)
DefaultDirName={autopf}\Solid Edge MCP
DisableProgramGroupPage=yes
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SolidEdgeMCP-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Settings > Apps can list an older installation (one user only, until 2026-12-22) with the same number
UninstallDisplayName=Solid Edge MCP {#AppVersion}{code:ForAllUsers}
; an update replaces python\: a Claude chat still running the old server holds its files, Setup offers to close it
CloseApplications=yes

[Tasks]
Name: "chatpanel"; Description: "Install the chat panel inside Solid Edge"; Flags: unchecked
Name: "desktop"; Description: "Use with the Claude desktop app"; Flags: unchecked

[InstallDelete]
; an update gets a clean private Python (no files left from the old version's packages)
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\workspace"

[Icons]
Name: "{autoprograms}\Set up Claude for Solid Edge"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\installer\setup.ps1"" -Ask -ShowReport"; Comment: "Workspace, skills, chat panel and a check of this PC"

[Files]
; the private Python with the server inside (made by build_exe.ps1 in build\bundle\python)
Source: "..\build\bundle\python\*"; DestDir: "{app}\python"; Flags: ignoreversion recursesubdirs createallsubdirs
; the design skills and rules (collected by build_exe.ps1)
Source: "..\build\bundle\workspace\*"; DestDir: "{app}\workspace"; Flags: ignoreversion recursesubdirs createallsubdirs
; per-user setup (self-check, .mcp.json, skills, chat panel, scan) and its removal
Source: "setup.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "workspace_setup.py"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "setup_check.py"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "company.json"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "remove_user_setup.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "..\solid-edge-mcp\CHANGELOG.md"; DestDir: "{app}"; Flags: ignoreversion
; chat panel, prebuilt (setup.ps1 registers it only when the task is ticked)
Source: "..\addin\register.ps1"; DestDir: "{app}\addin"; Flags: ignoreversion
Source: "..\addin\unregister.ps1"; DestDir: "{app}\addin"; Flags: ignoreversion
Source: "..\addin\qat_button.ps1"; DestDir: "{app}\addin"; Flags: ignoreversion
Source: "..\addin\SeChatAddIn\bin\Release\net48\SeChatAddIn.dll"; DestDir: "{app}\addin\SeChatAddIn\bin\Release\net48"; Flags: ignoreversion
Source: "..\addin\SeChatAddIn\bin\Release\net48\SeChatToggle.exe"; DestDir: "{app}\addin\SeChatAddIn\bin\Release\net48"; Flags: ignoreversion
Source: "..\addin\SeChatAddIn\bin\Release\net48\Microsoft.Web.WebView2.Core.dll"; DestDir: "{app}\addin\SeChatAddIn\bin\Release\net48"; Flags: ignoreversion
Source: "..\addin\SeChatAddIn\bin\Release\net48\Microsoft.Web.WebView2.WinForms.dll"; DestDir: "{app}\addin\SeChatAddIn\bin\Release\net48"; Flags: ignoreversion
Source: "..\addin\SeChatAddIn\bin\Release\net48\runtimes\win-x64\native\WebView2Loader.dll"; DestDir: "{app}\addin\SeChatAddIn\bin\Release\net48\runtimes\win-x64\native"; Flags: ignoreversion
; docs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\INSTALL.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\WORKSPACE_GUIDE.md"; DestDir: "{app}"; Flags: ignoreversion

[UninstallRun]
; chat panel registration and the desktop app's solid-edge entry, for every signed-in user
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\installer\remove_user_setup.ps1"""; Flags: runhidden waituntilterminated; RunOnceId: "RemoveUserSetup"

[UninstallDelete]
; everything setup.ps1 made inside the program folder (venv, .mcp.json, log, caches)
Type: filesandordirs; Name: "{app}"
; the chat panel's copy (register.ps1 puts it there: Solid Edge needs a path without spaces)
Type: filesandordirs; Name: "C:\SE_AddIn"

[Code]
var
  SetupFailed, OtherUser: Boolean;
  FailReason: String;

function ForAllUsers(Param: String): String;
begin
  if IsAdminInstallMode then Result := ' (all users)' else Result := '';
end;

function IsSolidEdgeRunning: Boolean;
var
  Locator, Service, Procs: Variant;
begin
  Result := False;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\CIMV2');
    Procs := Service.ExecQuery('SELECT ProcessId FROM Win32_Process WHERE Name = ''Edge.exe''');
    Result := Procs.Count > 0;
  except
    Result := False;
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpSelectTasks) and WizardIsTaskSelected('chatpanel') and IsSolidEdgeRunning
     and not WizardSilent then begin
    MsgBox('Solid Edge is running. Close Solid Edge to install the chat panel, then click Next again.' + #13#10 +
           '(Or untick the chat panel to install only the server.)', mbError, MB_OK);
    Result := False;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo,
  MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine;
  if MemoTasksInfo <> '' then Result := Result + MemoTasksInfo + NewLine + NewLine;
  Result := Result + 'Everything is included: nothing is downloaded.' + NewLine +
            'At the end you choose your design workspace; the design skills are put in it.';
end;

{ The per-user part, as the user who started the installer (their Documents, registry and Claude settings). }
procedure RunUserSetup;
var
  Params, Workspace: String;
  ResultCode: Integer;
begin
  Workspace := RemoveBackslashUnlessRoot(ExpandConstant('{param:WORKSPACE|}'));
  Params := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\installer\setup.ps1') + '" -FromSetup';
  if Workspace <> '' then Params := Params + ' -Workspace "' + Workspace + '"'
  else if not WizardSilent then Params := Params + ' -Pick';
  if not WizardSilent then Params := Params + ' -ShowReport';
  if WizardIsTaskSelected('chatpanel') then Params := Params + ' -AddIn';
  if WizardIsTaskSelected('desktop') then Params := Params + ' -Desktop';
  WizardForm.StatusLabel.Caption := 'Setting up your workspace and checking this PC...';
  WizardForm.ProgressGauge.Style := npbstMarquee;
  try
    if not ExecAsOriginalUser(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Params, '',
                              SW_SHOWMINNOACTIVE, ewWaitUntilTerminated, ResultCode) then begin
      SetupFailed := True;
      FailReason := 'PowerShell could not be started (' + SysErrorMessage(ResultCode) + ').';
    end else if ResultCode = 3 then
      OtherUser := True
    else if ResultCode <> 0 then begin
      SetupFailed := True;
      FailReason := 'the reason is in %LOCALAPPDATA%\SolidEdgeMCP\setup_report.txt.';
    end;
  finally
    WizardForm.ProgressGauge.Style := npbstNormal;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then RunUserSetup;
end;

procedure CurPageChanged(CurPageID: Integer);
var
  Again: String;
begin
  if CurPageID <> wpFinished then Exit;
  Again := 'Start menu > Set up Claude for Solid Edge';
  if SetupFailed then
    WizardForm.FinishedLabel.Caption := 'The program is installed, but your setup did not finish: ' + FailReason + #13#10 + #13#10 +
      'Fix that, then run ' + Again + '.'
  else if OtherUser then
    WizardForm.FinishedLabel.Caption := 'The program is installed.' + #13#10 + #13#10 +
      'Each user now runs ' + Again + ' once.'
  else
    WizardForm.FinishedLabel.Caption := 'Solid Edge MCP is installed.' + #13#10 + #13#10 +
      'The report shows your workspace and anything still missing. Next: start Solid Edge, open the workspace in ' +
      'Claude Code and ask: "What Solid Edge session is open?"';
end;

function InitializeUninstall: Boolean;
begin
  Result := True;
  while IsSolidEdgeRunning do begin
    if MsgBox('Close Solid Edge first (the chat panel is loaded in it), then click OK.', mbInformation,
              MB_OKCANCEL) = IDCANCEL then begin
      Result := False;
      Exit;
    end;
  end;
end;

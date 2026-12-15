; Solid Edge MCP server - Windows installer (Inno Setup). Build it with installer\build_exe.ps1, which passes the
; version and makes sure the bundled Python installer and the prebuilt chat panel are there.
;
; Installs for the CURRENT USER only (no admin rights) into %LOCALAPPDATA%\Programs\Solid Edge MCP. It carries a
; PRIVATE Python (python\: the python.org embeddable build with the server, mcp and pywin32 already installed), so
; the PC needs no Python and nothing is downloaded. Then installer\setup.ps1 (the same script as Install.cmd)
; self-checks the server, writes .mcp.json in the chosen design workspace and optionally registers the chat panel
; (prebuilt, no .NET SDK needed).
; Uninstall (Settings > Apps) removes the program folder, its Python included; the workspace and
; %LOCALAPPDATA%\SolidEdgeMCP (logs, settings) are kept. The chat panel is unregistered only if this installer
; installed it.
; Silent / IT install: SolidEdgeMCP-Setup-<ver>.exe /VERYSILENT /WORKSPACE="D:\Design Work" [/TASKS="chatpanel"]

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{941CE416-1214-4B16-B9A9-F8460E6CE44B}
AppName=Solid Edge MCP
AppVersion={#AppVersion}
AppVerName=Solid Edge MCP {#AppVersion}
AppPublisher=Solid Edge MCP (internal, under construction)
DefaultDirName={localappdata}\Programs\Solid Edge MCP
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SolidEdgeMCP-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=Solid Edge MCP {#AppVersion}
; an update replaces python\: a Claude chat still running the old server holds its files, Setup offers to close it
CloseApplications=yes

[Tasks]
Name: "chatpanel"; Description: "Install the chat panel inside Solid Edge"; Flags: unchecked
Name: "desktop"; Description: "Use with the Claude desktop app"; Flags: unchecked

[InstallDelete]
; an update gets a clean private Python (no files left from the old version's packages)
Type: filesandordirs; Name: "{app}\python"

[Files]
; the private Python with the server inside (made by build_exe.ps1 in build\bundle\python)
Source: "..\build\bundle\python\*"; DestDir: "{app}\python"; Flags: ignoreversion recursesubdirs createallsubdirs
; setup logic (self-check, .mcp.json, chat panel)
Source: "setup.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion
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
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\addin\unregister.ps1"""; Flags: runhidden waituntilterminated; RunOnceId: "UnregisterChatPanel"; Tasks: chatpanel
; only the solid-edge entry leaves the desktop app's settings (other servers and settings stay)
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\installer\setup.ps1"" -RemoveDesktop"; Flags: runhidden waituntilterminated; RunOnceId: "UnregisterDesktop"; Tasks: desktop

[UninstallDelete]
; everything setup.ps1 made inside the program folder (venv, .mcp.json, log, caches)
Type: filesandordirs; Name: "{app}"
; the chat panel's copy (register.ps1 puts it there: Solid Edge needs a path without spaces)
Type: filesandordirs; Name: "C:\SE_AddIn"; Tasks: chatpanel

[Code]
var
  WorkspacePage: TInputDirWizardPage;
  SetupFailed: Boolean;
  FailReason: String;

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

procedure InitializeWizard;
begin
  WorkspacePage := CreateInputDirPage(wpSelectDir,
    'Design workspace',
    'Choose the folder you work in with Claude.',
    'Your rules (CLAUDE.md) and skills (.claude\skills) live in this folder, and the chat panel''s Claude works in it. ' +
    'It can be an existing folder: setup only adds a .mcp.json file to it. It is created if it doesn''t exist.',
    False, 'New Folder');
  WorkspacePage.Add('Design workspace:');
  WorkspacePage.Values[0] := GetPreviousData('Workspace', ExpandConstant('{userdocs}\Solid Edge Claude'));
  if ExpandConstant('{param:WORKSPACE|}') <> '' then   { silent / IT installs: /WORKSPACE="D:\Design Work" }
    WorkspacePage.Values[0] := ExpandConstant('{param:WORKSPACE|}');
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'Workspace', WorkspacePage.Values[0]);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = WorkspacePage.ID) and (Trim(WorkspacePage.Values[0]) = '') then begin
    MsgBox('Choose a design workspace folder.', mbError, MB_OK);
    Result := False;
  end;
  if (CurPageID = wpSelectTasks) and WizardIsTaskSelected('chatpanel') and IsSolidEdgeRunning then begin
    MsgBox('Solid Edge is running. Close Solid Edge to install the chat panel, then click Next again.' + #13#10 +
           '(Or untick the chat panel to install only the server.)', mbError, MB_OK);
    Result := False;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo,
  MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine +
            'Design workspace:' + NewLine + Space + WorkspacePage.Values[0] + NewLine + NewLine;
  if MemoTasksInfo <> '' then Result := Result + MemoTasksInfo + NewLine + NewLine;
  Result := Result + 'Everything is included (the server has its own private Python): nothing is downloaded.';
end;

function LastStopReason(const LogFile: String): String;
var
  Lines: TArrayOfString;
  I, P: Integer;
begin
  Result := 'see the log for details.';
  if LoadStringsFromFile(LogFile, Lines) then
    for I := 0 to GetArrayLength(Lines) - 1 do begin
      P := Pos('SETUP STOPPED:', Lines[I]);
      if P > 0 then Result := Trim(Copy(Lines[I], P + 14, Length(Lines[I])));
    end;
end;

procedure RunServerSetup;
var
  Params, LogFile: String;
  ResultCode: Integer;
begin
  LogFile := ExpandConstant('{app}\install.log');
  Params := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\installer\setup.ps1') + '"' +
            ' -Workspace "' + WorkspacePage.Values[0] + '" -LogFile "' + LogFile + '"';
  if WizardIsTaskSelected('chatpanel') then Params := Params + ' -AddIn';
  if WizardIsTaskSelected('desktop') then Params := Params + ' -Desktop';
  WizardForm.StatusLabel.Caption := 'Checking the server and registering it with Claude...';
  WizardForm.ProgressGauge.Style := npbstMarquee;
  try
    if not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Params, ExpandConstant('{app}'),
                SW_SHOWMINNOACTIVE, ewWaitUntilTerminated, ResultCode) then begin
      SetupFailed := True;
      FailReason := 'PowerShell could not be started (' + SysErrorMessage(ResultCode) + ').';
    end else if ResultCode <> 0 then begin
      SetupFailed := True;
      FailReason := LastStopReason(LogFile);
    end;
  finally
    WizardForm.ProgressGauge.Style := npbstNormal;
  end;
  if SetupFailed then
    MsgBox('The files are installed, but the server setup stopped:' + #13#10 + #13#10 + FailReason + #13#10 + #13#10 +
           'Fix that and run this installer again. Full log: ' + LogFile, mbError, MB_OK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then RunServerSetup;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) then begin
    if SetupFailed then
      WizardForm.FinishedLabel.Caption := 'The server setup did not finish: ' + FailReason + #13#10 + #13#10 +
        'Fix that and run this installer again. Log: ' + ExpandConstant('{app}\install.log')
    else
      WizardForm.FinishedLabel.Caption := 'Solid Edge MCP is installed.' + #13#10 + #13#10 +
        'Next: start Solid Edge, open Claude Code in your design workspace (' + WorkspacePage.Values[0] + ')' +
        ' and approve the "solid-edge" server when asked. Then ask: "What Solid Edge session is open?"';
  end;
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

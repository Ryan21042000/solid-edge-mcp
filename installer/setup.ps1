<#
.SYNOPSIS
  One-time setup of the Solid Edge MCP server on this PC, and optionally the chat panel inside Solid Edge.
  Users don't run this file directly: they double-click Install.cmd in the project folder, which runs it with -Ask.

.DESCRIPTION
  0. -Ask: asks for the design workspace and whether to install the chat panel.
  1. Finds Python 3.11+; if missing, installs Python 3.11 for this user silently (python.org installer, signature
     checked). Checks for Solid Edge 2025 or later (warning only).
  2. Creates solid-edge-mcp\.venv and installs the server (editable) with pytest. Behind an SSL-inspecting proxy,
     pip is bootstrapped once with the Windows certificate store (SSL checks are never disabled).
  3. Runs the unit tests (they don't need Solid Edge).
  4. Registers the server with Claude Code: writes or merges .mcp.json in this repo and in -Workspace.
  5. -AddIn: builds the chat panel add-in (.NET SDK) and registers it for this user only (no admin rights).
     Solid Edge must be closed for this step.
  6. -Desktop: adds the server to the Claude desktop app's settings (claude_desktop_config.json; other servers
     kept, a backup written first). -RemoveDesktop (uninstall) takes only that entry out again.
  Two ways to use the server: Claude Code (VS Code, the CLI, or the chat panel inside Solid Edge; needs a paid
  Claude plan or an API account; uses the workspace's rules and skills) or the Claude desktop app (any Claude
  account, a free one too; chat in its own window beside Solid Edge).
  Safe to run again: it reuses the venv and only adds / updates the "solid-edge" entry in .mcp.json files.

.PARAMETER Workspace
  The folder you design in with Claude (your CLAUDE.md rules and .claude\skills live there). It gets a .mcp.json,
  and the chat panel's Claude runs in it. Created if missing.

.EXAMPLE
  Install.cmd                                     # double-click: asks the questions
.EXAMPLE
  Install.cmd -Workspace "D:\Design Work" -AddIn  # no questions (IT / scripted installs)
#>
param(
    [string]$Workspace = "",
    [switch]$AddIn,
    [switch]$SkipTests,
    [switch]$Desktop,         # also register with the Claude desktop app
    [switch]$RemoveDesktop,   # uninstall: remove only the solid-edge entry from the desktop app's settings
    [switch]$Ask,   # Install.cmd double-clicked: ask for the workspace and the chat panel
    [string]$LogFile = ""   # the .exe installer: keep a transcript, to show the reason if setup stops
)
if ($LogFile) { Start-Transcript -Path $LogFile -Force | Out-Null }
# Native tools (python, pip, dotnet) write progress to stderr; failures are caught through $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
$root = Split-Path $PSScriptRoot -Parent   # this script lives in <project>\installer
$PythonVersion = "3.11.9"   # the last 3.11 release with a Windows installer; 3.11 is the tested version
$server = Join-Path $root "solid-edge-mcp"
$venvPy = Join-Path $server ".venv\Scripts\python.exe"
# The .exe installer ships a PRIVATE Python with the server and its packages already in it (<app>\python): then
# there is nothing to find, download or build, only a self-check. A project copy (Install.cmd) uses a venv.
$bundledPy = Join-Path $root "python\python.exe"
$bundled = Test-Path $bundledPy
if ($bundled) { $venvPy = $bundledPy }

function Write-Step([string]$msg) { Write-Host ""; Write-Host "== $msg" -ForegroundColor Cyan }
function Stop-Setup([string]$msg) {
    Write-Host "SETUP STOPPED: $msg" -ForegroundColor Red
    if ($LogFile) { Stop-Transcript | Out-Null }
    exit 1
}

function Find-Python {
    # py launcher first, then python on PATH (skips the Microsoft Store stub), then the per-user python.org install
    $tries = @(
        @{ exe = "py"; pre = @("-3.11") },
        @{ exe = "py"; pre = @("-3") },
        @{ exe = "python"; pre = @() },
        @{ exe = (Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"); pre = @() })
    foreach ($t in $tries) {
        $exe = $t.exe
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $pre = $t.pre
        $out = & $exe @pre -c "import sys; print(sys.executable); print(sys.version_info >= (3, 11))" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out.Count -ge 2 -and $out[1] -eq "True") { return $out[0] }
    }
    return $null
}

function Select-Workspace([string]$default) {
    # Folder picker window, on top of the console; starts at the default folder (or its parent if it doesn't exist
    # yet). Returns the chosen folder, or $null on Cancel.
    Add-Type -AssemblyName System.Windows.Forms
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = "Choose your design workspace: the folder you work in with Claude. " +
                       "Make New Folder creates one. Cancel = $default"
    $dlg.ShowNewFolderButton = $true
    $start = $default
    while ($start -and -not (Test-Path $start)) { $start = Split-Path $start -Parent }
    if ($start) { $dlg.SelectedPath = $start }
    $owner = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false }
    try {
        if ($dlg.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) { return $dlg.SelectedPath }
        return $null
    } finally { $owner.Dispose(); $dlg.Dispose() }
}

function Install-Python {
    # Official python.org installer, for THIS USER only (no admin rights), silent. Uses installer\python-<ver>-amd64.exe
    # when it is there (offline PCs), else downloads it. Runs it only if it carries a valid Python Software Foundation
    # signature.
    $name = "python-$PythonVersion-amd64.exe"
    $exe = Join-Path $PSScriptRoot $name
    if (-not (Test-Path $exe)) {
        $exe = Join-Path $env:TEMP $name
        $url = "https://www.python.org/ftp/python/$PythonVersion/$name"
        Write-Host "  Downloading $url ..."
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        [Net.WebRequest]::DefaultWebProxy.Credentials = [Net.CredentialCache]::DefaultNetworkCredentials
        $ProgressPreference = "SilentlyContinue"   # the progress bar makes Windows PowerShell 5.1 downloads very slow
        try { Invoke-WebRequest $url -OutFile $exe -UseBasicParsing }
        catch { Stop-Setup "Could not download Python ($_). Download $name from python.org into $PSScriptRoot and run again." }
    }
    $sig = Get-AuthenticodeSignature $exe
    if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Python Software Foundation") {
        Stop-Setup "$exe is not a validly signed Python installer (signature: $($sig.Status)). Delete it and run again."
    }
    Write-Host "  Installing Python $PythonVersion for this user (about a minute)..."
    $p = Start-Process $exe -Wait -PassThru -ArgumentList "/quiet", "InstallAllUsers=0", "PrependPath=1",
        "Include_launcher=1", "InstallLauncherAllUsers=0", "Include_test=0", "Include_doc=0"
    if ($p.ExitCode -ne 0) { Stop-Setup "The Python installer failed (exit code $($p.ExitCode))." }
}

function Export-WindowsCerts([string]$pem) {
    # Root + intermediate certificates from the Windows stores (they include a corporate proxy's CA)
    $sb = New-Object System.Text.StringBuilder
    foreach ($store in "Cert:\LocalMachine\Root", "Cert:\CurrentUser\Root", "Cert:\LocalMachine\CA") {
        foreach ($c in Get-ChildItem $store) {
            [void]$sb.AppendLine("-----BEGIN CERTIFICATE-----")
            [void]$sb.AppendLine([Convert]::ToBase64String($c.RawData, "InsertLineBreaks"))
            [void]$sb.AppendLine("-----END CERTIFICATE-----")
        }
    }
    [IO.File]::WriteAllText($pem, $sb.ToString())
}

function Set-McpJson([string]$folder) {
    # Add / replace the "solid-edge" server in <folder>\.mcp.json, keeping any other servers in it (the venv's Python
    # writes the JSON: Windows PowerShell 5.1's ConvertTo-Json output is hard to read)
    $file = Join-Path $folder ".mcp.json"
    $merge = Join-Path $env:TEMP "se_mcp_merge_mcp_json.py"
    @'
import json, pathlib, sys
f, exe = pathlib.Path(sys.argv[1]), sys.argv[2]
cfg = json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else {}
cfg.setdefault("mcpServers", {})["solid-edge"] = {"type": "stdio", "command": exe, "args": ["-s", "-m", "solid_edge_mcp"]}
f.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
'@ | Set-Content -Encoding ascii $merge
    & $venvPy $merge $file $venvPy
    if ($LASTEXITCODE -ne 0) { Stop-Setup "Could not update $file (is it valid JSON? fix or delete it)." }
    Write-Host "  $file"
}

function Get-DesktopConfigs {
    # The desktop app's settings file: %APPDATA%\Claude for the classic installer; the Microsoft Store (MSIX) build
    # keeps its own copy under its package folder. Every one that exists (or the classic path) is updated.
    $files = @(Join-Path $env:APPDATA "Claude\claude_desktop_config.json")
    foreach ($pkg in Get-ChildItem (Join-Path $env:LOCALAPPDATA "Packages") -Filter "Claude_*" -Directory -ErrorAction SilentlyContinue) {
        $dir = Join-Path $pkg.FullName "LocalCache\Roaming\Claude"
        if (Test-Path $dir) { $files += Join-Path $dir "claude_desktop_config.json" }
    }
    return $files
}

function Set-DesktopConfig([switch]$Remove) {
    # Add (or remove) the "solid-edge" server in the desktop app's settings, keeping everything else in the file;
    # a .bak copy is written before the first change. Python writes the JSON (as in Set-McpJson).
    $merge = Join-Path $env:TEMP "se_mcp_merge_desktop.py"
    @'
import json, pathlib, shutil, sys
f, exe, remove = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3] == "1"
if remove and not f.exists():
    sys.exit(0)
cfg = json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() and f.read_text(encoding="utf-8-sig").strip() else {}
servers = cfg.setdefault("mcpServers", {})
if remove:
    if "solid-edge" not in servers:
        sys.exit(0)
    del servers["solid-edge"]
else:
    servers["solid-edge"] = {"command": exe, "args": ["-s", "-m", "solid_edge_mcp"]}
if f.exists() and not f.with_suffix(".json.bak").exists():
    shutil.copy2(f, f.with_suffix(".json.bak"))
f.parent.mkdir(parents=True, exist_ok=True)
f.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
'@ | Set-Content -Encoding ascii $merge
    foreach ($file in Get-DesktopConfigs) {
        & $venvPy $merge $file $venvPy $(if ($Remove) { "1" } else { "0" })
        if ($LASTEXITCODE -ne 0) {
            if ($Remove) { Write-Warning "Could not update $file" } else { Stop-Setup "Could not update $file (is it valid JSON? fix or delete it)." }
        } else { Write-Host "  $file" }
    }
}

if ($RemoveDesktop) {   # uninstall step: nothing else
    Set-DesktopConfig -Remove
    exit 0
}

# ---- 0. questions (double-click) -------------------------------------------------------------------------------
if ($Ask) {
    Write-Host "Solid Edge MCP server - setup" -ForegroundColor Cyan
    Write-Host "Installs everything for this Windows user only (no admin rights). Safe to run again to update."
    Write-Host ""
    $default = if ($Workspace) { $Workspace } else { Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Solid Edge Claude" }
    Write-Host "Design workspace = the folder you work in with Claude (your rules and skills go there)."
    if ([Console]::IsInputRedirected) {   # scripted run: typed answer
        $answer = Read-Host "  Folder [Enter = $default]"
        $Workspace = if ($answer.Trim()) { $answer.Trim().Trim('"') } else { $default }
    } else {
        Write-Host "  Choose it in the window that opens (Cancel = $default)."
        $picked = Select-Workspace $default
        $Workspace = if ($picked) { $picked } else { $default }
    }
    Write-Host "  Workspace: $Workspace"
    Write-Host ""
    Write-Host "Chat panel inside Solid Edge (optional; needs the .NET SDK and Solid Edge closed)."
    $AddIn = (Read-Host "  Install the chat panel? [y/N]").Trim() -match '^(y|yes)$'
    Write-Host ""
    Write-Host "Claude desktop app (optional; works with a free Claude account, chat in its own window)."
    $Desktop = (Read-Host "  Use the server in the Claude desktop app too? [y/N]").Trim() -match '^(y|yes)$'
}

# ---- 1. prerequisites ------------------------------------------------------------------------------------------
Write-Step "Checking prerequisites"
if ($bundled) {
    Write-Host "  Python: private copy, $bundledPy"
} else {
    $py = Find-Python
    if (-not $py) {
        Write-Host "  Python 3.11 or newer not found."
        Install-Python
        $py = Find-Python
        if (-not $py) { Stop-Setup "Python was installed but can't be found. Close this window and run Install.cmd again." }
    }
    Write-Host "  Python: $py"
}
$seVersions = @(Get-ChildItem "HKLM:\SOFTWARE\Siemens\Solid Edge", "HKCU:\Software\Siemens\Solid Edge" -ErrorAction SilentlyContinue |
    Where-Object { $_.PSChildName -match '^Version (\d{3})$' } | ForEach-Object { 1800 + [int]$Matches[1] } | Sort-Object -Unique -Descending)
if ($seVersions) { Write-Host "  Solid Edge: found $($seVersions -join ', ') (the server uses $($seVersions[0]); set SE_MCP_SE_VERSION to pick another)" }
else { Write-Warning "Solid Edge not found for this user. The server only attaches to a running Solid Edge (2025 or later)." }

if ($bundled) {
    # ---- 2+3. self-check of the private Python (no downloads, no tests shipped) -------------------------------
    Write-Step "Checking the server"
    $check = "import asyncio, win32com.client, solid_edge_mcp; from solid_edge_mcp.server import mcp; " +
             "print(solid_edge_mcp.__version__, len(asyncio.run(mcp.list_tools())))"
    $out = & $venvPy -s -c $check
    if ($LASTEXITCODE -ne 0) { Stop-Setup "The server doesn't start (see the error above)." }
    $ver, $count = "$out".Split(" ")
    Write-Host "  solid-edge-mcp $ver ready, $count tools"
} else {
# ---- 2. server venv --------------------------------------------------------------------------------------------
Write-Step "Installing the server into solid-edge-mcp\.venv"
if (-not (Test-Path $venvPy)) {
    & $py -m venv (Join-Path $server ".venv")
    if ($LASTEXITCODE -ne 0) { Stop-Setup "Could not create the virtual environment." }
}
$pipCheck = "import pip; print(tuple(int(x) for x in pip.__version__.split('.')[:2]) >= (24, 2))"
& $venvPy -m pip install --quiet --upgrade pip 2>$null
# An unreachable index is NOT an error for pip here (pip is already installed), so check the version instead
if ((& $venvPy -c $pipCheck) -ne "True") {
    Write-Host "  pip could not reach the package index (SSL-inspecting proxy?). Retrying with the Windows certificates..."
    $pem = Join-Path $env:TEMP "se_mcp_windows_ca.pem"
    Export-WindowsCerts $pem
    & $venvPy -m pip install --quiet --cert $pem --upgrade pip
    if ((& $venvPy -c $pipCheck) -ne "True") { Stop-Setup "pip upgrade failed even with the Windows certificates (see the error above)." }
}
# pip 24.2+ uses the Windows certificate store itself, so the normal install works from here on
& $venvPy -m pip install --quiet -e ($server + "[dev]")
if ($LASTEXITCODE -ne 0) { Stop-Setup "Installing the server failed (see the error above)." }
$ver = & $venvPy -c "import solid_edge_mcp; print(solid_edge_mcp.__version__)"
Write-Host "  solid-edge-mcp $ver installed"

# ---- 3. unit tests ---------------------------------------------------------------------------------------------
if (-not $SkipTests) {
    Write-Step "Unit tests (no Solid Edge needed)"
    Push-Location $server
    & $venvPy -m pytest -q
    $rc = $LASTEXITCODE
    Pop-Location
    if ($rc -ne 0) { Stop-Setup "Unit tests failed." }
}
}   # end of the project-copy (venv) branch

# ---- 4. register with Claude Code ------------------------------------------------------------------------------
Write-Step "Registering the server with Claude Code (.mcp.json)"
Set-McpJson $root
if ($Workspace) {
    if (-not (Test-Path $Workspace)) { New-Item -ItemType Directory -Force $Workspace | Out-Null }
    $Workspace = (Resolve-Path $Workspace).Path
    Set-McpJson $Workspace
}

# ---- 5. chat panel add-in --------------------------------------------------------------------------------------
if ($AddIn) {
    Write-Step "Registering the Solid Edge chat panel"
    if (Get-Process Edge -ErrorAction SilentlyContinue) { Stop-Setup "Solid Edge is running: close it, then run again." }
    # Build it when the source and the .NET SDK are here (developer PC); the .exe installer ships it prebuilt
    $csproj = Join-Path $root "addin\SeChatAddIn\SeChatAddIn.csproj"
    $prebuilt = Join-Path $root "addin\SeChatAddIn\bin\Release\net48\SeChatAddIn.dll"
    if ((Test-Path $csproj) -and (Get-Command dotnet -ErrorAction SilentlyContinue)) {
        & dotnet build $csproj -c Release -nologo -v q
        if ($LASTEXITCODE -ne 0) { Stop-Setup "Building the add-in failed (see the error above)." }
    } elseif (Test-Path $prebuilt) {
        Write-Host "  Using the prebuilt chat panel."
    } else {
        Stop-Setup ".NET SDK not found: install a current SDK from https://dotnet.microsoft.com/download, then run again."
    }
    $reg = Join-Path $root "addin\register.ps1"
    try { if ($Workspace) { & $reg -Workspace $Workspace } else { & $reg } }
    catch { Stop-Setup "Registering the add-in failed: $_" }
    $claude = Join-Path $env:USERPROFILE ".local\bin\claude.exe"
    $ext = Get-ChildItem (Join-Path $env:USERPROFILE ".vscode\extensions") -Filter "anthropic.claude-code-*" -Directory -ErrorAction SilentlyContinue
    if (-not (Test-Path $claude) -and -not $ext) {
        Write-Warning "Claude Code not found. The panel needs it: install Claude Code (or its VS Code extension) and sign in."
    }
}

# ---- 6. Claude desktop app -------------------------------------------------------------------------------------
if ($Desktop) {
    Write-Step "Registering the server with the Claude desktop app"
    Set-DesktopConfig
}

# ---- done ------------------------------------------------------------------------------------------------------
Write-Step "Done. Next:"
Write-Host "  - Start Solid Edge (the server attaches to the running session; it never starts Solid Edge)."
Write-Host "  - Claude Code: open $(if ($Workspace) { $Workspace } else { $root }) and approve the 'solid-edge' server when asked (or run /mcp)."
if ($Desktop) { Write-Host "  - Claude desktop app: quit it from the tray icon and start it again; 'solid-edge' is then in its tools." }
else { Write-Host "  - Claude desktop app (free accounts too): run this setup again with the desktop option, then restart the app." }
if ($AddIn) { Write-Host "  - Chat panel: start Solid Edge, sign in with your Claude login in the panel, ask 'What Solid Edge session is open?'." }
if ($LogFile) { Stop-Transcript | Out-Null }
exit 0

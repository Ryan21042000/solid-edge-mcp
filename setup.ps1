<#
.SYNOPSIS
  One-time setup of the Solid Edge MCP server on this PC, and optionally the chat panel inside Solid Edge.

.DESCRIPTION
  1. Finds Python 3.11+ and checks for Solid Edge 2025 or later (warning only).
  2. Creates solid-edge-mcp\.venv and installs the server (editable) with pytest. Behind an SSL-inspecting proxy,
     pip is bootstrapped once with the Windows certificate store (SSL checks are never disabled).
  3. Runs the unit tests (they don't need Solid Edge).
  4. Registers the server with Claude Code: writes or merges .mcp.json in this repo and in -Workspace.
  5. -AddIn: builds the chat panel add-in (.NET SDK) and registers it for this user only (no admin rights).
     Solid Edge must be closed for this step.
  Safe to run again: it reuses the venv and only adds / updates the "solid-edge" entry in .mcp.json files.

.PARAMETER Workspace
  The folder you design in with Claude (your CLAUDE.md rules and .claude\skills live there). It gets a .mcp.json,
  and the chat panel's Claude runs in it. Created if missing.

.EXAMPLE
  .\setup.ps1                                   # server only, registered for this repo
.EXAMPLE
  .\setup.ps1 -Workspace "D:\Design Work" -AddIn  # server + chat panel working in D:\Design Work
#>
param(
    [string]$Workspace = "",
    [switch]$AddIn,
    [switch]$SkipTests
)
# Native tools (python, pip, dotnet) write progress to stderr; failures are caught through $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
$root = $PSScriptRoot
$server = Join-Path $root "solid-edge-mcp"
$venvPy = Join-Path $server ".venv\Scripts\python.exe"

function Write-Step([string]$msg) { Write-Host ""; Write-Host "== $msg" -ForegroundColor Cyan }
function Stop-Setup([string]$msg) { Write-Host "SETUP STOPPED: $msg" -ForegroundColor Red; exit 1 }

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
cfg.setdefault("mcpServers", {})["solid-edge"] = {"type": "stdio", "command": exe, "args": ["-m", "solid_edge_mcp"]}
f.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
'@ | Set-Content -Encoding ascii $merge
    & $venvPy $merge $file $venvPy
    if ($LASTEXITCODE -ne 0) { Stop-Setup "Could not update $file (is it valid JSON? fix or delete it)." }
    Write-Host "  $file"
}

# ---- 1. prerequisites ------------------------------------------------------------------------------------------
Write-Step "Checking prerequisites"
$py = Find-Python
if (-not $py) { Stop-Setup "Python 3.11 or newer not found. Install it from python.org (per-user install), then run again." }
Write-Host "  Python: $py"
$seVersions = @(Get-ChildItem "HKLM:\SOFTWARE\Siemens\Solid Edge", "HKCU:\Software\Siemens\Solid Edge" -ErrorAction SilentlyContinue |
    Where-Object { $_.PSChildName -match '^Version (\d{3})$' } | ForEach-Object { 1800 + [int]$Matches[1] } | Sort-Object -Unique -Descending)
if ($seVersions) { Write-Host "  Solid Edge: found $($seVersions -join ', ') (the server uses $($seVersions[0]); set SE_MCP_SE_VERSION to pick another)" }
else { Write-Warning "Solid Edge not found for this user. The server only attaches to a running Solid Edge (2025 or later)." }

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
    Write-Step "Building and registering the Solid Edge chat panel"
    if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
        Stop-Setup ".NET SDK not found: install a current SDK from https://dotnet.microsoft.com/download, then run again."
    }
    if (Get-Process Edge -ErrorAction SilentlyContinue) { Stop-Setup "Solid Edge is running: close it, then run again." }
    & dotnet build (Join-Path $root "addin\SeChatAddIn\SeChatAddIn.csproj") -c Release -nologo -v q
    if ($LASTEXITCODE -ne 0) { Stop-Setup "Building the add-in failed (see the error above)." }
    $reg = Join-Path $root "addin\register.ps1"
    try { if ($Workspace) { & $reg -Workspace $Workspace } else { & $reg } }
    catch { Stop-Setup "Registering the add-in failed: $_" }
    $claude = Join-Path $env:USERPROFILE ".local\bin\claude.exe"
    $ext = Get-ChildItem (Join-Path $env:USERPROFILE ".vscode\extensions") -Filter "anthropic.claude-code-*" -Directory -ErrorAction SilentlyContinue
    if (-not (Test-Path $claude) -and -not $ext) {
        Write-Warning "Claude Code not found. The panel needs it: install Claude Code (or its VS Code extension) and sign in."
    }
}

# ---- done ------------------------------------------------------------------------------------------------------
Write-Step "Done. Next:"
Write-Host "  - Start Solid Edge (the server attaches to the running session; it never starts Solid Edge)."
Write-Host "  - Claude Code: open $(if ($Workspace) { $Workspace } else { $root }) and approve the 'solid-edge' server when asked (or run /mcp)."
Write-Host "  - Claude desktop app: add the same 'solid-edge' entry to %APPDATA%\Claude\claude_desktop_config.json, then quit and restart it."
if ($AddIn) { Write-Host "  - Chat panel: start Solid Edge, sign in with your Claude login in the panel, ask 'What Solid Edge session is open?'." }

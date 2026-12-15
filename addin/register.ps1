# Register the Solid Edge chat add-in for THIS USER only (HKCU, no admin). Close Solid Edge first.
# Copies the built dll to C:\SE_AddIn (the dll path must have no spaces) and writes the COM + Solid Edge add-in keys
# the way Solid Edge's own add-ins are registered (Implemented Category = Solid Edge AddIn, Environment Categories).
# -Workspace <folder>: the design workspace the panel's Claude runs in (its .mcp.json starts the solid-edge server,
# its CLAUDE.md + .claude\skills are the user's rules and skills). Saved in %LOCALAPPDATA%\SolidEdgeMCP\
# panel_workspace.txt; omit it to keep the saved one (default when none: Documents\Solid Edge Claude).
# Undo: unregister.ps1
param([string]$Config = "Release", [string]$Workspace = "")
$ErrorActionPreference = "Stop"
$dataDir = Join-Path $env:LOCALAPPDATA "SolidEdgeMCP"
$wsFile = Join-Path $dataDir "panel_workspace.txt"
if ($Workspace) {
    if (-not (Test-Path $Workspace -PathType Container)) { throw "Workspace folder not found: $Workspace" }
    $Workspace = (Resolve-Path $Workspace).Path
    New-Item -ItemType Directory -Force $dataDir | Out-Null
    [IO.File]::WriteAllText($wsFile, $Workspace, (New-Object Text.UTF8Encoding($false)))
    "Panel workspace: $Workspace"
} elseif (Test-Path $wsFile) {
    $Workspace = (Get-Content $wsFile -Raw).Trim()
    "Panel workspace (saved): $Workspace"
} else {
    $Workspace = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Solid Edge Claude"
    "Panel workspace (default, pass -Workspace to choose): $Workspace"
}
if (-not (Test-Path (Join-Path $Workspace ".mcp.json"))) {
    Write-Warning "No .mcp.json in $Workspace : the panel's Claude won't find the solid-edge server. Run Install.cmd and pick this folder first."
}
$clsid = "{6D2C9E41-8B3A-4F7E-9C15-2A7B5E0D4C93}"
$progId = "SeChatAddIn.AddIn"
$dest = "C:\SE_AddIn"
$src = Join-Path $PSScriptRoot "SeChatAddIn\bin\$Config\net48\SeChatAddIn.dll"
New-Item -ItemType Directory -Force $dest | Out-Null
$target = Join-Path $dest "SeChatAddIn.dll"
if (Test-Path $target) {   # loaded by a running Solid Edge = locked: close Solid Edge first
    try { $fs = [IO.File]::Open($target, 'Open', 'ReadWrite', 'None'); $fs.Close() }
    catch { throw "C:\SE_AddIn\SeChatAddIn.dll is in use (Solid Edge has it loaded): close Solid Edge first." }
}
Copy-Item $src $dest -Force
Copy-Item (Join-Path (Split-Path $src) "SeChatToggle.exe") $dest -Force   # 0.14.0: macro for the floating window
# 0.6.0 web panel: the WebView2 dlls next to ours (resolved by AddIn.AssemblyResolve) + the native loader
$bin = Split-Path $src
foreach ($f in "Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll") { Copy-Item (Join-Path $bin $f) $dest -Force }
Copy-Item (Join-Path $bin "runtimes/win-x64/native/WebView2Loader.dll") $dest -Force
$dll = Join-Path $dest "SeChatAddIn.dll"
$ver = (Get-Item $dll).VersionInfo.FileVersion
$asm = "SeChatAddIn, Version=$ver, Culture=neutral, PublicKeyToken=null"

$root = "HKCU:\Software\Classes\CLSID\$clsid"
New-Item -Force $root | Out-Null
Set-ItemProperty $root "(default)" $progId
Set-ItemProperty $root "AutoConnect" 1 -Type DWord
Set-ItemProperty $root "409" "Solid Edge Helper Agent"
$inproc = "$root\InprocServer32"
New-Item -Force $inproc | Out-Null
Set-ItemProperty $inproc "(default)" "mscoree.dll"
Set-ItemProperty $inproc "ThreadingModel" "Both"
Set-ItemProperty $inproc "Class" "SeChatAddIn.AddIn"
Set-ItemProperty $inproc "Assembly" $asm
Set-ItemProperty $inproc "RuntimeVersion" "v4.0.30319"
Set-ItemProperty $inproc "CodeBase" ("file:///" + $dll.Replace("\", "/"))
New-Item -Force "$root\ProgId" | Out-Null
Set-ItemProperty "$root\ProgId" "(default)" $progId
New-Item -Force "$root\Summary" | Out-Null
Set-ItemProperty "$root\Summary" "409" "Solid Edge Helper Agent - Claude chat panel for Solid Edge"
New-Item -Force "$root\Implemented Categories\{26B1D2D1-2B03-11D2-B589-080036E8B802}" | Out-Null   # Solid Edge AddIn
New-Item -Force "$root\Implemented Categories\{62C8FE65-4EBB-45E7-B440-6E39B2CDBF29}" | Out-Null   # .NET category
# environments, as Solid Edge's own 3D Print add-in lists them (part / assembly / draft / synchronous ...)
foreach ($env in "{26618395-09D6-11D1-BA07-080036230602}", "{26618396-09D6-11D1-BA07-080036230602}",
                 "{26618398-09D6-11D1-BA07-080036230602}", "{2C3C2A72-3A4A-471D-98B5-E3A8CFA4A2BF}",
                 "{9CBF2809-FF80-4DBC-98F2-B82DABF3530F}", "{D9B0BB85-3A6C-4086-A0BB-88A1AAD57A58}") {
    New-Item -Force "$root\Environment Categories\$env" | Out-Null
}
New-Item -Force "HKCU:\Software\Classes\$progId\CLSID" | Out-Null
Set-ItemProperty "HKCU:\Software\Classes\$progId\CLSID" "(default)" $clsid
"Registered $progId $clsid -> $dll ($asm)"
# 0.14.0: the floating-window button on the start screen Quick Access Toolbar (skipped while Solid Edge runs)
try { & (Join-Path $PSScriptRoot "qat_button.ps1") } catch { Write-Warning "Toolbar button not added: $_" }

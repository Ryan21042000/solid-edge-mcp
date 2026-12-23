# Uninstall step of the .exe: take out what setup.ps1 registered for each person. The uninstaller runs as an
# administrator, possibly another account, so it goes through every SIGNED-IN user (their registry is loaded).
# Removed: the chat panel's registration and toolbar button, the "solid-edge" entry in the Claude desktop app's settings.
# Kept: workspaces (skills, rules, .mcp.json) and %LOCALAPPDATA%\SolidEdgeMCP. -Sid: only that user (tests).
param([string]$Sid = "", [switch]$WhatIf)
$clsid = "{6D2C9E41-8B3A-4F7E-9C15-2A7B5E0D4C93}"
$progId = "SeChatAddIn.AddIn"
$addin = Join-Path (Split-Path $PSScriptRoot -Parent) "addin"
$users = @(Get-ChildItem "Registry::HKEY_USERS" -ErrorAction SilentlyContinue |
    Where-Object { $_.PSChildName -match '^S-1-(5-21|12-1)-[\d-]+$' } | ForEach-Object { $_.PSChildName })
if ($Sid) { $users = @($users | Where-Object { $_ -eq $Sid }) }
foreach ($u in $users) {
    $home_ = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\$u" -ErrorAction SilentlyContinue).ProfileImagePath
    $keys = @("Registry::HKEY_USERS\${u}_Classes\CLSID\$clsid", "Registry::HKEY_USERS\${u}_Classes\$progId")
    $keys += @(Get-ChildItem "Registry::HKEY_USERS\$u\Software\Siemens\Solid Edge" -ErrorAction SilentlyContinue |
        Where-Object { $_.PSChildName -like "Version *" } | ForEach-Object { "$($_.PSPath)\AddIns\$clsid" })
    foreach ($k in $keys) {
        if (Test-Path -LiteralPath $k) { "$home_ : remove $k"; if (-not $WhatIf) { Remove-Item -LiteralPath $k -Recurse -Force } }
    }
    if (-not $home_ -or -not (Test-Path $home_)) { continue }
    foreach ($f in @(Get-ChildItem (Join-Path $home_ "AppData\Roaming\Siemens\Solid Edge\Version *\Customization\*\*-QATCustom.xml") -ErrorAction SilentlyContinue)) {
        "$home_ : toolbar button in $($f.Name)"
        if (-not $WhatIf) { try { & (Join-Path $addin "qat_button.ps1") -Remove -QatFile $f.FullName } catch { Write-Warning "$_" } }
    }
    "$home_ : desktop app entry"
    if (-not $WhatIf) {
        $env:APPDATA = Join-Path $home_ "AppData\Roaming"      # setup.ps1 finds the settings through these
        $env:LOCALAPPDATA = Join-Path $home_ "AppData\Local"
        & (Join-Path $PSScriptRoot "setup.ps1") -RemoveDesktop
    }
}

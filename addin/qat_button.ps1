# Adds (or with -Remove takes away) the chat panel's floating-window button (SeChatToggle.exe, a "Run Macro" button)
# on Solid Edge's Quick Access Toolbar of the START SCREEN (environment "Application"), in the user's ACTIVE theme.
# Close Solid Edge first: it rewrites these files when it closes.
# Where (found 2026-12-15, Solid Edge 2026): active theme = HKCU\Software\Siemens\Solid Edge\Version <n>\PrefSets\
# CustomizationOptions "Active Theme"; its toolbar = %APPDATA%\Siemens\Solid Edge\Version <n>\Customization\<theme>\
# <theme>-QATCustom.xml. The control written is the one Solid Edge itself saves for a macro added by hand.
# Safe by design: changes nothing when the button is already there, or when the theme has no start-screen toolbar
# list yet (writing one would replace the default buttons) - then it says to add the button by hand.
# First change: a copy of the file is kept as <file>.before-sechat. -QatFile: work on that file only (tests).
param([switch]$Remove, [string]$Exe = "C:\SE_AddIn\SeChatToggle.exe", [string]$QatFile = "")
$ErrorActionPreference = "Stop"
$enc = New-Object Text.UTF8Encoding($false)
$mine = '<Control [^>]*Parameter="[^"]*SeChatToggle\.exe"[^>]*/>'

function Get-QatFiles {
    if ($QatFile) { return @($QatFile) }
    $root = "HKCU:\Software\Siemens\Solid Edge"
    $out = @()
    foreach ($v in @(Get-ChildItem $root -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -like "Version *" })) {
        $theme = (Get-ItemProperty "$($v.PSPath)\PrefSets\CustomizationOptions" -ErrorAction SilentlyContinue)."Active Theme"
        if (-not $theme) { continue }
        $f = Join-Path $env:APPDATA "Siemens\Solid Edge\$($v.PSChildName)\Customization\$theme\$theme-QATCustom.xml"
        if (Test-Path $f) { $out += $f } else { "Solid Edge $($v.PSChildName): theme '$theme' has no toolbar file yet; add the button by hand." | Write-Output }
    }
    return $out
}

if (-not $QatFile -and (Get-Process Edge -ErrorAction SilentlyContinue)) {
    "Toolbar button: skipped, Solid Edge is running (close it and run addin\qat_button.ps1)."
    return
}
foreach ($f in @(Get-QatFiles)) {
    if (-not ($f -like "*.xml")) { $f; continue }   # a message from Get-QatFiles
    $text = [IO.File]::ReadAllText($f, $enc)
    if ($Remove) {
        $new = [regex]::Replace($text, $mine, "")
        if ($new -ne $text) { [IO.File]::WriteAllText($f, $new, $enc); "Toolbar button removed: $f" }
        continue
    }
    if ([regex]::IsMatch($text, $mine)) { "Toolbar button already there: $f"; continue }
    $start = $text.IndexOf('<Environment Name="Application"')
    $end = if ($start -ge 0) { $text.IndexOf('</Environment>', $start) } else { -1 }
    $at = if ($start -ge 0) { $text.IndexOf('</QuickAccessControls>', $start) } else { -1 }
    if ($at -lt 0 -or $at -gt $end) {
        "Toolbar button: the start-screen toolbar of this theme is not customized yet, add the button by hand ($f)."
        continue
    }
    # a free macro command id (Solid Edge numbers macro buttons from 62000) across the theme's files
    $ids = @(62000)
    foreach ($g in Get-ChildItem (Split-Path $f) -Filter "*.xml") {
        foreach ($m in [regex]::Matches([IO.File]::ReadAllText($g.FullName, $enc), 'Id="(62\d{3})"')) { $ids += [int]$m.Groups[1].Value }
    }
    $id = ($ids | Measure-Object -Maximum).Maximum + 1
    $param = $Exe.Replace("\", "\\")                 # Solid Edge writes the path with doubled backslashes here
    $tag = "{" + [guid]::NewGuid().ToString().ToUpper() + "}"
    $name = Split-Path $Exe -Leaf
    $ctl = "<Control Class=""SECXTPControlButton"" Id=""$id"" BeginGroup=""1"" Tag=""922"" Caption=""$name"" " +
           "TooltipText=""$name"" DescriptionText=""Run Macro"" Parameter=""$param"" Style=""2"" Width=""0"" Height=""0"" " +
           "Addin_CmdID=""-1"" Addin_CLSID="""" SECXTPControlExtension_ButtonCookie=""0"" SECXTPControlExtension_ButtonFlag=""0"" " +
           "SECXTPControlExtension_HelpFileName="""" SECXTPControlExtension_Parameter="""" SECXTPControlExtension_Tag=""$tag"" " +
           "SECXTPControlExtension_CustomImageIndex=""-1"" SECXTPControlExtension_ImageFilename="""" SECXTPControlExtension_CustomEncodedBitmap=""""/>"
    $bak = "$f.before-sechat"
    if (-not (Test-Path $bak)) { Copy-Item $f $bak }
    [IO.File]::WriteAllText($f, $text.Insert($at, $ctl), $enc)
    "Toolbar button added to the start screen: $f"
}

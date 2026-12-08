# Build dist\SolidEdgeMCP-Setup-<version>.exe (developer PC only; needs Inno Setup 6 or 7 and the .NET SDK).
#   powershell -ExecutionPolicy Bypass -File installer\build_exe.ps1
# 1. Version from solid-edge-mcp\pyproject.toml.
# 2. The Python installer it bundles (installer\python-3.11.9-amd64.exe; downloaded once, signature checked).
# 3. Builds the chat panel (Release) so the exe ships it prebuilt.
# 4. Runs the unit tests, then compiles installer\SolidEdgeMCP.iss with Inno Setup's ISCC.
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$root = Split-Path $here -Parent

function Find-Iscc {
    $keys = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*",
            "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*",
            "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*"
    foreach ($app in Get-ItemProperty $keys -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like "Inno Setup*" }) {
        $exe = Join-Path $app.InstallLocation "ISCC.exe"
        if (Test-Path $exe) { return $exe }
    }
    throw "Inno Setup not found: install it from https://jrsoftware.org/isdl.php"
}

# 1. version
$version = (Select-String (Join-Path $root "solid-edge-mcp\pyproject.toml") -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
Write-Host "== Solid Edge MCP $version"

# 2. bundled Python installer
$pyName = "python-3.11.9-amd64.exe"
$pyExe = Join-Path $here $pyName
if (-not (Test-Path $pyExe)) {
    Write-Host "== Downloading $pyName"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest "https://www.python.org/ftp/python/3.11.9/$pyName" -OutFile $pyExe -UseBasicParsing
}
$sig = Get-AuthenticodeSignature $pyExe
if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Python Software Foundation") {
    throw "$pyExe is not a validly signed Python installer ($($sig.Status)): delete it and run again."
}

# 3. chat panel, prebuilt
Write-Host "== Building the chat panel"
& dotnet build (Join-Path $root "addin\SeChatAddIn\SeChatAddIn.csproj") -c Release -nologo -v q
if ($LASTEXITCODE -ne 0) { throw "Building the chat panel failed." }

# 4. unit tests, then the installer
Write-Host "== Unit tests"
$venvPy = Join-Path $root "solid-edge-mcp\.venv\Scripts\python.exe"
Push-Location (Join-Path $root "solid-edge-mcp")
try { & $venvPy -m pytest -q; if ($LASTEXITCODE -ne 0) { throw "Unit tests failed." } } finally { Pop-Location }

Write-Host "== Compiling the installer"
& (Find-Iscc) /Q "/DAppVersion=$version" (Join-Path $here "SolidEdgeMCP.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed (see above)." }
$out = Join-Path $root "dist\SolidEdgeMCP-Setup-$version.exe"
Write-Host ("== Done: {0} ({1:N1} MB)" -f $out, ((Get-Item $out).Length / 1MB))

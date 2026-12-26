# Build dist\SolidEdgeMCP-Setup-<version>.exe (developer PC only; needs Inno Setup 6 or 7, the .NET SDK and the
# project venv).   powershell -ExecutionPolicy Bypass -File installer\build_exe.ps1
# 1. Version from solid-edge-mcp\pyproject.toml; unit tests.
# 2. A PRIVATE Python for the exe: the python.org 3.11.9 embeddable build (python.exe / python311.dll signature
#    checked) in build\bundle\python, with the server + mcp + pywin32 (+ pypdfium2 / pillow / numpy for the
#    user's drawing scripts) installed into its Lib\site-packages. The
#    installed PC then needs no Python and downloads nothing.
# 3. Builds the chat panel (Release) so the exe ships it prebuilt.
# 4. Compiles installer\SolidEdgeMCP.iss with Inno Setup's ISCC.
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$root = Split-Path $here -Parent
$devPy = Join-Path $root "solid-edge-mcp\.venv\Scripts\python.exe"
$PyVersion = "3.11.9"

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

# 1. version + unit tests
$version = (Select-String (Join-Path $root "solid-edge-mcp\pyproject.toml") -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
Write-Host "== Solid Edge MCP $version"
Write-Host "== Unit tests"
Push-Location (Join-Path $root "solid-edge-mcp")
try { & $devPy -m pytest -q; if ($LASTEXITCODE -ne 0) { throw "Unit tests failed." } } finally { Pop-Location }

# 2. private Python
Write-Host "== Private Python $PyVersion + server"
$zip = Join-Path $here "python-$PyVersion-embed-amd64.zip"   # cached next to this script (not in git)
if (-not (Test-Path $zip)) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-embed-amd64.zip" -OutFile $zip -UseBasicParsing
}
$bundle = Join-Path $root "build\bundle"
$py = Join-Path $bundle "python"
if (Test-Path $bundle) { Remove-Item $bundle -Recurse -Force }
Expand-Archive $zip $py
foreach ($f in "python.exe", "python311.dll") {
    $sig = Get-AuthenticodeSignature (Join-Path $py $f)
    if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Python Software Foundation") {
        throw "$f in $zip is not validly signed ($($sig.Status)): delete the zip and run again."
    }
}
# The embeddable build ignores PYTHONPATH and site-packages unless its ._pth file lists them. "import site"
# processes the .pth files there (pywin32 adds its folders and DLLs that way).
$pth = "python311.zip`r`n.`r`nLib\site-packages`r`n`r`n# site.main(): runs the .pth files in Lib\site-packages (pywin32 needs them)`r`nimport site`r`n"
[IO.File]::WriteAllText((Join-Path $py "python311._pth"), $pth)
# Same Python minor version (3.11) as the project venv, so its pip installs matching packages (cp311, win_amd64)
& $devPy -m pip install --quiet --target (Join-Path $py "Lib\site-packages") (Join-Path $root "solid-edge-mcp")
if ($LASTEXITCODE -ne 0) { throw "Installing the server into the private Python failed." }
# PDF / drawing libraries for the USER'S workspace scripts (e.g. a skill's drawing reader; user 2026-12-08). The
# server never imports them; they ride along so every PC has one Python that can read drawings:
# <program folder>\python\python.exe -I <script>. Pinned to the versions tested here.
$DrawingLibs = "pypdfium2==5.15.0", "pillow==12.2.0", "numpy==2.4.6"
# pip warns on stderr that site-packages\bin already exists (from the first install): harmless, but Windows
# PowerShell 5.1 turns native stderr into a terminating error under "Stop" - judge pip by its exit code only.
$eap = $ErrorActionPreference; $ErrorActionPreference = "Continue"
& $devPy -m pip install --quiet --target (Join-Path $py "Lib\site-packages") @DrawingLibs 2>&1 | Out-Host
$ErrorActionPreference = $eap
if ($LASTEXITCODE -ne 0) { throw "Installing the drawing libraries into the private Python failed." }
# pywin32 parts the server never uses: the help file, the Pythonwin IDE, demos and tests
$site = Join-Path $py "Lib\site-packages"
foreach ($p in "PyWin32.chm", "pythonwin", "win32\Demos", "win32\test", "win32com\demos", "win32com\test") {
    $full = Join-Path $site $p
    if (Test-Path $full) { Remove-Item $full -Recurse -Force }
}
Get-ChildItem (Join-Path $site "win32comext") -Directory -Recurse | Where-Object { $_.Name -in "demos", "test" } |
    Remove-Item -Recurse -Force
# Self-check with the private Python alone: imports, COM, all tools registered
$check = "import asyncio, win32com.client, solid_edge_mcp; from solid_edge_mcp.server import mcp; " +
         "print(solid_edge_mcp.__version__, len(asyncio.run(mcp.list_tools())))"
$out = & (Join-Path $py "python.exe") -s -c $check
if ($LASTEXITCODE -ne 0) { throw "The private Python can't start the server (see above)." }
& (Join-Path $py "python.exe") -I -c "import pypdfium2, PIL.Image, numpy"
if ($LASTEXITCODE -ne 0) { throw "The private Python can't import the drawing libraries (see above)." }
Write-Host ("  {0}: {1:N1} MB" -f "$out tools", ((Get-ChildItem $py -Recurse -File | Measure-Object Length -Sum).Sum / 1MB))

# 2b. the design skills and rules, as setup.ps1 puts them into each user's workspace
Write-Host "== Design skills"
& $devPy (Join-Path $here "workspace_setup.py") stage --source (Join-Path $root "skills") --out (Join-Path $bundle "workspace")
if ($LASTEXITCODE -ne 0) { throw "Collecting the design skills failed." }

# 3. chat panel, prebuilt
Write-Host "== Building the chat panel"
# the button program is built by SeChatAddIn but not restored by it: needed in a fresh checkout
& dotnet restore (Join-Path $root "addin\SeChatToggle\SeChatToggle.csproj") -nologo -v q
if ($LASTEXITCODE -ne 0) { throw "Restoring the button program failed." }
& dotnet build (Join-Path $root "addin\SeChatAddIn\SeChatAddIn.csproj") -c Release -nologo -v q
if ($LASTEXITCODE -ne 0) { throw "Building the chat panel failed." }

# 4. the installer
Write-Host "== Compiling the installer"
& (Find-Iscc) /Q "/DAppVersion=$version" (Join-Path $here "SolidEdgeMCP.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed (see above)." }
$out = Join-Path $root "dist\SolidEdgeMCP-Setup-$version.exe"
Write-Host ("== Done: {0} ({1:N1} MB)" -f $out, ((Get-Item $out).Length / 1MB))

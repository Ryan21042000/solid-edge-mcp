# Remove the per-user registration of the chat add-in (HKCU only). Close Solid Edge first.
$clsid = "{6D2C9E41-8B3A-4F7E-9C15-2A7B5E0D4C93}"
$progId = "SeChatAddIn.AddIn"
$seKeys = @(Get-ChildItem "HKCU:\Software\Siemens\Solid Edge" -ErrorAction SilentlyContinue |
    Where-Object { $_.PSChildName -like "Version *" } | ForEach-Object { "$($_.PSPath)\AddIns\$clsid" })   # any SE version
foreach ($k in @("HKCU:\Software\Classes\CLSID\$clsid", "HKCU:\Software\Classes\$progId") + $seKeys) {
    if (Test-Path $k) { Remove-Item $k -Recurse -Force; "removed $k" }
}
try { & (Join-Path $PSScriptRoot "qat_button.ps1") -Remove } catch { Write-Warning "Toolbar button not removed: $_" }
"Done. The dll in C:\SE_AddIn can be deleted when Solid Edge is closed."

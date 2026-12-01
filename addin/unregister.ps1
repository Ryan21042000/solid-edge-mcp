# Remove the per-user registration of the chat add-in (HKCU only). Close Solid Edge first.
$clsid = "{6D2C9E41-8B3A-4F7E-9C15-2A7B5E0D4C93}"
$progId = "SeChatAddIn.AddIn"
foreach ($k in "HKCU:\Software\Classes\CLSID\$clsid", "HKCU:\Software\Classes\$progId",
               "HKCU:\Software\Siemens\Solid Edge\Version 226\AddIns\$clsid") {
    if (Test-Path $k) { Remove-Item $k -Recurse -Force; "removed $k" }
}
"Done. The dll in C:\SE_AddIn can be deleted when Solid Edge is closed."

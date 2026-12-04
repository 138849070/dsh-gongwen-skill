$ErrorActionPreference = "SilentlyContinue"

function Get-DefaultRegValue {
    param([string]$Path)
    try { return (Get-ItemProperty -Path $Path -ErrorAction Stop).'(default)' } catch { return $null }
}

$officeExe = Get-DefaultRegValue 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE'
if (-not $officeExe) {
    $officeExe = Get-DefaultRegValue 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE'
}
$officeInstalled = [bool]($officeExe -and (Test-Path $officeExe))

$wpsProc = Get-Process wps -ErrorAction SilentlyContinue | Select-Object -First 1
$wpsExe = if ($wpsProc -and $wpsProc.Path) { $wpsProc.Path } else {
    $candidate = Get-ChildItem 'D:\WPS Office','C:\Program Files\WPS Office','C:\Program Files (x86)\WPS Office' -Filter wps.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($candidate) { $candidate.FullName } else { $null }
}
$wpsInstalled = [bool]($wpsExe -and (Test-Path $wpsExe))

$wordClsid = Get-DefaultRegValue 'Registry::HKEY_CLASSES_ROOT\Word.Application\CLSID'
$wordServer = $null
if ($wordClsid) {
    $wordServer = Get-DefaultRegValue ("Registry::HKEY_CLASSES_ROOT\CLSID\$wordClsid\LocalServer32")
}

$defaultDocx = Get-DefaultRegValue 'Registry::HKEY_CLASSES_ROOT\.docx'
$docxCommand = $null
if ($defaultDocx) {
    $docxCommand = Get-DefaultRegValue ("Registry::HKEY_CLASSES_ROOT\$defaultDocx\shell\open\command")
}

$officeVersion = if ($officeInstalled) { (Get-Item $officeExe).VersionInfo.ProductVersion } else { $null }
$wpsVersion = if ($wpsInstalled) { (Get-Item $wpsExe).VersionInfo.ProductVersion } else { $null }

$recommendation = if ($officeInstalled -and $wordServer -match 'WINWORD.EXE') {
    'office'
} elseif ($wpsInstalled) {
    'wps'
} else {
    'none'
}

[pscustomobject]@{
    office_installed = $officeInstalled
    office_exe = $officeExe
    office_version = $officeVersion
    wps_installed = $wpsInstalled
    wps_exe = $wpsExe
    wps_version = $wpsVersion
    word_application_com_server = $wordServer
    default_docx_handler = $defaultDocx
    default_docx_command = $docxCommand
    recommendation = $recommendation
} | ConvertTo-Json -Depth 4

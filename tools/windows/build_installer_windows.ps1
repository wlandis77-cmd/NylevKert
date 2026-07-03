[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

function Get-ProjectRoot {
    $scriptDir = Split-Path -Parent $PSCommandPath
    $root = Resolve-Path (Join-Path $scriptDir "..\..")
    if (-not (Test-Path (Join-Path $root "main.py"))) { throw "Could not locate project root from $scriptDir." }
    return $root.Path
}

$projectRoot = Get-ProjectRoot
Set-Location $projectRoot

$buildExeScript = Join-Path $projectRoot "tools\windows\build_exe_windows.ps1"
$issFile = Join-Path $projectRoot "tools\windows\NyelvKert.iss"

Write-Host "========================================"
Write-Host "Building NyelvKert installer"
Write-Host "========================================"

& $buildExeScript
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$isccCandidates = @(
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$iscc = $isccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    Write-Host ""
    Write-Host "Inno Setup compiler was not found."
    Write-Host "Install Inno Setup 6, then run this script again."
    Write-Host "Expected ISCC.exe in one of these locations:"
    $isccCandidates | ForEach-Object { Write-Host "  $_" }
    exit 1
}

Write-Host "Using Inno Setup compiler:"
Write-Host $iscc
& $iscc "/DProjectRoot=$projectRoot" $issFile
$installerExitCode = $LASTEXITCODE
if ($installerExitCode -ne 0) {
    Write-Host "Installer build failed. Copy the output above for debugging."
    exit $installerExitCode
}

$installerPath = Join-Path $projectRoot "installer_output\NyelvKert_Setup.exe"
Write-Host ""
Write-Host "Installer created:"
Write-Host "installer_output\NyelvKert_Setup.exe"
exit 0

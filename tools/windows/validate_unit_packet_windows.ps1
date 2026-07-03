[CmdletBinding()]
param(
    [string]$PacketPath = ""
)

$ErrorActionPreference = "Stop"

function Get-ProjectRoot {
    $scriptDir = Split-Path -Parent $PSCommandPath
    $root = Resolve-Path (Join-Path $scriptDir "..\..")
    if (-not (Test-Path (Join-Path $root "main.py"))) {
        throw "Could not locate project root from $scriptDir."
    }
    return $root.Path
}

$projectRoot = Get-ProjectRoot
Set-Location $projectRoot

Write-Host "========================================"
Write-Host "Validate NyelvKert Unit Packet"
Write-Host "========================================"
Write-Host ""

if ([string]::IsNullOrWhiteSpace($PacketPath)) {
    $PacketPath = Read-Host "Paste the full path to the unit packet file"
}

if ([string]::IsNullOrWhiteSpace($PacketPath) -or -not (Test-Path $PacketPath)) {
    Write-Host "Packet file was not found."
    exit 1
}

$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host ".venv\Scripts\python.exe was not found."
    Write-Host "Run Launch_NyelvKert.bat or setup first, then try again."
    exit 1
}

& $venvPython "tools\validate_unit_packet.py" $PacketPath
$exitCode = $LASTEXITCODE

Write-Host ""
if ($exitCode -eq 0) {
    Write-Host "Validation succeeded."
} else {
    Write-Host "Validation failed. Review the report above before importing."
}
exit $exitCode

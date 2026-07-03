[CmdletBinding()]
param(
    [string]$PacketPath = "",
    [switch]$DryRun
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
if ($DryRun) {
    Write-Host "Dry Run NyelvKert Unit Packet Import"
} else {
    Write-Host "Import NyelvKert Unit Packet"
}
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

$pythonArgs = @("tools\import_unit_packet.py", $PacketPath)
$pythonArgs += "--allow-overwrite"
if ($DryRun) {
    $pythonArgs += "--dry-run"
}

& $venvPython @pythonArgs
$exitCode = $LASTEXITCODE

Write-Host ""
if ($exitCode -eq 0) {
    if ($DryRun) {
        Write-Host "Dry-run import succeeded. No curriculum files were modified."
    } else {
        Write-Host "Import succeeded."
    }
} else {
    Write-Host "Import failed. Review the report above before trying again."
}
exit $exitCode

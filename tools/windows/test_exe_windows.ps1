[CmdletBinding()]
param(
    [switch]$SmokeTest
)

$ErrorActionPreference = "Stop"

function Get-ProjectRoot {
    $scriptDir = Split-Path -Parent $PSCommandPath
    $root = Resolve-Path (Join-Path $scriptDir "..\..")
    if (-not (Test-Path (Join-Path $root "main.py"))) { throw "Could not locate project root from $scriptDir." }
    return $root.Path
}

$projectRoot = Get-ProjectRoot
Set-Location $projectRoot

$exePath = Join-Path $projectRoot "dist\NyelvKert\NyelvKert.exe"

Write-Host "========================================"
Write-Host "Testing built NyelvKert executable"
Write-Host "========================================"

if (-not (Test-Path $exePath)) {
    Write-Host "dist\NyelvKert\NyelvKert.exe was not found."
    Write-Host "Run tools\windows\build_exe_windows.ps1 first."
    exit 1
}

Write-Host "Starting:"
Write-Host $exePath
Write-Host "If it crashes, copy everything in this window for debugging."
Write-Host ""

$argumentList = @()
if ($SmokeTest) { $argumentList += "--smoke-test" }
$process = Start-Process -FilePath $exePath -ArgumentList $argumentList -Wait -PassThru
$exitCode = $process.ExitCode
if ($exitCode -ne 0) {
    Write-Host ""
    Write-Host "NyelvKert.exe exited with code $exitCode."
    Write-Host "Copy everything above and send it for debugging."
    exit $exitCode
}

exit 0

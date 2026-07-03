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

$diagnosticsDir = Join-Path $projectRoot "diagnostics"
New-Item -ItemType Directory -Force -Path $diagnosticsDir | Out-Null
$reportPath = Join-Path $diagnosticsDir "latest_diagnostic_report.txt"
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"

if (Test-Path $venvPython) {
    & $venvPython main.py --diagnostic | Out-File -FilePath $reportPath -Encoding utf8
} else {
    $lines = @()
    $lines += "NyelvKert Diagnostic Report"
    $lines += "Timestamp: $(Get-Date -Format o)"
    $lines += "Project root: $projectRoot"
    $lines += "Windows version: $([System.Environment]::OSVersion.VersionString)"
    $lines += ""
    $lines += "py -0p:"
    $lines += (& py -0p 2>&1)
    $lines += ""
    $lines += "py -3.12 --version:"
    $lines += (& py -3.12 --version 2>&1)
    $lines += ""
    $lines += ".venv\Scripts\python.exe not found."
    $lines += "No secrets or database contents are included."
    $lines | Out-File -FilePath $reportPath -Encoding utf8
}

Write-Host "Diagnostic report created:"
Write-Host "diagnostics\latest_diagnostic_report.txt"
exit 0

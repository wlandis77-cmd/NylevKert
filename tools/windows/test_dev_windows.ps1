[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

function Get-ProjectRoot {
    $scriptDir = Split-Path -Parent $PSCommandPath
    $root = Resolve-Path (Join-Path $scriptDir "..\..")
    if (-not (Test-Path (Join-Path $root "main.py"))) { throw "Could not locate project root from $scriptDir." }
    return $root.Path
}

function Test-PythonModule {
    param([string]$Python, [string]$ModuleName)
    $oldPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Python -c "import $ModuleName" *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $oldPreference
    }
}

$projectRoot = Get-ProjectRoot
Set-Location $projectRoot

$setupScript = Join-Path $projectRoot "tools\windows\setup_dev_windows.ps1"
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"

Write-Host "========================================"
Write-Host "Running NyelvKert tests"
Write-Host "========================================"

if (-not (Test-Path $venvPython)) {
    Write-Host ".venv missing. Running setup with development requirements..."
    & $setupScript -WithDev
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

if (-not (Test-PythonModule -Python $venvPython -ModuleName "pytest")) {
    Write-Host "pytest is missing. Installing development requirements..."
    & $setupScript -WithDev
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host ""
Write-Host "Using Python from .venv..."
& $venvPython -m pytest
$testExitCode = $LASTEXITCODE

Write-Host ""
Write-Host "========================================"
if ($testExitCode -eq 0) { Write-Host "Tests passed." } else { Write-Host "Tests failed. Copy the output above for debugging." }
Write-Host "========================================"
exit $testExitCode

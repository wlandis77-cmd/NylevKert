[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

function Get-ProjectRoot {
    $scriptDir = Split-Path -Parent $PSCommandPath
    $root = Resolve-Path (Join-Path $scriptDir "..\..")
    if (-not (Test-Path (Join-Path $root "main.py"))) {
        throw "Could not locate project root from $scriptDir."
    }
    return $root.Path
}

function Get-VenvPythonVersion {
    param([string]$PythonPath)
    if (-not (Test-Path $PythonPath)) { return "" }
    $oldPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $version = & $PythonPath -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
        if ($LASTEXITCODE -eq 0) { return ($version | Select-Object -First 1).Trim() }
        return ""
    } catch {
        return ""
    } finally {
        $ErrorActionPreference = $oldPreference
    }
}

function Invoke-PythonLogged {
    param([string]$PythonPath, [string[]]$Arguments, [string]$LogPath)
    $oldPreference = $ErrorActionPreference
    $oldNativePreference = $null
    if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -Scope Global -ErrorAction SilentlyContinue) {
        $oldNativePreference = $global:PSNativeCommandUseErrorActionPreference
        $global:PSNativeCommandUseErrorActionPreference = $false
    }
    $ErrorActionPreference = "Continue"
    try {
        $output = & $PythonPath @Arguments 2>&1
        $exitCode = $LASTEXITCODE
        if ($output) { $output | ForEach-Object { Write-Host $_ } }
        if ($exitCode -ne 0) {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $LogPath) | Out-Null
            $output | Out-File -FilePath $LogPath -Encoding utf8
        }
    } finally {
        $ErrorActionPreference = $oldPreference
        if ($null -ne $oldNativePreference) {
            $global:PSNativeCommandUseErrorActionPreference = $oldNativePreference
        }
    }
    return $exitCode
}

$projectRoot = Get-ProjectRoot
Set-Location $projectRoot

$setupScript = Join-Path $projectRoot "tools\windows\setup_dev_windows.ps1"
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
$errorLog = Join-Path $projectRoot "diagnostics\last_run_error.log"

Write-Host "========================================"
Write-Host "Starting NyelvKert..."
Write-Host "========================================"
Write-Host "Project root: $projectRoot"
Write-Host ""

if (-not (Test-Path $venvPython)) {
    Write-Host ".venv\Scripts\python.exe was not found."
    Write-Host "Running setup first with Python 3.12..."
    & $setupScript
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$venvVersion = Get-VenvPythonVersion -PythonPath $venvPython
if ($venvVersion -and $venvVersion -ne "3.12") {
    Write-Host ".venv exists, but it uses Python $venvVersion."
    Write-Host "Recreating .venv with Python 3.12..."
    & $setupScript -Reinstall
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

if (-not (Test-Path $venvPython)) {
    Write-Host "Setup finished, but .venv\Scripts\python.exe is still missing."
    exit 1
}

Write-Host "Running smoke test before launch..."
$smokeExit = Invoke-PythonLogged -PythonPath $venvPython -Arguments @("main.py", "--smoke-test") -LogPath $errorLog
if ($smokeExit -ne 0) {
    Write-Host "Smoke test failed. The latest error was saved to diagnostics\last_run_error.log"
    exit $smokeExit
}

Write-Host ""
Write-Host "Using Python from .venv..."
Write-Host "If the app does not open, copy the error below."
Write-Host ""

$appExit = Invoke-PythonLogged -PythonPath $venvPython -Arguments @("main.py") -LogPath $errorLog
if ($appExit -ne 0) {
    Write-Host ""
    Write-Host "NyelvKert failed to start."
    Write-Host "The latest error was saved to diagnostics\last_run_error.log"
    Write-Host "Create a diagnostic report with Create_Diagnostic_Report.bat."
    exit $appExit
}

exit 0

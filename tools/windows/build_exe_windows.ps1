[CmdletBinding()]
param(
    [switch]$DebugConsole
)

$ErrorActionPreference = "Stop"

function Get-ProjectRoot {
    $scriptDir = Split-Path -Parent $PSCommandPath
    $root = Resolve-Path (Join-Path $scriptDir "..\..")
    if (-not (Test-Path (Join-Path $root "main.py"))) { throw "Could not locate project root from $scriptDir." }
    return $root.Path
}

function Invoke-Native {
    param([string]$Description, [string]$FilePath, [string[]]$Arguments)
    Write-Host ""
    Write-Host ">>> $Description"
    & $FilePath @Arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        Write-Host "Command failed: $FilePath $($Arguments -join ' ')"
        exit $exitCode
    }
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
Write-Host "Building NyelvKert executable"
Write-Host "========================================"

if (-not (Test-Path $venvPython)) {
    & $setupScript -WithBuild
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

if (-not (Test-PythonModule -Python $venvPython -ModuleName "PyInstaller")) {
    Invoke-Native -Description "Installing build requirements" -FilePath $venvPython -Arguments @("-m", "pip", "install", "-r", "requirements-build.txt")
}

$pyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onedir",
    "--name", "NyelvKert",
    "--icon", "app\assets\images\nyelvkert_logo.ico",
    "--add-data", "curriculum;curriculum",
    "--add-data", "data_static;data_static",
    "--add-data", "app\assets;app\assets",
    "--collect-data", "customtkinter",
    "--hidden-import", "customtkinter",
    "--hidden-import", "keyring",
    "--hidden-import", "rapidfuzz",
    "main.py"
)

if (-not $DebugConsole) {
    $insertAt = $pyInstallerArgs.Count - 1
    $pyInstallerArgs = $pyInstallerArgs[0..($insertAt - 1)] + @("--windowed") + $pyInstallerArgs[$insertAt..($pyInstallerArgs.Count - 1)]
}

$optionalHiddenImports = @("edge_tts", "pygame", "sounddevice", "soundfile", "faster_whisper", "openai", "google.genai")
foreach ($module in $optionalHiddenImports) {
    if (Test-PythonModule -Python $venvPython -ModuleName $module) {
        $insertAt = $pyInstallerArgs.Count - 1
        $pyInstallerArgs = $pyInstallerArgs[0..($insertAt - 1)] + @("--hidden-import", $module) + $pyInstallerArgs[$insertAt..($pyInstallerArgs.Count - 1)]
    }
}

Invoke-Native -Description "Running PyInstaller" -FilePath $venvPython -Arguments $pyInstallerArgs

$exePath = Join-Path $projectRoot "dist\NyelvKert\NyelvKert.exe"
if (-not (Test-Path $exePath)) {
    Write-Host "PyInstaller finished, but the executable was not found at:"
    Write-Host $exePath
    exit 1
}

Write-Host ""
Write-Host "Executable created:"
Write-Host "dist\NyelvKert\NyelvKert.exe"
exit 0

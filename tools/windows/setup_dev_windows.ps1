[CmdletBinding()]
param(
    [switch]$Reinstall,
    [switch]$WithAudio,
    [switch]$WithDev,
    [switch]$WithBuild,
    [switch]$IncludeAudio,
    [switch]$IncludeDev
)

$ErrorActionPreference = "Stop"

if ($IncludeAudio) { $WithAudio = $true }
if ($IncludeDev) { $WithDev = $true }

function Get-ProjectRoot {
    $scriptDir = Split-Path -Parent $PSCommandPath
    $root = Resolve-Path (Join-Path $scriptDir "..\..")
    if (-not (Test-Path (Join-Path $root "main.py"))) {
        throw "Could not locate project root from $scriptDir."
    }
    return $root.Path
}

function Invoke-Native {
    param([string]$Description, [string]$FilePath, [string[]]$Arguments)
    Write-Host ""
    Write-Host ">>> $Description"
    Write-Host "$FilePath $($Arguments -join ' ')"
    & $FilePath @Arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        Write-Host ""
        Write-Host "========================================"
        Write-Host "Setup failed while running:"
        Write-Host "$FilePath $($Arguments -join ' ')"
        Write-Host ""
        Write-Host "The full error from that command is above."
        Write-Host "Copy the whole PowerShell output when reporting the issue."
        Write-Host "========================================"
        exit $exitCode
    }
}

function Invoke-OptionalInstall {
    param([string]$Description, [string]$FilePath, [string[]]$Arguments)
    Write-Host ""
    Write-Host ">>> $Description"
    Write-Host "$FilePath $($Arguments -join ' ')"
    & $FilePath @Arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        Write-Host ""
        Write-Host "========================================"
        Write-Host "Optional feature install failed."
        Write-Host "The basic NyelvKert app may still work without these optional packages."
        Write-Host "Failed command:"
        Write-Host "$FilePath $($Arguments -join ' ')"
        Write-Host "Copy the whole PowerShell output when reporting the issue."
        Write-Host "========================================"
        exit $exitCode
    }
}

function Assert-UnderProject {
    param([string]$Root, [string]$Target)
    $resolvedRoot = (Resolve-Path $Root).Path
    $resolvedTarget = if (Test-Path $Target) { (Resolve-Path $Target).Path } else { [System.IO.Path]::GetFullPath($Target) }
    if (-not $resolvedTarget.StartsWith($resolvedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to operate outside project root: $resolvedTarget"
    }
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

$projectRoot = Get-ProjectRoot
Set-Location $projectRoot

Write-Host "========================================"
Write-Host "NyelvKert development setup"
Write-Host "========================================"
Write-Host "Project root: $projectRoot"
Write-Host ""

try {
    & py -3.12 --version
    if ($LASTEXITCODE -ne 0) { throw "py -3.12 failed." }
} catch {
    Write-Host ""
    Write-Host "Python 3.12 was not found."
    Write-Host "Install Python 3.12 from https://www.python.org/downloads/"
    Write-Host "Make sure the Python Launcher for Windows is installed, then try again."
    exit 1
}

$venvPath = Join-Path $projectRoot ".venv"
$venvPython = Join-Path $venvPath "Scripts\python.exe"

if ((Test-Path $venvPath) -and (-not (Test-Path $venvPython))) {
    Write-Host "Existing .venv is broken because python.exe is missing. Recreating it..."
    Assert-UnderProject -Root $projectRoot -Target $venvPath
    Remove-Item -LiteralPath $venvPath -Recurse -Force
}

$existingVersion = Get-VenvPythonVersion -PythonPath $venvPython
$wrongVersion = ($existingVersion -and $existingVersion -ne "3.12")

if (($Reinstall -or $wrongVersion) -and (Test-Path $venvPath)) {
    Write-Host ""
    if ($wrongVersion) {
        Write-Host "Existing .venv uses Python $existingVersion. Recreating it with Python 3.12..."
    } else {
        Write-Host "Reinstall requested. Removing existing .venv..."
    }
    Assert-UnderProject -Root $projectRoot -Target $venvPath
    Remove-Item -LiteralPath $venvPath -Recurse -Force
}

if (-not (Test-Path $venvPython)) {
    Invoke-Native -Description "Creating local virtual environment with Python 3.12" -FilePath "py" -Arguments @("-3.12", "-m", "venv", ".venv")
} else {
    Write-Host "Reusing existing Python 3.12 .venv."
}

if (-not (Test-Path $venvPython)) {
    Write-Host "Virtual environment was not created at .venv\Scripts\python.exe."
    exit 1
}

New-Item -ItemType Directory -Force -Path (Join-Path $projectRoot "assets\audio_cache") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $projectRoot "app\assets\audio_cache") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $projectRoot "data") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $projectRoot "diagnostics") | Out-Null

Invoke-Native -Description "Upgrading pip, setuptools, and wheel" -FilePath $venvPython -Arguments @("-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel")
Invoke-Native -Description "Installing core requirements" -FilePath $venvPython -Arguments @("-m", "pip", "install", "-r", "requirements.txt")

if ($WithDev) {
    Invoke-Native -Description "Installing development requirements" -FilePath $venvPython -Arguments @("-m", "pip", "install", "-r", "requirements-dev.txt")
}

if ($WithBuild) {
    Invoke-Native -Description "Installing build requirements" -FilePath $venvPython -Arguments @("-m", "pip", "install", "-r", "requirements-build.txt")
}

if ($WithAudio) {
    Invoke-OptionalInstall -Description "Installing optional audio and speech requirements" -FilePath $venvPython -Arguments @("-m", "pip", "install", "-r", "requirements-audio.txt")
}

Invoke-Native -Description "Running NyelvKert smoke test" -FilePath $venvPython -Arguments @("main.py", "--smoke-test")

Write-Host ""
Write-Host "========================================"
Write-Host "Setup complete."
Write-Host "Double-click Launch_NyelvKert.bat to start."
Write-Host "========================================"
exit 0

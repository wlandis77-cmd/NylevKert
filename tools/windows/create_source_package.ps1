[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

function Get-ProjectRoot {
    $scriptDir = Split-Path -Parent $PSCommandPath
    $root = Resolve-Path (Join-Path $scriptDir "..\..")
    if (-not (Test-Path (Join-Path $root "main.py"))) { throw "Could not locate project root from $scriptDir." }
    return $root.Path
}

function Should-Exclude {
    param([string]$RelativePath)
    $normalized = $RelativePath -replace "\\", "/"
    $parts = $normalized -split "/"
    if ($normalized -eq "data_static/hungarian/dictionary/kaikki_hungarian.sqlite") { return $false }
    $excludedDirs = @(".venv", "venv", "env", "build", "dist", "data", "data_sources", "__pycache__", ".pytest_cache", "installer_output", "diagnostics", "release_source")
    foreach ($part in $parts) {
        if ($excludedDirs -contains $part) { return $true }
        if ($part.EndsWith(".egg-info")) { return $true }
    }
    if ($normalized -like "app/assets/audio_cache/*") { return $true }
    if ($normalized -like "assets/audio_cache/*") { return $true }
    if ($normalized -like "*.sqlite" -or $normalized -like "*.sqlite3" -or $normalized -like "*.db") { return $true }
    if ($normalized -like "*.log") { return $true }
    if ($normalized -like "*.lnk") { return $true }
    if ($normalized -like "*.spec") { return $true }
    if ($normalized.ToLower().EndsWith("local_secrets.json")) { return $true }
    return $false
}

$projectRoot = Get-ProjectRoot
Set-Location $projectRoot

$releaseDir = Join-Path $projectRoot "release_source"
$zipPath = Join-Path $releaseDir "NyelvKert_Source.zip"
$staging = Join-Path $releaseDir "_staging"

if (Test-Path $staging) { Remove-Item -LiteralPath $staging -Recurse -Force }
New-Item -ItemType Directory -Force -Path $staging | Out-Null
New-Item -ItemType Directory -Force -Path $releaseDir | Out-Null

Get-ChildItem -Path $projectRoot -Recurse -Force -File | ForEach-Object {
    $relative = $_.FullName.Substring($projectRoot.Length).TrimStart("\", "/")
    if (-not (Should-Exclude -RelativePath $relative)) {
        $dest = Join-Path $staging $relative
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
        Copy-Item -LiteralPath $_.FullName -Destination $dest -Force
    }
}

if (Test-Path $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
Compress-Archive -Path (Join-Path $staging "*") -DestinationPath $zipPath -Force
Remove-Item -LiteralPath $staging -Recurse -Force

Write-Host "Source package created:"
Write-Host "release_source\NyelvKert_Source.zip"
exit 0

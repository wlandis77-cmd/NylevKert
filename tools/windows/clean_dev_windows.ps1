[CmdletBinding()]
param(
    [switch]$IncludeUserData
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

function Assert-UnderProject {
    param(
        [string]$Root,
        [string]$Target
    )

    $resolvedRoot = (Resolve-Path $Root).Path
    $resolvedTarget = if (Test-Path $Target) {
        (Resolve-Path $Target).Path
    } else {
        [System.IO.Path]::GetFullPath($Target)
    }
    if (-not $resolvedTarget.StartsWith($resolvedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to delete outside project root: $resolvedTarget"
    }
}

function Remove-SafePath {
    param(
        [string]$Root,
        [string]$Target
    )

    if (Test-Path $Target) {
        Assert-UnderProject -Root $Root -Target $Target
        Write-Host "Removing $Target"
        Remove-Item -LiteralPath $Target -Recurse -Force
    }
}

$projectRoot = Get-ProjectRoot
Set-Location $projectRoot

Write-Host "========================================"
Write-Host "Cleaning NyelvKert development files"
Write-Host "========================================"

$directTargets = @(
    ".venv",
    ".pytest_cache",
    "build",
    "dist",
    "HungarianTutor.spec",
    "Langfocus.spec",
    "NyelvKert.spec",
    "installer_output",
    "prebuilt_downloads",
    "prebuilt-x64"
)

foreach ($target in $directTargets) {
    Remove-SafePath -Root $projectRoot -Target (Join-Path $projectRoot $target)
}

Get-ChildItem -Path $projectRoot -Recurse -Force -Directory -Filter "__pycache__" |
    ForEach-Object { Remove-SafePath -Root $projectRoot -Target $_.FullName }

Get-ChildItem -Path $projectRoot -Recurse -Force -Directory -Filter "*.egg-info" |
    ForEach-Object { Remove-SafePath -Root $projectRoot -Target $_.FullName }

if ($IncludeUserData) {
    Write-Host ""
    Write-Host "WARNING: -IncludeUserData will delete local app data such as progress databases and fallback secret files."
    Write-Host "This can remove local progress and local API key fallback storage."
    $confirmation = Read-Host "Type DELETE to confirm"
    if ($confirmation -eq "DELETE") {
        $userDataTargets = @(
            "progress.db",
            "data\progress.db",
            "data\nyelvkert.sqlite3",
            "data\langfocus.sqlite3",
            "data\local_secrets.json",
            "data"
        )
        foreach ($target in $userDataTargets) {
            Remove-SafePath -Root $projectRoot -Target (Join-Path $projectRoot $target)
        }
    } else {
        Write-Host "User data was not deleted."
    }
}

Write-Host ""
Write-Host "Clean complete."
exit 0

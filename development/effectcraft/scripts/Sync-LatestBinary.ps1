<#
.SYNOPSIS
    Enforces the Editor_47 Single-Latest-Binary policy inside a development/<app>/ folder:
      1. Exact filename: "<EditionName> v<upstream_semver>-47.<rev>.exe"
      2. Exactly ONE (latest) binary in the folder: older versions are deleted and replaced.
      3. In -PruneOnly mode (run by .githooks), keeps only the highest semver binary.
#>
param(
    [string]$AppDir,
    [string]$EditionName,
    [string]$TargetVersion,
    [string]$SourceExe,
    [switch]$PruneOnly,
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if (-not $AppDir) {
    $AppDir = Split-Path -Parent $PSScriptRoot
}
$ConfigPath = Join-Path $AppDir "config.json"
$Config = $null
if (Test-Path -LiteralPath $ConfigPath) {
    $Config = Get-Content -Raw -Path $ConfigPath | ConvertFrom-Json
}
if (-not $EditionName) {
    if ($Config -and $Config.PSObject.Properties["edition_name"] -and $Config.edition_name) {
        $EditionName = [string]$Config.edition_name
    } elseif ($Config -and $Config.PSObject.Properties["app_name"] -and $Config.app_name) {
        $EditionName = [string]$Config.app_name
    } else {
        $EditionName = Split-Path -Leaf $AppDir
    }
}
if (-not $TargetVersion -and $Config) {
    foreach ($prop in @("soundcraft47_version", "filmcraft47_version", "effectcraft47_version")) {
        if ($Config.PSObject.Properties[$prop] -and $Config.$prop) {
            $TargetVersion = [string]$Config.$prop
            break
        }
    }
    if (-not $TargetVersion -and $Config.PSObject.Properties["upstream_version"] -and $Config.PSObject.Properties["patch_revision"]) {
        $TargetVersion = "$($Config.upstream_version)-47.$($Config.patch_revision)"
    }
}

function Parse-Version47 {
    param([string]$Ver)
    if ($Ver -match '^(\d+)\.(\d+)\.(\d+)-47\.(\d+)$') {
        return [int[]]@([int]$Matches[1], [int]$Matches[2], [int]$Matches[3], [int]$Matches[4])
    }
    return $null
}

function Compare-Version47 {
    param([int[]]$A, [int[]]$B)
    for ($i = 0; $i -lt 4; $i++) {
        if ($A[$i] -lt $B[$i]) { return -1 }
        if ($A[$i] -gt $B[$i]) { return 1 }
    }
    return 0
}

function Remove-SafeExe {
    param([string]$Path, [string]$Reason)
    if (-not (Test-Path -LiteralPath $Path)) { return }
    try {
        Remove-Item -LiteralPath $Path -Force -ErrorAction Stop
        Write-Host "[PRUNE] Removed ${Reason}: $(Split-Path -Leaf $Path)" -ForegroundColor DarkYellow
    } catch {
        Write-Host "[WARN] Could not remove old binary '$Path' (currently running/locked)." -ForegroundColor Yellow
    }
}

$escapedEdition = [regex]::Escape($EditionName)
$versionedRegex = "^${escapedEdition} v(\d+\.\d+\.\d+-47\.\d+)\.exe$"

$existingVersioned = @()
foreach ($f in @(Get-ChildItem -LiteralPath $AppDir -Filter "*.exe" -File -ErrorAction SilentlyContinue)) {
    if ($f.Name -match $versionedRegex) {
        $parsed = Parse-Version47 $Matches[1]
        if ($parsed) {
            $existingVersioned += [PSCustomObject]@{
                File    = $f
                Version = $Matches[1]
                Tuple   = $parsed
            }
        }
    }
}

function Remove-LegacyBinaries {
    param([string]$KeepFullPath)
    $legacyDirs = @($AppDir, (Join-Path $AppDir "dist"))
    foreach ($dir in $legacyDirs) {
        if (-not (Test-Path -LiteralPath $dir)) { continue }
        foreach ($f in @(Get-ChildItem -LiteralPath $dir -Filter "*.exe" -File -ErrorAction SilentlyContinue)) {
            if ($KeepFullPath -and ($f.FullName -ieq $KeepFullPath)) { continue }
            if ($f.Name -match '^(soundcraft-47.*|filmcraft-47.*|effectcraft-47.*|.*-new|.*-\d{6})\.exe$') {
                Remove-SafeExe -Path $f.FullName -Reason "legacy/non-standard binary"
            }
        }
    }
}

if ($PruneOnly) {
    if ($existingVersioned.Count -eq 0) {
        Remove-LegacyBinaries -KeepFullPath $null
        exit 0
    }
    $best = $existingVersioned[0]
    foreach ($item in $existingVersioned) {
        if ((Compare-Version47 $item.Tuple $best.Tuple) -gt 0) { $best = $item }
    }
    foreach ($item in $existingVersioned) {
        if ($item.File.FullName -ine $best.File.FullName) {
            Remove-SafeExe -Path $item.File.FullName -Reason "older version (replaced by $($best.File.Name))"
        }
    }
    Remove-LegacyBinaries -KeepFullPath $best.File.FullName
    Write-Host "[SYNC] Active latest binary: $($best.File.Name)" -ForegroundColor Green
    exit 0
}

if (-not $SourceExe -or -not (Test-Path -LiteralPath $SourceExe)) {
    throw "Source executable not found: $SourceExe"
}
$targetTuple = Parse-Version47 $TargetVersion
if (-not $targetTuple) {
    throw "Invalid version '$TargetVersion'. Expected '<major>.<minor>.<patch>-47.<rev>'."
}

foreach ($item in $existingVersioned) {
    if ((Compare-Version47 $item.Tuple $targetTuple) -gt 0 -and -not $Force) {
        throw "Refusing to downgrade: '$($item.File.Name)' is newer than target version '$TargetVersion'."
    }
}

$exactName = "$EditionName v$TargetVersion.exe"
$destPath = Join-Path $AppDir $exactName

try {
    Copy-Item -LiteralPath $SourceExe -Destination $destPath -Force -ErrorAction Stop
} catch [System.IO.IOException] {
    throw "Cannot overwrite '$destPath' because this exact version is currently running."
}

foreach ($item in $existingVersioned) {
    if ($item.File.FullName -ine $destPath) {
        Remove-SafeExe -Path $item.File.FullName -Reason "older version"
    }
}
Remove-LegacyBinaries -KeepFullPath $destPath

Write-Output $destPath

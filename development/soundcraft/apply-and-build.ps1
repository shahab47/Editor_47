<#
.SYNOPSIS
    Downloads/updates upstream SoundCraft (pinned commit, branch, or release tag), overlays custom
    modules & SoundCraft 47 icons, validates & applies patches, runs tests, embeds Windows manifest
    and multi-size 47 icon, and installs the exact versioned binary "SoundCraft 47 v<version>.exe"
    directly inside the app folder (replacing any older version).

.EXAMPLE
    .\apply-and-build.ps1
    Builds the pinned SoundCraft 47 version configured in config.json.

.EXAMPLE
    .\apply-and-build.ps1 -LatestRelease
    Fetches the newest official SoundCraft GitHub release tag, applies patches, and builds.

.EXAMPLE
    .\apply-and-build.ps1 -Ref v0.22.0 -CheckPatchesOnly
    Downloads v0.22.0 and tests whether all patches apply cleanly (without compiling).

.EXAMPLE
    .\apply-and-build.ps1 -SkipTests
    Applies patches and compiles release binary without running unit tests.
#>
param(
    [string]$Ref,
    [switch]$LatestRelease,
    [switch]$ForceDownload,
    [switch]$CheckPatchesOnly,
    [switch]$SkipTests,
    [switch]$DebugBuild,
    [switch]$Offline
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Add-Type -AssemblyName System.IO.Compression.FileSystem

$Workspace = $PSScriptRoot
$ConfigPath = Join-Path $Workspace "config.json"
$Config = Get-Content -Raw -Path $ConfigPath | ConvertFrom-Json
$Repo = $Config.repo
$PatchScript = Join-Path $Workspace "scripts\Apply-UnifiedPatch.ps1"

function Get-ConfigValue {
    param([string]$Name, [string]$Default)
    $prop = $Config.PSObject.Properties[$Name]
    if ($prop -and $prop.Value) { return [string]$prop.Value }
    return $Default
}

function Resolve-WorkspacePath {
    param([string]$RelOrAbs)
    if ([System.IO.Path]::IsPathRooted($RelOrAbs)) { return $RelOrAbs }
    return (Join-Path $Workspace $RelOrAbs)
}

$UpstreamBaseDir = Resolve-WorkspacePath (Get-ConfigValue "upstream_dir" "upstream")
$BuildDir        = Resolve-WorkspacePath (Get-ConfigValue "build_dir" "build-src")
$TargetDir       = Resolve-WorkspacePath (Get-ConfigValue "cargo_target_dir" ".cargo-target")
$EditionName     = Get-ConfigValue "edition_name" "SoundCraft 47"
$Version47       = Get-ConfigValue "soundcraft47_version" "0.21.0-47.2"
$BinaryName      = "$EditionName v$Version47.exe"

function Resolve-TargetRef {
    if ($LatestRelease) {
        Write-Host "Querying GitHub for latest stable release of $Repo..." -ForegroundColor Cyan
        $headers = @{ "User-Agent" = "SoundCraft47-Patch-Builder" }
        $releases = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases?per_page=20" -Headers $headers
        $stable = $releases | Where-Object { -not $_.prerelease -and $_.tag_name -notmatch 'nightly' } | Select-Object -First 1
        if (-not $stable) {
            $tags = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/tags?per_page=20" -Headers $headers
            $stableTag = $tags | Where-Object { $_.name -notmatch 'nightly' } | Select-Object -First 1
            if (-not $stableTag) { throw "Could not find a stable release tag for $Repo." }
            return $stableTag.name
        }
        return $stable.tag_name
    }
    if ($Ref) { return $Ref }
    return $Config.ref
}

function Ensure-UpstreamSource {
    param([string]$TargetRef)
    $safeRef = ($TargetRef -replace '[^a-zA-Z0-9._-]', '_')
    $extractRoot = Join-Path $UpstreamBaseDir $safeRef
    $zipPath = Join-Path $UpstreamBaseDir "$safeRef.zip"

    if ((Test-Path $extractRoot) -and -not $ForceDownload) {
        $existingSrc = Get-ChildItem -Path $extractRoot -Directory | Select-Object -First 1
        if ($existingSrc -and (Test-Path (Join-Path $existingSrc.FullName "Cargo.toml"))) {
            Write-Host "[cache] Using cached upstream source: $($existingSrc.FullName)" -ForegroundColor DarkGray
            return $existingSrc.FullName
        }
    }

    New-Item -ItemType Directory -Force -Path $UpstreamBaseDir | Out-Null
    if (Test-Path $extractRoot) { Remove-Item -Recurse -Force $extractRoot }
    New-Item -ItemType Directory -Force -Path $extractRoot | Out-Null

    $urls = if ($TargetRef -match '^[0-9a-fA-F]{7,40}$') {
        @("https://github.com/$Repo/archive/$TargetRef.zip")
    } else {
        @(
            "https://github.com/$Repo/archive/refs/tags/$TargetRef.zip",
            "https://github.com/$Repo/archive/refs/heads/$TargetRef.zip",
            "https://github.com/$Repo/archive/$TargetRef.zip"
        )
    }
    $downloaded = $false
    foreach ($u in $urls) {
        Write-Host "Downloading $u ..." -ForegroundColor Cyan
        & curl.exe -fsSL --retry 2 -o $zipPath $u
        if ($LASTEXITCODE -eq 0 -and (Test-Path $zipPath) -and (Get-Item $zipPath).Length -gt 1024) {
            $downloaded = $true
            break
        }
        Remove-Item -Force $zipPath -ErrorAction SilentlyContinue
    }
    if (-not $downloaded) {
        throw "Failed to download ref '$TargetRef' from https://github.com/$Repo."
    }

    Write-Host "Extracting archive..." -ForegroundColor Cyan
    $tmpExtract = "$extractRoot.tmp"
    if (Test-Path $tmpExtract) { Remove-Item -Recurse -Force $tmpExtract }
    New-Item -ItemType Directory -Force -Path $tmpExtract | Out-Null
    [System.IO.Compression.ZipFile]::ExtractToDirectory($zipPath, $tmpExtract)
    if (Test-Path $extractRoot) { Remove-Item -Recurse -Force $extractRoot }
    Move-Item -LiteralPath $tmpExtract -Destination $extractRoot
    $srcDir = Get-ChildItem -Path $extractRoot -Directory | Select-Object -First 1
    if (-not $srcDir -or -not (Test-Path (Join-Path $srcDir.FullName "Cargo.toml"))) {
        throw "Extracted archive does not contain a SoundCraft Cargo workspace."
    }
    return $srcDir.FullName
}

function Sync-CleanBuildSource {
    param([string]$UpstreamDir, [string]$BuildDirPath)
    Write-Host "Preparing clean build workspace in $BuildDirPath ..." -ForegroundColor Cyan
    if (-not (Test-Path $BuildDirPath)) {
        New-Item -ItemType Directory -Force -Path $BuildDirPath | Out-Null
    }
    # Fast mirror using robocopy (excludes any accidental target/.git folder)
    $null = & robocopy $UpstreamDir $BuildDirPath /MIR /XD target .git /NFL /NDL /NJH /NJS /NC /NS /NP
    if ($LASTEXITCODE -ge 8) {
        throw "robocopy failed with exit code $LASTEXITCODE."
    }
}

function Copy-OverlayFiles {
    param([string]$OverlayDir, [string]$BuildDirPath)
    if (-not (Test-Path $OverlayDir)) { return @() }
    $copied = [System.Collections.Generic.List[string]]::new()
    Get-ChildItem -Path $OverlayDir -Recurse -File | ForEach-Object {
        $rel = $_.FullName.Substring($OverlayDir.Length).TrimStart('\', '/')
        $dest = Join-Path $BuildDirPath $rel
        $parent = Split-Path -Parent $dest
        if (-not (Test-Path $parent)) {
            New-Item -ItemType Directory -Force -Path $parent | Out-Null
        }
        Copy-Item -LiteralPath $_.FullName -Destination $dest -Force
        $copied.Add($rel)
        Write-Host "[OVERLAY] $rel" -ForegroundColor Cyan
    }
    return $copied
}

$TargetRef = Resolve-TargetRef
Write-Host "=== SoundCraft 47 Custom Patch Builder (version: $Version47 | target: $TargetRef) ===" -ForegroundColor White

$UpstreamDir = Ensure-UpstreamSource -TargetRef $TargetRef
Sync-CleanBuildSource -UpstreamDir $UpstreamDir -BuildDirPath $BuildDir

# Ensure SoundCraft 47 icon assets exist (regenerates from upstream icon if not yet present in overlay/)
$OverlayDir = Join-Path $Workspace "overlay"
$OverlayIco = Join-Path $OverlayDir "assets\app-icon\soundcraft.ico"
$IconScript = Join-Path $Workspace "scripts\Generate-Icon47.ps1"
if (-not (Test-Path -LiteralPath $OverlayIco) -and (Test-Path -LiteralPath $IconScript)) {
    & $IconScript -UpstreamDir $UpstreamDir -OutputOverlayDir $OverlayDir
    if ($LASTEXITCODE -ne 0) { throw "Failed to generate SoundCraft 47 icon assets." }
}

$OverlayFiles = @(Copy-OverlayFiles -OverlayDir $OverlayDir -BuildDirPath $BuildDir)

$PatchesDir = Join-Path $Workspace "patches"
$PatchFiles = @(Get-ChildItem -Path $PatchesDir -Filter "*.patch" -File | Sort-Object Name)
if ($PatchFiles.Count -eq 0) {
    Write-Host "No .patch files found in $PatchesDir." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "--- Applying patches ($($PatchFiles.Count)) ---" -ForegroundColor White
$appliedPatches = [System.Collections.Generic.List[string]]::new()
foreach ($pf in $PatchFiles) {
    & $PatchScript -PatchPath $pf.FullName -RootDir $BuildDir
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "Build stopped because patch '$($pf.Name)' could not be applied cleanly to '$TargetRef'." -ForegroundColor Red
        Write-Host "Clean upstream files are available in: $UpstreamDir" -ForegroundColor Yellow
        exit 1
    }
    $appliedPatches.Add($pf.Name)
}

if ($CheckPatchesOnly) {
    Write-Host ""
    Write-Host "All $($appliedPatches.Count) patches applied cleanly to '$TargetRef'!" -ForegroundColor Green
    exit 0
}

$env:CARGO_TARGET_DIR = $TargetDir
$env:SOUNDCRAFT_47_VERSION = $Version47

# Resolve pinned GitHub git dependencies via single-commit ZIP archives (~13 MB vs 250+ MB full git history)
$ResolveDepsScript = Join-Path $Workspace "scripts\Resolve-GitDeps.ps1"
$EmbedManifestScript = Join-Path $Workspace "scripts\Embed-WinManifest.ps1"
$DepsCacheDir = Join-Path $UpstreamBaseDir "deps"
& $ResolveDepsScript -BuildDir $BuildDir -CacheDir $DepsCacheDir
if ($LASTEXITCODE -ne 0) { throw "Failed to resolve pinned GitHub dependencies." }

Push-Location $BuildDir
try {
    if (-not $SkipTests) {
        Write-Host ""
        Write-Host "--- Running custom workflow & UI tests ---" -ForegroundColor White
        if ($Offline) {
            & cargo test --offline -p soundcraft-engine --lib custom_workflow
        } else {
            & cargo test -p soundcraft-engine --lib custom_workflow
        }
        if ($LASTEXITCODE -ne 0) { throw "soundcraft-engine custom_workflow tests failed." }

        # Compile soundcraft-ui-egui test binary, ensure ComCtl v6 manifest on Windows GNU, then execute
        $uiTestJson = if ($Offline) {
            & cargo test --offline -p soundcraft-ui-egui --lib --no-run --message-format=json
        } else {
            & cargo test -p soundcraft-ui-egui --lib --no-run --message-format=json
        }
        if ($LASTEXITCODE -ne 0) { throw "soundcraft-ui-egui test compilation failed." }
        $uiTestExe = $null
        foreach ($line in $uiTestJson) {
            if ($line -match '^\s*\{') {
                $obj = $line | ConvertFrom-Json
                if ($obj.reason -eq "compiler-artifact" -and $obj.target.name -eq "soundcraft_ui_egui" -and $obj.executable) {
                    $uiTestExe = $obj.executable
                }
            }
        }
        if (-not $uiTestExe -or -not (Test-Path $uiTestExe)) {
            throw "Could not locate compiled soundcraft-ui-egui test binary."
        }
        & $EmbedManifestScript -ExePath $uiTestExe
        & $uiTestExe custom_
        if ($LASTEXITCODE -ne 0) { throw "soundcraft-ui-egui custom tests failed." }
    }

    Write-Host ""
    $profileName = if ($DebugBuild) { "debug" } else { "release" }
    Write-Host "--- Building SoundCraft 47 v$Version47 ($profileName) ---" -ForegroundColor White
    if ($DebugBuild -and $Offline) {
        & cargo build --offline -p soundcraft
    } elseif ($DebugBuild) {
        & cargo build -p soundcraft
    } elseif ($Offline) {
        & cargo build --offline --release -p soundcraft
    } else {
        & cargo build --release -p soundcraft
    }
    if ($LASTEXITCODE -ne 0) { throw "cargo build failed." }
} finally {
    Pop-Location
}

$DistDir = Join-Path $Workspace "dist"
New-Item -ItemType Directory -Force -Path $DistDir | Out-Null
$builtExe = Join-Path $TargetDir "$profileName\soundcraft.exe"
if (-not (Test-Path $builtExe)) {
    throw "Expected binary not found at $builtExe"
}

# Embed Windows ComCtl v6 + PerMonitorV2 manifest and multi-size 47 icon onto a staging copy first,
# then install it under the exact versioned name "<EditionName> v<Version>.exe" in $Workspace and
# remove any older/legacy executables (Editor_47 Single-Latest-Binary policy).
$stageExe = Join-Path $DistDir "_stage_build.exe"
Copy-Item -LiteralPath $builtExe -Destination $stageExe -Force
$BuiltIco = Join-Path $BuildDir "assets\app-icon\soundcraft.ico"
if (Test-Path -LiteralPath $BuiltIco) {
    & $EmbedManifestScript -ExePath $stageExe -IconPath $BuiltIco
} else {
    & $EmbedManifestScript -ExePath $stageExe
}

$SyncBinaryScript = Join-Path $Workspace "scripts\Sync-LatestBinary.ps1"
$outExe = (& $SyncBinaryScript -AppDir $Workspace -EditionName $EditionName -TargetVersion $Version47 -SourceExe $stageExe) | Select-Object -Last 1
if ($LASTEXITCODE -ne 0 -or -not $outExe -or -not (Test-Path -LiteralPath $outExe)) {
    throw "Failed to install exact versioned binary '$BinaryName'."
}
Remove-Item -LiteralPath $stageExe -Force -ErrorAction SilentlyContinue

$meta = [PSCustomObject]@{
    repo                 = $Repo
    upstream_ref         = $TargetRef
    edition_name         = $EditionName
    soundcraft47_version = $Version47
    built_at             = (Get-Date).ToString("o")
    profile              = $profileName
    binary               = $outExe
    binary_name          = $BinaryName
    overlay_files        = $OverlayFiles
    patches              = $appliedPatches
}
$meta | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $DistDir "build-info.json") -Encoding UTF8

Write-Host ""
Write-Host "================================================================" -ForegroundColor Green
Write-Host "SUCCESS! $EditionName v$Version47 built at:" -ForegroundColor Green
Write-Host "  $outExe" -ForegroundColor White
Write-Host "================================================================" -ForegroundColor Green

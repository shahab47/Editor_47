<#
.SYNOPSIS
    Reproducible patch, verify, test, build, and release packager for Editor_47 Rust patches.
    Reads project metadata dynamically from `config.json` in the same directory.
#>
param(
    [switch]$CheckOnly,
    [switch]$Offline,
    [switch]$Clean,
    [switch]$Test,
    [switch]$TestLib,
    [switch]$SkipBuild,
    [string[]]$TestPackages = @(),
    [string[]]$SkipTests = @(),
    [string]$TestFilter = "",
    [string]$Version = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Add-Type -AssemblyName System.IO.Compression.FileSystem

$projectDir = $PSScriptRoot
$configPath = Join-Path $projectDir "config.json"
if (-not (Test-Path -LiteralPath $configPath)) {
    throw "config.json not found in $projectDir"
}
$config = Get-Content -Raw -Path $configPath | ConvertFrom-Json

$editionName = if ($config.PSObject.Properties["edition_name"] -and $config.edition_name) { [string]$config.edition_name } else { [string]$config.app_name }
if ([string]::IsNullOrWhiteSpace($Version)) {
    $Version = "$($config.upstream_version)-47.$($config.patch_revision)"
}

$upstreamBase = Join-Path $projectDir "upstream_local"
$commitDir    = Join-Path $upstreamBase $config.upstream_commit
$depsCacheDir = Join-Path $upstreamBase "deps"
$buildLocal   = Join-Path $projectDir "build_local"

if ($env:CARGO_TARGET_DIR) {
    $targetDir = $env:CARGO_TARGET_DIR
} else {
    $rootDrive = [System.IO.Path]::GetPathRoot($projectDir)
    $isNetworkDrive = $rootDrive -and $rootDrive.StartsWith("\\")
    if (-not $isNetworkDrive -and $rootDrive) {
        try {
            $isNetworkDrive = ([System.IO.DriveInfo]::new($rootDrive).DriveType -eq [System.IO.DriveInfo]::Network)
        } catch {}
    }
    if ($isNetworkDrive -and $env:LOCALAPPDATA) {
        $shortPkg = switch ($config.package_name) { "effectcraft" { "ec" } "filmcraft" { "fc" } default { $config.package_name } }
        $targetDir = Join-Path $env:LOCALAPPDATA "e47\$shortPkg"
    } else {
        $targetDir = Join-Path $projectDir "cargo_target_local"
    }
}

New-Item -ItemType Directory -Force -Path $upstreamBase, $buildLocal | Out-Null

function Resolve-UpstreamRoot {
    if (Test-Path -LiteralPath $commitDir) {
        $sub = Get-ChildItem -Path $commitDir -Directory | Select-Object -First 1
        if ($sub -and (Test-Path -LiteralPath (Join-Path $sub.FullName "Cargo.toml"))) {
            return $sub.FullName
        }
    }

    if ($Offline) {
        throw "Offline mode enabled and cached upstream source missing under $commitDir"
    }

    $zipPath = Join-Path $upstreamBase "$($config.package_name)-$($config.upstream_commit.Substring(0, 12)).zip"
    $zipUrl = "https://github.com/$($config.upstream_repo)/archive/$($config.upstream_commit).zip"
    Write-Host "Downloading pinned upstream $($config.upstream_repo) @ $($config.upstream_commit) ..." -ForegroundColor Cyan
    & curl.exe -fsSL --retry 3 -o $zipPath $zipUrl
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to download upstream archive from $zipUrl (exit $LASTEXITCODE)"
    }

    $tmpDir = "$commitDir.tmp"
    if (Test-Path -LiteralPath $tmpDir) { Remove-Item -Recurse -Force -LiteralPath $tmpDir }
    if (Test-Path -LiteralPath $commitDir) { Remove-Item -Recurse -Force -LiteralPath $commitDir }
    New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null

    [System.IO.Compression.ZipFile]::ExtractToDirectory($zipPath, $tmpDir)
    Move-Item -LiteralPath $tmpDir -Destination $commitDir
    Remove-Item -Force -LiteralPath $zipPath -ErrorAction SilentlyContinue

    $sub = Get-ChildItem -Path $commitDir -Directory | Select-Object -First 1
    if (-not $sub) {
        throw "Extracted upstream archive was empty: $commitDir"
    }
    return $sub.FullName
}

function Copy-TreeClean {
    param([string]$Src, [string]$Dst)
    New-Item -ItemType Directory -Force -Path $Dst | Out-Null
    & robocopy $Src $Dst /MIR /NFL /NDL /NJH /NJS /NC /NS /NP /XD target .git | Out-Null
    $rc = $LASTEXITCODE
    if ($rc -ge 8) {
        throw "robocopy failed copying $Src -> $Dst with exit code $rc"
    }
}

$upstreamRoot = Resolve-UpstreamRoot
Write-Host "Upstream source: $upstreamRoot" -ForegroundColor DarkGray

$workSrc = if ($CheckOnly) { Join-Path $buildLocal "check_src" } else { Join-Path $buildLocal "src" }
if ($Clean -and (Test-Path -LiteralPath $workSrc)) {
    Write-Host "Cleaning $workSrc ..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force -LiteralPath $workSrc
}

Write-Host "Syncing clean upstream tree -> $workSrc ..." -ForegroundColor Cyan
Copy-TreeClean -Src $upstreamRoot -Dst $workSrc

# Apply unified diff patches in strict numeric order
$patchesDir = Join-Path $projectDir "patches"
$applyPatchScript = Join-Path $projectDir "scripts\Apply-UnifiedPatch.ps1"
$patchFiles = @()
if (Test-Path -LiteralPath $patchesDir) {
    $patchFiles = Get-ChildItem -Path $patchesDir -Filter "*.patch" -File | Sort-Object Name
}

foreach ($pf in $patchFiles) {
    Write-Host "Applying patch: $($pf.Name) ..." -ForegroundColor Cyan
    & $applyPatchScript -PatchPath $pf.FullName -RootDir $workSrc
}

# Apply overlay files cleanly on top of patched tree
$overlayDir = Join-Path $projectDir "overlay"
if (Test-Path -LiteralPath $overlayDir) {
    $overlayFiles = Get-ChildItem -Path $overlayDir -Recurse -File
    foreach ($of in $overlayFiles) {
        $rel = $of.FullName.Substring($overlayDir.Length + 1)
        $dst = Join-Path $workSrc $rel
        $dstParent = Split-Path -Parent $dst
        if (-not (Test-Path -LiteralPath $dstParent)) {
            New-Item -ItemType Directory -Force -Path $dstParent | Out-Null
        }
        Copy-Item -LiteralPath $of.FullName -Destination $dst -Force
    }
    Write-Host "[OK] Applied $($patchFiles.Count) patch(es) and $($overlayFiles.Count) overlay file(s)." -ForegroundColor Green
} else {
    Write-Host "[OK] Applied $($patchFiles.Count) patch(es)." -ForegroundColor Green
}

if ($CheckOnly) {
    Write-Host "[CHECK PASS] $($config.app_name) v$Version patches verified cleanly." -ForegroundColor Green
    exit 0
}

# Resolve Cargo git dependencies to fast local commit archives
$resolveDepsScript = Join-Path $projectDir "scripts\Resolve-GitDeps.ps1"
& $resolveDepsScript -BuildDir $workSrc -CacheDir $depsCacheDir -Offline:$Offline

# Ensure Cargo & Rustc are on PATH
$cargoBin = Join-Path $env:USERPROFILE ".cargo\bin"
if ((Test-Path -LiteralPath $cargoBin) -and ($env:PATH -notlike "*$cargoBin*")) {
    $env:PATH = "$cargoBin;$env:PATH"
}
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    throw "cargo not found on PATH ($cargoBin). Install Rust toolchain first."
}
if (-not (Get-Command rustc -ErrorAction SilentlyContinue)) {
    throw "rustc not found on PATH ($cargoBin). Install Rust toolchain first."
}

$env:CARGO_TARGET_DIR = $targetDir
New-Item -ItemType Directory -Force -Path $targetDir | Out-Null

# Avoid Windows libcurl HTTP/2 multiplexing stalls when fetching crates.io index/tarballs
$env:CARGO_HTTP_MULTIPLEXING = "false"
$env:CARGO_REGISTRIES_CRATES_IO_PROTOCOL = "sparse"

# Propagate explicit 47 build version and large UI test stack for Windows tests
$env:EDITOR47_BUILD_VERSION = $Version
if (-not $env:RUST_MIN_STACK) {
    $env:RUST_MIN_STACK = "8388608"
}

$embedScript = Join-Path $projectDir "scripts\Embed-WinManifest.ps1"

Push-Location $workSrc
try {
    if ($Test) {
        $pkgs = @($TestPackages | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        $skips = @($SkipTests | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        if ($pkgs.Count -eq 0) {
            $pkgs = @("--workspace")
        }
        foreach ($tp in $pkgs) {
            $baseArgs = @("test")
            if ($tp -eq "--workspace") {
                $baseArgs += "--workspace"
            } else {
                $baseArgs += @("-p", $tp)
            }
            if ($TestLib) { $baseArgs += "--lib" }
            if ($Offline) { $baseArgs += "--offline" }

            $binFilter = @()
            if ($TestFilter) { $binFilter += @($TestFilter -split '[,\s]+' | Where-Object { $_ }) }
            foreach ($s in $skips) { $binFilter += @("--skip", $s) }

            if ($tp -like '*-ui-egui') {
                $buildTestArgs = $baseArgs + @("--no-run", "--message-format=json")
                Write-Host "Building UI test binary: cargo $($buildTestArgs -join ' ')" -ForegroundColor Cyan
                $jsonLines = & cargo @buildTestArgs
                if ($LASTEXITCODE -ne 0) {
                    throw "cargo test --no-run failed for $tp with exit code $LASTEXITCODE"
                }
                $testExes = @($jsonLines | ForEach-Object {
                    if ($_ -match '^\{') { $_ | ConvertFrom-Json }
                } | Where-Object {
                    $_.reason -eq 'compiler-artifact' -and $_.executable -and $_.target.kind -contains 'lib'
                } | Select-Object -ExpandProperty executable -Unique)
                if ($testExes.Count -eq 0) {
                    $testExes = @($jsonLines | ForEach-Object {
                        if ($_ -match '^\{') { $_ | ConvertFrom-Json }
                    } | Where-Object { $_.reason -eq 'compiler-artifact' -and $_.executable } | Select-Object -ExpandProperty executable -Unique)
                }
                foreach ($texe in $testExes) {
                    & $embedScript -ExePath $texe -AppName $editionName
                    $runArgs = @("--test-threads=1") + $binFilter
                    Write-Host "Running manifested UI tests: $(Split-Path -Leaf $texe) $($runArgs -join ' ')" -ForegroundColor Cyan
                    & $texe @runArgs
                    if ($LASTEXITCODE -ne 0) {
                        throw "UI test executable $(Split-Path -Leaf $texe) failed with exit code $LASTEXITCODE"
                    }
                }
            } else {
                $runArgs = @($baseArgs)
                if ($binFilter.Count -gt 0) {
                    $runArgs += "--"
                    $runArgs += $binFilter
                }
                Write-Host "Running: cargo $($runArgs -join ' ')" -ForegroundColor Cyan
                & cargo @runArgs
                if ($LASTEXITCODE -ne 0) {
                    throw "cargo test failed with exit code $LASTEXITCODE"
                }
            }
        }
    }

    if (-not $SkipBuild) {
        $buildArgs = @("build", "--release", "--package", $config.package_name)
        if ($Offline) { $buildArgs += "--offline" }
        Write-Host "Building: cargo $($buildArgs -join ' ')" -ForegroundColor Cyan
        & cargo @buildArgs
        if ($LASTEXITCODE -ne 0) {
            throw "cargo build failed with exit code $LASTEXITCODE"
        }
    }
} finally {
    Pop-Location
}

if ($SkipBuild) {
    Write-Host "[OK] Tests / preparation completed (-SkipBuild active)." -ForegroundColor Green
    exit 0
}

$exePath = Join-Path $targetDir "release\$($config.binary_name)"
if (-not (Test-Path -LiteralPath $exePath)) {
    throw "Expected compiled executable not found at $exePath"
}

$iconCandidates = @(
    (Join-Path $projectDir "overlay\assets\app-icon\$($config.package_name).ico"),
    (Join-Path $workSrc "assets\app-icon\$($config.package_name).ico")
)
$iconPath = $iconCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if ($iconPath) {
    & $embedScript -ExePath $exePath -IconPath $iconPath -AppName $editionName
} else {
    & $embedScript -ExePath $exePath -AppName $editionName
}

$syncScript = Join-Path $projectDir "scripts\Sync-LatestBinary.ps1"
$exactRootExe = Join-Path $projectDir "$editionName v$Version.exe"
if (Test-Path -LiteralPath $syncScript) {
    & $syncScript -AppDir $projectDir -EditionName $editionName -TargetVersion $Version -SourceExe $exePath
} else {
    Copy-Item -LiteralPath $exePath -Destination $exactRootExe -Force
}

$distDir = Join-Path $projectDir "dist"
New-Item -ItemType Directory -Force -Path $distDir | Out-Null
$exeHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $exactRootExe).Hash.ToLowerInvariant()
$buildInfo = [ordered]@{
    app             = $config.package_name
    edition_name    = $editionName
    upstream_repo   = $config.upstream_repo
    upstream_commit = $config.upstream_commit
    version         = $Version
    binary          = $exactRootExe
    sha256          = $exeHash
    built_utc       = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
}
if ($config.package_name -eq "effectcraft") {
    $buildInfo["effectcraft47_version"] = $Version
} elseif ($config.package_name -eq "filmcraft") {
    $buildInfo["filmcraft47_version"] = $Version
}
[System.IO.File]::WriteAllText((Join-Path $distDir "build-info.json"), ($buildInfo | ConvertTo-Json -Depth 4) + "`n", [System.Text.UTF8Encoding]::new($false))

$pkgScript = Join-Path $projectDir "scripts\Package-Release.ps1"
& $pkgScript -ProjectDir $projectDir -ExePath $exactRootExe -Version $Version

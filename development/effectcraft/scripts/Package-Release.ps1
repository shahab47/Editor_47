<#
.SYNOPSIS
    Packages a built EffectCraft 47 / FilmCraft 47 / SoundCraft 47 binary into versioned
    GitHub Release artifacts inside `dist/release/`:
      - <Edition Name> v<version>.exe
      - <package>-47-v<version>-win-x64.zip   (compressed archive with exe + build-info.json + docs)
      - SHA256SUMS.txt                         (SHA-256 verification hashes)
#>
param(
    [string]$ProjectDir,
    [string]$ExePath,
    [string]$Version,
    [string]$DistDir,
    [string]$OutDir
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Add-Type -AssemblyName System.IO.Compression.FileSystem

$RootDir = if ($ProjectDir) { $ProjectDir } else { Split-Path -Parent $PSScriptRoot }
if (-not $DistDir) { $DistDir = Join-Path $RootDir "dist" }
if (-not $OutDir)  { $OutDir  = Join-Path $DistDir "release" }

$BuildInfoPath = Join-Path $DistDir "build-info.json"
$ConfigPath    = Join-Path $RootDir "config.json"

$PkgName = Split-Path -Leaf $RootDir
$EditionName = $PkgName
if (Test-Path -LiteralPath $BuildInfoPath) {
    $info = Get-Content -Raw -Path $BuildInfoPath | ConvertFrom-Json
    if ($info.PSObject.Properties["app"] -and $info.app) { $PkgName = [string]$info.app }
    if ($info.PSObject.Properties["edition_name"] -and $info.edition_name) { $EditionName = [string]$info.edition_name }
    if (-not $Version) {
        foreach ($prop in @("soundcraft47_version", "filmcraft47_version", "effectcraft47_version", "version")) {
            if ($info.PSObject.Properties[$prop] -and $info.$prop) { $Version = [string]$info.$prop; break }
        }
    }
    if (-not $ExePath -and $info.PSObject.Properties["binary"] -and $info.binary -and (Test-Path -LiteralPath $info.binary)) {
        $ExePath = [string]$info.binary
    }
}
if (Test-Path -LiteralPath $ConfigPath) {
    $cfg = Get-Content -Raw -Path $ConfigPath | ConvertFrom-Json
    if ($cfg.PSObject.Properties["package_name"] -and $cfg.package_name) { $PkgName = [string]$cfg.package_name }
    if ($cfg.PSObject.Properties["edition_name"] -and $cfg.edition_name) {
        $EditionName = [string]$cfg.edition_name
    } elseif ($cfg.PSObject.Properties["app_name"] -and $cfg.app_name) {
        $EditionName = [string]$cfg.app_name
    }
    if (-not $Version) {
        foreach ($prop in @("soundcraft47_version", "filmcraft47_version", "effectcraft47_version")) {
            if ($cfg.PSObject.Properties[$prop] -and $cfg.$prop) { $Version = [string]$cfg.$prop; break }
        }
        if (-not $Version -and $cfg.PSObject.Properties["upstream_version"] -and $cfg.PSObject.Properties["patch_revision"]) {
            $Version = "$($cfg.upstream_version)-47.$($cfg.patch_revision)"
        }
    }
}
if (-not $Version) { throw "Could not determine version in $RootDir." }

$exactExeName = "$EditionName v$Version.exe"
if (-not $ExePath -or -not (Test-Path -LiteralPath $ExePath)) {
    $exactInRoot = Join-Path $RootDir $exactExeName
    if (Test-Path -LiteralPath $exactInRoot) { $ExePath = $exactInRoot }
}
if (-not $ExePath -or -not (Test-Path -LiteralPath $ExePath)) {
    throw "Built executable '$exactExeName' not found. Run .\build.cmd first."
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$baseName = "$($PkgName.ToLowerInvariant())-47-v$Version-win-x64"
$outExe   = Join-Path $OutDir $exactExeName
$outZip   = Join-Path $OutDir "$baseName.zip"
$outSums  = Join-Path $OutDir "SHA256SUMS.txt"

Copy-Item -LiteralPath $ExePath -Destination $outExe -Force

$stageDir = Join-Path $OutDir "_stage_zip"
if (Test-Path -LiteralPath $stageDir) { Remove-Item -Recurse -Force -LiteralPath $stageDir }
New-Item -ItemType Directory -Force -Path $stageDir | Out-Null
try {
    Copy-Item -LiteralPath $ExePath -Destination (Join-Path $stageDir $exactExeName) -Force
    if (Test-Path -LiteralPath $BuildInfoPath) {
        Copy-Item -LiteralPath $BuildInfoPath -Destination (Join-Path $stageDir "build-info.json") -Force
    }
    foreach ($doc in @("README.md", "CHANGELOG.md")) {
        $srcDoc = Join-Path $RootDir $doc
        if (Test-Path -LiteralPath $srcDoc) {
            Copy-Item -LiteralPath $srcDoc -Destination (Join-Path $stageDir $doc) -Force
        }
    }
    if (Test-Path -LiteralPath $outZip) { Remove-Item -Force -LiteralPath $outZip }
    [System.IO.Compression.ZipFile]::CreateFromDirectory($stageDir, $outZip, [System.IO.Compression.CompressionLevel]::Optimal, $false)
} finally {
    if (Test-Path -LiteralPath $stageDir) { Remove-Item -Recurse -Force -LiteralPath $stageDir }
}

$exeHash = (Get-FileHash -LiteralPath $outExe -Algorithm SHA256).Hash.ToLowerInvariant()
$zipHash = (Get-FileHash -LiteralPath $outZip -Algorithm SHA256).Hash.ToLowerInvariant()
$sums = @(
    "$exeHash  $exactExeName"
    "$zipHash  $baseName.zip"
) -join "`n"
[System.IO.File]::WriteAllText($outSums, "$sums`n", [System.Text.UTF8Encoding]::new($false))

$exeMb = [math]::Round((Get-Item -LiteralPath $outExe).Length / 1MB, 2)
$zipMb = [math]::Round((Get-Item -LiteralPath $outZip).Length / 1MB, 2)
Write-Host "[PACKAGE] Release artifacts ready in $OutDir :" -ForegroundColor Green
Write-Host "  - $exactExeName ($exeMb MB)  sha256=$exeHash" -ForegroundColor White
Write-Host "  - $baseName.zip ($zipMb MB)  sha256=$zipHash" -ForegroundColor White
Write-Host "  - SHA256SUMS.txt" -ForegroundColor White

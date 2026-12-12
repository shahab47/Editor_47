<#
.SYNOPSIS
    Packages a built SoundCraft 47 binary into versioned GitHub Release artifacts:
      - soundcraft-47-v<version>-win-x64.exe      (direct runnable executable)
      - soundcraft-47-v<version>-win-x64.zip      (compressed archive with exe + build-info.json)
      - SHA256SUMS.txt                            (SHA-256 verification hashes)
#>
param(
    [string]$DistDir,
    [string]$OutDir,
    [string]$Version
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
if (-not $DistDir) { $DistDir = Join-Path $RootDir "dist" }
if (-not $OutDir)  { $OutDir  = Join-Path $DistDir "release" }

$BuildInfoPath = Join-Path $DistDir "build-info.json"
$ConfigPath    = Join-Path $RootDir "config.json"

$EditionName = "SoundCraft 47"
$ExePath = $null
if (Test-Path -LiteralPath $BuildInfoPath) {
    $info = Get-Content -Raw -Path $BuildInfoPath | ConvertFrom-Json
    if ($info.PSObject.Properties["edition_name"] -and $info.edition_name) { $EditionName = [string]$info.edition_name }
    if (-not $Version -and $info.soundcraft47_version) { $Version = [string]$info.soundcraft47_version }
    if ($info.binary -and (Test-Path -LiteralPath $info.binary)) { $ExePath = [string]$info.binary }
}
if (Test-Path -LiteralPath $ConfigPath) {
    $cfg = Get-Content -Raw -Path $ConfigPath | ConvertFrom-Json
    if ($cfg.PSObject.Properties["edition_name"] -and $cfg.edition_name) { $EditionName = [string]$cfg.edition_name }
    if (-not $Version -and $cfg.soundcraft47_version) { $Version = [string]$cfg.soundcraft47_version }
}
if (-not $Version) { throw "Could not determine SoundCraft 47 version." }
$exactExeName = "$EditionName v$Version.exe"
if (-not $ExePath) {
    $exactInRoot = Join-Path $RootDir $exactExeName
    if (Test-Path -LiteralPath $exactInRoot) { $ExePath = $exactInRoot }
}
if (-not $ExePath -or -not (Test-Path -LiteralPath $ExePath)) {
    throw "Built executable '$exactExeName' not found in $RootDir. Run .\build.cmd first."
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$baseName = "soundcraft-47-v$Version-win-x64"
$outExe   = Join-Path $OutDir $exactExeName
$outZip   = Join-Path $OutDir "$baseName.zip"
$outSums  = Join-Path $OutDir "SHA256SUMS.txt"

Copy-Item -LiteralPath $ExePath -Destination $outExe -Force

# Stage zip contents with exact versioned binary name + build-info.json
$stageDir = Join-Path $OutDir "_stage_zip"
if (Test-Path -LiteralPath $stageDir) { Remove-Item -Recurse -Force $stageDir }
New-Item -ItemType Directory -Force -Path $stageDir | Out-Null
try {
    Copy-Item -LiteralPath $ExePath -Destination (Join-Path $stageDir $exactExeName) -Force
    if (Test-Path -LiteralPath $BuildInfoPath) {
        Copy-Item -LiteralPath $BuildInfoPath -Destination (Join-Path $stageDir "build-info.json") -Force
    }
    if (Test-Path -LiteralPath $outZip) { Remove-Item -Force $outZip }
    Compress-Archive -Path (Join-Path $stageDir "*") -DestinationPath $outZip -CompressionLevel Optimal
} finally {
    if (Test-Path -LiteralPath $stageDir) { Remove-Item -Recurse -Force $stageDir }
}

$exeHash = (Get-FileHash -LiteralPath $outExe -Algorithm SHA256).Hash.ToLowerInvariant()
$zipHash = (Get-FileHash -LiteralPath $outZip -Algorithm SHA256).Hash.ToLowerInvariant()
$sums = @(
    "$exeHash  $exactExeName"
    "$zipHash  $baseName.zip"
) -join "`n"
[System.IO.File]::WriteAllText($outSums, "$sums`n", (New-Object System.Text.UTF8Encoding($false)))

$exeMb = [math]::Round((Get-Item $outExe).Length / 1MB, 2)
$zipMb = [math]::Round((Get-Item $outZip).Length / 1MB, 2)
Write-Host "[PACKAGE] Release artifacts ready in $OutDir :" -ForegroundColor Green
Write-Host "  - $exactExeName ($exeMb MB)  sha256=$exeHash" -ForegroundColor White
Write-Host "  - $baseName.zip ($zipMb MB)  sha256=$zipHash" -ForegroundColor White
Write-Host "  - SHA256SUMS.txt" -ForegroundColor White

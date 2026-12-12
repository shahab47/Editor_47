<#
.SYNOPSIS
    Fast local resolver for GitHub git dependencies pinned by `rev` in Cargo.lock / Cargo.toml.
    Instead of letting Cargo/libgit2 clone 250+ MB of full git history, this downloads only the
    exact pinned commit ZIP archive (~13 MB total), caches it under upstream\deps\, and rewrites
    the ephemeral build-src Cargo.toml files to local `path = ...` dependencies.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$BuildDir,

    [Parameter(Mandatory = $true)]
    [string]$CacheDir
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Add-Type -AssemblyName System.IO.Compression.FileSystem

New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null

# 1. Discover all unique GitHub git+https://... rev dependencies from Cargo.lock
$lockPath = Join-Path $BuildDir "Cargo.lock"
if (-not (Test-Path $lockPath)) {
    throw "Cargo.lock not found in $BuildDir"
}

$lockText = Get-Content -Raw -Path $lockPath
$repoPattern = 'source = "git\+(https://github\.com/([^/]+)/([^/?#]+?)(?:\.git)?)(?:\?[^#"]*)?#([0-9a-f]{40})"'
$matches = [regex]::Matches($lockText, $repoPattern)

$repos = @{}
foreach ($m in $matches) {
    $url = $m.Groups[1].Value
    $owner = $m.Groups[2].Value
    $repo = $m.Groups[3].Value
    $rev = $m.Groups[4].Value
    $key = "$owner/$repo@$rev"
    if (-not $repos.ContainsKey($key)) {
        $repos[$key] = [PSCustomObject]@{
            Url   = $url
            Owner = $owner
            Repo  = $repo
            Rev   = $rev
            Key   = $key
        }
    }
}

Write-Host "Resolving $($repos.Count) pinned GitHub dependencies via fast commit archives..." -ForegroundColor Cyan

# Map of "repoUrl|rev|pkgName" -> local crate directory (forward slashes)
$pkgMap = @{}
$extractedRoots = [System.Collections.Generic.List[string]]::new()

foreach ($entry in $repos.Values) {
    $shortRev = $entry.Rev.Substring(0, 12)
    $destDir = Join-Path $CacheDir "$($entry.Repo)-$shortRev"
    $zipPath = Join-Path $CacheDir "$($entry.Repo)-$shortRev.zip"

    $rootDir = $null
    if (Test-Path $destDir) {
        $sub = Get-ChildItem -Path $destDir -Directory | Select-Object -First 1
        if ($sub) { $rootDir = $sub.FullName }
    }

    if (-not $rootDir) {
        $tmpDir = "$destDir.tmp"
        if (Test-Path $tmpDir) { Remove-Item -Recurse -Force $tmpDir }
        if (Test-Path $destDir) { Remove-Item -Recurse -Force $destDir }
        New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null
        if (-not (Test-Path $zipPath) -or (Get-Item $zipPath).Length -lt 1024) {
            $zipUrl = "https://github.com/$($entry.Owner)/$($entry.Repo)/archive/$($entry.Rev).zip"
            Write-Host "  [download] $($entry.Owner)/$($entry.Repo) @ $shortRev ..." -ForegroundColor Cyan
            & curl.exe -fsSL --retry 3 -o $zipPath $zipUrl
            if ($LASTEXITCODE -ne 0) {
                throw "curl.exe failed to download $zipUrl (exit $LASTEXITCODE)"
            }
        } else {
            Write-Host "  [extract] reusing downloaded zip for $($entry.Owner)/$($entry.Repo) @ $shortRev ..." -ForegroundColor Cyan
        }
        [System.IO.Compression.ZipFile]::ExtractToDirectory($zipPath, $tmpDir)
        Move-Item -LiteralPath $tmpDir -Destination $destDir
        Remove-Item -Force $zipPath -ErrorAction SilentlyContinue
        $sub = Get-ChildItem -Path $destDir -Directory | Select-Object -First 1
        if (-not $sub) { throw "Extracted archive empty: $destDir" }
        $rootDir = $sub.FullName
    } else {
        Write-Host "  [cache] $($entry.Owner)/$($entry.Repo) @ $shortRev" -ForegroundColor DarkGray
    }

    $extractedRoots.Add($rootDir)

    # Index every crate (Cargo.toml with [package] name = "...") inside this repo
    $tomlFiles = Get-ChildItem -Path $rootDir -Filter "Cargo.toml" -Recurse -File
    foreach ($tf in $tomlFiles) {
        $txt = Get-Content -Raw -Path $tf.FullName
        if ($txt -match '(?ms)\[package\].*?^\s*name\s*=\s*"([^"]+)"') {
            $pkgName = $Matches[1]
            $crateDir = (Split-Path -Parent $tf.FullName).Replace('\', '/')
            $normUrl = $entry.Url.TrimEnd('/')
            $normNoGit = if ($normUrl.EndsWith('.git')) { $normUrl.Substring(0, $normUrl.Length - 4) } else { $normUrl }
            foreach ($u in @($normNoGit, "$normNoGit.git")) {
                $pkgMap["$u|$($entry.Rev)|$pkgName"] = $crateDir
            }
        }
    }
}

function Rewrite-ManifestGitDeps {
    param([string]$ManifestPath)
    if (-not (Test-Path $ManifestPath)) { return 0 }
    $lines = Get-Content -Path $ManifestPath
    $changed = 0
    $newLines = [System.Collections.Generic.List[string]]::new()

    foreach ($line in $lines) {
        # Match inline table dependency: pkg = { ... git = "https://github.com/...", ... rev = "..." ... }
        if ($line -match '^\s*([A-Za-z0-9_-]+)\s*=\s*\{.*git\s*=\s*"([^"]+)".*rev\s*=\s*"([0-9a-f]{40})"') {
            $depKey = $Matches[1]
            $gitUrl = $Matches[2].TrimEnd('/')
            $rev = $Matches[3]
            # Check if package = "..." overrides depKey
            $pkgName = if ($line -match 'package\s*=\s*"([^"]+)"') { $Matches[1] } else { $depKey }
            $lookup = "$gitUrl|$rev|$pkgName"
            if ($pkgMap.ContainsKey($lookup)) {
                $localPath = $pkgMap[$lookup]
                # Replace git = "..." and rev = "..." with path = "..."
                $updated = $line
                $updated = [regex]::Replace($updated, 'git\s*=\s*"[^"]+"\s*,\s*', '')
                $updated = [regex]::Replace($updated, ',\s*git\s*=\s*"[^"]+"', '')
                $updated = [regex]::Replace($updated, 'rev\s*=\s*"[0-9a-f]{40}"', "path = `"$localPath`"")
                $newLines.Add($updated)
                $changed++
                continue
            }
        }
        $newLines.Add($line)
    }

    if ($changed -gt 0) {
        [System.IO.File]::WriteAllText($ManifestPath, ([string]::Join("`n", $newLines) + "`n"), [System.Text.UTF8Encoding]::new($false))
    }
    return $changed
}

# Rewrite all workspace Cargo.toml files in build-src and any cached dependency workspace Cargo.toml files
$totalRewritten = 0
foreach ($mf in (Get-ChildItem -Path $BuildDir -Filter "Cargo.toml" -Recurse -File)) {
    $totalRewritten += Rewrite-ManifestGitDeps -ManifestPath $mf.FullName
}
foreach ($cr in $extractedRoots) {
    foreach ($mf in (Get-ChildItem -Path $cr -Filter "Cargo.toml" -Recurse -File)) {
        $totalRewritten += Rewrite-ManifestGitDeps -ManifestPath $mf.FullName
    }
}

Write-Host "[OK] Rewrote $totalRewritten git dependency entries to cached local paths." -ForegroundColor Green

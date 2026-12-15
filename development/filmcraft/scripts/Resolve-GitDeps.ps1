<#
.SYNOPSIS
    Fast local resolver for GitHub git dependencies pinned by `rev` in Cargo.lock / Cargo.toml.
    Downloads pinned commit ZIP archives into `upstream_local/deps/`, scans only crate directories
    (skipping `.git`, `tests`, `golden`, `assets`, `target`), and rewrites manifests to local
    `path = ...` dependencies (supports multi-revision repos like `craft-libs` without SMB clones).
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$BuildDir,

    [Parameter(Mandatory = $true)]
    [string]$CacheDir,

    [switch]$Offline
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Add-Type -AssemblyName System.IO.Compression.FileSystem

New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null

$lockPath = Join-Path $BuildDir "Cargo.lock"
if (-not (Test-Path -LiteralPath $lockPath)) {
    throw "Cargo.lock not found in $BuildDir"
}

$skipDirs = [System.Collections.Generic.HashSet[string]]::new(
    [string[]]@('.git', 'target', 'node_modules', 'tests', 'test', 'golden', 'assets', 'docs', 'examples', 'fixtures', 'screenshots', 'web', '.github'),
    [System.StringComparer]::OrdinalIgnoreCase
)

function Get-ManifestsFast {
    param([string]$Root, [int]$MaxDepth = 3)
    $res = [System.Collections.Generic.List[string]]::new()
    $stack = [System.Collections.Generic.Stack[object]]::new()
    $stack.Push(@($Root, 0))
    while ($stack.Count -gt 0) {
        $item = $stack.Pop()
        $d = [string]$item[0]
        $depth = [int]$item[1]
        $mf = Join-Path $d 'Cargo.toml'
        if (Test-Path -LiteralPath $mf) { $res.Add($mf) }
        if ($depth -ge $MaxDepth) { continue }
        foreach ($sub in [System.IO.Directory]::EnumerateDirectories($d)) {
            $name = [System.IO.Path]::GetFileName($sub)
            if ($skipDirs.Contains($name)) { continue }
            $stack.Push(@($sub, ($depth + 1)))
        }
    }
    return $res
}

$lockText = Get-Content -Raw -Path $lockPath
$repoPattern = 'source = "git\+(https://github\.com/([^/]+)/([^/?#]+?)(?:\.git)?)(?:\?[^#"]*)?#([0-9a-f]{40})"'
$matches = [regex]::Matches($lockText, $repoPattern)

# Detect packages that appear at 2+ distinct git revisions in Cargo.lock.
# Cargo cannot lock two `path` packages with the same (name, version), so revs 2..N are
# cleanly aliased (`package = "<name>-<rev8>"`) while preserving the Rust crate identifier.
$lockPkgMatches = [regex]::Matches($lockText, '(?m)^\[\[package\]\]\r?\nname = "([^"]+)"\r?\nversion = "[^"]+"\r?\nsource = "git\+https://github\.com/[^#"]+#([0-9a-f]{40})"')
$pkgRevs = @{}
foreach ($pm in $lockPkgMatches) {
    $pn = $pm.Groups[1].Value
    $pr = $pm.Groups[2].Value
    if (-not $pkgRevs.ContainsKey($pn)) {
        $pkgRevs[$pn] = [System.Collections.Generic.SortedSet[string]]::new([System.StringComparer]::Ordinal)
    }
    [void]$pkgRevs[$pn].Add($pr)
}
$aliasByPkgRev = @{}
foreach ($kv in $pkgRevs.GetEnumerator()) {
    if ($kv.Value.Count -gt 1) {
        $idx = 0
        foreach ($r in $kv.Value) {
            if ($idx -gt 0) {
                $aliasByPkgRev["$($kv.Key)|$r"] = "$($kv.Key)-$($r.Substring(0, 8))"
            }
            $idx++
        }
    }
}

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

Write-Host "Resolving $($repos.Count) pinned GitHub dependencies via fast local path cache..." -ForegroundColor Cyan

$pkgMap = @{}
$aliasByPath = @{}
$extractedRoots = [System.Collections.Generic.List[string]]::new()

foreach ($entry in $repos.Values) {
    $shortRev = $entry.Rev.Substring(0, 12)
    $destDir = Join-Path $CacheDir "$($entry.Repo)-$shortRev"
    $zipPath = Join-Path $CacheDir "$($entry.Repo)-$shortRev.zip"

    $rootDir = $null
    if (Test-Path -LiteralPath $destDir) {
        $sub = Get-ChildItem -Path $destDir -Directory | Select-Object -First 1
        if ($sub) { $rootDir = $sub.FullName }
    }

    if (-not $rootDir) {
        $tmpDir = "$destDir.tmp"
        if (Test-Path -LiteralPath $tmpDir) { Remove-Item -Recurse -Force -LiteralPath $tmpDir }
        if (Test-Path -LiteralPath $destDir) { Remove-Item -Recurse -Force -LiteralPath $destDir }
        New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null

        if (-not (Test-Path -LiteralPath $zipPath) -or (Get-Item -LiteralPath $zipPath).Length -lt 1024) {
            if ($Offline) {
                throw "Offline mode active, missing cached dependency archive: $zipPath ($($entry.Key))"
            }
            $zipUrl = "https://github.com/$($entry.Owner)/$($entry.Repo)/archive/$($entry.Rev).zip"
            Write-Host "  [download] $($entry.Owner)/$($entry.Repo) @ $shortRev ..." -ForegroundColor Cyan
            & curl.exe -fsSL --retry 3 -o $zipPath $zipUrl
            if ($LASTEXITCODE -ne 0) {
                throw "curl.exe failed to download $zipUrl (exit $LASTEXITCODE)"
            }
        } else {
            Write-Host "  [extract] reusing cached archive for $($entry.Owner)/$($entry.Repo) @ $shortRev ..." -ForegroundColor Cyan
        }

        [System.IO.Compression.ZipFile]::ExtractToDirectory($zipPath, $tmpDir)
        Move-Item -LiteralPath $tmpDir -Destination $destDir
        Remove-Item -Force -LiteralPath $zipPath -ErrorAction SilentlyContinue
        $sub = Get-ChildItem -Path $destDir -Directory | Select-Object -First 1
        if (-not $sub) { throw "Extracted archive empty: $destDir" }
        $rootDir = $sub.FullName
    } else {
        Write-Host "  [cache] $($entry.Owner)/$($entry.Repo) @ $shortRev" -ForegroundColor DarkGray
    }

    $extractedRoots.Add($rootDir)

    $marker = Join-Path $destDir '.editor47-git-mirror'
    $localRev = if (Test-Path -LiteralPath $marker) { (Get-Content -Raw -Path $marker).Trim() } else { '' }
    $fileUrlLocal = 'file:///' + $rootDir.Replace('\', '/').TrimStart('/')
    $normUrl = $entry.Url.TrimEnd('/')
    $normNoGit = if ($normUrl.EndsWith('.git')) { $normUrl.Substring(0, $normUrl.Length - 4) } else { $normUrl }

    $rev8 = $entry.Rev.Substring(0, 8)
    $repoAliases = @{}

    foreach ($tf in (Get-ManifestsFast -Root $rootDir -MaxDepth 3)) {
        $txt = Get-Content -Raw -Path $tf
        if ($txt -match '(?ms)\[package\].*?^\s*name\s*=\s*"([^"]+)"') {
            $rawName = $Matches[1]
            $origName = if ($rawName.EndsWith("-$rev8")) { $rawName.Substring(0, $rawName.Length - ($rev8.Length + 1)) } else { $rawName }
            $crateDir = (Split-Path -Parent $tf).Replace('\', '/')
            $aliasKey = "$origName|$($entry.Rev)"
            $targetPkgName = $origName
            if ($aliasByPkgRev.ContainsKey($aliasKey)) {
                $targetPkgName = $aliasByPkgRev[$aliasKey]
                $aliasByPath[$crateDir] = $targetPkgName
                $repoAliases[$origName] = $targetPkgName
                if ($rawName -ne $targetPkgName) {
                    $updatedTxt = [regex]::Replace(
                        $txt,
                        '(?m)(^\s*name\s*=\s*)"' + [regex]::Escape($rawName) + '"',
                        ('$1"' + $targetPkgName + '"'),
                        1
                    )
                    [System.IO.File]::WriteAllText($tf, $updatedTxt, [System.Text.UTF8Encoding]::new($false))
                    Write-Host "  [alias] $origName @ $rev8 -> $targetPkgName" -ForegroundColor Yellow
                }
            }
            $entryInfo = [PSCustomObject]@{ Path = $crateDir; PackageName = $targetPkgName }
            foreach ($u in @($normNoGit, "$normNoGit.git")) {
                $pkgMap["$u|$($entry.Rev)|$origName"] = $entryInfo
            }
            if ($localRev) {
                $pkgMap["$fileUrlLocal|$localRev|$origName"] = $entryInfo
            }
        }
    }

    if ($repoAliases.Count -gt 0) {
        $wsManifest = Join-Path $rootDir 'Cargo.toml'
        if (Test-Path -LiteralPath $wsManifest) {
            $wsLines = Get-Content -Path $wsManifest
            $wsChanged = 0
            $newWsLines = [System.Collections.Generic.List[string]]::new()
            foreach ($wl in $wsLines) {
                if ($wl -match '^\s*([A-Za-z0-9_-]+)\s*=\s*\{' -and $repoAliases.ContainsKey($Matches[1])) {
                    $k = $Matches[1]
                    $ap = $repoAliases[$k]
                    if ($wl -notmatch 'package\s*=') {
                        $wl = [regex]::Replace($wl, '^(\s*[A-Za-z0-9_-]+\s*=\s*\{)\s*', "`$1 package = `"$ap`", ")
                        $wsChanged++
                    }
                }
                $newWsLines.Add($wl)
            }
            if ($wsChanged -gt 0) {
                [System.IO.File]::WriteAllText($wsManifest, ([string]::Join("`n", $newWsLines) + "`n"), [System.Text.UTF8Encoding]::new($false))
            }
        }
    }
}

function Set-PackageField {
    param([string]$Line, [string]$OrigKey, [string]$TargetPkgName)
    if ($TargetPkgName -eq $OrigKey) { return $Line }
    if ($Line -match 'package\s*=\s*"([^"]+)"') {
        if ($Matches[1] -eq $TargetPkgName) { return $Line }
        return [regex]::Replace($Line, 'package\s*=\s*"[^"]+"', "package = `"$TargetPkgName`"")
    }
    return [regex]::Replace($Line, '^(\s*[A-Za-z0-9_-]+\s*=\s*\{)\s*', "`$1 package = `"$TargetPkgName`", ")
}

function Rewrite-ManifestGitDeps {
    param([string]$ManifestPath)
    if (-not (Test-Path -LiteralPath $ManifestPath)) { return 0 }
    $lines = Get-Content -Path $ManifestPath
    $changed = 0
    $newLines = [System.Collections.Generic.List[string]]::new()

    foreach ($line in $lines) {
        if ($line -match '^\s*([A-Za-z0-9_-]+)\s*=\s*\{') {
            $depKey = $Matches[1]
            if ($line -match 'git\s*=\s*"([^"]+)"' -and $line -match 'rev\s*=\s*"([0-9a-f]{40})"') {
                $gitUrl = [regex]::Match($line, 'git\s*=\s*"([^"]+)"').Groups[1].Value.TrimEnd('/')
                $rev = [regex]::Match($line, 'rev\s*=\s*"([0-9a-f]{40})"').Groups[1].Value
                $pkgName = if ($line -match 'package\s*=\s*"([^"]+)"') { $Matches[1] } else { $depKey }
                $lookup = "$gitUrl|$rev|$pkgName"
                if ($pkgMap.ContainsKey($lookup)) {
                    $info = $pkgMap[$lookup]
                    $updated = $line
                    $updated = [regex]::Replace($updated, 'git\s*=\s*"[^"]+"\s*,\s*', '')
                    $updated = [regex]::Replace($updated, ',\s*git\s*=\s*"[^"]+"', '')
                    $updated = [regex]::Replace($updated, 'rev\s*=\s*"[0-9a-f]{40}"', "path = `"$($info.Path)`"")
                    $updated = Set-PackageField -Line $updated -OrigKey $depKey -TargetPkgName $info.PackageName
                    $newLines.Add($updated)
                    $changed++
                    continue
                }
            } elseif ($line -match 'path\s*=\s*"([^"]+)"') {
                $p = [regex]::Match($line, 'path\s*=\s*"([^"]+)"').Groups[1].Value
                if ($aliasByPath.ContainsKey($p)) {
                    $ap = $aliasByPath[$p]
                    $updated = Set-PackageField -Line $line -OrigKey $depKey -TargetPkgName $ap
                    if ($updated -ne $line) {
                        $newLines.Add($updated)
                        $changed++
                        continue
                    }
                }
            }
        }
        $newLines.Add($line)
    }

    if ($changed -gt 0) {
        [System.IO.File]::WriteAllText($ManifestPath, ([string]::Join("`n", $newLines) + "`n"), [System.Text.UTF8Encoding]::new($false))
    }
    return $changed
}

$totalRewritten = 0
foreach ($tf in (Get-ManifestsFast -Root $BuildDir -MaxDepth 3)) {
    $totalRewritten += Rewrite-ManifestGitDeps -ManifestPath $tf
}
foreach ($cr in $extractedRoots) {
    foreach ($tf in (Get-ManifestsFast -Root $cr -MaxDepth 3)) {
        $totalRewritten += Rewrite-ManifestGitDeps -ManifestPath $tf
    }
}

Write-Host "[OK] Rewrote $totalRewritten git dependency entries to cached local paths." -ForegroundColor Green

<#
.SYNOPSIS
    Pure-PowerShell unified diff patch applier with fuzzy offset support and -CheckOnly mode.
    Preserves UTF-8 (no BOM) and LF line endings cleanly across Windows and CI.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$PatchPath,

    [Parameter(Mandatory = $true)]
    [string]$RootDir,

    [switch]$CheckOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $PatchPath)) {
    throw "Patch file not found: $PatchPath"
}

$raw = [System.IO.File]::ReadAllText($PatchPath, [System.Text.UTF8Encoding]::new($false))
$lines = $raw -split "`r?`n"

# Remove trailing empty element produced by final newline
if ($lines.Count -gt 0 -and $lines[$lines.Count - 1] -eq "") {
    $lines = $lines[0..($lines.Count - 2)]
}

function Normalize-PathRel {
    param([string]$HeaderPath)
    $p = $HeaderPath.Trim()
    # Strip trailing tab metadata (e.g. timestamps from git diff / diff -u)
    $tabIdx = $p.IndexOf("`t")
    if ($tabIdx -ge 0) {
        $p = $p.Substring(0, $tabIdx).Trim()
    }
    if ($p -eq "/dev/null") { return $null }
    if ($p.StartsWith("a/") -or $p.StartsWith("b/")) {
        return $p.Substring(2)
    }
    return $p
}

$filePatches = [System.Collections.Generic.List[object]]::new()
$i = 0

while ($i -lt $lines.Count) {
    $line = $lines[$i]
    if ($line -match '^---\s+(.+)$') {
        $oldRel = Normalize-PathRel $Matches[1]
        $i++
        if ($i -ge $lines.Count -or $lines[$i] -notmatch '^\+\+\+\s+(.+)$') {
            throw "Malformed patch near line $($i + 1) in ${PatchPath}: expected +++ header"
        }
        $newRel = Normalize-PathRel $Matches[1]
        $i++

        $targetRel = if ($newRel) { $newRel } elseif ($oldRel) { $oldRel } else { throw "Both --- and +++ are /dev/null in $PatchPath" }
        $isNewFile = ($null -eq $oldRel)
        $isDeleteFile = ($null -eq $newRel)

        $hunks = [System.Collections.Generic.List[object]]::new()
        while ($i -lt $lines.Count -and $lines[$i] -notmatch '^(diff --git |---\s+)') {
            if ($lines[$i] -match '^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@') {
                $oldStart = [int]$Matches[1]
                $oldCount = if ($Matches[2]) { [int]$Matches[2] } else { 1 }
                $newStart = [int]$Matches[3]
                $newCount = if ($Matches[4]) { [int]$Matches[4] } else { 1 }
                $i++

                $hunkOps = [System.Collections.Generic.List[object]]::new()
                $seenOld = 0
                $seenNew = 0
                while ($i -lt $lines.Count) {
                    if ($seenOld -ge $oldCount -and $seenNew -ge $newCount) {
                        # Handle optional '\ No newline at end of file'
                        if ($lines[$i] -eq '\ No newline at end of file') {
                            $i++
                        }
                        break
                    }
                    $hline = $lines[$i]
                    if ($hline -eq '\ No newline at end of file') {
                        $i++
                        continue
                    }
                    if ($hline.Length -eq 0) {
                        $hunkOps.Add([PSCustomObject]@{ Op = ' '; Text = "" })
                        $seenOld++
                        $seenNew++
                        $i++
                        continue
                    }
                    $op = $hline[0]
                    $text = if ($hline.Length -gt 1) { $hline.Substring(1) } else { "" }
                    if ($op -eq ' ') {
                        $hunkOps.Add([PSCustomObject]@{ Op = ' '; Text = $text })
                        $seenOld++
                        $seenNew++
                    } elseif ($op -eq '-') {
                        $hunkOps.Add([PSCustomObject]@{ Op = '-'; Text = $text })
                        $seenOld++
                    } elseif ($op -eq '+') {
                        $hunkOps.Add([PSCustomObject]@{ Op = '+'; Text = $text })
                        $seenNew++
                    } else {
                        throw "Unexpected hunk line '$hline' at line $($i + 1) in $PatchPath"
                    }
                    $i++
                }

                $hunks.Add([PSCustomObject]@{
                    OldStart = $oldStart
                    OldCount = $oldCount
                    NewStart = $newStart
                    NewCount = $newCount
                    Ops      = $hunkOps
                })
            } else {
                $i++
            }
        }

        $filePatches.Add([PSCustomObject]@{
            RelPath   = $targetRel
            IsNew     = $isNewFile
            IsDelete  = $isDeleteFile
            Hunks     = $hunks
        })
    } else {
        $i++
    }
}

if ($filePatches.Count -eq 0) {
    throw "No file hunks found in patch: $PatchPath"
}

function Match-AtIndex {
    param(
        [string[]]$FileLines,
        [string[]]$ExpectedOld,
        [int]$Index
    )
    if ($Index -lt 0 -or ($Index + $ExpectedOld.Count) -gt $FileLines.Count) {
        return $false
    }
    for ($k = 0; $k -lt $ExpectedOld.Count; $k++) {
        if ($FileLines[$Index + $k] -cne $ExpectedOld[$k]) {
            return $false
        }
    }
    return $true
}

foreach ($fp in $filePatches) {
    $absPath = Join-Path $RootDir ($fp.RelPath.Replace('/', '\'))
    $useCrlf = $false
    $trailingNewline = $true

    $fileLines = [System.Collections.Generic.List[string]]::new()
    if (-not $fp.IsNew) {
        if (-not (Test-Path -LiteralPath $absPath)) {
            throw "Target file missing for ${PatchPath}: $($fp.RelPath)"
        }
        $origText = [System.IO.File]::ReadAllText($absPath, [System.Text.UTF8Encoding]::new($false))
        $useCrlf = $origText.Contains("`r`n")
        $trailingNewline = $origText.EndsWith("`n")
        if ($origText.Length -gt 0) {
            $split = $origText -split "`r?`n"
            if ($trailingNewline -and $split.Count -gt 0 -and $split[$split.Count - 1] -eq "") {
                $split = if ($split.Count -gt 1) { $split[0..($split.Count - 2)] } else { @() }
            }
            foreach ($s in $split) { $fileLines.Add($s) }
        }
    }

    $runningOffset = 0
    foreach ($hunk in $fp.Hunks) {
        $expectedOld = [System.Collections.Generic.List[string]]::new()
        $replacement = [System.Collections.Generic.List[string]]::new()
        foreach ($op in $hunk.Ops) {
            if ($op.Op -eq ' ') {
                $expectedOld.Add($op.Text)
                $replacement.Add($op.Text)
            } elseif ($op.Op -eq '-') {
                $expectedOld.Add($op.Text)
            } elseif ($op.Op -eq '+') {
                $replacement.Add($op.Text)
            }
        }

        if ($fp.IsNew) {
            foreach ($r in $replacement) { $fileLines.Add($r) }
            continue
        }

        $baseIdx = [Math]::Max(0, $hunk.OldStart - 1 + $runningOffset)
        $matchIdx = -1
        $currentArr = $fileLines.ToArray()
        $expArr = $expectedOld.ToArray()

        if (Match-AtIndex -FileLines $currentArr -ExpectedOld $expArr -Index $baseIdx) {
            $matchIdx = $baseIdx
        } else {
            for ($delta = 1; $delta -le 120; $delta++) {
                if (Match-AtIndex -FileLines $currentArr -ExpectedOld $expArr -Index ($baseIdx + $delta)) {
                    $matchIdx = $baseIdx + $delta
                    break
                }
                if (($baseIdx - $delta) -ge 0 -and (Match-AtIndex -FileLines $currentArr -ExpectedOld $expArr -Index ($baseIdx - $delta))) {
                    $matchIdx = $baseIdx - $delta
                    break
                }
            }
        }

        if ($matchIdx -lt 0) {
            $preview = if ($expArr.Count -gt 0) { $expArr[0] } else { "<empty>" }
            throw "Hunk failed in $($fp.RelPath) (expected near line $($hunk.OldStart)) from $(Split-Path -Leaf $PatchPath). First expected line: $preview"
        }

        if ($expectedOld.Count -gt 0) {
            $fileLines.RemoveRange($matchIdx, $expectedOld.Count)
        }
        if ($replacement.Count -gt 0) {
            $fileLines.InsertRange($matchIdx, $replacement)
        }

        $runningOffset += ($replacement.Count - $expectedOld.Count)
    }

    if (-not $CheckOnly) {
        if ($fp.IsDelete) {
            if (Test-Path -LiteralPath $absPath) {
                Remove-Item -LiteralPath $absPath -Force
            }
        } else {
            $parentDir = Split-Path -Parent $absPath
            if (-not (Test-Path -LiteralPath $parentDir)) {
                New-Item -ItemType Directory -Force -Path $parentDir | Out-Null
            }
            $nl = if ($useCrlf) { "`r`n" } else { "`n" }
            $outText = [string]::Join($nl, $fileLines)
            if ($trailingNewline -and $fileLines.Count -gt 0) {
                $outText += $nl
            }
            [System.IO.File]::WriteAllText($absPath, $outText, [System.Text.UTF8Encoding]::new($false))
        }
    }
}

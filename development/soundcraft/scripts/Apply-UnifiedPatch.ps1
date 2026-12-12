<#
.SYNOPSIS
    Applies a standard unified diff (.patch) file to a source tree without requiring git.exe or patch.exe.
    Supports exact hunk matching plus automatic unique-context line-offset relocation, and prints
    clear diagnostics (file, hunk, expected vs actual lines) whenever a new upstream version breaks a patch.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$PatchPath,

    [Parameter(Mandatory = $true)]
    [string]$RootDir,

    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Read-LinesPreserveEol {
    param([string]$FilePath)
    $raw = [System.IO.File]::ReadAllText($FilePath, [System.Text.UTF8Encoding]::new($false))
    $eol = if ($raw.Contains("`r`n")) { "`r`n" } else { "`n" }
    $trailingNewline = $raw.EndsWith("`n")
    $normalized = $raw.Replace("`r`n", "`n")
    if ($trailingNewline) {
        $normalized = $normalized.Substring(0, $normalized.Length - 1)
    }
    $lines = if ($normalized.Length -eq 0) { @() } else { $normalized.Split("`n") }
    return [PSCustomObject]@{
        Lines           = [System.Collections.Generic.List[string]]::new([string[]]$lines)
        Eol             = $eol
        TrailingNewline = $trailingNewline
    }
}

function Write-LinesPreserveEol {
    param(
        [string]$FilePath,
        [System.Collections.Generic.List[string]]$Lines,
        [string]$Eol,
        [bool]$TrailingNewline
    )
    $text = [string]::Join($Eol, $Lines)
    if ($TrailingNewline) {
        $text += $Eol
    }
    [System.IO.File]::WriteAllText($FilePath, $text, [System.Text.UTF8Encoding]::new($false))
}

function Parse-UnifiedPatch {
    param([string]$Path)
    $raw = [System.IO.File]::ReadAllText($Path, [System.Text.UTF8Encoding]::new($false))
    $rawLines = $raw.Replace("`r`n", "`n").Split("`n")
    $filePatches = [System.Collections.Generic.List[object]]::new()

    $i = 0
    while ($i -lt $rawLines.Count) {
        $line = $rawLines[$i]
        if ($line.StartsWith("--- ")) {
            $oldHeader = $line.Substring(4).Split("`t")[0].Trim()
            $i++
            if ($i -ge $rawLines.Count -or -not $rawLines[$i].StartsWith("+++ ")) {
                throw "Malformed patch '$Path' near line $($i): expected '+++ ' after '--- '."
            }
            $newHeader = $rawLines[$i].Substring(4).Split("`t")[0].Trim()
            $relPath = if ($newHeader.StartsWith("b/")) { $newHeader.Substring(2) } elseif ($oldHeader.StartsWith("a/")) { $oldHeader.Substring(2) } else { $newHeader }
            $i++

            $hunks = [System.Collections.Generic.List[object]]::new()
            while ($i -lt $rawLines.Count -and -not $rawLines[$i].StartsWith("--- ") -and -not $rawLines[$i].StartsWith("diff --git ")) {
                if ($rawLines[$i] -match '^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@') {
                    $oldStart = [int]$Matches[1]
                    $hunkHeader = $rawLines[$i]
                    $i++
                    $expected = [System.Collections.Generic.List[string]]::new()
                    $replacement = [System.Collections.Generic.List[string]]::new()

                    while ($i -lt $rawLines.Count) {
                        $hl = $rawLines[$i]
                        if ($hl.StartsWith("@@ ") -or $hl.StartsWith("--- ") -or $hl.StartsWith("diff --git ")) {
                            break
                        }
                        if ($hl.StartsWith("\ No newline at end of file")) {
                            $i++
                            continue
                        }
                        if ($hl.Length -eq 0) {
                            # Trailing blank line at EOF of patch file
                            if ($i -eq $rawLines.Count - 1) {
                                $i++
                                break
                            }
                            $expected.Add("")
                            $replacement.Add("")
                        } else {
                            $prefix = $hl[0]
                            $body = if ($hl.Length -gt 1) { $hl.Substring(1) } else { "" }
                            switch ($prefix) {
                                ' ' { $expected.Add($body); $replacement.Add($body) }
                                '-' { $expected.Add($body) }
                                '+' { $replacement.Add($body) }
                                default { throw "Unexpected hunk line prefix '$prefix' in '$Path' at line $($i + 1): $hl" }
                            }
                        }
                        $i++
                    }

                    $hunks.Add([PSCustomObject]@{
                        Header      = $hunkHeader
                        OldStart    = $oldStart
                        Expected    = $expected
                        Replacement = $replacement
                    })
                } else {
                    $i++
                }
            }

            $filePatches.Add([PSCustomObject]@{
                RelativePath = $relPath
                Hunks        = $hunks
            })
        } else {
            $i++
        }
    }
    return ,$filePatches
}

function Test-MatchAt {
    param(
        [System.Collections.Generic.List[string]]$FileLines,
        [int]$StartIdx,
        [System.Collections.Generic.List[string]]$Expected
    )
    if ($StartIdx -lt 0 -or ($StartIdx + $Expected.Count) -gt $FileLines.Count) {
        return $false
    }
    for ($k = 0; $k -lt $Expected.Count; $k++) {
        if ($FileLines[$StartIdx + $k] -cne $Expected[$k]) {
            return $false
        }
    }
    return $true
}

function Find-HunkPosition {
    param(
        [System.Collections.Generic.List[string]]$FileLines,
        [int]$PreferredIdx,
        [System.Collections.Generic.List[string]]$Expected
    )
    if (Test-MatchAt -FileLines $FileLines -StartIdx $PreferredIdx -Expected $Expected) {
        return [PSCustomObject]@{ Found = $true; Index = $PreferredIdx; Offset = 0; Ambiguous = $false }
    }
    $foundPositions = [System.Collections.Generic.List[int]]::new()
    $maxStart = $FileLines.Count - $Expected.Count
    for ($idx = 0; $idx -le $maxStart; $idx++) {
        if (Test-MatchAt -FileLines $FileLines -StartIdx $idx -Expected $Expected) {
            $foundPositions.Add($idx)
        }
    }
    if ($foundPositions.Count -eq 1) {
        $foundIdx = $foundPositions[0]
        return [PSCustomObject]@{ Found = $true; Index = $foundIdx; Offset = ($foundIdx - $PreferredIdx); Ambiguous = $false }
    }
    if ($foundPositions.Count -gt 1) {
        # Prefer closest match only if strictly closer; otherwise report ambiguous
        $sorted = @($foundPositions | Sort-Object { [Math]::Abs($_ - $PreferredIdx) })
        if ([Math]::Abs($sorted[0] - $PreferredIdx) -lt [Math]::Abs($sorted[1] - $PreferredIdx)) {
            $foundIdx = $sorted[0]
            return [PSCustomObject]@{ Found = $true; Index = $foundIdx; Offset = ($foundIdx - $PreferredIdx); Ambiguous = $false }
        }
        return [PSCustomObject]@{ Found = $false; Index = -1; Offset = 0; Ambiguous = $true }
    }
    return [PSCustomObject]@{ Found = $false; Index = -1; Offset = 0; Ambiguous = $false }
}

$patchName = Split-Path -Leaf $PatchPath
$filePatches = Parse-UnifiedPatch -Path $PatchPath
if ($filePatches.Count -eq 0) {
    throw "Patch '$patchName' contains no file diffs."
}

$stagedOutputs = [System.Collections.Generic.List[object]]::new()

foreach ($fp in $filePatches) {
    $targetPath = Join-Path $RootDir ($fp.RelativePath.Replace('/', '\'))
    if (-not (Test-Path -LiteralPath $targetPath)) {
        Write-Host "[FAIL] Patch '$patchName': target file not found: $($fp.RelativePath)" -ForegroundColor Red
        exit 1
    }

    $fileData = Read-LinesPreserveEol -FilePath $targetPath
    $lines = $fileData.Lines
    $cumulativeDelta = 0
    $hunkNum = 0

    foreach ($hunk in $fp.Hunks) {
        $hunkNum++
        $preferredIdx = [Math]::Max(0, $hunk.OldStart - 1 + $cumulativeDelta)
        $pos = Find-HunkPosition -FileLines $lines -PreferredIdx $preferredIdx -Expected $hunk.Expected
        if (-not $pos.Found) {
            Write-Host ""
            Write-Host "================================================================" -ForegroundColor Red
            Write-Host "[PATCH FAILED] $patchName" -ForegroundColor Red
            Write-Host "  Target file : $($fp.RelativePath)" -ForegroundColor Yellow
            Write-Host "  Hunk #$hunkNum     : $($hunk.Header)" -ForegroundColor Yellow
            if ($pos.Ambiguous) {
                Write-Host "  Reason      : Ambiguous context match (multiple locations matched)." -ForegroundColor Red
            } else {
                Write-Host "  Reason      : Upstream lines changed; expected hunk context did not match." -ForegroundColor Red
            }
            Write-Host ""
            Write-Host "  Expected context/removed lines:" -ForegroundColor Cyan
            foreach ($el in $hunk.Expected) {
                Write-Host "    | $el"
            }
            Write-Host ""
            $previewStart = [Math]::Max(0, $preferredIdx - 3)
            $previewEnd = [Math]::Min($lines.Count - 1, $preferredIdx + $hunk.Expected.Count + 5)
            Write-Host "  Actual upstream lines around line $($previewStart + 1)..$($previewEnd + 1):" -ForegroundColor Magenta
            for ($p = $previewStart; $p -le $previewEnd; $p++) {
                Write-Host ("    {0,4}: {1}" -f ($p + 1), $lines[$p])
            }
            Write-Host "================================================================" -ForegroundColor Red
            Write-Host "Action needed: Edit 'patches\$patchName' to match the new upstream lines above, then re-run." -ForegroundColor Yellow
            exit 1
        }

        if ($pos.Offset -ne 0) {
            Write-Host "  [info] $($fp.RelativePath) hunk #$hunkNum applied with offset $($pos.Offset) lines" -ForegroundColor DarkGray
        }

        $lines.RemoveRange($pos.Index, $hunk.Expected.Count)
        $lines.InsertRange($pos.Index, $hunk.Replacement)
        $cumulativeDelta += ($hunk.Replacement.Count - $hunk.Expected.Count)
    }

    $stagedOutputs.Add([PSCustomObject]@{
        TargetPath      = $targetPath
        Lines           = $lines
        Eol             = $fileData.Eol
        TrailingNewline = $fileData.TrailingNewline
    })
}

if (-not $DryRun) {
    foreach ($out in $stagedOutputs) {
        Write-LinesPreserveEol -FilePath $out.TargetPath -Lines $out.Lines -Eol $out.Eol -TrailingNewline $out.TrailingNewline
    }
}

$mode = if ($DryRun) { "CHECK OK" } else { "APPLIED" }
Write-Host "[$mode] $patchName ($($filePatches.Count) file(s))" -ForegroundColor Green
exit 0

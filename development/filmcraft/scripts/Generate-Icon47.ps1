<#
.SYNOPSIS
    Generates crisp 47-branded application icons (multi-size hicolor PNGs + Windows .ico)
    from an upstream master PNG icon by compositing a high-contrast crimson "47" badge.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$SourcePng,

    [Parameter(Mandatory = $true)]
    [string]$OutputDir,

    [Parameter(Mandatory = $true)]
    [string]$AppSlug,

    [Parameter(Mandatory = $true)]
    [string]$AppId,

    [string]$BadgeText = "47"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Add-Type -AssemblyName System.Drawing

if (-not (Test-Path -LiteralPath $SourcePng)) {
    throw "Source master PNG not found: $SourcePng"
}

$masterSize = 1024
$master = [System.Drawing.Bitmap]::new($masterSize, $masterSize, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
$g = [System.Drawing.Graphics]::FromImage($master)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
$g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
$g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
$g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit

$srcBmp = [System.Drawing.Bitmap]::new($SourcePng)
try {
    $g.DrawImage($srcBmp, 0, 0, $masterSize, $masterSize)
} finally {
    $srcBmp.Dispose()
}

# Rounded crimson "47" badge at bottom-right (matching SoundCraft 47 badge style)
$badgeW = 470.0
$badgeH = 310.0
$margin = 44.0
$badgeX = [float]($masterSize - $badgeW - $margin)
$badgeY = [float]($masterSize - $badgeH - $margin)
$radius = 74.0

function New-RoundedRectPath {
    param([float]$X, [float]$Y, [float]$W, [float]$H, [float]$R)
    $path = [System.Drawing.Drawing2D.GraphicsPath]::new()
    $d = $R * 2.0
    $path.AddArc($X, $Y, $d, $d, 180, 90)
    $path.AddArc($X + $W - $d, $Y, $d, $d, 270, 90)
    $path.AddArc($X + $W - $d, $Y + $H - $d, $d, $d, 0, 90)
    $path.AddArc($X, $Y + $H - $d, $d, $d, 90, 90)
    $path.CloseFigure()
    return $path
}

$shadowPath = New-RoundedRectPath ($badgeX + 6) ($badgeY + 12) $badgeW $badgeH $radius
$shadowBrush = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(145, 0, 0, 0))
$g.FillPath($shadowBrush, $shadowPath)
$shadowBrush.Dispose()
$shadowPath.Dispose()

$badgePath = New-RoundedRectPath $badgeX $badgeY $badgeW $badgeH $radius
$bgBrush = [System.Drawing.Drawing2D.LinearGradientBrush]::new(
    [System.Drawing.PointF]::new($badgeX, $badgeY),
    [System.Drawing.PointF]::new($badgeX, $badgeY + $badgeH),
    [System.Drawing.Color]::FromArgb(255, 224, 42, 42),
    [System.Drawing.Color]::FromArgb(255, 168, 22, 22)
)
$g.FillPath($bgBrush, $badgePath)
$bgBrush.Dispose()

$borderPen = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(240, 255, 232, 232), 14.0)
$g.DrawPath($borderPen, $badgePath)
$borderPen.Dispose()
$badgePath.Dispose()

$fontFamily = try {
    [System.Drawing.FontFamily]::new("Segoe UI")
} catch {
    [System.Drawing.FontFamily]::GenericSansSerif
}
$font = [System.Drawing.Font]::new($fontFamily, 215.0, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
$sf = [System.Drawing.StringFormat]::new()
$sf.Alignment = [System.Drawing.StringAlignment]::Center
$sf.LineAlignment = [System.Drawing.StringAlignment]::Center
$textRect = [System.Drawing.RectangleF]::new($badgeX, $badgeY + 10.0, $badgeW, $badgeH)

$textShadow = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(90, 0, 0, 0))
$g.DrawString($BadgeText, $font, $textShadow, [System.Drawing.RectangleF]::new($badgeX, $badgeY + 18.0, $badgeW, $badgeH), $sf)
$textShadow.Dispose()

$whiteBrush = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::White)
$g.DrawString($BadgeText, $font, $whiteBrush, $textRect, $sf)
$whiteBrush.Dispose()
$sf.Dispose()
$font.Dispose()
$g.Dispose()

function Save-ScaledPng {
    param([System.Drawing.Bitmap]$Src, [int]$Size, [string]$OutPath)
    $parent = Split-Path -Parent $OutPath
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    if ($Size -eq $Src.Width -and $Size -eq $Src.Height) {
        $Src.Save($OutPath, [System.Drawing.Imaging.ImageFormat]::Png)
        return
    }
    $bmp = [System.Drawing.Bitmap]::new($Size, $Size, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $gr = [System.Drawing.Graphics]::FromImage($bmp)
    $gr.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
    $gr.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $gr.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $gr.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
    $gr.DrawImage($Src, 0, 0, $Size, $Size)
    $gr.Dispose()
    $bmp.Save($OutPath, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
}

try {
    Save-ScaledPng $master 1024 (Join-Path $OutputDir "$AppSlug-1024.png")
    Save-ScaledPng $master 512  (Join-Path $OutputDir "$AppSlug.png")
    Save-ScaledPng $master 512  (Join-Path $OutputDir "$AppSlug-macos-512.png")

    $sizes = @(16, 24, 32, 48, 64, 128, 256, 512)
    foreach ($sz in $sizes) {
        $hicolorPath = Join-Path $OutputDir "hicolor\${sz}x${sz}\apps\$AppId.png"
        Save-ScaledPng $master $sz $hicolorPath
    }

    # Build multi-resolution PNG-encoded ICO (16..256)
    $icoSizes = @(16, 24, 32, 48, 64, 128, 256)
    $icoStreams = [System.Collections.Generic.List[byte[]]]::new()
    foreach ($sz in $icoSizes) {
        $hicolorFile = Join-Path $OutputDir "hicolor\${sz}x${sz}\apps\$AppId.png"
        $icoStreams.Add([System.IO.File]::ReadAllBytes($hicolorFile))
    }

    $icoPath = Join-Path $OutputDir "$AppSlug.ico"
    $ms = [System.IO.MemoryStream]::new()
    $bw = [System.IO.BinaryWriter]::new($ms)
    # ICONDIR header: reserved=0, type=1 (ICO), count=N
    $bw.Write([uint16]0)
    $bw.Write([uint16]1)
    $bw.Write([uint16]$icoSizes.Count)

    $offset = 6 + (16 * $icoSizes.Count)
    for ($idx = 0; $idx -lt $icoSizes.Count; $idx++) {
        $sz = $icoSizes[$idx]
        $pngBytes = $icoStreams[$idx]
        $dimByte = if ($sz -ge 256) { [byte]0 } else { [byte]$sz }
        $bw.Write($dimByte) # width
        $bw.Write($dimByte) # height
        $bw.Write([byte]0)  # color count
        $bw.Write([byte]0)  # reserved
        $bw.Write([uint16]1)  # planes
        $bw.Write([uint16]32) # bpp
        $bw.Write([uint32]$pngBytes.Length)
        $bw.Write([uint32]$offset)
        $offset += $pngBytes.Length
    }
    foreach ($pngBytes in $icoStreams) {
        $bw.Write($pngBytes)
    }
    $bw.Flush()
    [System.IO.File]::WriteAllBytes($icoPath, $ms.ToArray())
    $bw.Dispose()
    $ms.Dispose()
} finally {
    $master.Dispose()
}

Write-Host "[OK] Generated 47 icons for $AppSlug in $OutputDir" -ForegroundColor Green

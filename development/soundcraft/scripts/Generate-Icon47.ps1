<#
.SYNOPSIS
    Generates the SoundCraft 47 app icon set directly from upstream SoundCraft's original artwork,
    overlaying a crisp, high-contrast "47" matching the original palette (#efe9dc fill + #0b0b0c stroke).
    Writes PNGs (1024, macOS 512, 256, 128), SVG, and multi-resolution Windows .ico (16..256 px).
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$UpstreamDir,

    [Parameter(Mandatory = $true)]
    [string]$OutputOverlayDir,

    [string]$PreviewOutPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Add-Type -AssemblyName System.Drawing

$srcPng1024 = Join-Path $UpstreamDir "assets\app-icon\soundcraft-1024.png"
$srcSvg     = Join-Path $UpstreamDir "assets\app-icon\icon.svg"
if (-not (Test-Path -LiteralPath $srcPng1024)) { throw "Missing upstream icon PNG: $srcPng1024" }
if (-not (Test-Path -LiteralPath $srcSvg))     { throw "Missing upstream icon SVG: $srcSvg" }

$outAppIcon = Join-Path $OutputOverlayDir "assets\app-icon"
$out256Dir  = Join-Path $outAppIcon "hicolor\256x256\apps"
$out128Dir  = Join-Path $outAppIcon "hicolor\128x128\apps"
New-Item -ItemType Directory -Force -Path $outAppIcon, $out256Dir, $out128Dir | Out-Null

function New-Icon47Bitmap {
    param([System.Drawing.Image]$BaseImg)

    $size = 1024
    $bmp = New-Object System.Drawing.Bitmap($size, $size, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    try {
        $g.SmoothingMode      = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
        $g.InterpolationMode  = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $g.PixelOffsetMode    = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
        $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
        $g.TextRenderingHint  = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit

        # Draw original SoundCraft icon pixel-for-pixel
        $g.DrawImage($BaseImg, 0, 0, $size, $size)

        # Clip to the exact rounded-square tile (512px rx=112 -> 1024px rx=224)
        $r = 224
        $d = $r * 2
        $clipPath = New-Object System.Drawing.Drawing2D.GraphicsPath
        $clipPath.AddArc(0, 0, $d, $d, 180, 90)
        $clipPath.AddArc($size - $d, 0, $d, $d, 270, 90)
        $clipPath.AddArc($size - $d, $size - $d, $d, $d, 0, 90)
        $clipPath.AddArc(0, $size - $d, $d, $d, 90, 90)
        $clipPath.CloseFigure()
        $g.SetClip($clipPath)

        # Pick bold, heavy sans-serif font available on Windows
        $fontName = "Segoe UI"
        foreach ($cand in @("Arial Black", "Segoe UI Black", "Bahnschrift", "Segoe UI")) {
            $famTest = [System.Drawing.FontFamily]::Families | Where-Object { $_.Name -eq $cand } | Select-Object -First 1
            if ($famTest) { $fontName = $cand; break }
        }
        $fam = New-Object System.Drawing.FontFamily($fontName)

        # Build vector path for "47" in the bottom-right corner (large & unmistakable even at 16x16/32x32,
        # leaving the bird's head, eye, beak and sound waves 100% untouched)
        $textPath = New-Object System.Drawing.Drawing2D.GraphicsPath
        $sf = [System.Drawing.StringFormat]::GenericTypographic.Clone()
        $sf.Alignment = [System.Drawing.StringAlignment]::Near
        $sf.LineAlignment = [System.Drawing.StringAlignment]::Near

        $emSize = 408.0
        $textPath.AddString("47", $fam, [int][System.Drawing.FontStyle]::Bold, $emSize, (New-Object System.Drawing.PointF(0, 0)), $sf)
        $bounds = $textPath.GetBounds()

        # Position cleanly in lower-right with balanced margin from the rounded corner
        $targetRight  = 952.0
        $targetBottom = 948.0
        $dx = $targetRight - ($bounds.X + $bounds.Width)
        $dy = $targetBottom - ($bounds.Y + $bounds.Height)
        $mx = New-Object System.Drawing.Drawing2D.Matrix
        $mx.Translate($dx, $dy)
        $textPath.Transform($mx)

        # Colors matching SoundCraft's exact brand palette
        $inkColor   = [System.Drawing.Color]::FromArgb(255, 11, 11, 12)     # #0b0b0c
        $creamColor = [System.Drawing.Color]::FromArgb(255, 239, 233, 220)  # #efe9dc
        $cyanColor  = [System.Drawing.Color]::FromArgb(255, 20, 169, 196)   # #14a9c4

        # Subtle outer halo in dark ink + crisp inner cream fill so "47" pops cleanly over wing feathers & sky
        $shadowPath = $textPath.Clone()
        $smx = New-Object System.Drawing.Drawing2D.Matrix
        $smx.Translate(10.0, 12.0)
        $shadowPath.Transform($smx)

        $shadowPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(140, 11, 11, 12), 56.0)
        $shadowPen.LineJoin = [System.Drawing.Drawing2D.LineJoin]::Round
        $g.DrawPath($shadowPen, $shadowPath)

        # Bold dark outline matching the bird's heavy ink lines
        $outerPen = New-Object System.Drawing.Pen($inkColor, 62.0)
        $outerPen.LineJoin = [System.Drawing.Drawing2D.LineJoin]::Round
        $g.DrawPath($outerPen, $textPath)

        # Crisp cyan accent ring inside ink? Keep pure original 2-tone ink + cream for clean unity:
        $fillBrush = New-Object System.Drawing.SolidBrush($creamColor)
        $g.FillPath($fillBrush, $textPath)

        # Thin inner highlight stroke to keep edges razor-sharp when downscaled
        $innerPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(255, 255, 252, 245), 4.0)
        $innerPen.LineJoin = [System.Drawing.Drawing2D.LineJoin]::Round
        $g.DrawPath($innerPen, $textPath)

        $shadowPen.Dispose(); $outerPen.Dispose(); $innerPen.Dispose(); $fillBrush.Dispose()
        $shadowPath.Dispose(); $textPath.Dispose(); $clipPath.Dispose(); $sf.Dispose(); $fam.Dispose()
        $mx.Dispose(); $smx.Dispose()
    } finally {
        $g.Dispose()
    }
    return $bmp
}

function Resize-Bitmap {
    param([System.Drawing.Bitmap]$Src, [int]$Size)
    $dst = New-Object System.Drawing.Bitmap($Size, $Size, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($dst)
    try {
        $g.SmoothingMode      = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
        $g.InterpolationMode  = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $g.PixelOffsetMode    = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
        $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
        $g.DrawImage($Src, 0, 0, $Size, $Size)
    } finally {
        $g.Dispose()
    }
    return $dst
}

function Save-PngBytes {
    param([System.Drawing.Bitmap]$Bmp)
    $ms = New-Object System.IO.MemoryStream
    try {
        $Bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
        return ,$ms.ToArray()
    } finally {
        $ms.Dispose()
    }
}

function Write-MultiSizeIco {
    param([System.Drawing.Bitmap]$Master, [string]$OutPath)
    $sizes = @(16, 20, 24, 32, 40, 48, 64, 128, 256)
    $entries = [System.Collections.Generic.List[object]]::new()
    foreach ($sz in $sizes) {
        $resized = Resize-Bitmap -Src $Master -Size $sz
        try {
            [byte[]]$png = Save-PngBytes -Bmp $resized
            $entries.Add([PSCustomObject]@{ Size = $sz; Data = $png })
        } finally {
            $resized.Dispose()
        }
    }

    $fs = [System.IO.File]::Create($OutPath)
    $bw = New-Object System.IO.BinaryWriter($fs)
    try {
        # ICONDIR header (6 bytes)
        $bw.Write([uint16]0)                   # reserved
        $bw.Write([uint16]1)                   # type = 1 (ICO)
        $bw.Write([uint16]$entries.Count)      # count

        $offset = 6 + (16 * $entries.Count)
        foreach ($e in $entries) {
            [byte[]]$bytes = $e.Data
            $dimByte = if ($e.Size -ge 256) { [byte]0 } else { [byte]$e.Size }
            $bw.Write($dimByte)                # width
            $bw.Write($dimByte)                # height
            $bw.Write([byte]0)                 # color palette
            $bw.Write([byte]0)                 # reserved
            $bw.Write([uint16]1)               # planes
            $bw.Write([uint16]32)              # bpp
            $bw.Write([uint32]$bytes.Length)   # size in bytes
            $bw.Write([uint32]$offset)         # offset
            $offset += $bytes.Length
        }
        foreach ($e in $entries) {
            [byte[]]$bytes = $e.Data
            $bw.Write($bytes)
        }
    } finally {
        $bw.Dispose()
        $fs.Dispose()
    }
}

$baseImg = [System.Drawing.Image]::FromFile((Resolve-Path $srcPng1024))
try {
    $master = New-Icon47Bitmap -BaseImg $baseImg
    try {
        # 1. Master 1024x1024 PNG
        $master.Save((Join-Path $outAppIcon "soundcraft-1024.png"), [System.Drawing.Imaging.ImageFormat]::Png)

        # 2. Windows/Linux runtime window icon (256x256) & craft-update icon (128x128)
        $b256 = Resize-Bitmap -Src $master -Size 256
        $b256.Save((Join-Path $out256Dir "ai.storyteller.soundcraft.png"), [System.Drawing.Imaging.ImageFormat]::Png)
        $b256.Dispose()

        $b128 = Resize-Bitmap -Src $master -Size 128
        $b128.Save((Join-Path $out128Dir "ai.storyteller.soundcraft.png"), [System.Drawing.Imaging.ImageFormat]::Png)
        $b128.Dispose()

        # 3. macOS 512x512 icon on Apple's 824/1024 tile grid
        $macBmp = New-Object System.Drawing.Bitmap(512, 512, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        $mg = [System.Drawing.Graphics]::FromImage($macBmp)
        try {
            $mg.SmoothingMode     = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
            $mg.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $mg.PixelOffsetMode   = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $mg.Clear([System.Drawing.Color]::Transparent)
            $mg.DrawImage($master, 50, 50, 412, 412)
        } finally {
            $mg.Dispose()
        }
        $macBmp.Save((Join-Path $outAppIcon "soundcraft-macos-512.png"), [System.Drawing.Imaging.ImageFormat]::Png)
        $macBmp.Dispose()

        # 4. Multi-resolution Windows .ico
        Write-MultiSizeIco -Master $master -OutPath (Join-Path $outAppIcon "soundcraft.ico")

        # 5. Updated vector SVG (adds crisp 47 label in the same palette & position)
        $svgText = Get-Content -Raw -Path $srcSvg -Encoding UTF8
        $svgText = $svgText -replace '<title>SoundCraft</title>', '<title>SoundCraft 47</title>'
        $svgBadge = '<text x="484" y="472" text-anchor="end" font-family="Arial Black, Segoe UI Black, sans-serif" font-weight="900" font-size="210" fill="#efe9dc" stroke="#0b0b0c" stroke-width="31" paint-order="stroke fill" stroke-linejoin="round">47</text></g></svg>'
        $svgText = $svgText -replace '</g></svg>\s*$', $svgBadge
        [System.IO.File]::WriteAllText((Join-Path $outAppIcon "icon.svg"), $svgText, (New-Object System.Text.UTF8Encoding($false)))

        # Optional visual preview contact sheet (256 + 64 + 48 + 32 + 16 on dark & light strips)
        if ($PreviewOutPath) {
            $prevParent = Split-Path -Parent $PreviewOutPath
            if ($prevParent -and -not (Test-Path $prevParent)) { New-Item -ItemType Directory -Force -Path $prevParent | Out-Null }
            $sheet = New-Object System.Drawing.Bitmap(560, 300, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
            $sg = [System.Drawing.Graphics]::FromImage($sheet)
            try {
                $sg.Clear([System.Drawing.Color]::FromArgb(255, 32, 34, 38))
                $sg.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                $sg.DrawImage($master, 20, 22, 256, 256)
                $sg.DrawImage($master, 300, 22, 128, 128)
                $sg.DrawImage($master, 448, 22, 64, 64)
                $sg.DrawImage($master, 448, 102, 48, 48)
                $sg.DrawImage($master, 300, 175, 32, 32)
                $sg.DrawImage($master, 348, 175, 24, 24)
                $sg.DrawImage($master, 388, 175, 16, 16)
                # Light strip at bottom-right for light taskbar check
                $lightBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 242, 244, 248))
                $sg.FillRectangle($lightBrush, 296, 220, 244, 60)
                $lightBrush.Dispose()
                $sg.DrawImage($master, 308, 226, 48, 48)
                $sg.DrawImage($master, 370, 234, 32, 32)
                $sg.DrawImage($master, 416, 238, 24, 24)
                $sg.DrawImage($master, 454, 242, 16, 16)
            } finally {
                $sg.Dispose()
            }
            $sheet.Save($PreviewOutPath, [System.Drawing.Imaging.ImageFormat]::Png)
            $sheet.Dispose()
        }
    } finally {
        $master.Dispose()
    }
} finally {
    $baseImg.Dispose()
}

Write-Host "[ICON47] Generated SoundCraft 47 icons (SVG, PNG 1024/512/256/128, multi-size ICO) in $outAppIcon" -ForegroundColor Green

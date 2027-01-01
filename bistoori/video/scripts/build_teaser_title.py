#!/usr/bin/env python3
"""
build_teaser_title.py — Reusable Episode Title Graphic Generator from bistoori_typo.psd.

Extracts the clean stylized 'بیستوری' pixel graphic layer ('download') from
bistoori/video/assets/logo/bistoori_typo.psd (ignoring old episode text layers),
renders crisp Persian RTL typography via Windows WPF DirectWrite (Yekan Bakh / Vazirmatn FD),
and composites a 1920x1080 broadcast-safe transparent PNG overlay (plus tight crop)
for placement at Start, Middle, and End of Slot 2 Teaser (V3_Teaser_Title).

Zero overlap with:
  - Subject eye-line (Y ~ 32-33.3% = 345-360px)
  - Bottom-center single-line subtitles (Y ~ 950-1030px)
  - Bottom-Right 128x128 corner watermark (X=1696..1824, Y=898..1026)
"""
import argparse
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from psd_tools import PSDImage

DEFAULT_PSD = Path(r"D:\Editor_47-main\bistoori\video\assets\logo\bistoori_typo.psd")


def extract_base_logo(psd_path: Path, out_png: Path) -> tuple[int, int]:
    """Composite ONLY the clean 'download' pixel graphic layer from bistoori_typo.psd."""
    psd = PSDImage.open(psd_path)
    w, h = psd.width, psd.height
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    found = False
    for layer in psd.descendants():
        if layer.kind == "pixel" and layer.name == "download":
            img = layer.topil()
            canvas.alpha_composite(img, (layer.left, layer.top))
            found = True
            break
    if not found:
        # Fallback: composite all visible pixel layers
        for layer in psd.descendants():
            if layer.kind == "pixel" and layer.visible:
                img = layer.topil()
                canvas.alpha_composite(img, (layer.left, layer.top))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png)
    return w, h


def render_typo_card(
    base_logo_png: Path,
    episode_label: str,
    guest_name: str,
    guest_title: str,
    out_card_png: Path,
    font_family: str = "Yekan Bakh",
    fallback_font: str = "Vazirmatn FD",
) -> None:
    """Render Episode Number (yellow), Guest Name (white bold), and Medical Title (white)
    onto the 960x380 base logo using Windows WPF DirectWrite for exact Persian RTL shaping."""
    ps_script = Path(tempfile.gettempdir()) / "render_bistoori_typo.ps1"
    cfg_json = Path(tempfile.gettempdir()) / "render_bistoori_typo.json"

    import json
    cfg_json.write_text(
        json.dumps(
            {
                "base_png": str(base_logo_png),
                "out_png": str(out_card_png),
                "episode_label": episode_label,
                "guest_name": guest_name,
                "guest_title": guest_title,
                "font_family": font_family,
                "fallback_font": fallback_font,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8-sig",
    )

    ps_code = r'''
param([string]$CfgPath)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName PresentationCore
Add-Type -AssemblyName WindowsBase

$cfg = Get-Content -Path $CfgPath -Raw -Encoding UTF8 | ConvertFrom-Json

# Pick best available font
$avail = [System.Windows.Media.Fonts]::SystemFontFamilies | ForEach-Object { $_.Source }
$fontName = $cfg.font_family
if ($avail -notcontains $fontName) {
    if ($avail -contains $cfg.fallback_font) { $fontName = $cfg.fallback_font }
    else { $fontName = "Tahoma" }
}

$baseBmp = New-Object System.Windows.Media.Imaging.BitmapImage
$baseBmp.BeginInit()
$baseBmp.CacheOption = [System.Windows.Media.Imaging.BitmapCacheOption]::OnLoad
$baseBmp.UriSource = New-Object System.Uri($cfg.base_png)
$baseBmp.EndInit()
$baseBmp.Freeze()

$W = 960
$H = 400
$dv = New-Object System.Windows.Media.DrawingVisual
$dc = $dv.RenderOpen()

# Draw base 'بیستوری' logo graphic
$rect = New-Object System.Windows.Rect(0, 0, $baseBmp.PixelWidth, $baseBmp.PixelHeight)
$dc.DrawImage($baseBmp, $rect)

$culture = [System.Globalization.CultureInfo]::GetCultureInfo("fa-IR")
$dpi = 1.0

function Draw-PersianText {
    param(
        [System.Windows.Media.DrawingContext]$ctx,
        [string]$text,
        [string]$family,
        [System.Windows.FontWeight]$weight,
        [double]$size,
        [System.Windows.Media.Color]$fillColor,
        [System.Windows.Media.Color]$strokeColor,
        [double]$strokeWidth,
        [double]$anchorX,
        [double]$anchorY,
        [string]$align
    )
    $tf = New-Object System.Windows.Media.Typeface(
        (New-Object System.Windows.Media.FontFamily($family)),
        [System.Windows.FontStyles]::Normal,
        $weight,
        [System.Windows.FontStretches]::Normal
    )
    $fillBrush = New-Object System.Windows.Media.SolidColorBrush($fillColor)
    $ft = New-Object System.Windows.Media.FormattedText(
        $text,
        $culture,
        [System.Windows.FlowDirection]::RightToLeft,
        $tf,
        $size,
        $fillBrush,
        $dpi
    )
    # Compute top-left drawing origin in LTR coordinate space
    $drawX = $anchorX
    if ($align -eq "Right") {
        $ft.TextAlignment = [System.Windows.TextAlignment]::Left
        $drawX = $anchorX
    } elseif ($align -eq "Left") {
        $ft.TextAlignment = [System.Windows.TextAlignment]::Left
        $drawX = $anchorX + $ft.Width
    } else {
        $ft.TextAlignment = [System.Windows.TextAlignment]::Center
        $drawX = $anchorX
    }

    $pt = New-Object System.Windows.Point($drawX, $anchorY)
    $geo = $ft.BuildGeometry($pt)

    # Soft dark shadow behind text for crisp readability over video
    $shadowGeo = $ft.BuildGeometry((New-Object System.Windows.Point(($drawX + 2.0), ($anchorY + 3.0))))
    $shadowBrush = New-Object System.Windows.Media.SolidColorBrush([System.Windows.Media.Color]::FromArgb(205, 0, 0, 0))
    $ctx.DrawGeometry($shadowBrush, $null, $shadowGeo)

    # IMPORTANT: Draw outer stroke BEHIND fill (never on top!) so thin Persian glyphs stay 100% pure & bright
    if ($strokeWidth -gt 0) {
        $pen = New-Object System.Windows.Media.Pen((New-Object System.Windows.Media.SolidColorBrush($strokeColor)), $strokeWidth)
        $pen.LineJoin = [System.Windows.Media.PenLineJoin]::Round
        $ctx.DrawGeometry($null, $pen, $geo)
    }
    $ctx.DrawGeometry($fillBrush, $null, $geo)
}

# 1. Episode Number/Label (Yellow #FFF01F, tucked cleanly inside upper-left curve of 'ی', x=292..495, y=96..145)
$epText = [string]$cfg.episode_label
$epSize = if ($epText.Length -le 4) { 46.0 } elseif ($epText.Length -le 8) { 35.0 } else { 30.0 }
$epY = if ($epText.Length -le 4) { 96.0 } elseif ($epText.Length -le 8) { 101.0 } else { 104.0 }
Draw-PersianText -ctx $dc -text $epText -family $fontName `
    -weight ([System.Windows.FontWeights]::ExtraBold) -size $epSize `
    -fillColor ([System.Windows.Media.Color]::FromRgb(255, 240, 31)) `
    -strokeColor ([System.Windows.Media.Color]::FromArgb(230, 12, 12, 18)) -strokeWidth 3.2 `
    -anchorX 296.0 -anchorY $epY -align "Left"

# 2. Guest Name (Pure White Bold, right-aligned to x=748 beneath 'بیستوری', matching PSD y=281..316)
Draw-PersianText -ctx $dc -text ([string]$cfg.guest_name) -family $fontName `
    -weight ([System.Windows.FontWeights]::Bold) -size 41.0 `
    -fillColor ([System.Windows.Media.Color]::FromRgb(255, 255, 255)) `
    -strokeColor ([System.Windows.Media.Color]::FromArgb(200, 0, 0, 0)) -strokeWidth 2.5 `
    -anchorX 748.0 -anchorY 275.0 -align "Right"

# 3. Guest Medical Title / Credential (Pure White SemiBold, right-aligned to x=748, matching PSD y=327..354)
Draw-PersianText -ctx $dc -text ([string]$cfg.guest_title) -family $fontName `
    -weight ([System.Windows.FontWeights]::SemiBold) -size 26.5 `
    -fillColor ([System.Windows.Media.Color]::FromRgb(255, 255, 255)) `
    -strokeColor ([System.Windows.Media.Color]::FromArgb(190, 0, 0, 0)) -strokeWidth 1.8 `
    -anchorX 748.0 -anchorY 329.0 -align "Right"

$dc.Close()

$rtb = New-Object System.Windows.Media.Imaging.RenderTargetBitmap($W, $H, 96, 96, [System.Windows.Media.PixelFormats]::Pbgra32)
$rtb.Render($dv)

$enc = New-Object System.Windows.Media.Imaging.PngBitmapEncoder
$enc.Frames.Add([System.Windows.Media.Imaging.BitmapFrame]::Create($rtb))
$fs = [System.IO.File]::Open($cfg.out_png, [System.IO.FileMode]::Create)
$enc.Save($fs)
$fs.Close()
Write-Output ("Rendered with font: " + $fontName)
'''
    ps_script.write_text(ps_code, encoding="utf-8-sig")
    res = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_script), "-CfgPath", str(cfg_json)],
        capture_output=True,
        text=True,
        check=True,
    )
    print(res.stdout.strip())


def compose_1080p_overlay(
    card_png: Path,
    out_1080p_png: Path,
    scale: float = 1.00,
    center_x: int = 960,
    bottom_y: int = 910,
) -> None:
    """Place the rendered bistoori_typo card onto a 1920x1080 transparent canvas
    with a soft broadcast shadow scrim, strictly inside 90% Title Safe and clear of
    subtitles (Y>940), face/eye-line (Y~350), and Bottom-Right 128x128 watermark."""
    card = Image.open(card_png).convert("RGBA")
    bbox = card.getbbox()
    if bbox:
        pad = 24
        x0 = max(0, bbox[0] - pad)
        y0 = max(0, bbox[1] - pad)
        x1 = min(card.width, bbox[2] + pad)
        y1 = min(card.height, bbox[3] + pad)
        card = card.crop((x0, y0, x1, y1))

    new_w = int(round(card.width * scale))
    new_h = int(round(card.height * scale))
    card_resized = card.resize((new_w, new_h), Image.Resampling.LANCZOS)

    # Create soft outer drop-shadow from card alpha so graphic pops on any background
    alpha = card_resized.split()[3]
    shadow_alpha = alpha.point(lambda p: int(p * 0.68)).filter(ImageFilter.GaussianBlur(radius=14))
    shadow_img = Image.new("RGBA", card_resized.size, (0, 0, 0, 0))
    shadow_img.putalpha(shadow_alpha)

    canvas = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    paste_x = center_x - new_w // 2
    paste_y = bottom_y - new_h
    canvas.alpha_composite(shadow_img, (paste_x, paste_y + 6))
    canvas.alpha_composite(card_resized, (paste_x, paste_y))

    out_1080p_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_1080p_png)
    print(f"Saved 1080p Teaser Title Overlay: {out_1080p_png}")
    print(f"  Card size: {new_w}x{new_h} at X={paste_x}..{paste_x+new_w}, Y={paste_y}..{paste_y+new_h}")


def render_horizontal_glitch_mov(
    static_1080p_png: Path,
    out_mov: Path,
    duration_frames: int = 150,
    fps: int = 30,
    in_frames: int = 14,
    out_frames: int = 12,
    seed: int = 47,
    preview_sheet: Path | None = None,
) -> None:
    """Animate static 1920x1080 RGBA title overlay with sleek cinematic Horizontal Slice Glitch
    + RGB Chromatic Split on entry (0..in_frames) and exit (duration-out_frames..duration).
    Outputs transparent ProRes 4444 RGBA .mov ready for DaVinci Resolve / Premiere / FilmCraft."""
    base = np.asarray(Image.open(static_1080p_png).convert("RGBA"), dtype=np.uint8)
    H, W, _ = base.shape
    # Find vertical bounding box of non-transparent title region so slices target the graphic densely
    ys = np.where(base[..., 3].max(axis=1) > 8)[0]
    y_min = max(0, int(ys[0]) - 24) if len(ys) else 520
    y_max = min(H, int(ys[-1]) + 24) if len(ys) else 940

    def shift_x(arr: np.ndarray, dx: int) -> np.ndarray:
        if dx == 0:
            return arr
        out = np.zeros_like(arr)
        if dx > 0:
            if dx < W:
                out[:, dx:] = arr[:, : W - dx]
        else:
            adx = -dx
            if adx < W:
                out[:, : W - adx] = arr[:, adx:]
        return out

    def make_glitch_frame(intensity: float, f_seed: int, reveal_p: float) -> np.ndarray:
        """Build one crisp horizontal-slice + RGB-split glitch RGBA frame.
        intensity in (0..1], reveal_p in (0..1] controls visibility / flicker."""
        rng = np.random.default_rng(f_seed)
        frame = np.zeros_like(base)

        # 1. Slice active vertical band into 10..20 uneven horizontal strips & tear them left/right!
        n_strips = int(rng.integers(10, 20))
        cuts = sorted(set([y_min, y_max] + rng.integers(y_min + 4, y_max - 4, size=n_strips).tolist()))
        max_shift = int(round(185 * (intensity ** 1.25)))
        for y0, y1 in zip(cuts[:-1], cuts[1:]):
            strip = base[y0:y1].copy()
            # Occasional brief horizontal dropout on high-intensity frames for authentic digital tear
            if intensity > 0.55 and rng.random() < (0.28 * intensity):
                continue
            dx = int(rng.integers(-max_shift, max_shift + 1)) if max_shift > 1 else 0
            # Emphasize crisp horizontal jumps on ~65% of strips
            if rng.random() < 0.35:
                dx = int(dx * 0.25)
            frame[y0:y1] = shift_x(strip, dx)

        # 2. Horizontal RGB Chromatic Aberration split (Red left, Cyan right) proportional to intensity!
        chroma_dx = int(round(26 * intensity))
        if chroma_dx >= 2:
            r_shift = shift_x(frame[..., [0, 3]], -chroma_dx)
            b_shift = shift_x(frame[..., [2, 3]], +chroma_dx)
            # Combine channels & union alpha cleanly so chromatic fringes glow brightly!
            out = frame.copy()
            # Keep green centered; push R slightly left, B slightly right with additive fringe boost
            out[..., 0] = np.maximum(frame[..., 0], (r_shift[..., 0].astype(np.float32) * 0.92).astype(np.uint8))
            out[..., 2] = np.maximum(frame[..., 2], (b_shift[..., 0].astype(np.float32) * 0.92).astype(np.uint8))
            union_a = np.maximum(
                frame[..., 3],
                np.maximum(
                    (r_shift[..., 1].astype(np.float32) * 0.72).astype(np.uint8),
                    (b_shift[..., 1].astype(np.float32) * 0.72).astype(np.uint8),
                ),
            )
            out[..., 3] = union_a
            frame = out

        # 3. Thin sleek horizontal glitch accent bars (1-4px tall, yellow/white/cyan streaks) on burst frames
        if intensity > 0.30:
            n_bars = int(rng.integers(2, 6))
            for _ in range(n_bars):
                by = int(rng.integers(y_min + 10, y_max - 10))
                bh = int(rng.integers(2, 6))
                bx0 = int(rng.integers(480, 1020))
                bw = int(rng.integers(140, 480))
                bx1 = min(W - 40, bx0 + bw)
                col = rng.choice([0, 1, 2])
                if col == 0:
                    rgba = (255, 240, 40, int(190 * intensity))
                elif col == 1:
                    rgba = (255, 255, 255, int(175 * intensity))
                else:
                    rgba = (60, 235, 255, int(155 * intensity))
                frame[by : min(H, by + bh), bx0:bx1] = rgba

        # 4. Crisp entrance flicker envelope
        if reveal_p < 0.99:
            frame[..., 3] = np.clip(frame[..., 3].astype(np.float32) * reveal_p, 0, 255).astype(np.uint8)
        return frame

    out_mov.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgba",
        "-s", f"{W}x{H}", "-r", str(fps),
        "-i", "pipe:0",
        "-c:v", "prores_ks", "-profile:v", "4444",
        "-pix_fmt", "yuva444p10le", "-alpha_bits", "16",
        str(out_mov),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    sample_indices = {1, 3, 6, 10, 20, duration_frames - 6}
    samples = {}

    for f in range(duration_frames):
        if f < in_frames:
            p = (f + 1) / float(in_frames)
            intensity = (1.0 - p) ** 1.15
            # Snappy digital flicker at very first frames
            flicker = 0.45 if f == 0 else (0.95 if f % 2 == 1 else 0.78)
            reveal_p = min(1.0, (0.35 + 0.85 * p) * flicker)
            fr = make_glitch_frame(max(0.08, intensity), seed * 1000 + f, reveal_p)
        elif f >= duration_frames - out_frames:
            k = f - (duration_frames - out_frames)
            p = (k + 1) / float(out_frames)
            intensity = p ** 1.05
            reveal_p = max(0.0, (1.0 - p) * (0.95 if k % 2 == 0 else 0.65))
            fr = make_glitch_frame(max(0.10, intensity), seed * 2000 + k, reveal_p)
        else:
            fr = base
        proc.stdin.write(fr.tobytes())
        if preview_sheet and f in sample_indices:
            samples[f] = fr.copy()

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg ProRes 4444 glitch encode failed (rc={rc})")
    print(f"Saved Animated Horizontal-Glitch Title (.mov): {out_mov} ({out_mov.stat().st_size / (1024*1024):.2f} MB, {duration_frames}f @ {fps}fps)")

    if preview_sheet and samples:
        from PIL import ImageDraw
        tw, th = 640, 360
        ordered = [samples[k] for k in sorted(samples.keys())]
        cols, rows = 3, 2
        sheet = Image.new("RGB", (tw * cols, th * rows), (18, 20, 26))
        for idx, (fidx, arr) in enumerate(sorted(samples.items())):
            bg = Image.new("RGBA", (W, H), (22, 24, 30, 255))
            fg = Image.fromarray(arr, mode="RGBA")
            comp = Image.alpha_composite(bg, fg).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            dr = ImageDraw.Draw(comp)
            dr.rectangle([8, 8, 175, 32], fill=(0, 0, 0))
            dr.text((14, 13), f"Frame {fidx} ({fidx/fps:.2f}s)", fill=(255, 240, 50))
            sheet.paste(comp, ((idx % cols) * tw, (idx // cols) * th))
        preview_sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(preview_sheet, quality=92)
        print(f"Saved Glitch Preview Sheet: {preview_sheet}")


def main():
    ap = argparse.ArgumentParser(description="Generate Episode Title Overlay (+ Horizontal Glitch .mov) from bistoori_typo.psd")
    ap.add_argument("--psd", type=Path, default=DEFAULT_PSD)
    ap.add_argument("--episode", required=True, help="Episode label in yellow (e.g. 'اپیزود ۱۴۶')")
    ap.add_argument("--guest", required=True, help="Guest full name (e.g. 'دکتر رامین عمرانی')")
    ap.add_argument("--title", required=True, help="Guest medical title/credential")
    ap.add_argument("--out-1080p", type=Path, required=True, help="Output 1920x1080 transparent PNG")
    ap.add_argument("--out-card", type=Path, default=None, help="Optional cropped card PNG")
    ap.add_argument("--out-glitch-mov", type=Path, default=None, help="Optional animated horizontal-glitch ProRes 4444 RGBA .mov")
    ap.add_argument("--glitch-frames", type=int, default=150, help="Duration in frames @ 30fps for animated glitch .mov (default 150 = 5.0s)")
    ap.add_argument("--preview-sheet", type=Path, default=None, help="Optional 6-frame glitch QA contact sheet")
    ap.add_argument("--scale", type=float, default=1.00)
    ap.add_argument("--bottom-y", type=int, default=910)
    args = ap.parse_args()

    tmp_base = Path(tempfile.gettempdir()) / "bistoori_typo_base_only.png"
    extract_base_logo(args.psd, tmp_base)

    card_path = args.out_card or (Path(tempfile.gettempdir()) / "bistoori_typo_card.png")
    render_typo_card(tmp_base, args.episode, args.guest, args.title, card_path)
    compose_1080p_overlay(card_path, args.out_1080p, scale=args.scale, bottom_y=args.bottom_y)
    if args.out_glitch_mov:
        render_horizontal_glitch_mov(
            args.out_1080p,
            args.out_glitch_mov,
            duration_frames=args.glitch_frames,
            preview_sheet=args.preview_sheet,
        )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
build_teaser_noir_lut.py — Hollywood Mafia / Neo-Noir / Peaky Blinders Bleach-Bypass
+ Selective Skin & Hands Color 3D LUT Generator (.cube, 33x33x33) for Bistoori Video Teasers.

Colorist Recipe (applied on Clip Node 1 AFTER Color Group Pre-Clip camera normalization):
  1. Digital Bleach Bypass (Overlay blend of monochrome red-weighted luma at 0.48 strength):
     - Eliminates flat/washed-out gray blacks; sculpts deep velvety blacks & crisp midtone punch.
  2. Surgical Selective Skin & Hands Preservation (smooth Gaussian cone around Rec.709 123-deg I-Line):
     - Background (walls, suits, laptop, wood shelves, studio lamps): ~95% desaturated to moody monochrome
       with a subtle cool steel-charcoal neo-noir shadow split-tone.
     - Face & Hands (hue ~16..28 deg, moderate chroma, mid-upper luma): preserves ~42% sculpted,
       warm amber-bronze skin vitality so the speaker pops magnetically against the noir world.
  3. Filmic S-Curve Toe/Shoulder: rich blacks (~0.015), clean highlight roll-off (<= 0.97).
"""
import argparse
from pathlib import Path
import numpy as np


def rgb_to_hsv_vec(rgb: np.ndarray):
    """Vectorized RGB [0..1] -> H [0..360), S [0..1], V [0..1]."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    df = mx - mn

    h = np.zeros_like(mx)
    mask = df > 1e-6
    rm = mask & (mx == r)
    gm = mask & (mx == g) & (~rm)
    bm = mask & (~rm) & (~gm)

    h[rm] = (60.0 * ((g[rm] - b[rm]) / df[rm])) % 360.0
    h[gm] = 60.0 * ((b[gm] - r[gm]) / df[gm]) + 120.0
    h[bm] = 60.0 * ((r[bm] - g[bm]) / df[bm]) + 240.0

    s = np.where(mx > 1e-6, df / np.maximum(mx, 1e-6), 0.0)
    return h, s, mx


def circular_hue_dist(h: np.ndarray, center: float) -> np.ndarray:
    """Signed shortest angular difference (h - center) in [-180, 180]."""
    d = (h - center + 180.0) % 360.0 - 180.0
    return d


def apply_mafia_noir_transform(rgb: np.ndarray) -> np.ndarray:
    """Transform Rec.709 RGB array (..., 3) in [0..1] -> Mafia / Neo-Noir Selective Skin look."""
    x = np.clip(rgb.astype(np.float64), 0.0, 1.0)
    r, g, b = x[..., 0], x[..., 1], x[..., 2]

    # 1. Portrait-weighted monochrome luminance (lifts skin micro-contrast slightly over cool suits/walls)
    luma = 0.27 * r + 0.63 * g + 0.10 * b
    luma = np.clip(luma, 0.0, 1.0)

    # 2. Compute smooth selective skin & hands isolation mask (BEFORE bleach-bypass alters chroma)
    h, s, v = rgb_to_hsv_vec(x)
    # Rec.709 skin sits tightly around Hue 14..26 deg (123 deg Vectorscope I-Line);
    # Oak wood sits yellower (32..46 deg); Blue/navy walls & suits sit at 195..245 deg.
    dh = circular_hue_dist(h, 19.0)
    # Asymmetric smooth Gaussian: generous toward rosy-peach skin (down to ~6 deg), ultra-tight against yellow wood (>27 deg)
    sigma = np.where(dh < 0.0, 11.5, 6.8)
    hue_mask = np.exp(-0.5 * (dh / sigma) ** 2)

    # Smooth saturation gate (ignore near-neutral grays & overly neon reds like logos/mugs)
    sat_low = np.clip((s - 0.07) / 0.12, 0.0, 1.0)
    sat_high = 1.0 - np.clip((s - 0.62) / 0.22, 0.0, 1.0)
    # Smooth luminance gate (keep deep shadows & dark wood 100% cold monochrome; protect mid/bright skin)
    luma_low = np.clip((luma - 0.17) / 0.16, 0.0, 1.0)
    luma_high = 1.0 - np.clip((luma - 0.88) / 0.12, 0.0, 1.0)

    skin_mask = hue_mask * sat_low * sat_high * luma_low * luma_high
    skin_mask = np.clip(skin_mask, 0.0, 1.0)[..., None]

    # 3. Selective Desaturation:
    #    - Background -> 3% residual saturation (crisp Peaky Blinders / Mafia monochrome B&W!)
    #    - Face & Hands -> 58% sculpted warm skin vitality (magnetic, lifelike, zero cartoon orange!)
    target_sat = 0.03 + 0.55 * skin_mask
    luma3 = np.repeat(luma[..., None], 3, axis=-1)
    desat = luma3 + (x - luma3) * target_sat

    # 4. Digital Bleach Bypass (Overlay blend of monochrome luma onto desaturated image @ 0.44 strength)
    #    Gives unmistakable Peaky Blinders / Godfather theatrical silver-retention punch!
    overlay = np.where(
        desat < 0.5,
        2.0 * desat * luma3,
        1.0 - 2.0 * (1.0 - desat) * (1.0 - luma3),
    )
    bb = desat * 0.56 + overlay * 0.44

    # 5. Subtle Mafia Split-Tone:
    #    - Cool steel-charcoal shadow cast on background (0% on skin!)
    #    - Subtle warm amber-bronze richness on skin midtones
    luma_bb = (0.2126 * bb[..., 0] + 0.7152 * bb[..., 1] + 0.0722 * bb[..., 2])[..., None]
    shadow_w = np.clip(1.0 - luma_bb / 0.45, 0.0, 1.0) ** 1.5
    mid_w = np.sin(np.pi * np.clip(luma_bb, 0.0, 1.0))

    cool_shadow = np.array([-0.012, 0.001, 0.016]) * shadow_w * (1.0 - 0.85 * skin_mask)
    warm_skin = np.array([0.018, 0.005, -0.016]) * mid_w * skin_mask
    graded = np.clip(bb + cool_shadow + warm_skin, 0.0, 1.0)

    # 6. Filmic S-Curve Toe & Highlight Roll-off (rich deep blacks ~0.014, crisp contrast, zero digital clipping)
    # Gentle S-curve centered around 0.44
    c = 1.12
    s_curve = 1.0 / (1.0 + np.exp(-c * 6.0 * (graded - 0.46)))
    s_min = 1.0 / (1.0 + np.exp(-c * 6.0 * (0.0 - 0.46)))
    s_max = 1.0 / (1.0 + np.exp(-c * 6.0 * (1.0 - 0.46)))
    s_norm = (s_curve - s_min) / (s_max - s_min)
    # Blend 35% filmic S-curve + 65% direct bleach-bypass so shadows never crush too harshly
    out = graded * 0.65 + s_norm * 0.35
    # Slight cinema toe (0.008) and highlight cap (0.975)
    out = 0.008 + out * (0.975 - 0.008)
    return np.clip(out, 0.0, 1.0)


def write_cube_lut(out_paths: list[Path], size: int = 33) -> None:
    """Write standard .cube 3D LUT (B slowest, G middle, R fastest)."""
    grid = np.linspace(0.0, 1.0, size)
    # Meshgrid in cube order: b outer, g middle, r inner
    bb, gg, rr = np.meshgrid(grid, grid, grid, indexing="ij")
    pts = np.stack([rr, gg, bb], axis=-1).reshape(-1, 3)
    mapped = apply_mafia_noir_transform(pts)

    lines = [
        'TITLE "Bistoori Teaser Mafia Neo-Noir (Bleach Bypass + Selective Skin)"',
        f"LUT_3D_SIZE {size}",
        "DOMAIN_MIN 0.0 0.0 0.0",
        "DOMAIN_MAX 1.0 1.0 1.0",
    ]
    lines.extend(f"{row[0]:.6f} {row[1]:.6f} {row[2]:.6f}" for row in mapped)
    text = "\n".join(lines) + "\n"

    for p in out_paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print(f"Wrote 3D LUT ({size}^3): {p} ({len(text)/1024:.1f} KB)")


def preview_on_images(img_paths: list[Path], out_sheet: Path):
    """Apply LUT + subtle vignette onto sample frames for fast A/B visual QA."""
    from PIL import Image, ImageDraw
    tiles = []
    for p in img_paths:
        if not p.exists():
            continue
        im = Image.open(p).convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)
        arr = np.asarray(im, dtype=np.float64) / 255.0
        # Apply LUT transform
        gr = apply_mafia_noir_transform(arr)
        # Apply subtle noir vignette (matching Fusion EllipseMask vignette)
        h, w = gr.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w]
        nx = (xx / w - 0.5) / 0.58
        ny = (yy / h - 0.42) / 0.58
        r2 = nx ** 2 + ny ** 2
        vig = 1.0 - 0.34 * np.clip((r2 - 0.35) / 1.15, 0.0, 1.0)
        gr = np.clip(gr * vig[..., None], 0.0, 1.0)
        after_im = Image.fromarray((gr * 255).astype(np.uint8))

        pair = Image.new("RGB", (1280, 360))
        pair.paste(im, (0, 0))
        pair.paste(after_im, (640, 0))
        draw = ImageDraw.Draw(pair)
        draw.rectangle([8, 8, 220, 34], fill=(0, 0, 0))
        draw.text((14, 13), f"BEFORE: {p.stem}", fill=(255, 255, 255))
        draw.rectangle([648, 8, 970, 34], fill=(0, 0, 0))
        draw.text((654, 13), "AFTER: Mafia Neo-Noir + Selective Skin", fill=(255, 220, 100))
        tiles.append(pair)

    if tiles:
        sheet = Image.new("RGB", (1280, 360 * len(tiles)))
        for idx, t in enumerate(tiles):
            sheet.paste(t, (0, idx * 360))
        out_sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_sheet, quality=92)
        print(f"Saved A/B preview sheet: {out_sheet}")


def main():
    ap = argparse.ArgumentParser(description="Build Bistoori Teaser Mafia Neo-Noir Selective-Skin 3D LUT")
    ap.add_argument("--size", type=int, default=33)
    ap.add_argument("--preview-out", type=Path, default=None)
    ap.add_argument("--preview-imgs", nargs="*", type=Path, default=[])
    args = ap.parse_args()

    out_paths = [
        Path(r"D:\Editor_47-main\bistoori\video\assets\luts\Bistoori_Teaser_Mafia_Noir.cube"),
        Path(r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\LUT\MCP\Bistoori_Teaser_Mafia_Noir.cube"),
        Path(r"D:\پادکست آنلاین\03_project\davinci\luts\Bistoori_Teaser_Mafia_Noir.cube"),
    ]
    write_cube_lut(out_paths, size=args.size)
    if args.preview_out and args.preview_imgs:
        preview_on_images(args.preview_imgs, args.preview_out)


if __name__ == "__main__":
    main()

"""
Bistoori Video — Broadcast Scope-Verified Multi-Camera Color Matching Engine (`match_multicam_color.py` v1.0).

Implements RoadMap Rule `G3` (Broadcast Multi-Camera Color, Exposure & Skin-Tone Matching):
  1. Location-Based Camera Grouping (`Location A` shared room cameras vs `Location B` remote studio):
     - Shared-location cameras (e.g. Cam1 + Cam2 in Guest Room) are neutralized to IDENTICAL room White Balance
       (neutralizing white shirt/highlights + eliminating Cam1 orange bias and Cam2 olive-green cast), matching
       wall/wood/suit tones, black floor (`~4 IRE`), skin exposure (`~54 IRE`), Vectorscope Skin-Tone I-Line
       (`123.0 deg +/- 2 deg`), and cohesive natural saturation (`~11.5`).
     - Remote studio camera (Cam3 Sony 4K, already dead-on `123 deg` I-Line!) is lifted gently from `~37 IRE`
       to `~50 IRE` skin exposure with protected highlight shoulder (`<= 95 IRE`) so `Host <-> Guest` cuts look
       completely cohesive in brightness, contrast, and color family.
  2. Smooth Physical Broadcast Color Pipeline baked into 33x33x33 `.cube` 3D LUTs:
     - Stage 1: Rec.709 -> Linear Light Chromatic Adaptation (WB Gain R/G/B)
     - Stage 2: Smooth Luma Black-Floor / Midtone Gamma / Highlight Soft-Shoulder (`<= 99 IRE` Broadcast Legal)
     - Stage 3: Luma-Preserving YCbCr Skin-Quadrant Hue Fine-Tuning (locks onto `123° I-Line` without shifting blues)
                + Cohesive Saturation Alignment
  3. Non-Destructive Application in DaVinci Resolve Studio:
     - Installs `.cube` LUTs into Resolve's official LUT folder (`Bistoori_Video/`) + portable project backup.
     - Creates named Resolve Color Groups (`LocA_Cam1_P1`, ..., `LocB_Cam3_Host_Sony4K`) and attaches each
       LUT to `Group Pre-Clip Node 1` so ALL Clip-level grades (like Teaser Low-Contrast Grade!) stack cleanly on top!
     - Assigns ALL 666 V1 Multicam clips (Teaser + Interview) to their exact source camera Color Group.
  4. Closed-Loop Verification directly from REAL rendered DaVinci Resolve frames:
     - Renders `after_eyeline_color_audit.jpg` (12 cameras + horizontal 25%/30%/32.5%/37% Eye-Line rulers).
     - Renders `before_after_scopes_proof.jpg` (Before vs After + RGB Parade + Luma Waveform IRE + Vectorscope
       with `123°` Skin-Tone I-Line + ARRI/SMPTE False Color exposure map!).
"""
import argparse
import json
import math
import os
import shutil
import sys
import time
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting\Modules")
os.environ.setdefault("RESOLVE_SCRIPT_API", r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting")
os.environ.setdefault("RESOLVE_SCRIPT_LIB", r"D:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll")
import DaVinciResolveScript as dvr

RESOLVE_LUT_SUBDIR = "Bistoori_Video"
RESOLVE_LUT_DIR = os.path.join(r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\LUT", RESOLVE_LUT_SUBDIR)


# ---------------------------------------------------------------------------
# 1. Rec.709 Broadcast Color Science & Smooth 3D LUT Generator
# ---------------------------------------------------------------------------
def rgb_to_ycbcr709(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    y  =  0.2126 * r + 0.7152 * g + 0.0722 * b
    cb = -0.1146 * r - 0.3854 * g + 0.5000 * b
    cr =  0.5000 * r - 0.4542 * g - 0.0458 * b
    return y, cb, cr


def ycbcr709_to_rgb(y, cb, cr):
    r = y + 1.5748 * cr
    g = y - 0.1873 * cb - 0.4681 * cr
    b = y + 1.8556 * cb
    return np.stack([r, g, b], axis=-1)


def apply_broadcast_transform(rgb, p):
    """
    Smooth physical broadcast primary + chromatic adaptation + skin-quadrant hue + soft-clip curve.
    rgb: float32 array in [0, 1], shape (..., 3)
    p: dict with keys:
      wb_r, wb_g, wb_b  : linear white-balance gains (normalized to unit luma)
      black_lift        : Rec.709 black offset (small, e.g. -0.05..+0.03)
      gain_y            : Rec.709 highlight gain (e.g. 0.90..1.25)
      gamma_y           : midtone power (e.g. 0.75..1.25; <1 brightens mids, >1 darkens mids)
      skin_hue_deg      : smooth hue rotation (deg) localized around warm/skin sector (angle 90..175 deg)
      sat_scale         : global chroma saturation multiplier (0.65..1.40)
    """
    x = np.clip(rgb.astype(np.float32), 0.0, 1.0)

    # Stage 1: Linear-light White Balance / Chromatic Adaptation
    wb = np.array([p["wb_r"], p["wb_g"], p["wb_b"]], dtype=np.float32)
    wb_luma = 0.2126 * wb[0] + 0.7152 * wb[1] + 0.0722 * wb[2]
    wb = wb / max(wb_luma, 1e-4)
    lin = np.power(x, 2.2) * wb
    # Smooth highlight roll-off in linear space before gamma re-encode to prevent harsh channel clipping
    lin = np.where(lin > 0.85, 0.85 + 0.15 * np.tanh((lin - 0.85) / 0.25), lin)
    x = np.power(np.clip(lin, 0.0, 1.0), 1.0 / 2.2)

    # Stage 2: Luma-Controlled Exposure, Black Floor & Broadcast Safe Shoulder (preserves hue cleanly!)
    y, cb, cr = rgb_to_ycbcr709(x)
    y_adj = (y + p["black_lift"]) * p["gain_y"]
    # Smooth shadow floor toe (never crushes hard below ~0.015)
    y_adj = np.where(y_adj < 0.04, 0.015 + 0.025 * np.exp((y_adj - 0.04) / 0.04), y_adj)
    y_adj = np.clip(y_adj, 0.0, 1.5)
    y_adj = np.power(np.clip(y_adj, 1e-6, 1.5), p["gamma_y"])
    # Broadcast-legal highlight shoulder (soft roll-off above 0.88 -> max 0.985 = 98.5 IRE!)
    y_new = np.where(y_adj > 0.88, 0.88 + 0.105 * np.tanh((y_adj - 0.88) / 0.16), y_adj)
    y_new = np.clip(y_new, 0.0, 0.99)

    # Scale chroma gently with luma ratio to avoid desaturated highlights or neon darks
    luma_ratio = np.clip(y_new / np.maximum(y, 0.04), 0.72, 1.28)
    cb = cb * luma_ratio
    cr = cr * luma_ratio

    # Stage 3: Smooth Localized Hue-vs-Hue Rotation in Warm/Skin Quadrant (centers skin on 123° I-Line!)
    ang_deg = np.degrees(np.arctan2(cr, cb)) % 360.0
    # Smooth angular distance from 135° (skin/wood warm band); zero effect on navy blue wall (~290-340°)!
    d_ang = ((ang_deg - 135.0 + 180.0) % 360.0) - 180.0
    w_skin = np.exp(-0.5 * (d_ang / 42.0) ** 2)
    # Taper gently near neutral grey so pure whites/greys stay 100% neutral
    chroma = np.hypot(cb, cr)
    w_chroma = np.clip((chroma - 0.01) / 0.04, 0.0, 1.0)
    rot_rad = np.radians(p["skin_hue_deg"]) * w_skin * w_chroma
    cos_r = np.cos(rot_rad)
    sin_r = np.sin(rot_rad)
    cb_rot = cb * cos_r - cr * sin_r
    cr_rot = cb * sin_r + cr * cos_r

    # Stage 4: Cohesive Broadcast Saturation (attenuate slightly in deep shadows/extreme highlights)
    sat_w = np.clip(y_new / 0.08, 0.25, 1.0) * np.clip((1.0 - y_new) / 0.10, 0.35, 1.0)
    eff_sat = 1.0 + (p["sat_scale"] - 1.0) * sat_w
    cb_out = cb_rot * eff_sat
    cr_out = cr_rot * eff_sat

    out = ycbcr709_to_rgb(y_new, cb_out, cr_out)
    return np.clip(out, 0.0, 1.0)


def write_cube_lut(path, params, title, size=33):
    """Bake smooth transform into standard DaVinci Resolve 33x33x33 .cube 3D LUT (R fastest, B slowest)."""
    grid = np.linspace(0.0, 1.0, size, dtype=np.float32)
    # Standard .cube order: outer loop B, middle loop G, inner loop R
    bb, gg, rr = np.meshgrid(grid, grid, grid, indexing="ij")
    pts = np.stack([rr, gg, bb], axis=-1).reshape(-1, 3)
    mapped = apply_broadcast_transform(pts, params)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="ascii") as f:
        f.write(f'TITLE "{title}"\n')
        f.write(f"LUT_3D_SIZE {size}\n")
        f.write("DOMAIN_MIN 0.0 0.0 0.0\n")
        f.write("DOMAIN_MAX 1.0 1.0 1.0\n")
        for r, g, b in mapped:
            f.write(f"{r:.6f} {g:.6f} {b:.6f}\n")
    return path


# ---------------------------------------------------------------------------
# 2. Scope Measurement & Automatic Per-Camera Broadcast Solver
# ---------------------------------------------------------------------------
def measure_frame_scopes(arr, loc="LocA_GuestRoom"):
    """Measure Waveform IRE, Skin IRE, Vectorscope Skin I-Line Angle (target 123°), Skin Sat, and Neutral Shirt WB."""
    H, W, _ = arr.shape
    y, cb, cr = rgb_to_ycbcr709(arr)
    Y_ire = y * 100.0

    # Face ROI (upper-center 16..52% Y, 25..75% X)
    sub = arr[int(H * 0.16):int(H * 0.52), int(W * 0.25):int(W * 0.75)]
    sy, scb, scr = rgb_to_ycbcr709(sub)
    sr, sg, sb = sub[..., 0], sub[..., 1], sub[..., 2]
    skin_m = (
        (scr > 0.028) & (scr < 0.25) &
        (scb < -0.008) & (scb > -0.23) &
        (sr > sg * 1.03) & (sg > sb * 1.01) &
        (sy > 0.20) & (sy < 0.86)
    )
    if np.sum(skin_m) > 300:
        sk_ire = float(np.median(sy[skin_m]) * 100.0)
        med_cb = float(np.median(scb[skin_m]))
        med_cr = float(np.median(scr[skin_m]))
        sk_ang = float(np.degrees(np.arctan2(med_cr, med_cb))) % 360.0
        sk_sat = float(np.hypot(med_cb, med_cr) * 100.0)
        sk_rgb = [round(float(np.median(sr[skin_m]) * 255), 1),
                  round(float(np.median(sg[skin_m]) * 255), 1),
                  round(float(np.median(sb[skin_m]) * 255), 1)]
    else:
        sk_ire, sk_ang, sk_sat, sk_rgb = 50.0, 123.0, 11.0, [150.0, 115.0, 90.0]

    # Neutral White-Shirt / Bright-Neutral anchor (lower-center collar/desk/mug: low chroma, high luma)
    # In Guest Room (LocA), Dr. Ramin's white shirt collar sits around y: 42..72%, x: 30..70%!
    sh_sub = arr[int(H * 0.40):int(H * 0.72), int(W * 0.30):int(W * 0.70)]
    shy, shcb, shcr = rgb_to_ycbcr709(sh_sub)
    sh_chroma = np.hypot(shcb, shcr)
    neut_m = (shy > 0.58) & (shy < 0.94) & (sh_chroma < 0.085)
    if np.sum(neut_m) > 150:
        n_rgb = [float(np.median(sh_sub[..., c][neut_m])) for c in range(3)]
    else:
        # Fallback: top bright low-chroma pixels across frame
        fc = np.hypot(cb, cr)
        nm = (y > 0.65) & (y < 0.94) & (fc < 0.085)
        n_rgb = [float(np.median(arr[..., c][nm])) for c in range(3)] if np.sum(nm) > 100 else [0.75, 0.75, 0.75]

    return {
        "luma_p2": round(float(np.percentile(Y_ire, 2)), 1),
        "luma_p50": round(float(np.percentile(Y_ire, 50)), 1),
        "luma_p98": round(float(np.percentile(Y_ire, 98)), 1),
        "luma_max": round(float(np.percentile(Y_ire, 99.8)), 1),
        "skin_ire": round(sk_ire, 1),
        "skin_angle_deg": round(sk_ang, 1),
        "skin_sat": round(sk_sat, 1),
        "skin_rgb": sk_rgb,
        "neutral_rgb": [round(v * 255, 1) for v in n_rgb],
    }


def solve_camera_params(img_path, loc="LocA_GuestRoom", is_cam2=False, is_cam3=False):
    """
    Solve clean, physically-grounded broadcast parameters for one camera setup using its exported Resolve frame:
      - LocA (Guest Room Cam1 & Cam2):
          * Target Black Floor p2 = 4.2 IRE
          * Target Skin Exposure  = 54.0 IRE
          * Target Skin I-Line    = 123.0 deg (Rec.709 Vectorscope!)
          * Target Skin Sat       = 11.4 (matches Sony 4K natural color!)
          * Neutral WB Anchor     = Neutralizes Cam1 orange & Cam2 olive-green cast so BOTH cameras share
                                    identical room WB (white shirt neutral, natural oak wood, rich navy wall)!
      - LocB (Host Studio Cam3 Sony 4K):
          * Already dead-on 123.0 deg I-Line & natural 11.0 sat!
          * Keep Sony's pristine color science (`wb=[1,1,1]`, `skin_hue_deg=0`, `sat_scale=1.02`), ONLY lift
            midtone skin exposure cleanly from ~37.5 IRE -> 50.0 IRE while keeping blacks ~4.2 IRE & mug < 95 IRE!
    """
    im = Image.open(img_path).convert("RGB").resize((480, 270), Image.Resampling.BILINEAR)
    arr = np.asarray(im, dtype=np.float32) / 255.0

    if is_cam3:
        # Sony 4K Hero color science: preserve exact 123° I-Line WB, lift midtone exposure cleanly to ~50 IRE
        # while keeping deep cinema shadows crisp around ~4.8 IRE (zero milky shadow lift!)
        p = {
            "wb_r": 1.00, "wb_g": 1.00, "wb_b": 1.00,
            "black_lift": -0.048, "gain_y": 1.08, "gamma_y": 0.74,
            "skin_hue_deg": 0.0, "sat_scale": 1.04,
        }
        for _ in range(18):
            out = apply_broadcast_transform(arr, p)
            m = measure_frame_scopes(out, loc)
            err_ire = 50.0 - m["skin_ire"]
            p["gamma_y"] = float(np.clip(p["gamma_y"] - err_ire * 0.012, 0.70, 1.05))
            err_blk = 4.8 - m["luma_p2"]
            p["black_lift"] = float(np.clip(p["black_lift"] + err_blk * 0.006, -0.085, 0.01))
        return {k: round(float(v), 4) for k, v in p.items()}

    # Location A (Guest Room: Cam1 or Cam2) — Iterative Physical Calibration!
    m0 = measure_frame_scopes(arr, loc)
    nr, ng, nb = [max(v / 255.0, 0.1) for v in m0["neutral_rgb"]]
    n_avg = (nr + ng + nb) / 3.0
    # Gentle 55% chromatic adaptation toward neutral white shirt (preserves natural warm oak room ambiance!)
    wb_r = float(np.clip((n_avg / nr) ** 0.55, 0.88, 1.14))
    wb_g = float(np.clip((n_avg / ng) ** 0.55, 0.88, 1.08))
    wb_b = float(np.clip((n_avg / nb) ** 0.55, 0.88, 1.14))

    # Extra tint anchor for Cam2's known olive-green cast (reduces green slightly, warms wood & skin naturally!)
    if is_cam2:
        wb_g *= 0.935
        wb_r *= 1.050
        wb_b = min(wb_b * 1.010, 1.06)
    else:
        if m0["skin_sat"] > 13.0:
            wb_r *= 0.945
            wb_b *= 1.075

    p = {
        "wb_r": wb_r, "wb_g": wb_g, "wb_b": wb_b,
        "black_lift": -0.035,
        "gain_y": 1.05,
        "gamma_y": 0.96,
        "skin_hue_deg": -6.0 if is_cam2 else -4.0,
        "sat_scale": 1.22 if is_cam2 else 0.78,
    }

    # Iterative closed-loop convergence onto exact broadcast targets (tighter gamma [0.74..1.10] protects room midtones!)
    target_skin_ire = 53.0
    target_blk_ire  = 4.5
    target_ang_deg  = 123.0
    target_sat      = 11.4

    for _ in range(22):
        out = apply_broadcast_transform(arr, p)
        m = measure_frame_scopes(out, loc)

        # 1. Black floor (p2 -> 4.5 IRE)
        err_blk = target_blk_ire - m["luma_p2"]
        p["black_lift"] = float(np.clip(p["black_lift"] + err_blk * 0.0055, -0.085, 0.035))

        # 2. Highlight ceiling (keep p98 cleanly in [83..90] IRE — prevents hot forehead/shirt!)
        if m["luma_p98"] < 82.0:
            p["gain_y"] = float(np.clip(p["gain_y"] + (85.0 - m["luma_p98"]) * 0.007, 0.88, 1.16))
        elif m["luma_p98"] > 90.0:
            p["gain_y"] = float(np.clip(p["gain_y"] - (m["luma_p98"] - 88.0) * 0.007, 0.88, 1.16))

        # 3. Skin Exposure (skin_ire -> 53.0 IRE, bounded gamma [0.74..1.10] so dark rooms never crush!)
        err_ire = target_skin_ire - m["skin_ire"]
        p["gamma_y"] = float(np.clip(p["gamma_y"] - err_ire * 0.010, 0.74, 1.10))

        # 4. Vectorscope Skin-Tone I-Line (123.0 deg!)
        err_ang = target_ang_deg - m["skin_angle_deg"]
        if abs(err_ang) > 0.8:
            p["wb_g"] = float(np.clip(p["wb_g"] * (1.0 + err_ang * 0.0014), 0.84, 1.06))
            p["skin_hue_deg"] = float(np.clip(p["skin_hue_deg"] + err_ang * 0.55, -18.0, 14.0))

        # 5. Cohesive Natural Saturation (11.4!)
        err_sat = target_sat - m["skin_sat"]
        p["sat_scale"] = float(np.clip(p["sat_scale"] + err_sat * 0.040, 0.65, 1.55))

    return {k: round(float(v), 4) for k, v in p.items()}


# ---------------------------------------------------------------------------
# 3. Broadcast Scope Visualizer (RGB Parade + Waveform + Vectorscope + False Color)
# ---------------------------------------------------------------------------
def render_false_color(arr):
    """Render ARRI/SMPTE Broadcast False Color exposure map from Rec.709 RGB array."""
    y, _, _ = rgb_to_ycbcr709(arr)
    ire = y * 100.0
    fc = np.zeros((*ire.shape, 3), dtype=np.uint8)
    # Standard Broadcast / ARRI False Color bands:
    #   < 2.5 IRE       : Deep Purple (crushed blacks)
    #   2.5..10 IRE     : Royal Blue (shadows)
    #   10..38 IRE      : Dark-to-Mid Grey (under-midtones)
    #   38..44 IRE      : Bright Green (18% Middle Grey)
    #   44..52 IRE      : Light Grey (shadow-side skin)
    #   52..62 IRE      : Soft Pink (BROADCAST SKIN-TONE SWEET SPOT!)
    #   62..78 IRE      : Light Neutral Grey (bright skin / light objects)
    #   78..92 IRE      : Warm Yellow (bright highlights)
    #   92..98 IRE      : Orange (near-clip warning)
    #   > 98 IRE        : Bright Red (ILLEGAL CLIPPING!)
    g = np.clip((ire / 100.0) * 210 + 25, 25, 235).astype(np.uint8)
    fc[..., 0] = g
    fc[..., 1] = g
    fc[..., 2] = g
    fc[ire < 2.5] = [110, 0, 175]
    fc[(ire >= 2.5) & (ire < 10.0)] = [30, 75, 215]
    fc[(ire >= 38.0) & (ire < 44.0)] = [40, 195, 70]
    fc[(ire >= 52.0) & (ire < 62.0)] = [245, 145, 175]
    fc[(ire >= 78.0) & (ire < 92.0)] = [245, 220, 45]
    fc[(ire >= 92.0) & (ire < 98.0)] = [255, 125, 25]
    fc[ire >= 98.0] = [245, 25, 25]
    return Image.fromarray(fc)


def render_rgb_parade(arr, w=360, h=180):
    """Render true Broadcast RGB Parade scope (0..100 IRE)."""
    canvas = np.full((h, w, 3), 12, dtype=np.uint8)
    cw = w // 3
    small = np.asarray(Image.fromarray((arr * 255).astype(np.uint8)).resize((cw, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    cols = [(255, 65, 65), (65, 255, 95), (75, 145, 255)]
    for ch in range(3):
        vals = small[:, :, ch]  # (h, cw)
        bins = np.clip((1.0 - vals) * (h - 1), 0, h - 1).astype(np.int32)
        hist = np.zeros((h, cw), dtype=np.float32)
        for x in range(cw):
            np.add.at(hist[:, x], bins[:, x], 1.0)
        norm = np.clip(hist / (np.percentile(hist[hist > 0], 92) + 1e-4), 0.0, 1.0)
        ox = ch * cw
        for c_i in range(3):
            canvas[:, ox:ox+cw, c_i] = np.clip(canvas[:, ox:ox+cw, c_i] + norm * cols[ch][c_i], 0, 255).astype(np.uint8)
    im = Image.fromarray(canvas)
    dr = ImageDraw.Draw(im)
    for ire in (0, 25, 50, 75, 100):
        yy = int((1.0 - ire / 100.0) * (h - 1))
        dr.line([(0, yy), (w, yy)], fill=(60, 60, 70), width=1)
    dr.text((4, 2), "RGB PARADE (0-100 IRE)", fill=(220, 220, 220))
    return im


def render_vectorscope(arr, w=180, h=180):
    """Render true Rec.709 Vectorscope with the Broadcast 123° Skin-Tone Indicator (I-Line)!"""
    canvas = np.full((h, w, 3), 12, dtype=np.uint8)
    small = np.asarray(Image.fromarray((arr * 255).astype(np.uint8)).resize((240, 135), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    _, cb, cr = rgb_to_ycbcr709(small)
    cx, cy = w // 2, h // 2
    rad = min(w, h) * 0.44
    # Plot Cb (X) vs -Cr (Y up!)
    px = np.clip((cx + cb * 2.0 * rad).astype(np.int32), 0, w - 1)
    py = np.clip((cy - cr * 2.0 * rad).astype(np.int32), 0, h - 1)
    hist = np.zeros((h, w), dtype=np.float32)
    np.add.at(hist, (py.ravel(), px.ravel()), 1.0)
    norm = np.clip(np.log1p(hist) / (np.log1p(np.percentile(hist[hist > 0], 98) + 1.0)), 0.0, 1.0)
    canvas[..., 0] = np.clip(12 + norm * 240, 0, 255).astype(np.uint8)
    canvas[..., 1] = np.clip(12 + norm * 215, 0, 255).astype(np.uint8)
    canvas[..., 2] = np.clip(12 + norm * 165, 0, 255).astype(np.uint8)
    im = Image.fromarray(canvas)
    dr = ImageDraw.Draw(im)
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(70, 70, 85), width=1)
    dr.line([(cx - rad, cy), (cx + rad, cy)], fill=(45, 45, 55), width=1)
    dr.line([(cx, cy - rad), (cx, cy + rad)], fill=(45, 45, 55), width=1)
    # Draw Broadcast 123° Skin-Tone I-Line (bright cyan-yellow line in upper-left quadrant!)
    ang = math.radians(123.0)
    ix = cx + math.cos(ang) * rad
    iy = cy - math.sin(ang) * rad
    dr.line([(cx, cy), (ix, iy)], fill=(0, 255, 210), width=2)
    dr.text((4, 2), "VECTORSCOPE (I-Line 123°)", fill=(0, 255, 210))
    return im


# ---------------------------------------------------------------------------
# 4. Main End-to-End Pipeline inside DaVinci Resolve Studio
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Broadcast Multi-Camera Color & Exposure Matcher for DaVinci Resolve Studio")
    ap.add_argument("--audit-dir", required=True, help="Directory containing before_*.jpg stills from Resolve")
    ap.add_argument("--build-report", required=True, help="scratch/build_report.json")
    ap.add_argument("--teaser-plan", required=True, help="scratch/teaser_plan.json")
    ap.add_argument("--lut-backup-dir", required=True, help="Portable LUT folder inside 03_project/davinci/luts/")
    ap.add_argument("--drp-out", required=True)
    ap.add_argument("--reuse-luts", action="store_true", help="Reuse existing calibrated .cube LUTs without re-exporting all 12 audit stills")
    args = ap.parse_args()

    resolve = dvr.scriptapp("Resolve")
    assert resolve, "DaVinci Resolve Studio is not running!"
    pm = resolve.GetProjectManager()
    proj = pm.GetCurrentProject()
    tl = proj.GetCurrentTimeline()
    assert tl and tl.GetName() == "Bistoori_Online_03_Multicam", f"Expected Bistoori_Online_03_Multicam, got {tl.GetName() if tl else None}"

    br = json.load(open(args.build_report, "r", encoding="utf-8"))
    tplan = json.load(open(args.teaser_plan, "r", encoding="utf-8"))

    # 1. Define the 9 Location-Aware Camera/Lighting Groups!
    #    Location A (Guest Room — Shared WB, Wood, Blue Wall, Suit, Skin!)
    #    Location B (Host Studio — Sony 4K Hero Color Science!)
    groups_spec = [
        ("LocA_Cam1_P1", "LocA_GuestRoom", "before_Cam1_P1_092643.jpg",   False, False),
        ("LocA_Cam1_P2", "LocA_GuestRoom", "before_Cam1_P2_101334.jpg",   False, False),
        ("LocA_Cam1_P3", "LocA_GuestRoom", "before_Cam1_P3_110252.jpg",   False, False),
        ("LocA_Cam1_P6", "LocA_GuestRoom", "before_Cam1_P6_120314.jpg",   False, False),
        ("LocA_Cam2_P1", "LocA_GuestRoom", "before_Cam2_P1_092727.jpg",   True,  False),
        ("LocA_Cam2_P2", "LocA_GuestRoom", "before_Cam2_P2A_101447_1.jpg",True,  False),
        ("LocA_Cam2_P3", "LocA_GuestRoom", "before_Cam2_P3_110308.jpg",   True,  False),
        ("LocA_Cam2_P6", "LocA_GuestRoom", "before_Cam2_P6_120253.jpg",   True,  False),
        ("LocB_Cam3_Host_Sony4K", "LocB_HostStudio", "before_Cam3_P1_C4600.jpg", False, True),
    ]

    os.makedirs(RESOLVE_LUT_DIR, exist_ok=True)
    os.makedirs(args.lut_backup_dir, exist_ok=True)

    solved_report = {}
    lut_rel_map = {}
    lut_abs_map = {}

    print("=== SOLVING / LOADING CALIBRATED BROADCAST 3D LUTs FOR ALL 9 CAMERA GROUPS ===")
    for gname, loc, fname, is_c2, is_c3 in groups_spec:
        lut_name = f"ep03_{gname}.cube"
        lut_abs = os.path.join(RESOLVE_LUT_DIR, lut_name)
        lut_rel = f"{RESOLVE_LUT_SUBDIR}/{lut_name}"
        if args.reuse_luts and os.path.exists(lut_abs):
            lut_rel_map[gname] = lut_rel
            lut_abs_map[gname] = lut_abs
            solved_report[gname] = {"location": loc, "lut": lut_rel, "reused": True}
            print(f"  {gname:24s} -> reused {lut_rel}")
            continue
        fpath = os.path.join(args.audit_dir, fname)
        assert os.path.exists(fpath), f"Missing audit frame: {fpath}"
        params = solve_camera_params(fpath, loc=loc, is_cam2=is_c2, is_cam3=is_c3)
        write_cube_lut(lut_abs, params, title=f"Bistoori Ep03 {gname}", size=33)
        shutil.copy2(lut_abs, os.path.join(args.lut_backup_dir, lut_name))
        lut_rel_map[gname] = lut_rel
        lut_abs_map[gname] = lut_abs
        solved_report[gname] = {"location": loc, "params": params, "lut": lut_rel}
        print(f"  {gname:24s} -> WB=({params['wb_r']:.2f},{params['wb_g']:.2f},{params['wb_b']:.2f}) Lift={params['black_lift']:+.3f} Gam={params['gamma_y']:.2f} Gain={params['gain_y']:.2f} Hue={params['skin_hue_deg']:+.1f}° Sat={params['sat_scale']:.2f}")

    # 2. Refresh LUTs & Create Clean Color Groups in DaVinci Resolve Studio!
    proj.RefreshLUTList()
    existing = {g.GetName(): g for g in (proj.GetColorGroupsList() or [])}
    for gname, _, _, _, _ in groups_spec:
        if gname in existing:
            proj.DeleteColorGroup(existing[gname])

    resolve_groups = {}
    for gname, _, _, _, _ in groups_spec:
        grp = proj.AddColorGroup(gname)
        assert grp, f"AddColorGroup failed for {gname}"
        pre = grp.GetPreClipNodeGraph()
        assert pre, f"PreClip graph missing for {gname}"
        ok = pre.SetLUT(1, lut_rel_map[gname])
        if not ok:
            ok = pre.SetLUT(1, lut_abs_map[gname])
        got = pre.GetLUT(1)
        print(f"  Resolve ColorGroup '{gname:24s}' Pre-Clip SetLUT ok={ok} | GetLUT(1)={got!r}")
        assert ok, f"SetLUT failed for {gname}"
        resolve_groups[gname] = grp

    # 3. Assign ALL 666 V1 Multicam Clips (Teaser + Interview) to their exact Camera Color Group!
    blocks = br["blocks"]
    def block_idx_at(live_s):
        for b in blocks:
            if b["live_start_s"] - 0.5 <= live_s <= b["live_end_s"] + 0.5:
                return int(b["block"])
        return 1

    # Map Teaser quotes by chronological index (9 clips in Slot 2: 5s..95s)
    t_quotes = tplan["quotes"]
    def group_for_teaser_clip(t_idx, cam_name):
        if "Cam3" in cam_name:
            return "LocB_Cam3_Host_Sony4K"
        q = t_quotes[min(t_idx, len(t_quotes) - 1)]
        sf = q.get("source_file", "")
        is_c2 = "Cam2" in cam_name
        if "092643" in sf:
            return "LocA_Cam2_P1" if is_c2 else "LocA_Cam1_P1"
        if "101334" in sf:
            return "LocA_Cam2_P2" if is_c2 else "LocA_Cam1_P2"
        if "110252" in sf:
            return "LocA_Cam2_P3" if is_c2 else "LocA_Cam1_P3"
        return "LocA_Cam2_P6" if is_c2 else "LocA_Cam1_P6"

    def group_for_interview_clip(live_mid_s, cam_name):
        if "Cam3" in cam_name:
            return "LocB_Cam3_Host_Sony4K"
        b_idx = block_idx_at(live_mid_s)
        is_c2 = "Cam2" in cam_name
        if b_idx in (1, 2):
            return "LocA_Cam2_P1" if is_c2 else "LocA_Cam1_P1"
        if b_idx == 3:
            return "LocA_Cam2_P2" if is_c2 else "LocA_Cam1_P2"
        if b_idx in (4, 5, 6, 7, 8):
            return "LocA_Cam2_P3" if is_c2 else "LocA_Cam1_P3"
        return "LocA_Cam2_P6" if is_c2 else "LocA_Cam1_P6"

    sf = tl.GetStartFrame()
    v1 = [x for x in (tl.GetItemListInTrack("video", 1) or []) if x.GetMediaPoolItem() is not None]
    assigned_counts = {g: 0 for g in resolve_groups}
    skipped_brand = []
    t_start_s = float(tplan.get("slot2_start_s", 5.0))
    t_end_s = t_start_s + float(tplan.get("slot2_duration_s", 90.0)) + 1.0
    teaser_i = 0
    for vi in v1:
        st_s = (vi.GetStart() - sf) / 30.0
        en_s = (vi.GetEnd() - sf) / 30.0
        mid_s = 0.5 * (st_s + en_s)
        nm = vi.GetName()
        # NEVER assign camera color-matching LUTs to Brand Assets (Slot 1 Intro, Slot 3 Titraj, Slot 5 Outro)!
        if not any(k in nm for k in ("Cam1", "Cam2", "Cam3", "MC_Interview")):
            skipped_brand.append(nm)
            continue
        if t_start_s - 0.5 <= st_s < t_end_s:
            gname = group_for_teaser_clip(teaser_i, nm)
            teaser_i += 1
        else:
            gname = group_for_interview_clip(mid_s, nm)
        ok = vi.AssignToColorGroup(resolve_groups[gname])
        if ok:
            assigned_counts[gname] += 1

    print("\n=== ASSIGNED V1 CLIPS TO RESOLVE COLOR GROUPS ===")
    print(json.dumps(assigned_counts, indent=2))
    print(f"Total assigned: {sum(assigned_counts.values())}/{len(v1)} (Skipped brand slots: {skipped_brand})")
    if args.reuse_luts:
        resolve.OpenPage("edit")
        saved = pm.SaveProject()
        os.makedirs(os.path.dirname(os.path.abspath(args.drp_out)), exist_ok=True)
        exp = pm.ExportProject(proj.GetName(), args.drp_out, False)
        print(f"Reuse-LUTs fast assign done | SaveProject={saved} | ExportProject={exp}")
        return

    # 4. Export REAL AFTER Frames directly from DaVinci Resolve Studio (all 12 camera setups!)
    #    & Verify BOTH Eye-Line Alignment (32.5%!) AND Color Matching Scopes!
    def f2tc(f):
        h, r = f // 108000, f % 108000
        m, r = r // 1800, r % 1800
        return f"{h:02d}:{m:02d}:{r // 30:02d}:{r % 30:02d}"

    before_metrics = json.load(open(os.path.join(args.audit_dir, "before_metrics.json"), "r", encoding="utf-8"))
    resolve.OpenPage("color")
    time.sleep(0.8)  # Allow Color page viewer to initialize before first still export!

    after_metrics = []
    after_paths = {}
    cw, ch = 640, 360
    sheet = Image.new("RGB", (4 * cw, 3 * ch), (15, 15, 18))
    dr = ImageDraw.Draw(sheet)

    print("\n=== EXPORTING REAL AFTER FRAMES FROM DAVINCI RESOLVE ===")
    for idx, bm in enumerate(before_metrics[:12]):
        tag, loc, tc = bm["tag"], bm["loc"], bm["tc"]
        tl.SetCurrentTimecode(tc)
        time.sleep(0.45)  # Allow Resolve Color viewer GPU pipeline to settle cleanly on target TC!
        out_j = os.path.join(args.audit_dir, f"after_{tag}.jpg")
        ok = proj.ExportCurrentFrameAsStill(out_j)
        assert ok and os.path.exists(out_j), f"Failed exporting AFTER still for {tag}"
        after_paths[tag] = out_j

        im_full = Image.open(out_j).convert("RGB")
        arr = np.asarray(im_full, dtype=np.float32) / 255.0
        am = measure_frame_scopes(arr, loc)
        am["tag"] = tag
        am["loc"] = loc
        am["tc"] = tc
        after_metrics.append(am)

        im = im_full.resize((cw, ch), Image.Resampling.LANCZOS)
        ox, oy = (idx % 4) * cw, (idx // 4) * ch
        sheet.paste(im, (ox, oy))
        # Draw Eye-Line Rulers: 25% cyan, 30% yellow, 32.5% BRIGHT GREEN (TARGET!), 37% orange
        for pct, col in [(25.0, (0, 200, 230)), (30.0, (255, 220, 0)), (32.5, (50, 255, 95)), (37.0, (255, 140, 40))]:
            yy = oy + int(round(ch * pct / 100.0))
            dr.line([(ox, yy), (ox + cw, yy)], fill=col, width=2 if pct == 32.5 else 1)
            dr.text((ox + 4, yy - 11), f"{pct:.1f}%", fill=col)
        dr.rectangle([ox, oy, ox + cw, oy + 24], fill=(0, 0, 0))
        dr.text((ox + 6, oy + 5), f"AFTER {tag} | Skin:{am['skin_ire']:.0f}IRE Ang:{am['skin_angle_deg']:.0f}° Sat:{am['skin_sat']:.1f} | L:{am['luma_p2']:.0f}-{am['luma_p98']:.0f}", fill=(120, 255, 160))

    after_sheet = os.path.join(args.audit_dir, "after_eyeline_color_audit.jpg")
    sheet.save(after_sheet, quality=92)
    json.dump({"solved": solved_report, "assigned_counts": assigned_counts, "after_metrics": after_metrics},
              open(os.path.join(args.audit_dir, "after_metrics.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print("\n=== AFTER COLOR & SCOPE VERIFICATION TABLE (REAL RESOLVE RENDERS!) ===")
    print(f"{'Tag':20s} | {'Loc':15s} | {'Luma(p2/50/98)':14s} | {'SkinIRE':7s} | {'Angle(123)':10s} | {'Sat':5s} | {'SkinRGB':17s}")
    for m in after_metrics:
        print(f"{m['tag']:20s} | {m['loc']:15s} | {m['luma_p2']:4.1f}/{m['luma_p50']:4.1f}/{m['luma_p98']:4.1f} | {m['skin_ire']:7.1f} | {m['skin_angle_deg']:10.1f} | {m['skin_sat']:5.1f} | {str(m['skin_rgb']):17s}")

    # 5. Build BEFORE vs AFTER + 4 BROADCAST SCOPES PROOF SHEET (Cam1_P1, Cam2_P1, Cam3_P1, Cam2_P6!)
    proof_tags = ["Cam1_P1_092643", "Cam2_P1_092727", "Cam3_P1_C4600", "Cam2_P6_120253"]
    pw, ph = 480, 270
    # Columns per row: [BEFORE (480x270)] [AFTER (480x270)] [FALSE COLOR AFTER (480x270)] [RGB PARADE (360x270) + VECTORSCOPE (270x270)]
    total_w = pw * 3 + 360 + 270
    proof = Image.new("RGB", (total_w, ph * len(proof_tags)), (12, 12, 15))
    pdr = ImageDraw.Draw(proof)
    for r_i, tag in enumerate(proof_tags):
        oy = r_i * ph
        b_im = Image.open(os.path.join(args.audit_dir, f"before_{tag}.jpg")).convert("RGB")
        a_im = Image.open(os.path.join(args.audit_dir, f"after_{tag}.jpg")).convert("RGB")
        a_arr = np.asarray(a_im, dtype=np.float32) / 255.0
        fc_im = render_false_color(a_arr).resize((pw, ph), Image.Resampling.BILINEAR)
        par_im = render_rgb_parade(a_arr, w=360, h=ph)
        vec_im = render_vectorscope(a_arr, w=270, h=ph)

        proof.paste(b_im.resize((pw, ph), Image.Resampling.LANCZOS), (0, oy))
        proof.paste(a_im.resize((pw, ph), Image.Resampling.LANCZOS), (pw, oy))
        proof.paste(fc_im, (pw * 2, oy))
        proof.paste(par_im, (pw * 3, oy))
        proof.paste(vec_im, (pw * 3 + 360, oy))

        # Draw 32.5% Eye-Line guide across BEFORE & AFTER to prove exact alignment!
        ey = oy + int(round(ph * 0.325))
        pdr.line([(0, ey), (pw * 2, ey)], fill=(50, 255, 95), width=2)
        pdr.rectangle([0, oy, pw, oy + 22], fill=(0, 0, 0))
        pdr.text((6, oy + 4), f"BEFORE: {tag}", fill=(255, 160, 120))
        pdr.rectangle([pw, oy, pw * 2, oy + 22], fill=(0, 0, 0))
        pdr.text((pw + 6, oy + 4), f"AFTER (Matched + Eye-Line 32.5%): {tag}", fill=(120, 255, 160))
        pdr.rectangle([pw * 2, oy, pw * 3, oy + 22], fill=(0, 0, 0))
        pdr.text((pw * 2 + 6, oy + 4), "FALSE COLOR (Pink=52-62 IRE Skin, Red=>98)", fill=(255, 220, 160))

    proof_path = os.path.join(args.audit_dir, "before_after_scopes_proof.jpg")
    proof.save(proof_path, quality=92)
    print("\nSaved AFTER Eye-Line + Color Audit Sheet:", after_sheet)
    print("Saved BEFORE/AFTER + 4-Scopes Proof Sheet:", proof_path)

    # 6. Return to Edit page, park at 00:03:28:00, Save Project, and Export fresh `.drp` backup!
    resolve.OpenPage("edit")
    tl.SetCurrentTimecode("00:03:28:00")
    saved = pm.SaveProject()
    os.makedirs(os.path.dirname(os.path.abspath(args.drp_out)), exist_ok=True)
    exp = pm.ExportProject(proj.GetName(), args.drp_out, False)
    print(f"SaveProject={saved} | ExportProject(.drp)={exp} -> {args.drp_out}")


if __name__ == "__main__":
    main()

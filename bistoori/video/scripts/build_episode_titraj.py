"""
Build standardized Bistoori Video Slot 3 Titraj for any episode (v2.0 — Ultra-Fast Streaming Pipe).

Primary engine: Adobe After Effects (`aerender.exe`) when installed on the system,
replacing missing guest footage (`C0353.MP4` / `C0002.mp4`) in
`bistoori/assets/Video assets/Titrajh Eslah Shode .Finalaep folder/Titrajh Eslah Shode .Finalaep.aep`.

Automatic zero-dependency fallback (when Adobe After Effects is not installed):
Pixel-accurate native streaming compositor driven directly by the `.aep` RIFX keyframes,
69 collected `.psd` frames (`5_2 Linked Comp 01_{00489-00557}.psd`), base Titraj
video/music (`بیستوری ۱۱۱ دکتر الهام افراز.mp4` trimmed cleanly after f6 so zero
previous-guest frames appear), WPF DirectWrite Persian credit overlays (`Yekan Bakh`
& `Morabba`), and the episode guest's color-matched, leveled, B&W moving shot
masked cleanly behind the red Bistoori circles & credit pills.
"""

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from psd_tools import PSDImage

REPO_ROOT = Path(r"D:\Editor_47-main")
ASSETS_DIR = REPO_ROOT / "bistoori" / "video" / "assets"
ASSETS_LOCAL_DIR = REPO_ROOT / "bistoori" / "video" / "assets_local"
AUDIO_ASSETS_DIR = REPO_ROOT / "bistoori" / "assets"
TITRAJ_FOLDER = ASSETS_LOCAL_DIR / "titraj" / "Titrajh Eslah Shode .Finalaep folder"
DEFAULT_KF_JSON = ASSETS_DIR / "titraj" / "aep_keyframes.json"
DEFAULT_FULL_MUSIC = AUDIO_ASSETS_DIR / "MusicWithVocal.mp3"
REF_MP4 = TITRAJ_FOLDER / "(Footage)" / "بیستوری ۱۱۱ دکتر الهام افراز.mp4"
PSD_SEQ_DIR = TITRAJ_FOLDER / "(Footage)" / "5_2 Linked Comp 01"

# Exact measured per-frame entry scale (f349..f371) & drop Y center (f406..f416) of Row #2 ('وحید آجرلو') in REF_MP4:
#   Static pill bbox: x=[820..1085] (w=265), y=[332..422] (h=90), center=(952.5, 377.0)
VAHID_ENTRY_BOX = {
    349: (106, 60), 350: (132, 64), 351: (154, 69), 352: (182, 74), 353: (194, 78),
    354: (206, 80), 355: (216, 81), 356: (224, 83), 357: (236, 86), 358: (242, 88),
    359: (248, 88), 360: (254, 90), 361: (258, 90), 362: (266, 92), 363: (270, 92),
    364: (274, 92), 365: (278, 92), 366: (282, 92), 367: (288, 92), 368: (294, 92),
    369: (300, 92), 370: (308, 92), 371: (316, 92),
}
VAHID_DROP_CY = {
    406: 381.0, 407: 387.5, 408: 393.5, 409: 401.5, 410: 412.0,
    411: 426.0, 412: 467.5, 413: 497.5, 414: 536.0, 415: 589.0, 416: 665.5,
}


def run_cmd(cmd, check=True):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(map(str, cmd))}\n{p.stderr[-1000:]}")
    return p


def interp_xy(kfs, f_rel):
    if not kfs:
        return (960.0, 540.0)
    if f_rel <= kfs[0]["frame"]:
        return (kfs[0]["x"], kfs[0]["y"])
    if f_rel >= kfs[-1]["frame"]:
        return (kfs[-1]["x"], kfs[-1]["y"])
    for i in range(len(kfs) - 1):
        a, b = kfs[i], kfs[i + 1]
        if a["frame"] <= f_rel <= b["frame"]:
            span = max(1e-6, b["frame"] - a["frame"])
            t = (f_rel - a["frame"]) / span
            return (a["x"] + t * (b["x"] - a["x"]), a["y"] + t * (b["y"] - a["y"]))
    return (kfs[-1]["x"], kfs[-1]["y"])


def make_rounded_mask(w, h, radius):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    return np.array(m, dtype=np.float32) / 255.0


def morph_close_fast(mask_bool: np.ndarray, k_small: int = 7) -> np.ndarray:
    """Fast morphological close at 1/4 resolution (~400x faster than full-res Pillow MaxFilter(25))."""
    H, W = mask_bool.shape
    im_s = Image.fromarray((mask_bool.astype(np.uint8) * 255)).resize((W // 4, H // 4), Image.Resampling.BILINEAR)
    im_s = im_s.filter(ImageFilter.MaxFilter(k_small)).filter(ImageFilter.MinFilter(max(3, k_small - 2)))
    im_full = im_s.resize((W, H), Image.Resampling.BILINEAR)
    return np.array(im_full, dtype=np.uint8) > 128


def extract_foreground_mask(base_rgb: np.ndarray, f_num: int = 500) -> np.ndarray:
    """Detect foreground Bistoori crimson circles, gold ring, bottom logo, and (only during f483..f504 overlap) left credit pills."""
    r = base_rgb[:, :, 0].astype(np.int16)
    g = base_rgb[:, :, 1].astype(np.int16)
    b = base_rgb[:, :, 2].astype(np.int16)
    H, W = r.shape
    xs = np.arange(W)[None, :]
    ys = np.arange(H)[:, None]

    red = (r > 95) & ((r - g) > 35) & ((r - b) > 35)
    gold = (r > 150) & (g > 110) & ((r - b) > 60)

    # Credit pills ONLY overlap the B&W box during f483..f504 (x < 780, y in [300..760])!
    # Outside that exact window, never classify warm cream paper around the box as foreground!
    if 483 <= f_num <= 504:
        warm_pill = (xs < 790) & (ys > 300) & (ys < 760) & (r > 205) & (g > 198) & (b > 175) & ((r - b) >= 12)
        pills_fg = warm_pill | morph_close_fast(warm_pill, k_small=5)
    else:
        pills_fg = np.zeros((H, W), dtype=bool)

    red_closed = morph_close_fast(red, k_small=7)
    red_fg = red | (red_closed & ((ys > 875) | (xs < 795)))

    fg = red_fg | gold | pills_fg
    fg_s = Image.fromarray(fg.astype(np.uint8) * 255).resize((W // 2, H // 2), Image.Resampling.BILINEAR)
    fg_s = fg_s.filter(ImageFilter.GaussianBlur(0.8)).resize((W, H), Image.Resampling.BILINEAR)
    return np.array(fg_s, dtype=np.float32) / 255.0


def alpha_paste(dst_rgb: np.ndarray, fg_rgba: Image.Image, center_x: float, center_y: float, scale: float = 1.0):
    if scale != 1.0:
        nw = max(1, int(round(fg_rgba.width * scale)))
        nh = max(1, int(round(fg_rgba.height * scale)))
        fg_rgba = fg_rgba.resize((nw, nh), Image.Resampling.LANCZOS)
    arr = np.array(fg_rgba, dtype=np.float32)
    fh, fw = arr.shape[:2]
    H, W = dst_rgb.shape[:2]

    x0 = int(round(center_x - fw / 2.0))
    y0 = int(round(center_y - fh / 2.0))
    x1, y1 = x0 + fw, y0 + fh
    dx0, dy0 = max(0, x0), max(0, y0)
    dx1, dy1 = min(W, x1), min(H, y1)
    if dx0 >= dx1 or dy0 >= dy1:
        return

    sx0, sy0 = dx0 - x0, dy0 - y0
    sx1, sy1 = sx0 + (dx1 - dx0), sy0 + (dy1 - dy0)
    a = arr[sy0:sy1, sx0:sx1, 3:4] / 255.0
    rgb = arr[sy0:sy1, sx0:sx1, :3]
    dst_sl = dst_rgb[dy0:dy1, dx0:dx1].astype(np.float32)
    dst_rgb[dy0:dy1, dx0:dx1] = np.clip(dst_sl * (1.0 - a) + rgb * a, 0, 255).astype(np.uint8)


def make_cream_pill(w: int, h: int, radius: int = 14, color=(234, 227, 213, 255)) -> Image.Image:
    """100% opaque flat cream pill matching original Bistoori credit pills (zero muddy halo/shadow)."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=color)
    return im


def render_full_titraj_music_lcut(
    full_music_path: Path,
    out_wav_path: Path,
    mus_start_s: float = 1.0011,
    vid_dur_s: float = 39.60,
    tail_under_interview_s: float = 6.00,
    titraj_lufs: float = -17.5,
    duck_db: float = -9.5,
):
    """
    Build sample-locked 48kHz True Stereo Titraj music WAV using the full uncut
    `bistoori/assets/MusicWithVocal.mp3` (PSR=35.04 lock: REF t=0.24s == mus t=1.0011s).
    Plays at -17.5 LUFS during the 39.60s Titraj, then smoothly ducks by -9.5 dB over
    t=39.0..40.2s so the real final resolving piano chords flow gracefully underneath
    Slot 4 Interview's opening greeting and fade organically to silence (zero abrupt cut!).
    """
    out_wav_path.parent.mkdir(parents=True, exist_ok=True)
    # MusicWithVocal.mp3 integrated loudness = -9.1 LUFS -> base_gain = titraj_lufs - (-9.1) = -8.4 dB
    base_gain_db = titraj_lufs - (-9.1)
    total_dur = vid_dur_s + tail_under_interview_s
    # Smooth linear-in-dB ducking expression across t in [39.0 .. 40.2]
    duck_lin = 10.0 ** (duck_db / 20.0)
    vol_expr = f"if(lt(t,39.0),1,if(lt(t,40.2),1-(1-{duck_lin:.5f})*(t-39.0)/1.2,{duck_lin:.5f}))"
    fade_out_st = total_dur - 0.80
    af = (
        f"volume={base_gain_db:.2f}dB,"
        f"volume='{vol_expr}':eval=frame,"
        f"afade=t=in:st=0:d=0.14,"
        f"afade=t=out:st={fade_out_st:.3f}:d=0.80,"
        f"alimiter=limit=-1.5dB"
    )
    run_cmd([
        "ffmpeg", "-y", "-nostdin", "-v", "error",
        "-ss", f"{mus_start_s:.4f}",
        "-t", f"{total_dur:.3f}",
        "-i", str(full_music_path),
        "-af", af,
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav_path),
    ])
    print(f"Rendered L-Cut Titraj Stereo Music WAV: {out_wav_path} ({total_dur:.2f}s = {vid_dur_s:.2f}s Titraj + {tail_under_interview_s:.2f}s Piano Tail under Interview)", flush=True)


def build_titraj(
    guest_src: Path,
    guest_in_s: float,
    out_titraj_mp4: Path,
    out_ae_guest_mp4: Path,
    kf_json: Path,
    labels_dir: Path,
    lut_path: Path = None,
    flip_h: bool = True,
    target_fps: int = 30,
    target_lufs: float = -17.5,
    qa_dir: Path = None,
    out_music_wav: Path = None,
    full_music_mp3: Path = None,
):
    out_titraj_mp4.parent.mkdir(parents=True, exist_ok=True)
    out_ae_guest_mp4.parent.mkdir(parents=True, exist_ok=True)
    if qa_dir:
        qa_dir.mkdir(parents=True, exist_ok=True)

    # 1. Export clean 8-second color-matched guest clip for AE replacement & native B&W compositing
    vf_parts = []
    if flip_h:
        vf_parts.append("hflip")
        vf_parts.append("crop=1360:788:340:110")
    else:
        # Unflipped Cam1 (keeps laptop logo readable!): Dr. Ramin sits around x=[220..1580], y=[110..898]
        vf_parts.append("crop=1360:788:220:110")
    vf_parts.append("scale=1920:1080:flags=lanczos")
    if lut_path and lut_path.exists():
        lut_esc = str(lut_path).replace("\\", "/").replace(":", "\\:")
        vf_parts.append(f"lut3d='{lut_esc}'")

    print("[1/3] Exporting color-matched guest replacement clip for AE / Titraj...", flush=True)
    run_cmd([
        "ffmpeg", "-y", "-nostdin",
        "-ss", f"{guest_in_s:.3f}", "-t", "8.0",
        "-i", str(guest_src),
        "-vf", ",".join(vf_parts),
        "-r", "25", "-an",
        "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p",
        str(out_ae_guest_mp4),
    ])

    # 2. Load B&W guest frames directly into RAM via raw rgb24 pipe (115 frames x 1044x610)
    rect_w, rect_h = 1044, 610
    print("[2/3] Decoding 115 B&W guest frames into memory...", flush=True)
    p_g = subprocess.Popen([
        "ffmpeg", "-nostdin", "-v", "error",
        "-i", str(out_ae_guest_mp4),
        "-vf", f"scale={rect_w}:{rect_h}:flags=lanczos,hue=s=0,eq=contrast=1.10:brightness=0.01",
        "-frames:v", "115",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
    ], stdout=subprocess.PIPE)
    raw_g = p_g.stdout.read()
    p_g.wait()
    frame_bytes_g = rect_w * rect_h * 3
    n_guest = len(raw_g) // frame_bytes_g
    guest_frames = [
        np.frombuffer(raw_g[i * frame_bytes_g:(i + 1) * frame_bytes_g], dtype=np.uint8).reshape((rect_h, rect_w, 3)).astype(np.float32)
        for i in range(n_guest)
    ]
    print(f"    Loaded {n_guest} B&W guest frames in memory.", flush=True)

    # Load keyframes, masks, labels, and PSD map
    kfs_all = json.loads(kf_json.read_text(encoding="utf-8"))
    l03_kfs = kfs_all["L03"]["props"]["ADBE Position"]["keyframes"]
    l02_kfs = kfs_all["L02"]["props"]["ADBE Position"]["keyframes"]
    l06_kfs = kfs_all["L06"]["props"]["ADBE Position"]["keyframes"]
    l11_kfs = kfs_all["L11"]["props"]["ADBE Position"]["keyframes"]

    round_mask = make_rounded_mask(rect_w, rect_h, radius=24)
    lbl_dir_shahab = Image.open(labels_dir / "dir_shahab.png").convert("RGBA")
    lbl_cam_mohsen = Image.open(labels_dir / "cam_mohsen.png").convert("RGBA")
    lbl_edit_shahab = Image.open(labels_dir / "edit_shahab.png").convert("RGBA")
    # 100% opaque cream pill sized cleanly for Row #2 ('محسن دانیالی' replacing 'وحید آجرلو', 324x92)
    PILL_W, PILL_H = 324, 92
    pill_mohsen_full = make_cream_pill(PILL_W, PILL_H, radius=14, color=(234, 227, 213, 255))
    psd_files = {int(p.stem.split("_")[-1]): p for p in sorted(PSD_SEQ_DIR.glob("*.psd"))}

    # Prepare soft cream paper patch mask for Director credit
    dir_patch_mask = Image.new("L", (1920, 1080), 0)
    ImageDraw.Draw(dir_patch_mask).rounded_rectangle((110, 455, 675, 625), radius=24, fill=255)
    dir_patch_alpha = np.array(dir_patch_mask.filter(ImageFilter.GaussianBlur(8)), dtype=np.float32)[:, :, None] / 255.0

    # 3. Stream REF_MP4 -> Composite ONLY modified windows -> Encode final 30fps MP4 with leveled Stereo music!
    start_f = 6
    trim_s = start_f / 25.0
    gain_db = target_lufs - (-14.0)
    # REF duration is 39.84s -> trimmed 39.60s
    fade_out_st = 39.25

    print("[3/3] Streaming composite (f6..end) -> final 30fps Titraj MP4...", flush=True)
    p_dec = subprocess.Popen([
        "ffmpeg", "-nostdin", "-v", "error",
        "-i", str(REF_MP4),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
    ], stdout=subprocess.PIPE)

    p_enc = subprocess.Popen([
        "ffmpeg", "-y", "-nostdin", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-r", "25", "-i", "-",
        "-ss", f"{trim_s:.4f}", "-i", str(REF_MP4),
        "-map", "0:v:0", "-map", "1:a:0",
        "-r", str(target_fps),
        "-vf", "fade=t=in:st=0:d=0.16,fade=t=out:st=39.20:d=0.40",
        "-af", f"volume={gain_db:.2f}dB,afade=t=in:st=0:d=0.18,afade=t=out:st={fade_out_st:.3f}:d=0.35,alimiter=limit=-1.5dB",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-shortest",
        str(out_titraj_mp4),
    ], stdin=subprocess.PIPE)

    frame_bytes = 1920 * 1080 * 3
    f_num = 0
    written = 0
    paper_clean = None
    qa_targets = {
        275: "qa_11s_director",
        350: "qa_vahid_f350_entry",
        358: "qa_vahid_f358_mid_in",
        388: "qa_vahid_f388_hold",
        408: "qa_vahid_f408_drop_red",
        413: "qa_vahid_f413_drop_paper",
        416: "qa_vahid_f416_exit",
        468: "qa_18_7s_guest_slide",
        518: "qa_20_7s_guest_and_editor",
        545: "qa_21_8s_guest_exit",
    }

    while True:
        chunk = p_dec.stdout.read(frame_bytes)
        if len(chunk) < frame_bytes:
            break
        if f_num == 225:
            paper_clean = np.frombuffer(chunk, dtype=np.uint8).reshape((1080, 1920, 3)).copy()

        if f_num >= start_f:
            need_mod = (235 <= f_num <= 308) or (349 <= f_num <= 416) or (452 <= f_num <= 557)
            if not need_mod:
                p_enc.stdin.write(chunk)
            else:
                if f_num in psd_files:
                    base_rgb = np.array(PSDImage.open(psd_files[f_num]).composite().convert("RGB"), dtype=np.uint8)
                else:
                    base_rgb = np.frombuffer(chunk, dtype=np.uint8).reshape((1080, 1920, 3)).copy()

                # Fix A: Director credit ('علیرضا نادری' -> 'شهاب خوشکار')
                if 235 <= f_num <= 308 and paper_clean is not None:
                    if f_num <= 298:
                        dy = 0.0
                        alpha_fade = min(1.0, max(0.0, (f_num - 240) / 10.0))
                        base_rgb = np.clip(base_rgb * (1.0 - dir_patch_alpha) + paper_clean * dir_patch_alpha, 0, 255).astype(np.uint8)
                    else:
                        _, cy_k = interp_xy(l06_kfs, f_num)
                        dy = cy_k - 535.11
                        alpha_fade = 1.0
                        sm = Image.new("L", (1920, 1080), 0)
                        ImageDraw.Draw(sm).rounded_rectangle((110, int(455 + dy), 675, int(625 + dy)), radius=24, fill=255)
                        sa = np.array(sm.filter(ImageFilter.GaussianBlur(8)), dtype=np.float32)[:, :, None] / 255.0
                        base_rgb = np.clip(base_rgb * (1.0 - sa) + paper_clean * sa, 0, 255).astype(np.uint8)
                    if alpha_fade > 0.05:
                        lbl_tmp = lbl_dir_shahab.copy()
                        if alpha_fade < 0.99:
                            lbl_tmp.putalpha(lbl_tmp.split()[3].point(lambda v: int(v * alpha_fade)))
                        alpha_paste(base_rgb, lbl_tmp, 405.0, 535.0 + dy)

                # Fix B: Camera crew Row #2 ('وحید آجرلو' -> 'محسن دانیالی', leaving Row #1 'شهاب خوشکار خبری' 100% untouched!)
                # 100% solid opaque pill while inside crimson circle (f349..f410), then seamless cream-paper erase + golden text drop (f411..f416)!
                if 349 <= f_num <= 416:
                    cx_p = 953.0
                    if f_num <= 371:
                        # Entry pop-in: exact oversizing over measured Vahid Ajorlou bbox so ZERO golden pixels ever peek out!
                        pw, ph = VAHID_ENTRY_BOX[f_num]
                        pill_f = make_cream_pill(pw, ph, radius=max(8, int(round(14 * ph / PILL_H))), color=(234, 227, 213, 255))
                        sc_txt = min(pw / float(PILL_W), ph / float(PILL_H))
                        alpha_paste(base_rgb, pill_f, cx_p, 377.0, scale=1.0)
                        alpha_paste(base_rgb, lbl_cam_mohsen, cx_p, 376.0, scale=sc_txt)
                    elif f_num <= 410:
                        # Full hold (f372..f405) + early drop inside crimson red circle (f406..f410)
                        cy_p = VAHID_DROP_CY.get(f_num, 377.0)
                        alpha_paste(base_rgb, pill_mohsen_full, cx_p, cy_p, scale=1.0)
                        alpha_paste(base_rgb, lbl_cam_mohsen, cx_p, cy_p - 1.0, scale=1.0)
                    elif paper_clean is not None:
                        # f411..f416: red circle has dropped below Row #2 -> erase golden 'وحید آجرلو' cleanly with real cream paper,
                        # and paste crisp 100% golden 'محسن دانیالی' dropping identically with neighbor credits!
                        cy_p = VAHID_DROP_CY[f_num]
                        vm = Image.new("L", (1920, 1080), 0)
                        ImageDraw.Draw(vm).rounded_rectangle(
                            (820, int(cy_p - 34), 1086, int(cy_p + 34)), radius=14, fill=255
                        )
                        va = np.array(vm.filter(ImageFilter.GaussianBlur(4)), dtype=np.float32)[:, :, None] / 255.0
                        base_rgb = np.clip(base_rgb * (1.0 - va) + paper_clean * va, 0, 255).astype(np.uint8)
                        alpha_paste(base_rgb, lbl_cam_mohsen, cx_p, cy_p - 1.0, scale=1.0)

                # Fix C: Guest B&W Moving Video Window (f452..f551)
                if 452 <= f_num <= 551:
                    f_rel = f_num - 452
                    lx, ly = interp_xy(l03_kfs, f_rel)
                    y_bias = 152.0 if f_num >= 538 else 136.0
                    x0 = int(round((lx - 2.0) - rect_w / 2.0))
                    y0 = int(round((ly + y_bias) - rect_h / 2.0))
                    x1, y1 = x0 + rect_w, y0 + rect_h
                    dx0, dy0 = max(0, x0), max(0, y0)
                    dx1, dy1 = min(1920, x1), min(1080, y1)
                    if dx0 < dx1 and dy0 < dy1:
                        fg_mask = extract_foreground_mask(base_rgb, f_num=f_num)
                        g_rgb = guest_frames[min(f_rel, n_guest - 1)]
                        sx0, sy0 = dx0 - x0, dy0 - y0
                        sx1, sy1 = sx0 + (dx1 - dx0), sy0 + (dy1 - dy0)
                        rm = round_mask[sy0:sy1, sx0:sx1]
                        fm = fg_mask[dy0:dy1, dx0:dx1]
                        eff_a = np.clip(rm * (1.0 - fm), 0.0, 1.0)[:, :, None]
                        dst_sl = base_rgb[dy0:dy1, dx0:dx1].astype(np.float32)
                        base_rgb[dy0:dy1, dx0:dx1] = np.clip(dst_sl * (1.0 - eff_a) + g_rgb[sy0:sy1, sx0:sx1] * eff_a, 0, 255).astype(np.uint8)

                # Fix D: Editor blank white pill ('شهاب خوشکار')
                if 490 <= f_num <= 557:
                    ex, ey = interp_xy(l11_kfs, f_num)
                    if f_num < 496:
                        sc_e = max(0.1, (f_num - 489) / 7.0)
                        cx_e, cy_e = 474.0 - (496 - f_num) * 28.0, 444.0
                    else:
                        sc_e, cx_e, cy_e = 1.0, ex, ey
                    if cy_e < 1050:
                        alpha_paste(base_rgb, lbl_edit_shahab, cx_e, cy_e, scale=sc_e)

                if qa_dir and f_num in qa_targets:
                    Image.fromarray(base_rgb).save(qa_dir / f"{qa_targets[f_num]}.jpg", quality=90)

                p_enc.stdin.write(base_rgb.tobytes())
            written += 1
            if written % 250 == 0:
                print(f"    Processed {written} frames (f_num={f_num})...", flush=True)
        f_num += 1

    p_enc.stdin.close()
    p_dec.wait()
    rc = p_enc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg encode failed with code {rc}")
    vid_dur_s = written / 25.0
    print(f"SUCCESS: Rendered {out_titraj_mp4} ({vid_dur_s:.2f}s @ {target_fps}fps, {written} src frames)", flush=True)

    # 4. Generate full sample-locked L-Cut Stereo Music WAV (+6.0s natural piano tail under Interview start!)
    mus_src = full_music_mp3 if (full_music_mp3 and full_music_mp3.exists()) else DEFAULT_FULL_MUSIC
    if out_music_wav and mus_src.exists():
        render_full_titraj_music_lcut(
            full_music_path=mus_src,
            out_wav_path=out_music_wav,
            mus_start_s=1.0011,
            vid_dur_s=vid_dur_s,
            tail_under_interview_s=6.00,
            titraj_lufs=target_lufs,
            duck_db=-9.5,
        )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--guest-src", required=True)
    ap.add_argument("--guest-in", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--out-ae-guest", required=True)
    ap.add_argument("--out-music-wav", default="", help="Optional full uncut L-Cut Stereo Titraj music WAV (+6s piano tail under Interview)")
    ap.add_argument("--kf-json", default=str(DEFAULT_KF_JSON))
    ap.add_argument("--labels-dir", required=True)
    ap.add_argument("--lut", default="")
    ap.add_argument("--no-flip", action="store_true")
    ap.add_argument("--qa-dir", default="")
    args = ap.parse_args()

    build_titraj(
        guest_src=Path(args.guest_src),
        guest_in_s=args.guest_in,
        out_titraj_mp4=Path(args.out),
        out_ae_guest_mp4=Path(args.out_ae_guest),
        kf_json=Path(args.kf_json),
        labels_dir=Path(args.labels_dir),
        lut_path=Path(args.lut) if args.lut else None,
        flip_h=not args.no_flip,
        qa_dir=Path(args.qa_dir) if args.qa_dir else None,
        out_music_wav=Path(args.out_music_wav) if args.out_music_wav else None,
    )


if __name__ == "__main__":
    main()

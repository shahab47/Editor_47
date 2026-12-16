"""Smart PSD layer & FFT spectrum extractor for Editor_47/sepanj/video.

Integrates env_config.py (portable paths) and raw_guard.py (4-gate raw file protection).
Stores all working artifacts strictly inside `<episode_dir>/scratch/`, and populates
the unified Remotion template in `sepanj/video/studio/`.
"""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from numpy.lib.stride_tricks import as_strided
from PIL import Image, ImageDraw
from psd_tools import PSDImage

sys.stdout.reconfigure(encoding="utf-8")

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
import env_config  # noqa: E402
import raw_guard  # noqa: E402

VIDEO_ROOT = SCRIPTS_DIR.parent
ASSETS_DIR = VIDEO_ROOT / "assets"
STUDIO_DIR = VIDEO_ROOT / "studio"
PUBLIC_DIR = STUDIO_DIR / "public"
RUNTIME_DIR = STUDIO_DIR / "src" / "runtime"
DEFAULT_STROKE = ASSETS_DIR / "dashed_stroke_only.png"

AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")


def find_episode_inputs(
    episode_dir: Path, psd_arg: Optional[str], audio_arg: Optional[str]
) -> Tuple[Path, Path]:
    if psd_arg:
        psd_path = Path(psd_arg).resolve()
        if not psd_path.exists():
            raise FileNotFoundError(f"PSD file not found: {psd_path}")
    else:
        psds = sorted(episode_dir.glob("*.psd"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not psds:
            raise FileNotFoundError(f"No .psd file found in {episode_dir}")
        psd_path = psds[0]

    if audio_arg:
        audio_path = Path(audio_arg).resolve()
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
    else:
        audios = sorted(
            [p for p in episode_dir.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not audios:
            raise FileNotFoundError(f"No audio file ({', '.join(AUDIO_EXTS)}) found in {episode_dir}")
        audio_path = audios[0]

    return psd_path, audio_path


def clamp_box(bbox: Tuple[int, int, int, int], width: int, height: int) -> Tuple[int, int, int, int]:
    x1, y1, x2, y2 = bbox
    return (max(0, x1), max(0, y1), min(width, x2), min(height, y2))


def union_boxes(boxes: List[Tuple[int, int, int, int]]) -> Tuple[int, int, int, int]:
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def bbox_center(bbox: Tuple[int, int, int, int]) -> Tuple[float, float]:
    return ((bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0)


def bbox_size(bbox: Tuple[int, int, int, int]) -> Tuple[int, int]:
    return (bbox[2] - bbox[0], bbox[3] - bbox[1])


def generate_dashed_stroke_fallback(
    ell_bbox: Tuple[int, int, int, int],
    color_rgb: Tuple[int, int, int],
    line_width: float,
    dash_set: List[float],
    out_path: Path,
) -> None:
    """Render an antialiased inner-aligned dashed circle if PSD ellipse differs from canonical template."""
    w, h = bbox_size(ell_bbox)
    scale = 2
    img = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    lw = max(2, int(round(line_width * scale)))
    inset = lw / 2.0
    radius = (min(w, h) * scale) / 2.0 - inset
    cx = (w * scale) / 2.0
    cy = (h * scale) / 2.0

    dash_len_ratio = dash_set[0] if len(dash_set) >= 1 else 4.0
    gap_len_ratio = dash_set[1] if len(dash_set) >= 2 else 1.0
    dash_px = max(10.0, dash_len_ratio * lw)
    gap_px = max(4.0, gap_len_ratio * lw)
    circumference = 2.0 * math.pi * radius
    num_dashes = max(12, int(round(circumference / (dash_px + gap_px))))
    step_deg = 360.0 / num_dashes
    dash_deg = step_deg * (dash_len_ratio / (dash_len_ratio + gap_len_ratio))

    arc_box = [cx - radius, cy - radius, cx + radius, cy + radius]
    rgba = (*color_rgb, 255)
    for k in range(num_dashes):
        start_angle = k * step_deg - 90.0
        draw.arc(arc_box, start=start_angle, end=start_angle + dash_deg, fill=rgba, width=lw)

    img.resize((w, h), Image.Resampling.LANCZOS).save(out_path)


def classify_psd_layers(psd: PSDImage) -> Dict[str, object]:
    """Identify semantic overlay groups by geometry, layer kind, and spatial zone."""
    w, h = psd.size
    visible_indices = [i for i, layer in enumerate(psd) if layer.is_visible()]

    ellipse_idx = None
    for i in visible_indices:
        layer = psd[i]
        lw, lh = bbox_size(layer.bbox)
        cx, cy = bbox_center(layer.bbox)
        if (
            layer.kind == "shape"
            and lw >= w * 0.5
            and lh >= h * 0.8
            and abs(cx - w / 2) < w * 0.15
            and abs(cy - h / 2) < h * 0.25
        ):
            ellipse_idx = i
            break

    red_logo_idx = None
    best_score = -1.0
    for i in visible_indices:
        layer = psd[i]
        lw, lh = bbox_size(layer.bbox)
        if (
            layer.kind == "pixel"
            and layer.bbox[0] >= w * 0.72
            and layer.bbox[1] <= h * 0.18
            and lw >= w * 0.08
            and lh > 0
            and 0.75 <= (lw / lh) <= 1.33
        ):
            score = layer.bbox[2] - layer.bbox[1]
            if score > best_score:
                best_score = score
                red_logo_idx = i

    if red_logo_idx is None:
        raise RuntimeError("Could not detect top-right circular red logo layer in PSD.")

    top_left_shape_idx = None
    for i in visible_indices:
        layer = psd[i]
        lw, lh = bbox_size(layer.bbox)
        if layer.kind == "shape" and layer.bbox[0] <= w * 0.08 and layer.bbox[1] <= h * 0.3 and lw >= w * 0.15 and lh < h * 0.2:
            top_left_shape_idx = i
            break

    if top_left_shape_idx is None:
        raise RuntimeError("Could not detect top-left badge shape (Rectangle 1) in PSD.")

    tl_bbox = psd[top_left_shape_idx].bbox
    top_left_text_indices = []
    for i in visible_indices:
        layer = psd[i]
        _, cy = bbox_center(layer.bbox)
        if layer.kind == "type" and layer.bbox[0] < w * 0.5 and (tl_bbox[1] - 40) <= cy <= (tl_bbox[3] + 40):
            top_left_text_indices.append(i)

    wide_bottom_shapes = []
    for i in visible_indices:
        layer = psd[i]
        lw, lh = bbox_size(layer.bbox)
        if layer.kind == "shape" and lw >= w * 0.3 and lh < h * 0.25 and layer.bbox[1] >= h * 0.5 and layer.bbox[2] >= w * 0.85:
            wide_bottom_shapes.append(i)

    wide_bottom_shapes.sort(key=lambda idx: psd[idx].bbox[1])
    if len(wide_bottom_shapes) < 2:
        raise RuntimeError(f"Expected 2 bottom-right banners in PSD, found {len(wide_bottom_shapes)}.")

    upper_shape_idx = wide_bottom_shapes[0]
    lower_shape_idx = wide_bottom_shapes[1]
    upper_cy = bbox_center(psd[upper_shape_idx].bbox)[1]
    lower_cy = bbox_center(psd[lower_shape_idx].bbox)[1]

    upper_text_indices = []
    lower_text_indices = []
    for i in visible_indices:
        layer = psd[i]
        if layer.kind != "type":
            continue
        cx, cy = bbox_center(layer.bbox)
        if cx < w * 0.35 or cy < h * 0.5 or layer.bbox[1] >= h * 0.88:
            continue
        if abs(cy - upper_cy) <= abs(cy - lower_cy):
            upper_text_indices.append(i)
        else:
            lower_text_indices.append(i)

    assigned = {
        red_logo_idx,
        top_left_shape_idx,
        *top_left_text_indices,
        upper_shape_idx,
        *upper_text_indices,
        lower_shape_idx,
        *lower_text_indices,
    }
    if ellipse_idx is not None:
        assigned.add(ellipse_idx)

    sepanj_badge_indices = []
    for i in visible_indices:
        if i in assigned:
            continue
        layer = psd[i]
        if layer.name.lower().startswith("background") or "bistoori" in layer.name.lower():
            continue
        if layer.kind in ("pixel", "type") and layer.bbox[0] >= w * 0.78 and layer.bbox[1] >= h * 0.85:
            sepanj_badge_indices.append(i)
            assigned.add(i)

    if not sepanj_badge_indices:
        raise RuntimeError("Could not detect bottom-right Sepanj badge layers in PSD.")

    overlay_all = {
        red_logo_idx,
        top_left_shape_idx,
        *top_left_text_indices,
        upper_shape_idx,
        *upper_text_indices,
        lower_shape_idx,
        *lower_text_indices,
        *sepanj_badge_indices,
    }
    bg_indices = [i for i in visible_indices if i not in overlay_all]

    return {
        "ellipse_idx": ellipse_idx,
        "red_logo_idx": red_logo_idx,
        "top_left_indices": [top_left_shape_idx, *top_left_text_indices],
        "upper_banner_indices": [upper_shape_idx, *upper_text_indices],
        "lower_banner_indices": [lower_shape_idx, *lower_text_indices],
        "sepanj_badge_indices": sepanj_badge_indices,
        "bg_indices": bg_indices,
    }


def extract_psd_assets(psd_path: Path, out_dir: Path) -> Dict[str, object]:
    out_dir.mkdir(parents=True, exist_ok=True)
    psd = PSDImage.open(psd_path)
    w, h = psd.size
    scale = 1920.0 / w
    ps_saved = psd.topil().convert("RGBA")

    groups = classify_psd_layers(psd)
    print(f"PSD detected ({w}x{h}), layer groups: {groups}", flush=True)

    def composite_only(indices: List[int]) -> Image.Image:
        idx_set = set(indices)
        for i in range(len(psd)):
            psd[i].visible = i in idx_set
        return psd.composite()

    bg_clean = composite_only(groups["bg_indices"])
    bg_clean.save(out_dir / "bg_clean.png")

    red_idx = groups["red_logo_idx"]
    red_bbox = clamp_box(psd[red_idx].bbox, w, h)
    for i in range(len(psd)):
        psd[i].visible = i == red_idx
    red_logo = psd[red_idx].topil().convert("RGBA")
    red_logo.save(out_dir / "red_circle_logo.png")

    tl_indices = groups["top_left_indices"]
    tl_bbox = clamp_box(psd[tl_indices[0]].bbox, w, h)
    tl_img = composite_only(tl_indices).crop(tl_bbox)
    tl_img.save(out_dir / "top_left_badge.png")

    up_indices = groups["upper_banner_indices"]
    up_bbox = clamp_box(union_boxes([psd[i].bbox for i in up_indices]), w, h)
    up_img = composite_only(up_indices).crop(up_bbox)
    up_img.save(out_dir / "cyan_banner.png")

    lo_indices = groups["lower_banner_indices"]
    lo_bbox = clamp_box(union_boxes([psd[i].bbox for i in lo_indices]), w, h)
    lo_img = composite_only(lo_indices).crop(lo_bbox)
    lo_img.save(out_dir / "blue_banner.png")

    sp_indices = groups["sepanj_badge_indices"]
    raw_sp_bbox = union_boxes([psd[i].bbox for i in sp_indices])
    sp_bbox = clamp_box(
        (raw_sp_bbox[0] - 6, raw_sp_bbox[1] - 4, raw_sp_bbox[2] + 8, raw_sp_bbox[3] + 6),
        w,
        h,
    )
    sp_img = composite_only(sp_indices).crop(sp_bbox)
    sp_img.save(out_dir / "sepanj_badge.png")

    ell_idx = groups["ellipse_idx"]
    dashed_out = out_dir / "dashed_stroke_only.png"
    if ell_idx is not None:
        ell_layer = psd[ell_idx]
        ell_bbox = ell_layer.bbox
        stroke = getattr(ell_layer, "stroke", None)
        is_standard = (
            (w, h) == (2560, 1440)
            and ell_bbox == (281, -279, 2279, 1719)
            and stroke is not None
            and abs(float(getattr(stroke, "line_width", 25.0)) - 25.0) < 0.5
            and list(getattr(stroke, "line_dash_set", [4.0, 1.0])) == [4.0, 1.0]
        )
        if is_standard and DEFAULT_STROKE.exists():
            shutil.copy2(DEFAULT_STROKE, dashed_out)
        else:
            clr = getattr(stroke, "content", {}).get(b"Clr ", {}) if stroke else {}
            rgb = (
                int(round(clr.get(b"Rd  ", 209))),
                int(round(clr.get(b"Grn ", 227))),
                int(round(clr.get(b"Bl  ", 155))),
            )
            generate_dashed_stroke_fallback(
                ell_bbox,
                rgb,
                float(getattr(stroke, "line_width", 25.0)) if stroke else 25.0,
                list(getattr(stroke, "line_dash_set", [4.0, 1.0])) if stroke else [4.0, 1.0],
                dashed_out,
            )
    else:
        ell_bbox = (281, -279, 2279, 1719)
        shutil.copy2(DEFAULT_STROKE, dashed_out)

    test_comp = bg_clean.copy().convert("RGBA")
    dashed_img = Image.open(dashed_out).convert("RGBA")
    test_comp.paste(dashed_img, (ell_bbox[0], ell_bbox[1]), dashed_img)
    test_comp.paste(red_logo, (red_bbox[0], red_bbox[1]), red_logo)
    test_comp.paste(tl_img, (tl_bbox[0], tl_bbox[1]), tl_img)
    test_comp.paste(up_img, (up_bbox[0], up_bbox[1]), up_img)
    test_comp.paste(lo_img, (lo_bbox[0], lo_bbox[1]), lo_img)
    test_comp.paste(sp_img, (sp_bbox[0], sp_bbox[1]), sp_img)

    diff = np.abs(
        np.array(test_comp.convert("RGB"), dtype=np.float32)
        - np.array(ps_saved.convert("RGB"), dtype=np.float32)
    ).mean()
    print(f"Mean RGB reconstruction diff vs Photoshop composite: {diff:.4f}", flush=True)

    ell_w, _ = bbox_size(ell_bbox)
    circle_size = ell_w * scale
    circle_cx, circle_cy = bbox_center(ell_bbox)

    def to_box(bbox: Tuple[int, int, int, int], min_top: Optional[float] = None) -> Dict[str, float]:
        bw, bh = bbox_size(bbox)
        top_val = bbox[1] * scale
        if min_top is not None:
            top_val = max(min_top, top_val)
        return {
            "left": round(bbox[0] * scale, 2),
            "top": round(top_val, 2),
            "width": round(bw * scale, 2),
            "height": round(bh * scale, 2),
        }

    label_layers = [psd[i].name for i in tl_indices if psd[i].kind == "type"]
    episode_label = label_layers[0] if label_layers else psd_path.stem

    return {
        "diff": float(diff),
        "episodeLabel": episode_label,
        "circle": {
            "left": round(circle_cx * scale - circle_size / 2.0, 2),
            "top": round(circle_cy * scale - circle_size / 2.0, 2),
            "size": round(circle_size, 2),
        },
        "redLogo": to_box(red_bbox),
        "topLeftBadge": to_box(tl_bbox, min_top=104.0),
        "upperBanner": to_box(up_bbox),
        "lowerBanner": to_box(lo_bbox),
        "sepanjBadge": to_box(sp_bbox),
    }


def extract_fft_visualizer(audio_path: Path, out_json: Path, fps: int = 30) -> int:
    start = time.time()
    sr = 22050
    hop_length = int(sr / fps)
    n_fft = 2048

    print(f"Extracting 20-band FFT spectrum from {audio_path.name}...", flush=True)
    cmd = [env_config.FFMPEG, "-v", "error", "-i", str(audio_path), "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    raw_audio, err = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg audio decode failed: {err.decode(errors='ignore')}")

    samples = np.frombuffer(raw_audio, dtype=np.int16).astype(np.float32) / 32768.0
    total_samples = len(samples)
    total_frames = int(math.ceil(total_samples / hop_length))
    print(f"Audio duration: {total_samples / sr:.2f}s ({total_frames} frames @ {fps}fps)", flush=True)

    pad_len = total_frames * hop_length - total_samples
    if pad_len > 0:
        samples = np.pad(samples, (0, pad_len))

    half_n = n_fft // 2
    padded_for_win = np.pad(samples, (half_n, half_n))
    frames_matrix = as_strided(
        padded_for_win,
        shape=(total_frames, n_fft),
        strides=(samples.strides[0] * hop_length, samples.strides[0]),
    )

    window = np.hanning(n_fft).astype(np.float32)
    fft_res = np.abs(np.fft.rfft(frames_matrix * window, axis=1))
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)

    band_edges = np.geomspace(80.0, 4500.0, 21)
    bands = np.zeros((total_frames, 20), dtype=np.float32)
    for i in range(20):
        mask = (freqs >= band_edges[i]) & (freqs < band_edges[i + 1])
        if np.any(mask):
            bands[:, i] = np.mean(fft_res[:, mask], axis=1)

    bands = bands * np.geomspace(1.0, 4.0, 20)
    bands = np.log1p(bands * 15.0)
    p99 = np.percentile(bands, 99.2, axis=0, keepdims=True)
    p5 = np.percentile(bands, 5.0, axis=0, keepdims=True)
    bands = np.clip((bands - p5) / (p99 - p5 + 1e-6), 0.0, 1.0)

    smoothed = np.zeros_like(bands)
    smoothed[0] = bands[0]
    alpha = 0.45
    for t in range(1, total_frames):
        smoothed[t] = alpha * bands[t] + (1.0 - alpha) * smoothed[t - 1]

    vis_uint8 = (smoothed * 255.0).astype(np.uint8)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(vis_uint8.tolist(), f, separators=(",", ":"))

    sz_mb = out_json.stat().st_size / (1024 * 1024)
    print(f"Saved visualizer data ({sz_mb:.2f} MB, {total_frames} frames) in {time.time() - start:.1f}s", flush=True)
    return total_frames


def detect_episode_number(episode_dir: Path, psd_path: Path) -> Optional[str]:
    match = re.search(r"سپنج\s*(\d+)", psd_path.stem)
    if match:
        return match.group(1)
    m_dir = re.search(r"(\d+)$", episode_dir.name)
    if m_dir:
        return m_dir.group(1)
    return None


# ---------------------------------------------------------------------------
# Durable project state (`sepanj/video/docs/state/<episode>/state.json`)
# ---------------------------------------------------------------------------

def _load_project_state_module():
    """Walk up to 6 parents looking for shared/scripts/project_state.py; import lazily."""
    cur = SCRIPTS_DIR
    for _ in range(6):
        cand = cur / "shared" / "scripts" / "project_state.py"
        if cand.exists():
            if str(cand.parent) not in sys.path:
                sys.path.insert(0, str(cand.parent))
            try:
                import project_state as ps
                return ps
            except Exception as exc:  # pragma: no cover - defensive only
                print(f"[state] cannot import project_state.py: {exc}")
                return None
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def write_prepare_state(episode_dir, psd_path, audio_path, vis_json, total_frames):
    """Record inputs + prepared artifacts so a later render can trust (or invalidate) them."""
    ps = _load_project_state_module()
    if ps is None:
        print("[state] shared/scripts/project_state.py not found; skipping durable state")
        return None
    try:
        episode = Path(episode_dir).name
        state_path = ps.state_path(str(VIDEO_ROOT), episode)
        state = ps.load_state(state_path) or ps.new_state("sepanj-video", episode)
        st = vis_json.stat()
        sha = ps.file_sha256(str(vis_json))
        state["project"] = {
            "path": str(vis_json),
            "sha256": sha,
            "size": st.st_size,
            "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
        }
        structure = state.setdefault("structure", {})
        config_path = RUNTIME_DIR / "sepanj_config.json"
        structure["inputs"] = [
            {"role": "psd", "path": str(psd_path), "sha256": ps.file_sha256(str(psd_path))},
            {"role": "audio", "path": str(audio_path), "sha256": ps.file_sha256(str(audio_path))},
        ]
        if config_path.exists():
            structure["inputs"].append(
                {"role": "config", "path": str(config_path), "sha256": ps.file_sha256(str(config_path))}
            )
        structure["visualizer_frames"] = total_frames
        ps.record_ai_change(
            state,
            stage="prepare",
            tool="prepare_sepanj.py",
            summary=f"{total_frames} frames / {Path(psd_path).name}",
            sha256=sha,
        )
        ps.save_state(state_path, state)
        md = ps.write_markdown(state_path, state)
        print(f"[state] {state_path}")
        print(f"[state] {md}")
        return state_path
    except Exception as exc:  # pragma: no cover - durable state must never break a run
        print(f"[state] WARNING: durable state update failed: {exc}")
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare Sepanj Video episode (Editor_47/sepanj/video).")
    parser.add_argument("--dir", required=True, help="Episode directory containing .psd and audio file.")
    parser.add_argument("--psd", default=None, help="Optional explicit path to PSD file.")
    parser.add_argument("--audio", default=None, help="Optional explicit path to audio file.")
    parser.add_argument("--skip-fft", action="store_true", help="Reuse existing scratch/visualizer_data.json if present.")
    parser.add_argument("--refresh-raw", action="store_true", help="Allow updated raw PSD/audio manifest refresh.")
    parser.add_argument("--dry-run-psd", action="store_true", help="Extract PSD layers to scratch/ without staging studio.")
    args = parser.parse_args()

    episode_dir = Path(args.dir).resolve()
    scratch_dir = episode_dir / "scratch"
    scratch_dir.mkdir(parents=True, exist_ok=True)

    psd_path, audio_path = find_episode_inputs(episode_dir, args.psd, args.audio)
    print(f"Selected PSD:   {psd_path}", flush=True)
    print(f"Selected Audio: {audio_path}", flush=True)

    # Gate 1: Protect raw inputs
    lock_res = raw_guard.lock_and_record(
        str(episode_dir),
        str(scratch_dir),
        extra_files=[str(psd_path), str(audio_path)],
        lock_psd=False,
        refresh_raw=args.refresh_raw,
    )
    print(f"RAW_GUARD LOCK: protected={lock_res['total_protected']} (new={lock_res['newly_locked']})", flush=True)

    extracted_dir = scratch_dir / "extracted_assets"
    layout = extract_psd_assets(psd_path, extracted_dir)
    if args.dry_run_psd:
        print("Dry-run PSD check completed successfully.")
        return 0

    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)

    vis_scratch_json = scratch_dir / "visualizer_data.json"
    vis_runtime_json = RUNTIME_DIR / "visualizer_data.json"
    if args.skip_fft and vis_scratch_json.exists():
        print(f"Reusing existing visualizer JSON: {vis_scratch_json}", flush=True)
        with open(vis_scratch_json, "r", encoding="utf-8") as f:
            total_frames = len(json.load(f))
        shutil.copy2(vis_scratch_json, vis_runtime_json)
    else:
        total_frames = extract_fft_visualizer(audio_path, vis_scratch_json, fps=30)
        shutil.copy2(vis_scratch_json, vis_runtime_json)

    for png_name in (
        "bg_clean.png",
        "dashed_stroke_only.png",
        "red_circle_logo.png",
        "top_left_badge.png",
        "cyan_banner.png",
        "blue_banner.png",
        "sepanj_badge.png",
    ):
        shutil.copy2(extracted_dir / png_name, PUBLIC_DIR / png_name)

    for old in PUBLIC_DIR.glob("audio_full.*"):
        old.unlink()
    staged_audio_name = f"audio_full{audio_path.suffix.lower()}"
    shutil.copy2(audio_path, PUBLIC_DIR / staged_audio_name)

    ep_num = detect_episode_number(episode_dir, psd_path)
    out_filename = f"podcast_ep{ep_num}_full_1080p_1mbps.mp4" if ep_num else "podcast_full_1080p_1mbps.mp4"

    config = {
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "durationInFrames": total_frames,
        "cycleSeconds": 300,
        "bannerHoldSeconds": 30,
        "hasAudio": True,
        "hasAssets": True,
        "audioFile": staged_audio_name,
        "dashedStrokeFile": "dashed_stroke_only.png",
        "episodeDir": str(episode_dir),
        "scratchDir": str(scratch_dir),
        "audioMasterPath": str(audio_path),
        "recommendedOutputPath": str(episode_dir / out_filename),
        "episodeLabel": layout["episodeLabel"],
        "circle": layout["circle"],
        "redLogo": layout["redLogo"],
        "topLeftBadge": layout["topLeftBadge"],
        "upperBanner": layout["upperBanner"],
        "lowerBanner": layout["lowerBanner"],
        "sepanjBadge": layout["sepanjBadge"],
        "visualizer": {"left": 310, "top": 718, "width": 440, "height": 145},
    }

    with open(RUNTIME_DIR / "sepanj_config.json", "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    print(f"Prepared Sepanj Video config ({total_frames} frames) -> {RUNTIME_DIR / 'sepanj_config.json'}", flush=True)
    print(f"Target render output: {config['recommendedOutputPath']}", flush=True)
    write_prepare_state(episode_dir, psd_path, audio_path, vis_scratch_json, total_frames)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

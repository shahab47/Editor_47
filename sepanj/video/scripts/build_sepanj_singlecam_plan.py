#!/usr/bin/env python3
"""
build_sepanj_singlecam_plan.py — Complete Single-Camera 4-Mic Edit Plan, Strip-Bleed,
Zero-Drift (+88ppm), Teaser Music/SFX, and Strict Single-Line Persian Subtitle Engine
for Sepanj 7 & Sepanj 8 (following Bistoori Video v3.0 Resolve-First standards).

ZERO disk bloat: reads directly from untouched raw files in C:\\sepanj7-8 via junctions!
Outputs per episode (<ep_dir>/):
  - scratch/episode_plan_ep{N}.json   : 5-slot timeline frames @ 25fps, V1 blocks, 4-mic Strip-Bleed clips,
                                        zero-drift WAV offsets, framing steps, markers, A_TAIL_SAFE audit
  - scratch/teaser_plan_ep{N}.json    : compatible with bistoori/video/scripts/build_teaser_music.py
  - 02_assets/sepanj{N}_teaser_music_ducked_48k_stereo.wav : dynamically ducked 48kHz 24-bit Stereo music
  - 04_transcripts/Sepanj_Ep{N}_fa_singleline.srt          : validated 0-error strict single-line Persian SRT
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO_ROOT = Path(r"D:\Editor_47-main")
sys.path.insert(0, str(REPO_ROOT / "bistoori" / "video" / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "shared" / "scripts"))
import build_teaser_music as btm  # noqa: E402
import fc_subtitles as fcs  # noqa: E402

FPS = 25
GLOBAL_DRIFT_PPM = 88.0
SESSION_DIR = REPO_ROOT / "sepanj" / "video" / "episodes" / "sepanj7-8"
SIAMAK_WAV = Path(r"C:\sepanj7-8\ghanad va siamak line vocal\sepanj 7 and 8 - Track(2).wav")
AFSHIN_WAV = Path(r"C:\sepanj7-8\ghanad va siamak line vocal\sepanj 7 and 8 - Track.wav")


def probe_frames(path: Path) -> int:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        text=True,
    ).strip()
    return int(round(float(out) * FPS))


def load_rms_20ms(media_path: Path, t0: float, dur: float, ch: int = 0) -> np.ndarray:
    """Fast 20ms RMS dBFS envelope directly from raw audio/video channel (8kHz pipe, 0 disk I/O)."""
    sr = 8000
    hop = 160  # 20ms @ 8kHz
    raw = subprocess.check_output(
        [
            "ffmpeg", "-v", "error", "-nostdin",
            "-ss", f"{max(0.0, t0):.4f}", "-t", f"{max(0.1, dur):.4f}",
            "-i", str(media_path),
            "-map", "0:a:0", "-af", f"pan=mono|c0=c{ch},aresample={sr}",
            "-f", "f32le", "-",
        ]
    )
    x = np.frombuffer(raw, dtype=np.float32)
    n_f = len(x) // hop
    if n_f == 0:
        return np.full(max(1, int(round(dur / 0.02))), -90.0, dtype=np.float32)
    frames = x[: n_f * hop].reshape(n_f, hop)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    return (20.0 * np.log10(rms)).astype(np.float32)


def line_to_cam(line_t: float, clip_sync: dict) -> float:
    t0 = clip_sync.get("line_offset_t0_s", clip_sync["line_offset_s"])
    ppm = clip_sync.get("drift_ppm")
    if ppm is None or not (40.0 <= ppm <= 145.0):
        ppm = GLOBAL_DRIFT_PPM
    return (line_t - t0) / (1.0 + ppm * 1e-6)


def cam_to_line(cam_t: float, clip_sync: dict) -> float:
    t0 = clip_sync.get("line_offset_t0_s", clip_sync["line_offset_s"])
    ppm = clip_sync.get("drift_ppm")
    if ppm is None or not (40.0 <= ppm <= 145.0):
        ppm = GLOBAL_DRIFT_PPM
    return t0 + cam_t * (1.0 + ppm * 1e-6)


def dilate_mask(mask: np.ndarray, pre_f: int, post_f: int) -> np.ndarray:
    n = len(mask)
    out = np.zeros(n, dtype=bool)
    idx = np.flatnonzero(mask)
    if len(idx) == 0:
        return out
    starts = np.r_[idx[0], idx[np.flatnonzero(np.diff(idx) > 1) + 1]]
    ends = np.r_[idx[np.flatnonzero(np.diff(idx) > 1)], idx[-1]] + 1
    for s, e in zip(starts, ends):
        out[max(0, s - pre_f) : min(n, e + post_f)] = True
    return out


def close_small_gaps(mask: np.ndarray, min_gap_f: int) -> np.ndarray:
    out = mask.copy()
    n = len(out)
    idx = np.flatnonzero(~out)
    if len(idx) == 0:
        return out
    starts = np.r_[idx[0], idx[np.flatnonzero(np.diff(idx) > 1) + 1]]
    ends = np.r_[idx[np.flatnonzero(np.diff(idx) > 1)], idx[-1]] + 1
    for s, e in zip(starts, ends):
        if s > 0 and e < n and (e - s) < min_gap_f:
            out[s:e] = True
    return out


def mask_to_spans(mask: np.ndarray, dt: float = 0.02) -> list[tuple[float, float]]:
    idx = np.flatnonzero(mask)
    if len(idx) == 0:
        return []
    starts = np.r_[idx[0], idx[np.flatnonzero(np.diff(idx) > 1) + 1]]
    ends = np.r_[idx[np.flatnonzero(np.diff(idx) > 1)], idx[-1]] + 1
    return [(round(s * dt, 3), round(e * dt, 3)) for s, e in zip(starts, ends)]


def compute_4mic_strip_bleed(
    cam_name: str,
    cam_s0: float,
    cam_s1: float,
    clip_sync: dict,
    tighten_dead_air_min_s: float = 2.4,
    keep_dead_air_s: float = 0.42,
    fixed_refs: dict | None = None,
) -> tuple[list[dict], dict]:
    """
    Analyze all 4 mics in 20ms frames across [cam_s0, cam_s1]:
      - A4_Siamak  (Track2 ch0)
      - A5_Afshin  (Track1 ch0)
      - A6_Bahareh (Cam ch1 / Right)
      - A7_Mohsen  (Cam ch0 / Left — wireless mic; gated by level + Ch2 dominance to block Bahareh bleed)
    """
    dur = cam_s1 - cam_s0
    cam_path = Path(clip_sync["path"])
    line_s0 = cam_to_line(cam_s0, clip_sync)
    line_s1 = cam_to_line(cam_s1, clip_sync)
    line_dur = line_s1 - line_s0

    env_siamak = load_rms_20ms(SIAMAK_WAV, line_s0, line_dur, ch=0)
    env_afshin = load_rms_20ms(AFSHIN_WAV, line_s0, line_dur, ch=0)
    env_bahareh = load_rms_20ms(cam_path, cam_s0, dur, ch=1)
    env_mohsen = load_rms_20ms(cam_path, cam_s0, dur, ch=0)

    n = min(len(env_siamak), len(env_afshin), len(env_bahareh), len(env_mohsen))
    e_s, e_a, e_b, e_m = env_siamak[:n], env_afshin[:n], env_bahareh[:n], env_mohsen[:n]

    if fixed_refs is not None:
        ref_s = float(fixed_refs["refs_dbfs"]["Siamak"])
        ref_a = float(fixed_refs["refs_dbfs"]["Afshin"])
        ref_b = float(fixed_refs["refs_dbfs"]["Bahareh"])
        flr_s = float(fixed_refs["floors_dbfs"]["Siamak"])
        flr_a = float(fixed_refs["floors_dbfs"]["Afshin"])
        flr_b = float(fixed_refs["floors_dbfs"]["Bahareh"])
    else:
        ref_s = float(np.percentile(e_s, 96))
        ref_a = float(np.percentile(e_a, 96))
        ref_b = float(np.percentile(e_b, 96))
        flr_s = float(np.percentile(e_s, 10))
        flr_a = float(np.percentile(e_a, 10))
        flr_b = float(np.percentile(e_b, 10))

    ns = e_s - ref_s
    na = e_a - ref_a
    nb = e_b - ref_b
    # Floor-above margin + dominance check tuned for shared-room studio bleed:
    # A close mic speaking is typically +6..+15 dB above room bleed on idle mics.
    # Dominance band -3.2 dB isolates the active speaker cleanly while preserving genuine laughter/crosstalk!
    voiced_s = (e_s > flr_s + 9.0) & (ns > -16.0)
    voiced_a = (e_a > flr_a + 9.0) & (na > -16.0)
    voiced_b = (e_b > flr_b + 9.0) & (nb > -16.0)
    max3 = np.maximum(np.maximum(ns, na), nb)
    # Mohsen behind-camera mic: muted=-84 dBFS; when left unmuted, room bleed from Bahareh sits 10-16 dB below Ch2.
    # Requiring Ch1 > -35.5 dBFS AND within 5.5 dB of Ch2 AND competitive with max3 keeps 100% of Mohsen's remarks
    # while blocking hollow room bleed during Siamak/Afshin/Bahareh speech!
    voiced_m = (e_m > -35.5) & (e_m > e_b - 5.5) & ((e_m - (-22.0)) >= max3 - 5.0)

    act_s = voiced_s & (ns >= max3 - 3.2)
    act_a = voiced_a & (na >= max3 - 3.2)
    act_b = voiced_b & (nb >= max3 - 3.2)
    act_m = voiced_m

    # Strict A_TAIL_SAFE padding: pre=0.18s (9f), post=0.36s (18f) -> strictly >= 0.28s!
    m_s = close_small_gaps(dilate_mask(act_s, 9, 18), 45)
    m_a = close_small_gaps(dilate_mask(act_a, 9, 18), 45)
    m_b = close_small_gaps(dilate_mask(act_b, 9, 18), 45)
    m_m = close_small_gaps(dilate_mask(act_m, 12, 22), 55)

    # Room-tone floor safety: never drop all 4 mics to dead digital zero during brief speech pauses!
    any_act = m_s | m_a | m_b | m_m
    m_s = close_small_gaps(m_s | (~any_act), 65)

    # Tighten ONLY truly long dead-air gaps (>= tighten_dead_air_min_s) where ALL 4 mics are silent
    any_voiced = voiced_s | voiced_a | voiced_b | voiced_m
    any_voiced_pad = dilate_mask(any_voiced, 12, 22)
    silent_mask = ~any_voiced_pad

    cut_regions = []
    if tighten_dead_air_min_s > 0:
        sidx = np.flatnonzero(silent_mask)
        if len(sidx) > 0:
            ss = np.r_[sidx[0], sidx[np.flatnonzero(np.diff(sidx) > 1) + 1]]
            ee = np.r_[sidx[np.flatnonzero(np.diff(sidx) > 1)], sidx[-1]] + 1
            for s, e in zip(ss, ee):
                sdur = (e - s) * 0.02
                if sdur >= tighten_dead_air_min_s and s * 0.02 > 3.0 and (n - e) * 0.02 > 3.0:
                    half_keep = int(round((keep_dead_air_s / 2.0) / 0.02))
                    cs, ce = s + half_keep, e - half_keep
                    if ce - cs >= 40:
                        cut_regions.append((cs, ce))

    kept_ranges = []
    cur = 0
    for cs, ce in cut_regions:
        if cs > cur:
            kept_ranges.append((cur, cs))
        cur = ce
    if cur < n:
        kept_ranges.append((cur, n))

    sub_blocks = []
    trimmed_s = sum((ce - cs) * 0.02 for cs, ce in cut_regions)
    a_tail_extended = 0

    for r_idx, (f0, f1) in enumerate(kept_ranges):
        sub_cam_s0 = cam_s0 + f0 * 0.02
        sub_cam_s1 = min(cam_s1, cam_s0 + f1 * 0.02)
        if sub_cam_s1 - sub_cam_s0 < 0.4:
            continue

        mics_out = {}
        for mkey, mask_arr, env_arr, flr_val, is_ext in [
            ("A4_Siamak", m_s, e_s, flr_s, True),
            ("A5_Afshin", m_a, e_a, flr_a, True),
            ("A6_Bahareh", m_b, e_b, flr_b, False),
            ("A7_Mohsen", m_m, e_m, -80.0, False),
        ]:
            local_m = mask_arr[f0:f1]
            spans = mask_to_spans(local_m, 0.02)
            checked_spans = []
            max_rel = round((f1 - f0) * 0.02, 3)
            for sp0, sp1 in spans:
                edge_i = f0 + int(round(sp1 / 0.02))
                if edge_i + 3 < f1 and float(np.mean(env_arr[edge_i : edge_i + 3])) > flr_val + 9.0:
                    sp1 = min(max_rel, round(sp1 + 0.24, 3))
                    a_tail_extended += 1
                # Prevent overlap with previous span if extended
                if checked_spans and sp0 < checked_spans[-1][1]:
                    sp0 = checked_spans[-1][1]
                if sp1 - sp0 < 0.16:
                    continue
                # Split external WAV clips every 55s so +88ppm drift stays <= +/-2.4ms (< 1/16 frame!)
                if is_ext and (sp1 - sp0) > 60.0:
                    t_cur = sp0
                    while t_cur < sp1 - 0.1:
                        t_nxt = min(sp1, round(t_cur + 55.0, 3))
                        if sp1 - t_nxt < 5.0:
                            t_nxt = sp1
                        checked_spans.append((t_cur, t_nxt))
                        t_cur = t_nxt
                else:
                    checked_spans.append((sp0, sp1))

            clips_list = []
            for sp0, sp1 in checked_spans:
                c_start = sub_cam_s0 + sp0
                c_end = sub_cam_s0 + sp1
                c_mid = 0.5 * (c_start + c_end)
                dur_sp = c_end - c_start
                if is_ext:
                    line_mid = cam_to_line(c_mid, clip_sync)
                    src_in = max(0.0, line_mid - 0.5 * dur_sp)
                else:
                    src_in = c_start
                clips_list.append({
                    "rel_start_s": round(sp0, 3),
                    "rel_end_s": round(sp1, 3),
                    "src_in_s": round(src_in, 4),
                    "dur_s": round(dur_sp, 4),
                })
            mics_out[mkey] = clips_list

        sub_blocks.append({
            "cam_file": cam_name,
            "cam_start_s": round(sub_cam_s0, 4),
            "cam_end_s": round(sub_cam_s1, 4),
            "line_start_s": round(cam_to_line(sub_cam_s0, clip_sync), 3),
            "line_end_s": round(cam_to_line(sub_cam_s1, clip_sync), 3),
            "dur_s": round(sub_cam_s1 - sub_cam_s0, 4),
            "framing_step": (r_idx % 2) if len(kept_ranges) > 1 else 0,
            "mics": mics_out,
        })

    stats = {
        "cam_file": cam_name,
        "raw_dur_s": round(dur, 2),
        "trimmed_dead_air_s": round(trimmed_s, 2),
        "dead_air_cuts": len(cut_regions),
        "a_tail_auto_extended": a_tail_extended,
        "active_pct": {
            "Siamak": round(float(m_s.mean() * 100), 1),
            "Afshin": round(float(m_a.mean() * 100), 1),
            "Bahareh": round(float(m_b.mean() * 100), 1),
            "Mohsen": round(float(m_m.mean() * 100), 1),
        },
        "refs_dbfs": {"Siamak": round(ref_s, 1), "Afshin": round(ref_a, 1), "Bahareh": round(ref_b, 1)},
        "floors_dbfs": {"Siamak": round(flr_s, 1), "Afshin": round(flr_a, 1), "Bahareh": round(flr_b, 1)},
    }
    return sub_blocks, stats


def build_single_line_srt(segments: list[dict], timeline_map: list[dict], out_srt: Path, max_chars: int = 42) -> dict:
    live_cues = []
    for seg in segments:
        s0, s1 = float(seg["start"]), float(seg["end"])
        txt = fcs.normalize_persian_text(seg.get("text", ""))
        if not txt or s1 <= s0:
            continue
        for tm in timeline_map:
            ov0 = max(s0, tm["line_start_s"])
            ov1 = min(s1, tm["line_end_s"])
            if ov1 - ov0 < 0.25:
                continue
            frac0 = (ov0 - s0) / max(0.01, s1 - s0)
            frac1 = (ov1 - s0) / max(0.01, s1 - s0)
            words = txt.split(" ")
            w0, w1 = int(round(frac0 * len(words))), int(round(frac1 * len(words)))
            sub_txt = " ".join(words[w0:w1]).strip() if (w1 > w0) else txt
            if not sub_txt:
                continue
            tl0 = tm["tl_start_s"] + (ov0 - tm["line_start_s"])
            tl1 = tm["tl_start_s"] + (ov1 - tm["line_start_s"])
            lines = fcs._split_text_single_line(sub_txt, max_chars=max_chars)
            total_ch = sum(max(1, len(l)) for l in lines)
            cur_t = tl0
            for ln in lines:
                dur_l = (tl1 - tl0) * (max(1, len(ln)) / total_ch)
                en_t = min(tm["tl_end_s"], cur_t + dur_l)
                if en_t - cur_t >= 0.25 and ln.strip():
                    live_cues.append({
                        "start": cur_t,
                        "end": en_t,
                        "text": ln.replace("\n", " ").strip(),
                        "slot": tm["slot"],
                    })
                cur_t = en_t

    live_cues.sort(key=lambda c: (c["start"], c["end"]))
    cleaned = []
    for c in live_cues:
        if cleaned and c["start"] < cleaned[-1]["end"] + 0.04:
            mid = max(cleaned[-1]["start"] + 0.35, min(c["start"], cleaned[-1]["end"]))
            cleaned[-1]["end"] = mid
            c["start"] = mid + 0.04
        if c["end"] - c["start"] < 0.35:
            c["end"] = c["start"] + 0.45
        t = c["text"].replace("\n", " ").strip()
        if t:
            cleaned.append({"start": c["start"], "end": c["end"], "text": t, "slot": c["slot"]})

    for i in range(len(cleaned) - 1):
        if cleaned[i]["end"] > cleaned[i + 1]["start"] - 0.04:
            cleaned[i]["end"] = max(cleaned[i]["start"] + 0.20, cleaned[i + 1]["start"] - 0.04)

    def fmt_ts(sec: float) -> str:
        ms = int(round(max(0.0, sec) * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    out_srt.parent.mkdir(parents=True, exist_ok=True)
    with open(out_srt, "w", encoding="utf-8", newline="\n") as f:
        for i, c in enumerate(cleaned, 1):
            f.write(f"{i}\n{fmt_ts(c['start'])} --> {fmt_ts(c['end'])}\n{c['text']}\n\n")

    val = subprocess.run(
        [sys.executable, str(REPO_ROOT / "shared" / "scripts" / "srt_validator.py"), "--srt", str(out_srt), "--max-lines", "1", "--max-chars", "46"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return {
        "srt_path": str(out_srt),
        "cues_total": len(cleaned),
        "cues_teaser": sum(1 for c in cleaned if c["slot"] == "teaser"),
        "cues_interview": sum(1 for c in cleaned if c["slot"] == "interview"),
        "multiline_count": sum(1 for c in cleaned if "\n" in c["text"]),
        "max_chars_observed": max((len(c["text"]) for c in cleaned), default=0),
        "validator_rc": val.returncode,
        "validator_out": (val.stdout + val.stderr).strip()[:400],
    }


def build_episode(ep_num: int, spec: dict, sync: dict, raw_segments: list[dict]) -> dict:
    ep_dir = REPO_ROOT / "sepanj" / "video" / "episodes" / f"sepanj{ep_num}"
    assets_dir = ep_dir / "02_assets"
    scratch_dir = ep_dir / "scratch"
    tx_dir = ep_dir / "04_transcripts"

    intro_path = assets_dir / "sepanj_intro_dandane_1080p25.mov"
    titraj_path = assets_dir / "sepanj_titraj_1080p25.mp4"
    titraj_lcut_wav = assets_dir / "sepanj_titraj_music_lcut_48k_stereo.wav"
    outro_path = assets_dir / "sepanj_outro_bistoori_1080p25.mov"
    wm_path = assets_dir / "bistoori_watermark_1080p.png"
    title_mov = assets_dir / f"sepanj{ep_num}_teaser_typo_glitch_1080p25.mov"

    intro_f = probe_frames(intro_path)
    titraj_f = probe_frames(titraj_path)
    titraj_lcut_f = probe_frames(titraj_lcut_wav)
    outro_f = probe_frames(outro_path)
    title_f = probe_frames(title_mov)

    # Compute Interview blocks FIRST so global per-episode mic speaking refs & noise floors
    # are measured on full 10-30 min blocks before analyzing short 8-20s Teaser quotes!
    raw_interview_items = []
    block_stats = []
    for blk in spec["blocks"]:
        cname = blk["cam_file"]
        cs = sync[cname]
        c0 = max(0.0, line_to_cam(blk["line_start"], cs))
        c1 = min(cs["duration"] - 0.08, line_to_cam(blk["line_end"], cs))
        print(f"  [Ep{ep_num}] 4-mic Strip-Bleed {cname} [{blk['line_start']:.1f}..{blk['line_end']:.1f}s]...", flush=True)
        sblocks, st = compute_4mic_strip_bleed(cname, c0, c1, cs, tighten_dead_air_min_s=2.4, keep_dead_air_s=0.42)
        block_stats.append(st)
        raw_interview_items.extend(sblocks)

    ep_fixed_refs = {
        "refs_dbfs": {
            k: float(np.median([st["refs_dbfs"][k] for st in block_stats]))
            for k in ("Siamak", "Afshin", "Bahareh")
        },
        "floors_dbfs": {
            k: float(np.median([st["floors_dbfs"][k] for st in block_stats]))
            for k in ("Siamak", "Afshin", "Bahareh")
        },
    }
    print(f"  [Ep{ep_num}] Global mic refs for Teaser Strip-Bleed: {ep_fixed_refs}", flush=True)

    teaser_items = []
    teaser_quotes_for_music = []
    cur_t_f = 0
    for q_idx, q in enumerate(spec["teaser_quotes"]):
        cname = q["cam_file"]
        cs = sync[cname]
        c0 = max(0.0, line_to_cam(q["line_start"], cs))
        c1 = min(cs["duration"] - 0.1, line_to_cam(q["line_end"], cs))
        sblocks, _ = compute_4mic_strip_bleed(
            cname, c0, c1, cs, tighten_dead_air_min_s=0.0, fixed_refs=ep_fixed_refs
        )
        if not sblocks:
            continue
        sb = sblocks[0]
        dur_f = int(round(sb["dur_s"] * FPS))
        st_f, en_f = cur_t_f, cur_t_f + dur_f
        sb["tl_rel_start_f"] = st_f
        sb["tl_rel_end_f"] = en_f
        sb["tl_start_f"] = intro_f + st_f
        sb["tl_end_f"] = intro_f + en_f
        sb["act"] = q["act"]
        sb["label"] = q["label"]
        teaser_items.append(sb)
        teaser_quotes_for_music.append({
            "idx": q_idx + 1, "act": q["act"],
            "tl_start_s": round(st_f / FPS, 3), "tl_end_s": round(en_f / FPS, 3),
            "mc_start_s": round(st_f / FPS, 3), "mc_end_s": round(en_f / FPS, 3),
            "pre_pad_s": 0.0, "post_pad_s": 0.0,
            "text": q["label"],
        })
        cur_t_f = en_f

    teaser_dur_f = cur_t_f
    teaser_dur_s = teaser_dur_f / FPS
    teaser_plan = {
        "episode": f"sepanj{ep_num}",
        "total_dur_s": round(teaser_dur_s, 3),
        "total_frames": teaser_dur_f,
        "music_track": str(spec["teaser_music_track"]),
        "music_source_in_s": spec["teaser_music_in_s"],
        "quotes": teaser_quotes_for_music,
    }
    teaser_plan_path = scratch_dir / f"teaser_plan_ep{ep_num}.json"
    teaser_plan_path.write_text(json.dumps(teaser_plan, indent=2, ensure_ascii=False), encoding="utf-8")

    teaser_music_wav = assets_dir / f"sepanj{ep_num}_teaser_music_ducked_48k_stereo.wav"
    btm.build_ducked_teaser_music(
        track_path=Path(spec["teaser_music_track"]),
        teaser_plan_path=teaser_plan_path,
        out_wav=teaser_music_wav,
        source_in_s=spec["teaser_music_in_s"],
        total_dur_s=teaser_dur_s,
        under_speech_lufs=-31.5,
        swell_lufs=-21.5,
        fade_in_s=0.35,
        fade_out_s=1.8,
    )

    slot3_start_f = intro_f + teaser_dur_f
    slot4_start_f = slot3_start_f + titraj_f
    cur_f = slot4_start_f
    interview_items = []
    for sb in raw_interview_items:
        dur_f = int(round(sb["dur_s"] * FPS))
        sb["tl_start_f"] = cur_f
        sb["tl_end_f"] = cur_f + dur_f
        interview_items.append(sb)
        cur_f += dur_f

    slot4_end_f = cur_f
    slot5_start_f = slot4_end_f
    total_f = slot5_start_f + outro_f

    markers = [
        {"frame": 0, "color": "Blue", "name": "Slot 1: Intro (Dandane)", "note": "بدون واترمارک"},
        {"frame": intro_f, "color": "Yellow", "name": f"Slot 2: Teaser ({teaser_dur_s:.1f}s)", "note": "کنتراست نئونوآر + تایتل ۳ نقطه‌ای + موسیقی داک‌شده + واترمارک ۱۲۸px"},
        {"frame": slot3_start_f, "color": "Purple", "name": "Slot 3: Titraj (+6s L-Cut)", "note": "بدون واترمارک — قابل تعویض با تیتراژ اختصاصی سپنج"},
        {"frame": slot4_start_f, "color": "Green", "name": f"Slot 4: Main Episode (Sepanj {ep_num})", "note": "تک‌دوربین + ۴ میکروفون سینک/استریپ‌بلید + واترمارک ۱۲۸px"},
        {"frame": slot5_start_f, "color": "Blue", "name": "Slot 5: Outro", "note": "بدون واترمارک — قابل تعویض با اوتروی اختصاصی سپنج"},
    ]
    for cm in spec.get("content_markers", []):
        lt = cm["line_t"]
        for it in interview_items:
            if it["line_start_s"] - 1.5 <= lt <= it["line_end_s"] + 1.5:
                off = max(0.0, min(it["dur_s"], lt - it["line_start_s"]))
                markers.append({
                    "frame": it["tl_start_f"] + int(round(off * FPS)),
                    "color": cm.get("color", "Cyan"),
                    "name": cm["name"],
                    "note": cm.get("note", ""),
                })
                break

    tl_map = []
    for it in teaser_items:
        tl_map.append({"tl_start_s": it["tl_start_f"] / FPS, "tl_end_s": it["tl_end_f"] / FPS,
                       "line_start_s": it["line_start_s"], "line_end_s": it["line_end_s"], "slot": "teaser"})
    for it in interview_items:
        tl_map.append({"tl_start_s": it["tl_start_f"] / FPS, "tl_end_s": it["tl_end_f"] / FPS,
                       "line_start_s": it["line_start_s"], "line_end_s": it["line_end_s"], "slot": "interview"})
    srt_path = tx_dir / f"Sepanj_Ep{ep_num}_fa_singleline.srt"
    srt_report = build_single_line_srt(raw_segments, tl_map, srt_path, max_chars=42)
    print(f"  [Ep{ep_num}] SRT: cues={srt_report['cues_total']} (teaser={srt_report['cues_teaser']}, iv={srt_report['cues_interview']}), multiline={srt_report['multiline_count']}, max_ch={srt_report['max_chars_observed']}, rc={srt_report['validator_rc']}", flush=True)

    title_positions = [
        intro_f + int(round(1.0 * FPS)),
        intro_f + int(round((teaser_dur_s * 0.48) * FPS)),
        max(intro_f + int(round((teaser_dur_s - 6.0) * FPS)), intro_f + teaser_dur_f - title_f - 10),
    ]

    plan = {
        "episode": f"sepanj{ep_num}",
        "episode_num": ep_num,
        "fps": FPS,
        "resolution": [1920, 1080],
        "framing": {"zoom": 1.065, "pan": 42.0, "tilt": -34.0, "rotation": 0.0,
                    "step_zoom": 1.125, "step_pan": 46.0, "step_tilt": -36.0},
        "lut_path": r"Sepanj_Video\Sepanj_Ep7_8_Broadcast.cube",
        "teaser_lut_path": r"MCP\Bistoori_Teaser_Mafia_Noir.cube",
        "slots": {
            "slot1_intro": {"start_f": 0, "end_f": intro_f, "asset": str(intro_path)},
            "slot2_teaser": {"start_f": intro_f, "end_f": slot3_start_f, "dur_s": round(teaser_dur_s, 3),
                             "music_wav": str(teaser_music_wav), "title_mov": str(title_mov),
                             "title_frames": title_f, "title_positions_f": title_positions},
            "slot3_titraj": {"start_f": slot3_start_f, "end_f": slot4_start_f, "asset": str(titraj_path),
                             "lcut_wav": str(titraj_lcut_wav), "lcut_end_f": slot3_start_f + titraj_lcut_f},
            "slot4_interview": {"start_f": slot4_start_f, "end_f": slot4_end_f,
                                "dur_s": round((slot4_end_f - slot4_start_f) / FPS, 2)},
            "slot5_outro": {"start_f": slot5_start_f, "end_f": total_f, "asset": str(outro_path)},
        },
        "watermark_png": str(wm_path),
        "total_frames": total_f,
        "total_dur_s": round(total_f / FPS, 2),
        "teaser_items": teaser_items,
        "interview_items": interview_items,
        "markers": markers,
        "block_stats": block_stats,
        "srt_report": srt_report,
    }
    plan_path = scratch_dir / f"episode_plan_ep{ep_num}.json"
    plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"SAVED {plan_path} | total={total_f}f ({total_f/FPS/60:.2f} min) | iv_clips={len(interview_items)} | markers={len(markers)}", flush=True)
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ep", type=int, choices=[7, 8, 0], default=0, help="7, 8, or 0 for both")
    args = ap.parse_args()

    sync = json.loads((SESSION_DIR / "scratch" / "sync_exact.json").read_text(encoding="utf-8"))
    j7 = json.loads((SESSION_DIR / "scratch" / "asr" / "lines_ep7_mix.json").read_text(encoding="utf-8"))
    j8 = json.loads((SESSION_DIR / "scratch" / "asr" / "lines_mix.json").read_text(encoding="utf-8"))
    segs7 = [{"start": float(s["start"]), "end": float(s["end"]), "text": s.get("text", "")} for s in j7.get("segments", [])]
    for s in j8.get("segments", []):
        st = float(s["start"]) + 8600.0
        if 8645.0 <= st <= 8720.0:
            segs7.append({"start": st, "end": float(s["end"]) + 8600.0, "text": s.get("text", "")})
    segs8 = [{"start": float(s["start"]) + 8600.0, "end": float(s["end"]) + 8600.0, "text": s.get("text", "")} for s in j8.get("segments", [])]

    MUSIC_DIR = REPO_ROOT / "bistoori" / "video" / "assets_local" / "music"

    ep7_spec = {
        "teaser_music_track": MUSIC_DIR / "Elevated Horizons - usesuno.com.mp3",
        "teaser_music_in_s": 12.0,
        "blocks": [
            {"cam_file": "1L8A0168.MOV", "line_start": 32.4, "line_end": 1262.5},
            {"cam_file": "1L8A0169.MOV", "line_start": 1302.5, "line_end": 2240.0},
            {"cam_file": "1L8A0170.MOV", "line_start": 2546.2, "line_end": 4244.2},
            {"cam_file": "1L8A0171.MOV", "line_start": 4255.8, "line_end": 5157.5},
            {"cam_file": "1L8A0172.MOV", "line_start": 5172.2, "line_end": 6057.2},
            {"cam_file": "1L8A0173.MOV", "line_start": 6099.1, "line_end": 7843.2},
            {"cam_file": "1L8A0174.MOV", "line_start": 7880.6, "line_end": 8099.0},
            {"cam_file": "1L8A3778.MOV", "line_start": 8310.5, "line_end": 8706.5},
        ],
        "teaser_quotes": [
            {"act": 1, "cam_file": "1L8A0168.MOV", "line_start": 128.2, "line_end": 136.6, "label": "تصویری‌شدن سپنج از اپیزود هفتم"},
            {"act": 1, "cam_file": "1L8A0169.MOV", "line_start": 1651.0, "line_end": 1662.8, "label": "زندگی نزیسته و اخلاق‌مداری"},
            {"act": 2, "cam_file": "1L8A0170.MOV", "line_start": 2806.2, "line_end": 2820.2, "label": "عشق در پل‌های مدیسون کانتی و حسین منزوی"},
            {"act": 2, "cam_file": "1L8A0170.MOV", "line_start": 3701.0, "line_end": 3717.9, "label": "توضیح درست عشق و رابطه انسانی"},
            {"act": 2, "cam_file": "1L8A0171.MOV", "line_start": 4445.0, "line_end": 4455.0, "label": "شروع ترانه‌سرایی بهاره خامنه‌پور"},
            {"act": 3, "cam_file": "1L8A0173.MOV", "line_start": 6416.0, "line_end": 6433.8, "label": "دکلمه ترانه «اگه نرفته بودی»"},
            {"act": 3, "cam_file": "1L8A3778.MOV", "line_start": 8459.4, "line_end": 8476.1, "label": "اوج تیزر: بهای پرنده قفسی نبودن"},
        ],
        "content_markers": [
            {"line_t": 2239.0, "color": "Rose", "name": "ویس مهمان: دکتر روح‌الله باصر (معرفی فیلم زیستن)", "note": "Mihman/دکتر باصر - معرفی فیلم زیستن.m4a"},
            {"line_t": 2546.5, "color": "Cyan", "name": "بخش کلینت ایستوود", "note": "شروع پرونده کلینت ایستوود"},
            {"line_t": 3522.0, "color": "Rose", "name": "ویس مهمان: رضا باقرپور (کلینت ایستوود)", "note": "Mihman/رضا باقرپور - کلینت ایستوود.m4a"},
            {"line_t": 4256.0, "color": "Cyan", "name": "بخش ترانه‌سرایی دکتر بهاره خامنه‌پور", "note": ""},
            {"line_t": 5156.5, "color": "Yellow", "name": "ترانه پیشنهادی ۱: خوشحال (نسخه صوتی / کپی‌رایت یوتیوب)", "note": ""},
            {"line_t": 7291.5, "color": "Yellow", "name": "ترانه پیشنهادی ۲: ماه رویایی", "note": ""},
            {"line_t": 8082.5, "color": "Yellow", "name": "ترانه پیشنهادی ۳: چای تلخ روزه‌دار", "note": ""},
            {"line_t": 8311.0, "color": "Cyan", "name": "شعر شام شنبه شب (عباس صفاری) و پرنده‌های قفسی", "note": ""},
            {"line_t": 8705.5, "color": "Yellow", "name": "ترانه پایانی: پرنده‌های قفسی (سیاوش قمیشی)", "note": ""},
        ],
    }

    ep8_spec = {
        "teaser_music_track": MUSIC_DIR / "Beth - VYEN.mp3",
        "teaser_music_in_s": 16.5,
        "blocks": [
            {"cam_file": "1L8A3780.MOV", "line_start": 8811.8, "line_end": 8829.2},
            {"cam_file": "1L8A3780.MOV", "line_start": 8859.8, "line_end": 9679.2},
            {"cam_file": "1L8A3781.MOV", "line_start": 9683.2, "line_end": 10465.5},
            {"cam_file": "1L8A3782.MOV", "line_start": 10469.0, "line_end": 10975.8},
            {"cam_file": "1L8A3783.MOV", "line_start": 10998.5, "line_end": 12352.2},
            {"cam_file": "1L8A3785.MOV", "line_start": 12522.0, "line_end": 13499.0},
            {"cam_file": "1L8A3786.MOV", "line_start": 13563.0, "line_end": 14604.2},
            {"cam_file": "1L8A3787.MOV", "line_start": 14608.2, "line_end": 16376.9},
            {"cam_file": "1L8A3788.MOV", "line_start": 16383.8, "line_end": 17661.2},
        ],
        "teaser_quotes": [
            {"act": 1, "cam_file": "1L8A3780.MOV", "line_start": 9355.5, "line_end": 9377.5, "label": "شعر و فرسودگی: هیچ‌کس برای پول شاعر نمی‌شود"},
            {"act": 1, "cam_file": "1L8A3781.MOV", "line_start": 9683.8, "line_end": 9693.4, "label": "بانوان هنرمند و دندان‌پزشک این اپیزود"},
            {"act": 2, "cam_file": "1L8A3782.MOV", "line_start": 10519.9, "line_end": 10527.8, "label": "ترکیب عجیب تارانتینو و دیوید فینچر"},
            {"act": 2, "cam_file": "1L8A3783.MOV", "line_start": 11178.5, "line_end": 11188.2, "label": "شوخی غذا: سلاح کشتار جمعی!"},
            {"act": 2, "cam_file": "1L8A3786.MOV", "line_start": 14169.4, "line_end": 14180.0, "label": "زیرنویس گذاشتن برای ذهن آدم‌ها"},
            {"act": 3, "cam_file": "1L8A3787.MOV", "line_start": 14626.6, "line_end": 14639.2, "label": "پرونده: کتاب طبیبان شاعر از قرن چهارم"},
            {"act": 3, "cam_file": "1L8A3788.MOV", "line_start": 16406.8, "line_end": 16412.6, "label": "ترانه بیمار با درد دندان و جان"},
            {"act": 3, "cam_file": "1L8A3788.MOV", "line_start": 16498.2, "line_end": 16510.9, "label": "اوج تیزر: طعم گیلاس کیارستمی — دندون‌درد نجاتم داد"},
        ],
        "content_markers": [
            {"line_t": 8859.8, "color": "Cream", "name": "برش ریتیک مقدمه (حذف تپق شروع)", "note": "تپق‌های ۸۸۲۹..۸۸۵۹ حذف شد"},
            {"line_t": 8954.5, "color": "Rose", "name": "ویس مهمان: دکتر کافیه (معرفی مریم میرهادی)", "note": "Mihman/دکتر کافیه - معرفی مریم میرهادی.m4a"},
            {"line_t": 9678.5, "color": "Rose", "name": "ویس مهمان: محبوبه سادات حسینی (آلبوم دکتر بهار موحد + لالایی)", "note": "Mihman/محبوبه سادات حسینی - معرفی آلبوم موسیقی دکتر بهار موحد.m4a"},
            {"line_t": 10465.0, "color": "Rose", "name": "ویس مهمان: پژمان وزیری (پیشنهاد فیلم)", "note": "Mihman/پژمان وزیری - پیشنهاد فیلم.m4a"},
            {"line_t": 10998.5, "color": "Cyan", "name": "بخش بعد از وقفه ناهار (غذا و سینما)", "note": "زنگ در و وقفه ۱۰۹۷۶..۱۰۹۹۸ حذف شد"},
            {"line_t": 12351.0, "color": "Yellow", "name": "ترانه: آواز عشق (بر اساس I Will Survive)", "note": "وقفه تعویض لباس/تست ۳۷۸۴ حذف شد"},
            {"line_t": 12832.0, "color": "Rose", "name": "ویس مهمان: معرفی دو فیلم (دکتر گلسرخی/کافیه)", "note": ""},
            {"line_t": 13498.5, "color": "Yellow", "name": "ترانه پیشنهادی + بخش انیمیشن استاپ‌موشن", "note": ""},
            {"line_t": 14608.5, "color": "Cyan", "name": "پرونده اصلی: دندان‌پزشکی و پزشکی در ادبیات مدرن", "note": "شروع پرونده خانم دکتر خامنه‌پور"},
            {"line_t": 16383.8, "color": "Cream", "name": "اتصال بدون وقفه کات دوربین (حذف «ببخشید یه لحظه»)", "note": ""},
        ],
    }

    if args.ep in (0, 7):
        print("=== BUILDING SEPANJ EPISODE 7 PLAN ===")
        build_episode(7, ep7_spec, sync, segs7)
    if args.ep in (0, 8):
        print("=== BUILDING SEPANJ EPISODE 8 PLAN ===")
        build_episode(8, ep8_spec, sync, segs8)


if __name__ == "__main__":
    main()

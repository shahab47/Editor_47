#!/usr/bin/env python3
"""
build_teaser_music.py — Reusable Dynamically-Ducked Stereo Teaser Music Generator.

Takes an energetic instrumental track from bistoori/video/assets_local/music/
and teaser_plan.json quote speech boundaries, applies:
  - True 48 kHz 24-bit Stereo output (NEVER mono!)
  - Broadcast vocal-pocket EQ (HPF 75 Hz + gentle -3.0 dB @ 2.2 kHz Q=1.1 dip)
  - Smooth speech-aware dynamic ducking (-31.5 LUFS under speech, swelling cleanly
    to -21.5 LUFS in intro/transition breaths/act breaks, smooth tail fade into Titraj)
  - -1.5 dBTP true-peak safety limiting
"""
import argparse
import json
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np


def measure_lufs(audio_path: Path) -> float:
    res = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(audio_path),
            "-af", "ebur128=peak=true", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    for line in reversed(res.stderr.splitlines()):
        if "I:" in line and "LUFS" in line:
            parts = line.split("I:")[1].strip().split()
            try:
                return float(parts[0])
            except ValueError:
                pass
    return -14.0


def build_ducked_teaser_music(
    track_path: Path,
    teaser_plan_path: Path,
    out_wav: Path,
    source_in_s: float = 16.5,
    total_dur_s: float = 89.667,
    under_speech_lufs: float = -31.5,
    swell_lufs: float = -21.5,
    fade_in_s: float = 0.35,
    fade_out_s: float = 1.8,
) -> None:
    plan = json.loads(teaser_plan_path.read_text(encoding="utf-8"))
    quotes = plan["quotes"]

    # 1. Decode & apply vocal-pocket EQ at 48 kHz Stereo
    tmp_eq = Path(tempfile.gettempdir()) / "teaser_music_eq_48k.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{source_in_s:.3f}",
            "-t", f"{total_dur_s + 1.0:.3f}",
            "-i", str(track_path),
            "-af", "highpass=f=75,equalizer=f=2200:t=q:w=1.1:g=-3.0,equalizer=f=4500:t=q:w=1.2:g=-1.5",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_f32le",
            str(tmp_eq),
        ],
        check=True,
    )

    src_lufs = measure_lufs(tmp_eq)
    print(f"Source slice ({track_path.name}, @{source_in_s:.1f}s) post-EQ LUFS: {src_lufs:.2f}")

    # Load float32 stereo PCM via ffmpeg raw pipe
    sr = 48000
    n_samples = int(round(total_dur_s * sr))
    raw = subprocess.check_output(
        [
            "ffmpeg", "-v", "error", "-i", str(tmp_eq),
            "-t", f"{total_dur_s:.6f}",
            "-f", "f32le", "-acodec", "pcm_f32le", "-ar", str(sr), "-ac", "2", "pipe:1",
        ]
    )
    stereo = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()
    if len(stereo) < n_samples:
        pad = np.zeros((n_samples - len(stereo), 2), dtype=np.float32)
        stereo = np.vstack([stereo, pad])
    else:
        stereo = stereo[:n_samples]

    # 2. Build sample-accurate speech mask from teaser_plan quotes
    # Account for cross-dissolve overlaps (~10 frames = 0.333s between quotes)
    duck_gain_db = under_speech_lufs - src_lufs
    swell_gain_db = swell_lufs - src_lufs

    # Start in swell state, duck during speech windows
    env_db = np.full(n_samples, swell_gain_db, dtype=np.float32)

    cursor = 0.0
    for idx, q in enumerate(quotes):
        dur = (q["mc_end_s"] - q["mc_start_s"]) + q.get("pre_pad_s", 0.16) + q.get("post_pad_s", 0.18)
        speech_s = cursor + q.get("pre_pad_s", 0.16)
        speech_e = cursor + dur - q.get("post_pad_s", 0.18)
        # Keep brief 0.45s opening swell on quote 0, and brief transition swells between quotes
        i0 = max(0, int(round((speech_s - 0.12) * sr)))
        i1 = min(n_samples, int(round((speech_e + 0.08) * sr)))
        if i1 > i0:
            env_db[i0:i1] = duck_gain_db

        # Advance cursor accounting for resolve crossfade overlap (~10f = 0.333s)
        overlap = (q.get("transition_frames", 10) / 30.0) if idx < len(quotes) - 1 else 0.0
        cursor += max(0.5, dur - overlap * 0.5)

    # Smooth the gain envelope with 280ms moving-average (zero clicks, musical pumping-free ride)
    win = int(0.28 * sr)
    kernel = np.ones(win, dtype=np.float32) / win
    smooth_db = np.convolve(np.pad(env_db, (win // 2, win - 1 - win // 2), mode="edge"), kernel, mode="valid")
    gain_lin = (10.0 ** (smooth_db / 20.0)).astype(np.float32)

    # Fade in & smooth musical fade out into Slot 3 Titraj
    fi = min(n_samples, int(round(fade_in_s * sr)))
    fo = min(n_samples, int(round(fade_out_s * sr)))
    if fi > 0:
        gain_lin[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32) ** 1.5
    if fo > 0:
        gain_lin[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32) ** 1.8

    out_stereo = stereo * gain_lin[:, None]

    # Soft peak safety limit at -1.5 dBTP (0.841)
    peak = float(np.max(np.abs(out_stereo)) + 1e-12)
    ceil_lin = 10.0 ** (-1.5 / 20.0)
    if peak > ceil_lin:
        out_stereo *= ceil_lin / peak

    # Write 48 kHz 24-bit Stereo WAV via ffmpeg
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "pipe:0",
            "-c:a", "pcm_s24le", str(out_wav),
        ],
        stdin=subprocess.PIPE,
    )
    proc.communicate(out_stereo.astype(np.float32).tobytes())
    if proc.returncode != 0:
        raise RuntimeError("FFmpeg WAV encode failed")

    final_lufs = measure_lufs(out_wav)
    print(f"Built Ducked Stereo Teaser Music: {out_wav}")
    print(f"  Duration: {total_dur_s:.3f}s | Integrated LUFS: {final_lufs:.2f} | Duck={under_speech_lufs} / Swell={swell_lufs} LUFS")


def main():
    ap = argparse.ArgumentParser(description="Build dynamically ducked Stereo Teaser Music WAV")
    ap.add_argument("--track", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--source-in", type=float, default=16.5)
    ap.add_argument("--duration", type=float, default=89.667)
    ap.add_argument("--under-lufs", type=float, default=-31.5)
    ap.add_argument("--swell-lufs", type=float, default=-21.5)
    args = ap.parse_args()
    build_ducked_teaser_music(
        args.track, args.plan, args.out,
        source_in_s=args.source_in,
        total_dur_s=args.duration,
        under_speech_lufs=args.under_lufs,
        swell_lufs=args.swell_lufs,
    )


if __name__ == "__main__":
    main()

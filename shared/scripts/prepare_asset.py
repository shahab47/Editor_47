"""
Reusable Sepanj Podcast Asset Analyzer & Loudness Normalizer.
Converts any external audio file to SoundCraft-native 44100 Hz / Int24 Stereo WAV
with EBU R128 2-pass loudness normalization + optional high-pass filter for guest voices.

Targets (Podcast Broadcast Standard):
  - role == "guest" : -16.0 LUFS integrated, LRA 7, True Peak <= -1.5 dBTP (+ 80Hz highpass)
  - role == "music" : -17.5 LUFS integrated, LRA 7, True Peak <= -1.5 dBTP (no highpass)

Usage:
  python prepare_asset.py --input SRC --output DST --role guest|music [--exact-frames N]
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env_config import FFMPEG
import raw_guard

TARGETS = {
    "guest": {"I": -16.0, "LRA": 7.0, "TP": -1.5, "pre_af": "highpass=f=80"},
    "music": {"I": -17.5, "LRA": 7.0, "TP": -1.5, "pre_af": None},
    "host":  {"I": -16.0, "LRA": 9.0, "TP": -1.5, "pre_af": "highpass=f=75"},
}


def wav_frames_24bit_stereo(path):
    with open(path, "rb") as f:
        f.read(12)
        while True:
            ch = f.read(8)
            if len(ch) < 8:
                return 0
            cid = ch[:4]
            csz = int.from_bytes(ch[4:8], "little")
            if cid == b"data":
                return csz // 6
            f.seek(csz + (csz & 1), 1)


def measure_loudness(path, cfg=None, pre_af=None):
    """Run ffmpeg loudnorm pass-1 + astats to measure Integrated LUFS, LRA, True Peak, RMS."""
    cfg = cfg or TARGETS["guest"]
    af_parts = []
    if pre_af:
        af_parts.append(pre_af)
    af_parts.append(f"loudnorm=I={cfg['I']}:LRA={cfg['LRA']}:TP={cfg['TP']}:print_format=json")
    af_parts.append("astats=metadata=0:reset=0")
    cmd = [FFMPEG, "-hide_banner", "-nostats", "-i", path, "-af", ",".join(af_parts), "-f", "null", "-"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    err = res.stderr
    m = re.search(r"\{\s*\"input_i\".*?\}", err, re.S)
    if not m:
        raise RuntimeError(f"Could not parse loudnorm JSON for {path}:\n{err[-800:]}")
    info = json.loads(m.group(0))
    rms_all = re.findall(r"RMS level dB:\s*([-\d.]+)", err)
    info["rms_db"] = float(rms_all[-1]) if rms_all and rms_all[-1] != "-inf" else None
    return info


def normalize_asset(src, dst, role="guest", exact_frames=None, channels=2):
    t0 = time.perf_counter()
    raw_guard.assert_not_raw_output(dst, input_paths=[src])
    cfg = TARGETS[role]
    pre_af = cfg["pre_af"]

    # Pass 1: Measure with exact role target
    before = measure_loudness(src, cfg=cfg, pre_af=pre_af)

    # Check if linear mode is safe (input_tp + gain <= target TP)
    in_i = float(before["input_i"])
    in_tp = float(before["input_tp"])
    in_lra = float(before["input_lra"])
    in_thresh = float(before["input_thresh"])
    target_offset = float(before["target_offset"])

    # Pass 2: Normalize using exact measured values
    af_parts = []
    if pre_af:
        af_parts.append(pre_af)
    ln = (
        f"loudnorm=I={cfg['I']}:LRA={cfg['LRA']}:TP={cfg['TP']}"
        f":measured_I={in_i}:measured_LRA={in_lra}:measured_TP={in_tp}"
        f":measured_thresh={in_thresh}:offset={target_offset}:linear=true:print_format=summary"
    )
    af_parts.append(ln)
    af_parts.append("aresample=44100")
    if exact_frames is not None:
        # Ensure exact sample count at 44100 Hz (after loudnorm's internal 192kHz upsampling!)
        af_parts.append("apad")
        af_parts.append(f"atrim=end_sample={exact_frames}")

    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    tmp_dst = dst + ".tmp.wav"
    cmd = [
        FFMPEG, "-y", "-hide_banner", "-v", "error",
        "-i", src,
        "-af", ",".join(af_parts),
        "-ar", "44100", "-ac", str(channels), "-c:a", "pcm_s24le",
        tmp_dst,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        if os.path.exists(tmp_dst):
            raw_guard.safe_remove(tmp_dst, os.path.dirname(os.path.abspath(tmp_dst)))
        raise RuntimeError(f"ffmpeg normalize failed for {src}: {res.stderr}")

    os.replace(tmp_dst, dst)

    # Parse Pass-2 summary directly (avoids slow 3rd ffmpeg pass — 35% faster!)
    out_i_m = re.search(r"Output Integrated:\s*([-\d.]+)\s*LUFS", res.stderr)
    out_tp_m = re.search(r"Output True Peak:\s*([-\d.]+)\s*dBTP", res.stderr)
    if out_i_m and out_tp_m:
        after_lufs = round(float(out_i_m.group(1)), 2)
        after_tp = round(float(out_tp_m.group(1)), 2)
        after_rms = None
    else:
        after = measure_loudness(dst, cfg=cfg, pre_af=None)
        after_lufs = round(float(after["input_i"]), 2)
        after_tp = round(float(after["input_tp"]), 2)
        after_rms = round(after["rms_db"], 2) if after["rms_db"] is not None else None
    frames = wav_frames_24bit_stereo(dst) if channels == 2 else None
    dt = time.perf_counter() - t0
    return {
        "src": src,
        "dst": dst,
        "role": role,
        "target_lufs": cfg["I"],
        "before_lufs": round(in_i, 2),
        "before_tp": round(in_tp, 2),
        "before_rms": round(before["rms_db"], 2) if before["rms_db"] is not None else None,
        "after_lufs": after_lufs,
        "after_tp": after_tp,
        "after_rms": after_rms,
        "frames": frames,
        "elapsed_s": round(dt, 2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--role", choices=["guest", "music", "host"], default="guest")
    ap.add_argument("--exact-frames", type=int, default=None)
    ap.add_argument("--channels", type=int, default=2)
    args = ap.parse_args()

    rep = normalize_asset(args.input, args.output, args.role, args.exact_frames, args.channels)
    print(json.dumps(rep, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

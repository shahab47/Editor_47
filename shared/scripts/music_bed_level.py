"""
Zero-Token Music & Music-Bed Level Calculator (`music_bed_level.py` v1.0).
Applies to ALL Editor_47 audio/podcast projects (Bistoori, Bistoori Plus, Sepanj, etc.).

In ONE fast FFmpeg pass (~0.15-0.25s, 0 LLM tokens) on the exact active slice `[start..end]`,
computes:
  - Channel count & `stereo_ok` (enforces Stereo Music Imaging rule: music must be 2ch stereo!)
  - Integrated LUFS & True Peak (`ebur128=peak=true`)
  - Steady-state overall RMS dBFS (`astats`)
  - Exact non-destructive SoundCraft `clip.gain` (`static_gain_db` and `sidechain_pre_gain_db`)
    calibrated against the broadcast/podcast targets in `shared/docs/audio_standards.md`:
      * standalone : -17.5 LUFS (music between guests / no speech)
      * sparse     : -32.0 LUFS under speech (-16 LU below -16 LUFS dialogue; RMS ~ -34 dBFS)
      * standard   : -34.0 LUFS under speech (-18 LU below -16 LUFS dialogue; RMS ~ -36 dBFS; outro beds)
      * dense      : -37.0 LUFS under speech (-21 LU below -16 LUFS dialogue; RMS ~ -39 dBFS; busy/rhythmic)

Usage:
  python shared/scripts/music_bed_level.py --file "<song.mp3>" [--start 0] [--end 90] \
      --mode sparse|standard|dense|standalone [--sidechain-duck-db 5.0] [--json]
  python shared/scripts/music_bed_level.py --selftest
"""
import argparse
import array
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from env_config import FFMPEG  # noqa: E402
except ImportError:
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

SPEECH_ANCHOR_LUFS = -16.0
TRUE_PEAK_CEILING_DBFS = -1.0

# Target integrated LUFS & steady-state RMS reference for each music role (relative to -16.0 LUFS dialogue)
MODE_SPECS = {
    "standalone": {
        "target_lufs": -17.5,
        "lufs_range": (-18.5, -16.5),
        "rms_range": (-21.0, -19.0),
        "desc": "Standalone music / interlude (no speech)",
    },
    "sparse": {
        "target_lufs": -32.0,
        "lufs_range": (-34.0, -30.0),
        "rms_range": (-36.0, -32.0),
        "desc": "Sparse calm instrumental bed under speech (solo kamancheh/piano/tar/pad)",
    },
    "standard": {
        "target_lufs": -34.0,
        "lufs_range": (-36.0, -34.0),
        "rms_range": (-38.0, -36.0),
        "desc": "Standard music bed / outro bed under speech (e.g. MusicAromBistori)",
    },
    "dense": {
        "target_lufs": -37.0,
        "lufs_range": (-38.0, -36.0),
        "rms_range": (-40.0, -38.0),
        "desc": "Dense / rhythmic / mid-heavy bed under speech (requires 1.5-4kHz sidechain + HPF)",
    },
}


def _ffprobe_bin():
    d, n = os.path.split(FFMPEG)
    cand = os.path.join(d, n.replace("ffmpeg", "ffprobe").replace("FFMPEG", "ffprobe"))
    return cand if os.path.exists(cand) else (shutil.which("ffprobe") or "ffprobe")


def probe_stream(path):
    out = subprocess.check_output(
        [_ffprobe_bin(), "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=channels,sample_rate:format=duration", "-of", "json", path],
        stderr=subprocess.DEVNULL, text=True,
    )
    data = json.loads(out)
    st = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}
    return {
        "channels": int(st.get("channels", 2)),
        "sample_rate": int(st.get("sample_rate", 44100)),
        "duration_s": round(float(fmt.get("duration", 0.0)), 3),
    }


def analyze_music_bed(
    path,
    start_s=None,
    end_s=None,
    mode="standard",
    dialogue_lufs=SPEECH_ANCHOR_LUFS,
    sidechain_duck_db=0.0,
    peak_ceiling_dbfs=TRUE_PEAK_CEILING_DBFS,
):
    """Measure active slice LUFS/RMS/Peak in a single FFmpeg pass and compute exact clip.gain."""
    if mode not in MODE_SPECS:
        raise ValueError(f"Unknown mode '{mode}'. Choose from: {list(MODE_SPECS)}")
    ap = os.path.abspath(path)
    info = probe_stream(ap)

    cmd = [FFMPEG, "-hide_banner", "-nostats"]
    if start_s is not None and float(start_s) > 0:
        cmd += ["-ss", f"{float(start_s):.3f}"]
    if end_s is not None and float(end_s) > 0:
        cmd += ["-to", f"{float(end_s):.3f}"]
    cmd += ["-i", ap, "-af", "ebur128=peak=true,astats=metadata=0:reset=0", "-f", "null", "-"]

    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed on {ap}:\n{res.stderr[-800:]}")
    txt = res.stderr

    m_i = re.findall(r"I:\s*([-\d.]+)\s*LUFS", txt)
    m_p = re.findall(r"Peak:\s*([-\d.]+)\s*dBFS", txt)
    # Grab the final Overall RMS level dB block from astats
    overall_idx = txt.rfind("Overall")
    tail = txt[overall_idx:] if overall_idx >= 0 else txt
    m_rms = re.findall(r"RMS level dB:\s*([-\d.]+)", tail)

    if not m_i:
        raise RuntimeError(f"Could not parse ebur128 Integrated LUFS for {ap}")
    meas_lufs = float(m_i[-1])
    meas_peak = float(m_p[-1]) if m_p else -1.0
    meas_rms = float(m_rms[-1]) if m_rms else round(meas_lufs - 2.0, 2)

    spec = MODE_SPECS[mode]
    # Shift target automatically if caller uses a non-default dialogue anchor (e.g. -23 LUFS EBU broadcast)
    anchor_shift = float(dialogue_lufs) - SPEECH_ANCHOR_LUFS
    target_lufs = round(spec["target_lufs"] + anchor_shift, 2)
    static_gain = round(target_lufs - meas_lufs, 2)

    # Guard against exceeding true peak ceiling
    peak_limited = False
    max_safe_gain = round(float(peak_ceiling_dbfs) - meas_peak, 2)
    if static_gain > max_safe_gain:
        static_gain = max_safe_gain
        peak_limited = True

    duck = max(0.0, float(sidechain_duck_db))
    pre_sc_gain = round(min(target_lufs + duck - meas_lufs, max_safe_gain), 2)

    recommended_gain = pre_sc_gain if duck > 0 else static_gain
    expected_under_speech_lufs = round(meas_lufs + recommended_gain - duck, 2)
    expected_in_pause_lufs = round(meas_lufs + recommended_gain, 2)
    expected_under_speech_rms = round(meas_rms + recommended_gain - duck, 2)
    snr_db = round(float(dialogue_lufs) - expected_under_speech_lufs, 2)

    stereo_ok = info["channels"] >= 2
    warnings = []
    if not stereo_ok:
        warnings.append(
            f"Music file '{os.path.basename(ap)}' has {info['channels']} channel(s) — "
            "Editor_47 Stereo Music rule prefers true 2ch Stereo music to preserve stereo imaging!"
        )
    if peak_limited:
        warnings.append(f"Gain clamped by true-peak ceiling ({peak_ceiling_dbfs} dBFS).")

    return {
        "file": os.path.basename(ap),
        "path": ap,
        "mode": mode,
        "mode_desc": spec["desc"],
        "channels": info["channels"],
        "stereo_ok": stereo_ok,
        "duration_s": info["duration_s"],
        "slice_start_s": float(start_s) if start_s is not None else 0.0,
        "slice_end_s": float(end_s) if end_s is not None else info["duration_s"],
        "dialogue_anchor_lufs": float(dialogue_lufs),
        "measured_lufs": round(meas_lufs, 2),
        "measured_rms_dbfs": round(meas_rms, 2),
        "measured_true_peak_dbfs": round(meas_peak, 2),
        "target_under_speech_lufs": target_lufs,
        "sidechain_duck_db": duck,
        "static_gain_db": static_gain,
        "sidechain_pre_gain_db": pre_sc_gain,
        "recommended_gain_db": recommended_gain,
        "expected_under_speech_lufs": expected_under_speech_lufs,
        "expected_in_pause_lufs": expected_in_pause_lufs,
        "expected_under_speech_rms_dbfs": expected_under_speech_rms,
        "dialogue_to_bed_snr_db": snr_db,
        "warnings": warnings,
    }


def _selftest():
    """Verify stereo/mono detection and exact LUFS/RMS gain math on synthetic WAVs."""
    tmp = tempfile.mkdtemp(prefix="music_bed_level_selftest_")
    try:
        sr = 44100
        n = sr * 2  # 2 seconds so BS.1770 integrated gating has plenty of blocks
        # Create a 2ch stereo 440Hz/550Hz sine pad at ~-15 dBFS RMS
        stereo_samples = []
        mono_samples = []
        for i in range(n):
            l_val = int(8000 * math.sin(2 * math.pi * 440 * i / sr))
            r_val = int(8000 * math.sin(2 * math.pi * 550 * i / sr))
            stereo_samples.extend([l_val, r_val])
            mono_samples.append(l_val)

        p_st = os.path.join(tmp, "stereo_bed.wav")
        with wave.open(p_st, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(array.array("h", stereo_samples).tobytes())

        p_mo = os.path.join(tmp, "mono_music.wav")
        with wave.open(p_mo, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(array.array("h", mono_samples).tobytes())

        r_std = analyze_music_bed(p_st, mode="standard")
        assert r_std["stereo_ok"] is True, r_std
        assert abs(r_std["expected_under_speech_lufs"] - (-34.0)) <= 0.2, r_std
        assert abs(r_std["dialogue_to_bed_snr_db"] - 18.0) <= 0.2, r_std

        r_sc = analyze_music_bed(p_st, mode="sparse", sidechain_duck_db=5.0)
        assert abs(r_sc["expected_under_speech_lufs"] - (-32.0)) <= 0.2, r_sc
        assert abs(r_sc["expected_in_pause_lufs"] - (-27.0)) <= 0.2, r_sc

        r_solo = analyze_music_bed(p_st, mode="standalone")
        assert abs(r_solo["expected_under_speech_lufs"] - (-17.5)) <= 0.2, r_solo

        r_mono = analyze_music_bed(p_mo, mode="standard")
        assert r_mono["stereo_ok"] is False and len(r_mono["warnings"]) >= 1, r_mono

        print("MUSIC_BED_LEVEL SELFTEST: OK (4/4 cases passed)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Zero-Token Music & Music-Bed Level Calculator (Editor_47)")
    ap.add_argument("--file", default=None, help="Path to music audio file")
    ap.add_argument("--start", type=float, default=None, help="Active cut start (seconds)")
    ap.add_argument("--end", type=float, default=None, help="Active cut end (seconds)")
    ap.add_argument("--mode", choices=list(MODE_SPECS), default="standard",
                    help="Music role: standalone (-17.5), sparse (-32), standard (-34), dense (-37)")
    ap.add_argument("--dialogue-lufs", type=float, default=SPEECH_ANCHOR_LUFS,
                    help="Dialogue anchor loudness in LUFS (default: -16.0)")
    ap.add_argument("--sidechain-duck-db", type=float, default=0.0,
                    help="Expected active multiband sidechain reduction in dB (e.g. 5.0 for Pro-MB)")
    ap.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()
    if not args.file:
        ap.error("--file is required unless --selftest is given")

    res = analyze_music_bed(
        args.file,
        start_s=args.start,
        end_s=args.end,
        mode=args.mode,
        dialogue_lufs=args.dialogue_lufs,
        sidechain_duck_db=args.sidechain_duck_db,
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        st_tag = "STEREO OK" if res["stereo_ok"] else f"WARN: {res['channels']}ch MONO"
        print(f"FILE: {res['file']} [{res['slice_start_s']:.2f}..{res['slice_end_s']:.2f}s] | {st_tag}")
        print(f"  Mode:        {res['mode']} ({res['mode_desc']})")
        print(f"  Raw active:  I = {res['measured_lufs']:+.2f} LUFS | RMS = {res['measured_rms_dbfs']:+.2f} dBFS | Peak = {res['measured_true_peak_dbfs']:+.2f} dBFS")
        print(f"  Apply gain:  clip.gain = {res['recommended_gain_db']:+.2f} dB"
              + (f"  (static without SC: {res['static_gain_db']:+.2f} dB)" if res["sidechain_duck_db"] > 0 else ""))
        print(f"  Result:      Under speech = {res['expected_under_speech_lufs']:+.2f} LUFS / {res['expected_under_speech_rms_dbfs']:+.2f} dBFS RMS "
              f"(SNR = {res['dialogue_to_bed_snr_db']:+.1f} dB vs {res['dialogue_anchor_lufs']:+.1f} LUFS dialogue)"
              + (f" | In pauses = {res['expected_in_pause_lufs']:+.2f} LUFS" if res["sidechain_duck_db"] > 0 else ""))
        for w in res["warnings"]:
            print(f"  WARNING:     {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

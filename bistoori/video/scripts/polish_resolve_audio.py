#!/usr/bin/env python3
"""
polish_resolve_audio.py — Non-Destructive Broadcast Audio Restoration & Loudness/RMS Calibration
for Bistoori Video episodes in DaVinci Resolve Studio.

Target Broadcast / YouTube Video-Podcast Standards:
  - Integrated / Dialogue-Gated Loudness: -15.5 +/- 0.5 LUFS  (YouTube -14 / Podcast -16 universal sweet spot)
  - Active Speech RMS (voiced frames):    -16.5 +/- 1.0 dBFS
  - Host <-> Guest Parity Delta:          <= +/- 0.8 LU (and <= +/- 1.0 dB RMS)
  - Loudness Range (LRA):                 4.0 - 7.0 LU
  - True Peak Ceiling:                    <= -1.5 dBTP
  - Noise Floor (room/pauses):            <= -60 dBFS

Signal Chain (100% Non-Destructive inside Resolve Studio):
  1. Track-level GPU Neural Engine Voice Isolation (De-Reverb + De-Noise BEFORE Dynamics)
     - A4 (Host):  calibrated amount (e.g., 60-72%) to strip boxy room reverb & ambient noise
     - A5 (Guest): calibrated amount (e.g., 30-42%) to strip subtle room/lav floor cleanly
  2. Clip-level Native Fairlight AudioDialogueLeveler (ReduceLoud + LiftSoft, BackgroundReduction=False)
  3. Relative-preserving calibrated AudioVolume / OutputGain so Host & Guest lock tightly to -15.5 LUFS
  4. Built-in Closed-Loop Deliver-WAV Render Verification (measures real rendered Resolve output!)
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

os.environ["RESOLVE_SCRIPT_API"] = r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting"
os.environ["RESOLVE_SCRIPT_LIB"] = r"D:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll"
sys.path.insert(0, os.path.join(os.environ["RESOLVE_SCRIPT_API"], "Modules"))
import DaVinciResolveScript as dvr


def analyze_wav_segment(wav_path: Path, t0: float, t1: float, label: str) -> dict:
    """Measure Integrated LUFS, LRA, True Peak (ebur128) + Active Speech RMS & Noise Floor (numpy)."""
    tmp_seg = wav_path.with_name(f"{wav_path.stem}_{label}.wav")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}",
            "-i", str(wav_path),
            "-ar", "48000", "-ac", "1", "-c:a", "pcm_f32le",
            str(tmp_seg),
        ],
        check=True,
    )
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(tmp_seg), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    lufs = lra = tp = None
    in_summary = False
    for line in res.stderr.splitlines():
        if "Summary:" in line:
            in_summary = True
        if not in_summary:
            continue
        s = line.strip()
        if s.startswith("I:") and "LUFS" in s:
            lufs = float(s.split("I:")[1].strip().split()[0])
        elif s.startswith("LRA:") and "LU" in s:
            lra = float(s.split("LRA:")[1].strip().split()[0])
        elif s.startswith("Peak:") and "dBFS" in s:
            tp = float(s.split("Peak:")[1].strip().split()[0])

    # Load float32 mono samples for Active Speech RMS & Noise Floor
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(tmp_seg), "-f", "f32le", "-acodec", "pcm_f32le", "-ar", "48000", "-ac", "1", "pipe:1"]
    )
    x = np.frombuffer(raw, dtype=np.float32)
    win = 4800  # 100 ms frames
    n_win = len(x) // win
    frames = x[: n_win * win].reshape(n_win, win)
    frame_rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    frame_db = 20.0 * np.log10(frame_rms)
    active = frame_rms[frame_db > -38.0]
    active_rms_db = float(20.0 * np.log10(np.sqrt(np.mean(active ** 2)) + 1e-12)) if len(active) else -99.0
    noise_floor_db = float(np.percentile(frame_db, 10)) if len(frame_db) else -99.0
    peak_db = float(20.0 * np.log10(np.max(np.abs(x)) + 1e-12)) if len(x) else -99.0
    return {
        "label": label,
        "duration_s": round(t1 - t0, 2),
        "integrated_lufs": round(lufs, 2) if lufs is not None else None,
        "active_rms_dbfs": round(active_rms_db, 2),
        "lra_lu": round(lra, 2) if lra is not None else None,
        "true_peak_dbtp": round(tp, 2) if tp is not None else round(peak_db, 2),
        "noise_floor_p10_dbfs": round(noise_floor_db, 2),
        "seg_wav": str(tmp_seg),
    }


def render_verify_wav(resolve, proj, out_dir: Path, custom_name: str, mark_in: int, mark_out: int) -> Path:
    """Render an audio-only 48kHz 24-bit WAV/LPCM slice directly from DaVinci Resolve Deliver API."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob(f"{custom_name}.*"):
        try:
            old.unlink()
        except OSError:
            pass

    resolve.OpenPage("deliver")
    time.sleep(0.5)
    proj.DeleteAllRenderJobs()
    proj.LoadRenderPreset("Audio Only")
    time.sleep(0.2)
    ok = proj.SetRenderSettings({
        "SelectAllFrames": False,
        "MarkIn": int(mark_in),
        "MarkOut": int(mark_out),
        "TargetDir": str(out_dir),
        "CustomName": custom_name,
        "ExportVideo": False,
        "ExportAudio": True,
        "AudioCodec": "LinearPCM",
        "AudioBitDepth": 24,
        "AudioSampleRate": 48000,
    })
    job_id = proj.AddRenderJob()
    if not job_id:
        raise RuntimeError(f"Failed to add Resolve Audio-Only render job (SetRenderSettings={ok})")
    started = proj.StartRendering([job_id])
    if not started:
        proj.StartRendering()
    time.sleep(0.6)
    t0 = time.time()
    while proj.IsRenderingInProgress():
        time.sleep(0.4)
        if time.time() - t0 > 180:
            raise TimeoutError("Resolve audio verification render timed out")
    time.sleep(0.5)
    cands = sorted(
        [p for p in out_dir.glob(f"{custom_name}*") if p.suffix.lower() in (".wav", ".mov", ".mp4", ".m4a", ".aif")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not cands:
        st = proj.GetRenderJobStatus(job_id)
        raise FileNotFoundError(f"No audio render found in {out_dir} for {custom_name} (status={st})")
    return cands[0]


def apply_audio_chain(
    tl,
    host_track: int,
    guest_track: int,
    host_vi_amount: int,
    guest_vi_amount: int,
    host_gain_delta_db: float,
    guest_gain_delta_db: float,
    host_dl_out_db: float,
    guest_dl_out_db: float,
    enable_dialogue_leveler: bool = True,
    base_vol_cache: Path | None = None,
) -> dict:
    """Apply non-destructive Voice Isolation + Dialogue Leveler + calibrated gain on A4 & A5.
    Stores original per-item AudioVolume in base_vol_cache on first run so re-tuning is idempotent!"""
    a4 = tl.GetItemListInTrack("audio", host_track) or []
    a5 = tl.GetItemListInTrack("audio", guest_track) or []

    # Cache or load baseline per-clip AudioVolume (by track + start frame) for 100% idempotent tuning
    cache_data = {}
    if base_vol_cache and base_vol_cache.exists():
        cache_data = json.loads(base_vol_cache.read_text(encoding="utf-8"))
    else:
        for tr_name, items in [("host", a4), ("guest", a5)]:
            cache_data[tr_name] = {
                str(it.GetStart()): float(it.GetProperty("AudioVolume") or 0.0)
                for it in items
            }
        if base_vol_cache:
            base_vol_cache.parent.mkdir(parents=True, exist_ok=True)
            base_vol_cache.write_text(json.dumps(cache_data, indent=2), encoding="utf-8")

    # 1. Track-level Neural Engine Voice Isolation (De-Reverb + De-Noise)
    ok_h_vi = tl.SetVoiceIsolationState(host_track, {"isEnabled": host_vi_amount > 0, "amount": int(host_vi_amount)})
    ok_g_vi = tl.SetVoiceIsolationState(guest_track, {"isEnabled": guest_vi_amount > 0, "amount": int(guest_vi_amount)})

    # 2. Clip-level AudioVolume + DialogueLeveler (ensure clip-level VoiceIsolation is OFF to prevent double-processing)
    stats = {"host_updated": 0, "guest_updated": 0, "host_vi_set": ok_h_vi, "guest_vi_set": ok_g_vi}
    for tr_name, items, delta_db, dl_out_db, key_cnt in [
        ("host", a4, host_gain_delta_db, host_dl_out_db, "host_updated"),
        ("guest", a5, guest_gain_delta_db, guest_dl_out_db, "guest_updated"),
    ]:
        base_map = cache_data.get(tr_name, {})
        for it in items:
            base_v = base_map.get(str(it.GetStart()), float(it.GetProperty("AudioVolume") or 0.0))
            new_v = round(base_v + delta_db, 2)
            it.SetProperty("AudioVolume", new_v)
            it.SetProperty("AudioVoiceIsolationEnabled", False)
            it.SetProperty("AudioDialogueLevelerEnabled", bool(enable_dialogue_leveler))
            if enable_dialogue_leveler:
                it.SetProperty("AudioDialogueLevelerReduceLoudDialogue", True)
                it.SetProperty("AudioDialogueLevelerLiftSoftDialogue", True)
                it.SetProperty("AudioDialogueLevelerBackgroundReduction", False)
                it.SetProperty("AudioDialogueLevelerOutputGain", float(dl_out_db))
            stats[key_cnt] += 1
    return stats


def main():
    ap = argparse.ArgumentParser(description="Non-destructive Resolve Studio Audio Restoration & Loudness Calibration")
    ap.add_argument("--host-track", type=int, default=4)
    ap.add_argument("--guest-track", type=int, default=5)
    ap.add_argument("--host-vi", type=int, default=68, help="Host track Voice Isolation amount (0-100)")
    ap.add_argument("--guest-vi", type=int, default=38, help="Guest track Voice Isolation amount (0-100)")
    ap.add_argument("--host-vol-delta", type=float, default=3.2, help="Host relative AudioVolume shift (dB)")
    ap.add_argument("--guest-vol-delta", type=float, default=2.2, help="Guest relative AudioVolume shift (dB)")
    ap.add_argument("--host-dl-out", type=float, default=0.0, help="Host DialogueLeveler OutputGain (dB)")
    ap.add_argument("--guest-dl-out", type=float, default=0.0, help="Guest DialogueLeveler OutputGain (dB)")
    ap.add_argument("--no-dl", action="store_true", help="Disable DialogueLeveler")
    ap.add_argument("--capture-before", action="store_true", help="Render BEFORE baseline WAV first")
    ap.add_argument("--verify-dir", type=Path, required=True)
    ap.add_argument("--tag", default="pass1")
    ap.add_argument("--mark-in", type=int, default=4380, help="Verification window start frame (after Titraj L-cut tail)")
    ap.add_argument("--mark-out", type=int, default=5955, help="Verification window end frame (end of Guest opening reply)")
    ap.add_argument("--host-slice", default="0.5,32.5", help="Host solo slice t0,t1 in seconds relative to mark-in")
    ap.add_argument("--guest-slice", default="33.8,52.0", help="Guest solo slice t0,t1 in seconds relative to mark-in")
    args = ap.parse_args()

    resolve = dvr.scriptapp("Resolve")
    pm = resolve.GetProjectManager()
    proj = pm.GetCurrentProject()
    tl = proj.GetCurrentTimeline()
    print(f"Connected: {proj.GetName()} | {tl.GetName()}")

    ht0, ht1 = [float(x) for x in args.host_slice.split(",")]
    gt0, gt1 = [float(x) for x in args.guest_slice.split(",")]
    cache_path = args.verify_dir / "base_audio_volumes.json"

    report = {"tag": args.tag, "params": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()}}

    if args.capture_before:
        print("Rendering BEFORE baseline WAV...")
        before_wav = render_verify_wav(resolve, proj, args.verify_dir, "audio_verify_before", args.mark_in, args.mark_out)
        report["before"] = {
            "wav": str(before_wav),
            "host": analyze_wav_segment(before_wav, ht0, ht1, "host"),
            "guest": analyze_wav_segment(before_wav, gt0, gt1, "guest"),
        }
        print("BEFORE Host :", report["before"]["host"])
        print("BEFORE Guest:", report["before"]["guest"])

    print(f"Applying Audio Restoration ({args.tag}): Host VI={args.host_vi}% dVol={args.host_vol_delta:+.2f} dDL={args.host_dl_out:+.2f} | Guest VI={args.guest_vi}% dVol={args.guest_vol_delta:+.2f} dDL={args.guest_dl_out:+.2f}")
    apply_stats = apply_audio_chain(
        tl,
        host_track=args.host_track,
        guest_track=args.guest_track,
        host_vi_amount=args.host_vi,
        guest_vi_amount=args.guest_vi,
        host_gain_delta_db=args.host_vol_delta,
        guest_gain_delta_db=args.guest_vol_delta,
        host_dl_out_db=args.host_dl_out,
        guest_dl_out_db=args.guest_dl_out,
        enable_dialogue_leveler=not args.no_dl,
        base_vol_cache=cache_path,
    )
    report["apply_stats"] = apply_stats
    print("Apply stats:", apply_stats)

    print(f"Rendering AFTER ({args.tag}) verification WAV...")
    after_wav = render_verify_wav(resolve, proj, args.verify_dir, f"audio_verify_{args.tag}", args.mark_in, args.mark_out)
    host_m = analyze_wav_segment(after_wav, ht0, ht1, "host")
    guest_m = analyze_wav_segment(after_wav, gt0, gt1, "guest")
    comb_m = analyze_wav_segment(after_wav, ht0, gt1, "combined")
    delta_lufs = round((host_m["integrated_lufs"] or 0) - (guest_m["integrated_lufs"] or 0), 2)
    delta_rms = round(host_m["active_rms_dbfs"] - guest_m["active_rms_dbfs"], 2)

    report["after"] = {
        "wav": str(after_wav),
        "host": host_m,
        "guest": guest_m,
        "combined": comb_m,
        "host_minus_guest_lufs": delta_lufs,
        "host_minus_guest_rms_db": delta_rms,
    }
    out_json = args.verify_dir / f"audio_report_{args.tag}.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== VERIFICATION SUMMARY ===")
    print(f"  HOST  : {host_m['integrated_lufs']} LUFS | Active RMS: {host_m['active_rms_dbfs']} dBFS | LRA: {host_m['lra_lu']} LU | TP: {host_m['true_peak_dbtp']} dBTP | Floor: {host_m['noise_floor_p10_dbfs']} dBFS")
    print(f"  GUEST : {guest_m['integrated_lufs']} LUFS | Active RMS: {guest_m['active_rms_dbfs']} dBFS | LRA: {guest_m['lra_lu']} LU | TP: {guest_m['true_peak_dbtp']} dBTP | Floor: {guest_m['noise_floor_p10_dbfs']} dBFS")
    print(f"  DELTA : LUFS={delta_lufs:+.2f} LU | RMS={delta_rms:+.2f} dB")
    print(f"  Report: {out_json}")

    # Return cleanly to edit page
    resolve.OpenPage("edit")


if __name__ == "__main__":
    main()

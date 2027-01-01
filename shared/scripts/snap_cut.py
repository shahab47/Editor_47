"""
Zero-Token Cut Boundary Snapper & Clipped-Syllable Detector (`snap_cut.py` v1.0).
Applies to ALL Editor_47 audio/podcast projects (Bistoori, Bistoori Plus, Sepanj, Reels).

Prevents the slow, token-heavy loop of "cut -> listen -> oh 80ms clipped -> recut -> re-listen":
  - Analyzes a tight +-window around proposed `start_s` / `end_s` at 20ms RMS resolution (~0.04s via FFmpeg).
  - Detects when a proposed cut lands inside active speech (`edge_db > speech_db` -> `EDGE_CLIP_RISK`).
  - Automatically snaps `start_s` to the nearest clean silence valley just BEFORE speech onset
    (preserving weak Persian consonants like ح/س/ش/ت) and snaps `end_s` cleanly into the silence valley
    just AFTER speech decay (preserving trailing consonants like ک/ت/د).

Usage:
  python shared/scripts/snap_cut.py --file "<audio>" --start 236.24 --end 244.50 [--channel auto|L|R] [--json]
  python shared/scripts/snap_cut.py --batch-json "<regions.json>" [--json]
  python shared/scripts/snap_cut.py --selftest
"""
import argparse
import array
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from env_config import FFMPEG  # noqa: E402
except ImportError:
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

DEFAULT_WINDOW_S = 0.65
DEFAULT_STEP_MS = 20
DEFAULT_SR = 16000


def _ffprobe_bin():
    d, n = os.path.split(FFMPEG)
    cand = os.path.join(d, n.replace("ffmpeg", "ffprobe").replace("FFMPEG", "ffprobe"))
    return cand if os.path.exists(cand) else (shutil.which("ffprobe") or "ffprobe")


def _probe_info(path):
    out = subprocess.check_output(
        [_ffprobe_bin(), "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=channels:format=duration", "-of", "json", path],
        stderr=subprocess.DEVNULL, text=True,
    )
    d = json.loads(out)
    ch = int(((d.get("streams") or [{}])[0]).get("channels", 1))
    dur = float((d.get("format") or {}).get("duration", 0.0))
    return ch, dur


def _decode_rms_envelope(path, t0, t1, channel="auto", step_ms=DEFAULT_STEP_MS, sr=DEFAULT_SR):
    """Return list of (time_s, rms_db, zcr) frames across [t0..t1] using speech bandpass (280..3600Hz) in ~0.04s."""
    t0 = max(0.0, float(t0))
    t1 = max(t0 + 0.05, float(t1))
    ch, _ = _probe_info(path)
    cmd = [FFMPEG, "-hide_banner", "-v", "error", "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}", "-i", path]
    af_parts = []
    if channel == "L" and ch >= 2:
        af_parts.append("pan=mono|c0=c0")
    elif channel == "R" and ch >= 2:
        af_parts.append("pan=mono|c0=c1")
    # Speech bandpass strips low rumble/street hum so quiet Persian consonants stand out cleanly!
    af_parts.append("highpass=f=280,lowpass=f=3600")
    cmd += ["-af", ",".join(af_parts), "-ar", str(sr), "-ac", "1", "-f", "s16le", "-"]
    raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    n_smp = len(raw) // 2
    if n_smp == 0:
        return []
    samples = struct.unpack(f"<{n_smp}h", raw)
    step = max(1, int(sr * step_ms / 1000.0))
    frames = []
    for i in range(0, n_smp, step):
        seg = samples[i:i + step]
        if not seg:
            continue
        rms = math.sqrt(sum(s * s for s in seg) / len(seg)) / 32768.0
        db = 20.0 * math.log10(max(rms, 1e-6))
        # Zero-crossing rate detects unvoiced Persian fricatives/plosives (ح/س/ش/ف/ت/ک) even at low RMS!
        zc = sum(1 for a, b in zip(seg, seg[1:]) if (a >= 0) != (b >= 0))
        zcr = zc / max(len(seg) - 1, 1)
        frames.append((round(t0 + i / float(sr), 4), round(db, 2), round(zcr, 4)))
    return frames


def _adaptive_thresholds(frames):
    """Estimate local speech peak, silence valley, and noise floor so quiet (-35 LUFS) & noisy recordings both work."""
    dbs = sorted(db for _, db, _ in frames)
    if not dbs:
        return -45.0, -35.0, -60.0
    p90 = dbs[min(len(dbs) - 1, int(0.90 * len(dbs)))]
    p15 = dbs[int(0.15 * len(dbs))]
    speech_db = max(p15 + 6.0, min(-22.0, p90 - 15.0))
    valley_db = max(p15 + 3.0, min(-34.0, p90 - 25.0))
    return round(valley_db, 2), round(speech_db, 2), round(p15, 2)


def _is_active(frame, valley_db, speech_db, floor_db=-60.0):
    """True if frame carries voiced speech OR an unvoiced high-ZCR consonant (س/ش/ح/ف/ت/ک) above noise floor."""
    _, db, zcr = frame
    if db > speech_db:
        return True
    # High-ZCR unvoiced Persian fricatives/plosives can sit up to ~6 dB below voiced valley_db
    # while staying clearly (>= 6 dB) above the local room/hiss noise floor.
    fricative_db = max(floor_db + 6.0, valley_db - 6.0, -48.0)
    return db > fricative_db and zcr >= 0.16


def snap_edge(path, edge_s, side="start", channel="auto", window_s=DEFAULT_WINDOW_S, step_ms=DEFAULT_STEP_MS, pad_ms=30.0):
    """Snap a single start/end boundary to the cleanest nearby silence valley."""
    ap = os.path.abspath(path)
    _, dur = _probe_info(ap)
    edge_s = max(0.0, min(dur, float(edge_s)))
    w0 = max(0.0, edge_s - window_s)
    w1 = min(dur, edge_s + window_s)
    frames = _decode_rms_envelope(ap, w0, w1, channel=channel, step_ms=step_ms)
    if not frames:
        return {
            "orig_s": round(edge_s, 3), "snapped_s": round(edge_s, 3),
            "moved_ms": 0.0, "edge_db": -90.0, "clip_risk": False, "status": "EMPTY",
        }

    valley_db, speech_db, floor_db = _adaptive_thresholds(frames)
    # Find frame index closest to edge_s
    idx = min(range(len(frames)), key=lambda i: abs(frames[i][0] - edge_s))
    edge_db = frames[idx][1]
    edge_zcr = frames[idx][2]
    local_max_db = max(frames[max(0, idx - 1)][1], edge_db, frames[min(len(frames) - 1, idx + 1)][1])
    clip_risk = _is_active(frames[idx], valley_db, speech_db, floor_db)
    pad_s = pad_ms / 1000.0

    snapped_s = edge_s
    status = "CLEAN"

    if side == "start":
        if clip_risk:
            j = idx
            while j > 0 and (frames[j][1] > valley_db or _is_active(frames[j], valley_db, speech_db, floor_db)):
                j -= 1
            best_j = j
            while best_j > 0 and frames[best_j - 1][1] < frames[best_j][1] and (edge_s - frames[best_j - 1][0]) <= window_s:
                best_j -= 1
            rise_j = best_j
            while rise_j < len(frames) - 1 and frames[rise_j][1] <= valley_db and not _is_active(frames[rise_j], valley_db, speech_db, floor_db):
                rise_j += 1
            snapped_s = max(0.0, frames[rise_j][0] - pad_s)
            status = "SNAPPED_BACK_FROM_SPEECH"
        else:
            j = idx
            while j < len(frames) - 1 and frames[j][1] <= valley_db and not _is_active(frames[j], valley_db, speech_db, floor_db):
                j += 1
            if j < len(frames) and _is_active(frames[j], valley_db, speech_db, floor_db):
                lead = frames[j][0] - edge_s
                if lead > 0.25:
                    snapped_s = max(edge_s, frames[j][0] - max(pad_s, 0.06))
                    status = "TIGHTENED_LEADING_SILENCE"
    else:  # side == "end"
        if clip_risk:
            j = idx
            while j < len(frames) - 1 and (frames[j][1] > valley_db or _is_active(frames[j], valley_db, speech_db, floor_db)):
                j += 1
            end_quiet_j = j
            while end_quiet_j < len(frames) - 1 and frames[end_quiet_j][1] <= valley_db and (frames[end_quiet_j][0] - frames[j][0]) < pad_s:
                end_quiet_j += 1
            snapped_s = min(dur, frames[end_quiet_j][0])
            status = "SNAPPED_FWD_PAST_SPEECH"
        else:
            j = idx
            while j > 0 and frames[j][1] <= valley_db and not _is_active(frames[j], valley_db, speech_db, floor_db):
                j -= 1
            if j >= 0 and _is_active(frames[j], valley_db, speech_db, floor_db):
                trail = edge_s - frames[j][0]
                if trail > 0.30:
                    snapped_s = min(edge_s, frames[j][0] + max(pad_s, 0.08))
                    status = "TIGHTENED_TRAILING_SILENCE"

    snapped_s = round(max(0.0, min(dur, snapped_s)), 3)
    return {
        "orig_s": round(edge_s, 3),
        "snapped_s": snapped_s,
        "moved_ms": round((snapped_s - edge_s) * 1000.0, 1),
        "edge_db": edge_db,
        "edge_zcr": edge_zcr,
        "local_max_db": local_max_db,
        "valley_db": valley_db,
        "speech_db": speech_db,
        "clip_risk": clip_risk,
        "status": status,
    }


def snap_region(path, start_s, end_s, channel="auto", window_s=DEFAULT_WINDOW_S, step_ms=DEFAULT_STEP_MS):
    """Snap both start and end boundaries of a speech region."""
    s_res = snap_edge(path, start_s, side="start", channel=channel, window_s=window_s, step_ms=step_ms)
    e_res = snap_edge(path, end_s, side="end", channel=channel, window_s=window_s, step_ms=step_ms)
    return {
        "file": os.path.basename(path),
        "path": os.path.abspath(path),
        "orig_start_s": s_res["orig_s"],
        "orig_end_s": e_res["orig_s"],
        "snapped_start_s": s_res["snapped_s"],
        "snapped_end_s": e_res["snapped_s"],
        "duration_s": round(max(0.0, e_res["snapped_s"] - s_res["snapped_s"]), 3),
        "start_clip_risk": s_res["clip_risk"],
        "end_clip_risk": e_res["clip_risk"],
        "edge_clip_detected": bool(s_res["clip_risk"] or e_res["clip_risk"]),
        "start": s_res,
        "end": e_res,
    }


def _selftest():
    """Verify detection and automatic snapping of intentionally clipped speech bursts."""
    tmp = tempfile.mkdtemp(prefix="snap_cut_selftest_")
    try:
        sr = 16000
        dur_s = 4.0
        n = int(sr * dur_s)
        # Silence [0..1.0], tone burst [1.0..2.5], silence [2.5..3.2], tone burst [3.2..3.8], silence [3.8..4.0]
        smp = [0] * n
        for i in range(int(1.0 * sr), int(2.5 * sr)):
            smp[i] = int(12000 * math.sin(2 * math.pi * 400 * i / sr))
        for i in range(int(3.2 * sr), int(3.8 * sr)):
            smp[i] = int(12000 * math.sin(2 * math.pi * 500 * i / sr))
        p = os.path.join(tmp, "bursts.wav")
        with wave.open(p, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(array.array("h", smp).tobytes())

        # Case 1: Bad cut clipping both start (1.15s) and end (2.35s) of burst [1.0..2.5]
        r1 = snap_region(p, 1.15, 2.35)
        assert r1["edge_clip_detected"] is True, r1
        assert 0.90 <= r1["snapped_start_s"] <= 1.02, r1
        assert 2.48 <= r1["snapped_end_s"] <= 2.65, r1

        # Case 2: Already clean cut [0.95..2.56] -> zero clip risk
        r2 = snap_region(p, 0.95, 2.56)
        assert r2["edge_clip_detected"] is False, r2

        # Case 3: Quiet high-ZCR unvoiced Persian fricative (2400Hz @ -30 dB) before loud 500Hz vowel
        smp3 = [0] * n
        for i in range(int(0.92 * sr), int(1.05 * sr)):
            smp3[i] = int(1100 * math.sin(2 * math.pi * 2400 * i / sr))  # quiet sibilant/fricative
        for i in range(int(1.05 * sr), int(2.20 * sr)):
            smp3[i] = int(14000 * math.sin(2 * math.pi * 500 * i / sr))  # loud vowel
        p3 = os.path.join(tmp, "fricative.wav")
        with wave.open(p3, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(array.array("h", smp3).tobytes())
        r3 = snap_region(p3, 0.98, 2.25)
        assert r3["start_clip_risk"] is True and r3["snapped_start_s"] <= 0.93, r3

        # Case 4: Hissy recording (-40 dB steady high-ZCR hiss) — cut in quiet hiss must NOT false-trigger!
        import random
        rng = random.Random(47)
        smp4 = [rng.randint(-420, 420) for _ in range(n)]  # ~ -40 dB broadband hiss
        for i in range(int(1.20 * sr), int(2.30 * sr)):
            smp4[i] += int(14000 * math.sin(2 * math.pi * 500 * i / sr))
        p4 = os.path.join(tmp, "hissy.wav")
        with wave.open(p4, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(array.array("h", [max(-32767, min(32767, x)) for x in smp4]).tobytes())
        r4 = snap_region(p4, 0.95, 2.45)
        assert r4["edge_clip_detected"] is False, r4

        print("SNAP_CUT SELFTEST: OK (4/4 bandpass + high-ZCR consonant + hiss-immunity cases passed)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Zero-Token Silence-Valley Cut Snapper (Editor_47)")
    ap.add_argument("--file", default=None)
    ap.add_argument("--start", type=float, default=None)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--channel", choices=("auto", "L", "R"), default="auto")
    ap.add_argument("--window", type=float, default=DEFAULT_WINDOW_S)
    ap.add_argument("--batch-json", default=None, help="JSON list of {file, start_s, end_s, channel?}")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()

    if args.batch_json:
        with open(args.batch_json, "r", encoding="utf-8") as f:
            items = json.load(f)
        out = [
            snap_region(it["file"], it["start_s"], it["end_s"], channel=it.get("channel", "auto"), window_s=args.window)
            for it in items
        ]
        if args.json:
            print(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            for r in out:
                flag = "CLIP_FIXED" if r["edge_clip_detected"] else "CLEAN"
                print(f"[{flag:10s}] {r['file']} | {r['orig_start_s']:.2f}..{r['orig_end_s']:.2f} -> {r['snapped_start_s']:.2f}..{r['snapped_end_s']:.2f} ({r['duration_s']:.2f}s)")
        return 0

    if not args.file or args.start is None or args.end is None:
        ap.error("--file, --start, and --end (or --batch-json / --selftest) are required")

    r = snap_region(args.file, args.start, args.end, channel=args.channel, window_s=args.window)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        flag = "EDGE_CLIP_DETECTED -> SNAPPED" if r["edge_clip_detected"] else "CLEAN"
        print(f"[{flag}] {r['file']}: {r['orig_start_s']:.3f}..{r['orig_end_s']:.3f} -> {r['snapped_start_s']:.3f}..{r['snapped_end_s']:.3f} ({r['duration_s']:.2f}s)")
        print(f"  Start: {r['start']['status']} (edge={r['start']['edge_db']} dB, moved={r['start']['moved_ms']:+.1f} ms)")
        print(f"  End:   {r['end']['status']} (edge={r['end']['edge_db']} dB, moved={r['end']['moved_ms']:+.1f} ms)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

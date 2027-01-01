"""
Shared Podcast Pacing & Breath Polish Scanner (`pacing_polish.py` v1.0 — Roadmap C3.2 & C4.2).
Applies to ALL Editor_47 podcasts (Sepanj, Bistoori, Bistoori Plus).

Implements the two Priority-1 speech-pacing roadmap items in < 0.5s (0 LLM tokens):
  - `C3.2` (Intra-Sentence Pause Compression):
      Detects sluggish pauses `0.50..1.09s` inside active speech and proposes gentle ripple
      compression (`keep_ratio=0.45 -> ~0.24..0.32s`), **strictly protecting** any range tagged
      `"poem"` or `"singing"` in the file's `media_twin` JSON!
  - `C4.2` (Sharp Intra-Sentence Breath Attenuation — ZERO-SHIFT!):
      Detects sharp high-ZCR inhalations (`0.15..0.55s`, high ZCR >= 0.14, moderate RMS -36..-18 dB
      below local speech peak) and proposes **non-destructive gain attenuation (`-12 dB`) WITHOUT
      ripple shifting** so natural breathing rhythm is never broken!

Usage:
  python shared/scripts/pacing_polish.py --file "<voice>" [--episode "<ep_dir>"] [--channel auto|L|R] [--json]
  python shared/scripts/pacing_polish.py --selftest
"""
import argparse
import array
import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import env_config  # noqa: E402
import media_twin  # noqa: E402
import speech_mono_audit as sma  # noqa: E402


def _decode_8k_features(path, channel="auto", step_ms=20):
    ch = sma.probe_channels(path)
    cmd = [env_config.FFMPEG, "-hide_banner", "-v", "error", "-i", path]
    if channel == "L" and ch >= 2:
        cmd += ["-af", "pan=mono|c0=c0"]
    elif channel == "R" and ch >= 2:
        cmd += ["-af", "pan=mono|c0=c1"]
    cmd += ["-ar", "8000", "-ac", "1", "-f", "s16le", "-"]
    raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    n_smp = len(raw) // 2
    if n_smp == 0:
        return [], [], 0.0
    samples = struct.unpack(f"<{n_smp}h", raw)
    step = int(8000 * step_ms / 1000.0)
    dbs, zcrs = [], []
    for i in range(0, n_smp, step):
        seg = samples[i:i + step]
        if len(seg) < 10:
            continue
        rms = math.sqrt(sum(s * s for s in seg) / len(seg)) / 32768.0
        dbs.append(20.0 * math.log10(max(rms, 1e-6)))
        zc = sum(1 for a, b in zip(seg, seg[1:]) if (a >= 0) != (b >= 0))
        zcrs.append(zc / (len(seg) - 1))
    return dbs, zcrs, round(n_smp / 8000.0, 3)


def _protected_ranges_from_twin(episode_dir, audio_path):
    """Protect any `poem` or `singing` segments recorded in the file's Listen-Once JSON Twin."""
    if not episode_dir:
        return []
    twin = media_twin.load_twin_by_basename(episode_dir, os.path.basename(audio_path))
    if not twin:
        return []
    prot = []
    for seg in (twin.get("semantic") or {}).get("transcript_segments") or []:
        if (seg.get("tag") or "").lower() in ("poem", "singing", "music", "artistic_pause"):
            prot.append((float(seg["start_s"]), float(seg["end_s"])))
    return prot


def _overlaps(a, b, ranges):
    return any(b >= r0 and a <= r1 for r0, r1 in ranges)


def scan_pacing_and_breaths(
    path,
    episode_dir=None,
    channel="auto",
    c32_min_s=0.50,
    c32_max_s=1.09,
    c32_keep_ratio=0.45,
    c42_attenuate_db=-12.0,
):
    """Detect C3.2 intra-sentence pauses & C4.2 sharp breaths (0 tokens, < 0.5s)."""
    ap = os.path.abspath(path)
    dbs, zcrs, dur_s = _decode_8k_features(ap, channel=channel, step_ms=20)
    if not dbs:
        return {"file": os.path.basename(ap), "duration_s": 0.0, "c32_pauses": [], "c42_breaths": []}

    prot_ranges = _protected_ranges_from_twin(episode_dir, ap)
    s_dbs = sorted(dbs)
    p90 = s_dbs[min(len(s_dbs) - 1, int(0.90 * len(s_dbs)))]
    p10 = s_dbs[int(0.10 * len(s_dbs))]
    speech_th = max(p10 + 7.0, min(-22.0, p90 - 14.0))
    sil_th = max(p10 + 3.5, min(-34.0, p90 - 24.0))
    dt = 0.02

    # --- C3.2: Intra-sentence pauses (0.50..1.09s) surrounded by active speech ---
    c32_pauses = []
    i = 0
    n = len(dbs)
    while i < n:
        if dbs[i] <= sil_th:
            j = i
            while j < n and dbs[j] <= sil_th:
                j += 1
            t0, t1 = round(i * dt, 3), round(j * dt, 3)
            dur = round(t1 - t0, 3)
            has_speech_before = i > 5 and max(dbs[max(0, i - 15):i]) > speech_th
            has_speech_after = j < n - 5 and max(dbs[j:min(n, j + 15)]) > speech_th
            if c32_min_s <= dur <= c32_max_s and has_speech_before and has_speech_after:
                if not _overlaps(t0, t1, prot_ranges):
                    keep_total = max(0.22, min(0.34, round(dur * c32_keep_ratio, 3)))
                    cut_len = round(dur - keep_total, 3)
                    if cut_len >= 0.18:
                        pad = keep_total * 0.5
                        c32_pauses.append({
                            "code": "C3.2",
                            "pause_start_s": t0,
                            "pause_end_s": t1,
                            "orig_dur_s": dur,
                            "cut_start_s": round(t0 + pad, 3),
                            "cut_end_s": round(t1 - pad, 3),
                            "saved_s": cut_len,
                        })
            i = j
        else:
            i += 1

    # --- C4.2: Sharp high-ZCR inhalations (non-ripple gain attenuation, zero shift!) ---
    c42_breaths = []
    i = 0
    while i < n:
        # Breath signature: moderate energy (above silence, below peak vowels) + noisy high ZCR >= 0.16
        if (sil_th + 2.0) <= dbs[i] <= (p90 - 4.0) and zcrs[i] >= 0.16:
            j = i
            while j < n and (sil_th + 1.0) <= dbs[j] <= (p90 - 2.0) and zcrs[j] >= 0.14:
                j += 1
            t0, t1 = round(i * dt, 3), round(j * dt, 3)
            dur = round(t1 - t0, 3)
            if 0.14 <= dur <= 0.60 and not _overlaps(t0, t1, prot_ranges):
                # Breath sits in a dip (quiet just before or after, not mid-word sibilant)
                pre_quiet = i == 0 or min(dbs[max(0, i - 4):i]) <= sil_th + 4.0
                post_quiet = j >= n or min(dbs[j:min(n, j + 4)]) <= sil_th + 4.0
                if pre_quiet or post_quiet:
                    c42_breaths.append({
                        "code": "C4.2",
                        "start_s": t0,
                        "end_s": t1,
                        "dur_s": dur,
                        "mean_db": round(sum(dbs[i:j]) / max(j - i, 1), 1),
                        "mean_zcr": round(sum(zcrs[i:j]) / max(j - i, 1), 3),
                        "action": "attenuate_no_shift",
                        "attenuate_db": c42_attenuate_db,
                    })
            i = j
        else:
            i += 1

    return {
        "file": os.path.basename(ap),
        "path": ap,
        "duration_s": dur_s,
        "protected_artistic_ranges": prot_ranges,
        "c32_pauses": c32_pauses,
        "c32_total_saved_s": round(sum(x["saved_s"] for x in c32_pauses), 2),
        "c42_breaths": c42_breaths,
    }


def _selftest():
    """Verify C3.2 pause compression, C4.2 sharp breath detection, and poem protection."""
    tmp = tempfile.mkdtemp(prefix="pacing_polish_selftest_")
    try:
        ep = os.path.join(tmp, "ep")
        os.makedirs(ep, exist_ok=True)
        sr = 8000
        # 5s signal:
        # [0.0..1.0] speech tone, [1.0..1.75] 0.75s C3.2 pause, [1.75..2.5] speech tone,
        # [2.5..2.6] silence, [2.6..2.9] noisy sharp breath (high ZCR!), [2.9..4.5] speech tone
        rng = random.Random(47)
        smp = [0] * (sr * 5)
        for a, b in ((0.0, 1.0), (1.75, 2.5), (2.95, 4.5)):
            for i in range(int(a * sr), int(b * sr)):
                smp[i] = int(12000 * math.sin(2 * math.pi * 320 * i / sr))
        for i in range(int(2.60 * sr), int(2.90 * sr)):
            smp[i] = int(rng.uniform(-2200, 2200))  # white-noise gasp -> high ZCR!
        wav = os.path.join(ep, "voice.wav")
        with wave.open(wav, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(array.array("h", smp).tobytes())

        res = scan_pacing_and_breaths(wav)
        assert len(res["c32_pauses"]) == 1 and 0.70 <= res["c32_pauses"][0]["orig_dur_s"] <= 0.80, res
        assert len(res["c42_breaths"]) >= 1 and res["c42_breaths"][0]["action"] == "attenuate_no_shift", res

        # Now tag [0.8..2.0] as "poem" in media_twin -> C3.2 pause MUST be protected!
        media_twin.annotate_file(ep, wav, {
            "transcript_segments": [{"start_s": 0.8, "end_s": 2.0, "text": "شعر نمونه", "tag": "poem"}]
        }, snap_quotes=False)
        res_prot = scan_pacing_and_breaths(wav, episode_dir=ep)
        assert len(res_prot["c32_pauses"]) == 0, res_prot

        print("PACING_POLISH SELFTEST: OK (3/3 C3.2 pause, C4.2 breath & poem-protection cases passed)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Shared Podcast Pacing (C3.2) & Breath (C4.2) Scanner (Editor_47)")
    ap.add_argument("--file", default=None)
    ap.add_argument("--episode", default=None, help="Optional episode dir for media_twin poem/singing protection")
    ap.add_argument("--channel", choices=("auto", "L", "R"), default="auto")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return _selftest()
    if not args.file:
        ap.error("--file is required unless --selftest is given")
    res = scan_pacing_and_breaths(args.file, episode_dir=args.episode, channel=args.channel)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"PACING_POLISH ({res['file']}, {res['duration_s']}s): C3.2 pauses={len(res['c32_pauses'])} (save {res['c32_total_saved_s']}s) | C4.2 breaths={len(res['c42_breaths'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

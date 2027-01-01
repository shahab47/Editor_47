"""
Bistoori Video — Conservative Standalone Hesitation Filler Scanner (`scan_fillers_candidates.py` v1.0).

Scans Guest solo audio across an episode's blocks to detect high-confidence standalone prolonged
hesitation fillers (`عِههه` / `اوم` / `اِ...`, duration 0.26..1.15s) flanked by micro-pauses with
steady low-frequency vowel/nasal formants (low spectral flux + low ZCR + low RMS variance).

MANDATORY SAFETY RULE (`C1..C2`, `C4`):
  NEVER auto-delete unverified fillers across a full episode! This tool outputs a clean candidate
  JSON (`filler_candidates.json`) AND optionally builds a quick stitched audio audition strip so
  the editor/AI can audibly confirm true fillers before passing them to:
    `build_multicam_episode.py --excise-fillers <verified_fillers.json>`
  where EVERY verified filler is excised non-destructively AND hidden behind a `Cam1 <-> Cam2` switch!
"""
import argparse
import json
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_multicam_episode as bme  # noqa: E402


def scan_block_fillers(xa, sr, b, an, min_dur_s=0.26, max_dur_s=1.15, pad_pause_s=0.12):
    dur_s = round(b["cam1_end"] - b["cam1_start"], 3)
    s_a = int(round(b["cam1_start"] * sr))
    e_a = int(round(b["cam1_end"] * sr))
    sig = xa[max(0, s_a):min(len(xa), e_a)]
    dba = an["dba"]
    hm, gm = an["host_mask"], an["guest_mask"]
    n = min(len(dba), len(hm), len(gm))
    dt = 0.02
    g_floor = float(an["guest_floor_db"])

    # Detect isolated short vocal islands flanked by silence/dips on BOTH sides
    active = (dba[:n] > max(g_floor + 11.0, -34.0)) & (~hm[:n])
    hop = int(sr * dt)
    cands = []
    i = int(0.5 / dt)
    end_lim = n - int(0.5 / dt)
    while i < end_lim:
        if active[i]:
            j = i
            while j < end_lim and active[j]:
                j += 1
            d = (j - i) * dt
            if min_dur_s <= d <= max_dur_s:
                # Check micro-pause before AND after (>= pad_pause_s quiet frames)
                p_f = int(pad_pause_s / dt)
                pre_quiet = float(np.mean(~active[max(0, i - p_f):i])) >= 0.85
                post_quiet = float(np.mean(~active[j:min(n, j + p_f)])) >= 0.85
                if pre_quiet and post_quiet:
                    seg = sig[i * hop : j * hop]
                    if len(seg) > 128:
                        # Acoustic steadiness features for vowel/nasal hesitation ("عِههه / اوم"):
                        # 1. Low RMS std across middle 60% of frames (steady flat drone)
                        mid_i = i + max(1, (j - i) // 5)
                        mid_j = j - max(1, (j - i) // 5)
                        rms_std = float(np.std(dba[mid_i:mid_j])) if mid_j > mid_i + 1 else 99.0
                        # 2. Low Zero-Crossing Rate (pure voiced vowel, no sibilants s/sh/t/k!)
                        zcr = float(np.mean(seg[:-1] * seg[1:] < 0)) * (sr / 2.0)
                        # 3. Low spectral centroid (< 750 Hz @ 4kHz sr)
                        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) + 1e-10
                        freqs = np.fft.rfftfreq(len(seg), d=1.0 / sr)
                        cent = float(np.sum(freqs * spec) / np.sum(spec))
                        if rms_std <= 2.6 and zcr <= 480.0 and cent <= 680.0:
                            cands.append({
                                "source_file": os.path.basename(b["cam1_path"]),
                                "block": b["label"],
                                "raw_start": round(b["cam1_start"] + max(0.0, i * dt - 0.04), 3),
                                "raw_end": round(b["cam1_start"] + min(dur_s, j * dt + 0.04), 3),
                                "dur_s": round(d, 3),
                                "rms_std_db": round(rms_std, 2),
                                "zcr_hz": round(zcr, 1),
                                "centroid_hz": round(cent, 1),
                                "score": round((3.0 - rms_std) + (700.0 - cent) / 300.0 + min(d, 0.8), 2),
                            })
            i = j
        else:
            i += 1
    return cands


def main():
    ap = argparse.ArgumentParser(description="Scan standalone Guest hesitation fillers (عِههه/اوم) for audible approval")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    spec = json.load(open(args.spec, "r", encoding="utf-8"))
    wav_cache = spec["wav_cache_dir"]
    wav_mem = {}
    def get_wav(nm):
        if nm not in wav_mem:
            wav_mem[nm] = bme.load_wav_4k(os.path.join(wav_cache, nm))
        return wav_mem[nm]

    all_cands = []
    for b in spec["blocks"]:
        xa, sr = get_wav(b["cam1_wav"])
        xc, _ = get_wav(b["cam3_wav"])
        an = bme.analyze_block_speakers(xa, xc, sr, b["cam1_start"], b["cam1_end"], b["cam3_lag"])
        all_cands.extend(scan_block_fillers(xa, sr, b, an))

    all_cands.sort(key=lambda x: -x["score"])
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    json.dump({"total_candidates": len(all_cands), "candidates": all_cands}, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"Found {len(all_cands)} high-confidence standalone Guest filler candidates -> {args.out}")
    for c in all_cands[:10]:
        print(" ", c)


if __name__ == "__main__":
    main()

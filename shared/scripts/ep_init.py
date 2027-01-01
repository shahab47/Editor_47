"""
Sepanj Podcast Turnkey Episode Initializer (`ep_init.py` v3.0) — Built for Sepanj 7+.
Replaces 4+ ad-hoc scripts with ONE fast (~15-20s) parallel pipeline:
  1. Auto-detects the 3 mono host tracks from `.scraft`.
  2. Converts all 3 raw stems to 8kHz mono WAV in parallel (3 threads) + slices 00:00..01:30 greeting MP3.
  3. Sub-Millisecond Symmetric GCC-PHAT Raw Drift, Clock-Drift & Polarity Scanner (~4-6s):
     - Finds dead-zero gaps (>= 2.0s) on EVERY stem (both target AND reference tracks!).
     - Strictly selects clean solo-speaker windows (rejects Double-Talk!) inside every island & time zone.
     - Uses 2-stage coarse (+/-500ms) + Welch Band-Limited GCC-PHAT (0.125ms + parabolic interpolation)
       with symmetric acoustic-distance cancellation `(lag_A + lag_B) / 2` to catch drift down to >= 3.0ms!
     - Runs linear regression across long islands to detect gradual clock drift (ppm) + 180-deg XLR polarity!
     - Whenever any sub-island shows true sync offset >= 3.0ms, refines exact 44100 Hz sample lag symmetrically!
  4. Scans joint silences >= 1.10s (applying ALL multi-island raw drift fixes in-memory) -> `joint_silences_init.json`.
  5. Builds ultra-lightweight 16kbps mono 16kHz MP3 directly from the multi-island-aligned 8kHz WAVs
     into 29:45 parts for Scriptivox (3.5 MB each!) + tail 8-min MP3s.
  6. Saves complete `init_report.json` (used automatically by strip_bleed.py, scan_fillers.py,
     verify_episode.py, sync_timecodes.py, and level_project.py — ZERO hardcoding!).
"""
import argparse
import array
import json
import math
import os
import re
import subprocess
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env_config import CLI, FFMPEG
import raw_guard
import sync_dsp
import project_diff

SR = 44100
SR8 = 8000


def detect_hosts_and_sources(scraft_path):
    with open(scraft_path, "r", encoding="utf-8") as f:
        sess = json.load(f)
    proj_dir = os.path.dirname(os.path.abspath(scraft_path))
    src_by_id = {s["id"]: s for s in sess.get("sources", [])}
    hosts = []
    for t in sess["tracks"]:
        if t.get("kind", "").lower() == "audio" and t.get("format", "").lower() == "mono" and t.get("name") not in ("Guests", "Music", "Titraj Voices", "Titraj Music", "Outro Music"):
            clips = t["playlists"][t["active_playlist"]]["clips"]
            if not clips:
                continue
            sid = clips[0]["content"]["Audio"]["source"]
            s_info = src_by_id.get(sid, {})
            rel_path = s_info.get("path", "")
            # Prefer raw WAV in project root if present, else Audio Files copy
            root_wav = os.path.join(proj_dir, os.path.basename(rel_path))
            abs_wav = root_wav if os.path.exists(root_wav) else os.path.join(proj_dir, rel_path)
            hosts.append({
                "id": t["id"],
                "name": t["name"],
                "source_id": sid,
                "wav_path": abs_wav,
                "frames": s_info.get("frames", 0),
                "safe_key": re.sub(r"[^a-zA-Z0-9_]+", "", t["name"].replace(" ", "")),
            })
    assert len(hosts) >= 2, f"Expected mono host tracks in {scraft_path}, found {hosts}"
    # Pick reference host (prefer 'shayan' if present, else last mono track)
    ref = next((h for h in hosts if "shayan" in h["name"].lower()), hosts[-1])
    return hosts, ref


def convert_to_8k(host, scratch_dir):
    out_8k = os.path.join(scratch_dir, f"{host['safe_key']}_8k.wav")
    if not os.path.exists(out_8k) or os.path.getsize(out_8k) < 10000:
        subprocess.run([
            FFMPEG, "-y", "-v", "error", "-i", host["wav_path"],
            "-ar", "8000", "-ac", "1", "-c:a", "pcm_s16le", out_8k
        ], check=True)
    host["wav_8k"] = out_8k
    return host


def load_8k_array(path):
    with wave.open(path, "rb") as w:
        raw = w.readframes(w.getnframes())
    a = array.array("h")
    a.frombytes(raw)
    return a


def find_dead_zero_gaps(arr8, min_dur_s=2.0):
    """Fast scan of 100ms blocks for dead-zero gaps (max abs <= 2)."""
    step = SR8 // 10  # 800 samples = 100ms
    n = len(arr8) // step
    gaps = []
    in_g = False
    g0 = 0
    for b in range(n):
        seg = arr8[b * step:(b + 1) * step:16]  # stride 16 -> 50 samples/100ms (super fast!)
        if max(abs(x) for x in seg) <= 2:
            if not in_g:
                in_g = True
                g0 = b
        else:
            if in_g:
                dur = (b - g0) * 0.1
                if dur >= min_dur_s:
                    gaps.append((round(g0 * 0.1, 2), round(b * 0.1, 2), round(dur, 2)))
                in_g = False
    if in_g:
        dur = (n - g0) * 0.1
        if dur >= min_dur_s:
            gaps.append((round(g0 * 0.1, 2), round(n * 0.1, 2), round(dur, 2)))
    return gaps


def _median(vals):
    s = sorted(vals)
    return s[len(s) // 2]


def measure_exact_44k_symmetric(
    ref_wav,
    tgt_wav,
    ref_pts,
    tgt_pts,
    approx_true_ms,
    acoustic_delay_ms,
):
    """
    Symmetric 44.1kHz exact sample-level lag refinement using clean solo-ref and solo-tgt windows.
    Cancels physical mic spacing & wall echo via `(med_ref + med_tgt) / 2`!
    Falls back to single-speaker compensation (`- acoustic_delay_ms` or `+ acoustic_delay_ms`) if
    only one speaker spoke cleanly inside a short drifted island.
    """
    ref_lags = []
    for pt in ref_pts[:3]:
        res = sync_dsp.refine_lag_44k_hp(
            FFMPEG, ref_wav, tgt_wav, pt, approx_true_ms + acoustic_delay_ms, dur_s=2.0, search_samples=64
        )
        if res is not None:
            ref_lags.append((res["lag_samples"], abs(res["r"])))

    tgt_lags = []
    for pt in tgt_pts[:3]:
        res = sync_dsp.refine_lag_44k_hp(
            FFMPEG, ref_wav, tgt_wav, pt, approx_true_ms - acoustic_delay_ms, dur_s=2.0, search_samples=64
        )
        if res is not None:
            tgt_lags.append((res["lag_samples"], abs(res["r"])))

    if ref_lags and tgt_lags:
        med_r = _median([x[0] for x in ref_lags])
        med_t = _median([x[0] for x in tgt_lags])
        exact_samp = int(round(0.5 * (med_r + med_t)))
        mean_r = round(sum(x[1] for x in ref_lags + tgt_lags) / (len(ref_lags) + len(tgt_lags)), 3)
        return exact_samp, mean_r, round(med_r / SR * 1000.0, 3), round(med_t / SR * 1000.0, 3)
    if ref_lags:
        med_r = _median([x[0] for x in ref_lags])
        exact_samp = int(round(med_r - acoustic_delay_ms / 1000.0 * SR))
        mean_r = round(sum(x[1] for x in ref_lags) / len(ref_lags), 3)
        return exact_samp, mean_r, round(med_r / SR * 1000.0, 3), None
    if tgt_lags:
        med_t = _median([x[0] for x in tgt_lags])
        exact_samp = int(round(med_t + acoustic_delay_ms / 1000.0 * SR))
        mean_r = round(sum(x[1] for x in tgt_lags) / len(tgt_lags), 3)
        return exact_samp, mean_r, None, round(med_t / SR * 1000.0, 3)
    return int(round(approx_true_ms / 1000.0 * SR)), 0.0, None, None


def binary_search_drift_boundary(
    ref_arr,
    tgt_arr,
    rms_100,
    norm_scales,
    ref_name,
    tgt_name,
    acoustic_delay_ms,
    t_a,
    off_a,
    t_b,
    off_b,
):
    """Pinpoint the exact transition second (<= 2.5s error) using mic-delay-compensated GCC-PHAT."""
    lo, hi = t_a, t_b
    for _ in range(9):
        if hi - lo <= 2.5:
            break
        mid = 0.5 * (lo + hi)
        # Try mid, then +/- 2.5s if mid falls on silence/double-talk
        est_off = None
        for probe_t in (mid, mid + 2.5, mid - 2.5):
            if probe_t <= lo or probe_t >= hi:
                continue
            b_idx = int(probe_t * 10)
            if b_idx < 10 or b_idx + 10 >= len(rms_100[ref_name]):
                continue
            r_r = sum(rms_100[ref_name][b_idx - 5:b_idx + 5]) * norm_scales[ref_name]
            r_t = sum(rms_100[tgt_name][b_idx - 5:b_idx + 5]) * norm_scales[tgt_name]
            if max(r_r, r_t) < 0.12:
                continue
            # Try candidate offsets (off_a and off_b) directly with fast GCC-PHAT!
            spk_sign = 1.0 if r_r >= r_t else -1.0
            best_hit = None
            for cand_off in (off_a, off_b):
                res = sync_dsp.measure_pair_lag_8k(
                    ref_arr, tgt_arr, probe_t,
                    approx_lag_ms=cand_off + spk_sign * acoustic_delay_ms,
                    win_s=1.8, max_fine_ms=30.0, min_psr=6.0, min_peak=0.12,
                )
                if res is not None and (best_hit is None or res["psr"] > best_hit["psr"]):
                    best_hit = res
            if best_hit is not None:
                est_off = best_hit["lag_ms"] - spk_sign * acoustic_delay_ms
                break
        if est_off is None:
            lo = mid
            continue
        if abs(est_off - off_a) <= abs(est_off - off_b):
            lo = mid
        else:
            hi = mid
    return round(0.5 * (lo + hi), 2)


def _write_wav_8k(path, arr8):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR8)
        w.writeframes(arr8.tobytes())


def build_16kbps_mix_and_chunks(hosts, arrs, drift_fixes, total_s, scratch_dir):
    """
    Ultra-fast parallel 16kbps Scriptivox chunk builder (~6s vs 45s!):
      1. Applies ALL multi-island drift fixes (supports 1, 4, or N islands per host!) to aligned 8kHz WAVs
         and mixes them into an uncompressed 8kHz PCM WAV (`episode_mix_8k.wav`).
      2. Encodes all 29:45 Scriptivox parts (3.4 MB each!) + tail 8-min chunks IN PARALLEL
         using libmp3lame -ar 16000 -b:a 16k -compression_level 9 (~4-5s total!).
    """
    t0 = time.perf_counter()
    inputs = []
    mix_labels = []
    temp_aligned = []
    for idx, h in enumerate(hosts):
        fixes = [f for f in drift_fixes if f["host"] == h["name"]]
        if not fixes:
            inputs += ["-i", h["wav_8k"]]
        else:
            al_arr = sync_dsp.apply_drift_fixes_to_arr8(arrs[h["name"]], fixes)
            al_path = os.path.join(scratch_dir, f"{h['safe_key']}_8k_aligned.wav")
            _write_wav_8k(al_path, al_arr)
            temp_aligned.append(al_path)
            inputs += ["-i", al_path]
        mix_labels.append(f"[{idx}:a]")

    # Step 1: Fast aligned PCM 8kHz mono mix (~1.5s)
    fc = f"{''.join(mix_labels)}amix=inputs={len(hosts)}:duration=longest:dropout_transition=0[out]"
    mix_wav = os.path.join(scratch_dir, "episode_mix_8k.wav")
    subprocess.run([
        FFMPEG, "-y", "-v", "error", *inputs,
        "-filter_complex", fc, "-map", "[out]",
        "-ac", "1", "-ar", "8000", "-c:a", "pcm_s16le", mix_wav
    ], check=True)
    for tp in temp_aligned:
        raw_guard.safe_remove(tp, scratch_dir)

    # Step 2: Plan exact non-overlapping segments (up to 3x 1785s Scriptivox parts + 490s tail chunks)
    chunks_dir = os.path.join(scratch_dir, "tx_chunks_16k")
    os.makedirs(chunks_dir, exist_ok=True)
    jobs = []
    cur = 0.0
    for idx in range(3):
        if cur >= total_s - 0.5:
            break
        dur = min(1785.0, total_s - cur)
        jobs.append(("scriptivox", idx, cur, dur, os.path.join(chunks_dir, f"seg_{idx:02d}.mp3")))
        cur += dur
    tidx = 0
    while cur < total_s - 0.5:
        dur = min(490.0, total_s - cur)
        jobs.append(("tail", tidx, cur, dur, os.path.join(chunks_dir, f"tail_{tidx:02d}.mp3")))
        cur += dur
        tidx += 1

    def encode_one(job):
        kind, idx, start_s, dur_s, out_p = job
        subprocess.run([
            FFMPEG, "-y", "-v", "error", "-ss", f"{start_s:.3f}", "-t", f"{dur_s:.3f}",
            "-i", mix_wav, "-ac", "1", "-ar", "16000",
            "-c:a", "libmp3lame", "-b:a", "16k", "-compression_level", "9", out_p
        ], check=True)
        return kind, idx, {
            "path": out_p,
            "start_s": round(start_s, 3),
            "dur_s": round(dur_s, 3),
            "size_bytes": os.path.getsize(out_p),
        }

    with ThreadPoolExecutor(max_workers=min(6, max(1, len(jobs)))) as ex:
        done = list(ex.map(encode_one, jobs))

    manifest = {
        "mix_wav_8k": mix_wav,
        "mix_mp3": mix_wav,  # backward-compatible key: scan_fillers slices straight from fast 8k WAV!
        "mix_mb": round(sum(item["size_bytes"] for _, _, item in done) / 1024 / 1024, 2),
        "scriptivox": [item for kind, _, item in sorted(done, key=lambda x: (x[0], x[1])) if kind == "scriptivox"],
        "tail": [item for kind, _, item in sorted(done, key=lambda x: (x[0], x[1])) if kind == "tail"],
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    return manifest


def apply_raw_drift_fixes_to_scraft(scraft_path, hosts, drift_fixes, scratch_dir):
    """Apply detected raw drift fixes to .scraft (splits drifted island & shifts by -lag_samples)."""
    if not drift_fixes:
        return
    import shutil
    bdir = os.path.join(os.path.dirname(os.path.abspath(scraft_path)), "Backups")
    os.makedirs(bdir, exist_ok=True)
    shutil.copy2(scraft_path, os.path.join(bdir, f"before_raw_drift_{datetime.now().strftime('%H%M%S')}.scraft"))

    with open(scraft_path, "r", encoding="utf-8") as f:
        sess = json.load(f)
    by_name = {t["name"]: t for t in sess["tracks"]}
    lines = []
    for fx in drift_fixes:
        t = by_name[fx["host"]]
        tid = t["id"]
        delta = -int(fx["lag_samples"])
        s0 = int(round(fx["seg_start_s"] * SR))
        s1 = int(round(fx["seg_end_s"] * SR))
        # Split boundaries on this host track alone, then shift interior clip(s)
        if s0 > SR:
            lines.append(f'edit.split {{"tracks":[{tid}],"at":{s0}}}\n')
        if s1 < int(t["playlists"][t["active_playlist"]]["clips"][-1]["length"] - SR):
            lines.append(f'edit.split {{"tracks":[{tid}],"at":{s1}}}\n')
        sp1 = os.path.join(scratch_dir, "_drift_split.txt")
        with open(sp1, "w", encoding="utf-8") as f:
            f.writelines(lines)
        if lines:
            subprocess.run([CLI, "script", sp1, "--in", scraft_path, "--save", scraft_path, "--in-place"], check=True, capture_output=True)
            lines = []
        with open(scraft_path, "r", encoding="utf-8") as f:
            sess = json.load(f)
        t = next(x for x in sess["tracks"] if x["id"] == tid)
        move_ids = [
            c["id"] for c in t["playlists"][t["active_playlist"]]["clips"]
            if fx["seg_start_s"] <= (c["content"]["Audio"]["offset"] + c["length"] * 0.5) / SR <= fx["seg_end_s"]
        ]
        if move_ids:
            sp2 = os.path.join(scratch_dir, "_drift_move.txt")
            with open(sp2, "w", encoding="utf-8") as f:
                f.write(f'edit.move_clips {{"clips":{json.dumps(move_ids)},"by":{delta}}}\n')
            subprocess.run([CLI, "script", sp2, "--in", scraft_path, "--save", scraft_path, "--in-place"], check=True, capture_output=True)
    print(f"APPLIED {len(drift_fixes)} RAW DRIFT FIX(ES) TO {scraft_path}!")


def main():
    t_total = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--scraft", required=True)
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--skip-mix", action="store_true", help="Skip 16kbps mix/chunk build (e.g. benchmark mode)")
    ap.add_argument("--apply-raw-drift", action="store_true", help="Automatically fix any detected raw recording drift directly in .scraft")
    ap.add_argument("--drift-thresh-ms", type=float, default=3.0, help="Sub-20ms symmetric true-offset threshold (ms) to trigger exact 44.1kHz fix (default: 3.0ms)")
    ap.add_argument("--step-thresh-ms", type=float, default=4.0, help="Internal island step-jump threshold (ms) to trigger binary search split (default: 4.0ms)")
    ap.add_argument("--log", default=None)
    args = ap.parse_args()
    os.makedirs(args.scratch, exist_ok=True)

    hosts, ref = detect_hosts_and_sources(args.scraft)

    # Gate 1: Lock ALL raw episode media files Read-Only & record immutable SHA-256 manifest BEFORE any processing!
    ep_dir = os.path.dirname(os.path.abspath(args.scraft))
    guard_info = raw_guard.lock_and_record(ep_dir, args.scratch, extra_files=[h["wav_path"] for h in hosts])

    # 1. Parallel 8kHz conversion + 00:00..01:30 greeting slice
    t1 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(hosts)) as ex:
        hosts = list(ex.map(lambda h: convert_to_8k(h, args.scratch), hosts))
    greet_mp3 = os.path.join(args.scratch, "greeting_000_090.mp3")
    if not os.path.exists(greet_mp3):
        subprocess.run([
            FFMPEG, "-y", "-v", "error", "-t", "90", "-i", ref["wav_path"],
            "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "48k", greet_mp3
        ], check=True)
    dt_8k = time.perf_counter() - t1

    # 2. Sub-Millisecond Full 3-Mic Graph GCC-PHAT Raw Drift, Clock-Drift & Polarity Scanner (v3.0)
    t2 = time.perf_counter()
    arrs = {h["name"]: load_8k_array(h["wav_8k"]) for h in hosts}
    host_names = [h["name"] for h in hosts]
    hosts_by_name = {h["name"]: h for h in hosts}
    ref_arr = arrs[ref["name"]]
    total_s = len(ref_arr) / SR8

    rms_100 = {hn: sync_dsp.compute_rms_100ms(arrs[hn]) for hn in host_names}
    norm_scales = sync_dsp.compute_gain_norm_scales(rms_100)
    dead_zeros = {hn: find_dead_zero_gaps(arrs[hn], 2.0) for hn in host_names}

    checked_pts = 0
    sync_warnings = []
    pair_diagnostics = []
    # Store per-pair resolved sub-islands: pair_sub_islands[(ha, hb)] = list of dicts
    pair_sub_islands = {}
    global_acoustic_map = {}

    # Scan ALL N*(N-1)/2 host pairs (e.g. S-J, S-G, J-G) — NOT just a star around one reference!
    for idx_a in range(len(hosts)):
        for idx_b in range(idx_a + 1, len(hosts)):
            ha = hosts[idx_a]["name"]
            hb = hosts[idx_b]["name"]
            # Orient edge so reference track (if in pair) is always `ha`
            if hb == ref["name"]:
                ha, hb = hb, ha
            arr_a, arr_b = arrs[ha], arrs[hb]
            others_a = [o for o in host_names if o != ha]
            others_b = [o for o in host_names if o != hb]

            # Split [0 .. total_s] by dead-zero gaps of BOTH tracks in this pair (fixes ref dead-zero bug!)
            cuts = [0.0, total_s]
            for a, b, _ in dead_zeros[ha]:
                cuts.extend([a, b])
            for a, b, _ in dead_zeros[hb]:
                cuts.extend([a, b])
            cuts = sorted(set(cuts))
            dz_pair = dead_zeros[ha] + dead_zeros[hb]
            segs = []
            for i in range(len(cuts) - 1):
                a, b = cuts[i], cuts[i + 1]
                if b - a < 15.0:
                    continue
                mid = (a + b) / 2.0
                if any(ga <= mid <= gb for ga, gb, _ in dz_pair):
                    continue
                segs.append((a, b))

            # Pass A: Measure clean solo-A and solo-B GCC-PHAT lags inside every island (rejects Double-Talk!)
            island_probes = []
            acoustic_samples = []
            all_polarities = []
            for sa, sb in segs:
                n_per_spk = max(3, min(7, int((sb - sa) / 700.0) + 2))
                pts_a = sync_dsp.find_clean_solo_windows(
                    rms_100, norm_scales, ha, others_a, sa, sb, win_s=1.6, max_windows=n_per_spk
                )
                pts_b = sync_dsp.find_clean_solo_windows(
                    rms_100, norm_scales, hb, others_b, sa, sb, win_s=1.6, max_windows=n_per_spk
                )
                if not pts_a and not pts_b:
                    pts_a = [round(sa + (sb - sa) * f, 2) for f in (0.25, 0.50, 0.75)]

                hits_a, hits_b = [], []
                island_hint = None
                for spk_tag, pts_list, out_hits in (("a", pts_a, hits_a), ("b", pts_b, hits_b)):
                    for pt in pts_list:
                        # Fast path: reuse established island lag hint first, fall back to +/-500ms coarse only on miss!
                        res = None
                        if island_hint is not None:
                            res = sync_dsp.measure_pair_lag_8k(
                                arr_a, arr_b, pt, approx_lag_ms=island_hint, win_s=1.5, max_fine_ms=35.0
                            )
                        if res is None:
                            res = sync_dsp.measure_pair_lag_8k(
                                arr_a, arr_b, pt, approx_lag_ms=None, win_s=1.5, max_fine_ms=40.0
                            )
                        checked_pts += 1
                        if res is not None:
                            out_hits.append((pt, res["lag_ms"], res["psr"], res["polarity"]))
                            all_polarities.append(res["polarity"])
                            if island_hint is None:
                                island_hint = res["lag_ms"]

                if hits_a and hits_b:
                    la = sync_dsp.robust_direct_lag([x[1] for x in hits_a], expect_sign=1)
                    lb = sync_dsp.robust_direct_lag([x[1] for x in hits_b], expect_sign=-1)
                    ac = 0.5 * (la - lb)
                    if 0.0 <= ac <= 12.0:
                        # Weight acoustic estimate by how many direct probes backed this island
                        weight_reps = max(1, min(len(hits_a), len(hits_b)))
                        acoustic_samples.extend([ac] * weight_reps)
                island_probes.append((sa, sb, hits_a, hits_b))

            # Direct acoustic path is ALWAYS the shortest physical travel time (wall echoes only increase `ac`!)
            global_ac = round(sync_dsp.robust_direct_lag(acoustic_samples, expect_sign=1), 3) if acoustic_samples else 0.0
            global_acoustic_map[(ha, hb)] = global_ac

            # Domain B3: Polarity inversion check (180-deg XLR flip)
            neg_pol = sum(1 for p in all_polarities if p < 0)
            pol_inverted = bool(all_polarities and (neg_pol / len(all_polarities)) >= 0.70)
            if pol_inverted:
                sync_warnings.append(
                    f"POLARITY 180-DEG INVERTED on {ha} vs {hb} ({neg_pol}/{len(all_polarities)} solo probes negative)"
                )

            # Pass B: Mic-delay-compensated step-jump detection (>= step_thresh_ms) + merge across non-jumping gaps
            raw_subs = []
            for sa, sb, hits_a, hits_b in island_probes:
                comp_hits = []
                for pt, lg, psr, _ in hits_a:
                    comp_hits.append((pt, "a", round(lg - global_ac, 3), lg, psr))
                for pt, lg, psr, _ in hits_b:
                    comp_hits.append((pt, "b", round(lg + global_ac, 3), lg, psr))
                comp_hits.sort(key=lambda x: x[0])
                if not comp_hits:
                    continue

                # Detect genuine internal step-jumps ONLY when a persistent shift occurs (immune to isolated wall echoes
                # or alternating speaker turns!). Check same-speaker consistency OR >= 2-probe persistent median jump.
                offs_only = [x[2] for x in comp_hits]
                split_points = []
                if len(comp_hits) >= 4 and (max(offs_only) - min(offs_only)) >= args.step_thresh_ms:
                    for idx_p in range(2, len(comp_hits) - 1):
                        l_slice = comp_hits[max(0, idx_p - 3):idx_p]
                        r_slice = comp_hits[idx_p:min(len(comp_hits), idx_p + 3)]
                        left_med = _median([x[2] for x in l_slice])
                        right_med = _median([x[2] for x in r_slice])
                        if abs(right_med - left_med) >= args.step_thresh_ms:
                            # Confirm jump is NOT an artifact of speaker switch by checking same-speaker probes if available
                            same_spk_ok = True
                            for tag in ("a", "b"):
                                la_s = [x[2] for x in l_slice if x[1] == tag]
                                ra_s = [x[2] for x in r_slice if x[1] == tag]
                                if la_s and ra_s and abs(_median(ra_s) - _median(la_s)) < args.step_thresh_ms * 0.65:
                                    same_spk_ok = False
                            if same_spk_ok:
                                split_points.append((idx_p, left_med, right_med))

                if split_points:
                    cur_start = sa
                    prev_idx = 0
                    for sp_i, l_med, r_med in split_points:
                        if sp_i <= prev_idx:
                            continue
                        bnd = binary_search_drift_boundary(
                            arr_a, arr_b, rms_100, norm_scales, ha, hb,
                            global_ac, comp_hits[sp_i - 1][0], l_med, comp_hits[sp_i][0], r_med,
                        )
                        raw_subs.append((cur_start, bnd, comp_hits[prev_idx:sp_i]))
                        cur_start = bnd
                        prev_idx = sp_i
                    raw_subs.append((cur_start, sb, comp_hits[prev_idx:]))
                else:
                    raw_subs.append((sa, sb, comp_hits))

            # Merge adjacent sub-islands whose true offset agrees within <= 3.0ms across a gap where `hb` had NO jump!
            merged_subs = []
            for sub_a, sub_b, sh in raw_subs:
                if (sub_b - sub_a) < 15.0 or not sh:
                    continue
                a_sub = [x for x in sh if x[1] == "a"]
                b_sub = [x for x in sh if x[1] == "b"]
                if a_sub and b_sub:
                    la = sync_dsp.robust_direct_lag([x[3] for x in a_sub], expect_sign=1)
                    lb = sync_dsp.robust_direct_lag([x[3] for x in b_sub], expect_sign=-1)
                    true_off = round(0.5 * (la + lb), 3)
                else:
                    true_off = round(_median([x[2] for x in sh]), 3)

                if merged_subs:
                    prev = merged_subs[-1]
                    gap_mid = 0.5 * (prev["seg_end_s"] + sub_a)
                    hb_in_dz = any(ga <= gap_mid <= gb for ga, gb, _ in dead_zeros[hb])
                    if (not hb_in_dz) and abs(true_off - prev["true_offset_ms"]) <= 3.0:
                        comb_sh = prev["hits"] + sh
                        ca_sub = [x for x in comb_sh if x[1] == "a"]
                        cb_sub = [x for x in comb_sh if x[1] == "b"]
                        if ca_sub and cb_sub:
                            la = sync_dsp.robust_direct_lag([x[3] for x in ca_sub], expect_sign=1)
                            lb = sync_dsp.robust_direct_lag([x[3] for x in cb_sub], expect_sign=-1)
                            comb_off = round(0.5 * (la + lb), 3)
                        else:
                            comb_off = round(_median([x[2] for x in comb_sh]), 3)
                        prev["seg_end_s"] = round(sub_b, 2)
                        prev["hits"] = comb_sh
                        prev["true_offset_ms"] = comb_off
                        continue

                merged_subs.append({
                    "seg_start_s": round(sub_a, 2),
                    "seg_end_s": round(sub_b, 2),
                    "true_offset_ms": true_off,
                    "hits": sh,
                })

            # Compute per-island quality weight & clock drift slope
            pair_clock_reports = []
            for ms in merged_subs:
                sh = ms["hits"]
                a_sub = [x for x in sh if x[1] == "a"]
                b_sub = [x for x in sh if x[1] == "b"]
                med_psr = _median([x[4] for x in sh])
                offs = sorted(x[2] for x in sh)
                iqr = offs[int(0.75 * len(offs))] - offs[int(0.25 * len(offs))] if len(offs) >= 4 else (offs[-1] - offs[0])
                both_bonus = 2.0 if (a_sub and b_sub) else 0.7
                ms["weight"] = round(both_bonus * med_psr * math.sqrt(len(sh)) / (1.0 + iqr), 3)
                ms["a_pts"] = [x[0] for x in a_sub]
                ms["b_pts"] = [x[0] for x in b_sub]
                ms["med_psr"] = round(med_psr, 2)

                cd = sync_dsp.estimate_clock_drift([(x[0], x[2]) for x in sh])
                if cd is not None:
                    cd["seg_start_s"] = ms["seg_start_s"]
                    cd["seg_end_s"] = ms["seg_end_s"]
                    pair_clock_reports.append(cd)
                    if abs(cd["total_drift_ms"]) >= 3.0 and cd["r2"] >= 0.65:
                        sync_warnings.append(
                            f"CLOCK DRIFT on {ha} vs {hb} [{ms['seg_start_s']:.0f}..{ms['seg_end_s']:.0f}s]: "
                            f"{cd['total_drift_ms']:+.2f}ms ({cd['ppm']:+.2f} ppm, r2={cd['r2']:.2f})"
                        )

            pair_sub_islands[(ha, hb)] = merged_subs
            pair_diagnostics.append({
                "pair": [ha, hb],
                "acoustic_delay_ms": global_ac,
                "est_mic_dist_m": round(abs(global_ac) * 0.343, 2),
                "polarity_inverted_180": pol_inverted,
                "islands": [
                    {
                        "seg_start_s": m["seg_start_s"],
                        "seg_end_s": m["seg_end_s"],
                        "true_offset_ms": m["true_offset_ms"],
                        "weight": m["weight"],
                        "med_psr": m["med_psr"],
                    }
                    for m in merged_subs
                ],
                "clock_drift": pair_clock_reports,
            })

    # Pass C: 3-Mic Graph Global Least-Squares Reconciliation + Triangle Closure Verification!
    # Build global time intervals from all detected sub-island boundaries across all pairs
    all_bnds = {0.0, round(total_s, 2)}
    for subs in pair_sub_islands.values():
        for m in subs:
            all_bnds.add(m["seg_start_s"])
            all_bnds.add(m["seg_end_s"])
    sorted_bnds = sorted(all_bnds)

    triangle_closures = []
    # Collect raw candidate drifted regions per non-reference host from the globally solved graph!
    graph_regions_by_host = {h["name"]: [] for h in hosts if h["name"] != ref["name"]}
    for bi in range(len(sorted_bnds) - 1):
        za, zb = sorted_bnds[bi], sorted_bnds[bi + 1]
        if zb - za < 15.0:
            continue
        zmid = 0.5 * (za + zb)
        edges = []
        for (ha, hb), subs in pair_sub_islands.items():
            match = next((m for m in subs if m["seg_start_s"] <= zmid <= m["seg_end_s"]), None)
            if match is not None:
                edges.append({
                    "a": ha,
                    "b": hb,
                    "true_offset_ms": match["true_offset_ms"],
                    "weight": match["weight"],
                    "match": match,
                })
        if not edges:
            continue
        solved_offs, closures = sync_dsp.solve_multitrack_sync_graph(host_names, ref["name"], edges)
        for cl in closures:
            cl["seg_start_s"] = za
            cl["seg_end_s"] = zb
            triangle_closures.append(cl)
            if abs(cl["closure_residual_ms"]) > 2.5:
                sync_warnings.append(
                    f"TRIANGLE CLOSURE RESIDUAL {cl['closure_residual_ms']:+.2f}ms on {cl['triple']} [{za:.0f}..{zb:.0f}s]"
                )
        for hn, off_ms in solved_offs.items():
            if hn == ref["name"]:
                continue
            if abs(off_ms) >= args.drift_thresh_ms:
                graph_regions_by_host[hn].append((za, zb, off_ms, edges))

    # Merge contiguous drifted regions per host & refine to exact 44.1kHz samples via ALL connected edges!
    drift_fixes = []
    for hn, regs in graph_regions_by_host.items():
        if not regs:
            continue
        merged_regs = []
        for za, zb, off_ms, edges in regs:
            if merged_regs and abs(off_ms - merged_regs[-1][2]) <= 3.0:
                gap_mid = 0.5 * (merged_regs[-1][1] + za)
                hn_in_dz = any(ga <= gap_mid <= gb for ga, gb, _ in dead_zeros[hn])
                if not hn_in_dz:
                    merged_regs[-1] = (merged_regs[-1][0], zb, off_ms, merged_regs[-1][3])
                    continue
            merged_regs.append((za, zb, off_ms, edges))

        for seg_a, seg_b, graph_off_ms, _ in merged_regs:
            # Refine at 44.1kHz symmetrically across EVERY host edge connected to `hn`!
            # Wait: for edge (other -> hn), its true offset is `(t_hn - t_other)`. If `other` is synced (0ms),
            # that directly measures `t_hn`! Use `ref -> hn` AND any synced 3rd host `o -> hn`!
            edge_44k = []
            for (ha, hb), subs in pair_sub_islands.items():
                if hb != hn and ha != hn:
                    continue
                other = ha if hb == hn else hb
                # Only use `other` as a 44.1kHz anchor if `other` is ref OR synced (0ms) in [seg_a, seg_b]
                other_drifted = any(
                    r[0] <= 0.5 * (seg_a + seg_b) <= r[1]
                    for r in graph_regions_by_host.get(other, [])
                )
                if other != ref["name"] and other_drifted:
                    continue
                # Gather solo probe points inside [seg_a, seg_b] for this pair
                a_pts, b_pts, w_sum = [], [], 0.0
                for m in subs:
                    if m["seg_end_s"] > seg_a and m["seg_start_s"] < seg_b:
                        a_pts.extend(p for p in m["a_pts"] if seg_a <= p <= seg_b)
                        b_pts.extend(p for p in m["b_pts"] if seg_a <= p <= seg_b)
                        w_sum = max(w_sum, m["weight"])
                ac_pair = global_acoustic_map[(ha, hb)]
                if ha == other and hb == hn:
                    samp, r44, mr, mt = measure_exact_44k_symmetric(
                        hosts_by_name[other]["wav_path"], hosts_by_name[hn]["wav_path"],
                        a_pts, b_pts, graph_off_ms, ac_pair,
                    )
                else:
                    samp_rev, r44, mt, mr = measure_exact_44k_symmetric(
                        hosts_by_name[hn]["wav_path"], hosts_by_name[other]["wav_path"],
                        a_pts, b_pts, -graph_off_ms, ac_pair,
                    )
                    samp = -samp_rev
                    mr = -mr if mr is not None else None
                    mt = -mt if mt is not None else None
                if r44 > 0.0:
                    edge_44k.append((samp, r44, w_sum * r44, other, mr, mt, ac_pair))

            if edge_44k:
                tot_w = sum(x[2] for x in edge_44k)
                exact_samp = int(round(sum(x[0] * x[2] for x in edge_44k) / max(tot_w, 1e-9)))
                best_e = max(edge_44k, key=lambda x: x[2])
                exact_r = best_e[1]
                anchors = {x[3]: round(x[0] / SR * 1000.0, 3) for x in edge_44k}
            else:
                exact_samp = int(round(graph_off_ms / 1000.0 * SR))
                exact_r = 0.0
                anchors = {}

            drift_fixes.append({
                "host": hn,
                "seg_start_s": round(seg_a, 2),
                "seg_end_s": round(seg_b, 2),
                "approx_lag_ms": round(graph_off_ms, 2),
                "lag_samples": exact_samp,
                "lag_ms": round(exact_samp / SR * 1000.0, 3),
                "corr_44k": exact_r,
                "anchors_44k_ms": anchors,
            })
    dt_drift = time.perf_counter() - t2

    # 3. Fast Joint-Silence Scanner (>= 1.10s) on multi-island-aligned 50ms RMS
    t3 = time.perf_counter()
    def rms_50ms(arr8, host_name):
        fixes = [fx for fx in drift_fixes if fx["host"] == host_name]
        al = sync_dsp.apply_drift_fixes_to_arr8(arr8, fixes) if fixes else arr8
        step = SR8 // 20
        n = len(al) // step
        return [math.sqrt(sum(x * x for x in al[i * step:(i + 1) * step:4]) / (step // 4)) / 32768.0 for i in range(n)]

    rmss = [rms_50ms(arrs[h["name"]], h["name"]) for h in hosts]
    L = min(len(r) for r in rmss)
    ths = []
    for r in rmss:
        nz = sorted(x for x in r if x > 1e-6)
        fl = nz[len(nz) // 10] if nz else 0.001
        ths.append(max(fl * 3.0, 0.006))

    silences = []
    in_s, s0 = False, 0
    for i in range(L):
        act = any(rmss[k][i] > ths[k] for k in range(len(rmss)))
        if act:
            if in_s:
                dur = (i - s0) * 0.05
                if dur >= 1.10:
                    silences.append((round(s0 * 0.05, 2), round(i * 0.05, 2), round(dur, 2)))
                in_s = False
        else:
            if not in_s:
                in_s, s0 = True, i
    dt_sil = time.perf_counter() - t3

    # 4. Ultra-fast parallel 16kbps Scriptivox chunks + 8kHz mixed WAV
    mix_info = None
    if not args.skip_mix:
        mix_info = build_16kbps_mix_and_chunks(hosts, arrs, drift_fixes, total_s, args.scratch)

    if args.apply_raw_drift and drift_fixes:
        apply_raw_drift_fixes_to_scraft(args.scraft, hosts, drift_fixes, args.scratch)

    report = {
        "scraft": args.scraft,
        "raw_manifest": guard_info["manifest"],
        "raw_protected_count": guard_info["total_protected"],
        "reference_host": ref["name"],
        "duration_s": round(total_s, 2),
        "hosts": hosts,
        "dead_zero_gaps": dead_zeros,
        "raw_drift_fixes": drift_fixes,
        "pair_sync_diagnostics": pair_diagnostics,
        "triangle_closures": triangle_closures,
        "sync_warnings": sync_warnings,
        "joint_silences_count": len(silences),
        "greeting_mp3": greet_mp3,
        "scriptivox_mix": mix_info,
        "timings_s": {
            "convert_8k": round(dt_8k, 2),
            "dead_zero_drift_scan": round(dt_drift, 2),
            "joint_silences": round(dt_sil, 2),
            "mix_16kbps": mix_info["elapsed_s"] if mix_info else 0.0,
            "total": round(time.perf_counter() - t_total, 2),
        },
    }
    rep_path = os.path.join(args.scratch, "init_report.json")
    with open(rep_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.scratch, "joint_silences_init.json"), "w", encoding="utf-8") as f:
        json.dump({"silences_ge_1_1s": silences}, f, ensure_ascii=False, indent=2)
    # Record initial compact AI baseline snapshot for zero-token human-in-the-loop diffing (A4.2)!
    project_diff.save_baseline(args.scraft, rep_path, args.scratch, stage="after_ep_init")

    print(f"EP_INIT v3.0 OK in {report['timings_s']['total']:.2f}s | 8k={dt_8k:.2f}s | gcc_phat_drift({checked_pts} pts)={dt_drift:.2f}s | sil({len(silences)})={dt_sil:.2f}s | mix16k={report['timings_s']['mix_16kbps']:.2f}s")
    print(f"Dead-zero gaps: {dead_zeros}")
    print(f"Raw drift fixes detected ({len(drift_fixes)}): {drift_fixes}")
    for pd in pair_diagnostics:
        print(f"  Pair {pd['pair'][0]} vs {pd['pair'][1]}: mic_delay={pd['acoustic_delay_ms']:+.2f}ms (~{pd['est_mic_dist_m']:.2f}m) | polarity_180={pd['polarity_inverted_180']} | clock_drift={pd['clock_drift']}")
    for tc in triangle_closures:
        print(f"  Triangle {tc['triple']} [{tc['seg_start_s']:.0f}..{tc['seg_end_s']:.0f}s]: closure={tc['closure_residual_ms']:+.3f}ms (AB={tc['d_ab_ms']:+.2f}, BC={tc['d_bc_ms']:+.2f}, AC={tc['d_ac_ms']:+.2f})")
    for w in sync_warnings:
        print(f"  SYNC WARN: {w}")
    if mix_info:
        print(f"16kbps Mix: {mix_info['mix_mb']} MB | Scriptivox parts: {[round(x['size_bytes']/1024/1024,2) for x in mix_info['scriptivox']]} MB | Tail chunks: {len(mix_info['tail'])}")


if __name__ == "__main__":
    main()

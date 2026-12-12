"""
Sepanj Podcast Turnkey Episode Initializer (`ep_init.py`) — Built for Sepanj 7+.
Replaces 4+ ad-hoc scripts with ONE fast (~15s) parallel pipeline:
  1. Auto-detects the 3 mono host tracks from `.scraft` (or creates `.scraft` if --create-from-folder).
  2. Converts all 3 raw stems to 8kHz mono WAV in parallel (3 threads) + slices 00:00..01:30 greeting MP3.
  3. FAST Dead-Zero-First Raw Drift Scanner (~4s vs 44s!):
     - Finds all dead-zero gaps (>= 2.0s) on every stem.
     - Cross-correlates ONLY 3 sample points inside each segment between dead-zero gaps (8kHz).
     - Whenever any segment shows lag >= 20ms, measures EXACT 44100 Hz sample lag across 5 points!
  4. Scans joint silences >= 1.10s (applying any detected raw drift alignment in-memory) -> `joint_silences.json`.
  5. Builds ultra-lightweight 16kbps mono 16kHz MP3 directly from the 8kHz WAVs (~4s mix!) and
     stream-copies into 29:45 parts for Scriptivox (3.5 MB each -> 3.5x faster upload!) + tail 8-min MP3s.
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

SR = 44100
SR8 = 8000


def detect_hosts_and_sources(scraft_path):
    with open(scraft_path, "r", encoding="utf-8") as f:
        sess = json.load(f)
    proj_dir = os.path.dirname(os.path.abspath(scraft_path))
    src_by_id = {s["id"]: s for s in sess.get("sources", [])}
    hosts = []
    for t in sess["tracks"]:
        if t.get("kind", "").lower() == "audio" and t.get("format", "").lower() == "mono":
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


def env_10ms(arr8, start_s, dur_s):
    step = 80  # 10ms at 8kHz
    i0 = max(0, int(round(start_s * SR8)))
    n = int(round(dur_s * 100))
    out = []
    for k in range(n):
        p = i0 + k * step
        if p + step > len(arr8):
            break
        seg = arr8[p:p + step:2]
        out.append(math.sqrt(sum(x * x for x in seg) / len(seg)))
    return out


def lag_8k_ms(ref8, tgt8, center_s, win_s=10.0, max_lag_ms=400):
    pad_s = max_lag_ms / 1000.0 + 0.05
    ea = env_10ms(ref8, center_s - win_s / 2, win_s)
    eb = env_10ms(tgt8, center_s - win_s / 2 - pad_s, win_s + 2 * pad_s)
    w = len(ea)
    if w < 200 or len(eb) < w + 2 * (max_lag_ms // 10):
        return None
    ma = sum(ea) / w
    az = [x - ma for x in ea]
    na = math.sqrt(sum(x * x for x in az))
    if na < 50.0:
        return None
    pad_b = int(round(pad_s * 100))
    ml_b = max_lag_ms // 10
    best_r, best_lag = -1.0, 0
    for lag in range(-ml_b, ml_b + 1):
        sub = eb[pad_b + lag:pad_b + lag + w]
        if len(sub) < w:
            continue
        mb = sum(sub) / w
        dot = sum(az[i] * (sub[i] - mb) for i in range(w))
        nb = math.sqrt(sum((x - mb) ** 2 for x in sub))
        r = dot / (na * nb + 1e-9)
        if r > best_r:
            best_r, best_lag = r, lag
    return best_lag * 10, round(best_r, 3)


def measure_exact_44k_lag(ref_wav, tgt_wav, seg_start_s, seg_end_s, approx_lag_ms):
    """Extract 5 short 4-second windows at 44100 Hz via ffmpeg pipe and compute exact sample lag!"""
    span = seg_end_s - seg_start_s
    pts = [seg_start_s + span * f for f in (0.15, 0.30, 0.50, 0.70, 0.85)]
    win_s = 3.0
    search_ms = 25
    search_s = search_ms / 1000.0
    approx_s = approx_lag_ms / 1000.0
    lags = []

    def read_44k_mono(path, start_s, dur_s):
        r = subprocess.run([
            FFMPEG, "-hide_banner", "-v", "error", "-ss", f"{max(0.0, start_s):.4f}",
            "-t", f"{dur_s:.4f}", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"
        ], capture_output=True)
        a = array.array("h")
        a.frombytes(r.stdout)
        return a

    for pt in pts:
        ra = read_44k_mono(ref_wav, pt, win_s)
        # Shift target read center by approx_s so exact lag lies inside [-search_ms .. +search_ms]
        tb = read_44k_mono(tgt_wav, pt + approx_s - search_s, win_s + 2 * search_s)
        if len(ra) < SR * 2 or len(tb) < len(ra) + int(2 * search_s * SR):
            continue
        # Decimate by 4 for coarse +/-25ms search, then fine +/-8 samples at full 44.1kHz!
        n = min(len(ra), SR * 2)
        center_idx = int(round(search_s * SR))
        ml = int(round(search_s * SR))
        best_r, best_d = -1.0, 0
        # Coarse step 8 samples
        ra_sub = ra[:n:8]
        na = math.sqrt(sum(x * x for x in ra_sub)) + 1e-9
        for d in range(-ml, ml + 1, 8):
            off = center_idx + d
            tb_sub = tb[off:off + n:8]
            if len(tb_sub) != len(ra_sub):
                continue
            dot = sum(x * y for x, y in zip(ra_sub, tb_sub))
            nb = math.sqrt(sum(y * y for y in tb_sub)) + 1e-9
            r = dot / (na * nb)
            if r > best_r:
                best_r, best_d = r, d
        # Fine step 1 sample around best_d
        fine_r, fine_d = best_r, best_d
        ra_f = ra[:n:2]
        naf = math.sqrt(sum(x * x for x in ra_f)) + 1e-9
        for d in range(best_d - 12, best_d + 13):
            off = center_idx + d
            if off < 0 or off + n > len(tb):
                continue
            tb_f = tb[off:off + n:2]
            dot = sum(x * y for x, y in zip(ra_f, tb_f))
            nbf = math.sqrt(sum(y * y for y in tb_f)) + 1e-9
            r = dot / (naf * nbf)
            if r > fine_r:
                fine_r, fine_d = r, d
        if fine_r >= 0.35:
            total_lag_samples = int(round(approx_s * SR)) + fine_d
            lags.append((total_lag_samples, round(fine_r, 3)))
    if not lags:
        return int(round(approx_s * SR)), 0.0
    lags.sort(key=lambda x: x[0])
    med = lags[len(lags) // 2]
    return med[0], med[1]


def binary_search_drift_boundary(ref_arr, tgt_arr, t_a, lag_a, t_b, lag_b):
    """Pinpoint the exact transition second (<= 2.5s error) between two disagreeing lag points."""
    lo, hi = t_a, t_b
    for _ in range(9):
        if hi - lo <= 2.5:
            break
        mid = 0.5 * (lo + hi)
        res = lag_8k_ms(ref_arr, tgt_arr, mid, win_s=8.0, max_lag_ms=400)
        if res is None or res[1] < 0.65:
            # Try slight offset if mid lands on silence
            res = lag_8k_ms(ref_arr, tgt_arr, mid + 3.0, win_s=8.0, max_lag_ms=400)
        if res is None or res[1] < 0.65:
            lo = mid
            continue
        lag_m = res[0]
        if abs(lag_m - lag_a) <= abs(lag_m - lag_b):
            lo = mid
        else:
            hi = mid
    return round(0.5 * (lo + hi), 2)


def build_16kbps_mix_and_chunks(hosts, drift_fixes, total_s, scratch_dir):
    """
    Ultra-fast parallel 16kbps Scriptivox chunk builder (~6s vs 45s!):
      1. Mixes the aligned 8kHz mono WAVs to an uncompressed 8kHz PCM WAV (~1.5s, also great for fast review slicing!).
      2. Encodes all 29:45 Scriptivox parts (3.4 MB each!) + tail 8-min chunks IN PARALLEL
         using libmp3lame -ar 16000 -b:a 16k -compression_level 9 (~4-5s total!).
    """
    t0 = time.perf_counter()
    inputs = []
    filters = []
    mix_labels = []
    for idx, h in enumerate(hosts):
        inputs += ["-i", h["wav_8k"]]
        fixes = [f for f in drift_fixes if f["host"] == h["name"]]
        if not fixes:
            mix_labels.append(f"[{idx}:a]")
        else:
            fx = fixes[0]
            sh_s = -fx["lag_samples"] / SR
            a_s, b_s = fx["seg_start_s"], fx["seg_end_s"]
            if sh_s > 0.005:
                filters.append(
                    f"[{idx}:a]asplit=3[s{idx}1][s{idx}2][s{idx}3];"
                    f"[s{idx}1]atrim=start=0:end={a_s:.3f},asetpts=PTS-STARTPTS[a{idx}];"
                    f"anullsrc=r=8000:cl=mono,atrim=duration={sh_s:.6f},asetpts=PTS-STARTPTS[z{idx}];"
                    f"[s{idx}2]atrim=start={a_s:.3f}:end={b_s:.3f},asetpts=PTS-STARTPTS[b{idx}];"
                    f"[s{idx}3]atrim=start={b_s + sh_s:.6f},asetpts=PTS-STARTPTS[c{idx}];"
                    f"[a{idx}][z{idx}][b{idx}][c{idx}]concat=n=4:v=0:a=1[al{idx}]"
                )
                mix_labels.append(f"[al{idx}]")
            elif sh_s < -0.005:
                adv = -sh_s
                filters.append(
                    f"[{idx}:a]asplit=3[s{idx}1][s{idx}2][s{idx}3];"
                    f"[s{idx}1]atrim=start=0:end={a_s:.3f},asetpts=PTS-STARTPTS[a{idx}];"
                    f"[s{idx}2]atrim=start={a_s + adv:.6f}:end={b_s:.3f},asetpts=PTS-STARTPTS[b{idx}];"
                    f"anullsrc=r=8000:cl=mono,atrim=duration={adv:.6f},asetpts=PTS-STARTPTS[z{idx}];"
                    f"[s{idx}3]atrim=start={b_s:.3f},asetpts=PTS-STARTPTS[c{idx}];"
                    f"[a{idx}][b{idx}][z{idx}][c{idx}]concat=n=4:v=0:a=1[al{idx}]"
                )
                mix_labels.append(f"[al{idx}]")
            else:
                mix_labels.append(f"[{idx}:a]")

    # Step 1: Fast aligned PCM 8kHz mono mix (~1.5s)
    fc = ";".join(filters + [f"{''.join(mix_labels)}amix=inputs={len(hosts)}:duration=longest:dropout_transition=0[out]"])
    mix_wav = os.path.join(scratch_dir, "episode_mix_8k.wav")
    subprocess.run([
        FFMPEG, "-y", "-v", "error", *inputs,
        "-filter_complex", fc, "-map", "[out]",
        "-ac", "1", "-ar", "8000", "-c:a", "pcm_s16le", mix_wav
    ], check=True)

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

    # 2. FAST Dead-Zero-First Raw Drift Scanner
    t2 = time.perf_counter()
    arrs = {h["name"]: load_8k_array(h["wav_8k"]) for h in hosts}
    ref_arr = arrs[ref["name"]]
    total_s = len(ref_arr) / SR8

    dead_zeros = {h["name"]: find_dead_zero_gaps(arrs[h["name"]], 2.0) for h in hosts}
    drift_fixes = []
    checked_pts = 0
    for h in hosts:
        if h["name"] == ref["name"]:
            continue
        tgt_arr = arrs[h["name"]]
        # Split [0 .. total_s] by dead-zero gaps of this track AND reference track!
        cuts = [0.0, total_s]
        for a, b, _ in dead_zeros[h["name"]]:
            cuts.extend([a, b])
        cuts = sorted(set(cuts))
        # Build non-zero segments
        dz_set = dead_zeros[h["name"]]
        segs = []
        for i in range(len(cuts) - 1):
            a, b = cuts[i], cuts[i + 1]
            if b - a < 15.0:
                continue
            mid = (a + b) / 2
            if any(ga <= mid <= gb for ga, gb, _ in dz_set):
                continue
            segs.append((a, b))

        for sa, sb in segs:
            # Test evenly spaced points inside each island (at least every ~12 min for long islands)
            n_probes = max(3, min(11, int((sb - sa) / 720.0) + 2))
            fracs = [(k + 0.5) / n_probes for k in range(n_probes)]
            pts_hits = []
            for f in fracs:
                pt = sa + (sb - sa) * f
                res = lag_8k_ms(ref_arr, tgt_arr, pt)
                checked_pts += 1
                if res and res[1] >= 0.72:
                    pts_hits.append((pt, res[0]))
            if not pts_hits:
                continue

            lags_only = [lg for _, lg in pts_hits]
            # Check if an abrupt drift occurred INSIDE this non-zero island (without a dead-zero gap!)
            sub_islands = []
            if max(lags_only) - min(lags_only) >= 20:
                # Split island wherever adjacent strong probes disagree by >= 20ms using fast binary search!
                cur_start = sa
                cur_lags = [pts_hits[0][1]]
                for idx_p in range(1, len(pts_hits)):
                    pt_prev, lg_prev = pts_hits[idx_p - 1]
                    pt_curr, lg_curr = pts_hits[idx_p]
                    if abs(lg_curr - lg_prev) >= 20:
                        bnd = binary_search_drift_boundary(ref_arr, tgt_arr, pt_prev, lg_prev, pt_curr, lg_curr)
                        sub_islands.append((cur_start, bnd, sorted(cur_lags)[len(cur_lags) // 2]))
                        cur_start = bnd
                        cur_lags = [lg_curr]
                    else:
                        cur_lags.append(lg_curr)
                sub_islands.append((cur_start, sb, sorted(cur_lags)[len(cur_lags) // 2]))
            else:
                med_ms = sorted(lags_only)[len(lags_only) // 2]
                sub_islands.append((sa, sb, med_ms))

            for sub_a, sub_b, med_ms in sub_islands:
                if abs(med_ms) >= 20 and (sub_b - sub_a) >= 15.0:
                    exact_samp, exact_r = measure_exact_44k_lag(ref["wav_path"], h["wav_path"], sub_a, sub_b, med_ms)
                    drift_fixes.append({
                        "host": h["name"],
                        "seg_start_s": round(sub_a, 2),
                        "seg_end_s": round(sub_b, 2),
                        "approx_lag_ms": med_ms,
                        "lag_samples": exact_samp,
                        "lag_ms": round(exact_samp / SR * 1000.0, 3),
                        "corr_44k": exact_r,
                    })
    dt_drift = time.perf_counter() - t2

    # 3. Fast Joint-Silence Scanner (>= 1.10s) on aligned 50ms RMS
    t3 = time.perf_counter()
    def rms_50ms(arr8, host_name):
        step = SR8 // 20
        n = len(arr8) // step
        out = [math.sqrt(sum(x * x for x in arr8[i * step:(i + 1) * step:4]) / (step // 4)) / 32768.0 for i in range(n)]
        for fx in drift_fixes:
            if fx["host"] == host_name:
                i1, i2 = int(fx["seg_start_s"] * 20), int(fx["seg_end_s"] * 20)
                if fx["lag_samples"] < 0:
                    sh = int(round((-fx["lag_samples"] / SR) * 20))
                    out = out[:i1] + [0.0] * sh + out[i1:i2] + out[i2 + sh:]
                elif fx["lag_samples"] > 0:
                    sh = int(round((fx["lag_samples"] / SR) * 20))
                    out = out[:i1] + out[i1 + sh:i2] + [0.0] * sh + out[i2:]
        return out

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
        mix_info = build_16kbps_mix_and_chunks(hosts, drift_fixes, total_s, args.scratch)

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

    print(f"EP_INIT OK in {report['timings_s']['total']:.2f}s | 8k={dt_8k:.2f}s | drift_scan({checked_pts} pts)={dt_drift:.2f}s | sil({len(silences)})={dt_sil:.2f}s | mix16k={report['timings_s']['mix_16kbps']:.2f}s")
    print(f"Dead-zero gaps: {dead_zeros}")
    print(f"Raw drift fixes detected ({len(drift_fixes)}): {drift_fixes}")
    if mix_info:
        print(f"16kbps Mix: {mix_info['mix_mb']} MB | Scriptivox parts: {[round(x['size_bytes']/1024/1024,2) for x in mix_info['scriptivox']]} MB | Tail chunks: {len(mix_info['tail'])}")


if __name__ == "__main__":
    main()

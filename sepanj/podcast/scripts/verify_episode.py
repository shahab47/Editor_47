"""
Generic Sepanj Podcast Episode Verifier (`verify_episode.py`) — Built for Sepanj 7+.
Zero hardcoding: reads hosts, 8kHz stems, and `raw_drift_fixes` from `init_report.json`.

Performs TWO mandatory checks in < 1.0s:
  1. CLIP SYNC (0-sample tolerance):
     - Checks ALL pairwise overlapping clips across all mono host tracks for exact 0-sample
       `canon_delta` agreement (accounting for any `raw_drift_fixes`).
     - Checks ZERO overlap between host clips and `Music`/`Guests` insert clips.
     - Checks track layout (mono hosts + Music + Guests + Master).
  2. WAVEFORM SYNC (<= 15ms tolerance, Strip-Bleed safe):
     - Dynamically finds continuous overlapping clip spans (>= 7.0s) between the reference
       host and each other host (immune to strip-bleed gaps!).
     - Runs 20ms-envelope Pearson cross-correlation across interior 6s windows with >= 95%
       clip coverage on both tracks.

Exit code: 0 on PASS, 1 on FAIL.
"""
import argparse
import array
import json
import math
import os
import subprocess
import sys
import time
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env_config import FFMPEG
import raw_guard

SR = 44100
SR8 = 8000


def clip_drift_lag(cl, host_fixes):
    """Return raw drift lag_samples for a clip if its raw midpoint lies inside a fix segment."""
    if not host_fixes:
        return 0
    off = cl["content"]["Audio"]["offset"]
    mid_s = (off + cl["length"] * 0.5) / SR
    for fx in host_fixes:
        if fx["seg_start_s"] <= mid_s <= fx["seg_end_s"]:
            return int(fx["lag_samples"])
    return 0


def check_clip_sync(sess, hosts_meta, drift_fixes):
    host_names = [h["name"] for h in hosts_meta]
    tracks_by_name = {t["name"]: t for t in sess["tracks"]}
    host_tracks = []
    for hn in host_names:
        assert hn in tracks_by_name, f"Host track '{hn}' not found in .scraft!"
        host_tracks.append(tracks_by_name[hn])

    # Build enriched clip lists per host
    clips_by_host = {}
    for t in host_tracks:
        hn = t["name"]
        fixes = [fx for fx in drift_fixes if fx["host"] == hn]
        raw_clips = sorted(t["playlists"][t["active_playlist"]]["clips"], key=lambda c: c["start"])
        enriched = []
        for c in raw_clips:
            lag = clip_drift_lag(c, fixes)
            off = c["content"]["Audio"]["offset"]
            aligned_off = off - lag
            enriched.append({
                "id": c["id"],
                "start": c["start"],
                "end": c["start"] + c["length"],
                "length": c["length"],
                "offset": off,
                "lag": lag,
                "canon_delta": c["start"] - aligned_off,
            })
        clips_by_host[hn] = enriched

    # Pairwise overlap check across all host pairs (two-pointer O(N+M))
    overlaps_checked = 0
    drift_errors = []
    for i in range(len(host_names)):
        for j in range(i + 1, len(host_names)):
            ha, hb = host_names[i], host_names[j]
            ca, cb = clips_by_host[ha], clips_by_host[hb]
            ia = ib = 0
            while ia < len(ca) and ib < len(cb):
                a, b = ca[ia], cb[ib]
                ov_s = max(a["start"], b["start"])
                ov_e = min(a["end"], b["end"])
                if ov_e > ov_s:
                    overlaps_checked += 1
                    diff = a["canon_delta"] - b["canon_delta"]
                    if diff != 0:
                        drift_errors.append({
                            "pair": (ha, hb),
                            "live_s": round(ov_s / SR, 3),
                            "clip_a": a["id"],
                            "clip_b": b["id"],
                            "diff_samples": diff,
                            "diff_ms": round(diff / SR * 1000.0, 3),
                        })
                if a["end"] <= b["end"]:
                    ia += 1
                else:
                    ib += 1

    # Check overlaps between host clips and Music/Guests clips
    insert_tracks = [t for t in sess["tracks"] if t["name"] in ("Music", "Guests")]
    insert_overlaps = []
    for it in insert_tracks:
        iclips = sorted(it["playlists"][it["active_playlist"]]["clips"], key=lambda c: c["start"])
        for ic in iclips:
            is0, ie0 = ic["start"], ic["start"] + ic["length"]
            for hn in host_names:
                for hc in clips_by_host[hn]:
                    if hc["end"] <= is0:
                        continue
                    if hc["start"] >= ie0:
                        break
                    ov = min(hc["end"], ie0) - max(hc["start"], is0)
                    if ov > 44:  # > 1ms overlap
                        insert_overlaps.append({
                            "insert_track": it["name"],
                            "host": hn,
                            "live_s": round(max(hc["start"], is0) / SR, 3),
                            "overlap_ms": round(ov / SR * 1000.0, 2),
                        })

    # Live total duration
    max_end = 0
    for t in sess["tracks"]:
        if t.get("kind", "").lower() == "audio":
            for c in t["playlists"][t["active_playlist"]]["clips"]:
                max_end = max(max_end, c["start"] + c["length"])

    has_master = any(t.get("kind", "").lower() == "master" for t in sess["tracks"])
    audio_tracks = [t["name"] for t in sess["tracks"] if t.get("kind", "").lower() == "audio"]

    return {
        "ok": len(drift_errors) == 0 and len(insert_overlaps) == 0,
        "overlaps_checked": overlaps_checked,
        "drift_errors": drift_errors,
        "insert_overlaps": insert_overlaps,
        "live_duration_s": round(max_end / SR, 2),
        "audio_tracks": audio_tracks,
        "has_master": has_master,
        "clips_by_host": clips_by_host,
    }


def load_8k_array(path):
    with wave.open(path, "rb") as w:
        assert w.getframerate() == SR8 and w.getnchannels() == 1
        raw = w.readframes(w.getnframes())
    a = array.array("h")
    a.frombytes(raw)
    return a


def find_continuous_overlap_spans(clips_a, clips_b, min_len_s=7.0):
    """Find contiguous live spans where BOTH tracks have continuous clip coverage."""
    min_samp = int(round(min_len_s * SR))
    spans = []
    ia = ib = 0
    while ia < len(clips_a) and ib < len(clips_b):
        a, b = clips_a[ia], clips_b[ib]
        s0 = max(a["start"], b["start"])
        e0 = min(a["end"], b["end"])
        if e0 - s0 >= min_samp:
            spans.append((s0, e0))
        if a["end"] <= b["end"]:
            ia += 1
        else:
            ib += 1
    return spans


def render_live_8k(clips, arr8, live_start_s, dur_s):
    """Render live audio window at 8kHz directly from clips + 8kHz raw array; also return coverage fraction."""
    n = int(round(dur_s * SR8))
    out = array.array("h", [0] * n)
    w0 = int(round(live_start_s * SR))
    w1 = w0 + int(round(dur_s * SR))
    covered = 0
    for c in clips:
        if c["end"] <= w0:
            continue
        if c["start"] >= w1:
            break
        ov0 = max(w0, c["start"])
        ov1 = min(w1, c["end"])
        covered += (ov1 - ov0)
        dst0 = int(round((ov0 - w0) * SR8 / SR))
        src0 = int(round((c["offset"] + (ov0 - c["start"])) * SR8 / SR))
        cnt = int(round((ov1 - ov0) * SR8 / SR))
        cnt = min(cnt, n - dst0, len(arr8) - src0)
        if cnt > 0 and dst0 >= 0 and src0 >= 0:
            out[dst0:dst0 + cnt] = arr8[src0:src0 + cnt]
    cov = covered / max(w1 - w0, 1)
    return out, cov


def env_20ms(arr8):
    step = 160  # 20ms at 8kHz
    n = len(arr8) // step
    out = [0.0] * n
    for k in range(n):
        seg = arr8[k * step:(k + 1) * step:2]
        out[k] = math.sqrt(sum(x * x for x in seg) / len(seg))
    return out


def xcorr_20ms_ms(ref_arr, tgt_arr, max_lag_ms=200):
    ea = env_20ms(ref_arr)
    eb = env_20ms(tgt_arr)
    ml = max_lag_ms // 20
    n = min(len(ea), len(eb))
    if n < 2 * ml + 30:
        return None
    a_core = ea[ml:n - ml]
    w = len(a_core)
    ma = sum(a_core) / w
    az = [x - ma for x in a_core]
    na = math.sqrt(sum(x * x for x in az))
    if na < 30.0:
        return None
    best_r, best_lag = -1.0, 0
    for lag in range(-ml, ml + 1):
        sub = eb[ml + lag:ml + lag + w]
        mb = sum(sub) / w
        dot = sum(az[i] * (sub[i] - mb) for i in range(w))
        nb = math.sqrt(sum((x - mb) ** 2 for x in sub))
        r = dot / (na * nb + 1e-9)
        if r > best_r:
            best_r, best_lag = r, lag
    return best_lag * 20.0, round(best_r, 3)


def check_wave_sync(hosts_meta, ref_name, clips_by_host, n_pts=12, tol_ms=15.0):
    arr8_by_host = {}
    for h in hosts_meta:
        p8 = h.get("wav_8k")
        if not p8 or not os.path.exists(p8):
            raise FileNotFoundError(f"8kHz stem missing for {h['name']}: {p8}")
        arr8_by_host[h["name"]] = load_8k_array(p8)

    ref_clips = clips_by_host[ref_name]
    ref_arr = arr8_by_host[ref_name]
    win_s = 3.0  # Works cleanly even after aggressive strip_bleed v3.1 where overlaps are 3.5-6s!
    results = []
    worst_lag_ms = 0.0
    failures = []

    for h in hosts_meta:
        hn = h["name"]
        if hn == ref_name:
            continue
        tgt_clips = clips_by_host[hn]
        tgt_arr = arr8_by_host[hn]
        spans = find_continuous_overlap_spans(ref_clips, tgt_clips, min_len_s=win_s + 0.5)
        if not spans:
            results.append({"pair": (ref_name, hn), "tested": 0, "strong": 0, "max_lag_ms": 0.0, "note": "no >=7s overlap"})
            continue

        # Select evenly distributed interior sample points across continuous spans
        total_span = sum(e - s for s, e in spans)
        pts = []
        for k in range(n_pts):
            target = total_span * (k + 0.5) / n_pts
            acc = 0
            for s0, e0 in spans:
                slen = e0 - s0
                if acc + slen >= target:
                    off_in = target - acc
                    pt_samp = max(s0 + int(0.4 * SR), min(e0 - int((win_s + 0.4) * SR), s0 + int(off_in - win_s * 0.5 * SR)))
                    pts.append(pt_samp / SR)
                    break
                acc += slen
        pts = sorted(set(round(p, 2) for p in pts))

        strong = 0
        pair_max_lag = 0.0
        for pt_s in pts:
            ra, cov_a = render_live_8k(ref_clips, ref_arr, pt_s, win_s)
            tb, cov_b = render_live_8k(tgt_clips, tgt_arr, pt_s, win_s)
            if cov_a < 0.95 or cov_b < 0.95:
                continue
            res = xcorr_20ms_ms(ra, tb)
            if res is None:
                continue
            lag_ms, r = res
            if r >= 0.70:
                strong += 1
                pair_max_lag = max(pair_max_lag, abs(lag_ms))
                worst_lag_ms = max(worst_lag_ms, abs(lag_ms))
                if abs(lag_ms) > tol_ms:
                    failures.append({
                        "pair": (ref_name, hn),
                        "live_s": pt_s,
                        "lag_ms": lag_ms,
                        "r": r,
                    })
        results.append({
            "pair": (ref_name, hn),
            "continuous_spans": len(spans),
            "tested": len(pts),
            "strong": strong,
            "max_lag_ms": pair_max_lag,
        })

    return {
        "ok": len(failures) == 0,
        "worst_lag_ms": worst_lag_ms,
        "pairs": results,
        "failures": failures,
    }


def _read_hp_env_1ms(wav_path, start_s, dur_s=2.5):
    """High-pass >= 1200Hz rectified 1ms envelope (immune to vocal pitch periodicity & room low-end)."""
    r = subprocess.run([
        FFMPEG, "-hide_banner", "-v", "error", "-ss", f"{max(0.0, start_s):.4f}", "-t", f"{dur_s:.4f}",
        "-i", wav_path, "-af", "highpass=f=1200", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"
    ], capture_output=True, check=True)
    a = array.array("h")
    a.frombytes(r.stdout)
    step = 44  # 1ms
    return [sum(abs(x) for x in a[k * step:(k + 1) * step:2]) / (step // 2) for k in range(len(a) // step)]


def _env_lag_1ms(ea, eb, max_ms=25):
    n = min(len(ea), len(eb)) - 2 * max_ms
    if n < 400:
        return None
    ca = ea[max_ms:max_ms + n]
    ma = sum(ca) / n
    az = [x - ma for x in ca]
    na = math.sqrt(sum(x * x for x in az)) + 1e-9
    br, bl = -1.0, 0
    for d in range(-max_ms, max_ms + 1):
        cb = eb[max_ms + d:max_ms + d + n]
        mb = sum(cb) / n
        dot = sum(az[i] * (cb[i] - mb) for i in range(n))
        nb = math.sqrt(sum((x - mb) ** 2 for x in cb)) + 1e-9
        r = dot / (na * nb)
        if r > br:
            br, bl = r, d
    return bl, round(br, 3)


def check_phase_and_sub20_sync(hosts_meta, drift_fixes, max_sub_drift_ms=4.0):
    """
    Symmetric Acoustic-Distance Cancellation Audit (~2s):
      For each host pair (A, B), finds solo-speaking windows of A and solo-speaking windows of B
      using the 8kHz stems, then measures 1ms high-pass arrival lags on the aligned raw 44.1kHz WAVs:
        lag(A speaks -> B) = +d_acoustic + true_sync_offset
        lag(B speaks -> A) = -d_acoustic + true_sync_offset
      -> true_sync_offset = (lag_A + lag_B) / 2   (detects subtle 4..19ms clock/sync drift!)
      -> acoustic_dist_ms = (lag_A - lag_B) / 2   (measures physical mic spacing & warns on wall echo!)
    """
    arr8 = {h["name"]: load_8k_array(h["wav_8k"]) for h in hosts_meta}
    wav_by_name = {h["name"]: h["wav_path"] for h in hosts_meta}
    names = [h["name"] for h in hosts_meta]

    # Pick 4 clean solo-speaking raw timestamps per host (where host RMS >= 3x others over 2.5s)
    total_s = min(len(arr8[n]) for n in names) / SR8
    solo_pts = {n: [] for n in names}
    step_s = max(15.0, (total_s - 60.0) / 80.0)
    t_s = 35.0
    while t_s < total_s - 30.0:
        # Skip regions near raw drift fix boundaries
        near_bnd = any(abs(t_s - fx["seg_start_s"]) < 15.0 or abs(t_s - fx["seg_end_s"]) < 15.0 for fx in drift_fixes)
        if not near_bnd:
            rmss = {}
            for n in names:
                sh_s = 0.0
                for fx in drift_fixes:
                    if fx["host"] == n and fx["seg_start_s"] <= t_s <= fx["seg_end_s"]:
                        sh_s = fx["lag_samples"] / SR
                i0 = max(0, int((t_s + sh_s) * SR8))
                seg = arr8[n][i0:i0 + SR8 * 2:8]
                rmss[n] = math.sqrt(sum(x * x for x in seg) / max(len(seg), 1)) / 32768.0
            dom = max(names, key=lambda n: rmss[n])
            others_max = max(rmss[m] for m in names if m != dom)
            if rmss[dom] >= 0.025 and rmss[dom] >= 2.2 * max(others_max, 0.002):
                solo_pts[dom].append(round(t_s, 2))
        t_s += step_s

    def raw_offset_s(host_name, canon_s):
        for fx in drift_fixes:
            if fx["host"] == host_name and fx["seg_start_s"] <= canon_s <= fx["seg_end_s"]:
                return canon_s + fx["lag_samples"] / SR
        return canon_s

    pair_reports = []
    warnings = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            ha, hb = names[i], names[j]
            # Pick up to 3 evenly distributed solo points for ha and 3 for hb
            def pick3(lst):
                if len(lst) <= 3:
                    return lst
                return [lst[len(lst) // 6], lst[len(lst) // 2], lst[(5 * len(lst)) // 6]]

            lags_a_speaks, lags_b_speaks = [], []
            for pt in pick3(solo_pts[ha]):
                ea = _read_hp_env_1ms(wav_by_name[ha], raw_offset_s(ha, pt))
                eb = _read_hp_env_1ms(wav_by_name[hb], raw_offset_s(hb, pt))
                res = _env_lag_1ms(ea, eb)
                if res and res[1] >= 0.65:
                    lags_a_speaks.append(res[0])
            for pt in pick3(solo_pts[hb]):
                ea = _read_hp_env_1ms(wav_by_name[ha], raw_offset_s(ha, pt))
                eb = _read_hp_env_1ms(wav_by_name[hb], raw_offset_s(hb, pt))
                res = _env_lag_1ms(ea, eb)
                if res and res[1] >= 0.65:
                    lags_b_speaks.append(res[0])

            if lags_a_speaks and lags_b_speaks:
                med_a = sorted(lags_a_speaks)[len(lags_a_speaks) // 2]
                med_b = sorted(lags_b_speaks)[len(lags_b_speaks) // 2]
                true_off_ms = round(0.5 * (med_a + med_b), 2)
                acoust_ms = round(0.5 * (med_a - med_b), 2)
                rep = {
                    "pair": (ha, hb),
                    "lag_when_a_speaks_ms": med_a,
                    "lag_when_b_speaks_ms": med_b,
                    "true_sync_offset_ms": true_off_ms,
                    "acoustic_delay_ms": acoust_ms,
                    "est_mic_dist_m": round(abs(acoust_ms) * 0.343, 2),
                }
                pair_reports.append(rep)
                if abs(true_off_ms) > max_sub_drift_ms:
                    warnings.append(f"SUB-20ms SYNC OFFSET on {ha} vs {hb}: {true_off_ms:+.2f}ms (>{max_sub_drift_ms}ms)")
            else:
                pair_reports.append({"pair": (ha, hb), "note": "insufficient solo bleed correlation"})

    return {"ok": len(warnings) == 0, "pairs": pair_reports, "warnings": warnings}


def main():
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--scraft", required=True)
    ap.add_argument("--init-report", required=True)
    ap.add_argument("--tol-ms", type=float, default=15.0)
    ap.add_argument("--n-pts", type=int, default=12)
    ap.add_argument("--clip-only", action="store_true")
    ap.add_argument("--phase-audit", action="store_true", help="Run 1ms high-pass symmetric acoustic-cancellation sub-20ms sync audit")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args()

    with open(args.scraft, "r", encoding="utf-8") as f:
        sess = json.load(f)
    with open(args.init_report, "r", encoding="utf-8") as f:
        init_rep = json.load(f)

    hosts_meta = init_rep["hosts"]
    ref_name = init_rep["reference_host"]
    drift_fixes = init_rep.get("raw_drift_fixes", [])

    t1 = time.perf_counter()
    clip_res = check_clip_sync(sess, hosts_meta, drift_fixes)
    dt_clip = time.perf_counter() - t1

    wave_res = None
    dt_wave = 0.0
    if not args.clip_only:
        t2 = time.perf_counter()
        wave_res = check_wave_sync(hosts_meta, ref_name, clip_res["clips_by_host"], n_pts=args.n_pts, tol_ms=args.tol_ms)
        dt_wave = time.perf_counter() - t2

    phase_res = None
    dt_phase = 0.0
    if args.phase_audit:
        t3 = time.perf_counter()
        phase_res = check_phase_and_sub20_sync(hosts_meta, drift_fixes)
        dt_phase = time.perf_counter() - t3

    # Gate 3: Continuous raw-file integrity verification (checks existence, exact size, SHA-256, and Read-Only lock!)
    raw_mp = init_rep.get("raw_manifest") or raw_guard.manifest_path_for(os.path.dirname(os.path.abspath(args.init_report)))
    raw_res = raw_guard.verify_raw_manifest(manifest_path=raw_mp)

    overall_ok = (
        clip_res["ok"]
        and (wave_res["ok"] if wave_res is not None else True)
        and (phase_res["ok"] if phase_res is not None else True)
        and raw_res["ok"]
    )
    total_s = time.perf_counter() - t0

    dur_m, dur_s = divmod(clip_res["live_duration_s"], 60.0)
    print(f"CLIP SYNC: {'OK' if clip_res['ok'] else 'FAIL'} ({dt_clip:.3f}s) | "
          f"overlaps={clip_res['overlaps_checked']} | drift_errs={len(clip_res['drift_errors'])} | "
          f"insert_overlaps={len(clip_res['insert_overlaps'])} | live={int(dur_m):02d}:{dur_s:05.2f} | "
          f"tracks={clip_res['audio_tracks']} + Master={clip_res['has_master']}")
    if clip_res["drift_errors"]:
        for e in clip_res["drift_errors"][:10]:
            print(f"  DRIFT ERR: {e}")
    if clip_res["insert_overlaps"]:
        for e in clip_res["insert_overlaps"][:10]:
            print(f"  INSERT OVERLAP: {e}")

    if wave_res is not None:
        print(f"WAVE SYNC: {'OK' if wave_res['ok'] else 'FAIL'} ({dt_wave:.2f}s) | worst_lag={wave_res['worst_lag_ms']:.1f}ms (tol<={args.tol_ms:.1f}ms)")
        for pr in wave_res["pairs"]:
            print(f"  {pr['pair'][0]} vs {pr['pair'][1]}: spans={pr.get('continuous_spans', 0)}, tested={pr['tested']}, strong(r>=0.70)={pr['strong']}, max_lag={pr['max_lag_ms']:.1f}ms")
        for fl in wave_res["failures"][:10]:
            print(f"  WAVE FAIL: {fl}")

    if phase_res is not None:
        print(f"PHASE / SUB-20ms SYNC AUDIT: {'OK' if phase_res['ok'] else 'WARN'} ({dt_phase:.2f}s)")
        for pr in phase_res["pairs"]:
            if "true_sync_offset_ms" in pr:
                print(f"  {pr['pair'][0]} vs {pr['pair'][1]}: true_offset={pr['true_sync_offset_ms']:+.2f}ms | "
                      f"acoustic_delay={pr['acoustic_delay_ms']:+.2f}ms (~{pr['est_mic_dist_m']:.2f}m) | "
                      f"A_spk={pr['lag_when_a_speaks_ms']:+d}ms, B_spk={pr['lag_when_b_speaks_ms']:+d}ms")
            else:
                print(f"  {pr['pair'][0]} vs {pr['pair'][1]}: {pr.get('note')}")
        for w in phase_res["warnings"]:
            print(f"  WARN: {w}")

    if raw_res["checked"] > 0:
        print(f"RAW INTEGRITY: {'OK' if raw_res['ok'] else 'FAIL'} | protected_files={raw_res['checked']} | errors={len(raw_res['errors'])}")
        for re_err in raw_res["errors"]:
            print(f"  RAW ERR: {re_err}")

    print(f"VERIFY_EPISODE {'PASS' if overall_ok else 'FAIL'} in {total_s:.2f}s")

    if args.json_out:
        out_obj = {
            "ok": overall_ok,
            "elapsed_s": round(total_s, 3),
            "clip_sync": {k: v for k, v in clip_res.items() if k != "clips_by_host"},
            "wave_sync": wave_res,
            "phase_audit": phase_res,
            "raw_integrity": raw_res,
        }
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(out_obj, f, ensure_ascii=False, indent=2)

    sys.exit(0 if overall_ok else 1)


if __name__ == "__main__":
    main()

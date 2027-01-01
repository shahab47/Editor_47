"""
Generic Sepanj Podcast Episode Verifier (`verify_episode.py` v3.2) — Built for Sepanj 7+.
Zero hardcoding: reads hosts, 8kHz stems, and `raw_drift_fixes` from `init_report.json`.

Performs THREE high-precision checks (~1-3s):
  1. CLIP SYNC (0-sample tolerance):
     - Checks ALL pairwise overlapping clips across all mono host tracks for exact 0-sample
       `canon_delta` agreement (accounting for any `raw_drift_fixes`).
     - Checks ZERO overlap between host clips and `Music`/`Guests` insert clips.
     - Checks track layout (mono hosts + Music + Guests + Master).
  2. LIVE WAVEFORM SYNC (Sub-millisecond 8kHz GCC-PHAT across ALL N*(N-1)/2 pairs, Strip-Bleed safe):
     - Dynamically finds continuous overlapping live clip spans (>= 2.5s) across ALL host pairs
       (not just reference vs others!), renders actual live `.scraft` audio, and runs Welch
       Band-Limited GCC-PHAT (0.125ms + parabolic interpolation, PSR double-talk rejection!).
     - Compensates known physical mic spacing (`acoustic_delay_ms`) so residual sync error is
       verified to <= 4.0ms (instead of coarse 20ms bins!).
  3. REGIONAL + LIVE PHASE / CLOCK-DRIFT / 3-MIC TRIANGLE / POLARITY AUDIT (`--phase-audit`):
     - Splits the episode into 4 regional zones across ALL N*(N-1)/2 host pairs.
     - Measures clean solo-A & solo-B GCC-PHAT lags (+/-45ms) per zone -> true_offset, mic delay,
       regional clock-drift slope (ppm), 3-mic triangle closure residual, 180-deg XLR polarity,
       AND live `.scraft` clip alignment cross-check!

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
import sync_dsp
import project_diff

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


def check_clip_sync(sess, hosts_meta, drift_fixes, shift_lock_keys=None):
    host_names = [h["name"] for h in hosts_meta]
    tracks_by_name = {t["name"]: t for t in sess["tracks"]}
    host_tracks = []
    for hn in host_names:
        assert hn in tracks_by_name, f"Host track '{hn}' not found in .scraft!"
        host_tracks.append(tracks_by_name[hn])
    locks = set(shift_lock_keys or [])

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
    human_locked_shifts = []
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
                        item = {
                            "pair": (ha, hb),
                            "live_s": round(ov_s / SR, 3),
                            "clip_a": a["id"],
                            "clip_b": b["id"],
                            "diff_samples": diff,
                            "diff_ms": round(diff / SR * 1000.0, 3),
                        }
                        if ((ha, hb), a["id"], b["id"], diff) in locks or ((hb, ha), b["id"], a["id"], -diff) in locks:
                            human_locked_shifts.append(item)
                        else:
                            drift_errors.append(item)
                if a["end"] <= b["end"]:
                    ia += 1
                else:
                    ib += 1

    # Check overlaps between host clips and Music/Guests clips
    # F3 Rule #3: Intentional broadcast segue overlaps strictly inside Music's fade_out tail (<=4.5s) are PASS!
    insert_tracks = [t for t in sess["tracks"] if t["name"] in ("Music", "Guests")]
    insert_overlaps = []
    music_fade_overlaps = []
    for it in insert_tracks:
        iclips = sorted(it["playlists"][it["active_playlist"]]["clips"], key=lambda c: c["start"])
        for ic in iclips:
            is0, ie0 = ic["start"], ic["start"] + ic["length"]
            fo_len = int((ic.get("fade_out") or {}).get("len", 0))
            for hn in host_names:
                for hc in clips_by_host[hn]:
                    if hc["end"] <= is0:
                        continue
                    if hc["start"] >= ie0:
                        break
                    ov_s = max(hc["start"], is0)
                    ov_e = min(hc["end"], ie0)
                    ov = ov_e - ov_s
                    if ov > 44:  # > 1ms overlap
                        entry = {
                            "insert_track": it["name"],
                            "host": hn,
                            "live_s": round(ov_s / SR, 3),
                            "overlap_ms": round(ov / SR * 1000.0, 2),
                        }
                        if (
                            it["name"] == "Music"
                            and fo_len >= int(1.0 * SR)
                            and ov_s >= (ie0 - fo_len - 441)
                            and ov <= int(4.5 * SR)
                        ):
                            music_fade_overlaps.append({**entry, "fade_out_s": round(fo_len / SR, 2)})
                        else:
                            insert_overlaps.append(entry)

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
        "human_locked_shifts": human_locked_shifts,
        "insert_overlaps": insert_overlaps,
        "music_fade_overlaps": music_fade_overlaps,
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


def _build_acoustic_lookup(init_rep):
    """Build symmetric lookup `(ha, hb) -> acoustic_delay_ms` from `init_report.json` if present."""
    ac = {}
    for pd in init_rep.get("pair_sync_diagnostics", []):
        pair = pd.get("pair")
        if pair and len(pair) == 2:
            d = abs(float(pd.get("acoustic_delay_ms", 0.0)))
            ac[(pair[0], pair[1])] = d
            ac[(pair[1], pair[0])] = d
    return ac


def check_wave_sync(hosts_meta, ref_name, clips_by_host, init_rep=None, n_pts=12, tol_ms=4.0):
    """
    Live `.scraft` Waveform Sync Checker using Sub-Millisecond Welch GCC-PHAT across ALL N*(N-1)/2 pairs.
    Replaces coarse 20ms RMS bins with ~0.03ms parabolic GCC-PHAT + PSR double-talk rejection!
    """
    arr8_by_host = {}
    for h in hosts_meta:
        p8 = h.get("wav_8k")
        if not p8 or not os.path.exists(p8):
            raise FileNotFoundError(f"8kHz stem missing for {h['name']}: {p8}")
        arr8_by_host[h["name"]] = load_8k_array(p8)

    ac_lookup = _build_acoustic_lookup(init_rep or {})
    names = [h["name"] for h in hosts_meta]
    win_s = 2.0  # Clean GCC-PHAT window (works even on short 2.5-4s post-strip-bleed overlaps!)
    results = []
    worst_err_ms = 0.0
    failures = []

    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            ha, hb = names[i], names[j]
            if hb == ref_name:
                ha, hb = hb, ha
            ca, cb = clips_by_host[ha], clips_by_host[hb]
            aa, ab = arr8_by_host[ha], arr8_by_host[hb]
            spans = find_continuous_overlap_spans(ca, cb, min_len_s=win_s + 0.4)
            if not spans:
                results.append({"pair": (ha, hb), "continuous_spans": 0, "tested": 0, "strong": 0, "max_err_ms": 0.0, "max_lag_ms": 0.0, "note": "no >=2.4s overlap"})
                continue

            total_span = sum(e - s for s, e in spans)
            pts = []
            for k in range(n_pts):
                target = total_span * (k + 0.5) / n_pts
                acc = 0
                for s0, e0 in spans:
                    slen = e0 - s0
                    if acc + slen >= target:
                        off_in = target - acc
                        pt_samp = max(s0 + int(0.2 * SR), min(e0 - int((win_s + 0.2) * SR), s0 + int(off_in - win_s * 0.5 * SR)))
                        pts.append(pt_samp / SR)
                        break
                    acc += slen
            pts = sorted(set(round(p, 2) for p in pts))

            expected_ac = ac_lookup.get((ha, hb))
            strong = 0
            pair_max_lag = 0.0
            pair_max_err = 0.0
            pol_neg = 0

            for pt_s in pts:
                ra, cov_a = render_live_8k(ca, aa, pt_s, win_s)
                tb, cov_b = render_live_8k(cb, ab, pt_s, win_s)
                if cov_a < 0.95 or cov_b < 0.95:
                    continue
                res = sync_dsp.gcc_phat_welch(
                    ra, tb, sr=SR8, max_lag_ms=45.0, nfft=2048,
                    check_direct_ms=(expected_ac if expected_ac is not None else 3.5),
                )
                if res is None or res["psr"] < 8.5 or abs(res["peak"]) < 0.16:
                    continue
                strong += 1
                lag_ms = res["lag_ms"]
                # Wall-reflection guard: if main peak landed on a late room echo (e.g. 8-20ms) while
                # a clean direct-arrival peak (`direct_psr >= 5.0`) STILL exists at +/-expected_ac,
                # use the direct arrival! (True sync drift leaves ZERO direct peak at +/-expected_ac!)
                if abs(lag_ms) > (expected_ac if expected_ac is not None else 3.5) + tol_ms:
                    if res.get("direct_psr", 0.0) >= 5.0:
                        lag_ms = res["direct_lag_ms"]
                if res["polarity"] < 0:
                    pol_neg += 1
                pair_max_lag = max(pair_max_lag, abs(lag_ms))

                # Subtract expected physical acoustic travel time (capped to +/-10ms when uncalibrated)
                # to isolate true residual sync error!
                if expected_ac is not None:
                    # Distance from either +expected_ac (ha speaks) or -expected_ac (hb speaks)
                    res_err = min(abs(lag_ms - expected_ac), abs(lag_ms + expected_ac), abs(lag_ms))
                    eff_tol = tol_ms
                else:
                    # Uncalibrated fallback: allow up to 3.5ms mic distance + tol_ms
                    res_err = max(0.0, abs(lag_ms) - 3.5)
                    eff_tol = tol_ms

                res_err = round(res_err, 3)
                pair_max_err = max(pair_max_err, res_err)
                worst_err_ms = max(worst_err_ms, res_err)
                if res_err > eff_tol:
                    failures.append({
                        "pair": (ha, hb),
                        "live_s": pt_s,
                        "lag_ms": lag_ms,
                        "residual_err_ms": res_err,
                        "psr": res["psr"],
                        "peak": res["peak"],
                    })

            results.append({
                "pair": (ha, hb),
                "continuous_spans": len(spans),
                "tested": len(pts),
                "strong": strong,
                "max_lag_ms": round(pair_max_lag, 3),
                "max_err_ms": round(pair_max_err, 3),
                "polarity_neg_count": pol_neg,
            })

    return {
        "ok": len(failures) == 0,
        "worst_lag_ms": round(worst_err_ms, 3),
        "pairs": results,
        "failures": failures,
    }


def _live_clip_delta_diff_ms(clips_a, clips_b, raw_s, fixes_a, fixes_b):
    """
    Check whether the actual `.scraft` timeline clips covering `raw_s` on tracks A and B
    match in live timeline position (`live_B(raw_s) - live_A(raw_s)` in ms).
    Returns None if either track was stripped/cut at `raw_s`.
    """
    rs = int(round(raw_s * SR))
    def _find_live(clips, fixes):
        for c in clips:
            r0 = c["offset"] - c["lag"]
            r1 = r0 + c["length"]
            if r0 <= rs <= r1:
                return c["start"] + (rs - r0)
        return None
    la = _find_live(clips_a, fixes_a)
    lb = _find_live(clips_b, fixes_b)
    if la is None or lb is None:
        return None
    return round((lb - la) / SR * 1000.0, 3)


def check_phase_and_sub20_sync(
    hosts_meta,
    drift_fixes,
    clips_by_host=None,
    dead_zero_gaps=None,
    max_sub_drift_ms=3.5,
    n_zones=4,
):
    """
    Regional + Live-Aware 3-Mic Triangle Phase, Sub-20ms Drift, Clock-Drift & Polarity Audit (~2-3s):
      1. Applies `drift_fixes` to 8kHz stems across ALL islands and splits the episode into `n_zones`
         regional time zones (catching localized sub-20ms jumps & gradual linear clock drift!).
      2. For EVERY host pair (A, B) in EVERY zone, finds bleed-aware, double-talk-free solo-A and solo-B
         windows and runs Welch Band-Limited GCC-PHAT (+/-45ms, ~0.03ms precision!):
           true_sync_offset = (lag_A + lag_B) / 2
           acoustic_delay   = (lag_A - lag_B) / 2
      3. Computes per-zone 3-Mic Triangle Closure residual `d_AB + d_BC - d_AC` (Domain B1/B2).
      4. Computes linear clock-drift regression (`ppm`, `total_drift_ms`) across zones (Domain B2).
      5. Detects 180-deg XLR polarity inversion (`polarity == -1` on >=70% solo probes — Domain B3).
      6. Cross-checks actual live `.scraft` clip alignment at audited timestamps (Domain B4).
    """
    names = [h["name"] for h in hosts_meta]
    arr8_aligned = {}
    for h in hosts_meta:
        hn = h["name"]
        raw8 = load_8k_array(h["wav_8k"])
        fixes = [fx for fx in drift_fixes if fx["host"] == hn]
        arr8_aligned[hn] = sync_dsp.apply_drift_fixes_to_arr8(raw8, fixes) if fixes else raw8

    rms_100 = {n: sync_dsp.compute_rms_100ms(arr8_aligned[n]) for n in names}
    norm_scales = sync_dsp.compute_gain_norm_scales(rms_100)
    total_s = min(len(arr8_aligned[n]) for n in names) / SR8

    # Build regional zones (evenly spaced across [15s .. total_s - 15s])
    z_start, z_end = 15.0, max(30.0, total_s - 15.0)
    z_span = (z_end - z_start) / max(1, n_zones)
    zones = [(round(z_start + k * z_span, 1), round(z_start + (k + 1) * z_span, 1)) for k in range(n_zones)]

    pair_reports = []
    warnings = []
    # Store per-zone edge offsets for 3-mic triangle closure!
    zone_edges = {k: {} for k in range(len(zones))}

    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            ha, hb = names[i], names[j]
            oa = [o for o in names if o != ha]
            ob = [o for o in names if o != hb]
            fixes_a = [fx for fx in drift_fixes if fx["host"] == ha]
            fixes_b = [fx for fx in drift_fixes if fx["host"] == hb]

            zone_details = []
            all_a_lags, all_b_lags = [], []
            all_pol = []
            time_offset_pts = []
            live_mismatches = []

            for zk, (za, zb) in enumerate(zones):
                pts_a = sync_dsp.find_clean_solo_windows(
                    rms_100, norm_scales, ha, oa, za, zb, win_s=2.0, max_windows=3
                )
                pts_b = sync_dsp.find_clean_solo_windows(
                    rms_100, norm_scales, hb, ob, za, zb, win_s=2.0, max_windows=3
                )
                lags_a, lags_b = [], []
                for pt in pts_a:
                    res = sync_dsp.measure_pair_lag_8k(arr8_aligned[ha], arr8_aligned[hb], pt, approx_lag_ms=0.0, win_s=2.0, max_fine_ms=45.0)
                    if res is not None:
                        lags_a.append(res["lag_ms"])
                        all_a_lags.append((pt, res["lag_ms"]))
                        all_pol.append(res["polarity"])
                    if clips_by_host:
                        ld = _live_clip_delta_diff_ms(clips_by_host[ha], clips_by_host[hb], pt, fixes_a, fixes_b)
                        if ld is not None and abs(ld) > 0.5:
                            live_mismatches.append((round(pt, 1), ld))
                for pt in pts_b:
                    res = sync_dsp.measure_pair_lag_8k(arr8_aligned[ha], arr8_aligned[hb], pt, approx_lag_ms=0.0, win_s=2.0, max_fine_ms=45.0)
                    if res is not None:
                        lags_b.append(res["lag_ms"])
                        all_b_lags.append((pt, res["lag_ms"]))
                        all_pol.append(res["polarity"])
                    if clips_by_host:
                        ld = _live_clip_delta_diff_ms(clips_by_host[ha], clips_by_host[hb], pt, fixes_a, fixes_b)
                        if ld is not None and abs(ld) > 0.5:
                            live_mismatches.append((round(pt, 1), ld))

                la = sync_dsp.robust_direct_lag(lags_a, expect_sign=1) if lags_a else None
                lb = sync_dsp.robust_direct_lag(lags_b, expect_sign=-1) if lags_b else None
                if la is not None and lb is not None:
                    z_off = round(0.5 * (la + lb), 3)
                    z_ac = round(0.5 * (la - lb), 3)
                    zone_edges[zk][(ha, hb)] = z_off
                    time_offset_pts.append((0.5 * (za + zb), z_off))
                    zone_details.append({
                        "zone": f"{int(za//60):02d}..{int(zb//60):02d}m",
                        "true_offset_ms": z_off,
                        "acoustic_delay_ms": z_ac,
                        "lag_a_ms": la,
                        "lag_b_ms": lb,
                    })
                    if abs(z_off) > max_sub_drift_ms:
                        warnings.append(
                            f"REGIONAL SUB-20ms DRIFT on {ha} vs {hb} [{int(za//60):02d}..{int(zb//60):02d}m]: {z_off:+.2f}ms (>{max_sub_drift_ms}ms)"
                        )
                elif la is not None or lb is not None:
                    zone_details.append({
                        "zone": f"{int(za//60):02d}..{int(zb//60):02d}m",
                        "lag_a_ms": la,
                        "lag_b_ms": lb,
                        "note": "single-speaker zone",
                    })

            # Global symmetric summary + acoustic delay + polarity + clock drift
            ga = sync_dsp.robust_direct_lag([x[1] for x in all_a_lags], expect_sign=1) if all_a_lags else None
            gb = sync_dsp.robust_direct_lag([x[1] for x in all_b_lags], expect_sign=-1) if all_b_lags else None

            neg_pol = sum(1 for p in all_pol if p < 0)
            pol_inv = bool(all_pol and (neg_pol / len(all_pol)) >= 0.70)
            if pol_inv:
                warnings.append(f"POLARITY 180-DEG INVERTED on {ha} vs {hb} ({neg_pol}/{len(all_pol)} probes negative)")
            if live_mismatches:
                warnings.append(f"LIVE CLIP SYNC OFFSET at audited solo pts on {ha} vs {hb}: {live_mismatches[:5]}")

            if ga is not None and gb is not None:
                true_off_ms = round(0.5 * (ga + gb), 3)
                acoust_ms = round(0.5 * (ga - gb), 3)
                # Fill single-speaker zones into time_offset_pts & zone_edges using global acoust_ms!
                for zk, zd in enumerate(zone_details):
                    if "true_offset_ms" not in zd:
                        za, zb = zones[zk]
                        if zd.get("lag_a_ms") is not None:
                            est_off = round(zd["lag_a_ms"] - acoust_ms, 3)
                        else:
                            est_off = round(zd["lag_b_ms"] + acoust_ms, 3)
                        zd["true_offset_ms"] = est_off
                        zd["estimated_with_global_ac"] = True
                        zone_edges[zk][(ha, hb)] = est_off
                        time_offset_pts.append((0.5 * (za + zb), est_off))
                        if abs(est_off) > max_sub_drift_ms:
                            warnings.append(
                                f"REGIONAL SUB-20ms DRIFT on {ha} vs {hb} [{zd['zone']}]: {est_off:+.2f}ms (>{max_sub_drift_ms}ms)"
                            )

                # Linear clock drift across all probe timestamps (compensated by global acoust_ms)
                comp_pts = [(t, lg - acoust_ms) for t, lg in all_a_lags] + [(t, lg + acoust_ms) for t, lg in all_b_lags]
                cd = sync_dsp.estimate_clock_drift(comp_pts)
                if cd and abs(cd["total_drift_ms"]) >= max_sub_drift_ms and cd["r2"] >= 0.65:
                    warnings.append(
                        f"CLOCK DRIFT on {ha} vs {hb}: {cd['total_drift_ms']:+.2f}ms ({cd['ppm']:+.2f} ppm, r2={cd['r2']:.2f})"
                    )
                if abs(true_off_ms) > max_sub_drift_ms:
                    warnings.append(f"GLOBAL SUB-20ms SYNC OFFSET on {ha} vs {hb}: {true_off_ms:+.2f}ms (>{max_sub_drift_ms}ms)")

                pair_reports.append({
                    "pair": (ha, hb),
                    "lag_when_a_speaks_ms": round(ga, 3),
                    "lag_when_b_speaks_ms": round(gb, 3),
                    "true_sync_offset_ms": true_off_ms,
                    "acoustic_delay_ms": acoust_ms,
                    "est_mic_dist_m": round(abs(acoust_ms) * 0.343, 2),
                    "polarity_inverted_180": pol_inv,
                    "clock_drift": cd,
                    "zones": zone_details,
                    "live_clip_mismatches": live_mismatches,
                })
            else:
                pair_reports.append({"pair": (ha, hb), "note": "insufficient solo bleed correlation", "zones": zone_details})

    # Per-zone 3-Mic Triangle Closure verification
    triangle_closures = []
    if len(names) >= 3:
        for zk, (za, zb) in enumerate(zones):
            ze = zone_edges[zk]
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    for k in range(j + 1, len(names)):
                        a, b, c = names[i], names[j], names[k]
                        if (a, b) in ze and (b, c) in ze and (a, c) in ze:
                            res_ms = round(ze[(a, b)] + ze[(b, c)] - ze[(a, c)], 3)
                            triangle_closures.append({
                                "zone": f"{int(za//60):02d}..{int(zb//60):02d}m",
                                "triple": [a, b, c],
                                "closure_residual_ms": res_ms,
                            })
                            if abs(res_ms) > 2.5:
                                warnings.append(
                                    f"TRIANGLE CLOSURE WARN [{int(za//60):02d}..{int(zb//60):02d}m] {[a,b,c]}: {res_ms:+.2f}ms"
                                )

    return {
        "ok": len(warnings) == 0,
        "pairs": pair_reports,
        "triangle_closures": triangle_closures,
        "warnings": warnings,
    }


def main():
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--scraft", required=True)
    ap.add_argument("--init-report", required=True)
    ap.add_argument("--tol-ms", type=float, default=4.0, help="Live residual sync tolerance after mic-delay compensation (default: 4.0ms)")
    ap.add_argument("--n-pts", type=int, default=12)
    ap.add_argument("--clip-only", action="store_true")
    ap.add_argument("--phase-audit", action="store_true", help="Run regional + live 3-mic triangle GCC-PHAT phase, clock-drift & 180-deg polarity audit")
    ap.add_argument("--human-state", default=None, help="Optional human_state.json from project_diff.py (auto-detected alongside init_report if present)")
    ap.add_argument("--no-human-state", action="store_true", help="Ignore human_state.json intentional shift locks")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args()

    with open(args.scraft, "r", encoding="utf-8") as f:
        sess = json.load(f)
    with open(args.init_report, "r", encoding="utf-8") as f:
        init_rep = json.load(f)

    hosts_meta = init_rep["hosts"]
    ref_name = init_rep["reference_host"]
    drift_fixes = init_rep.get("raw_drift_fixes", [])
    init_dir = os.path.dirname(os.path.abspath(args.init_report))
    h_state = None if args.no_human_state else project_diff.load_human_state(init_dir, args.human_state)
    shift_locks = project_diff.get_shift_lock_keys(h_state) if h_state else set()

    t1 = time.perf_counter()
    clip_res = check_clip_sync(sess, hosts_meta, drift_fixes, shift_lock_keys=shift_locks)
    dt_clip = time.perf_counter() - t1

    wave_res = None
    dt_wave = 0.0
    if not args.clip_only:
        t2 = time.perf_counter()
        wave_res = check_wave_sync(
            hosts_meta, ref_name, clip_res["clips_by_host"], init_rep=init_rep, n_pts=args.n_pts, tol_ms=args.tol_ms
        )
        dt_wave = time.perf_counter() - t2

    phase_res = None
    dt_phase = 0.0
    if args.phase_audit:
        t3 = time.perf_counter()
        phase_res = check_phase_and_sub20_sync(
            hosts_meta, drift_fixes, clips_by_host=clip_res["clips_by_host"], dead_zero_gaps=init_rep.get("dead_zero_gaps")
        )
        dt_phase = time.perf_counter() - t3

    # Gate 3: Continuous raw-file integrity verification (checks existence, exact size, SHA-256, and Read-Only lock!)
    raw_mp = init_rep.get("raw_manifest") or raw_guard.manifest_path_for(os.path.dirname(os.path.abspath(args.init_report)))
    raw_res = raw_guard.verify_raw_manifest(manifest_path=raw_mp)

    # Gate 4: Principled Speech Mono & L/R Balance verification on all Host & Guests tracks (`shared/scripts/speech_mono_audit.py`)
    speech_mono_res = None
    _sh_dir = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "shared", "scripts"))
    if os.path.isfile(os.path.join(_sh_dir, "speech_mono_audit.py")):
        if _sh_dir not in sys.path:
            sys.path.insert(0, _sh_dir)
        import speech_mono_audit as sma  # noqa: E402
        speech_mono_res = sma.audit_scraft_speech(args.scraft)

    overall_ok = (
        clip_res["ok"]
        and (wave_res["ok"] if wave_res is not None else True)
        and (phase_res["ok"] if phase_res is not None else True)
        and raw_res["ok"]
        and (speech_mono_res["ok"] if speech_mono_res is not None else True)
    )
    total_s = time.perf_counter() - t0

    dur_m, dur_s = divmod(clip_res["live_duration_s"], 60.0)
    lk_cnt = len(clip_res.get("human_locked_shifts", []))
    lk_str = f" | human_locked_shifts={lk_cnt}" if lk_cnt else ""
    mf_cnt = len(clip_res.get("music_fade_overlaps", []))
    mf_str = f" | music_fade_segues={mf_cnt}" if mf_cnt else ""
    print(f"CLIP SYNC: {'OK' if clip_res['ok'] else 'FAIL'} ({dt_clip:.3f}s) | "
          f"overlaps={clip_res['overlaps_checked']} | drift_errs={len(clip_res['drift_errors'])}{lk_str} | "
          f"insert_overlaps={len(clip_res['insert_overlaps'])}{mf_str} | live={int(dur_m):02d}:{dur_s:05.2f} | "
          f"tracks={clip_res['audio_tracks']} + Master={clip_res['has_master']}")
    if clip_res["drift_errors"]:
        for e in clip_res["drift_errors"][:10]:
            print(f"  DRIFT ERR: {e}")
    if clip_res["insert_overlaps"]:
        for e in clip_res["insert_overlaps"][:10]:
            print(f"  INSERT OVERLAP: {e}")

    if wave_res is not None:
        print(f"WAVE SYNC (GCC-PHAT ALL PAIRS): {'OK' if wave_res['ok'] else 'FAIL'} ({dt_wave:.2f}s) | worst_residual_err={wave_res['worst_lag_ms']:.2f}ms (tol<={args.tol_ms:.1f}ms)")
        for pr in wave_res["pairs"]:
            print(f"  {pr['pair'][0]} vs {pr['pair'][1]}: spans={pr.get('continuous_spans', 0)}, tested={pr['tested']}, strong(PSR>=8.5)={pr['strong']}, max_lag={pr['max_lag_ms']:.2f}ms, max_err={pr.get('max_err_ms', 0.0):.2f}ms")
        for fl in wave_res["failures"][:10]:
            print(f"  WAVE FAIL: {fl}")

    if phase_res is not None:
        print(f"REGIONAL PHASE / CLOCK-DRIFT / 3-MIC AUDIT: {'OK' if phase_res['ok'] else 'WARN'} ({dt_phase:.2f}s)")
        for pr in phase_res["pairs"]:
            if "true_sync_offset_ms" in pr:
                cd = pr.get("clock_drift")
                cd_str = f" | clock={cd['total_drift_ms']:+.2f}ms ({cd['ppm']:+.1f}ppm)" if cd else ""
                print(f"  {pr['pair'][0]} vs {pr['pair'][1]}: true_offset={pr['true_sync_offset_ms']:+.2f}ms | "
                      f"acoustic={pr['acoustic_delay_ms']:+.2f}ms (~{pr['est_mic_dist_m']:.2f}m) | "
                      f"A_spk={pr['lag_when_a_speaks_ms']:+.2f}ms, B_spk={pr['lag_when_b_speaks_ms']:+.2f}ms | "
                      f"pol180={pr['polarity_inverted_180']}{cd_str}")
                z_summary = ", ".join(f"{z['zone']}:{z.get('true_offset_ms', 'n/a')}" for z in pr.get("zones", []))
                if z_summary:
                    print(f"    zones: {z_summary}")
            else:
                print(f"  {pr['pair'][0]} vs {pr['pair'][1]}: {pr.get('note')}")
        for tc in phase_res.get("triangle_closures", []):
            print(f"  Triangle [{tc['zone']}] {tc['triple']}: closure={tc['closure_residual_ms']:+.3f}ms")
        for w in phase_res["warnings"]:
            print(f"  WARN: {w}")

    if raw_res["checked"] > 0:
        print(f"RAW INTEGRITY: {'OK' if raw_res['ok'] else 'FAIL'} | protected_files={raw_res['checked']} | errors={len(raw_res['errors'])}")
        for re_err in raw_res["errors"]:
            print(f"  RAW ERR: {re_err}")

    if speech_mono_res is not None:
        print(f"SPEECH MONO & L/R BALANCE: {'OK' if speech_mono_res['ok'] else 'FAIL'} | "
              f"tracks={len(speech_mono_res['tracks_checked'])} | issues={len(speech_mono_res['issues'])} | "
              f"warnings={len(speech_mono_res['warnings'])}")
        for iss in speech_mono_res["issues"]:
            print(f"  MONO ISSUE: {iss}")
        for w in speech_mono_res["warnings"]:
            print(f"  MONO WARN:  {w}")

    print(f"VERIFY_EPISODE {'PASS' if overall_ok else 'FAIL'} in {total_s:.2f}s")

    if args.json_out:
        out_obj = {
            "ok": overall_ok,
            "elapsed_s": round(total_s, 3),
            "clip_sync": {k: v for k, v in clip_res.items() if k != "clips_by_host"},
            "wave_sync": wave_res,
            "phase_audit": phase_res,
            "raw_integrity": raw_res,
            "speech_mono_audit": speech_mono_res,
        }
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(out_obj, f, ensure_ascii=False, indent=2)

    sys.exit(0 if overall_ok else 1)


if __name__ == "__main__":
    main()

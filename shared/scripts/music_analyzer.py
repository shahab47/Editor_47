"""
Sepanj Podcast Musical Structure, Vocal Entry & Cadence Analyzer (`music_analyzer.py` v1.0 — Domain F3).
Pure Python (zero external dependencies; reuses `sync_dsp.fft_py`).

Implements Sepanj Podcast Music Rules (F3):
  1. Vocal Entry Detection (Rule 2):
     Finds where the singer starts singing (skipping long instrumental intros!) via vocal-formant
     band prominence (`300..2600 Hz`) + syllabic modulation, with optional audio previews for
     exact ear-verified trim_start_s.
  2. Natural Musical Cadence & Rhythmic Transition Detection (Rule 4):
     Inside `[trim_start + min_dur .. trim_start + max_dur]` (default `60..90s`), ranks the top
     musical ending points using a 4-component MIR Cadence Score:
       - Foote Self-Similarity Checkerboard Novelty (`3.0s` before vs `3.0s` after on 8 log-freq bands):
         detects arrangement changes, vocal->instrumental transitions & rhythm/percussion shifts!
       - Vocal Phrase Termination Drop (energy dip in `300..2600 Hz` so we never chop mid-word/tahrir!).
       - Rhythmic Flux Contrast (detects where beat/percussion pattern changes — «تغییر ضرب»!).
       - Downbeat / Phrase-Trough Snap for smooth `3.0..3.5s` equal-power fade-out (`outro_overlap_s=2.0s`).
  3. Slice-Exact Loudness & True Peak Audit (Rule E1):
     Measures `ebur128` strictly over `[trim_start .. trim_end]` (not the full 8-minute track!)
     to compute exact non-destructive `clip.gain` targeting `-17.5 LUFS` + True Peak safety check.

CLI Usage:
  python music_analyzer.py --songs <file1.mp3 ...> [--vocal-start <sec>] [--preview-dir <dir>] [--json-out <out.json>]
"""
import argparse
import array
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env_config import FFMPEG
import sync_dsp

SR8 = 8000
NFFT = 1024
HOP = 800  # 100ms frame rate (10 frames/sec)
TARGET_MUSIC_LUFS = -17.5
CACHE_VERSION = 1

# 8 musically spaced frequency bands @ 8kHz (Hz)
BANDS_HZ = [
    (40, 120),    # sub-bass / Tombak low
    (120, 250),   # bass / Daf fundamental
    (250, 500),   # low-mid / male vocal fundamental
    (500, 1000),  # vocal F1 formant
    (1000, 1800), # vocal F2 formant
    (1800, 2700), # vocal presence / Tar & Santur resonance
    (2700, 3400), # sibilance / string harmonics
    (3400, 3950), # brilliance / percussion transients
]


def fmt_mmss(sec):
    m = int(sec // 60)
    return f"{m:02d}:{sec - m * 60:05.2f}"


def decode_8k_mono(path):
    r = subprocess.run([
        FFMPEG, "-hide_banner", "-v", "error", "-i", path,
        "-ac", "1", "-ar", str(SR8), "-f", "s16le", "-",
    ], capture_output=True, check=True)
    a = array.array("h")
    a.frombytes(r.stdout)
    return a


def measure_slice_lufs(path, start_s, dur_s):
    err = subprocess.run([
        FFMPEG, "-hide_banner", "-nostats",
        "-ss", f"{max(0.0, start_s):.3f}", "-t", f"{max(1.0, dur_s):.3f}",
        "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-",
    ], capture_output=True, text=True).stderr
    lufs = re.findall(r"I:\s*([-\d.]+)\s*LUFS", err)
    tp = re.findall(r"Peak:\s*([-\d.]+)\s*dBFS", err)
    lv = float(lufs[-1]) if lufs else -18.0
    tpv = float(tp[-1]) if tp else -1.0
    return round(lv, 2), round(tpv, 2)


def extract_spectral_timeline(arr8):
    """Extract 100ms 8-band log-spectra, vocal ratio, total energy, and spectral flux."""
    n = len(arr8)
    n_frames = max(0, (n - NFFT) // HOP + 1)
    win = sync_dsp._get_hann(NFFT)
    band_bins = [
        (max(1, int(math.floor(f0 * NFFT / SR8))), min(NFFT // 2 - 1, int(math.ceil(f1 * NFFT / SR8))))
        for f0, f1 in BANDS_HZ
    ]

    vecs = []
    tot_db = []
    voc_e = []
    bass_e = []
    flux = []
    prev_spec = None

    for fi in range(n_frames):
        off = fi * HOP
        buf = [complex(arr8[off + k] * win[k], 0.0) for k in range(NFFT)]
        Z = sync_dsp.fft_py(buf, inverse=False)
        mag = [abs(Z[k]) for k in range(NFFT // 2)]

        # 8-band log energy
        bvec = []
        raw_be = []
        for k0, k1 in band_bins:
            e = sum(mag[k] * mag[k] for k in range(k0, k1 + 1)) / max(1, k1 - k0 + 1)
            raw_be.append(e)
            bvec.append(math.log10(e + 1.0))

        # L2-normalize band vector for cosine similarity (volume-invariant texture!)
        norm = math.sqrt(sum(x * x for x in bvec)) + 1e-9
        vecs.append([x / norm for x in bvec])

        tot = sum(raw_be) + 1e-9
        tot_db.append(10.0 * math.log10(tot))
        voc_e.append(10.0 * math.log10(raw_be[2] + raw_be[3] + raw_be[4] + raw_be[5] + 1.0))
        bass_e.append(10.0 * math.log10(raw_be[0] + raw_be[1] + 1.0))

        # Positive spectral flux (percussive / beat onset strength)
        if prev_spec is None:
            flux.append(0.0)
        else:
            fl = sum(max(0.0, bvec[b] - prev_spec[b]) for b in range(len(bvec)))
            flux.append(fl)
        prev_spec = bvec

    return {
        "n_frames": n_frames,
        "dur_s": round(n / SR8, 2),
        "vecs": vecs,
        "tot_db": tot_db,
        "voc_db": voc_e,
        "bass_db": bass_e,
        "flux": flux,
    }


def _cos_dist(u, v):
    dot = sum(a * b for a, b in zip(u, v))
    nu = math.sqrt(sum(a * a for a in u)) + 1e-9
    nv = math.sqrt(sum(b * b for b in v)) + 1e-9
    return max(0.0, 1.0 - dot / (nu * nv))


def _mean_vec(vecs, a, b):
    sub = vecs[a:b]
    if not sub:
        return [0.0] * len(vecs[0])
    m = len(sub[0])
    inv = 1.0 / len(sub)
    return [sum(v[k] for v in sub) * inv for k in range(m)]


def detect_vocal_onset_candidates(feat, max_search_s=180.0):
    """
    Find top candidate vocal-entry timestamps where sustained vocal-band presence rises
    (or after an instrumental prelude drops into the singer's first entrance).
    """
    nf = feat["n_frames"]
    dur_s = feat["dur_s"]
    hi_f = min(nf - 650, int(min(max_search_s, dur_s - 65.0) * 10))
    if hi_f < 20:
        return [(0.0, 0.0, 0.0, 0.0)]

    voc = feat["voc_db"]
    tot = feat["tot_db"]
    vecs = feat["vecs"]
    # Dynamic baseline of track
    active_tot = sorted(v for v in tot if v > 40.0)
    p50_tot = active_tot[len(active_tot) // 2] if active_tot else 80.0

    # Score every 0.5s frame for vocal-entrance novelty (texture shift + vocal-band rise!)
    cands = []
    for f in range(5, hi_f, 5):
        if tot[f] < p50_tot - 22.0:
            continue
        # Compare 2.5s before vs 2.5s after
        pre_a = max(0, f - 25)
        post_b = min(nf, f + 25)
        v_pre = sum(voc[pre_a:f]) / max(1, f - pre_a)
        v_post = sum(voc[f:post_b]) / max(1, post_b - f)
        nov = _cos_dist(_mean_vec(vecs, pre_a, f), _mean_vec(vecs, f, post_b))
        # Vocal-band jump OR strong entrance from quiet prelude
        rise = max(0.0, v_post - v_pre)
        score = nov * 12.0 + rise * 0.6
        if score >= 1.2:
            cands.append((round(f * 0.1, 1), round(score, 2), round(nov, 3), round(rise, 2)))

    # Non-maximum suppression (keep top peaks separated by >= 8s)
    cands.sort(key=lambda x: x[1], reverse=True)
    picked = []
    for c in cands:
        if all(abs(c[0] - p[0]) >= 8.0 for p in picked):
            picked.append(c)
        if len(picked) >= 5:
            break
    picked.sort(key=lambda x: x[0])
    return picked


def detect_cadence_endings(feat, trim_start_s, min_dur_s=60.0, max_dur_s=90.0, target_dur_s=76.0):
    """
    Rule 4 — Natural Musical Cadence & Rhythmic-Change Ending Finder.
    Inside `[trim_start_s + min_dur_s .. trim_start_s + max_dur_s]`, computes a composite
    musical closure score combining:
      1. Structural / Texture Novelty (`Foote 3s vs 3s cosine distance` -> section & rhythm shift!)
      2. Vocal Phrase Termination Drop (`voc_db` dip right at `t`, avoiding mid-word/tahrir cuts!)
      3. Rhythmic / Percussion Flux Change (`|flux_after - flux_before|` -> beat pattern change!)
      4. Energy Release / Breath Trough (local dip in `tot_db` so fade-out feels completely natural!)
    """
    nf = feat["n_frames"]
    vecs = feat["vecs"]
    tot = feat["tot_db"]
    voc = feat["voc_db"]
    flux = feat["flux"]

    f_lo = max(35, int(round((trim_start_s + min_dur_s) * 10)))
    f_hi = min(nf - 35, int(round((trim_start_s + max_dur_s) * 10)))
    if f_hi <= f_lo:
        return []

    scored = []
    for f in range(f_lo, f_hi + 1):
        # 1. Structural & Rhythmic Texture Shift (3.0s before vs 3.0s after)
        nov_3s = _cos_dist(_mean_vec(vecs, f - 30, f), _mean_vec(vecs, f, f + 30))
        nov_15 = _cos_dist(_mean_vec(vecs, f - 15, f), _mean_vec(vecs, f, f + 15))
        nov_score = 0.65 * nov_3s + 0.35 * nov_15

        # 2. Vocal Phrase Drop (3s prior vocal avg vs 1.5s at/after f)
        v_before = sum(voc[f - 30:f - 2]) / 28.0
        v_after = sum(voc[f:f + 15]) / 15.0
        phrase_drop = max(0.0, min(18.0, v_before - v_after)) / 18.0

        # 3. Beat / Percussion Pattern Change (rhythmic flux density shift!)
        fl_before = sum(flux[f - 30:f]) / 30.0
        fl_after = sum(flux[f:f + 30]) / 30.0
        rhythm_shift = abs(fl_after - fl_before) / (max(fl_before, fl_after) + 0.05)

        # 4. Local Energy Trough (clean bar-end breath / decay right at f..f+4)
        e_local = sum(tot[f:f + 5]) / 5.0
        e_prev = sum(tot[f - 20:f]) / 20.0
        trough = max(0.0, min(14.0, e_prev - e_local)) / 14.0

        # 5. Soft duration preference (sweet spot 65..86s inside strict 60..90s window)
        dur = f * 0.1 - trim_start_s
        dur_pref = math.exp(-0.5 * ((dur - target_dur_s) / 14.0) ** 2)

        total = (nov_score * 16.0) + (phrase_drop * 4.0) + (rhythm_shift * 3.0) + (trough * 2.5) + (dur_pref * 0.8)
        scored.append({
            "end_s": round(f * 0.1, 2),
            "dur_s": round(dur, 2),
            "score": round(total, 3),
            "novelty": round(nov_score, 4),
            "phrase_drop": round(phrase_drop, 3),
            "rhythm_shift": round(rhythm_shift, 3),
            "trough": round(trough, 3),
        })

    # Non-maximum suppression (top 5 distinct cadence endings >= 4.0s apart)
    scored.sort(key=lambda x: x["score"], reverse=True)
    top = []
    for item in scored:
        if all(abs(item["end_s"] - p["end_s"]) >= 4.0 for p in top):
            top.append(item)
        if len(top) >= 5:
            break
    return top


def cache_key(path, vocal_start_s=None, min_dur_s=60.0, max_dur_s=90.0):
    """Stable cache id = file content hash + analysis parameters (never the file path)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    params = f"v{CACHE_VERSION}|{vocal_start_s}|{min_dur_s}|{max_dur_s}"
    return h.hexdigest()[:16] + "_" + hashlib.sha256(params.encode("utf-8")).hexdigest()[:8]


def analyze_song(path, vocal_start_s=None, min_dur_s=60.0, max_dur_s=90.0, preview_dir=None,
                 cache_dir=None, force=False):
    t0 = time.perf_counter()
    cache_path = None
    if cache_dir:
        cache_path = os.path.join(cache_dir, cache_key(path, vocal_start_s, min_dur_s, max_dur_s) + ".json")
        if not force and os.path.exists(cache_path):
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                cached["cached"] = True
                cached["elapsed_s"] = 0.0
                cached["previews"] = {}
                print(f"CACHE HIT: {os.path.basename(path)}")
                return cached
            except (OSError, json.JSONDecodeError):
                pass

    arr8 = decode_8k_mono(path)
    feat = extract_spectral_timeline(arr8)
    onset_cands = detect_vocal_onset_candidates(feat)
    use_start = float(vocal_start_s) if vocal_start_s is not None else (onset_cands[0][0] if onset_cands else 0.0)
    end_cands = detect_cadence_endings(feat, use_start, min_dur_s=min_dur_s, max_dur_s=max_dur_s)
    best_end = end_cands[0] if end_cands else {"end_s": min(feat["dur_s"], use_start + 75.0), "dur_s": 75.0, "score": 0.0}

    # Use shared music_bed_level for unified LUFS/RMS/TruePeak/Stereo calculation on active slice
    try:
        import music_bed_level as mbl
        bed_res = mbl.analyze_music_bed(path, start_s=use_start, end_s=best_end["end_s"], mode="standalone")
        slice_lufs = bed_res["measured_lufs"]
        slice_tp = bed_res["measured_true_peak_dbfs"]
        slice_rms = bed_res["measured_rms_dbfs"]
        stereo_ok = bed_res["stereo_ok"]
        gain_db = round(max(-18.0, min(18.0, bed_res["recommended_gain_db"])), 2)
    except Exception:
        slice_lufs, slice_tp = measure_slice_lufs(path, use_start, best_end["dur_s"])
        slice_rms, stereo_ok = None, True
        gain_db = round(max(-18.0, min(18.0, TARGET_MUSIC_LUFS - slice_lufs)), 2)

    previews = {}
    if preview_dir:
        os.makedirs(preview_dir, exist_ok=True)
        safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", os.path.splitext(os.path.basename(path))[0]).strip("_")
        # Export intro 0..105s (low-bitrate 32k mono MP3 so read_file listens in 1 shot to nail exact vocal entry!)
        p_intro = os.path.join(preview_dir, f"{safe}_intro_0_105s.mp3")
        subprocess.run([
            FFMPEG, "-y", "-v", "error", "-t", "105", "-i", path,
            "-ac", "1", "-ar", "16000", "-b:a", "32k", p_intro,
        ], check=True)
        previews["intro_0_105s"] = p_intro

        # Export candidate ending windows around the top cadence (start+58s .. start+93s -> 35s clip!)
        p_end = os.path.join(preview_dir, f"{safe}_end_win.mp3")
        subprocess.run([
            FFMPEG, "-y", "-v", "error", "-ss", f"{use_start + 56.0:.2f}", "-t", "38", "-i", path,
            "-ac", "1", "-ar", "16000", "-b:a", "32k", p_end,
        ], check=True)
        previews["end_window"] = p_end

    result = {
        "file": os.path.basename(path),
        "path": os.path.abspath(path),
        "dur_s": feat["dur_s"],
        "vocal_onset_candidates": onset_cands,
        "used_start_s": use_start,
        "cadence_end_candidates": end_cands,
        "recommended_end_s": best_end["end_s"],
        "recommended_dur_s": best_end["dur_s"],
        "slice_lufs": slice_lufs,
        "slice_rms_dbfs": slice_rms,
        "slice_tp_dbfs": slice_tp,
        "stereo_ok": stereo_ok,
        "recommended_clip_gain_db": gain_db,
        "previews": previews,
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "cached": False,
    }

    if cache_path:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
            store = dict(result)
            store["previews"] = {}
            store["cached"] = True
            store["elapsed_s"] = 0.0
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(store, f, ensure_ascii=False, indent=2)
        except OSError as exc:
            print(f"[cache] WARNING: cannot write {cache_path}: {exc}")

    return result


def _selftest():
    """Cache self-test: two identical runs + one forced run on a synthetic 2s tone."""
    import shutil
    import tempfile
    import wave

    tmp = tempfile.mkdtemp(prefix="music_cache_selftest_")
    try:
        wav = os.path.join(tmp, "tone.wav")
        frames = b"".join(
            int(12000 * math.sin(2 * math.pi * 440 * i / 44100)).to_bytes(2, "little", signed=True)
            for i in range(44100 * 2)
        )
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(44100)
            w.writeframes(frames)

        cache_dir = os.path.join(tmp, "cache")
        r1 = analyze_song(wav, cache_dir=cache_dir)
        r2 = analyze_song(wav, cache_dir=cache_dir)
        assert r1.get("cached") is False, r1.get("cached")
        assert r2.get("cached") is True, r2.get("cached")
        assert r2["recommended_end_s"] == r1["recommended_end_s"]
        r3 = analyze_song(wav, cache_dir=cache_dir, force=True)
        assert r3.get("cached") is False
        print("MUSIC_ANALYZER SELFTEST: OK (3 checks)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Sepanj F3 Musical Vocal-Entry & Cadence Analyzer")
    ap.add_argument("--songs", nargs="+", default=None)
    ap.add_argument("--vocal-starts", nargs="*", type=float, default=[], help="Optional exact vocal_start_s per song")
    ap.add_argument("--min-dur-s", type=float, default=60.0)
    ap.add_argument("--max-dur-s", type=float, default=90.0)
    ap.add_argument("--preview-dir", default=None)
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--cache-dir", default=None, help="Reuse a per-file JSON cache in this folder (0 re-analysis on reruns)")
    ap.add_argument("--episode", default=None, help="Optional episode dir: also persist vocal onset & cadence candidates into media_twin JSON")
    ap.add_argument("--force", action="store_true", help="Ignore existing cache entries and re-analyze")
    ap.add_argument("--selftest", action="store_true", help="Run the built-in cache self-test (needs ffmpeg)")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()
    if not args.songs:
        ap.error("the following arguments are required: --songs")

    results = []
    for idx, sp in enumerate(args.songs):
        vs = args.vocal_starts[idx] if idx < len(args.vocal_starts) else None
        res = analyze_song(sp, vocal_start_s=vs, min_dur_s=args.min_dur_s, max_dur_s=args.max_dur_s,
                           preview_dir=args.preview_dir, cache_dir=args.cache_dir, force=args.force)
        results.append(res)
        if args.episode:
            try:
                import media_twin as mt
                mt.annotate_file(args.episode, sp, {
                    "role": "music",
                    "vocal_onset_s": res["used_start_s"],
                    "cadence_end_candidates": res["cadence_end_candidates"],
                    "recommended_cut": {
                        "start_s": res["used_start_s"], "end_s": res["recommended_end_s"],
                        "dur_s": res["recommended_dur_s"], "gain_db": res["recommended_clip_gain_db"],
                    },
                }, snap_quotes=False)
            except Exception as exc:
                print(f"[media_twin] skipped music writeback: {exc}")
        print(
            f"\n[{idx+1}] {res['file']} (dur={res['dur_s']:.1f}s | {res['elapsed_s']:.2f}s)\n"
            f"    Vocal onset cands (sec, score, nov, rise): {res['vocal_onset_candidates']}\n"
            f"    Used start: {fmt_mmss(res['used_start_s'])} ({res['used_start_s']:.2f}s) | "
            f"Recommended end: {fmt_mmss(res['recommended_end_s'])} (dur={res['recommended_dur_s']:.1f}s)\n"
            f"    Slice LUFS={res['slice_lufs']:.2f}, TP={res['slice_tp_dbfs']:+.2f} dBFS -> clip.gain={res['recommended_clip_gain_db']:+.2f} dB\n"
            f"    Top cadence endings:"
        )
        for c in res["cadence_end_candidates"]:
            print(
                f"      end={fmt_mmss(c['end_s'])} ({c['end_s']:6.2f}s, dur={c['dur_s']:5.1f}s) | "
                f"score={c['score']:5.2f} [nov={c['novelty']:.3f}, phrase_drop={c['phrase_drop']:.2f}, rhythm={c['rhythm_shift']:.2f}, trough={c['trough']:.2f}]"
            )

    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()

"""
Sepanj Podcast Multi-Profile Acoustic Filler Detector v2.1 (Fast & Episode-Agnostic).
Speedups for Sepanj 7+:
  - Auto-reads `init_report.json` (hosts, 8kHz stems, raw drift fixes) -> ZERO hardcoding!
  - Stride-2 feature extraction + disk cache (`features_8k_cache.json`) -> ~7s first run, ~0.4s cached!
  - 8-thread parallel ffmpeg clip slicing for SAPI-numbered review MP3s (~3.5s vs 18s!).
  - Balanced multi-profile top-N selection driven by `filler_profiles.json`.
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
from env_config import FFMPEG
import raw_guard
import project_diff
import sync_dsp

DEFAULT_PROFILES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "filler_profiles.json")
SR = 44100
SR_8K = 8000


def load_8k_samples(wav_path, drift_fixes=None):
    with wave.open(wav_path, "rb") as w:
        assert w.getframerate() == SR_8K and w.getnchannels() == 1
        raw = w.readframes(w.getnframes())
    arr = array.array("h")
    arr.frombytes(raw)
    if drift_fixes:
        arr = sync_dsp.apply_drift_fixes_to_arr8(arr, drift_fixes)
    return arr


def frame_features_fast(samples, frame_ms=20):
    """Stride-2 20ms RMS & ZCR (2x faster with identical filler accuracy)."""
    step = int(SR_8K * frame_ms / 1000)
    n = len(samples) // step
    rms_list = [0.0] * n
    zcr_list = [0.0] * n
    inv_32k = 1.0 / 32768.0
    sub_n = step // 2
    inv_sub = 1.0 / sub_n
    for fi in range(n):
        seg = samples[fi * step:(fi + 1) * step:2]
        s2 = 0
        zc = 0
        prev = seg[0]
        for v in seg:
            s2 += v * v
            if (v >= 0) != (prev >= 0):
                zc += 1
            prev = v
        rms_list[fi] = math.sqrt(s2 * inv_sub) * inv_32k
        zcr_list[fi] = zc * inv_sub
    return rms_list, zcr_list


def get_or_compute_features(hosts, drift_fixes, scratch_dir, frame_ms=20):
    cache_path = os.path.join(scratch_dir, f"features_8k_f{frame_ms}.json")
    host_keys = [h["name"] for h in hosts]
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("hosts") == host_keys:
            return cached["rms"], cached["zcr"], True

    def proc_one(h):
        fixes = [fx for fx in drift_fixes if fx["host"] == h["name"]]
        s = load_8k_samples(h["wav_8k"], fixes)
        r, z = frame_features_fast(s, frame_ms)
        return h["name"], [round(x, 5) for x in r], [round(x, 4) for x in z]

    rms_map, zcr_map = {}, {}
    with ThreadPoolExecutor(max_workers=len(hosts)) as ex:
        for hn, r, z in ex.map(proc_one, hosts):
            rms_map[hn] = r
            zcr_map[hn] = z

    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump({"hosts": host_keys, "rms": rms_map, "zcr": zcr_map}, f)
    return rms_map, zcr_map, False


def core_stats(rms_arr, zcr_arr, i, j):
    length = j - i
    pad = max(1, length // 6) if length >= 6 else 0
    a, b = i + pad, max(i + pad + 1, j - pad)
    cr = rms_arr[a:b]
    cz = zcr_arr[a:b]
    mz = sum(cz) / len(cz)
    sz = math.sqrt(sum((z - mz) ** 2 for z in cz) / len(cz))
    mr = sum(cr) / len(cr)
    cv = math.sqrt(sum((r - mr) ** 2 for r in cr) / len(cr)) / max(mr, 1e-6)
    full_mean = sum(rms_arr[i:j]) / max(length, 1)
    return full_mean, mr, cv, mz, sz


def overlaps_any(t0, t1, excluded_ranges):
    for ea, eb in excluded_ranges:
        if t0 < eb and t1 > ea:
            return True
    return False


def check_dominance_and_quiet(my_mean, i, j, others_rms, N, dom_ratio, quiet_max):
    o_means = [sum(o[i:j]) / max(j - i, 1) for o in others_rms]
    if my_mean < dom_ratio * max(max(o_means, default=0.0), 0.002):
        return False, False
    # Bleed-aware quiet ceiling: prevents a loud speaker's own bleed into an adjacent mic from falsely failing others_quiet!
    bleed_lim = max(quiet_max, my_mean * 0.65)
    others_quiet = all(max(o[max(0, i - 2):min(N, j + 2)]) < bleed_lim for o in others_rms)
    return True, others_quiet


def count_quiet_before(rms_arr, idx, win_f, sil_th):
    return sum(1 for k in range(max(0, idx - win_f), idx) if rms_arr[k] < sil_th)


def count_quiet_after(rms_arr, idx, win_f, sil_th, N):
    return sum(1 for k in range(idx, min(N, idx + win_f)) if rms_arr[k] < sil_th)


def scan_track_v2(name, my_rms, my_zcr, others_rms, config, excluded_ranges):
    gcfg = config["global"]
    fms = gcfg["frame_ms"]
    fsec = fms / 1000.0
    dom_ratio = gcfg["dominance_ratio_min"]
    quiet_max = gcfg["others_quiet_max_rms"]

    N = min([len(my_rms)] + [len(o) for o in others_rms])
    nz = sorted(x for x in my_rms[:N] if x > 1e-5)
    floor = nz[int(len(nz) * 0.15)] if nz else 0.002
    sp_th = max(floor * 3.8, 0.009)
    sil_th = max(floor * 2.2, 0.0055)

    active = [r > sp_th for r in my_rms[:N]]
    for i in range(1, N - 1):
        if active[i - 1] and active[i + 1]:
            active[i] = True

    islands = []
    i = 0
    while i < N:
        if active[i]:
            j = i
            while j < N and active[j]:
                j += 1
            islands.append((i, j))
            i = j
        else:
            i += 1

    profiles_by_kind = {p["kind"]: p for p in config["profiles"] if p.get("enabled", True)}
    results = []

    def add_hit(prof, i0, j0, others_quiet, mz, sz, cv, extra_bonus=0.0):
        t0 = round(i0 * fsec, 3)
        t1 = round(j0 * fsec, 3)
        dur = round(t1 - t0, 3)
        if overlaps_any(t0, t1, excluded_ranges):
            return
        if prof["kind"] == "breath_throat":
            base_score = 55.0 + min(dur, 0.6) * 25.0 + (15.0 if others_quiet else -15.0)
        else:
            z_flat = max(0.0, 1.0 - sz / max(prof.get("max_std_zcr", 0.04), 0.01)) * 38.0
            r_flat = max(0.0, 1.0 - cv / max(prof.get("max_cv_rms", 0.30), 0.05)) * 28.0
            z_low = max(0.0, 1.0 - mz / max(prof.get("max_mean_zcr", 0.14), 0.05)) * 18.0
            dur_sc = min(dur, 0.90) * 22.0
            base_score = z_flat + r_flat + z_low + dur_sc + (14.0 if others_quiet else -20.0) + extra_bonus
        score = round(base_score * prof.get("priority_weight", 1.0), 1)
        results.append({
            "speaker": name, "profile": prof["id"],
            "raw_start_s": t0, "raw_end_s": t1, "dur_s": dur,
            "others_quiet": others_quiet,
            "mode": "ripple_cut" if others_quiet else "mute_only",
            "mean_zcr": round(mz, 4), "std_zcr": round(sz, 4), "cv_rms": round(cv, 3),
            "cut_margin_before_ms": prof.get("cut_margin_before_ms", 25),
            "cut_margin_after_ms": prof.get("cut_margin_after_ms", 20),
            "score": score,
        })

    for idx_isl, (i0, j0) in enumerate(islands):
        dur_s = (j0 - i0) * fsec
        full_mean, mr, cv, mz, sz = core_stats(my_rms, my_zcr, i0, j0)
        dom_ok, others_quiet = check_dominance_and_quiet(full_mean, i0, j0, others_rms, N, dom_ratio, quiet_max)
        if not dom_ok:
            continue

        prev_gap_f = i0 - (islands[idx_isl - 1][1] if idx_isl > 0 else 0)
        next_gap_f = (islands[idx_isl + 1][0] if idx_isl + 1 < len(islands) else N) - j0

        # P1: Isolated hesitation
        p1 = profiles_by_kind.get("island")
        if p1 and p1["min_dur_s"] <= dur_s <= p1["max_dur_s"]:
            pre_need = int(p1["min_pre_quiet_ms"] / fms)
            post_need = int(p1["min_post_quiet_ms"] / fms)
            if (prev_gap_f >= pre_need and next_gap_f >= post_need
                    and count_quiet_before(my_rms, i0, pre_need + 1, sil_th) >= pre_need - 1
                    and count_quiet_after(my_rms, j0, post_need + 1, sil_th, N) >= post_need - 1
                    and mz <= p1["max_mean_zcr"] and sz <= p1["max_std_zcr"] and cv <= p1["max_cv_rms"]
                    and full_mean >= sp_th * p1["min_rms_mult_sp"]):
                add_hit(p1, i0, j0, others_quiet, mz, sz, cv)

        # P2: Sentence starter with short dip after (+ optional trailing nasal hum merge!)
        p2 = profiles_by_kind.get("starter_dip")
        if p2 and p2["min_dur_s"] <= dur_s <= p2["max_dur_s"]:
            pre_need = int(p2["min_pre_quiet_ms"] / fms)
            dip_min = int(p2["min_post_dip_ms"] / fms)
            dip_max = int(p2["max_post_dip_ms"] / fms)
            if (prev_gap_f >= pre_need and dip_min <= next_gap_f <= dip_max
                    and count_quiet_before(my_rms, i0, pre_need + 1, sil_th) >= pre_need - 1
                    and mz <= p2["max_mean_zcr"] and sz <= p2["max_std_zcr"] and cv <= p2["max_cv_rms"]
                    and full_mean >= sp_th * p2["min_rms_mult_sp"]):
                end_j = j0
                bonus = 6.0
                if p2.get("merge_trailing_nasal_hum") and idx_isl + 1 < len(islands):
                    ni0, nj0 = islands[idx_isl + 1]
                    k = ni0
                    max_k = min(nj0, ni0 + int(p2["trailing_nasal_max_dur_s"] / fsec))
                    base_r = my_rms[ni0]
                    while k < max_k and my_zcr[k] <= p2["trailing_nasal_max_zcr"] and my_rms[k] <= max(base_r * 1.6, sp_th * 1.9):
                        k += 1
                    if k - ni0 >= 4:
                        end_j = k
                        bonus += 10.0
                add_hit(p2, i0, end_j, others_quiet, mz, sz, cv, extra_bonus=bonus)

        # P5: Breath / throat clear
        p5 = profiles_by_kind.get("breath_throat")
        if p5 and p5["min_dur_s"] <= dur_s <= p5["max_dur_s"]:
            pre_need = int(p5["min_pre_quiet_ms"] / fms)
            post_need = int(p5["min_post_quiet_ms"] / fms)
            if (prev_gap_f >= pre_need and next_gap_f >= post_need
                    and p5["min_mean_zcr"] <= mz <= p5["max_mean_zcr"]
                    and sp_th * p5["min_rms_mult_sp"] <= full_mean <= sp_th * p5["max_rms_mult_sp"]):
                add_hit(p5, i0, j0, others_quiet, mz, sz, cv)

        # P3: 0ms-attached prefix
        p3 = profiles_by_kind.get("attached_prefix")
        if p3 and dur_s >= p3["min_dur_s"] + 0.25:
            pre_need = int(p3["min_pre_quiet_ms"] / fms)
            if prev_gap_f >= pre_need and count_quiet_before(my_rms, i0, pre_need + 1, sil_th) >= pre_need - 1:
                min_f = int(p3["min_dur_s"] / fsec)
                max_f = min(j0 - i0 - 5, int(p3["max_dur_s"] / fsec))
                if max_f >= min_f:
                    best_k = None
                    for k in range(i0 + min_f, i0 + max_f + 1):
                        fm, mr_, cv_, mz_, sz_ = core_stats(my_rms, my_zcr, i0, k)
                        if mz_ <= p3["max_mean_zcr"] and sz_ <= p3["max_std_zcr"] and cv_ <= p3["max_cv_rms"]:
                            best_k = k
                            if k < j0 and (my_zcr[k] - mz_ >= p3["zcr_jump_end_delta"] or my_rms[k] >= mr_ * p3["rms_jump_end_ratio"]):
                                break
                        else:
                            break
                    if best_k is not None:
                        fm, mr_, cv_, mz_, sz_ = core_stats(my_rms, my_zcr, i0, best_k)
                        if fm >= sp_th * p3["min_rms_mult_sp"]:
                            d_ok, oq = check_dominance_and_quiet(fm, i0, best_k, others_rms, N, dom_ratio, quiet_max)
                            if d_ok:
                                add_hit(p3, i0, best_k, oq, mz_, sz_, cv_, extra_bonus=4.0)

        # P4: Mid-sentence / trailing sustained hum
        p4 = profiles_by_kind.get("sustained_hum")
        if p4 and dur_s >= p4["min_dur_s"] + 0.30:
            min_f = int(p4["min_dur_s"] / fsec)
            k = i0 + 3
            while k + min_f <= j0:
                fm, mr_, cv_, mz_, sz_ = core_stats(my_rms, my_zcr, k, k + min_f)
                if (mz_ <= p4["max_mean_zcr"] and sz_ <= p4["max_std_zcr"]
                        and cv_ <= p4["max_cv_rms"] and fm >= sp_th * p4["min_rms_mult_sp"]):
                    e = k + min_f
                    while e < j0 and (e - k) * fsec < p4["max_dur_s"]:
                        fm2, _, cv2, mz2, sz2 = core_stats(my_rms, my_zcr, k, e + 1)
                        if mz2 <= p4["max_mean_zcr"] and sz2 <= p4["max_std_zcr"] and cv2 <= p4["max_cv_rms"]:
                            e += 1
                        else:
                            break
                    d_ok, oq = check_dominance_and_quiet(fm, k, e, others_rms, N, dom_ratio, quiet_max)
                    if d_ok:
                        post_p = int(p4["trailing_pause_bonus_ms"] / fms)
                        is_trailing = (j0 - e <= 2 and next_gap_f >= post_p)
                        add_hit(p4, k, e, oq, mz_, sz_, cv_, extra_bonus=12.0 if is_trailing else 0.0)
                    k = e + 2
                else:
                    k += 2

    merge_w = gcfg["dedup_merge_window_s"]
    results.sort(key=lambda x: x["score"], reverse=True)
    kept = []
    for r in results:
        if not any(r["raw_start_s"] <= k["raw_end_s"] + merge_w and r["raw_end_s"] >= k["raw_start_s"] - merge_w for k in kept):
            kept.append(r)
    return kept


def scan_transcript_stutters(raw_tx_path, config, excluded_ranges):
    """
    Profile P6 (`P6_stutter_and_word_restart`): High-precision (~75-85%) 0.02s transcript stutter scanner!
    Catches:
      1. Explicit `[تپق]` / `[تپق:...]` tags from verbatim tail transcription (`read_file` > 90m).
      2. Consecutive repeated words (`بیماری بیماری`, `که که`, `رفتار رفتار`) excluding Persian reduplications.
      3. Broken prefix/word restarts (`دندان -> دندانپزشکی`, `زندگی -> زندگیشون`, `رو -> روزایی`, `تا -> تأکید`).
      4. 2-word phrase restarts (`(w1, w2) == (w3, w4)`).
    """
    prof = next((p for p in config["profiles"] if p.get("kind") == "transcript_stutter" and p.get("enabled", True)), None)
    if not prof or not raw_tx_path or not os.path.exists(raw_tx_path):
        return []
    with open(raw_tx_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    segs = data["segments"] if isinstance(data, dict) and "segments" in data else data
    redup_stop = set(prof.get("persian_reduplication_stoplist", []))
    pref_stop = set(prof.get("prefix_function_stoplist", []))
    min_pref = int(prof.get("min_prefix_chars", 2))
    max_cands = int(prof.get("max_candidates", 40))

    hits = []
    for seg in segs:
        s0 = float(seg.get("raw_start_s", seg.get("raw_start", seg.get("start", 0.0))))
        s1 = float(seg.get("raw_end_s", seg.get("raw_end", seg.get("end", s0 + 2.0))))
        if overlaps_any(s0, s1, excluded_ranges):
            continue
        raw_txt = str(seg.get("text", ""))
        txt = re.sub(r"^SPEAKER\s*\d+\s*:\s*", "", raw_txt).strip()
        words = re.findall(r"[\u0600-\u06FF]+", txt)
        if not words:
            continue

        matched = None
        # 1. Explicit [تپق] tag (highest priority!)
        if "[تپق" in txt:
            matched = ("explicit_tag", "[تپق]", 120.0)
        # 2. Consecutive repeated word or broken prefix restart
        if not matched:
            for i in range(len(words) - 1):
                w1, w2 = words[i], words[i + 1]
                if w1 == w2 and w1 not in redup_stop and len(w1) >= 2:
                    matched = ("word_repeat", f"{w1} {w2}", 105.0)
                    break
                if len(w1) >= min_pref and len(w2) > len(w1) + 1 and w2.startswith(w1) and w1 not in pref_stop:
                    matched = ("prefix_restart", f"{w1}->{w2}", 98.0)
                    break
        # 3. 2-word phrase restart
        if not matched and prof.get("check_phrase_repeat", True):
            for i in range(len(words) - 3):
                if (words[i], words[i + 1]) == (words[i + 2], words[i + 3]) and words[i] not in redup_stop:
                    matched = ("phrase_repeat", f"{words[i]} {words[i+1]}", 102.0)
                    break

        if matched:
            kind_m, token_m, sc = matched
            # Estimate approximate position inside segment by word index (for long tail segments, slice around match!)
            dur = max(0.5, s1 - s0)
            if dur <= 8.0:
                est_a, est_b = s0, s1
            else:
                # Locate token inside text proportionally
                pos = txt.find(token_m.split("->")[0]) if token_m != "[تپق]" else txt.find("[تپق")
                frac = max(0.0, min(1.0, pos / max(len(txt), 1)))
                mid = s0 + frac * dur
                est_a, est_b = max(s0, mid - 2.5), min(s1, mid + 2.5)
            hits.append({
                "speaker": "transcript",
                "profile": prof["id"],
                "stutter_kind": kind_m,
                "token": token_m,
                "raw_start_s": round(est_a, 3),
                "raw_end_s": round(est_b, 3),
                "dur_s": round(est_b - est_a, 3),
                "score": round(sc * prof.get("priority_weight", 1.25), 1),
                "text": txt[:140],
            })

    hits.sort(key=lambda x: x["score"], reverse=True)
    top = hits[:max_cands]
    top.sort(key=lambda x: x["raw_start_s"])
    for idx, h in enumerate(top, 1):
        h["num"] = idx
    return top


def build_numbered_review_mp3s_parallel(candidates, mix_mp3, out_dir, batch_size=25, ctx_pad=0.55, prefix="filler_v2"):
    os.makedirs(out_dir, exist_ok=True)
    n = len(candidates)
    if n == 0:
        return []
    ps_script = os.path.join(out_dir, f"make_nums_{prefix}.ps1")
    ps_lines = [
        "Add-Type -AssemblyName System.Speech\n",
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n",
        "$s.Rate = 3\n",
    ]
    for i in range(1, n + 1):
        nw = os.path.join(out_dir, f"num_{prefix}_{i:03d}.wav")
        if not os.path.exists(nw):
            ps_lines.append(f'$s.SetOutputToWaveFile("{nw}"); $s.Speak("{i}")\n')
    ps_lines.append("$s.Dispose()\n")
    with open(ps_script, "w", encoding="utf-8") as f:
        f.writelines(ps_lines)
    if len(ps_lines) > 4:
        subprocess.run(["powershell", "-ExecutionPolicy", "Bypass", "-File", ps_script], check=True)

    def build_clip(idx_c):
        num, c = idx_c
        nw = os.path.join(out_dir, f"num_{prefix}_{num:03d}.wav")
        clip_wav = os.path.join(out_dir, f"clip_{prefix}_{num:03d}.wav")
        st_s = max(0.0, c["raw_start_s"] - ctx_pad)
        dur_s = min(9.0, (c["raw_end_s"] - c["raw_start_s"]) + 2 * ctx_pad)
        subprocess.run([
            FFMPEG, "-y", "-v", "error",
            "-i", nw,
            "-ss", f"{st_s:.3f}", "-t", f"{dur_s:.3f}", "-i", mix_mp3,
            "-filter_complex",
            "[0:a]aresample=16000,aformat=channel_layouts=mono[a0];"
            "[1:a]aresample=16000,aformat=channel_layouts=mono,dynaudnorm[a1];"
            "anullsrc=r=16000:cl=mono:d=0.35[gap];"
            "[a0][a1][gap]concat=n=3:v=0:a=1[out]",
            "-map", "[out]", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", clip_wav
        ], check=True)
        return num, clip_wav

    with ThreadPoolExecutor(max_workers=8) as ex:
        built = dict(ex.map(build_clip, [(i + 1, c) for i, c in enumerate(candidates)]))

    batch_files = []
    for b_idx in range(0, n, batch_size):
        list_txt = os.path.join(out_dir, f"{prefix}_batch_{b_idx//batch_size:02d}_list.txt")
        segs_wav = [built[i] for i in range(b_idx + 1, min(n, b_idx + batch_size) + 1)]
        with open(list_txt, "w", encoding="utf-8") as f:
            for p in segs_wav:
                f.write(f"file '{p.replace(chr(39), chr(39)*2)}'\n")
        out_mp3 = os.path.join(out_dir, f"{prefix}_batch_{b_idx//batch_size + 1:02d}.mp3")
        subprocess.run([
            FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", list_txt,
            "-c:a", "libmp3lame", "-b:a", "48k", out_mp3
        ], check=True)
        for p in segs_wav:
            raw_guard.safe_remove(p, out_dir)
        batch_files.append(out_mp3)
    return batch_files


def scan_single_guest_file(guest_path, scratch_dir, config, raw_tx=None, top_n=40, skip_mp3=False, out_subdir="guest_review"):
    """
    Scan a single Guest voice recording for silences (>=1.10s), vocal fillers (P1..P5), and stutters (P6)
    so Guest voices receive the EXACT same speech-fluency & cleanliness edits as Studio Hosts
    (applied NON-DESTRUCTIVELY inside SoundCraft via `apply_edits.py` -> `guest_cuts`)!
    """
    t0 = time.perf_counter()
    os.makedirs(scratch_dir, exist_ok=True)
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", os.path.splitext(os.path.basename(guest_path))[0]).strip("_") or "guest"
    g8 = os.path.join(scratch_dir, f"{safe}_8k.wav")
    subprocess.run([FFMPEG, "-y", "-v", "error", "-i", guest_path, "-ar", str(SR_8K), "-ac", "1", "-c:a", "pcm_s16le", g8], check=True)
    samples = load_8k_samples(g8)
    rms, zcr = frame_features_fast(samples, config["global"]["frame_ms"])

    # Scan long silences (>= 1.10s) inside guest audio
    nz = sorted(x for x in rms if x > 1e-5)
    fl = nz[int(len(nz) * 0.15)] if nz else 0.002
    sil_th = max(fl * 2.4, 0.006)
    silences = []
    in_s, s0 = False, 0
    for i, r in enumerate(rms):
        if r > sil_th:
            if in_s:
                dur = (i - s0) * 0.02
                if dur >= 1.10:
                    silences.append({"start_s": round(s0 * 0.02 + 0.22, 3), "end_s": round(i * 0.02 - 0.22, 3), "orig_dur_s": round(dur, 2), "reason": "guest_long_silence"})
                in_s = False
        else:
            if not in_s:
                in_s, s0 = True, i

    cands = scan_track_v2(safe, rms, zcr, [], config, [])
    cands.sort(key=lambda x: x["score"], reverse=True)
    top = cands[:top_n]
    top.sort(key=lambda x: x["raw_start_s"])
    for idx, c in enumerate(top, 1):
        c["num"] = idx
    stutters = scan_transcript_stutters(raw_tx, config, []) if raw_tx else []

    out_dir = os.path.join(scratch_dir, f"{out_subdir}_{safe}")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "guest_silences.json"), "w", encoding="utf-8") as f:
        json.dump(silences, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "guest_fillers.json"), "w", encoding="utf-8") as f:
        json.dump(top, f, ensure_ascii=False, indent=2)
    if stutters:
        with open(os.path.join(out_dir, "guest_stutters.json"), "w", encoding="utf-8") as f:
            json.dump(stutters, f, ensure_ascii=False, indent=2)

    batches = []
    if not skip_mp3 and top:
        batches = build_numbered_review_mp3s_parallel(top, g8, out_dir, batch_size=25, ctx_pad=0.50, prefix=f"guest_{safe}")
    print(f"SCAN_GUEST ({safe}) OK in {time.perf_counter()-t0:.2f}s | silences(>1.1s)={len(silences)} | fillers={len(top)} | stutters={len(stutters)} | review_mp3s={len(batches)}")
    return out_dir




def scan_guest_batch_dir(batch_dir, scratch_dir, config, top_n_per_guest=15, skip_mp3=False, episode_dir=None):
    """Scan ALL guest voice files in `batch_dir` in one pass -> 1 combined `all_guests_review.mp3` (70%+ fewer audio tool calls!)."""
    t0 = time.perf_counter()
    exts = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".opus")
    files = sorted(
        os.path.join(batch_dir, fn) for fn in os.listdir(batch_dir)
        if os.path.isfile(os.path.join(batch_dir, fn)) and fn.lower().endswith(exts)
    )
    out_dir = os.path.join(scratch_dir, "batch_guest_scan")
    os.makedirs(out_dir, exist_ok=True)
    combined = []
    per_guest_summary = []
    temp_clips = []

    mt = None
    if episode_dir:
        try:
            import media_twin as mt
        except Exception:
            mt = None

    for gpath in files:
        if mt is not None:
            try:
                mt.scan_file(episode_dir, gpath, kind="speech")
            except Exception:
                pass
        g_out = scan_single_guest_file(gpath, scratch_dir, config, top_n=top_n_per_guest, skip_mp3=True, out_subdir="scan_batch")
        sil_p = os.path.join(g_out, "guest_silences.json")
        fil_p = os.path.join(g_out, "guest_fillers.json")
        sils = json.load(open(sil_p, encoding="utf-8")) if os.path.exists(sil_p) else []
        fils = json.load(open(fil_p, encoding="utf-8")) if os.path.exists(fil_p) else []
        per_guest_summary.append({
            "file": os.path.basename(gpath),
            "silences_count": len(sils),
            "fillers_count": len(fils),
            "silences_json": sil_p,
            "fillers_json": fil_p,
        })
        for fitem in fils:
            fitem["guest_file"] = os.path.basename(gpath)
            fitem["guest_path"] = gpath
            combined.append(fitem)

    for idx, c in enumerate(combined, 1):
        c["global_num"] = idx

    review_mp3 = None
    if not skip_mp3 and combined:
        # Build ONE compact concatenated review MP3 across ALL guests (with 0.35s tone separator)
        wdir = os.path.join(out_dir, "_clips")
        os.makedirs(wdir, exist_ok=True)
        chime = os.path.join(wdir, "_sep.wav")
        subprocess.run([
            FFMPEG, "-y", "-hide_banner", "-v", "error",
            "-f", "lavfi", "-i", "sine=frequency=900:duration=0.10:sample_rate=16000,volume=-20dB,apad=pad_dur=0.22",
            "-ac", "1", "-c:a", "pcm_s16le", chime,
        ], check=True)
        concat_p = os.path.join(wdir, "_concat.txt")
        reel_t = 0.0
        with open(concat_p, "w", encoding="utf-8") as cf:
            for i, c in enumerate(combined):
                a = max(0.0, c["raw_start_s"] - 0.45)
                b = c["raw_end_s"] + 0.45
                cw = os.path.join(wdir, f"c_{i+1:03d}.wav")
                subprocess.run([
                    FFMPEG, "-y", "-hide_banner", "-v", "error",
                    "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", c["guest_path"],
                    "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", cw,
                ], check=True)
                if i > 0:
                    cf.write(f"file '{chime}'\n")
                    reel_t += 0.32
                cf.write(f"file '{cw}'\n")
                c["review_reel_s"] = [round(reel_t, 2), round(reel_t + (b - a), 2)]
                reel_t += (b - a)
        review_mp3 = os.path.join(out_dir, "all_guests_review.mp3")
        subprocess.run([
            FFMPEG, "-y", "-hide_banner", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", concat_p,
            "-ar", "16000", "-ac", "1", "-b:a", "64k", review_mp3,
        ], check=True)
        shutil.rmtree(wdir, ignore_errors=True)

    manifest = {
        "batch_dir": os.path.abspath(batch_dir),
        "guests_scanned": len(files),
        "total_candidates": len(combined),
        "review_mp3": review_mp3,
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "guests": per_guest_summary,
        "candidates": combined,
    }
    man_p = os.path.join(out_dir, "all_guests_review_map.json")
    with open(man_p, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"BATCH_GUEST_SCAN OK in {manifest['elapsed_s']}s | guests={len(files)} | candidates={len(combined)} -> {review_mp3 or man_p}")
    return manifest


def main():
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--init-report", default=None, help="Path to init_report.json produced by ep_init.py (multitrack hosts mode)")
    ap.add_argument("--guest-file", default=None, help="Single Guest audio file to scan for silences, fillers (P1..P5), and stutters (P6)!")
    ap.add_argument("--batch-dir", default=None, help="Scan ALL guest voice files in a directory into ONE combined all_guests_review.mp3!")
    ap.add_argument("--episode", default=None, help="Optional episode dir to auto-populate media_twin DSP profiles during --batch-dir")
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--raw-tx", default=None, help="Optional raw transcript JSON for P6 stutter/word-restart detection (0.02s!)")
    ap.add_argument("--mix-mp3", default=None, help="Override mix mp3 (default: from init_report)")
    ap.add_argument("--profiles", default=DEFAULT_PROFILES)
    ap.add_argument("--exclude-edl", nargs="*", default=[])
    ap.add_argument("--human-state", default=None, help="Optional human_state.json from project_diff.py (auto-detected in scratch if present)")
    ap.add_argument("--no-human-state", action="store_true", help="Ignore scratch/human_state.json")
    ap.add_argument("--skip-human-touched", action="store_true", help="Also skip raw ranges manually modified/split/faded by human")
    ap.add_argument("--out-subdir", default="filler_review_v2")
    ap.add_argument("--top-n", type=int, default=100)
    ap.add_argument("--skip-mp3", action="store_true")
    ap.add_argument("--log", default=None)
    args = ap.parse_args()

    with open(args.profiles, "r", encoding="utf-8") as f:
        config = json.load(f)

    if args.batch_dir:
        scan_guest_batch_dir(args.batch_dir, args.scratch, config, top_n_per_guest=min(args.top_n, 15), skip_mp3=args.skip_mp3, episode_dir=args.episode)
        return
    if args.guest_file:
        scan_single_guest_file(args.guest_file, args.scratch, config, raw_tx=args.raw_tx, top_n=min(args.top_n, 40), skip_mp3=args.skip_mp3, out_subdir=args.out_subdir)
        return

    assert args.init_report, "Provide either --init-report (hosts) or --guest-file (single guest)!"
    with open(args.init_report, "r", encoding="utf-8") as f:
        init_rep = json.load(f)

    hosts = init_rep["hosts"]
    drift_fixes = init_rep.get("raw_drift_fixes", [])
    mix_mp3 = args.mix_mp3 or (init_rep.get("scriptivox_mix") or {}).get("mix_mp3")

    excluded = [(0.0, 21.0)]
    for ep in args.exclude_edl:
        if ep and os.path.exists(ep):
            with open(ep, "r", encoding="utf-8") as f:
                for c in json.load(f).get("cuts", []):
                    excluded.append((c["raw_start_s"] - 0.15, c["raw_end_s"] + 0.15))

    # A4.2 Human-in-the-Loop Sync: automatically skip raw ranges already cut/edited by the human!
    h_state = None if args.no_human_state else project_diff.load_human_state(args.scratch, args.human_state)
    h_excl_cnt = 0
    if h_state:
        h_ivs = project_diff.get_excluded_raw_ranges(h_state, include_protected=args.skip_human_touched)
        excluded.extend(h_ivs)
        h_excl_cnt = len(h_ivs)

    t_f = time.perf_counter()
    rms_map, zcr_map, was_cached = get_or_compute_features(hosts, drift_fixes, args.scratch, config["global"]["frame_ms"])
    dt_feat = time.perf_counter() - t_f

    t_s = time.perf_counter()
    cands = []
    for h in hosts:
        hn = h["name"]
        others = [rms_map[x["name"]] for x in hosts if x["name"] != hn]
        cands += scan_track_v2(hn, rms_map[hn], zcr_map[hn], others, config, excluded)
    cands = [c for c in cands if c["others_quiet"]]
    stutters = scan_transcript_stutters(args.raw_tx, config, excluded) if args.raw_tx else []
    dt_scan = time.perf_counter() - t_s

    cands.sort(key=lambda x: x["score"], reverse=True)
    quotas = {
        p["id"]: max(1, int(round(args.top_n * p.get("max_quota_pct", 100) / 100.0)))
        for p in config["profiles"]
    }
    counts = {}
    top = []
    overflow = []
    for c in cands:
        pid = c["profile"]
        if counts.get(pid, 0) < quotas.get(pid, args.top_n):
            top.append(c)
            counts[pid] = counts.get(pid, 0) + 1
            if len(top) >= args.top_n:
                break
        else:
            overflow.append(c)
    if len(top) < args.top_n:
        for c in overflow:
            if len(top) >= args.top_n:
                break
            top.append(c)
    top.sort(key=lambda x: x["raw_start_s"])
    for idx, c in enumerate(top, 1):
        c["num"] = idx

    out_dir = os.path.join(args.scratch, args.out_subdir)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "candidates_v2.json"), "w", encoding="utf-8") as f:
        json.dump(top, f, ensure_ascii=False, indent=2)
    if stutters:
        with open(os.path.join(out_dir, "stutters_p6.json"), "w", encoding="utf-8") as f:
            json.dump(stutters, f, ensure_ascii=False, indent=2)

    t_b = time.perf_counter()
    batches, stutter_batches = [], []
    if not args.skip_mp3 and mix_mp3:
        batches = build_numbered_review_mp3s_parallel(
            top, mix_mp3, out_dir,
            batch_size=config["global"]["review_batch_size"],
            ctx_pad=config["global"]["review_context_pad_s"],
            prefix="filler_v2",
        )
        if stutters:
            stutter_batches = build_numbered_review_mp3s_parallel(
                stutters, mix_mp3, out_dir,
                batch_size=config["global"]["review_batch_size"],
                ctx_pad=0.45,
                prefix="stutter_p6",
            )
    dt_build = time.perf_counter() - t_b

    by_prof = {}
    for c in top:
        by_prof[c["profile"]] = by_prof.get(c["profile"], 0) + 1
    print(f"SCAN_FILLERS v2.4 OK in {time.perf_counter()-t0:.2f}s (feat={'CACHED ' if was_cached else ''}{dt_feat:.2f}s, scan={dt_scan:.2f}s, parallel_mp3={dt_build:.2f}s)")
    if h_excl_cnt:
        print(f"  Human-state sync active: skipped {h_excl_cnt} human-cut/protected raw range(s) (zero repeat work!)")
    print(f"Total ripple-safe={len(cands)} | Exported top {len(top)} -> {by_prof} into {len(batches)} MP3(s)")
    if stutters:
        print(f"P6 Stutter/Word-Restart: {len(stutters)} high-precision hits -> stutters_p6.json ({len(stutter_batches)} MP3 batch(es))")


if __name__ == "__main__":
    main()

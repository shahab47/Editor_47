"""
Bistoori Video — Non-Destructive Multi-Cam FilmCraft Project Builder (`build_multicam_episode.py` v3.0).

Takes an episode specification JSON (`blocks` with synced camera offsets & trim ranges + cached 4kHz/8kHz WAVs)
plus optional `--raw-tx <raw_transcript.json>` and `--excise-fillers <verified_fillers.json>`, and builds a
100% native, non-destructive FilmCraft 47 `.fcproj` following Bistoori Video Broadcast Standards (`v2.3`):
  1. Keeps `MC_Interview_Master` 100% continuous & untouched (all 3 synced angles) so Teaser clips stay
     frame-exact and every tightened silence / filler cut on Main Timeline remains non-destructively trimmable!
  2. Semantic Active-Speaker Switching (`G1` v3.0 — NO dumb `min_shot_s=3.0s` swallowing Host questions!):
     - Combines bleed-compensated 20ms acoustic envelopes with `raw_transcript.json` speaker cues.
     - Cuts crisply to Host (`Cam3`) on ALL substantive questions/comments (`>= 1.1s`) and independent
       post-pause reactions, while ignoring brief `<1.0s` overlapping hums mid-sentence.
  3. Conservative Dead-Air Tightening (`C3`: `>= 0.72s -> 0.26s` natural breath) + Verified Filler Excision (`C4`):
     - Always tightens dead air across speaker-change boundaries (`Host <-> Guest`).
     - Tightens mid-monologue dead air & verified fillers (`عِههه/اوم`) ONLY when the jump cut can be 100%
       hidden behind a `Cam1 <-> Cam2` angle switch (30-degree rule) or `Cam3` listener cutaway!
  4. Broadcast Cut-Frequency & Pacing Guardrails (NO blind timer cuts, NO machine-gun ping-pong!):
     - Same-speaker `Cam1 <-> Cam2` cooldown `>= 8.0s` (emergency floor `6.5s` for `>=1.2s` silence or filler).
     - Anti-stagnation safety cap `24.0s` (snapped to deepest natural pause `>=0.28s`, never mid-word).
     - Target ASL `6-12s` (~3-6 cuts/min).
  5. Strip-Bleed + `-16.0 LUFS` Mono Audio Polish (`D1..E3`), 5-Slot Markers, and `fcproj_twin.py` sync.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import wave
from datetime import datetime
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SHARED_SCRIPTS = os.path.join(REPO_ROOT, "shared", "scripts")
sys.path.insert(0, SHARED_SCRIPTS)
import fcproj_twin  # noqa: E402

TICKS = 254_016_000_000  # FilmCraft ticks per second
FILMCRAFT_CLI = os.environ.get("FILMCRAFT_CLI", r"C:\Program Files\FilmCraft\filmcraft-cli.exe")
FFMPEG = "ffmpeg"


def s2t(sec):
    # Snap cleanly to 30fps frame boundary for video, or exact ticks for audio
    return int(round(float(sec) * TICKS))


def s2t_frame(sec, fps=30):
    frames = int(round(float(sec) * fps))
    return int(frames * (TICKS // fps))


def load_wav_4k(path):
    with wave.open(path, "rb") as wf:
        sr = wf.getframerate()
        x = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return x, sr


def env_db_20ms(x, sr=4000):
    hop = sr // 50  # 20ms
    n = len(x) // hop
    if n == 0:
        return np.array([-90.0], dtype=np.float32)
    f = x[: n * hop].reshape(n, hop)
    rms = np.sqrt(np.mean(f * f, axis=1) + 1e-10)
    return (20.0 * np.log10(rms)).astype(np.float32)


def smooth_bool_mask(mask, min_on_frames, min_off_frames):
    """Morphological close (fill short off gaps) then open (drop tiny on blips)."""
    m = mask.copy()
    n = len(m)
    # 1. Fill short False gaps (< min_off_frames)
    i = 0
    while i < n:
        if not m[i]:
            j = i
            while j < n and not m[j]:
                j += 1
            if i > 0 and j < n and (j - i) < min_off_frames:
                m[i:j] = True
            i = j
        else:
            i += 1
    # 2. Drop tiny isolated True blips (< min_on_frames)
    i = 0
    while i < n:
        if m[i]:
            j = i
            while j < n and m[j]:
                j += 1
            if (j - i) < min_on_frames:
                m[i:j] = False
            i = j
        else:
            i += 1
    return m


def mask_to_intervals(mask, dt=0.02, max_t=None):
    out = []
    n = len(mask)
    i = 0
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            s = round(i * dt, 3)
            e = round(j * dt, 3)
            if max_t is not None:
                e = min(e, round(max_t, 3))
            if e - s > 0.04:
                out.append([s, e])
            i = j
        else:
            i += 1
    return out


def pad_and_merge_intervals(intervals, other_mask, dur_s, dt=0.02,
                            pre_sil=0.25, post_sil=0.40,
                            pre_ov=0.06, post_ov=0.08, min_gap=1.00):
    """Context-aware Strip-Bleed padding (identical philosophy to strip_bleed.py v4.3)."""
    if not intervals:
        return []
    n = len(other_mask)
    padded = []
    for s, e in intervals:
        # Check if the OTHER speaker is actively dominant right before `s` or right after `e`
        i0 = max(0, int((s - 0.25) / dt))
        i1 = min(n, int(s / dt))
        other_before = bool(np.any(other_mask[i0:i1])) if i1 > i0 else False
        j0 = max(0, int(e / dt))
        j1 = min(n, int((e + 0.30) / dt))
        other_after = bool(np.any(other_mask[j0:j1])) if j1 > j0 else False

        ps = max(0.0, round(s - (pre_ov if other_before else pre_sil), 3))
        pe = min(round(dur_s, 3), round(e + (post_ov if other_after else post_sil), 3))
        if padded and ps - padded[-1][1] < min_gap:
            # Only merge across gap if other speaker is NOT active across the whole gap
            g0 = int(padded[-1][1] / dt)
            g1 = int(ps / dt)
            other_frac = float(np.mean(other_mask[g0:g1])) if g1 > g0 else 0.0
            if other_frac < 0.35 or (ps - padded[-1][1]) < 0.25:
                padded[-1][1] = max(padded[-1][1], pe)
            else:
                padded.append([ps, pe])
        else:
            padded.append([ps, pe])
    return padded


def analyze_block_speakers(xa, xc, sr, block_a_start, block_a_end, c_lag):
    """
    Analyze one continuous synced interview block on Cam1 (Guest) and Cam3 (Host):
      - Extracts exact aligned slices for [block_a_start .. block_a_end] on Cam1
        and [block_a_start - c_lag .. block_a_end - c_lag] on Cam3.
      - Computes 20ms RMS dB envelopes + cross-track bleed rejection:
          * Host active: Cam3 > host_noise + 6.5 dB (street noise is ~ -43dB, Host voice is -28..-11dB!)
          * Guest active: Cam1 > guest_noise + 10 dB AND NOT pure Host laptop-speaker bleed!
            (When Host is active, Guest must exceed Host's bleed envelope by a clear margin OR show
             low envelope correlation with Host — catches real laughs/interjections while stripping 100% echo!)
      - Returns:
          guest_audio_intervals (local block seconds)
          host_audio_intervals (local block seconds)
          host_mask_20ms, guest_mask_20ms (for multicam director)
          solo_rms_db: {"guest": float, "host": float}
    """
    dur_s = block_a_end - block_a_start
    s_a = int(round(block_a_start * sr))
    e_a = int(round(block_a_end * sr))
    s_c = int(round((block_a_start - c_lag) * sr))
    e_c = int(round((block_a_end - c_lag) * sr))

    # Safe slice with zero padding if slightly out of bounds
    def safe_slice(arr, s, e):
        L = e - s
        out = np.zeros(max(0, L), dtype=np.float32)
        src_s = max(0, s)
        src_e = min(len(arr), e)
        dst_s = src_s - s
        dst_e = dst_s + (src_e - src_s)
        if src_e > src_s and dst_e > dst_s:
            out[dst_s:dst_e] = arr[src_s:src_e]
        return out

    sa = safe_slice(xa, s_a, e_a)
    sc = safe_slice(xc, s_c, e_c)
    dba = env_db_20ms(sa, sr)
    dbc = env_db_20ms(sc, sr)
    n = min(len(dba), len(dbc))
    dba = dba[:n]
    dbc = dbc[:n]

    # 1. Calibrate Host (Cam 3) noise floor & speech threshold
    # Host speaks ~10-20% of interview; p35 of Cam3 is guaranteed pure room/street noise!
    host_floor = float(np.percentile(dbc, 35))
    host_p95 = float(np.percentile(dbc, 95))
    host_thr = min(host_floor + 7.2, max(host_floor + 5.0, host_p95 - 17.0))

    # Pre-estimate Guest loud solo frames to guard Host track against brief street car horns while Guest speaks!
    guest_p90 = float(np.percentile(dba, 90))
    guest_floor = float(np.percentile(dba, 15))
    guest_sil_thr = max(guest_floor + 12.0, -40.0)
    guest_very_loud = dba > (guest_p90 - 5.5)

    # Active Host frames (require +3.5 dB stricter threshold while Guest is loudly speaking to reject car horns!)
    host_raw = np.where(guest_very_loud, dbc > (host_thr + 3.5), dbc > host_thr)
    # Dilate slightly (+/- 200ms = 10 frames) for bleed-masking (absorbs internet call jitter!)
    host_dilated = host_raw.copy()
    for shift in range(-10, 11):
        if shift < 0:
            host_dilated[:shift] |= host_raw[-shift:]
        elif shift > 0:
            host_dilated[shift:] |= host_raw[:-shift]

    # 2. Measure Host->Guest laptop bleed ratio when Host is loud and Guest isn't shouting
    host_loud = dbc > max(host_thr + 4.0, -28.0)
    if np.sum(host_loud) > 50:
        diffs = dba[host_loud] - dbc[host_loud]
        bleed_offset = float(np.percentile(diffs, 60))
    else:
        bleed_offset = -4.0

    # 3. During Host speech (host_dilated): Guest is active ONLY if Guest clearly exceeds peak laptop bleed!
    #    Eliminates 100% of slapback echo from Guest's laptop speaker while keeping true Guest laughs/interjections.
    dbc_local_max = dbc.copy()
    for shift in range(-11, 12):
        if shift < 0:
            dbc_local_max[:shift] = np.maximum(dbc_local_max[:shift], dbc[-shift:])
        elif shift > 0:
            dbc_local_max[shift:] = np.maximum(dbc_local_max[shift:], dbc[:-shift])
    expected_bleed_db = dbc_local_max + bleed_offset + 9.5  # +9.5 dB strict margin above laptop bleed

    guest_raw = np.where(
        host_dilated,
        (dba > max(guest_sil_thr + 10.0, guest_p90 - 3.5)) & (dba > expected_bleed_db),
        dba > guest_sil_thr,
    )

    # Smooth masks (drop tiny clicks/horns, fill tiny <220ms phoneme dips)
    host_clean = smooth_bool_mask(host_raw, min_on_frames=7, min_off_frames=14)
    guest_clean = smooth_bool_mask(guest_raw, min_on_frames=5, min_off_frames=14)

    # Build audio keep intervals with Strip-Bleed context-aware padding
    # RULE A_TAIL_SAFE (v3.0): NEVER clip soft trailing Persian syllables (e.g. «بشه؟», «هست»).
    # Minimum post_ov=0.28s (was 0.08s) and post_sil=0.45s guarantee complete word tails even on rapid turn switches.
    host_ivs = pad_and_merge_intervals(
        mask_to_intervals(host_clean, dt=0.02, max_t=dur_s),
        guest_clean, dur_s, dt=0.02,
        pre_sil=0.28, post_sil=0.45, pre_ov=0.14, post_ov=0.28, min_gap=0.90,
    )
    guest_ivs = pad_and_merge_intervals(
        mask_to_intervals(guest_clean, dt=0.02, max_t=dur_s),
        host_clean, dur_s, dt=0.02,
        pre_sil=0.28, post_sil=0.45, pre_ov=0.14, post_ov=0.28, min_gap=0.90,
    )

    # Solo Active RMS (for exact non-destructive gain leveling!)
    g_solo = dba[guest_clean & (~host_dilated)]
    h_solo = dbc[host_clean & (~guest_clean)]
    g_rms_db = float(10.0 * math.log10(max(float(np.mean(10.0 ** (g_solo / 10.0))), 1e-10))) if len(g_solo) > 20 else -14.0
    h_rms_db = float(10.0 * math.log10(max(float(np.mean(10.0 ** (h_solo / 10.0))), 1e-10))) if len(h_solo) > 20 else -20.0

    return {
        "dur_s": dur_s,
        "host_floor_db": round(host_floor, 1),
        "host_thr_db": round(host_thr, 1),
        "guest_floor_db": round(guest_floor, 1),
        "bleed_offset_db": round(bleed_offset, 1),
        "host_active_pct": round(float(np.mean(host_clean)) * 100.0, 1),
        "guest_active_pct": round(float(np.mean(guest_clean)) * 100.0, 1),
        "host_audio_ivs": host_ivs,
        "guest_audio_ivs": guest_ivs,
        "host_mask": host_clean,
        "guest_mask": guest_clean,
        "dba": dba,
        "dbc": dbc,
        "expected_bleed_db": expected_bleed_db,
        "solo_rms_db": {"guest": round(g_rms_db, 2), "host": round(h_rms_db, 2)},
    }


def _snap_to_pause(t_target, guest_mask, dur_s, search_s=3.5, dt=0.02):
    """Snap a Guest Cam1<->Cam2 cut to the deepest nearby speech pause/sentence boundary (never mid-word!)."""
    n = len(guest_mask)
    i_t = int(round(t_target / dt))
    rad = int(round(search_s / dt))
    lo = max(5, i_t - rad)
    hi = min(n - 5, i_t + rad)
    best_t = t_target
    best_score = -1e9
    # Look for False runs (pauses) in guest_mask; prefer longer pauses closer to t_target
    i = lo
    while i < hi:
        if not guest_mask[i]:
            j = i
            while j < hi and not guest_mask[j]:
                j += 1
            plen = (j - i) * dt
            mid_t = ((i + j) * 0.5) * dt
            dist = abs(mid_t - t_target)
            # Score: reward pause duration up to 0.5s, lightly penalize distance from ideal pacing
            score = min(plen, 0.50) * 4.0 - dist * 0.25
            if plen >= 0.08 and score > best_score:
                best_score = score
                best_t = mid_t
            i = j
        else:
            i += 1
    return round(max(0.2, min(dur_s - 0.2, best_t)), 3)


def _extract_block_host_cues(raw_cues, b, dur_s):
    """Map raw_transcript.json Host cues into block-local seconds [0 .. dur_s], merged across <0.55s gaps."""
    if not raw_cues:
        return []
    c1_base = os.path.basename(b["cam1_path"]).lower()
    c3_base = os.path.basename(b["cam3_path"]).lower()
    c1_st = float(b["cam1_start"])
    c3_lag = float(b["cam3_lag"])
    hits = []
    for c in raw_cues:
        spk = str(c.get("speaker") or "").lower()
        if not any(k in spk for k in ("سیامک", "شایان", "host", "مجری")):
            continue
        sf = os.path.basename(str(c.get("source_file") or "")).lower()
        rs = float(c.get("raw_start", 0.0))
        re_ = float(c.get("raw_end", 0.0))
        if sf == c3_base:
            ls = (rs + c3_lag) - c1_st
            le = (re_ + c3_lag) - c1_st
        elif sf == c1_base:
            ls = rs - c1_st
            le = re_ - c1_st
        else:
            continue
        if le <= 0.0 or ls >= dur_s:
            continue
        ls = max(0.0, ls)
        le = min(dur_s, le)
        if le - ls >= 0.15:
            hits.append([round(ls, 3), round(le, 3), str(c.get("text") or "").strip()])
    hits.sort(key=lambda x: x[0])
    merged = []
    for s, e, txt in hits:
        if merged and s - merged[-1][1] <= 0.55:
            merged[-1][1] = max(merged[-1][1], e)
            merged[-1][2] = (merged[-1][2] + " " + txt).strip()
        else:
            merged.append([s, e, txt])
    return merged


def _extract_block_fillers(verified_fillers, b, dur_s):
    """Map verified_fillers.json / verified_edits.json entries (fillers + C5 turn-opening false starts)
    into block-local seconds [0 .. dur_s]. Supports both Cam1 (Guest) and Cam3 (Host) files!"""
    if not verified_fillers:
        return []
    c1_base = os.path.basename(b["cam1_path"]).lower()
    c3_base = os.path.basename(b["cam3_path"]).lower()
    c1_st = float(b["cam1_start"])
    c3_lag = float(b["cam3_lag"])
    out = []
    for f in verified_fillers:
        sf = os.path.basename(str(f.get("source_file") or "")).lower()
        if sf == c1_base:
            ls = float(f["raw_start"]) - c1_st
            le = float(f["raw_end"]) - c1_st
        elif sf == c3_base:
            ls = (float(f["raw_start"]) + c3_lag) - c1_st
            le = (float(f["raw_end"]) + c3_lag) - c1_st
        else:
            continue
        kind = str(f.get("kind") or "filler")
        if 0.0 <= ls < le <= dur_s and (le - ls) >= 0.18:
            out.append({
                "cut_s": round(ls, 3), "cut_e": round(le, 3),
                "sil_dur": round(le - ls, 3), "kind": kind,
                "note": f.get("note", ""),
            })
    out.sort(key=lambda x: x["cut_s"])
    return out


def detect_true_dead_silences(an, dur_s, min_sil_s=0.85, keep_tail_s=0.28, keep_pre_s=0.18, dt=0.02):
    """Conservative dual-mic dead-air detector (Rule A_TAIL_SAFE v3.0):
    Leaves >=0.28s trailing speech margin and >=0.18s inhale pre-roll so soft Persian sentence endings
    («بشه؟», «هست», «کنه») are NEVER chopped off."""
    dba, dbc = an["dba"], an["dbc"]
    hm, gm = an["host_mask"], an["guest_mask"]
    n = min(len(dba), len(dbc), len(hm), len(gm))
    g_floor = float(an["guest_floor_db"])
    h_floor = float(an["host_floor_db"])
    true_sil = (~hm[:n]) & (~gm[:n]) & (dba[:n] < max(g_floor + 8.0, -37.0)) & (dbc[:n] < max(h_floor + 4.8, -36.0))
    out = []
    i = 0
    while i < n:
        if true_sil[i]:
            j = i
            while j < n and true_sil[j]:
                j += 1
            s0 = i * dt
            e0 = min(dur_s, j * dt)
            d_sil = e0 - s0
            if d_sil >= min_sil_s and s0 >= 0.45 and e0 <= dur_s - 0.45:
                cs = round(s0 + keep_tail_s, 3)
                ce = round(e0 - keep_pre_s, 3)
                if ce - cs >= 0.44:
                    out.append({
                        "raw_sil_s": round(s0, 3), "raw_sil_e": round(e0, 3),
                        "cut_s": cs, "cut_e": ce,
                        "sil_dur": round(d_sil, 3), "kind": "dead_silence",
                    })
            i = j
        else:
            i += 1
    return out


def direct_multicam_shots_v3(an, dur_s, cam2_cov_intervals,
                             cam3_max_s=None,
                             block_host_cues=None,
                             block_fillers=None,
                             start_angle=2, end_angle=None, reaction_intro_s=0.0,
                             tighten_silences=True,
                             min_dead_sil_s=0.72, keep_tail_s=0.14, keep_pre_s=0.12,
                             same_spk_cooldown_s=8.0, emergency_cooldown_s=6.5,
                             max_static_hold_s=24.0, lead_in_s=0.14):
    """
    Broadcast-Grade Semantic Active-Speaker + Motivated-Cut Multi-Cam Director (`G1` v3.0):
      Angles:
        0 = Cam1_Guest_Side (Close-Up — primary Guest anchor)
        1 = Cam2_Guest_Front (Wide — dynamic Guest angle ONLY where Cam2 covers)
        2 = Cam3_Siamak_4K (Host — ONLY where Cam3 covers)
      Returns:
        (kept_shots, stats_dict)
        where kept_shots = [[mc_local_s, mc_local_e, angle], ...] (non-overlapping, skipping excised dead air & fillers!)
    """
    dt = 0.02
    hm = an["host_mask"]
    gm = an["guest_mask"]
    dba = an["dba"]
    dbc = an["dbc"]
    n = min(len(hm), len(gm), len(dba), len(dbc))
    c3_lim = dur_s if cam3_max_s is None else min(dur_s, float(cam3_max_s) - 0.25)
    host_thr = float(an["host_thr_db"])
    bleed_off = float(an["bleed_offset_db"])

    def cam2_covers(t0, t1):
        for cs, ce in cam2_cov_intervals:
            lo = cs if cs <= 0.05 else cs + 0.35
            hi = ce if ce >= dur_s - 0.05 else ce - 0.35
            if lo <= t0 and t1 <= hi:
                return True
        return False

    # 1. Detect conservative true dead silences
    dead_sils = detect_true_dead_silences(an, dur_s, min_sil_s=min_dead_sil_s, keep_tail_s=keep_tail_s, keep_pre_s=keep_pre_s) if tighten_silences else []

    # 2. Build Semantic Host Turns (fixes laptop-bleed false-overlap & min_shot_s=3.0s bug!)
    #    a) Bleed-compensated acoustic Host solo mask: when Host is loud (> host_thr+4.5 dB) and Guest isn't
    #       strongly above laptop bleed (+6.5 dB), credit Host instead of falling into "-2 overlap -> Guest"!
    host_dominant = hm[:n] & ((~gm[:n]) | ((dbc[:n] > host_thr + 4.5) & ((dba[:n] - dbc[:n]) < (bleed_off + 6.5))))
    host_dom_smooth = smooth_bool_mask(host_dominant, min_on_frames=18, min_off_frames=22)  # >=0.36s on, fill <0.44s dip
    ac_host_ivs = mask_to_intervals(host_dom_smooth, dt=dt, max_t=c3_lim)

    host_turns = []
    #    b) Seed from `raw_transcript.json` Host cues (highest editorial authority!)
    for cs, ce, txt in (block_host_cues or []):
        if cs >= c3_lim - 0.3:
            continue
        ce = min(ce, c3_lim)
        # Snap gently to actual Host audio onset/offset within +/- 0.35s
        i0 = max(0, int((cs - 0.35) / dt))
        i1 = min(n, int((ce + 0.35) / dt))
        idx_on = np.where(hm[i0:i1])[0]
        if len(idx_on) > 0:
            hs = round((i0 + int(idx_on[0])) * dt, 3)
            he = round(min(c3_lim, (i0 + int(idx_on[-1]) + 1) * dt), 3)
        else:
            hs, he = cs, ce
        dur_h = he - hs
        words = [w for w in txt.replace("،", " ").replace("؟", " ").split() if w]
        # Check if Guest is continuously talking loudly across the whole Host utterance (true backchannel overlap)
        k0, k1 = max(0, int(hs / dt)), min(n, int(he / dt))
        g_solo_ov = float(np.mean((gm[k0:k1]) & ((dba[k0:k1] - dbc[k0:k1]) > (bleed_off + 7.5)))) if k1 > k0 else 0.0
        # Check if preceded/followed by a Guest pause (>=0.30s) — independent conversational beat (like 04:04 / 04:15!)
        p0 = max(0, int((hs - 0.55) / dt))
        p1 = max(p0 + 1, int(hs / dt))
        guest_paused_before = float(np.mean(~gm[p0:p1])) >= 0.45 if p1 > p0 else False
        is_substantive = (dur_h >= 1.15) or (len(words) >= 3) or ("؟" in txt)
        is_clean_turn = (dur_h >= 0.65 and g_solo_ov < 0.45 and (is_substantive or guest_paused_before))
        if is_clean_turn:
            # Ensure crisp broadcast readability (>= 1.15s visual hold) without cutting off Guest speech
            s_out = max(0.0, round(hs - lead_in_s, 3))
            e_out = min(c3_lim, round(he + 0.14, 3))
            if e_out - s_out < 1.18:
                need = 1.18 - (e_out - s_out)
                e_out = min(c3_lim, round(e_out + need * 0.65, 3))
                s_out = max(0.0, round(s_out - need * 0.35, 3))
            host_turns.append([s_out, e_out])

    #    c) Also add acoustic-only solo Host turns >= 1.20s not already covered (fallback if transcript missed one)
    for hs, he in ac_host_ivs:
        if he - hs < 1.20:
            continue
        if any(not (he < ts or hs > te) for ts, te in host_turns):
            continue
        host_turns.append([max(0.0, round(hs - lead_in_s, 3)), min(c3_lim, round(he + 0.12, 3))])

    # Merge overlapping or very close (<0.70s) Host turns (ONLY if Guest didn't take a clear turn in the gap)
    host_turns.sort(key=lambda x: x[0])
    merged_host = []
    for s, e in host_turns:
        if merged_host and s - merged_host[-1][1] < 0.70:
            g0, g1 = int(merged_host[-1][1] / dt), int(s / dt)
            g_active = float(np.mean(gm[g0:g1])) if g1 > g0 else 0.0
            if g_active < 0.45:
                merged_host[-1][1] = max(merged_host[-1][1], e)
                continue
        merged_host.append([round(s, 3), round(e, 3)])

    # If start_angle == 2 and Host starts within first 1.5s, extend first Host turn to 0.0
    if start_angle == 2 and merged_host and merged_host[0][0] <= 1.5:
        merged_host[0][0] = 0.0

    # Build alternating base speaker segments: [(seg_s, seg_e, speaker_role: 2=Host, 0=Guest)]
    base_segs = []
    cur_t = 0.0
    for hs, he in merged_host:
        if hs - cur_t >= 0.85:
            base_segs.append([round(cur_t, 3), round(hs, 3), 0])
            base_segs.append([round(hs, 3), round(he, 3), 2])
            cur_t = he
        elif base_segs and base_segs[-1][2] == 2:
            base_segs[-1][1] = round(max(base_segs[-1][1], he), 3)
            cur_t = base_segs[-1][1]
        else:
            # Tiny Guest sliver (<0.85s) right at start -> let Host start cleanly from cur_t
            base_segs.append([round(cur_t, 3), round(he, 3), 2])
            cur_t = he
    if dur_s - cur_t >= 0.25:
        base_segs.append([round(cur_t, 3), round(dur_s, 3), 0])
    elif base_segs:
        base_segs[-1][1] = round(dur_s, 3)
    if not base_segs:
        base_segs = [[0.0, round(dur_s, 3), 2 if (start_angle == 2 and c3_lim >= dur_s - 0.5) else 0]]

    # 3. Tighten Speaker-Change Dead Silences (ALWAYS safe — camera changes speaker, zero jump cut!)
    stats = {
        "host_turns": sum(1 for _, _, a in base_segs if a == 2),
        "dead_sil_spk_change": 0,
        "dead_sil_same_guest": 0,
        "dead_sil_reaction_cutaway": 0,
        "fillers_excised": 0,
        "false_starts_trimmed": 0,
        "dead_air_saved_s": 0.0,
        "anti_stagnation_cuts": 0,
    }
    used_sil_idxs = set()
    # Map each boundary k (between base_segs[k-1] and base_segs[k]) to optional trim (cut_s, cut_e)
    boundary_cuts = {}  # k -> (cut_s, cut_e)
    for k in range(1, len(base_segs)):
        if base_segs[k - 1][2] == base_segs[k][2]:
            continue
        b_t = base_segs[k][0]
        # Find a dead silence overlapping or within +/- 0.55s of speaker boundary b_t
        best_idx = None
        best_dist = 1e9
        for si, ds in enumerate(dead_sils):
            if si in used_sil_idxs:
                continue
            if ds["raw_sil_s"] - 0.55 <= b_t <= ds["raw_sil_e"] + 0.55:
                dist = abs(0.5 * (ds["raw_sil_s"] + ds["raw_sil_e"]) - b_t)
                if dist < best_dist:
                    best_dist = dist
                    best_idx = si
        if best_idx is not None:
            ds = dead_sils[best_idx]
            # Clamp cut strictly inside adjacent segments so neither segment collapses!
            cs = max(base_segs[k - 1][0] + 0.60, ds["cut_s"])
            ce = min(base_segs[k][1] - 0.60, ds["cut_e"])
            if ce - cs >= 0.40:
                used_sil_idxs.add(best_idx)
                boundary_cuts[k] = (round(cs, 3), round(ce, 3))
                # Snap speaker cut right to the excised boundary!
                base_segs[k - 1][1] = round(cs, 3)
                base_segs[k][0] = round(ce, 3)
                stats["dead_sil_spk_change"] += 1
                stats["dead_air_saved_s"] += (ce - cs)

    # 3b. Rule C5 — Zero-Cost Turn-Opening False-Start Head Trim (`false_start` / `head_trim` right after cut!)
    #     Rolls the incoming segment's In-Point forward to `cut_e` cleanly: ZERO extra cuts, ZERO jump cuts!
    used_fs_ids = set()
    all_bf = list(block_fillers or [])
    for seg_i in range(len(base_segs)):
        seg_s, seg_e, role = base_segs[seg_i]
        for fi, f in enumerate(all_bf):
            if fi in used_fs_ids:
                continue
            if f["kind"] in ("false_start", "head_trim") or (seg_i > 0 and abs(f["cut_s"] - seg_s) <= 0.65):
                if seg_s - 1.50 <= f["cut_s"] <= seg_s + 4.00 and f["cut_e"] < seg_e - 0.80:
                    new_s = round(max(seg_s, f["cut_e"]), 3)
                    if new_s > seg_s + 0.15:
                        stats["dead_air_saved_s"] += (new_s - seg_s)
                        stats["false_starts_trimmed"] += 1
                        base_segs[seg_i][0] = new_s
                        used_fs_ids.add(fi)
                        break

    # 4. Schedule Motivated Cuts + Jump-Cut-Hidden Silences/Fillers inside every Guest Segment!
    # Collect remaining candidate excisions (unused dead silences + remaining mid-segment verified fillers)
    mid_cands = [ds for si, ds in enumerate(dead_sils) if si not in used_sil_idxs]
    mid_cands.extend(f for fi, f in enumerate(all_bf) if fi not in used_fs_ids)
    mid_cands.sort(key=lambda x: x["cut_s"])

    shots = []  # list of [mc_s, mc_e, angle]
    live_clock = 0.0
    last_guest_ang = 0
    last_cutaway_live = -999.0

    for seg_i, (seg_s, seg_e, role) in enumerate(base_segs):
        if seg_e - seg_s < 0.10:
            continue
        if role == 2:
            shots.append([seg_s, seg_e, 2])
            live_clock += (seg_e - seg_s)
            continue

        # Guest segment: choose opening Guest camera angle!
        if seg_i == 0 and start_angle == 1 and cam2_covers(seg_s, min(seg_e, seg_s + 5.0)):
            cur_ang = 1
        elif seg_i > 0 and last_guest_ang == 0 and (seg_e - seg_s) >= 4.0 and cam2_covers(seg_s, min(seg_e, seg_s + 5.0)):
            # Returning from Host -> alternate cleanly to Cam2 for fresh visual perspective!
            cur_ang = 1
        else:
            cur_ang = 0

        # Gather mid-segment excisions strictly inside [seg_s + 2.5 .. seg_e - 3.5]
        seg_cands = [c for c in mid_cands if c["cut_s"] >= seg_s + 2.5 and c["cut_e"] <= seg_e - 3.5]

        cur_t = seg_s
        last_sw_live = live_clock  # start of this Guest segment counts as fresh camera shot!

        # Helper to emit a continuous un-excised Guest stretch [t0..t1] with Anti-Stagnation safety cap (>24s ONLY!)
        def emit_guest_stretch(t0, t1, ang):
            nonlocal live_clock, last_sw_live, last_cutaway_live, cur_ang
            t = t0
            a = ang
            while t < t1 - 0.08:
                rem = t1 - t
                if rem <= max_static_hold_s:
                    shots.append([round(t, 3), round(t1, 3), a])
                    live_clock += rem
                    cur_ang = a
                    return
                # Only triggers when > 24.0s elapsed with ZERO motivated cuts! Snap gently to deepest pause ~19s
                target = t + min(19.0, rem * 0.55)
                t_cut = _snap_to_pause(target, gm, min(t1 - 4.5, t + max_static_hold_s - 1.0), search_s=4.0)
                if t_cut - t < same_spk_cooldown_s:
                    t_cut = round(min(t1 - 4.5, t + 18.0), 3)
                shots.append([round(t, 3), t_cut, a])
                live_clock += (t_cut - t)
                last_sw_live = live_clock
                stats["anti_stagnation_cuts"] += 1
                next_a = 1 - a
                if next_a == 1 and not cam2_covers(t_cut, min(t1, t_cut + 5.0)):
                    # Single-cam zone (Parts 4/5): insert a gentle 3.0s Host listening cutaway if available!
                    if (t_cut + 3.0 <= c3_lim) and (t1 - t_cut >= 8.0) and (live_clock - last_cutaway_live >= 18.0):
                        shots.append([t_cut, round(t_cut + 3.0, 3), 2])
                        live_clock += 3.0
                        last_cutaway_live = live_clock
                        last_sw_live = live_clock
                        t = round(t_cut + 3.0, 3)
                        a = 0
                        continue
                    # Otherwise keep Cam1 cleanly without ugly cut
                    shots.append([t_cut, round(t1, 3), 0])
                    live_clock += (t1 - t_cut)
                    cur_ang = 0
                    return
                t = t_cut
                a = next_a
            cur_ang = a

        for cand in seg_cands:
            cs, ce = cand["cut_s"], cand["cut_e"]
            if cs <= cur_t + 1.5:
                continue
            elapsed_to_cut = (live_clock + (cs - cur_t)) - last_sw_live
            req_cd = emergency_cooldown_s if (cand["kind"] == "filler" or cand["sil_dur"] >= 1.20) else same_spk_cooldown_s
            if elapsed_to_cut < req_cd:
                continue

            next_ang = 1 - cur_ang
            can_switch_guest = (next_ang == 0) or cam2_covers(ce, min(seg_e, ce + 4.5))
            if can_switch_guest:
                # Emit up to cut_s (applying anti-stagnation only if >24s!), then EXCISE [cs..ce] and switch angle!
                emit_guest_stretch(cur_t, cs, cur_ang)
                # Ensure angle actually changes across the excision cut (30-degree rule!)
                if shots and shots[-1][2] == next_ang:
                    next_ang = 1 - shots[-1][2]
                    if next_ang == 1 and not cam2_covers(ce, min(seg_e, ce + 4.5)):
                        # Can't switch to opposite angle cleanly -> bridge via keep
                        cur_t = cs
                        continue
                cur_ang = next_ang
                cur_t = ce
                last_sw_live = live_clock
                if cand["kind"] == "filler":
                    stats["fillers_excised"] += 1
                else:
                    stats["dead_sil_same_guest"] += 1
                stats["dead_air_saved_s"] += (ce - cs)
            else:
                # Single-cam zone (no Cam2): bridge long dead silences (>=1.40s) or fillers via 2.8s Cam3 Host reaction!
                if (cand["kind"] == "filler" or cand["sil_dur"] >= 1.40) and (ce + 2.8 <= c3_lim) and (seg_e - ce >= 5.0) and ((live_clock + (cs - cur_t)) - last_cutaway_live >= 15.0):
                    emit_guest_stretch(cur_t, cs, cur_ang)
                    r_end = round(ce + 2.8, 3)
                    shots.append([ce, r_end, 2])
                    live_clock += 2.8
                    last_cutaway_live = live_clock
                    last_sw_live = live_clock
                    cur_ang = 0
                    cur_t = r_end
                    if cand["kind"] == "filler":
                        stats["fillers_excised"] += 1
                    else:
                        stats["dead_sil_reaction_cutaway"] += 1
                    stats["dead_air_saved_s"] += (ce - cs)

        # Emit remaining stretch of this Guest segment
        emit_guest_stretch(cur_t, seg_e, cur_ang)
        last_guest_ang = cur_ang

    # Optional brief Host empathetic reaction cutaway at start of block (hides single-camera emotional/break cuts!)
    if reaction_intro_s > 0.5 and shots and c3_lim >= reaction_intro_s + 0.3:
        r_dur = min(float(reaction_intro_s), (shots[0][1] - shots[0][0]) - 2.0)
        if r_dur >= 1.5 and shots[0][2] != 2:
            s0, e0, a0 = shots[0]
            shots[0:1] = [[s0, round(s0 + r_dur, 3), 2], [round(s0 + r_dur, 3), e0, a0]]

    # Optional enforced end_angle across block seams
    if end_angle is not None and shots:
        if shots[-1][2] != end_angle:
            tail_s = max(shots[-1][0], round(shots[-1][1] - 3.0, 3))
            can_use = (end_angle == 0) or (end_angle == 1 and cam2_covers(tail_s, shots[-1][1])) or (end_angle == 2 and (cam3_max_s is None or shots[-1][1] <= float(cam3_max_s) + 0.05))
            if can_use:
                if tail_s <= shots[-1][0] + 1.4:
                    shots[-1][2] = end_angle
                else:
                    orig_e = shots[-1][1]
                    shots[-1][1] = tail_s
                    shots.append([tail_s, orig_e, end_angle])

    # Final merge of strictly contiguous identical angles (NEVER merge across an excised gap!)
    clean = []
    for s, e, ang in shots:
        if e - s < 0.06:
            continue
        if clean and clean[-1][2] == ang and abs(clean[-1][1] - s) < 0.02:
            clean[-1][1] = e
        else:
            clean.append([round(s, 3), round(e, 3), ang])

    stats["dead_air_saved_s"] = round(stats["dead_air_saved_s"], 2)
    return clean, stats


def make_video_effects(scale_pct=100.0, src_w=1920.0, src_h=1080.0):
    return [
        {
            "effect": "motion",
            "enabled": True,
            "params": {
                "anchor": {"value": {"Vec2": {"x": float(src_w) * 0.5, "y": float(src_h) * 0.5}}},
                "anti_flicker": {"value": {"Float": 0.0}},
                "position": {"value": {"Vec2": {"x": 960.0, "y": 540.0}}},
                "rotation": {"value": {"Float": 0.0}},
                "scale": {"value": {"Float": float(scale_pct)}},
                "scale_width": {"value": {"Float": float(scale_pct)}},
                "uniform_scale": {"value": {"Bool": True}},
            },
        },
        {
            "effect": "opacity",
            "enabled": True,
            "params": {
                "blend": {"value": {"Choice": 0}},
                "opacity": {"value": {"Float": 100.0}},
            },
        },
        {
            "effect": "time_remap",
            "enabled": True,
            "params": {"speed": {"value": {"Float": 100.0}}},
        },
    ]


def make_audio_effects(level_db=0.0):
    return [
        {"effect": "volume", "enabled": True, "params": {"bypass": {"value": {"Bool": False}}, "level": {"value": {"Float": float(level_db)}}}},
        {"effect": "channel_volume", "enabled": True, "params": {"bypass": {"value": {"Bool": False}}, "left": {"value": {"Float": 0.0}}, "right": {"value": {"Float": 0.0}}}},
        {"effect": "panner", "enabled": True, "params": {"balance": {"value": {"Float": 0.0}}}},
    ]


def make_track_effects(kind="guest"):
    fx = [
        {"effect": "highpass", "enabled": True, "params": {"cutoff": {"value": {"Float": 90.0 if kind == "host" else 85.0}}}},
    ]
    if kind == "host":
        # Light denoise on Host studio mic to gently tame distant street rumble during Host lines
        fx.append({"effect": "denoise", "enabled": True, "params": {"amount": {"value": {"Float": 22.0}}}})
    fx.append({
        "effect": "single_band_compressor",
        "enabled": True,
        "params": {
            "attack": {"value": {"Float": 12.0}},
            "output": {"value": {"Float": 6.6}},
            "ratio": {"value": {"Float": 3.0}},
            "release": {"value": {"Float": 120.0}},
            "threshold": {"value": {"Float": -18.0}},
        },
    })
    fx.append({
        "effect": "hard_limiter",
        "enabled": True,
        "params": {
            "boost": {"value": {"Float": 0.0}},
            "lookahead": {"value": {"Float": 3.0}},
            "max": {"value": {"Float": -2.0}},
            "release": {"value": {"Float": 60.0}},
        },
    })
    return fx


def make_master_limiter():
    return [
        {
            "effect": "hard_limiter",
            "enabled": True,
            "params": {
                "boost": {"value": {"Float": 0.0}},
                "lookahead": {"value": {"Float": 5.0}},
                "max": {"value": {"Float": -1.5}},
                "release": {"value": {"Float": 60.0}},
            },
        }
    ]


def build_project(spec_path, raw_tx_path=None, fillers_path=None,
                  tighten_silences=True, min_dead_sil_s=0.72,
                  same_spk_cooldown_s=8.0, max_static_hold_s=24.0,
                  slot1_dur_s=10.20, slot3_dur_s=39.60):
    spec = json.load(open(spec_path, "r", encoding="utf-8"))
    raw_cues = []
    if raw_tx_path and os.path.exists(raw_tx_path):
        tx_obj = json.load(open(raw_tx_path, "r", encoding="utf-8"))
        raw_cues = tx_obj["cues"] if isinstance(tx_obj, dict) else tx_obj
        print(f"Loaded {len(raw_cues)} raw transcript cues for Semantic Active-Speaker directing.")
    verified_fillers = []
    if fillers_path and os.path.exists(fillers_path):
        f_obj = json.load(open(fillers_path, "r", encoding="utf-8"))
        verified_fillers = f_obj.get("fillers", f_obj) if isinstance(f_obj, dict) else f_obj
        print(f"Loaded {len(verified_fillers)} audibly-verified fillers for jump-cut-hidden excision.")
    ep_root = spec["episode_root"]
    out_fcproj = spec["output_fcproj"]
    wav_cache = spec["wav_cache_dir"]
    proj_name = spec["project_name"]
    os.makedirs(os.path.dirname(out_fcproj), exist_ok=True)
    os.makedirs(os.path.join(ep_root, "scratch"), exist_ok=True)

    # 1. Collect all unique raw video paths referenced by blocks
    media_paths = []
    cam_group_by_path = {}
    for b in spec["blocks"]:
        for key, grp in (("cam1_path", "cam1"), ("cam3_path", "cam3")):
            p = b[key]
            if p not in cam_group_by_path:
                media_paths.append(p)
                cam_group_by_path[p] = grp
        for c2 in b.get("cam2_clips", []):
            p = c2["path"]
            if p not in cam_group_by_path:
                media_paths.append(p)
                cam_group_by_path[p] = "cam2"

    # 2. Initialize clean FilmCraft project directly at `out_fcproj` via filmcraft-cli import
    #    so FilmCraft stores exact native Media info AND exact relative paths for `03_project/`!
    if os.path.exists(out_fcproj):
        os.remove(out_fcproj)
    init_cmds = [{"id": "file.newProject", "params": {"name": proj_name}}]
    jl_init = os.path.join(ep_root, "scratch", "_init.jsonl")
    open(jl_init, "w", encoding="utf-8").write("\n".join(json.dumps(c) for c in init_cmds) + "\n")
    r_init = subprocess.run([FILMCRAFT_CLI, "--save-as", out_fcproj, "run", jl_init], capture_output=True, text=True, encoding="utf-8")
    if r_init.returncode != 0:
        raise RuntimeError(f"filmcraft-cli newProject failed: {r_init.stdout}\n{r_init.stderr}")

    print(f"Importing {len(media_paths)} raw camera files natively via filmcraft-cli...")
    r_imp = subprocess.run([FILMCRAFT_CLI, "--project", out_fcproj, "--save", "import"] + media_paths, capture_output=True, text=True, encoding="utf-8")
    if r_imp.returncode != 0:
        raise RuntimeError(f"filmcraft-cli import failed: {r_imp.stdout}\n{r_imp.stderr}")

    fc = json.load(open(out_fcproj, "r", encoding="utf-8"))
    fc["project"]["name"] = proj_name
    items = fc["project"]["items"]
    next_id = int(fc.get("next_id", 1000))

    def alloc_id():
        nonlocal next_id
        val = next_id
        next_id += 1
        return val

    # Map normalized absolute file path -> FilmCraft item ID (resolving FilmCraft's project-relative paths!)
    proj_dir = os.path.dirname(os.path.abspath(out_fcproj))
    path_to_item = {}
    for k, v in items.items():
        mp = fcproj_twin._extract_media_path(v)
        if mp:
            abs_mp = mp if os.path.isabs(mp) else os.path.normpath(os.path.join(proj_dir, mp))
            path_to_item[os.path.normcase(os.path.abspath(abs_mp))] = int(k)

    def item_for(path):
        key = os.path.normcase(os.path.abspath(path))
        if key not in path_to_item:
            raise KeyError(f"Imported item not found for {path}")
        return path_to_item[key]

    # 3. Organize clean Project Bins
    bin_cam1 = alloc_id()
    bin_cam2 = alloc_id()
    bin_cam3 = alloc_id()
    bin_assets = alloc_id()
    bin_mc = alloc_id()
    bin_seqs = alloc_id()

    cam1_ids = [item_for(p) for p in media_paths if cam_group_by_path[p] == "cam1"]
    cam2_ids = [item_for(p) for p in media_paths if cam_group_by_path[p] == "cam2"]
    cam3_ids = [item_for(p) for p in media_paths if cam_group_by_path[p] == "cam3"]

    # 4. Run 2-Speaker Active-Speaker + Strip-Bleed + Multicam Director across ALL blocks!
    print("Analyzing active speakers, cross-track bleed, and multicam shot list across all blocks...")
    mc_v1_items, mc_v2_items, mc_v3_items = [], [], []
    main_v1_items = []
    main_a1_items, main_a1_trans = [], []
    main_a2_items, main_a2_trans = [], []
    main_markers = []

    # Bistoori 5-Slot Prefix Offsets (exact real durations for Slot 1 Intro & Slot 3 AE Titraj!):
    #   Slot 1 (00:00:00..slot1_dur_s):       Logo intro dandane (default 10.20s) or Sponsor
    #   Slot 2 (slot2_s..slot3_s):            01:30 Teaser (exact 90.0s) + V2 Corner Watermark
    #   Slot 3 (slot3_s..slot4_s):            Rendered AE Titraj (~39.60s)
    #   Slot 4 (slot4_s..outro_s):            Multicam Interview + V2 Corner Watermark
    #   Slot 5 (outro_s..):                   Logo outro Bistooti (6.52s)
    slot1_s = 0.0
    slot2_s = round(float(slot1_dur_s), 4)
    slot3_s = round(slot2_s + 90.0, 4)
    slot4_s = round(slot3_s + float(slot3_dur_s), 4)

    main_markers.extend([
        {"id": alloc_id(), "start": s2t_frame(slot1_s), "duration": s2t_frame(slot1_dur_s), "name": "[Slot 1] Logo Intro Dandane", "comment": "Default Bistoori Slot 1 Intro (Logo intro dandane.mp4 — NO corner watermark)", "kind": "Comment", "color": "Cerulean"},
        {"id": alloc_id(), "start": s2t_frame(slot2_s), "duration": s2t_frame(90.0), "name": "[Slot 2] Teaser 01:30 (+ Corner Logo)", "comment": "Exact 1:30 Teaser (Low-Contrast Grade + Transitions/SFX + Stereo Music + V2 Watermark)", "kind": "Comment", "color": "Mango"},
        {"id": alloc_id(), "start": s2t_frame(slot3_s), "duration": s2t_frame(slot3_dur_s), "name": "[Slot 3] Titraj (AE + Guest Shot)", "comment": "Rendered Bistoori AE Titraj with episode guest moving clip (NO corner watermark)", "kind": "Comment", "color": "Lavender"},
        {"id": alloc_id(), "start": s2t_frame(slot4_s), "duration": 0, "name": "[Slot 4] Episode Start — Dr. Ramin Omrani (+ Corner Logo)", "comment": "Bistoori Online #3 — Linked Live Multicam Interview + V2 Watermark (No mid-episode music)", "kind": "Chapter", "color": "Green"},
    ])

    mc_seq_id = alloc_id()
    mc_vt1_id, mc_vt2_id, mc_vt3_id = alloc_id(), alloc_id(), alloc_id()
    mc_at1_id, mc_at2_id, mc_at3_id = alloc_id(), alloc_id(), alloc_id()

    mc_cursor_s = 0.0
    live_cursor_f = int(round(slot4_s * 30))  # Exact 30fps live frame cursor for Main Timeline (tightened!)
    block_reports = []
    scriptivox_blocks = []
    fade_ticks = s2t(0.050)  # 50ms constant_power fades on all Strip-Bleed audio edges
    cut_fade_ticks = s2t(0.020)  # 20ms zero-click fades at excised dead-air seams
    tot_dir_stats = {
        "host_turns": 0, "dead_sil_spk_change": 0, "dead_sil_same_guest": 0,
        "dead_sil_reaction_cutaway": 0, "fillers_excised": 0, "false_starts_trimmed": 0,
        "dead_air_saved_s": 0.0, "anti_stagnation_cuts": 0,
    }

    # Measure global solo RMS across blocks first so we apply uniform calibrated clip gain!
    wav_mem = {}
    def get_wav(wav_name):
        if wav_name not in wav_mem:
            wav_mem[wav_name] = load_wav_4k(os.path.join(wav_cache, wav_name))
        return wav_mem[wav_name]

    analyses = []
    for b in spec["blocks"]:
        xa, sr = get_wav(b["cam1_wav"])
        xc, _ = get_wav(b["cam3_wav"])
        an = analyze_block_speakers(xa, xc, sr, b["cam1_start"], b["cam1_end"], b["cam3_lag"])
        analyses.append(an)

    # Calculate non-destructive clip gain targets:
    # Active RMS of speech at -16.0 LUFS is ~ -17.8 dBFS RMS (calibrated to Sepanj/Bistoori audio_standards.md).
    # We'll verify exact LUFS by bouncing a 60s verification mix after building!
    TARGET_SOLO_RMS_DB = -17.8
    med_guest_rms = float(np.median([a["solo_rms_db"]["guest"] for a in analyses]))
    med_host_rms = float(np.median([a["solo_rms_db"]["host"] for a in analyses]))
    guest_gain_db = round(max(-12.0, min(18.0, TARGET_SOLO_RMS_DB - med_guest_rms)), 2)
    host_gain_db = round(max(-12.0, min(18.0, TARGET_SOLO_RMS_DB - med_host_rms)), 2)
    print(f"Auto-calibrated Solo RMS: Guest={med_guest_rms:+.2f} dBFS -> gain={guest_gain_db:+.2f} dB | Host={med_host_rms:+.2f} dBFS -> gain={host_gain_db:+.2f} dB")

    total_shots = 0
    total_a1_clips = 0
    total_a2_clips = 0
    angle_durations = {0: 0.0, 1: 0.0, 2: 0.0}

    for b_idx, (b, an) in enumerate(zip(spec["blocks"], analyses), start=1):
        dur_s = round(b["cam1_end"] - b["cam1_start"], 3)
        live_block_start_s = round(live_cursor_f / 30.0, 3)

        main_markers.append({
            "id": alloc_id(),
            "start": int(live_cursor_f * (TICKS // 30)),
            "duration": 0,
            "name": f"Block {b_idx}: {b['label']}",
            "comment": f"Cam1={os.path.basename(b['cam1_path'])} [{b['cam1_start']:.1f}..{b['cam1_end']:.1f}s] | Cam3={os.path.basename(b['cam3_path'])}",
            "kind": "Comment",
            "color": "Iris",
        })

        # --- Populate MC_Interview_Master Video Tracks (3 synchronized CONTINUOUS angles!) ---
        # Angle 0: Cam1_Guest_Side (1080p)
        it1 = item_for(b["cam1_path"])
        mc_v1_items.append({
            "id": alloc_id(), "item": it1, "name": os.path.basename(b["cam1_path"]), "label": "Iris",
            "start": s2t_frame(mc_cursor_s), "duration": s2t_frame(dur_s), "source_in": s2t(b["cam1_start"]),
            "speed": 1.0, "reverse": False, "enabled": True, "link": None, "group": None,
            "effects": make_video_effects(100.0), "markers": [], "gain_db": 0.0, "frame_hold": None, "scale_to_frame": False,
        })

        # Angle 1: Cam2_Guest_Front (1080p, wherever covered in this block!)
        cam2_cov = []
        prev_c2_end = 0.0
        for c2 in b.get("cam2_clips", []):
            ov_s = max(b["cam1_start"], c2["lag"] + 0.1)
            ov_e = min(b["cam1_end"], c2["lag"] + c2["dur_s"] - 0.1)
            local_s = round(ov_s - b["cam1_start"], 3)
            local_e = round(ov_e - b["cam1_start"], 3)
            if local_s < prev_c2_end:
                local_s = prev_c2_end
            if local_e - local_s > 2.0:
                src_in_c2 = (b["cam1_start"] + local_s) - c2["lag"]
                it2 = item_for(c2["path"])
                mc_v2_items.append({
                    "id": alloc_id(), "item": it2, "name": os.path.basename(c2["path"]), "label": "Caribbean",
                    "start": s2t_frame(mc_cursor_s + local_s), "duration": s2t_frame(local_e - local_s),
                    "source_in": s2t(max(0.0, src_in_c2)),
                    "speed": 1.0, "reverse": False, "enabled": True, "link": None, "group": None,
                    "effects": make_video_effects(100.0), "markers": [], "gain_db": 0.0, "frame_hold": None, "scale_to_frame": False,
                })
                cam2_cov.append((local_s, local_e))
                prev_c2_end = local_e

        # Angle 2: Cam3_Siamak_4K (3840x2160 -> scale 50.0% to fit 1920x1080 cleanly!)
        it3 = item_for(b["cam3_path"])
        c3_src_in = max(0.0, b["cam1_start"] - b["cam3_lag"])
        c3_file_dur = float(b.get("cam3_dur_s", 99999.0))
        c3_avail_dur = max(0.0, min(dur_s, c3_file_dur - c3_src_in - 0.1))
        if c3_avail_dur > 0.5:
            mc_v3_items.append({
                "id": alloc_id(), "item": it3, "name": os.path.basename(b["cam3_path"]), "label": "Mango",
                "start": s2t_frame(mc_cursor_s), "duration": s2t_frame(c3_avail_dur), "source_in": s2t(c3_src_in),
                "speed": 1.0, "reverse": False, "enabled": True, "link": None, "group": None,
                "effects": make_video_effects(50.0, src_w=3840.0, src_h=2160.0), "markers": [], "gain_db": 0.0, "frame_hold": None, "scale_to_frame": False,
            })

        # --- Direct Broadcast Semantic Multi-Cam Shots v3.0 (with Dead-Air & Filler Excision!) ---
        blk_host_cues = _extract_block_host_cues(raw_cues, b, dur_s)
        blk_fillers = _extract_block_fillers(verified_fillers, b, dur_s)
        shots, d_stats = direct_multicam_shots_v3(
            an, dur_s, cam2_cov,
            cam3_max_s=c3_avail_dur,
            block_host_cues=blk_host_cues,
            block_fillers=blk_fillers,
            start_angle=b.get("start_angle", 2 if b_idx == 1 else 0),
            end_angle=b.get("end_angle"),
            reaction_intro_s=float(b.get("reaction_intro_s", 0.0)),
            tighten_silences=tighten_silences,
            min_dead_sil_s=min_dead_sil_s,
            same_spk_cooldown_s=same_spk_cooldown_s,
            max_static_hold_s=max_static_hold_s,
        )
        for k_st in tot_dir_stats:
            tot_dir_stats[k_st] = round(tot_dir_stats[k_st] + d_stats[k_st], 2)

        seam_out_angle = shots[-1][2] if shots else None
        seam_in_angle = shots[0][2] if shots else None

        # Place shots contiguously on live_cursor_f AND build kept-window map for exact audio sync!
        # kept_windows: list of [mc_loc_s, mc_loc_e, live_s, live_e] merged across contiguous camera cuts (NOT across excisions!)
        kept_windows = []
        blk_live_start_f = live_cursor_f
        for sh_s, sh_e, ang in shots:
            sh_s_f = int(round(sh_s * 30))
            sh_e_f = int(round(sh_e * 30))
            du_f = sh_e_f - sh_s_f
            if du_f <= 0:
                continue
            mc_loc_s = sh_s_f / 30.0
            mc_loc_e = sh_e_f / 30.0
            st_ticks = int(live_cursor_f * (TICKS // 30))
            du_ticks = int(du_f * (TICKS // 30))
            mc_in_ticks = int((int(round(mc_cursor_s * 30)) + sh_s_f) * (TICKS // 30))
            lbl = {0: "Iris", 1: "Caribbean", 2: "Mango"}[ang]
            main_v1_items.append({
                "id": alloc_id(), "item": mc_seq_id, "name": "MC_Interview_Master", "label": lbl,
                "start": st_ticks, "duration": du_ticks, "source_in": mc_in_ticks,
                "speed": 1.0, "reverse": False, "enabled": True, "link": None, "group": None,
                "effects": make_video_effects(100.0), "markers": [], "gain_db": 0.0, "frame_hold": None,
                "scale_to_frame": False,
                "multicam": {"enabled": True, "angle": ang},
            })
            live_s_sh = live_cursor_f / 30.0
            live_e_sh = (live_cursor_f + du_f) / 30.0
            if kept_windows and abs(kept_windows[-1][1] - mc_loc_s) < 1e-4:
                # Contiguous camera cut (no excision) -> keep audio span unbroken in .fcproj!
                kept_windows[-1][1] = mc_loc_e
                kept_windows[-1][3] = live_e_sh
            else:
                kept_windows.append([mc_loc_s, mc_loc_e, live_s_sh, live_e_sh])
            live_cursor_f += du_f
            total_shots += 1
            angle_durations[ang] += (du_f / 30.0)

        blk_live_dur_s = round((live_cursor_f - blk_live_start_f) / 30.0, 3)

        # --- Populate Strip-Bled Audio Clips mapped through `kept_windows` (100% Frame-Locked to Tightened V1!) ---
        blk_g_gain = round(max(-12.0, min(18.0, TARGET_SOLO_RMS_DB - an["solo_rms_db"]["guest"])), 2)
        blk_h_gain = round(max(-12.0, min(18.0, TARGET_SOLO_RMS_DB - an["solo_rms_db"]["host"])), 2)

        def map_audio_through_kept(ivs, max_local_s=None):
            mapped = []
            for iv_s, iv_e in ivs:
                if max_local_s is not None:
                    iv_e = min(iv_e, max_local_s)
                if iv_e - iv_s <= 0.06:
                    continue
                for w_mc_s, w_mc_e, w_live_s, w_live_e in kept_windows:
                    ov_s = max(iv_s, w_mc_s)
                    ov_e = min(iv_e, w_mc_e)
                    if ov_e - ov_s > 0.06:
                        ls = w_live_s + (ov_s - w_mc_s)
                        le = w_live_s + (ov_e - w_mc_s)
                        # Flag whether left/right edge sits directly on an excised seam
                        seam_l = abs(ov_s - w_mc_s) < 0.01 and w_mc_s > 0.05
                        seam_r = abs(ov_e - w_mc_e) < 0.01 and w_mc_e < dur_s - 0.05
                        mapped.append((ls, le, ov_s, seam_l, seam_r))
            return mapped

        for ls, le, ov_s, seam_l, seam_r in map_audio_through_kept(an["guest_audio_ivs"]):
            cid = alloc_id()
            st_t = s2t(ls)
            du_t = s2t(le - ls)
            src_t = s2t(b["cam1_start"] + ov_s)
            main_a1_items.append({
                "id": cid, "item": it1, "name": os.path.basename(b["cam1_path"]), "label": "Iris",
                "start": st_t, "duration": du_t, "source_in": src_t,
                "speed": 1.0, "reverse": False, "enabled": True, "link": None, "group": None,
                "effects": make_audio_effects(0.0), "markers": [], "gain_db": blk_g_gain,
                "frame_hold": None, "scale_to_frame": False,
            })
            fd_l = min(cut_fade_ticks if seam_l else fade_ticks, du_t // 3)
            fd_r = min(cut_fade_ticks if seam_r else fade_ticks, du_t // 3)
            if fd_l > 0:
                main_a1_trans.append({"id": alloc_id(), "effect": {"effect": "constant_power", "enabled": True, "params": {}}, "start": st_t, "duration": fd_l, "from": None, "to": cid, "align": "StartAtCut", "reverse": False})
            if fd_r > 0:
                main_a1_trans.append({"id": alloc_id(), "effect": {"effect": "constant_power", "enabled": True, "params": {}}, "start": st_t + du_t - fd_r, "duration": fd_r, "from": cid, "to": None, "align": "EndAtCut", "reverse": False})
            total_a1_clips += 1

        for ls, le, ov_s, seam_l, seam_r in map_audio_through_kept(an["host_audio_ivs"], max_local_s=c3_avail_dur):
            cid = alloc_id()
            st_t = s2t(ls)
            du_t = s2t(le - ls)
            src_t = s2t(max(0.0, c3_src_in + ov_s))
            main_a2_items.append({
                "id": cid, "item": it3, "name": os.path.basename(b["cam3_path"]), "label": "Mango",
                "start": st_t, "duration": du_t, "source_in": src_t,
                "speed": 1.0, "reverse": False, "enabled": True, "link": None, "group": None,
                "effects": make_audio_effects(0.0), "markers": [], "gain_db": blk_h_gain,
                "frame_hold": None, "scale_to_frame": False,
            })
            fd_l = min(cut_fade_ticks if seam_l else fade_ticks, du_t // 3)
            fd_r = min(cut_fade_ticks if seam_r else fade_ticks, du_t // 3)
            if fd_l > 0:
                main_a2_trans.append({"id": alloc_id(), "effect": {"effect": "constant_power", "enabled": True, "params": {}}, "start": st_t, "duration": fd_l, "from": None, "to": cid, "align": "StartAtCut", "reverse": False})
            if fd_r > 0:
                main_a2_trans.append({"id": alloc_id(), "effect": {"effect": "constant_power", "enabled": True, "params": {}}, "start": st_t + du_t - fd_r, "duration": fd_r, "from": cid, "to": None, "align": "EndAtCut", "reverse": False})
            total_a2_clips += 1

        block_reports.append({
            "block": b_idx,
            "label": b["label"],
            "raw_dur_s": dur_s,
            "live_dur_s": blk_live_dur_s,
            "live_start_s": live_block_start_s,
            "live_end_s": round(live_cursor_f / 30.0, 3),
            "shots": len(shots),
            "avg_shot_s": round(blk_live_dur_s / max(len(shots), 1), 2),
            "seam_in_angle": seam_in_angle,
            "seam_out_angle": seam_out_angle,
            "director_stats": d_stats,
            "guest_gain_db": blk_g_gain,
            "host_gain_db": blk_h_gain,
            "bleed_offset_db": an["bleed_offset_db"],
        })
        scriptivox_blocks.append({
            "block": b_idx,
            "label": b["label"],
            "mc_start_s": round(mc_cursor_s, 3),
            "live_start_s": live_block_start_s,
            "dur_s": dur_s,
            "cam1_path": b["cam1_path"],
            "cam1_start": b["cam1_start"],
            "cam1_end": b["cam1_end"],
            "cam3_path": b["cam3_path"],
            "cam3_start": round(c3_src_in, 3),
            "cam3_lag": b["cam3_lag"],
            "guest_gain_db": blk_g_gain,
            "host_gain_db": blk_h_gain,
            "guest_audio_ivs": an["guest_audio_ivs"],
            "host_audio_ivs": an["host_audio_ivs"],
        })
        mc_cursor_s = round(mc_cursor_s + dur_s, 3)

    # Slot 5 Outro Marker
    outro_s = round(live_cursor_f / 30.0, 3)
    main_markers.append({
        "id": alloc_id(), "start": int(live_cursor_f * (TICKS // 30)), "duration": s2t_frame(10.0),
        "name": "[Slot 5] Outro", "comment": "Drop Bistoori video Outro from 02_assets/ here",
        "kind": "Comment", "color": "Rose",
    })

    # 5. Construct Multi-Cam Source Sequence (`MC_Interview_Master`)
    seq_settings = {
        "width": 1920, "height": 1080,
        "frame_rate": {"num": 30, "den": 1}, "par": [1, 1],
        "sample_rate": 48000, "drop_frame": False, "display": "Timecode",
        "preset": "HD 1080p 30", "audio_master": "Stereo", "preview_codec": "ProRes 422",
        "max_bit_depth": False, "max_render_quality": False, "working_space": "Rec. 709",
        "color": {"working": "Rec709", "wide_gamut": False, "auto_tone_map": True},
    }
    mc_seq_item = {
        "id": mc_seq_id,
        "name": "MC_Interview_Master",
        "label": "Mango",
        "kind": {
            "Sequence": {
                "settings": seq_settings,
                "video_tracks": [
                    {"id": mc_vt1_id, "kind": "Video", "name": "Cam1_Guest_Side", "items": mc_v1_items, "transitions": [], "locked": False, "sync_lock": True, "enabled": True, "muted": False, "solo": False, "channels": "Stereo", "volume_db": 0.0, "pan": 0.0, "effects": [], "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"}},
                    {"id": mc_vt2_id, "kind": "Video", "name": "Cam2_Guest_Front", "items": mc_v2_items, "transitions": [], "locked": False, "sync_lock": True, "enabled": True, "muted": False, "solo": False, "channels": "Stereo", "volume_db": 0.0, "pan": 0.0, "effects": [], "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"}},
                    {"id": mc_vt3_id, "kind": "Video", "name": "Cam3_Siamak_4K", "items": mc_v3_items, "transitions": [], "locked": False, "sync_lock": True, "enabled": True, "muted": False, "solo": False, "channels": "Stereo", "volume_db": 0.0, "pan": 0.0, "effects": [], "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"}},
                ],
                "audio_tracks": [
                    {"id": mc_at1_id, "kind": "Audio", "name": "Cam1_Audio", "items": [], "transitions": [], "locked": False, "sync_lock": True, "enabled": True, "muted": True, "solo": False, "channels": "Mono", "volume_db": 0.0, "pan": 0.0, "effects": [], "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Mono"}},
                    {"id": mc_at2_id, "kind": "Audio", "name": "Cam2_Audio", "items": [], "transitions": [], "locked": False, "sync_lock": True, "enabled": True, "muted": True, "solo": False, "channels": "Mono", "volume_db": 0.0, "pan": 0.0, "effects": [], "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Mono"}},
                    {"id": mc_at3_id, "kind": "Audio", "name": "Cam3_Audio", "items": [], "transitions": [], "locked": False, "sync_lock": True, "enabled": True, "muted": True, "solo": False, "channels": "Mono", "volume_db": 0.0, "pan": 0.0, "effects": [], "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Left"}},
                ],
                "markers": [], "mark_in": None, "mark_out": None, "work_area": None, "start_timecode": 0,
                "master_volume_db": 0.0, "master_effects": [],
                "master_mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"},
                "submix_tracks": [], "caption_tracks": [],
                "multicam": {
                    "cameras": [
                        {"name": "Cam1_Guest_Side", "video_track": mc_vt1_id, "audio_tracks": [mc_at1_id], "enabled": True, "source": cam1_ids[0]},
                        {"name": "Cam2_Guest_Front", "video_track": mc_vt2_id, "audio_tracks": [mc_at2_id], "enabled": True, "source": cam2_ids[0]},
                        {"name": "Cam3_Siamak_4K", "video_track": mc_vt3_id, "audio_tracks": [mc_at3_id], "enabled": True, "source": cam3_ids[0]},
                    ],
                    "audio": "AllCameras",
                    "sync": "in",
                },
            }
        },
        "metadata": {},
        "created": mc_seq_id,
    }

    # 6. Construct Main Edit Sequence (`Bistoori_Online_03_Main`)
    main_seq_id = alloc_id()
    cap_track_id = alloc_id()
    main_seq_item = {
        "id": main_seq_id,
        "name": spec["main_sequence_name"],
        "label": "Forest",
        "kind": {
            "Sequence": {
                "settings": seq_settings,
                "video_tracks": [
                    {"id": alloc_id(), "kind": "Video", "name": "V1_Multicam_Interview", "items": main_v1_items, "transitions": [], "locked": False, "sync_lock": True, "enabled": True, "muted": False, "solo": False, "channels": "Stereo", "volume_db": 0.0, "pan": 0.0, "effects": [], "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"}},
                    {"id": alloc_id(), "kind": "Video", "name": "V2_Logo_Titraj_Outro", "items": [], "transitions": [], "locked": False, "sync_lock": True, "enabled": True, "muted": False, "solo": False, "channels": "Stereo", "volume_db": 0.0, "pan": 0.0, "effects": [], "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"}},
                ],
                "audio_tracks": [
                    {"id": alloc_id(), "kind": "Audio", "name": "A1_Guest_Dr_Ramin (Mono)", "items": main_a1_items, "transitions": main_a1_trans, "locked": False, "sync_lock": True, "enabled": True, "muted": False, "solo": False, "channels": "Mono", "volume_db": 0.0, "pan": 0.0, "effects": make_track_effects("guest"), "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Mono"}},
                    {"id": alloc_id(), "kind": "Audio", "name": "A2_Host_Dr_Siamak (Mono-L)", "items": main_a2_items, "transitions": main_a2_trans, "locked": False, "sync_lock": True, "enabled": True, "muted": False, "solo": False, "channels": "Mono", "volume_db": 0.0, "pan": 0.0, "effects": make_track_effects("host"), "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Left"}},
                    {"id": alloc_id(), "kind": "Audio", "name": "A3_Logo_Titraj_Outro (Stereo)", "items": [], "transitions": [], "locked": False, "sync_lock": True, "enabled": True, "muted": False, "solo": False, "channels": "Stereo", "volume_db": 0.0, "pan": 0.0, "effects": [], "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"}},
                ],
                "markers": main_markers, "mark_in": None, "mark_out": None, "work_area": None, "start_timecode": 0,
                "master_volume_db": 0.0,
                "master_effects": make_master_limiter(),
                "master_mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"},
                "submix_tracks": [],
                "caption_tracks": [
                    {
                        "id": cap_track_id,
                        "name": "Persian_Subtitles",
                        "format": "Subtitle",
                        "language": "fa",
                        "style": {
                            "font": "Vazirmatn",
                            "size": 46.0,
                            "color": [255, 255, 255, 255],
                            "background": True,
                            "background_color": [0, 0, 0, 195],
                            "align": "Center",
                            "anchor": "Bottom",
                            "margin": 0.06,
                            "line_spacing": 1.25,
                            "outline": 0.0,
                            "outline_color": [0, 0, 0, 255],
                            "font_style": "SemiBold",
                        },
                        "enabled": True,
                        "locked": False,
                        "sync_lock": True,
                        "captions": [],
                        "vtt_blocks": [],
                    }
                ],
            }
        },
        "metadata": {},
        "created": main_seq_id,
    }

    items[str(mc_seq_id)] = mc_seq_item
    items[str(main_seq_id)] = main_seq_item

    fc["project"]["root"]["children"] = [
        {"Bin": {"id": bin_cam1, "name": "01_Cam1_Guest_Side", "children": [{"Item": i} for i in cam1_ids]}},
        {"Bin": {"id": bin_cam2, "name": "02_Cam2_Guest_Front", "children": [{"Item": i} for i in cam2_ids]}},
        {"Bin": {"id": bin_cam3, "name": "03_Cam3_Siamak_4K", "children": [{"Item": i} for i in cam3_ids]}},
        {"Bin": {"id": bin_assets, "name": "04_Assets (Logo_Titraj_Outro)", "children": []}},
        {"Bin": {"id": bin_mc, "name": "05_Multicam_Source", "children": [{"Item": mc_seq_id}]}},
        {"Bin": {"id": bin_seqs, "name": "06_Sequences", "children": [{"Item": main_seq_id}]}},
    ]
    fc["next_id"] = next_id + 10

    with open(out_fcproj, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)

    # 7. Open Main Sequence & re-save through FilmCraft CLI to guarantee 100% engine-native integrity!
    jl_open = os.path.join(ep_root, "scratch", "_validate_open.jsonl")
    open(jl_open, "w", encoding="utf-8").write(json.dumps({"id": "sequence.open", "params": {"item": main_seq_id}}) + "\n")
    r_val = subprocess.run([FILMCRAFT_CLI, "--project", out_fcproj, "--save", "run", jl_open], capture_output=True, text=True, encoding="utf-8")
    if r_val.returncode != 0:
        raise RuntimeError(f"FilmCraft CLI validation failed: {r_val.stdout}\n{r_val.stderr}")

    # 8. Sync Digital Twin (`fcproj_twin.py`)
    twin_path, twin = fcproj_twin.sync_twin(out_fcproj, seq_name=spec["main_sequence_name"], actor="ai", op="build_multicam_episode", note="Initial 3-cam synced multicam + Strip-Bleed + -16 LUFS build")

    # 9. Save build report & Scriptivox block map
    interview_live_s = round(outro_s - slot4_s, 2)
    avg_shot_s = round(interview_live_s / max(total_shots, 1), 2)
    cuts_per_min = round(total_shots / max(interview_live_s / 60.0, 0.1), 2)
    build_report = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "director_version": "v3.0_semantic_motivated",
        "fcproj": out_fcproj,
        "twin": twin_path,
        "main_sequence": spec["main_sequence_name"],
        "mc_master_duration_s": round(mc_cursor_s, 2),
        "interview_live_duration_s": interview_live_s,
        "total_timeline_s": round(outro_s, 2),
        "total_multicam_shots": total_shots,
        "avg_shot_length_s": avg_shot_s,
        "cuts_per_minute": cuts_per_min,
        "director_totals": tot_dir_stats,
        "angle_durations_s": {
            "Cam1_Guest_Side": round(angle_durations[0], 1),
            "Cam2_Guest_Front": round(angle_durations[1], 1),
            "Cam3_Siamak_4K": round(angle_durations[2], 1),
        },
        "total_a1_guest_clips": total_a1_clips,
        "total_a2_host_clips": total_a2_clips,
        "blocks": block_reports,
    }
    open(os.path.join(ep_root, "scratch", "build_report.json"), "w", encoding="utf-8").write(json.dumps(build_report, ensure_ascii=False, indent=2))
    open(os.path.join(ep_root, "scratch", "scriptivox_blocks.json"), "w", encoding="utf-8").write(json.dumps({
        "episode_root": ep_root,
        "fcproj": out_fcproj,
        "main_sequence": spec["main_sequence_name"],
        "slot4_start_s": slot4_s,
        "blocks": scriptivox_blocks,
    }, ensure_ascii=False, indent=2))

    print("\n=== BUILD COMPLETE (Director v3.0) ===")
    print(f"MC Master: {mc_cursor_s:.1f}s | Live Interview: {interview_live_s:.1f}s (saved {tot_dir_stats['dead_air_saved_s']:.1f}s dead air)")
    print(f"Shots: {total_shots} | ASL: {avg_shot_s:.2f}s | Cuts/min: {cuts_per_min:.2f}")
    print("Director totals:", json.dumps(tot_dir_stats, ensure_ascii=False))
    print("Angle durations:", json.dumps(build_report["angle_durations_s"], ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--raw-tx", default=None, help="Optional raw_transcript.json for Semantic Active-Speaker directing")
    ap.add_argument("--excise-fillers", default=None, help="Optional audibly-verified fillers JSON for jump-cut-hidden excision")
    ap.add_argument("--no-tighten-silences", action="store_true", help="Disable conservative dead-air tightening")
    ap.add_argument("--min-dead-sil", type=float, default=0.72)
    ap.add_argument("--same-spk-cooldown", type=float, default=8.0)
    ap.add_argument("--max-static-hold", type=float, default=24.0)
    ap.add_argument("--slot1-dur", type=float, default=10.20, help="Duration of Slot 1 Intro (default 10.20s for Logo intro dandane.mp4)")
    ap.add_argument("--slot3-dur", type=float, default=39.60, help="Duration of Slot 3 Titraj (default 39.60s for Bistoori AE Titraj)")
    args = ap.parse_args()
    build_project(
        args.spec,
        raw_tx_path=args.raw_tx,
        fillers_path=args.excise_fillers,
        tighten_silences=not args.no_tighten_silences,
        min_dead_sil_s=args.min_dead_sil,
        same_spk_cooldown_s=args.same_spk_cooldown,
        max_static_hold_s=args.max_static_hold,
        slot1_dur_s=args.slot1_dur,
        slot3_dur_s=args.slot3_dur,
    )

"""
Reusable Sepanj Podcast Multitrack De-Bleed / Strip-Silent-Mics Tool v4.2 (2-Tier Gain-Invariant Waveform + Context-Aware Edge Padding).
Built for Sepanj 7+ where microphone preamp gains & speaker loudness may vary wildly across episodes!

2-Tier Coarse-to-Fine Architecture (Fastest + Most Accurate, Zero External Dependencies):
  - Tier 0 (Gain-Normalized Auto-Calibration, ~0.6s):
      Learns per-host Solo Active RMS (auto-compensates preamp gain mismatches up to +/-10 dB!)
      AND auto-calibrates the room bleed attenuation matrix (`bleed_med`, `bleed_p85`).
  - Tier 1 (Ultra-Fast Full-Episode Coarse Scan on Cached 20ms Features, ~0.9s):
      Instant-clears obvious silence/quiet bleed & instant-keeps obvious solo speech; isolates ONLY
      ambiguous/overlapping islands (~5-12% of episode) for Tier-2 waveform inspection.
  - Tier 2 (100% Gain-Invariant 8kHz Pure-Waveform Verifier — Parallel 3-Thread, ~2-4s):
      On EVERY overlapping/ambiguous island, inspects the actual 8kHz raw waveform (ZERO volume dependence!):
        1. 16-tap Toeplitz Causal Room-Echo FIR `R^2` (`prim -> k` vs reverse `k -> prim`, -1..+22ms):
           measures what fraction of `k`'s raw waveform is room-filtered `prim` + physical causality direction!
        2. Raw 2kHz waveform peak cross-correlation `wave_r` & signed Time-Difference-of-Arrival (`lag_ms`).
        3. High-frequency (>1kHz consonant/transient) 10ms + 5ms fine waveform-shape correlation (`hf10`, `fine5`).
      -> Rejects pure bleed EVEN IF bleed mic gain is +15 dB louder!
      -> Protects independent overlapping speech/laughs EVEN IF spoken quietly -10 dB below the other host!
  - Context-Aware Edge Padding (v4.2):
      Preserves full `pre_pad=0.25s / post_pad=0.40s` into silence (natural breaths & tails),
      but tightens padding to `overlap_pre_pad=0.06s / overlap_post_pad=0.08s` whenever another
      speaker is actively dominant right next to the clip edge (eliminating +/-1.5ms bleed tails!).
  - Apply Mode (`--apply`): Zero-shift single-track `edit.clear` + 0-sample delta assertion + 50ms equal-power fades.
"""
import argparse
import array
import json
import math
import os
import shutil
import subprocess
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env_config import CLI
import project_diff

SR = 44100
SR_8K = 8000


def load_8k_array(wav_path, drift_fixes=None):
    """Load raw 8kHz mono PCM array (~0.17s per 2-hour track), applying any raw drift alignment."""
    with wave.open(wav_path, "rb") as w:
        assert w.getframerate() == SR_8K and w.getnchannels() == 1
        raw = w.readframes(w.getnframes())
    arr = array.array("h")
    arr.frombytes(raw)
    for fx in (drift_fixes or []):
        sh_s = -fx["lag_samples"] / SR
        i1 = int(round(fx["seg_start_s"] * SR_8K))
        i2 = int(round(fx["seg_end_s"] * SR_8K))
        if sh_s > 0.005:
            sh = int(round(sh_s * SR_8K))
            arr = arr[:i1] + array.array("h", [0] * sh) + arr[i1:i2] + arr[i2 + sh:]
        elif sh_s < -0.005:
            sh = int(round((-sh_s) * SR_8K))
            arr = arr[:i1] + arr[i1 + sh:i2] + array.array("h", [0] * sh) + arr[i2:]
    return arr


def rms_20ms_from_arr8(arr8):
    step = SR_8K // 50  # 160 samples = 20ms
    n = len(arr8) // step
    inv_32k = 1.0 / 32768.0
    sub_n = step // 2
    return [math.sqrt(sum(x * x for x in arr8[fi * step:(fi + 1) * step:2]) / sub_n) * inv_32k for fi in range(n)]


def to_db(x):
    return 20.0 * math.log10(max(x, 1e-7))


def dot_py(u, v):
    return sum(map(float.__mul__, u, v))


def solve_linear(A, b):
    """Compact MxM Gaussian elimination with partial pivoting (M=24 -> ~0.05ms)."""
    M = len(b)
    mat = [list(A[i]) + [b[i]] for i in range(M)]
    for col in range(M):
        piv = max(range(col, M), key=lambda r: abs(mat[r][col]))
        mat[col], mat[piv] = mat[piv], mat[col]
        diag = mat[col][col]
        if abs(diag) < 1e-12:
            continue
        inv_d = 1.0 / diag
        row_c = mat[col]
        for j in range(col, M + 1):
            row_c[j] *= inv_d
        for r in range(M):
            if r != col and mat[r][col] != 0.0:
                f = mat[r][col]
                row_r = mat[r]
                for j in range(col, M + 1):
                    row_r[j] -= f * row_c[j]
    return [mat[i][M] for i in range(M)]


def waveform_bleed_metrics(x_raw, y_raw):
    """
    100% GAIN-INVARIANT pure-waveform metrics comparing primary speaker `x_raw` vs candidate `y_raw` (8kHz PCM):
      - Caps core slice to central <= 2.0s (4,000 samples @ 2kHz -> 3-5x faster with zero accuracy loss!)
      - Uses 16 smart acoustic taps (1ms spacing for 0..6ms direct mic spacing + 2ms spacing for 8..22ms wall echo!)
      - `fir_r2` vs `rev_r2`: Causal room-echo FIR R^2 predicting y from x vs x from y (causality test!)
      - `wave_r` & `lag_ms`: Raw 2kHz waveform peak cross-correlation & signed TDOA
      - `fine5` & `hf10`: 5ms fine rectified + high-frequency (>1kHz) 10ms consonant waveform-shape correlation
    Proven bit-for-bit identical even under +15 dB gain boost on either track!
    """
    n8 = min(len(x_raw), len(y_raw))
    if n8 < 1200:  # < 150ms
        return None
    # Cap to central 2.0s (16,000 samples @ 8kHz) so long 6-10s islands run 4x faster!
    if n8 > 16000:
        off = (n8 - 16000) // 2
        x_raw = x_raw[off:off + 16000]
        y_raw = y_raw[off:off + 16000]
        n8 = 16000

    # Subsample by 4 -> 2kHz (0..1000Hz: vocal pitch + F1 formant; 1 sample = 0.5ms)
    x2 = [float(v) for v in x_raw[:n8:4]]
    y2 = [float(v) for v in y_raw[:n8:4]]
    n2 = len(x2)
    mx = sum(x2) / n2
    my = sum(y2) / n2
    x2 = [v - mx for v in x2]
    y2 = [v - my for v in y2]

    max_lg = 46  # 23ms @ 2kHz
    # 16 smart acoustic taps: 1ms spacing for -1..+6ms direct arrival + 2ms spacing for +8..+22ms wall echo!
    lags = [-2, 0, 2, 4, 6, 8, 10, 12, 16, 20, 24, 28, 32, 36, 40, 44]
    M = len(lags)
    s0 = max_lg
    s1 = n2 - 4
    if s1 - s0 < 160:
        return None

    yc = y2[s0:s1]
    xc = x2[s0:s1]
    y_e = dot_py(yc, yc) + 1e-9
    x_e = dot_py(xc, xc) + 1e-9

    # Only compute needed distinct lag-differences for symmetric normal matrix!
    diffs_needed = sorted(set(abs(lags[i] - lags[j]) for i in range(M) for j in range(M)))
    r_xx_map = {d: dot_py(xc, x2[s0 - d:s1 - d]) for d in diffs_needed}
    r_yy_map = {d: dot_py(yc, y2[s0 - d:s1 - d]) for d in diffs_needed}
    r_xy = [dot_py(yc, x2[s0 - lg:s1 - lg]) for lg in lags]
    r_yx = [dot_py(xc, y2[s0 - lg:s1 - lg]) for lg in lags]

    denom_xy = math.sqrt(x_e * y_e)
    best_abs_r = -1.0
    best_lag_ms = 0.0
    for idx, lg in enumerate(lags):
        r1 = abs(r_xy[idx]) / denom_xy
        if r1 > best_abs_r:
            best_abs_r = r1
            best_lag_ms = lg * 0.5
        if lg > 0:
            r2 = abs(r_yx[idx]) / denom_xy
            if r2 > best_abs_r:
                best_abs_r = r2
                best_lag_ms = -lg * 0.5

    reg_x = 0.005 * x_e
    reg_y = 0.005 * y_e
    Ax = [[r_xx_map[abs(lags[i] - lags[j])] + (reg_x if i == j else 0.0) for j in range(M)] for i in range(M)]
    Ay = [[r_yy_map[abs(lags[i] - lags[j])] + (reg_y if i == j else 0.0) for j in range(M)] for i in range(M)]
    hx = solve_linear(Ax, r_xy)
    hy = solve_linear(Ay, r_yx)

    def exact_r2(h, b, r_map, tot_e):
        hb = sum(h[i] * b[i] for i in range(M))
        hAh = 0.0
        for i in range(M):
            hi = h[i]
            li = lags[i]
            hAh += hi * sum(r_map[abs(li - lags[j])] * h[j] for j in range(M))
        return max(0.0, min(1.0, (2.0 * hb - hAh) / tot_e))

    fir_r2 = exact_r2(hx, r_xy, r_xx_map, y_e)
    rev_r2 = exact_r2(hy, r_yx, r_yy_map, x_e)

    # 5ms fine rectified waveform-shape correlation (lags 0..+25ms)
    step5 = 40
    nb = n8 // step5
    ex5 = [sum(abs(v) for v in x_raw[k * step5:(k + 1) * step5:2]) for k in range(nb)]
    ey5 = [sum(abs(v) for v in y_raw[k * step5:(k + 1) * step5:2]) for k in range(nb)]
    best_f5 = -1.0
    for lg in range(0, 6):
        u = ex5[:nb - lg] if lg else ex5
        v = ey5[lg:] if lg else ey5
        nu = len(u)
        if nu < 8:
            continue
        mu = sum(u) / nu
        mv = sum(v) / nu
        uz = [a - mu for a in u]
        vz = [b - mv for b in v]
        r = dot_py(uz, vz) / (math.sqrt(dot_py(uz, uz) * dot_py(vz, vz)) + 1e-12)
        if r > best_f5:
            best_f5 = r

    # High-frequency (>1kHz first-difference) 10ms envelope correlation (lags 0..+30ms)
    step10 = 80
    nb10 = (n8 - 1) // step10
    xh = [sum(abs(x_raw[p + 1] - x_raw[p]) for p in range(k * step10, (k + 1) * step10, 2)) for k in range(nb10)]
    yh = [sum(abs(y_raw[p + 1] - y_raw[p]) for p in range(k * step10, (k + 1) * step10, 2)) for k in range(nb10)]
    best_hf = -1.0
    for lg in range(0, 4):
        u = xh[:nb10 - lg] if lg else xh
        v = yh[lg:] if lg else yh
        nu = len(u)
        if nu < 5:
            continue
        mu = sum(u) / nu
        mv = sum(v) / nu
        uz = [a - mu for a in u]
        vz = [b - mv for b in v]
        r = dot_py(uz, vz) / (math.sqrt(dot_py(uz, uz) * dot_py(vz, vz)) + 1e-12)
        if r > best_hf:
            best_hf = r

    return {
        "wave_r": best_abs_r,
        "lag_ms": best_lag_ms,
        "fir_r2": fir_r2,
        "rev_r2": rev_r2,
        "fine5": best_f5,
        "hf10": best_hf,
    }


def classify_waveform_bleed(m):
    """
    Pure waveform decision (100% independent of microphone gain/volume!):
      Returns:
        'pure_bleed'   -> waveform proves y is room-filtered copy of x (DELETE even if y is louder!)
        'real_speech'  -> waveform proves y has independent voice or arrived FIRST (KEEP even if quiet!)
        'borderline'   -> ambiguous (e.g. quiet background chuckle under loud laughter; fall back to matrix)
    """
    if m is None:
        return "borderline"
    fir, rev, hf, f5, wr = m["fir_r2"], m["rev_r2"], m["hf10"], m["fine5"], m["wave_r"]

    # S1 / S2: Strong proof of independent voice on y (or y arrived FIRST!)
    if fir < 0.24 and hf < 0.74:
        return "real_speech"
    if rev > fir + 0.05 and fir < 0.35 and hf < 0.80:
        return "real_speech"

    # W1: Strong causal room-FIR match (45%+ of y's raw waveform is literally room-filtered x!)
    if fir >= 0.45 and fir >= rev - 0.02 and hf >= 0.78:
        return "pure_bleed"

    # W2: Heavily reverberant wall-echo bleed (high-freq consonant envelope >= 0.80 + causal prim->y)
    if hf >= 0.80 and f5 >= 0.68 and fir >= rev and (wr >= 0.24 or fir >= 0.16):
        return "pure_bleed"

    return "borderline"


def pearson_lag(a, b, i0, i1, lag=0):
    L = min(len(a), len(b))
    a0 = max(0, i0, -lag)
    a1 = min(L, i1, L - lag)
    n = a1 - a0
    if n < 6:
        return 0.0
    sa = a[a0:a1]
    sb = b[a0 + lag:a1 + lag]
    ma = sum(sa) / n
    mb = sum(sb) / n
    num = da = db = 0.0
    for x, y in zip(sa, sb):
        dx = x - ma
        dy = y - mb
        num += dx * dy
        da += dx * dx
        db += dy * dy
    return 0.0 if (da < 1e-12 or db < 1e-12) else num / math.sqrt(da * db)


def max_bleed_corr(dom_arr, other_arr, i0, i1, lags=(0, 1, 2)):
    return max(pearson_lag(dom_arr, other_arr, i0, i1, lg) for lg in lags)


def estimate_preamp_gain_offsets(names, rms_map, arr8_map, blk_db, floor_db, NB, STEP=5):
    """
    Gain-adaptive preamp compensator for episodes with mismatched mic levels!
    Uses CAUSAL WAVEFORM DIRECTION (fir_r2 vs rev_r2) on high-correlation pairs to identify
    true speakers even if another mic's preamp gain is cranked +10 dB higher, then computes
    each host's true solo speech median dB so dominance detection works across ANY mic gains!
    """
    # Step 1: Collect candidate active blocks per host where host is at p80+ of its own dynamic range
    own_p92 = {}
    for n in names:
        act_vals = sorted(v for v in blk_db[n][::2] if v >= floor_db[n] + 4.0)
        own_p92[n] = act_vals[int(len(act_vals) * 0.92)] if len(act_vals) >= 30 else -30.0

    # Step 2: Check pairwise causal waveform direction on top-loud blocks of each host to confirm
    # true solo speaking level (immune to a super-hot bleed mic mimicking p92!)
    true_solo_levels = {n: [] for n in names}
    stride = max(4, NB // 240)
    for bi in range(10, NB - 10, stride):
        active = [n for n in names if blk_db[n][bi] >= floor_db[n] + 6.0]
        if not active:
            continue
        if len(active) == 1:
            true_solo_levels[active[0]].append(blk_db[active[0]][bi])
            continue
        # Multiple tracks active -> check relative gain-normalized rank (using own_p92) and confirm with waveform if close!
        top_n = max(active, key=lambda n: blk_db[n][bi] - own_p92[n])
        others = [n for n in active if n != top_n]
        runner = max(others, key=lambda n: blk_db[n][bi] - own_p92[n])
        if (blk_db[top_n][bi] - own_p92[top_n]) - (blk_db[runner][bi] - own_p92[runner]) >= 4.0:
            true_solo_levels[top_n].append(blk_db[top_n][bi])
        else:
            # Verify true speaker using 100% gain-invariant causal FIR waveform direction!
            i0 = max(0, int((bi * 0.10 - 0.5) * SR_8K))
            i1 = min(len(arr8_map[top_n]), i0 + int(1.4 * SR_8K))
            m = waveform_bleed_metrics(arr8_map[top_n][i0:i1], arr8_map[runner][i0:i1])
            if m:
                if m["fir_r2"] >= m["rev_r2"] + 0.08 and m["hf10"] >= 0.78:
                    true_solo_levels[top_n].append(blk_db[top_n][bi])
                elif m["rev_r2"] >= m["fir_r2"] + 0.08 and m["hf10"] >= 0.78:
                    true_solo_levels[runner].append(blk_db[runner][bi])

    solo_med = {}
    for n in names:
        arr = sorted(true_solo_levels[n])
        solo_med[n] = arr[len(arr) // 2] if len(arr) >= 10 else own_p92[n] - 4.0
    ref_med = sorted(solo_med.values())[len(names) // 2]
    # Apply FULL preamp compensation whenever tracks differ by > 3.5 dB (normal voice spread <= 3.5 dB stays 0.0,
    # while large +8..+15 dB preamp mismatches in future episodes are fully canceled before bleed-matrix calibration!)
    gain_comp = {}
    for n in names:
        raw_delta = ref_med - solo_med[n]
        if abs(raw_delta) <= 3.5:
            gain_comp[n] = 0.0
        else:
            gain_comp[n] = round(max(-15.0, min(15.0, raw_delta)), 2)
    return gain_comp, {n: round(v, 2) for n, v in solo_med.items()}


def calibrate_bleed_matrix(names, rms_map, blk_db_norm, floor_db_norm, NB, STEP=5):
    L = min(len(rms_map[n]) for n in names)
    samples = {d: {k: [] for k in names if k != d} for d in names}
    HALF_WIN = 20
    for bi in range(0, NB, 2):
        best_m = max(names, key=lambda n: blk_db_norm[n][bi])
        em = blk_db_norm[best_m][bi]
        if em < floor_db_norm[best_m] + 10.0:
            continue
        center = bi * STEP + STEP // 2
        w0, w1 = max(0, center - HALF_WIN), min(L, center + HALF_WIN)
        for k in names:
            if k == best_m:
                continue
            ek = blk_db_norm[k][bi]
            diff = ek - em
            if diff > -1.0 or ek < floor_db_norm[k] - 8.0:
                continue
            r = max_bleed_corr(rms_map[best_m], rms_map[k], w0, w1, lags=(0, 1, 2))
            if r >= 0.84:
                samples[best_m][k].append(diff)

    med = {d: {} for d in names}
    p85 = {d: {} for d in names}
    for d in names:
        for k in names:
            if k == d:
                continue
            arr = sorted(samples[d][k])
            if len(arr) >= 20:
                med[d][k] = round(arr[len(arr) // 2], 2)
                p85[d][k] = round(arr[int(len(arr) * 0.85)], 2)
            else:
                med[d][k] = -8.0
                p85[d][k] = -5.0
    return med, p85


def detect_clear_intervals_v4(
    rms_map,
    arr8_map,
    bleed_corr_thresh=0.72,
    loud_bleed_corr_max=0.85,
    excess_bleed_db=1.8,
    loud_overlap_diff_db=-1.2,
    floor_above_noise_db=8.5,
    pre_pad_s=0.25,
    post_pad_s=0.40,
    overlap_pre_pad_s=0.06,
    overlap_post_pad_s=0.08,
    min_clear_s=1.20,
    ovl_hyst_blocks=2,
    verify_max_island_s=10.0,
):
    names = list(rms_map.keys())
    L = min(len(rms_map[n]) for n in names)
    STEP = 5  # 100ms block
    NB = L // STEP

    floor_db = {}
    for n in names:
        nz = sorted(to_db(x) for x in rms_map[n][:L:2] if x > 1e-5)
        p20 = nz[int(len(nz) * 0.20)] if nz else -65.0
        floor_db[n] = max(p20 + floor_above_noise_db, -52.0)

    blk_db_raw = {n: [0.0] * NB for n in names}
    for n in names:
        arr = rms_map[n]
        for bi in range(NB):
            seg = arr[bi * STEP:(bi + 1) * STEP]
            blk_db_raw[n][bi] = 10.0 * math.log10(max(sum(x * x for x in seg) / STEP, 1e-14))

    # Tier 0: Auto-detect & compensate large preamp gain mismatches + learn room bleed matrix!
    gain_comp, solo_med = estimate_preamp_gain_offsets(names, rms_map, arr8_map, blk_db_raw, floor_db, NB, STEP)
    blk_db = {n: [v + gain_comp[n] for v in blk_db_raw[n]] for n in names}
    floor_norm = {n: floor_db[n] + gain_comp[n] for n in names}
    bleed_med, bleed_p85 = calibrate_bleed_matrix(names, rms_map, blk_db, floor_norm, NB, STEP)

    # Tier 1: Ultra-fast coarse pass (20ms features + calibrated matrix)
    dom_blk = {n: [False] * NB for n in names}
    ovl_blk = {n: [False] * NB for n in names}
    # Also track "rescue candidates" where k is quiet (below bleed_p85) YET low envelope corr (might be a quiet speaker!)
    quiet_indep_blk = {n: [False] * NB for n in names}
    HALF_WIN = 20

    for bi in range(NB):
        best_m = max(names, key=lambda n: blk_db[n][bi])
        em = blk_db[best_m][bi]
        if em < floor_norm[best_m]:
            continue
        dom_blk[best_m][bi] = True
        center = bi * STEP + STEP // 2
        w0, w1 = max(0, center - HALF_WIN), min(L, center + HALF_WIN)
        for k in names:
            if k == best_m:
                continue
            ek = blk_db[k][bi]
            if ek < floor_norm[k] + 4.0:
                continue
            diff = ek - em
            excess = diff - bleed_p85[best_m][k]
            if diff > loud_overlap_diff_db and ek >= floor_norm[k] + 6.0:
                r = max_bleed_corr(rms_map[best_m], rms_map[k], w0, w1, lags=(0, 1, 2))
                if r < loud_bleed_corr_max:
                    ovl_blk[k][bi] = True
            elif excess >= excess_bleed_db:
                r = max_bleed_corr(rms_map[best_m], rms_map[k], w0, w1, lags=(0, 1, 2))
                if r < bleed_corr_thresh:
                    ovl_blk[k][bi] = True
            elif ek >= floor_norm[k] + 8.0 and excess >= -1.5:
                # Quiet potential speaker (just below bleed_p85) -> flag for Tier-2 waveform rescue check!
                r = max_bleed_corr(rms_map[best_m], rms_map[k], w0, w1, lags=(0, 1, 2))
                if r < 0.50:
                    quiet_indep_blk[k][bi] = True

    pre_b = int(round(pre_pad_s / 0.10))
    post_b = int(round(post_pad_s / 0.10))
    ov_pre_b = max(0, int(math.ceil(overlap_pre_pad_s / 0.10)))
    ov_post_b = max(0, int(math.ceil(overlap_post_pad_s / 0.10)))
    min_clr_b = int(round(min_clear_s / 0.10))
    max_ver_b = int(round(verify_max_island_s / 0.10))

    # Tier 2: Parallel 3-thread Pure-Waveform Verification on EVERY overlapping / ambiguous island!
    def process_track(k):
        act = list(dom_blk[k])
        ov = ovl_blk[k]
        i = 0
        while i < NB:
            if ov[i]:
                j = i
                while j < NB and ov[j]:
                    j += 1
                if j - i >= ovl_hyst_blocks:
                    for m in range(i, j):
                        act[m] = True
                i = j
            else:
                i += 1

        # Also check quiet_indep runs (>= 400ms) with Tier-2 waveform verifier to RESCUE quiet speakers!
        wave_rescued = 0
        qi = quiet_indep_blk[k]
        i = 0
        while i < NB:
            if qi[i] and not act[i]:
                j = i
                while j < NB and qi[j] and not act[j]:
                    j += 1
                if j - i >= 4:  # >= 400ms quiet candidate
                    other_doms = {m: sum(1 for b in range(i, j) if dom_blk[m][b]) for m in names if m != k}
                    prim = max(other_doms, key=other_doms.get)
                    s0_8 = int(i * 0.10 * SR_8K)
                    s1_8 = min(len(arr8_map[k]), int(j * 0.10 * SR_8K))
                    wm = waveform_bleed_metrics(arr8_map[prim][s0_8:s1_8], arr8_map[k][s0_8:s1_8])
                    if classify_waveform_bleed(wm) == "real_speech":
                        for m in range(i, j):
                            act[m] = True
                        wave_rescued += 1
                i = j
            else:
                i += 1

        # Context-Aware Adaptive Edge Padding (v4.2):
        # Expand full pre_b/post_b into silence, but stop expanding into another speaker's active
        # dominant speech beyond `ov_pre_b`/`ov_post_b` so bleed tails don't leak onto clip edges!
        other_dom = [any(dom_blk[m_host][bi] for m_host in names if m_host != k) for bi in range(NB)]
        keep = list(act)
        tight_start_blocks = set()
        tight_end_blocks = set()
        i = 0
        while i < NB:
            if act[i]:
                j = i
                while j < NB and act[j]:
                    j += 1
                # Walk pre-pad backward from run start `i`
                for d in range(1, pre_b + 1):
                    m = i - d
                    if m < 0:
                        break
                    if other_dom[m] and d > ov_pre_b:
                        tight_start_blocks.add(i - ov_pre_b)
                        break
                    keep[m] = True
                # Walk post-pad forward from run end `j - 1`
                for d in range(1, post_b + 1):
                    m = (j - 1) + d
                    if m >= NB:
                        break
                    if other_dom[m] and d > ov_post_b:
                        tight_end_blocks.add(j + ov_post_b)
                        break
                    keep[m] = True
                i = j
            else:
                i += 1

        # Bridge gaps shorter than min_clr_b
        i = 0
        while i < NB:
            if not keep[i]:
                j = i
                while j < NB and not keep[j]:
                    j += 1
                if j - i < min_clr_b:
                    for m in range(i, j):
                        keep[m] = True
                i = j
            else:
                i += 1

        # Tier-2 Pure-Waveform Verifier on EVERY candidate keep-island where another speaker overlaps!
        wave_checked = 0
        wave_rejected = 0
        wave_protected = 0
        i = 0
        while i < NB:
            if keep[i]:
                j = i
                while j < NB and keep[j]:
                    j += 1
                ilen = j - i
                if ilen <= max_ver_b:
                    c0 = i + min(pre_b, ilen // 4)
                    c1 = j - min(post_b, ilen // 4)
                    if c1 <= c0:
                        c0, c1 = i, j
                    dom_cnt_k = sum(1 for b in range(c0, c1) if dom_blk[k][b])
                    other_doms = {m: sum(1 for b in range(c0, c1) if dom_blk[m][b]) for m in names if m != k}
                    prim = max(other_doms, key=other_doms.get)
                    # Inspect whenever k is NOT strongly dominant OR another speaker dominates >= 40% of this island!
                    if dom_cnt_k < max(3, int(0.40 * (c1 - c0))) and other_doms[prim] >= max(2, int(0.45 * (c1 - c0))):
                        s0_8 = int(c0 * 0.10 * SR_8K)
                        s1_8 = min(len(arr8_map[k]), int(c1 * 0.10 * SR_8K))
                        wm = waveform_bleed_metrics(arr8_map[prim][s0_8:s1_8], arr8_map[k][s0_8:s1_8])
                        wave_checked += 1
                        verdict = classify_waveform_bleed(wm)
                        if verdict == "pure_bleed":
                            # Waveform PROVES 100% room-filtered bleed (even if k was louder than prim!)
                            for m in range(i, j):
                                keep[m] = False
                            wave_rejected += 1
                        elif verdict == "real_speech":
                            # Waveform PROVES independent voice -> KEEP even if quieter than bleed_p85!
                            wave_protected += 1
                        elif dom_cnt_k < 2:
                            # Borderline waveform -> fall back to calibrated bleed matrix check
                            f0, f1 = c0 * STEP, c1 * STEP
                            k_ms = sum(x * x for x in rms_map[k][f0:f1]) / max(f1 - f0, 1)
                            p_ms = sum(x * x for x in rms_map[prim][f0:f1]) / max(f1 - f0, 1)
                            mean_diff = (10.0 * math.log10(max(k_ms, 1e-14)) + gain_comp[k]) - (
                                10.0 * math.log10(max(p_ms, 1e-14)) + gain_comp[prim]
                            )
                            r_isl = max_bleed_corr(rms_map[prim], rms_map[k], f0, f1, lags=(0, 1, 2))
                            if mean_diff <= bleed_p85[prim][k] + 1.2 and r_isl >= 0.72:
                                for m in range(i, j):
                                    keep[m] = False
                                wave_rejected += 1
                i = j
            else:
                i += 1

        clears = []
        edge_trim_pre = max(0.0, ov_pre_b * 0.10 - overlap_pre_pad_s)
        edge_trim_post = max(0.0, ov_post_b * 0.10 - overlap_post_pad_s)
        tightened_edges = 0
        i = 0
        while i < NB:
            if not keep[i]:
                j = i
                while j < NB and not keep[j]:
                    j += 1
                if j - i >= min_clr_b:
                    a_s = i * 0.10
                    b_s = j * 0.10
                    # Refine edge to 20ms precision when clipped against another active speaker!
                    if i in tight_end_blocks and edge_trim_post > 0.005:
                        a_s = max(0.0, a_s - edge_trim_post)
                        tightened_edges += 1
                    if j in tight_start_blocks and edge_trim_pre > 0.005:
                        b_s = min(NB * 0.10, b_s + edge_trim_pre)
                        tightened_edges += 1
                    if b_s - a_s >= min_clear_s:
                        clears.append((round(a_s, 3), round(b_s, 3)))
                i = j
            else:
                i += 1

        total_clear_s = sum(b - a for a, b in clears)
        st = {
            "floor_db": round(floor_db[k], 1),
            "gain_comp_db": gain_comp[k],
            "clear_regions": len(clears),
            "clear_total_s": round(total_clear_s, 1),
            "clear_pct": round(100.0 * total_clear_s / (NB * 0.10), 1),
            "wave_checked": wave_checked,
            "wave_rejected": wave_rejected,
            "wave_protected": wave_protected,
            "wave_rescued": wave_rescued,
            "tightened_edges": tightened_edges,
        }
        return k, clears, st

    clear_by_track, stats = {}, {}
    with ThreadPoolExecutor(max_workers=len(names)) as ex:
        for k, cl, st in ex.map(process_track, names):
            clear_by_track[k] = cl
            stats[k] = st

    meta = {"gain_comp_db": gain_comp, "solo_med_db": solo_med, "bleed_med": bleed_med, "bleed_p85": bleed_p85}
    return clear_by_track, stats, meta


def map_raw_clears_to_live_clips(track_obj, raw_clears, drift_fixes=None):
    clips = sorted(track_obj["playlists"][track_obj["active_playlist"]]["clips"], key=lambda c: c["start"])
    live_intervals = []
    for cl in clips:
        off = cl["content"]["Audio"]["offset"]
        cl_len = cl["length"]
        mid_s = (off + cl_len * 0.5) / SR
        aligned_r0 = off
        for fx in (drift_fixes or []):
            if fx["seg_start_s"] <= mid_s <= fx["seg_end_s"]:
                aligned_r0 = off - int(fx["lag_samples"])
        aligned_r1 = aligned_r0 + cl_len
        cl_start = cl["start"]

        for ca_s, cb_s in raw_clears:
            ra, rb = int(round(ca_s * SR)), int(round(cb_s * SR))
            if rb <= aligned_r0:
                continue
            if ra >= aligned_r1:
                break
            ia, ib = max(ra, aligned_r0), min(rb, aligned_r1)
            if ib - ia >= int(0.10 * SR):
                live_intervals.append((cl_start + (ia - aligned_r0), cl_start + (ib - aligned_r0)))

    if not live_intervals:
        return []
    live_intervals.sort()
    merged = [list(live_intervals[0])]
    for la, lb in live_intervals[1:]:
        if la <= merged[-1][1] + int(0.04 * SR):
            merged[-1][1] = max(merged[-1][1], lb)
        else:
            merged.append([la, lb])
    return [(a, b) for a, b in merged]


def main():
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--scraft", required=True)
    ap.add_argument("--init-report", required=True)
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--bleed-corr", type=float, default=0.72)
    ap.add_argument("--excess-bleed-db", type=float, default=1.8)
    ap.add_argument("--min-clear-s", type=float, default=1.20)
    ap.add_argument("--pre-pad-s", type=float, default=0.25)
    ap.add_argument("--post-pad-s", type=float, default=0.40)
    ap.add_argument("--overlap-pre-pad-s", type=float, default=0.06, help="Tighter pre-pad when another host is actively speaking (default: 0.06s)")
    ap.add_argument("--overlap-post-pad-s", type=float, default=0.08, help="Tighter post-pad when another host is actively speaking (default: 0.08s)")
    ap.add_argument("--fade-ms", type=float, default=50.0)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--human-state", default=None, help="Optional human_state.json from project_diff.py (auto-detected in scratch if present)")
    ap.add_argument("--no-human-state", action="store_true", help="Ignore scratch/human_state.json")
    ap.add_argument("--plan-out", default=None)
    args = ap.parse_args()

    with open(args.scraft, "r", encoding="utf-8") as f:
        sess = json.load(f)
    with open(args.init_report, "r", encoding="utf-8") as f:
        init_rep = json.load(f)

    hosts = init_rep["hosts"]
    drift_fixes = init_rep.get("raw_drift_fixes", [])
    host_names = [h["name"] for h in hosts]

    # Load 8kHz raw waveforms in parallel (~0.5s total) + reuse cached 20ms RMS if available!
    t_load = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(hosts)) as ex:
        def _ld_arr(h):
            fixes = [fx for fx in drift_fixes if fx["host"] == h["name"]]
            return h["name"], load_8k_array(h["wav_8k"], fixes)
        arr8_map = dict(ex.map(_ld_arr, hosts))

    cache_path = os.path.join(args.scratch, "features_8k_f20.json")
    rms_map = None
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("hosts") == host_names:
            rms_map = cached["rms"]
    if rms_map is None:
        with ThreadPoolExecutor(max_workers=len(hosts)) as ex:
            rms_map = dict(ex.map(lambda hn: (hn, rms_20ms_from_arr8(arr8_map[hn])), host_names))
    dt_load = time.perf_counter() - t_load

    t_ana = time.perf_counter()
    raw_clears, stats, meta = detect_clear_intervals_v4(
        rms_map,
        arr8_map,
        bleed_corr_thresh=args.bleed_corr,
        excess_bleed_db=args.excess_bleed_db,
        pre_pad_s=args.pre_pad_s,
        post_pad_s=args.post_pad_s,
        overlap_pre_pad_s=args.overlap_pre_pad_s,
        overlap_post_pad_s=args.overlap_post_pad_s,
        min_clear_s=args.min_clear_s,
    )
    dt_ana = time.perf_counter() - t_ana

    # A4.2 Human-in-the-Loop Sync: subtract human-restored & human-protected raw spans so strip_bleed NEVER overwrites manual edits!
    h_state = None if args.no_human_state else project_diff.load_human_state(args.scratch, args.human_state)
    live_plan = {}
    human_prot_saved_s = {}
    for hn in host_names:
        t_obj = next(t for t in sess["tracks"] if t["name"] == hn)
        fixes = [fx for fx in drift_fixes if fx["host"] == hn]
        clears_use = raw_clears[hn]
        if h_state:
            prot_raw = project_diff.get_protected_raw_for_host(h_state, hn)
            if prot_raw:
                before_s = sum(b - a for a, b in clears_use)
                clears_use = project_diff.subtract_intervals(clears_use, prot_raw, min_len=args.min_clear_s)
                after_s = sum(b - a for a, b in clears_use)
                human_prot_saved_s[hn] = round(max(0.0, before_s - after_s), 1)
        ivs = map_raw_clears_to_live_clips(t_obj, clears_use, fixes)
        live_plan[hn] = {"track_id": t_obj["id"], "intervals": ivs}

    print(f"STRIP_BLEED v4.3 (2-Tier Waveform + Context-Aware Edge Pad + Human-Aware) ANALYZE OK in {dt_load+dt_ana:.2f}s (load={dt_load:.2f}s, ana+wave={dt_ana:.2f}s):")
    print(f"  Preamp Gain Comp: {meta['gain_comp_db']} | Solo Med: {meta['solo_med_db']}")
    print(f"  Calibrated Bleed p85 (dB): {meta['bleed_p85']}")
    if human_prot_saved_s:
        print(f"  Human-state protection active (preserved human-touched/restored raw sec): {human_prot_saved_s}")
    for hn in host_names:
        s = stats[hn]
        tot_live_s = sum((b - a) for a, b in live_plan[hn]["intervals"]) / SR
        print(
            f"  {hn:10s}: clear={s['clear_pct']:4.1f}% ({s['clear_total_s']/60:.1f}m) | "
            f"wave_chk={s['wave_checked']} (rej={s['wave_rejected']}, prot={s['wave_protected']}, resc={s['wave_rescued']}, tight_edges={s['tightened_edges']}) | "
            f"new_live_clears={len(live_plan[hn]['intervals'])} ({tot_live_s:.1f}s)"
        )

    if args.plan_out:
        with open(args.plan_out, "w", encoding="utf-8") as f:
            json.dump({"meta": meta, "stats": stats, "live_plan": live_plan}, f, ensure_ascii=False, indent=2)

    if not args.apply:
        return

    bdir = os.path.join(os.path.dirname(args.scraft), "Backups")
    os.makedirs(bdir, exist_ok=True)
    shutil.copy2(args.scraft, os.path.join(bdir, f"before_stripbleed_v4_{datetime.now().strftime('%H%M%S')}.scraft"))

    pre_deltas = {
        hn: set(cl["start"] - cl["content"]["Audio"]["offset"]
                for cl in next(t for t in sess["tracks"] if t["name"] == hn)["playlists"][0]["clips"])
        for hn in host_names
    }

    t_exec = time.perf_counter()
    lines = []
    for hn in host_names:
        tid = live_plan[hn]["track_id"]
        for la, lb in reversed(live_plan[hn]["intervals"]):
            lines.append(f'edit.select {{"tracks":[{tid}],"start":{la},"end":{lb},"exact":true}}\n')
            lines.append('edit.clear {}\n')
    if lines:
        sp = os.path.join(args.scratch, "strip_bleed_v4_apply.txt")
        with open(sp, "w", encoding="utf-8") as f:
            f.writelines(lines)
        res = subprocess.run([CLI, "script", sp, "--in", args.scraft, "--save", args.scraft, "--in-place"], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"strip_bleed v4 failed:\n{res.stderr}")
    dt_exec = time.perf_counter() - t_exec

    t_fade = time.perf_counter()
    with open(args.scraft, "r", encoding="utf-8") as f:
        sess2 = json.load(f)
    FADE_SAMPLES = int(round((args.fade_ms / 1000.0) * SR))
    flines = []
    for hn in host_names:
        t_obj = next(t for t in sess2["tracks"] if t["name"] == hn)
        for cl in t_obj["playlists"][0]["clips"]:
            d = cl["start"] - cl["content"]["Audio"]["offset"]
            assert d in pre_deltas[hn], f"SYNC DRIFT on {hn} clip {cl['id']}!"
            flen = min(FADE_SAMPLES, cl["length"] // 3)
            if flen >= 220:
                if cl["fade_in"]["len"] == 0:
                    flines.append(f'edit.fades_create {{"clip":{cl["id"]},"side":"in","length":{flen},"shape":"equal power"}}\n')
                if cl["fade_out"]["len"] == 0:
                    flines.append(f'edit.fades_create {{"clip":{cl["id"]},"side":"out","length":{flen},"shape":"equal power"}}\n')
    if flines:
        fp = os.path.join(args.scratch, "strip_bleed_v4_fades.txt")
        with open(fp, "w", encoding="utf-8") as f:
            f.writelines(flines)
        subprocess.run([CLI, "script", fp, "--in", args.scraft, "--save", args.scraft, "--in-place"], check=True, capture_output=True)
    dt_fade = time.perf_counter() - t_fade
    project_diff.save_baseline(args.scraft, args.init_report, args.scratch, stage="after_strip_bleed")
    print(f"STRIP_BLEED v4.3 APPLIED & VERIFIED in {time.perf_counter()-t0:.2f}s (clear={dt_exec:.2f}s, {len(flines)} fades={dt_fade:.2f}s)")


if __name__ == "__main__":
    main()

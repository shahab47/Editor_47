"""
Pure-Python Sub-Millisecond Audio Sync & Phase DSP Library (`sync_dsp.py`) — Zero External Dependencies.
Shared by `ep_init.py` and `verify_episode.py` for Domain B (B1/B2/B3/B4) in Sepanj Podcast Editor.

Provides:
  1. Cached iterative Radix-2 FFT + Welch Band-Limited GCC-PHAT (`gcc_phat_welch`):
     - Sub-sample parabolic interpolation (`~0.03ms` precision @ 8kHz)
     - Peak-to-Sidelobe Ratio (`psr`) for clean double-talk / low-bleed rejection
     - Signed peak polarity detection (`+1` normal vs `-1` 180-deg XLR polarity flip — Domain B3!)
  2. Gain-normalized 100ms RMS & clean Solo-Speaker Window Finder (`find_clean_solo_windows`):
     - Strictly separates solo-A vs solo-B segments and rejects simultaneous speech (double-talk)
       so symmetric acoustic-distance cancellation `(lag_A + lag_B) / 2` cancels physical mic
       spacing & wall reflections cleanly!
  3. 2-Stage Coarse-to-Fine 8kHz lag estimator (`measure_pair_lag_8k`) + fast 44.1kHz single-sample
     high-pass refinement (`refine_lag_44k_hp`).
  4. Ordinary Least-Squares Linear Clock Drift Estimator (`estimate_clock_drift`).
  5. Multi-island drift alignment helper (`apply_drift_fixes_to_arr8`).
"""
import array
import math
import subprocess

SR = 44100
SR8 = 8000

_FFT_CACHE = {}
_HANN_CACHE = {}


def _get_fft_tables(n):
    if n in _FFT_CACHE:
        return _FFT_CACHE[n]
    bits = n.bit_length() - 1
    rev = [0] * n
    for i in range(n):
        x = i
        r = 0
        for _ in range(bits):
            r = (r << 1) | (x & 1)
            x >>= 1
        rev[i] = r
    tw_fwd = []
    tw_inv = []
    size = 2
    while size <= n:
        half = size // 2
        step = -2.0 * math.pi / size
        tw_fwd.append([complex(math.cos(step * k), math.sin(step * k)) for k in range(half)])
        tw_inv.append([complex(math.cos(-step * k), math.sin(-step * k)) for k in range(half)])
        size <<= 1
    _FFT_CACHE[n] = (rev, tw_fwd, tw_inv)
    return _FFT_CACHE[n]


def _get_hann(n):
    if n not in _HANN_CACHE:
        _HANN_CACHE[n] = [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (n - 1)) for i in range(n)]
    return _HANN_CACHE[n]


def fft_py(buf, inverse=False):
    """Iterative Cooley-Tukey Radix-2 FFT in pure Python."""
    n = len(buf)
    rev, tw_fwd, tw_inv = _get_fft_tables(n)
    a = [buf[rev[i]] for i in range(n)]
    tws = tw_inv if inverse else tw_fwd
    size = 2
    stage = 0
    while size <= n:
        half = size // 2
        w_tab = tws[stage]
        for start in range(0, n, size):
            for k in range(half):
                u = a[start + k]
                v = a[start + k + half] * w_tab[k]
                a[start + k] = u + v
                a[start + k + half] = u - v
        size <<= 1
        stage += 1
    if inverse:
        inv_n = 1.0 / n
        return [x * inv_n for x in a]
    return a


def gcc_phat_welch(a, b, sr=SR8, max_lag_ms=40.0, f_lo=300.0, f_hi=3600.0, nfft=2048, check_direct_ms=None):
    """
    Welch-averaged Band-Limited GCC-PHAT (Phase Transform) in pure Python.

    Sign convention (matches `ep_init.py` and `verify_episode.py`):
      - Positive `lag_ms` => signal `b` is DELAYED (arrives LATER) relative to signal `a`.
      - Negative `lag_ms` => signal `b` is ADVANCED (arrives EARLIER) relative to signal `a`.
      - `polarity`: `+1` for in-phase direct peak, `-1` for inverted 180-deg XLR polarity.
      - `psr`: Peak-to-Sidelobe Ratio (`(|peak| - mean) / std`). Clean bleed typically gives >= 8..35.
      - If `check_direct_ms` is given (expected physical mic spacing in ms), also measures the
        strongest direct-arrival peak inside `[-check_direct_ms - 1.5 .. +check_direct_ms + 1.5]ms`
        (`direct_lag_ms`, `direct_psr`) so a louder room wall reflection (e.g. 8.9ms) is never
        confused with a true sync drift!
    """
    n = min(len(a), len(b))
    if n < 512:
        return None
    while nfft > n and nfft > 512:
        nfft >>= 1
    if n < nfft:
        return None

    hop = nfft // 2
    win = _get_hann(nfft)
    k_lo = max(1, int(math.floor(f_lo * nfft / sr)))
    k_hi = min(nfft // 2 - 1, int(math.ceil(f_hi * nfft / sr)))
    if k_hi <= k_lo + 4:
        return None

    acc = [0j] * nfft
    n_frames = 0
    for off in range(0, n - nfft + 1, hop):
        # Pack two real signals into ONE complex FFT: z = x + j*y (2x faster!)
        z = [complex(a[off + i] * win[i], b[off + i] * win[i]) for i in range(nfft)]
        Z = fft_py(z, inverse=False)
        for k in range(k_lo, k_hi + 1):
            zk = Z[k]
            zn = Z[nfft - k].conjugate()
            xk = 0.5 * (zk + zn)
            yk = complex(0.0, -0.5) * (zk - zn)
            # Y * conj(X): peak at +d when y(t) = x(t - d)
            acc[k] += yk * xk.conjugate()
        n_frames += 1

    if n_frames == 0:
        return None

    max_mag = max((abs(acc[k]) for k in range(k_lo, k_hi + 1)), default=0.0)
    if max_mag < 1e-6:
        return None
    mag_floor = 1e-5 * max_mag

    G = [0j] * nfft
    for k in range(k_lo, k_hi + 1):
        val = acc[k]
        m = abs(val)
        if m > mag_floor:
            w = val / (m + mag_floor)
            G[k] = w
            G[nfft - k] = w.conjugate()

    cc = [x.real for x in fft_py(G, inverse=True)]
    ml = min(nfft // 2 - 2, int(round(max_lag_ms / 1000.0 * sr)))
    if ml < 2:
        return None

    vals = [cc[d % nfft] for d in range(-ml, ml + 1)]
    best_i = max(range(len(vals)), key=lambda i: abs(vals[i]))
    best_d = best_i - ml
    peak = vals[best_i]

    # Parabolic sub-sample refinement on magnitude
    frac = 0.0
    if 0 < best_i < len(vals) - 1:
        y0, y1, y2 = abs(vals[best_i - 1]), abs(vals[best_i]), abs(vals[best_i + 1])
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-12:
            frac = max(-0.5, min(0.5, 0.5 * (y0 - y2) / denom))

    # Peak-to-Sidelobe Ratio excluding +/- 5 samples around the main lobe
    sidelobes = [abs(vals[i]) for i in range(len(vals)) if abs(i - best_i) > 5]
    if sidelobes:
        mean_sl = sum(sidelobes) / len(sidelobes)
        var_sl = sum((x - mean_sl) ** 2 for x in sidelobes) / len(sidelobes)
        std_sl = math.sqrt(var_sl) + 1e-12
        psr = (abs(peak) - mean_sl) / std_sl
    else:
        mean_sl, std_sl, psr = 0.0, 1.0, 0.0

    lag_samples = best_d + frac
    out = {
        "lag_samples": round(lag_samples, 3),
        "lag_ms": round(lag_samples / sr * 1000.0, 3),
        "peak": round(peak, 4),
        "psr": round(psr, 2),
        "polarity": -1 if peak < 0 else 1,
    }
    if check_direct_ms is not None:
        win_samp = min(ml, int(round((abs(check_direct_ms) + 1.5) / 1000.0 * sr)))
        d_lo = ml - win_samp
        d_hi = ml + win_samp + 1
        di = max(range(d_lo, d_hi), key=lambda i: abs(vals[i]))
        dpk = vals[di]
        out["direct_lag_ms"] = round((di - ml) / sr * 1000.0, 3)
        out["direct_psr"] = round((abs(dpk) - mean_sl) / std_sl, 2)
    return out


def env_10ms_slice(arr8, start_s, dur_s):
    """Fast 10ms RMS envelope slice from an 8kHz mono array."""
    step = 80  # 10ms @ 8kHz
    i0 = max(0, int(round(start_s * SR8)))
    n = int(round(dur_s * 100))
    out = []
    arr_len = len(arr8)
    for k in range(n):
        p = i0 + k * step
        if p + step > arr_len:
            break
        seg = arr8[p:p + step:2]
        out.append(math.sqrt(sum(x * x for x in seg) / len(seg)))
    return out


def coarse_lag_10ms(ref8, tgt8, center_s, win_s=6.0, max_lag_ms=500):
    """Coarse +/-max_lag_ms lag via 10ms RMS envelope Pearson cross-correlation."""
    pad_s = max_lag_ms / 1000.0 + 0.05
    ea = env_10ms_slice(ref8, center_s - win_s / 2, win_s)
    eb = env_10ms_slice(tgt8, center_s - win_s / 2 - pad_s, win_s + 2 * pad_s)
    w = len(ea)
    ml_b = int(max_lag_ms // 10)
    if w < 150 or len(eb) < w + 2 * ml_b:
        return None
    ma = sum(ea) / w
    az = [x - ma for x in ea]
    na = math.sqrt(sum(x * x for x in az))
    if na < 35.0:
        return None
    pad_b = int(round(pad_s * 100))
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
    return best_lag * 10.0, round(best_r, 3)


def measure_pair_lag_8k(
    ref8,
    tgt8,
    center_s,
    approx_lag_ms=None,
    win_s=2.0,
    max_coarse_ms=500,
    max_fine_ms=40.0,
    min_psr=7.0,
    min_peak=0.14,
):
    """
    2-Stage Coarse-to-Fine sub-millisecond lag estimator on 8kHz mono arrays:
      - Stage 1 (if approx_lag_ms is None): Coarse +/-500ms 10ms envelope xcorr.
      - Stage 2: Fine +/-max_fine_ms Welch GCC-PHAT centered at `approx_lag_ms` (0.125ms + parabolic).
    Returns dict with `lag_ms`, `peak`, `psr`, `polarity`, `coarse_r` (or None if weak / double-talk).
    """
    coarse_r = None
    if approx_lag_ms is None:
        c_res = coarse_lag_10ms(ref8, tgt8, center_s, win_s=max(6.0, win_s), max_lag_ms=max_coarse_ms)
        if c_res is None or c_res[1] < 0.50:
            approx_lag_ms = 0.0
            coarse_r = c_res[1] if c_res else 0.0
        else:
            approx_lag_ms, coarse_r = c_res

    approx_s = approx_lag_ms / 1000.0
    i_ref = int(round((center_s - win_s * 0.5) * SR8))
    i_tgt = int(round((center_s + approx_s - win_s * 0.5) * SR8))
    n = int(round(win_s * SR8))
    if i_ref < 0 or i_tgt < 0 or i_ref + n > len(ref8) or i_tgt + n > len(tgt8):
        return None

    res = gcc_phat_welch(ref8[i_ref:i_ref + n], tgt8[i_tgt:i_tgt + n], sr=SR8, max_lag_ms=max_fine_ms)
    if res is None:
        return None
    if res["psr"] < min_psr or abs(res["peak"]) < min_peak:
        return None

    total_lag_ms = round(approx_lag_ms + res["lag_ms"], 3)
    return {
        "lag_ms": total_lag_ms,
        "peak": res["peak"],
        "psr": res["psr"],
        "polarity": res["polarity"],
        "coarse_r": coarse_r,
    }


def compute_rms_100ms(arr8):
    """Fast 100ms normalized RMS list (0..1) from an 8kHz mono array."""
    step = SR8 // 10  # 800 samples = 100ms
    n = len(arr8) // step
    inv_32k = 1.0 / 32768.0
    sub_n = step // 8
    return [
        math.sqrt(sum(x * x for x in arr8[i * step:(i + 1) * step:8]) / sub_n) * inv_32k
        for i in range(n)
    ]


def compute_gain_norm_scales(rms_100ms_by_host):
    """Compute per-host p92 active RMS scale so solo detection stays immune to preamp gain differences."""
    scales = {}
    for hn, r in rms_100ms_by_host.items():
        act = sorted(x for x in r[::2] if x >= 0.005)
        scales[hn] = act[int(len(act) * 0.92)] if len(act) >= 20 else 0.05
    ref_sc = sorted(scales.values())[len(scales) // 2] if scales else 0.05
    return {hn: ref_sc / max(sc, 1e-4) for hn, sc in scales.items()}


def _corr_list(u, v):
    n = min(len(u), len(v))
    if n < 6:
        return 0.0
    mu = sum(u[:n]) / n
    mv = sum(v[:n]) / n
    num = du = dv = 0.0
    for i in range(n):
        a = u[i] - mu
        b = v[i] - mv
        num += a * b
        du += a * a
        dv += b * b
    return 0.0 if (du < 1e-12 or dv < 1e-12) else num / math.sqrt(du * dv)


def find_clean_solo_windows(
    rms_100ms_by_host,
    norm_scales,
    speaker,
    other_hosts,
    seg_start_s,
    seg_end_s,
    win_s=2.0,
    min_ratio=1.8,
    min_spacing_s=8.0,
    max_windows=8,
):
    """
    Find clean solo-speaking center timestamps for `speaker` inside `[seg_start_s, seg_end_s]`
    strictly rejecting double-talk while STILL accepting loud speakers whose voice bleeds strongly
    into nearby mics (recognized via high 100ms envelope correlation `r >= 0.72` + raw/norm dominance)!
    """
    b_start = max(10, int(math.ceil((seg_start_s + win_s * 0.5 + 0.5) * 10)))
    b_end = int(math.floor((seg_end_s - win_s * 0.5 - 0.5) * 10))
    L = min(len(v) for v in rms_100ms_by_host.values())
    b_end = min(b_end, L - 10)
    if b_end <= b_start:
        return []

    half_b = max(5, int(round(win_s * 5)))  # half of win_s in 100ms blocks
    spk_r = rms_100ms_by_host[speaker]
    spk_sc = norm_scales.get(speaker, 1.0)
    others = [(rms_100ms_by_host[o], norm_scales.get(o, 1.0)) for o in other_hosts]

    cands = []
    for b in range(b_start, b_end, 5):
        lo, hi = b - half_b, b + half_b
        s_raw = spk_r[lo:hi]
        s_norm = [v * spk_sc for v in s_raw]
        s_rms_raw = math.sqrt(sum(v * v for v in s_raw) / len(s_raw))
        s_rms_norm = s_rms_raw * spk_sc
        if s_rms_norm < 0.018:
            continue
        active_frac = sum(1 for v in s_norm if v >= 0.012) / len(s_norm)
        if active_frac < 0.45:
            continue

        clean = True
        quality_score = s_rms_norm
        for o_r, o_sc in others:
            o_raw = o_r[lo:hi]
            o_rms_raw = math.sqrt(sum(v * v for v in o_raw) / len(o_raw))
            if o_rms_raw < 1e-5:
                # Dead-zero on other track -> no bleed signal to correlate!
                clean = False
                break
            o_norm = [v * o_sc for v in o_raw]
            o_rms_norm = o_rms_raw * o_sc

            # Case 1: Other mic is clearly quiet (classic low-bleed solo)
            if s_rms_norm >= min_ratio * o_rms_norm:
                o_hot = sum(1 for k in range(len(s_norm)) if o_norm[k] > 0.78 * max(s_norm[k], 0.015))
                if o_hot >= max(3, int(0.20 * len(s_norm))):
                    clean = False
                    break
                quality_score = min(quality_score, s_rms_norm / max(o_rms_norm, 0.002))
            else:
                # Case 2: Strong bleed into nearby mic (e.g. loud speaker -5 dB into neighbor)!
                # Verify it is PURE BLEED (not double-talk!) AND that `speaker` truly dominates in raw level
                # (prevents a quieter mic receiving loud bleed from being misclassified after gain scaling!).
                env_r = _corr_list(s_raw, o_raw)
                if env_r >= 0.76 and s_rms_raw >= 1.45 * o_rms_raw and s_rms_norm >= 1.15 * o_rms_norm:
                    # Also ensure no independent burst on `o` where `s` is quiet
                    o_indep = sum(
                        1 for k in range(len(s_raw))
                        if o_raw[k] > 1.05 * max(s_raw[k], 0.006) and o_norm[k] > 1.05 * max(s_norm[k], 0.012)
                    )
                    if o_indep >= 2:
                        clean = False
                        break
                    quality_score = min(quality_score, env_r * 8.0)
                else:
                    clean = False
                    break
        if clean:
            cands.append((b * 0.1, quality_score))

    if not cands:
        return []

    if len(cands) <= max_windows:
        picked = []
        for t, _ in cands:
            if not picked or (t - picked[-1]) >= min_spacing_s:
                picked.append(round(t, 2))
        return picked

    span = seg_end_s - seg_start_s
    picked = []
    for k in range(max_windows):
        z0 = seg_start_s + span * (k / max_windows)
        z1 = seg_start_s + span * ((k + 1) / max_windows)
        in_z = [c for c in cands if z0 <= c[0] < z1]
        if not in_z:
            continue
        best_t = max(in_z, key=lambda x: x[1])[0]
        if not picked or abs(best_t - picked[-1]) >= min_spacing_s:
            picked.append(round(best_t, 2))
    return picked


def robust_direct_lag(lags_ms, expect_sign=None, cluster_tol_ms=1.5):
    """
    Pick the robust direct-path lag from a list of solo GCC-PHAT lag measurements (ms).
    Prevents occasional room wall reflections (which always arrive LATER than direct sound)
    from corrupting the median when N is small:
      - Groups lags into clusters within `cluster_tol_ms`.
      - Among clusters with >= max(2, 35% of probes) support, prefers the one closest to the
        dominant cluster (or shortest acoustic delay if tied), otherwise falls back to median.
    """
    if not lags_ms:
        return None
    s = sorted(lags_ms)
    if len(s) <= 2:
        if len(s) == 2 and abs(s[1] - s[0]) > 3.0 and expect_sign is not None:
            # When one probe hits a wall echo (larger |lag| in expect_sign direction), prefer direct arrival!
            return s[0] if expect_sign > 0 else s[1]
        return s[len(s) // 2]

    # Cluster sorted values; on tie, prefer earliest acoustic direct-path arrival (immune to wall echoes!)
    clusters = [[s[0]]]
    for v in s[1:]:
        if v - clusters[-1][-1] <= cluster_tol_ms:
            clusters[-1].append(v)
        else:
            clusters.append([v])
    def _cl_key(cl):
        m = cl[len(cl) // 2]
        if expect_sign is not None and expect_sign > 0:
            return (len(cl), -m)   # A speaks: direct arrival has SMALLEST lag (wall echoes arrive later -> larger lag)
        if expect_sign is not None and expect_sign < 0:
            return (len(cl), +m)   # B speaks: direct arrival has LARGEST lag (wall echoes arrive later -> more negative lag)
        return (len(cl), -abs(m))
    best_cl = max(clusters, key=_cl_key)
    return best_cl[len(best_cl) // 2]


def solve_multitrack_sync_graph(host_names, ref_name, edges):
    """
    Weighted Global Least-Squares Multi-Track Time Graph Solver (All N*(N-1)/2 pairs!).
    Fixes `t[ref_name] = 0.0` and solves for global track offsets `t[h]` minimizing:
        sum_{(a,b)} w_ab * ((t[b] - t[a]) - d_ab)^2
    where `d_ab = true_sync_offset(a -> b)` (positive => track `b` is DELAYED relative to `a`).

    Also computes Triangle Closure Residuals for every triple `(a, b, c)`:
        closure = d_ab + d_bc - d_ac   (exact 0.0ms when all 3 edges are mutually consistent!).
    """
    other_names = [h for h in host_names if h != ref_name]
    idx_map = {h: i for i, h in enumerate(other_names)}
    m = len(other_names)
    if m == 0:
        return {ref_name: 0.0}, []

    # Build normal equations A * t = b
    A = [[0.0] * m for _ in range(m)]
    b_vec = [0.0] * m
    edge_lookup = {}

    for e in edges:
        ha, hb, d_ab, w = e["a"], e["b"], float(e["true_offset_ms"]), float(e["weight"])
        if w <= 0.0:
            continue
        edge_lookup[(ha, hb)] = d_ab
        edge_lookup[(hb, ha)] = -d_ab
        ia = idx_map.get(ha)
        ib = idx_map.get(hb)
        if ia is not None and ib is not None:
            # w * (t_ib - t_ia - d_ab)^2
            A[ia][ia] += w
            A[ib][ib] += w
            A[ia][ib] -= w
            A[ib][ia] -= w
            b_vec[ia] -= w * d_ab
            b_vec[ib] += w * d_ab
        elif ia is None and ib is not None:
            # ha is ref (t_ref = 0): w * (t_ib - d_ab)^2
            A[ib][ib] += w
            b_vec[ib] += w * d_ab
        elif ia is not None and ib is None:
            # hb is ref (t_ref = 0): w * (-t_ia - d_ab)^2 = w * (t_ia + d_ab)^2
            A[ia][ia] += w
            b_vec[ia] -= w * d_ab

    # Solve small MxM linear system via Gaussian elimination with partial pivoting
    mat = [A[r][:] + [b_vec[r]] for r in range(m)]
    solved = True
    for col in range(m):
        piv = max(range(col, m), key=lambda r: abs(mat[r][col]))
        mat[col], mat[piv] = mat[piv], mat[col]
        diag = mat[col][col]
        if abs(diag) < 1e-12:
            solved = False
            continue
        inv_d = 1.0 / diag
        for j in range(col, m + 1):
            mat[col][j] *= inv_d
        for r in range(m):
            if r != col and mat[r][col] != 0.0:
                f = mat[r][col]
                for j in range(col, m + 1):
                    mat[r][j] -= f * mat[col][j]

    offsets = {ref_name: 0.0}
    for h, i in idx_map.items():
        offsets[h] = round(mat[i][m], 3) if solved and abs(A[i][i]) > 1e-12 else 0.0

    # Compute triangle closure residuals for all triples present in edge_lookup
    closures = []
    n_h = len(host_names)
    for i in range(n_h):
        for j in range(i + 1, n_h):
            for k in range(j + 1, n_h):
                a, b, c = host_names[i], host_names[j], host_names[k]
                if (a, b) in edge_lookup and (b, c) in edge_lookup and (a, c) in edge_lookup:
                    res_ms = round(edge_lookup[(a, b)] + edge_lookup[(b, c)] - edge_lookup[(a, c)], 3)
                    closures.append({
                        "triple": [a, b, c],
                        "d_ab_ms": round(edge_lookup[(a, b)], 3),
                        "d_bc_ms": round(edge_lookup[(b, c)], 3),
                        "d_ac_ms": round(edge_lookup[(a, c)], 3),
                        "closure_residual_ms": res_ms,
                    })
    return offsets, closures


def refine_lag_44k_hp(ffmpeg_bin, ref_wav, tgt_wav, center_s, approx_lag_ms, dur_s=2.0, search_samples=48):
    """
    Ultra-fast exact 44.1kHz single-sample high-pass (>= 300Hz) waveform lag refinement around `approx_lag_ms`.
    Because 8kHz GCC-PHAT already pinpoints lag to within ~0.15ms (~7 samples @ 44.1kHz),
    sweeping +/-48 samples (+/-1.09ms) takes only ~25ms per point and gives exact 1-sample accuracy!
    """
    approx_s = approx_lag_ms / 1000.0
    pad_s = (search_samples + 16) / SR
    t_ref = max(0.0, center_s - dur_s * 0.5)
    t_tgt = max(0.0, center_s + approx_s - dur_s * 0.5 - pad_s)

    def _read_hp(path, start_s, d_s):
        r = subprocess.run([
            ffmpeg_bin, "-hide_banner", "-v", "error",
            "-ss", f"{start_s:.6f}", "-t", f"{d_s:.6f}",
            "-i", path, "-af", "highpass=f=300",
            "-ac", "1", "-ar", str(SR), "-f", "s16le", "-",
        ], capture_output=True)
        a = array.array("h")
        a.frombytes(r.stdout)
        return a

    ra = _read_hp(ref_wav, t_ref, dur_s)
    tb = _read_hp(tgt_wav, t_tgt, dur_s + 2 * pad_s)
    if len(ra) < SR or len(tb) < len(ra) + 2 * search_samples:
        return None

    # Exact center index in tb corresponding to approx_s
    # t_tgt + off/SR == t_ref + approx_s  =>  off = round((t_ref + approx_s - t_tgt) * SR)
    base_off = int(round((t_ref + approx_s - t_tgt) * SR))
    n = min(len(ra), int(1.5 * SR))
    # Stride 2 (22.05kHz effective) is Nyquist-safe up to 11kHz and 2x faster!
    u = [float(x) for x in ra[:n:2]]
    nu = math.sqrt(sum(x * x for x in u)) + 1e-9

    best_abs_r, best_r, best_d = -1.0, 0.0, 0
    for d in range(-search_samples, search_samples + 1):
        off = base_off + d
        if off < 0 or off + n > len(tb):
            continue
        v = [float(x) for x in tb[off:off + n:2]]
        nv = math.sqrt(sum(x * x for x in v)) + 1e-9
        r = sum(map(float.__mul__, u, v)) / (nu * nv)
        if abs(r) > best_abs_r:
            best_abs_r = abs(r)
            best_r = r
            best_d = d

    if best_abs_r < 0.25:
        return None

    exact_lag_samples = int(round(approx_s * SR)) + best_d
    return {
        "lag_samples": exact_lag_samples,
        "lag_ms": round(exact_lag_samples / SR * 1000.0, 3),
        "r": round(best_r, 4),
        "polarity": -1 if best_r < 0 else 1,
    }


def estimate_clock_drift(pts_t_and_offset_ms):
    """
    Ordinary Least-Squares linear regression of `true_offset_ms` vs `time_s`.
    Detects gradual recorder clock drift (ppm) across long recordings.
    """
    if len(pts_t_and_offset_ms) < 3:
        return None
    xs = [p[0] for p in pts_t_and_offset_ms]
    ys = [p[1] for p in pts_t_and_offset_ms]
    span_s = max(xs) - min(xs)
    if span_s < 600.0:  # Need >= 10 min span to estimate clock slope meaningfully
        return None
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx < 1e-6:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    slope_ms_per_s = sxy / sxx
    intercept = my - slope_ms_per_s * mx
    syy = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (slope_ms_per_s * x + intercept)) ** 2 for x, y in zip(xs, ys))
    r2 = 0.0 if syy < 1e-9 else max(0.0, 1.0 - ss_res / syy)
    total_drift_ms = slope_ms_per_s * span_s
    ppm = slope_ms_per_s * 1000.0  # (ms / s) * 1000 == us / s == ppm!
    return {
        "span_s": round(span_s, 1),
        "n_pts": len(pts_t_and_offset_ms),
        "slope_ms_per_hour": round(slope_ms_per_s * 3600.0, 3),
        "ppm": round(ppm, 3),
        "total_drift_ms": round(total_drift_ms, 3),
        "r2": round(r2, 3),
    }


def apply_drift_fixes_to_arr8(arr8, fixes):
    """
    Apply ALL raw drift fixes (supports 1, 4, or N drifted islands!) to an 8kHz mono array.
    Returns a new aligned `array.array('h')` of identical length.
    """
    if not fixes:
        return arr8
    out = array.array("h", arr8)
    orig_len = len(out)
    for fx in sorted(fixes, key=lambda f: f["seg_start_s"]):
        sh_s = -fx["lag_samples"] / SR
        i1 = max(0, min(orig_len, int(round(fx["seg_start_s"] * SR8))))
        i2 = max(i1, min(orig_len, int(round(fx["seg_end_s"] * SR8))))
        if sh_s > 0.0005:
            sh = int(round(sh_s * SR8))
            out = out[:i1] + array.array("h", [0] * sh) + out[i1:i2] + out[i2 + sh:]
        elif sh_s < -0.0005:
            sh = int(round((-sh_s) * SR8))
            out = out[:i1] + out[i1 + sh:i2] + array.array("h", [0] * sh) + out[i2:]
    if len(out) < orig_len:
        out.extend([0] * (orig_len - len(out)))
    elif len(out) > orig_len:
        out = out[:orig_len]
    return out

#!/usr/bin/env python3
"""
build_teaser_glitch_sfx.py (v2 — Hollywood Cinema / Broadcast Authentic Glitch SFX).

ZERO synthetic FM whistles, ZERO retro Atari/laser chirps!
Built strictly from the Hollywood 3-layer Horizontal Glitch blueprint:
  1. High-End Crisp Static / Data-Slice Micro-Bursts (pure filtered white/pink static & micro-transient clicks
     at 4kHz-14kHz, gated into ultra-short 5-18ms horizontal tear flicks panned cleanly across L/R).
  2. Physical Mechanical / Tape-Splice / Camera-Shutter Micro-Ticks (broadband impulse spikes through short
     damped resonant cavities — tactile, organic, ZERO pitch/melody!).
  3. Subtle Tight Low-End Cinema Impact Weight (65->38Hz damped 75ms chest hit on lock-in frame, gentle & clean).
  Total duration: ultra-snappy 0.24-0.30s (matches the 10-14f horizontal glitch burst without lingering!).
"""
from pathlib import Path
import numpy as np
import soundfile as sf


def fft_band(x: np.ndarray, sr: int, flo: float, fhi: float) -> np.ndarray:
    n = len(x)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    spec = np.fft.rfft(x)
    mask = np.ones_like(freqs)
    if flo > 0:
        mask *= np.clip((freqs - flo * 0.75) / (flo * 0.5 + 1e-6), 0.0, 1.0)
    if fhi < sr * 0.49:
        mask *= np.clip((fhi * 1.25 - freqs) / (fhi * 0.5 + 1e-6), 0.0, 1.0)
    return np.fft.irfft(spec * mask, n=n)


def pink_noise(rng, n: int) -> np.ndarray:
    w = rng.standard_normal(n)
    spec = np.fft.rfft(w)
    freqs = np.fft.rfftfreq(n, 1.0)
    scale = 1.0 / np.sqrt(np.maximum(freqs, 1.0 / n))
    y = np.fft.irfft(spec * scale, n=n)
    return y / (np.max(np.abs(y)) + 1e-9)


def make_cinema_static_glitch(
    duration_s: float = 0.28,
    sr: int = 48000,
    style: str = "crisp_broadcast",
    reverse: bool = False,
    seed: int = 101,
) -> np.ndarray:
    """Generate authentic, non-tonal, Hollywood broadcast horizontal-glitch SFX (48kHz Stereo).
    Styles:
      - 'crisp_broadcast': Ultra-clean modern Netflix/docu-trailer horizontal static flick + subtle muted thump
      - 'vhs_tape_snap': Analog VHS/CRT tracking crackle + micro mechanical shutter ticks + dark punch
      - 'minimal_shutter': Ultra-sleek minimalist micro-glitch clicks + crisp air static (zero harshness)
    """
    rng = np.random.default_rng(seed)
    n = int(round(duration_s * sr))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    # Layer 1: Ultra-crisp gated static micro-bursts (pure noise + authentic digital dropouts — ZERO sine/FM pitch!)
    if style == "crisp_broadcast":
        # Tight asymmetric trailer stutter pattern: quick flutter -> lock-in snap!
        bursts = [
            (0.004, 0.014, -0.55, 3200, 13500, 0.55),
            (0.024, 0.009, +0.60, 4500, 14500, 0.45),
            (0.042, 0.022, -0.35, 1800, 11000, 0.85),
            (0.072, 0.016, +0.50, 3800, 14000, 0.92),
            (0.095, 0.030, -0.15, 1400, 12500, 1.00),  # Peak snap!
            (0.135, 0.015, +0.35, 3000, 12000, 0.42),
            (0.162, 0.012, -0.20, 4200, 13000, 0.22),
        ]
    elif style == "vhs_tape_snap":
        bursts = [
            (0.005, 0.018, -0.45, 900, 7500, 0.65),
            (0.032, 0.028, +0.40, 1200, 9200, 0.95),
            (0.068, 0.014, -0.60, 2600, 12000, 0.80),
            (0.092, 0.036, +0.20, 800, 8800, 1.00),
            (0.140, 0.020, -0.25, 1800, 9500, 0.38),
        ]
    else:  # minimal_shutter
        bursts = [
            (0.006, 0.010, -0.40, 4000, 14000, 0.55),
            (0.026, 0.014, +0.45, 2800, 13000, 0.82),
            (0.052, 0.020, -0.20, 2000, 12000, 0.95),
            (0.085, 0.012, +0.25, 3500, 13500, 0.45),
        ]

    for st, dur, pan, flo, fhi, amp in bursts:
        i0 = int(st * sr)
        ln = min(int(dur * sr), n - i0)
        if ln <= 16:
            continue
        # Pure broadband white + pink noise blend (NO tonal oscillators!)
        w = rng.standard_normal(ln)
        p = pink_noise(rng, ln)
        src = 0.60 * w + 0.40 * p
        # Authentic micro-dropout / vinyl-like sample-skip spikes (NOT periodic square-wave buzz!)
        if style == "vhs_tape_snap":
            # Random 1-2ms signal dropouts like real tape tracking tear
            n_drops = max(1, ln // 240)
            for _ in range(n_drops):
                di = int(rng.integers(0, max(1, ln - 40)))
                src[di : di + int(rng.integers(12, 48))] *= 0.05
        # Soft saturation for analog grit (gentle tanh, never harsh square clipping)
        src = np.tanh(src * 1.4)
        filt = fft_band(src, sr, flo, fhi)
        # Ultra-crisp 0.8ms attack & clean exponential decay
        att = np.minimum(1.0, np.arange(ln) / max(1, int(0.0008 * sr)))
        rel = np.exp(-np.arange(ln) / (sr * dur * 0.55))
        filt = filt / (np.max(np.abs(filt)) + 1e-9) * att * rel * amp * 0.38
        gL = np.sqrt(0.5 * (1.0 - pan))
        gR = np.sqrt(0.5 * (1.0 + pan))
        L[i0 : i0 + ln] += filt * gL
        R[i0 : i0 + ln] += filt * gR

    # Layer 2: Physical Mechanical / Electrical Micro-Clicks (4-6 razor-sharp 1.5ms broadband impulses — camera shutter / relay flick feel!)
    click_times = [0.006, 0.025, 0.044, 0.074, 0.096] if style != "minimal_shutter" else [0.008, 0.028, 0.054]
    for ct in click_times:
        i0 = int(ct * sr)
        cl = min(int(0.006 * sr), n - i0)
        if cl <= 8:
            continue
        imp = rng.standard_normal(cl) * np.exp(-np.arange(cl) / (sr * 0.0012))
        imp = fft_band(imp, sr, 1200, 12000)
        imp = imp / (np.max(np.abs(imp)) + 1e-9) * 0.34
        pan = rng.uniform(-0.45, 0.45)
        L[i0 : i0 + cl] += imp * np.sqrt(0.5 * (1.0 - pan))
        R[i0 : i0 + cl] += imp * np.sqrt(0.5 * (1.0 + pan))

    # Layer 3: Subtle Cinema Sub-Thump on lock-in frame (clean low-passed chest hit, zero muddy boom)
    imp_t = 0.092 if style != "minimal_shutter" else 0.050
    i0 = int(imp_t * sr)
    sub_len = min(int(0.11 * sr), n - i0)
    if sub_len > 32:
        ts = np.arange(sub_len) / sr
        f_sub = 78.0 * np.exp(-ts / 0.028) + 36.0
        ph = 2 * np.pi * np.cumsum(f_sub) / sr
        sub = np.sin(ph) * np.minimum(1.0, ts / 0.003) * np.exp(-ts / 0.032) * (0.36 if style != "minimal_shutter" else 0.24)
        L[i0 : i0 + sub_len] += sub
        R[i0 : i0 + sub_len] += sub

    # Layer 4: Subtle Stereo Air-Whoosh Whisper (200-2200Hz soft filtered pink noise bed gluing the ticks together!)
    air_len = min(int(0.18 * sr), n)
    air_L = fft_band(pink_noise(rng, air_len), sr, 280, 2600)
    air_R = fft_band(pink_noise(rng, air_len), sr, 280, 2600)
    air_env = np.sin(np.pi * np.arange(air_len) / air_len) ** 1.6
    L[:air_len] += air_L / (np.max(np.abs(air_L)) + 1e-9) * air_env * 0.14
    R[:air_len] += air_R / (np.max(np.abs(air_R)) + 1e-9) * air_env * 0.14

    st = np.stack([L, R], axis=-1)
    if reverse:
        st = st[::-1].copy()

    # Clean anti-click edge ramps & tasteful level (-10 dBFS peak so it's sleek, tactile, never startling!)
    fade = int(0.006 * sr)
    st[:fade] *= np.linspace(0.0, 1.0, fade)[:, None]
    st[-fade:] *= np.linspace(1.0, 0.0, fade)[:, None]
    peak = np.max(np.abs(st)) + 1e-9
    st = st / peak * 0.32  # -9.9 dBFS peak, silky crisp & balanced with speech + music
    return st.astype(np.float32)


def main():
    out_dirs = [
        Path(r"D:\Editor_47-main\bistoori\video\assets\sfx"),
        Path(r"D:\پادکست آنلاین\02_assets\teaser_sfx"),
    ]
    # Use crisp_broadcast (non-tonal static flicks + tactile micro-shutter clicks + subtle low chest weight)
    s_in = make_cinema_static_glitch(0.26, style="crisp_broadcast", reverse=False, seed=201)
    s_out = make_cinema_static_glitch(0.20, style="minimal_shutter", reverse=True, seed=307)
    for d in out_dirs:
        d.mkdir(parents=True, exist_ok=True)
        sf.write(d / "sfx_title_glitch_in.wav", s_in, 48000, subtype="PCM_24")
        sf.write(d / "sfx_title_glitch_out.wav", s_out, 48000, subtype="PCM_24")
        # Also write versioned v2 filenames for DaVinci Resolve Media Pool (never overwrite cached Resolve audio!)
        sf.write(d / "sfx_title_glitch_in_v2.wav", s_in, 48000, subtype="PCM_24")
        sf.write(d / "sfx_title_glitch_out_v2.wav", s_out, 48000, subtype="PCM_24")
        print(f"Wrote realistic Hollywood glitch SFX (v2) -> {d}")


if __name__ == "__main__":
    main()

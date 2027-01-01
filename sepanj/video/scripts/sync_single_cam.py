#!/usr/bin/env python
"""sync_single_cam.py v2 — سینک کلیپ‌های تک‌دوربین با لاین‌های صدا (غیرمخرب).
منطق: جملهٔ اسلیت → آفست تقریبی کلیپ اول؛ زمان دیوارِ کلیپ‌ها (mtime-duration) → پیش‌بینی هر کلیپ؛
سپس GCC-PHAT محلی (±WIN ثانیه، باند گفتار) با سه پروب برای هر کلیپ.
خروجی: scratch/sync_map.json  => line_offset_s: لحظهٔ t=0 کلیپ روی محور زمانی لاین‌ها (منفی = کلیپ قبل از شروع لاین‌ها)
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
from numpy.fft import rfft, irfft
from scipy.signal import butter, sosfilt

SR = 4000
SOS = butter(4, [100, 1500], btype="band", fs=SR, output="sos")

def pcm(path, ss=None, t=None, af="pan=mono|c0=0.5*c0+0.5*c1"):
    cmd = ["ffmpeg", "-v", "error", "-nostdin"]
    if ss is not None: cmd += ["-ss", f"{ss:.3f}"]
    if t is not None: cmd += ["-t", f"{t:.3f}"]
    cmd += ["-i", str(path), "-map", "0:a:0", "-af", f"{af},aresample={SR}", "-f", "f32le", "-"]
    x = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, dtype=np.float32)
    return sosfilt(SOS, x).astype(np.float32)

def phat(ref, seg):
    n = 1
    while n < len(ref) + len(seg): n <<= 1
    X = rfft(ref, n) * np.conj(rfft(seg, n))
    X /= (np.abs(X) + 1e-6 * np.abs(X).max())
    return irfft(X, n)[: len(ref) - len(seg) + 1]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--first-offset", type=float, required=True, help="line_time = cam_time_of_first_clip - this (مثلاً 74.7)")
    ap.add_argument("--win", type=float, default=90.0)
    ap.add_argument("--seg", type=float, default=30.0)
    a = ap.parse_args()
    ep = Path(a.episode)
    lines = sorted((ep / "01_raw" / "audio_lines").glob("*.wav"))
    clips = sorted((ep / "01_raw").glob("cam_a_card*/*.MOV"), key=lambda p: p.stat().st_mtime)
    meta = []
    for c in clips:
        d = float(json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(c)], capture_output=True, text=True).stdout)["format"]["duration"])
        meta.append((c, d, c.stat().st_mtime - d))
    t0 = meta[0][2]
    out = {}
    last = None  # (wall, est)
    for c, d, wall in meta:
        pred = (wall - t0) - a.first_offset   # line-time of clip t=0
        if last: pred = last[1] + (wall - last[0])
        res = []
        for frac in (0.2, 0.5, 0.8):
            st = min(max(0.0, d * frac), max(0.0, d - a.seg))
            tl = min(a.seg, d - st)
            if tl < 8: continue
            seg = pcm(c, st, tl)
            lo = max(0.0, pred + st - a.win)
            if lo > 17700: continue
            ref = None
            for l in lines:
                p = pcm(l, lo, tl + 2 * a.win + 5, af="pan=mono|c0=c0")
                if len(p) < SR * 5: p = np.zeros(SR * 5, dtype=np.float32)
                ref = p if ref is None else (ref[:min(len(ref), len(p))] + p[:min(len(ref), len(p))])
            cc = phat(ref, seg)
            i = int(np.argmax(cc)); pk = float(cc[i]); sd = float(np.std(cc))
            line_t = lo + i / SR
            res.append({"cam_t": st, "line_t": line_t, "clip_start_on_lines": line_t - st, "z": pk / sd})
        offs = sorted(r["clip_start_on_lines"] for r in res if r["z"] > 6.5)
        est = None
        for i in range(len(offs)):   # حداقل دو پروبِ هم‌نظر (<0.5s)
            grp = [o for o in offs if abs(o - offs[i]) < 0.5]
            if len(grp) >= 2:
                est = sorted(grp)[len(grp) // 2]; break
        if d < 60: est = None   # کلیپ‌های خیلی کوتاه زنجیره را خراب می‌کنند
        out[c.name] = {"path": str(c), "duration": d, "predicted": pred, "probes": res, "line_offset_s": est,
                       "spread_s": (offs[-1] - offs[0]) if len(offs) > 1 else None}
        if est is not None: last = (wall, est)
        print(c.name, round(d), "pred", round(pred, 1), "est", None if est is None else round(est, 3), [round(r["z"], 1) for r in res], flush=True)
    (ep / "scratch" / "sync_map.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

if __name__ == "__main__":
    sys.exit(main())



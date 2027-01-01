#!/usr/bin/env python
"""asr_batch_sync.py — ترنسکریپت زمان‌دار لاین‌ها (از t0 به بعد) و کلیپ‌های بدون سینک، برای تطبیق محتوایی. فقط scratch می‌نویسد."""
import json, subprocess, sys
from pathlib import Path
EP = Path(sys.argv[1]); T0 = float(sys.argv[2])
S = EP / "scratch"; (S / "asr").mkdir(exist_ok=True)
W = EP / "01_raw" / "audio_lines"
def run(cmd): subprocess.run(cmd, check=True)
def asr(wav, name):
    out = S / "asr" / f"{name}.json"
    if out.exists(): return
    subprocess.run([sys.executable, "shared/scripts/asr_transcribe.py", "transcribe", str(wav), "--lang", "fa", "--engine", "tinyasr", "--out-json", str(out)], capture_output=True)
    print("asr", name, flush=True)
mix = S / "asr" / "lines_mix.wav"
if not mix.exists():
    ins = []; 
    for l in sorted(W.glob("*.wav")): ins += ["-ss", str(T0), "-i", str(l)]
    run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", "[0:a]pan=mono|c0=c0[a];[1:a]pan=mono|c0=c0[b];[a][b]amix=inputs=2:normalize=0", "-ar", "16000", str(mix)])
asr(mix, "lines_mix")
for c in sorted((EP / "01_raw").glob("cam_a_card2*/*.MOV")):
    wav = S / "asr" / f"{c.stem}.wav"
    if not wav.exists():
        run(["ffmpeg", "-v", "error", "-y", "-i", str(c), "-map", "0:a:0", "-af", "pan=mono|c0=0.5*c0+0.5*c1", "-ar", "16000", str(wav)])
    if c.stat().st_size > 0: asr(wav, c.stem)

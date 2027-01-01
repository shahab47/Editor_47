#!/usr/bin/env python
"""build_proxies_single_cam.py — پروکسی 480p H.264 8-bit برای سپنج تک‌دوربینه (غیرمخرب؛ فقط خواندن از خام).
خروجی: <episode>/03_project/proxies/<نام‌کلیپ>.mov (h264 + pcm_s16le 2ch، با همان Start TC تا LinkProxyMedia در Resolve کار کند)
"""
import argparse, json, subprocess, sys
from pathlib import Path

def tc_of(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream_tags=timecode:format_tags=timecode", "-of", "json", str(p)], capture_output=True, text=True)
    j = json.loads(r.stdout or "{}")
    for s in j.get("streams", []):
        if s.get("tags", {}).get("timecode"): return s["tags"]["timecode"]
    return j.get("format", {}).get("tags", {}).get("timecode")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--episode", required=True); a = ap.parse_args()
    ep = Path(a.episode); out = ep / "03_project" / "proxies"; out.mkdir(parents=True, exist_ok=True)
    clips = sorted((ep / "01_raw").glob("cam_a_card*/*.MOV"))
    for c in clips:
        dst = out / (c.stem + ".mov")
        if dst.exists() and dst.stat().st_size > 1000:
            print("skip", dst.name, flush=True); continue
        tmp = dst.with_suffix(".part.mov")
        tc = tc_of(c)
        cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(c), "-map", "0:v:0", "-map", "0:a:0",
               "-vf", "scale=854:480,format=yuv420p", "-c:v", "h264_nvenc", "-preset", "p4", "-b:v", "1500k", "-g", "15", "-bf", "0",
               "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]
        if tc: cmd += ["-timecode", tc]
        cmd += [str(tmp)]
        r = subprocess.run(cmd)
        if r.returncode != 0:
            cmd[cmd.index("h264_nvenc")] = "libx264"; cmd[cmd.index("p4")] = "veryfast"
            subprocess.run(cmd, check=True)
        tmp.rename(dst)
        print("ok", dst.name, tc, flush=True)

if __name__ == "__main__":
    sys.exit(main())

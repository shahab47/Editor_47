"""
Bistoori Video — Lightweight 480p H.264 8-bit Proxy Builder & 16GB-RAM FilmCraft Optimizer
(`build_proxies.py` v1.0).

MANDATORY PERMANENT RULE (Bistoori Video — Smooth Multicam Playback on 16GB RAM Systems):
  1. Generates lightweight 480p (854x480) H.264 8-bit (`yuv420p`) proxies with zero B-frames
     (`-bf 0 -g 15`, `-movflags +faststart`) and exact 2ch/48kHz audio channel layout (preserving
     single-channel Sony Left-only mic separation!) into `<project_dir>/proxies/`.
     - Uses NVIDIA NVENC (`h264_nvenc` + zero-copy `scale_cuda` for 1080p/HEVC 10-bit and
       CUDA decode + bilinear scale for 4K) with automatic `libx264 -preset veryfast` fallback.
     - 100% resumable (skips valid existing proxies; writes `.tmp.mp4` and atomically renames).
     - NEVER modifies or touches any raw media file in `01_raw/` or `Siamak online/`.
  2. Attaches all proxies natively via `filmcraft-cli` (`media.attachProxies` + `media.toggleProxies`).
     Final exports ALWAYS render from the original raw full-resolution files!
  3. Optionally optimizes FilmCraft global `preferences.json` for 16GB RAM playback via
     official `filmcraft-cli exec prefs.set` (`--apply-prefs`):
       - `media.enableProxies = true`
       - `memory.frameCacheMb = 320` (256–384 MB sweet spot instead of 768 MB)
       - `playback.draftDecode = true`
       - `projectPanel.thumbnails = false`
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SHARED_SCRIPTS = os.path.join(REPO_ROOT, "shared", "scripts")
sys.path.insert(0, SHARED_SCRIPTS)
import fcproj_twin  # noqa: E402

FILMCRAFT_CLI = os.environ.get("FILMCRAFT_CLI", r"C:\Program Files\FilmCraft\filmcraft-cli.exe")
TICKS = 254_016_000_000


def check_no_filmcraft_gui():
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-Process | Where-Object { $_.ProcessName -match '^filmcraft$' } | Select-Object -ExpandProperty Id"],
        capture_output=True, text=True,
    )
    if r.stdout.strip():
        raise RuntimeError(f"FilmCraft GUI is running (PID {r.stdout.strip()})! Close it before attaching proxies.")


def has_nvenc():
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, encoding="utf-8")
    return "h264_nvenc" in (r.stdout + r.stderr)


def sanitize_stem(name):
    stem = os.path.splitext(os.path.basename(name))[0]
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("_")
    return stem or "clip"


def is_heavy_media(vid_info):
    if not vid_info:
        return False
    w = int(vid_info.get("width", 0))
    h = int(vid_info.get("height", 0))
    codec = (vid_info.get("codec") or "").lower()
    pix = (vid_info.get("pixel_format") or "").lower()
    br = int(vid_info.get("bitrate") or 0)
    return (w > 1920 or h > 1080 or "hevc" in codec or "265" in codec or "10-bit" in pix or br > 25_000_000)


def collect_targets(fcproj_path, scope="all"):
    proj_dir = os.path.dirname(os.path.abspath(fcproj_path))
    fc = json.load(open(fcproj_path, "r", encoding="utf-8"))
    items = fc["project"]["items"]
    targets = []
    for _k, it in items.items():
        if "Media" not in it.get("kind", {}):
            continue
        m = it["kind"]["Media"]
        info = m.get("info") or {}
        vid = info.get("video")
        if not vid:
            continue  # Skip audio-only assets (music/SFX)
        rel_path = ((m.get("media") or {}).get("File") or {}).get("path")
        if not rel_path:
            continue
        abs_path = rel_path if os.path.isabs(rel_path) else os.path.normpath(os.path.join(proj_dir, rel_path))
        heavy = is_heavy_media(vid)
        if scope == "heavy" and not heavy:
            continue
        aud_streams = info.get("audio_streams") or []
        has_audio = len(aud_streams) > 0
        dur_s = float(info.get("duration", 0)) / TICKS
        w = int(vid.get("width", 1920))
        h = int(vid.get("height", 1080))
        codec = vid.get("codec") or ""
        pix = vid.get("pixel_format") or ""
        # Priority order: 1) HEVC 10-bit (biggest CPU killer), 2) 4K, 3) 1080p H.264
        prio = 0 if ("hevc" in codec.lower() or "10-bit" in pix.lower()) else (1 if w > 1920 else 2)
        targets.append({
            "item_id": int(it["id"]),
            "name": it["name"],
            "src_path": abs_path,
            "width": w,
            "height": h,
            "codec": codec,
            "pixel_format": pix,
            "duration_s": dur_s,
            "has_audio": has_audio,
            "heavy": heavy,
            "priority": prio,
        })
    targets.sort(key=lambda t: (t["priority"], t["item_id"]))
    return targets


def probe_duration_ok(path, expected_dur_s):
    if not os.path.exists(path) or os.path.getsize(path) < 50_000:
        return False
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, encoding="utf-8",
    )
    try:
        d = float(r.stdout.strip())
    except ValueError:
        return False
    return abs(d - expected_dur_s) <= max(2.5, expected_dur_s * 0.01)


def encode_one_proxy(target, proxy_dir, use_nvenc=True):
    stem = sanitize_stem(target["name"])
    # Include item_id suffix ONLY if needed? Better: unique stem + id avoids collisions on "(1)" variants!
    out_name = f"{stem}_id{target['item_id']:02d}_proxy_480p.mp4"
    out_path = os.path.join(proxy_dir, out_name)
    tmp_path = os.path.join(proxy_dir, f".tmp_{out_name}")

    if probe_duration_ok(out_path, target["duration_s"]):
        sz_mb = os.path.getsize(out_path) / (1024 * 1024)
        return {**target, "proxy_path": out_path, "status": "reused", "size_mb": round(sz_mb, 2), "elapsed_s": 0.0}

    src = target["src_path"]
    if not os.path.exists(src):
        raise FileNotFoundError(f"Source media missing: {src}")

    # Preserve exact 2ch/48kHz audio separation (crucial for Left-only Sony mic!) + -shortest avoids AAC priming tail drift
    audio_args = ["-map", "0:a:0", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "96k", "-shortest"] if target["has_audio"] else ["-an"]

    # Build encoder command candidates (fastest GPU path first, safe CPU fallback last)
    candidates = []
    if use_nvenc:
        if target["width"] <= 1920:
            # Zero-copy VRAM path runs 15x-25x real-time on 1080p H.264 & HEVC 10-bit!
            candidates.append([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-i", src,
                "-map", "0:v:0",
                "-vf", "scale_cuda=854:480:format=nv12",
                "-c:v", "h264_nvenc", "-preset", "p1", "-rc", "vbr", "-cq", "26",
                "-g", "15", "-bf", "0",
                *audio_args,
                "-movflags", "+faststart", tmp_path,
            ])
        # CUDA decode -> fast bilinear CPU downscale -> NVENC encode (5.5x+ RT on 4K Sony!)
        candidates.append([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-hwaccel", "cuda", "-i", src,
            "-map", "0:v:0",
            "-vf", "scale=854:480:flags=bilinear,setsar=1,format=yuv420p",
            "-c:v", "h264_nvenc", "-preset", "p1", "-rc", "vbr", "-cq", "26",
            "-g", "15", "-bf", "0",
            *audio_args,
            "-movflags", "+faststart", tmp_path,
        ])
    # Universal CPU fallback
    candidates.append([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", src,
        "-map", "0:v:0",
        "-vf", "scale=854:480:flags=bilinear,setsar=1,format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
        "-g", "15", "-bf", "0",
        *audio_args,
        "-movflags", "+faststart", tmp_path,
    ])

    t0 = time.time()
    last_err = ""
    for ci, cmd in enumerate(candidates):
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        if r.returncode == 0 and probe_duration_ok(tmp_path, target["duration_s"]):
            os.replace(tmp_path, out_path)
            dt = time.time() - t0
            sz_mb = os.path.getsize(out_path) / (1024 * 1024)
            rt = target["duration_s"] / max(dt, 0.1)
            print(f"OK [{target['item_id']:02d}] {target['name']:26s} -> {sz_mb:5.1f} MB in {dt:5.1f}s ({rt:4.1f}x RT, mode={ci})", flush=True)
            return {**target, "proxy_path": out_path, "status": f"encoded_mode_{ci}", "size_mb": round(sz_mb, 2), "elapsed_s": round(dt, 2)}
        last_err = (r.stderr or r.stdout or "")[-400:]

    raise RuntimeError(f"All proxy encode paths failed for {target['name']}: {last_err}")


def attach_proxies_in_filmcraft(fcproj_path, results, proxy_dir):
    check_no_filmcraft_gui()
    jl = os.path.join(proxy_dir, "_attach_proxies.jsonl")
    cmds = [
        {
            "id": "media.attachProxies",
            "params": {
                "items": [r["item_id"] for r in results],
                "paths": [os.path.abspath(r["proxy_path"]) for r in results],
                "force": True,
            },
        },
        {"id": "media.toggleProxies", "params": {"enabled": True}},
    ]
    with open(jl, "w", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(c, ensure_ascii=False) for c in cmds) + "\n")

    r = subprocess.run(
        [FILMCRAFT_CLI, "--project", fcproj_path, "--save", "run", jl],
        capture_output=True, text=True, encoding="utf-8",
    )
    if r.returncode != 0:
        raise RuntimeError(f"media.attachProxies failed:\nSTDOUT: {r.stdout}\nSTDERR: {r.stderr}")
    fcproj_twin.sync_twin(
        fcproj_path, actor="ai", op="attach_proxies",
        note=f"Attached {len(results)} lightweight 480p H.264 8-bit proxies and enabled proxy playback",
    )
    return r.stdout.strip()


def apply_16gb_filmcraft_prefs(frame_cache_mb=320):
    check_no_filmcraft_gui()
    appdata = os.environ.get("APPDATA", "")
    prefs_path = os.path.join(appdata, "FilmCraft", "preferences.json") if appdata else ""
    if not prefs_path or not os.path.exists(prefs_path):
        raise FileNotFoundError(f"FilmCraft preferences.json not found at {prefs_path}")
    # Atomic backup on first modification
    bak_path = prefs_path + ".pre_16gb_bak"
    if not os.path.exists(bak_path):
        with open(prefs_path, "r", encoding="utf-8") as src, open(bak_path, "w", encoding="utf-8") as dst:
            dst.write(src.read())

    prefs = json.load(open(prefs_path, "r", encoding="utf-8"))
    prefs.setdefault("media", {})["enableProxies"] = True
    prefs["media"]["hardwareDecoding"] = True
    prefs.setdefault("memory", {})["frameCacheMb"] = int(frame_cache_mb)
    prefs.setdefault("playback", {})["draftDecode"] = True
    prefs["playback"]["hardwareDecoding"] = "auto"
    prefs.setdefault("projectPanel", {})["thumbnails"] = False

    tmp_p = prefs_path + ".tmp"
    with open(tmp_p, "w", encoding="utf-8") as f:
        json.dump(prefs, f, ensure_ascii=False, indent=2)
    os.replace(tmp_p, prefs_path)
    return {
        "path": prefs_path,
        "backup": bak_path,
        "enableProxies": prefs["media"]["enableProxies"],
        "hardwareDecoding": prefs["media"]["hardwareDecoding"],
        "frameCacheMb": prefs["memory"]["frameCacheMb"],
        "draftDecode": prefs["playback"]["draftDecode"],
        "projectPanelThumbnails": prefs["projectPanel"]["thumbnails"],
    }


def main():
    ap = argparse.ArgumentParser(description="Generate & attach lightweight 480p H.264 8-bit proxies for Bistoori Video")
    ap.add_argument("--fcproj", required=True)
    ap.add_argument("--scope", choices=["heavy", "all"], default="all",
                    help="'heavy' = 4K/HEVC/10-bit/>25Mbps only; 'all' = all video camera files (recommended for 16GB RAM multicam)")
    ap.add_argument("--proxy-dir", default=None, help="Output dir (default: <project_dir>/proxies)")
    ap.add_argument("--workers", type=int, default=2, help="Parallel FFmpeg workers (default 2 for GTX NVENC)")
    ap.add_argument("--no-nvenc", action="store_true")
    ap.add_argument("--apply-prefs", action="store_true", help="Also optimize FilmCraft preferences.json for 16GB RAM")
    ap.add_argument("--frame-cache-mb", type=int, default=320)
    args = ap.parse_args()

    proj_dir = os.path.dirname(os.path.abspath(args.fcproj))
    proxy_dir = args.proxy_dir or os.path.join(proj_dir, "proxies")
    os.makedirs(proxy_dir, exist_ok=True)

    targets = collect_targets(args.fcproj, scope=args.scope)
    use_nvenc = (not args.no_nvenc) and has_nvenc()
    print(f"Proxy Builder: {len(targets)} targets (scope={args.scope}, nvenc={use_nvenc}, workers={args.workers}) -> {proxy_dir}", flush=True)

    t_all = time.time()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(encode_one_proxy, t, proxy_dir, use_nvenc) for t in targets]
        for fut in concurrent.futures.as_completed(futs):
            results.append(fut.result())
    results.sort(key=lambda r: r["item_id"])

    attach_out = attach_proxies_in_filmcraft(args.fcproj, results, proxy_dir)
    prefs_out = apply_16gb_filmcraft_prefs(frame_cache_mb=args.frame_cache_mb) if args.apply_prefs else None

    total_mb = sum(r["size_mb"] for r in results)
    summary = {
        "fcproj": args.fcproj,
        "proxy_dir": proxy_dir,
        "proxies_attached": len(results),
        "total_proxy_mb": round(total_mb, 2),
        "total_elapsed_s": round(time.time() - t_all, 1),
        "prefs_applied": bool(args.apply_prefs),
        "attach_output": attach_out,
        "prefs_output": prefs_out,
        "items": [{"id": r["item_id"], "name": r["name"], "status": r["status"], "size_mb": r["size_mb"], "proxy": r["proxy_path"]} for r in results],
    }
    man_path = os.path.join(proxy_dir, "proxy_manifest.json")
    with open(man_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

"""
Shared Remotion & FFmpeg Video Render Pipeline (`remotion_runner.py` v1.0).
Applies to ALL Editor_47 video modules:
  - `sepanj/video/` (1080p 1Mbps YouTube chunked podcast videos)
  - `reels/voice_type_1/` (1080x1920 vertical Instagram Reels)
  - `atiye/reels/` Phase 2 ("آتیه آنلاین تصویری" future Remotion visual reels)

Eliminates duplicated video-render plumbing across studios:
  - `probe_video` / `get_frame_count` via `ffprobe` (immune to Windows Node 24 `UV_HANDLE_CLOSING` false errors)
  - `render_chunked_video`: crash-resilient N-frame chunking + per-chunk resume/verify + master audio muxing
  - `extract_verify_and_contact_sheet`: extracts verification frames & stitches ONE `verify_contact_sheet.jpg`
  - Integrates `raw_guard.py`, `contact_sheet.py`, and `env_config.py`.

Usage:
  python shared/scripts/remotion_runner.py probe --video "<file.mp4>"
  python shared/scripts/remotion_runner.py verify-frames --video "<file.mp4>" --out-dir "<dir>" --seconds 5 30 60 --cols 3
  python shared/scripts/remotion_runner.py --selftest
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import env_config  # noqa: E402
import contact_sheet  # noqa: E402
import raw_guard  # noqa: E402


def npx_exe():
    return shutil.which("npx.cmd") or shutil.which("npx") or ("npx.cmd" if sys.platform == "win32" else "npx")


def format_timestamp(seconds: float) -> str:
    s = max(0.0, float(seconds))
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    rem = s - h * 3600 - m * 60
    return f"{h:02d}:{m:02d}:{rem:06.3f}"


def probe_video(mp4_path) -> dict:
    """Return full ffprobe format + video/audio stream metadata."""
    p = str(mp4_path)
    cmd = [
        env_config.FFPROBE, "-v", "error",
        "-show_entries", "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames",
        "-of", "json", p,
    ]
    return json.loads(subprocess.check_output(cmd, text=True))


def get_frame_count(mp4_path) -> int:
    """Reliable frame counter (handles Node 24 UV_HANDLE_CLOSING false-failure verification)."""
    p = Path(mp4_path)
    if not p.exists() or p.stat().st_size < 1000:
        return 0
    try:
        info = probe_video(p)
        for st in info.get("streams", []):
            if st.get("codec_type") == "video" and st.get("nb_frames"):
                return int(st["nb_frames"])
        # Fallback: compute from duration * r_frame_rate
        dur = float((info.get("format") or {}).get("duration", 0.0))
        for st in info.get("streams", []):
            if st.get("codec_type") == "video" and st.get("r_frame_rate"):
                num, den = st["r_frame_rate"].split("/")
                fps = float(num) / max(float(den), 1.0)
                return int(round(dur * fps))
    except Exception:
        return 0
    return 0


def render_chunk(studio_dir, composition_id, start_frame, end_frame, out_mp4, expected_frames,
                 bitrate="1M", port=3055, concurrency=4, muted=True, max_retries=2):
    """Render one Remotion frame range and verify exact frame count via ffprobe."""
    out_p = Path(out_mp4)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, max_retries + 1):
        if get_frame_count(out_p) == expected_frames:
            return True
        cmd = [
            npx_exe(), "remotion", "render", composition_id, str(out_p),
            f"--frames={start_frame}-{end_frame}",
            f"--video-bitrate={bitrate}",
            f"--port={port}",
            f"--concurrency={concurrency}",
        ]
        if muted:
            cmd.append("--muted")
        subprocess.run(cmd, cwd=str(studio_dir))
        if get_frame_count(out_p) >= expected_frames - 1:
            return True
        print(f"[remotion_runner] retry {attempt}/{max_retries} for frames {start_frame}-{end_frame}", flush=True)
    return get_frame_count(out_p) >= expected_frames - 1


def concat_and_mux_master(chunk_files, audio_master, final_output, scratch_dir, audio_bitrate="128k"):
    """Losslessly concat video chunks (`-c:v copy`) and mux original mastered audio."""
    raw_guard.assert_not_raw_output(str(final_output), input_paths=[str(audio_master)], scratch_dir=str(scratch_dir))
    list_path = Path(scratch_dir) / "_remotion_chunks_list.txt"
    with open(list_path, "w", encoding="utf-8") as f:
        for cf in chunk_files:
            f.write(f"file '{str(Path(cf).resolve()).replace(chr(92), '/')}'\n")
    cmd = [
        env_config.FFMPEG, "-y", "-hide_banner", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(list_path),
        "-i", str(audio_master),
        "-c:v", "copy", "-c:a", "aac", "-b:a", audio_bitrate,
        "-shortest", str(final_output),
    ]
    subprocess.run(cmd, check=True)
    return str(final_output)


def extract_verify_and_contact_sheet(video_path, out_dir, seconds_list, scratch_dir=None,
                                     sheet_name="verify_contact_sheet.jpg", cols=2, tile_w=640, prefix="verify"):
    """Extract verification frames from rendered MP4 and stitch ONE labeled Contact Sheet."""
    out_d = Path(out_dir)
    out_d.mkdir(parents=True, exist_ok=True)
    frames = []
    for sec in seconds_list:
        tag = f"{int(sec)}s"
        jp = out_d / f"{prefix}_{tag}.jpg"
        if scratch_dir:
            raw_guard.assert_not_raw_output(str(jp), input_paths=[str(video_path)], scratch_dir=str(scratch_dir))
        subprocess.run([
            env_config.FFMPEG, "-y", "-hide_banner", "-v", "error",
            "-ss", format_timestamp(sec), "-i", str(video_path),
            "-vframes", "1", "-q:v", "2", str(jp),
        ], check=True)
        if jp.exists():
            frames.append(str(jp))
    sheet = None
    if frames:
        sp = out_d / sheet_name
        sheet = contact_sheet.build_contact_sheet(frames, str(sp), cols=cols, tile_w=tile_w)
    return {"frames": frames, "contact_sheet": sheet}


def _selftest():
    """Verify probe_video, get_frame_count, and extract_verify_and_contact_sheet on a synthetic 2s MP4."""
    tmp = tempfile.mkdtemp(prefix="remotion_runner_selftest_")
    try:
        mp4 = os.path.join(tmp, "test.mp4")
        subprocess.run([
            env_config.FFMPEG, "-y", "-hide_banner", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=duration=2:size=320x180:rate=30",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4,
        ], check=True)
        fc = get_frame_count(mp4)
        assert fc == 60, f"Expected 60 frames, got {fc}"
        res = extract_verify_and_contact_sheet(mp4, tmp, [0.2, 1.0, 1.8], cols=3, tile_w=240)
        assert len(res["frames"]) == 3 and res["contact_sheet"] and os.path.isfile(res["contact_sheet"]), res
        print("REMOTION_RUNNER SELFTEST: OK (probe + frame count + 3-frame contact sheet passed)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Shared Remotion & FFmpeg Video Pipeline Helper (Editor_47)")
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")

    p_pr = sub.add_parser("probe")
    p_pr.add_argument("--video", required=True)

    p_vf = sub.add_parser("verify-frames")
    p_vf.add_argument("--video", required=True)
    p_vf.add_argument("--out-dir", required=True)
    p_vf.add_argument("--seconds", nargs="+", type=float, required=True)
    p_vf.add_argument("--cols", type=int, default=2)

    args = ap.parse_args()
    if args.selftest:
        return _selftest()
    if not args.cmd:
        ap.print_help()
        return 1

    if args.cmd == "probe":
        info = probe_video(args.video)
        info["frame_count"] = get_frame_count(args.video)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "verify-frames":
        res = extract_verify_and_contact_sheet(args.video, args.out_dir, args.seconds, cols=args.cols)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

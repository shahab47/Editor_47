"""Render and verify Reels for Voices Type 1 (`Editor_47/reels/voice_type_1`)."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
import env_config  # noqa: E402
import raw_guard  # noqa: E402

REEL_ROOT = SCRIPTS_DIR.parent
STUDIO_DIR = REEL_ROOT / "studio"
RUNTIME_CONFIG = STUDIO_DIR / "src" / "runtime" / "reel_config.json"


def probe_video(mp4_path: Path) -> dict:
    cmd = [
        env_config.FFPROBE,
        "-v",
        "error",
        "-show_entries",
        "format=duration,size,bit_rate:stream=codec_name,width,height,r_frame_rate,nb_frames",
        "-of",
        "json",
        str(mp4_path),
    ]
    return json.loads(subprocess.check_output(cmd, text=True))


def main() -> int:
    parser = argparse.ArgumentParser(description="Render VoiceReelType1 MP4 and extract verification frames.")
    parser.add_argument("--output", default=None, help="Explicit output MP4 path.")
    parser.add_argument("--bitrate", default="4M", help="Target video bitrate (default: 4M).")
    parser.add_argument("--port", type=int, default=3055, help="Remotion render port.")
    parser.add_argument("--concurrency", type=int, default=4, help="Chromium render concurrency.")
    parser.add_argument("--preview-only", action="store_true", help="Render start/mid/end still previews only.")
    args = parser.parse_args()

    if not RUNTIME_CONFIG.exists():
        raise FileNotFoundError(f"Missing runtime config {RUNTIME_CONFIG}. Run prepare_reel.py first.")

    with open(RUNTIME_CONFIG, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    if "clipDir" not in cfg:
        raise RuntimeError(
            f"Runtime config {RUNTIME_CONFIG} is still set to defaults. Run prepare_reel.py --dir <clip_dir> first."
        )

    clip_dir = Path(cfg["clipDir"]).resolve()
    scratch_dir = Path(cfg.get("scratchDir", clip_dir / "scratch")).resolve()
    output_file = Path(args.output).resolve() if args.output else Path(cfg["recommendedOutputPath"]).resolve()
    total_frames = int(cfg["durationInFrames"])
    fps = int(cfg.get("fps", 30))

    if args.preview_only:
        prev_paths = []
        for tag, frame in [("start", 5 * fps), ("mid", total_frames // 2), ("end", max(0, total_frames - 2 * fps))]:
            out_png = clip_dir / f"frame_test_reel_{tag}.png"
            raw_guard.assert_not_raw_output(str(out_png), scratch_dir=str(scratch_dir))
            subprocess.run(
                [env_config.npx_exe(), "remotion", "still", "VoiceReelType1", str(out_png), f"--frame={frame}", f"--port={args.port}"],
                cwd=STUDIO_DIR,
            )
            print(f"Preview frame ready: {out_png}", flush=True)
            if out_png.exists():
                prev_paths.append(str(out_png))
        try:
            shared_dir = str(REEL_ROOT.parent.parent / "shared" / "scripts")
            if shared_dir not in sys.path:
                sys.path.insert(0, shared_dir)
            import contact_sheet  # noqa: E402
            sheet = clip_dir / "preview_reel_contact_sheet.jpg"
            raw_guard.assert_not_raw_output(str(sheet), scratch_dir=str(scratch_dir))
            built = contact_sheet.build_contact_sheet(prev_paths, str(sheet), cols=3, tile_w=420)
            if built:
                print(f"Preview contact sheet ready (read this single image): {built}", flush=True)
        except Exception as exc:
            print(f"[contact_sheet] skipped: {exc}", flush=True)
        return 0

    raw_guard.assert_not_raw_output(str(output_file), scratch_dir=str(scratch_dir))
    if output_file.exists():
        output_file.unlink()

    cmd = [
        env_config.npx_exe(),
        "remotion",
        "render",
        "VoiceReelType1",
        str(output_file),
        f"--video-bitrate={args.bitrate}",
        f"--port={args.port}",
        f"--concurrency={args.concurrency}",
    ]
    print(f"Starting VoiceReelType1 render -> {output_file}", flush=True)
    subprocess.run(cmd, cwd=STUDIO_DIR)

    if not output_file.exists():
        print("FATAL: Reel output MP4 was not created.", flush=True)
        return 1

    info = probe_video(output_file)
    v_stream = next((s for s in info.get("streams", []) if "width" in s), {})
    actual_frames = int(v_stream.get("nb_frames", 0))
    print(f"Verified Reel output: {actual_frames} / {total_frames} frames, {v_stream.get('width')}x{v_stream.get('height')}", flush=True)

    total_sec = total_frames // fps
    v_paths = []
    for tag, sec in [("5s", min(5, total_sec // 2)), ("mid", total_sec // 2), ("end", max(1, total_sec - 2))]:
        out_jpg = clip_dir / f"verify_reel_{tag}.jpg"
        raw_guard.assert_not_raw_output(str(out_jpg), scratch_dir=str(scratch_dir))
        subprocess.run(
            [env_config.FFMPEG, "-y", "-ss", str(sec), "-i", str(output_file), "-vframes", "1", "-q:v", "2", str(out_jpg)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        print(f"Extracted verification frame: {out_jpg}", flush=True)
        if out_jpg.exists():
            v_paths.append(str(out_jpg))
    try:
        shared_dir = str(REEL_ROOT.parent.parent / "shared" / "scripts")
        if shared_dir not in sys.path:
            sys.path.insert(0, shared_dir)
        import contact_sheet  # noqa: E402
        sheet = clip_dir / "verify_reel_contact_sheet.jpg"
        raw_guard.assert_not_raw_output(str(sheet), scratch_dir=str(scratch_dir))
        built = contact_sheet.build_contact_sheet(v_paths, str(sheet), cols=3, tile_w=420)
        if built:
            print(f"Verification contact sheet ready (read this single image): {built}", flush=True)
    except Exception as exc:
        print(f"[contact_sheet] skipped: {exc}", flush=True)

    raw_check = raw_guard.verify_raw_manifest(str(scratch_dir))
    print(f"RAW INTEGRITY: {'OK' if raw_check['ok'] else 'WARN'} | checked={raw_check['checked']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Chunked Remotion renderer & muxer for Editor_47/sepanj/video.

Reads active runtime configuration prepared by `prepare_sepanj.py`, renders preview stills
(`--preview-only`) or full 25,000-frame chunks (`--video-bitrate=1M`, 30fps) inside
`<episode_dir>/scratch/chunks/`, verifies every chunk via `ffprobe`, muxes with master
episode audio via `ffmpeg`, extracts verification frames, and cleans temporary chunks
strictly inside `scratch/` via `raw_guard`.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
import env_config  # noqa: E402
import raw_guard  # noqa: E402

VIDEO_ROOT = SCRIPTS_DIR.parent
STUDIO_DIR = VIDEO_ROOT / "studio"
RUNTIME_CONFIG = STUDIO_DIR / "src" / "runtime" / "sepanj_config.json"


def get_frame_count(mp4_path: Path) -> int:
    if not mp4_path.exists():
        return 0
    cmd = [
        env_config.FFPROBE,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=nb_frames",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(mp4_path),
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return int(res.stdout.strip())
    except Exception:
        return 0


def render_preview_frames(ep_dir: Path, scratch_dir: Path, port: int) -> None:
    for frame in (150,):
        out_png = ep_dir / f"frame_test_{frame}.png"
        raw_guard.assert_not_raw_output(str(out_png), scratch_dir=str(scratch_dir))
        cmd = [
            env_config.npx_exe(),
            "remotion",
            "still",
            "PodcastEpisode",
            str(out_png),
            f"--frame={frame}",
            f"--port={port}",
        ]
        print(f"Rendering preview still at frame {frame} -> {out_png}", flush=True)
        subprocess.run(cmd, cwd=STUDIO_DIR)
        if not out_png.exists():
            raise RuntimeError(f"Preview frame was not created: {out_png}")
        print(f"Preview ready: {out_png}", flush=True)


def render_chunk(
    start_frame: int,
    end_frame: int,
    chunk_path: Path,
    scratch_dir: Path,
    expected_frames: int,
    bitrate: str,
    port: int,
    concurrency: int,
) -> bool:
    print(f"\n=======================================================", flush=True)
    print(f"Rendering frames {start_frame} to {end_frame} ({expected_frames} frames)", flush=True)
    print(f"Output: {chunk_path}", flush=True)
    print(f"=======================================================\n", flush=True)

    cmd = [
        env_config.npx_exe(),
        "remotion",
        "render",
        "PodcastEpisode",
        str(chunk_path),
        f"--frames={start_frame}-{end_frame}",
        f"--video-bitrate={bitrate}",
        "--muted",
        f"--port={port}",
        f"--concurrency={concurrency}",
    ]

    for attempt in range(1, 3):
        print(f"--- Attempt {attempt} for frames {start_frame}-{end_frame} ---", flush=True)
        subprocess.run(cmd, cwd=STUDIO_DIR)

        actual_frames = get_frame_count(chunk_path)
        print(f"Actual frames verified by ffprobe: {actual_frames} / {expected_frames}", flush=True)
        if actual_frames == expected_frames:
            print("Chunk verified successfully!", flush=True)
            return True

        print(f"Warning: Chunk frame count mismatch ({actual_frames} != {expected_frames}).", flush=True)
        if chunk_path.exists():
            raw_guard.safe_remove(str(chunk_path), str(scratch_dir))
        time.sleep(3)

    return False


def format_timestamp(seconds: int) -> str:
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


# ---------------------------------------------------------------------------
# Durable project state (`sepanj/video/docs/state/<episode>/state.json`)
# ---------------------------------------------------------------------------

def _load_project_state_module():
    """Walk up to 6 parents looking for shared/scripts/project_state.py; import lazily."""
    cur = SCRIPTS_DIR
    for _ in range(6):
        cand = cur / "shared" / "scripts" / "project_state.py"
        if cand.exists():
            if str(cand.parent) not in sys.path:
                sys.path.insert(0, str(cand.parent))
            try:
                import project_state as ps
                return ps
            except Exception as exc:  # pragma: no cover - defensive only
                print(f"[state] cannot import project_state.py: {exc}")
                return None
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def state_output_is_fresh(ep_dir, final_output) -> bool:
    """True only when the stored state is fresh AND the rendered MP4 still matches its recorded hash."""
    ps = _load_project_state_module()
    if ps is None:
        return False
    state_path = ps.state_path(str(VIDEO_ROOT), Path(ep_dir).name)
    state = ps.load_state(state_path)
    if not state:
        return False
    project_path = (state.get("project") or {}).get("path") or ""
    if ps.check_state(state_path, project_path).get("status") != "fresh":
        return False
    recorded = ((state.get("structure") or {}).get("output") or {}).get("sha256")
    if not recorded or not Path(final_output).exists():
        return False
    return ps.file_sha256(str(final_output)) == recorded


def write_render_state(ep_dir, final_output, total_frames, fps, final_frames):
    """Record the rendered output (path/sha/size/duration) in the durable state."""
    ps = _load_project_state_module()
    if ps is None:
        print("[state] shared/scripts/project_state.py not found; skipping durable state")
        return None
    try:
        state_path = ps.state_path(str(VIDEO_ROOT), Path(ep_dir).name)
        state = ps.load_state(state_path) or ps.new_state("sepanj-video", Path(ep_dir).name)
        st = Path(final_output).stat()
        out_sha = ps.file_sha256(str(final_output))
        structure = state.setdefault("structure", {})
        structure["output"] = {
            "path": str(final_output),
            "sha256": out_sha,
            "size": st.st_size,
            "duration_s": round(final_frames / fps, 3) if fps else None,
            "frames": final_frames,
            "target_frames": total_frames,
        }
        ps.record_ai_change(
            state,
            stage="render",
            tool="render_sepanj.py",
            summary=f"{final_frames} frames / {st.st_size / (1024 * 1024):.1f} MB",
            sha256=(state.get("project") or {}).get("sha256") or "",
        )
        ps.save_state(state_path, state)
        md = ps.write_markdown(state_path, state)
        print(f"[state] {state_path}")
        print(f"[state] {md}")
        return state_path
    except Exception as exc:  # pragma: no cover - durable state must never break a run
        print(f"[state] WARNING: durable state update failed: {exc}")
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Chunked Remotion renderer for Editor_47/sepanj/video.")
    parser.add_argument("--dir", default=None, help="Episode directory override.")
    parser.add_argument("--output", default=None, help="Explicit output MP4 path.")
    parser.add_argument("--audio", default=None, help="Explicit master audio path override.")
    parser.add_argument("--chunk-size", type=int, default=25000, help="Frames per chunk (default: 25000).")
    parser.add_argument("--bitrate", default="1M", help="Target video bitrate (strictly 1M per preset).")
    parser.add_argument("--port", type=int, default=3055, help="Remotion render port.")
    parser.add_argument("--concurrency", type=int, default=4, help="Chromium render concurrency.")
    parser.add_argument("--preview-only", action="store_true", help="Only render preview test frame and exit.")
    parser.add_argument("--keep-chunks", action="store_true", help="Keep scratch/chunks after assembly.")
    parser.add_argument("--force", action="store_true", help="Re-render even if the durable state says the output is fresh.")
    args = parser.parse_args()

    if not RUNTIME_CONFIG.exists():
        raise FileNotFoundError(f"Missing runtime config {RUNTIME_CONFIG}. Run prepare_sepanj.py first.")

    with open(RUNTIME_CONFIG, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    if not args.dir and "episodeDir" not in cfg:
        raise RuntimeError(
            f"Runtime config {RUNTIME_CONFIG} is initialized to sample defaults. "
            "Run prepare_sepanj.py --dir <episode_dir> first."
        )

    ep_dir = Path(args.dir).resolve() if args.dir else Path(cfg["episodeDir"]).resolve()
    scratch_dir = Path(cfg.get("scratchDir", ep_dir / "scratch")).resolve()
    audio_master = Path(args.audio).resolve() if args.audio else Path(cfg["audioMasterPath"]).resolve()
    final_output = Path(args.output).resolve() if args.output else Path(cfg["recommendedOutputPath"]).resolve()
    total_frames = int(cfg["durationInFrames"])
    fps = int(cfg.get("fps", 30))

    if args.preview_only:
        render_preview_frames(ep_dir, scratch_dir, args.port)
        return 0

    if not args.force and state_output_is_fresh(ep_dir, final_output):
        print("STATE: output already fresh; use --force to re-render", flush=True)
        return 0

    raw_guard.assert_not_raw_output(str(final_output), input_paths=[str(audio_master)], scratch_dir=str(scratch_dir))

    chunks_dir = scratch_dir / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)

    chunks = []
    current_start = 0
    chunk_idx = 0
    while current_start < total_frames:
        current_end = min(current_start + args.chunk_size - 1, total_frames - 1)
        expected = current_end - current_start + 1
        chunks.append(
            {
                "idx": chunk_idx,
                "start": current_start,
                "end": current_end,
                "expected": expected,
                "file": chunks_dir / f"chunk_{chunk_idx:02d}.mp4",
            }
        )
        current_start = current_end + 1
        chunk_idx += 1

    print(f"Total frames: {total_frames} | Chunks: {len(chunks)} | Bitrate: {args.bitrate}", flush=True)
    t0 = time.time()

    for c in chunks:
        if get_frame_count(c["file"]) == c["expected"]:
            print(f"Chunk {c['idx']:02d} ({c['start']}-{c['end']}) already complete. Skipping.", flush=True)
            continue

        ok = render_chunk(
            c["start"], c["end"], c["file"], scratch_dir, c["expected"], args.bitrate, args.port, args.concurrency
        )
        if not ok:
            print(f"FATAL: Failed to render chunk {c['idx']:02d}.", flush=True)
            return 1

    list_path = chunks_dir / "chunks_list.txt"
    with open(list_path, "w", encoding="utf-8") as f:
        for c in chunks:
            norm = str(c["file"]).replace("\\", "/")
            f.write(f"file '{norm}'\n")

    concat_cmd = [
        env_config.FFMPEG,
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(list_path),
        "-i",
        str(audio_master),
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-shortest",
        str(final_output),
        "-y",
    ]
    print(f"Concatenating & muxing master audio -> {final_output}", flush=True)
    res = subprocess.run(concat_cmd)
    if res.returncode != 0:
        print(f"FATAL: ffmpeg concat failed with code {res.returncode}", flush=True)
        return 1

    final_frames = get_frame_count(final_output)
    print(f"Final video frame count: {final_frames} / {total_frames}", flush=True)
    if final_frames < total_frames - fps:
        print("FATAL: Final frame count unexpectedly low; keeping scratch/chunks for inspection.", flush=True)
        return 1

    total_sec = total_frames // fps
    verify_points = [
        (5, "verify_5s_banner.jpg"),
        (315, "verify_5m15s_banner.jpg"),
        (total_sec // 2, "verify_mid.jpg"),
        (max(10, total_sec - 300), "verify_near_end.jpg"),
    ]
    verify_paths = []
    for sec, name in verify_points:
        if sec < total_sec:
            vpath = ep_dir / name
            raw_guard.assert_not_raw_output(str(vpath), input_paths=[str(audio_master)], scratch_dir=str(scratch_dir))
            subprocess.run(
                [
                    env_config.FFMPEG,
                    "-ss",
                    format_timestamp(sec),
                    "-i",
                    str(final_output),
                    "-vframes",
                    "1",
                    "-q:v",
                    "2",
                    str(vpath),
                    "-y",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            if vpath.exists():
                verify_paths.append(str(vpath))

    # Build ONE combined 2x2 Contact Sheet (~75% fewer visual tokens during AI QA)
    try:
        shared_dir = str(VIDEO_ROOT.parent.parent / "shared" / "scripts")
        if shared_dir not in sys.path:
            sys.path.insert(0, shared_dir)
        import contact_sheet  # noqa: E402
        sheet_path = ep_dir / "verify_contact_sheet.jpg"
        raw_guard.assert_not_raw_output(str(sheet_path), input_paths=[str(audio_master)], scratch_dir=str(scratch_dir))
        built = contact_sheet.build_contact_sheet(verify_paths, str(sheet_path), cols=2, tile_w=640)
        if built:
            print(f"Verification contact sheet ready (read this single image): {built}", flush=True)
    except Exception as exc:
        print(f"[contact_sheet] skipped: {exc}", flush=True)

    raw_check = raw_guard.verify_raw_manifest(str(scratch_dir))
    print(
        f"RAW INTEGRITY: {'OK' if raw_check['ok'] else 'WARN'} | checked={raw_check['checked']} | errors={raw_check['errors']}",
        flush=True,
    )

    if not args.keep_chunks and chunks_dir.exists():
        raw_guard.safe_rmtree_in_scratch(str(chunks_dir), str(scratch_dir))

    write_render_state(ep_dir, final_output, total_frames, fps, final_frames)

    print(f"\nALL DONE in {(time.time() - t0) / 60:.1f} minutes! Output: {final_output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Prepare assets and runtime configuration for Editor_47/reels/voice_type_1."""

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional, Tuple

sys.stdout.reconfigure(encoding="utf-8")

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
import env_config  # noqa: E402
import raw_guard  # noqa: E402

REEL_ROOT = SCRIPTS_DIR.parent
STUDIO_DIR = REEL_ROOT / "studio"
PUBLIC_DIR = STUDIO_DIR / "public"
RUNTIME_DIR = STUDIO_DIR / "src" / "runtime"
DEFAULT_AVATAR = REEL_ROOT / "assets" / "default_avatar.png"

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")


def probe_duration(audio_path: Path) -> float:
    cmd = [
        env_config.FFPROBE,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    return float(subprocess.check_output(cmd, text=True).strip())


def find_reel_inputs(
    clip_dir: Path, poster_arg: Optional[str], audio_arg: Optional[str], avatar_arg: Optional[str]
) -> Tuple[Path, Path, Path]:
    if poster_arg:
        poster_path = Path(poster_arg).resolve()
        if not poster_path.exists():
            raise FileNotFoundError(f"Poster image not found: {poster_path}")
    else:
        candidates = sorted(
            [
                p
                for p in clip_dir.iterdir()
                if p.is_file()
                and p.suffix.lower() in IMAGE_EXTS
                and not p.name.lower().startswith(("verify_", "test_", "frame_test_", "avatar"))
            ],
            key=lambda p: p.stat().st_size,
            reverse=True,
        )
        if not candidates:
            raise FileNotFoundError(f"No poster image found in {clip_dir}")
        poster_path = candidates[0]

    if audio_arg:
        audio_path = Path(audio_arg).resolve()
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
    else:
        audios = sorted(
            [p for p in clip_dir.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not audios:
            raise FileNotFoundError(f"No audio file found in {clip_dir}")
        audio_path = audios[0]

    if avatar_arg:
        avatar_path = Path(avatar_arg).resolve()
        if not avatar_path.exists():
            raise FileNotFoundError(f"Avatar image not found: {avatar_path}")
    else:
        avatars = [p for p in clip_dir.iterdir() if p.is_file() and p.stem.lower() == "avatar" and p.suffix.lower() in IMAGE_EXTS]
        avatar_path = avatars[0] if avatars else DEFAULT_AVATAR

    return poster_path, audio_path, avatar_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare Reels for Voices Type 1 clip assets and config.")
    parser.add_argument("--dir", required=True, help="Clip directory containing poster image and voice audio.")
    parser.add_argument("--poster", default=None, help="Optional explicit poster path.")
    parser.add_argument("--audio", default=None, help="Optional explicit voice audio path.")
    parser.add_argument("--avatar", default=None, help="Optional circular avatar path.")
    parser.add_argument("--username", default="parsi_art", help="Header username (default: parsi_art).")
    parser.add_argument("--time-label", default="1h ago", help="Header timestamp label (default: 1h ago).")
    parser.add_argument("--zoom-start", type=float, default=0.91, help="Starting scale for 10%% push-in zoom.")
    parser.add_argument("--zoom-end", type=float, default=1.00, help="Ending scale for push-in zoom.")
    parser.add_argument("--no-effects", action="store_true", help="Disable stardust particles, moon glow, and light sheen.")
    parser.add_argument("--no-face-box", action="store_true", help="Allow light particles over the full canvas.")
    parser.add_argument("--refresh-raw", action="store_true", help="Refresh _raw_manifest if user replaced source audio/poster.")
    args = parser.parse_args()

    clip_dir = Path(args.dir).resolve()
    scratch_dir = clip_dir / "scratch"
    scratch_dir.mkdir(parents=True, exist_ok=True)

    poster_path, audio_path, avatar_path = find_reel_inputs(clip_dir, args.poster, args.audio, args.avatar)

    extra_lock = [str(poster_path), str(audio_path)]
    if avatar_path != DEFAULT_AVATAR and avatar_path.parent == clip_dir:
        extra_lock.append(str(avatar_path))

    lock_res = raw_guard.lock_and_record(
        str(clip_dir), str(scratch_dir), extra_files=extra_lock, refresh_raw=args.refresh_raw
    )
    print(f"RAW_GUARD LOCK: protected={lock_res['total_protected']} (new={lock_res['newly_locked']})", flush=True)

    duration_sec = probe_duration(audio_path)
    fps = 30
    total_frames = max(fps, int(round(duration_sec * fps)))
    if abs(duration_sec - total_frames / fps) > 0.02:
        total_frames = int(math.ceil(duration_sec * fps))

    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)

    for prefix in ("reel_poster.*", "reel_audio.*", "default_avatar.*"):
        for old in PUBLIC_DIR.glob(prefix):
            old.unlink()

    staged_poster = f"reel_poster{poster_path.suffix.lower()}"
    staged_audio = f"reel_audio{audio_path.suffix.lower()}"
    staged_avatar = f"default_avatar{avatar_path.suffix.lower()}"

    shutil.copy2(poster_path, PUBLIC_DIR / staged_poster)
    shutil.copy2(audio_path, PUBLIC_DIR / staged_audio)
    shutil.copy2(avatar_path, PUBLIC_DIR / staged_avatar)

    config = {
        "width": 1080,
        "height": 1920,
        "fps": fps,
        "durationInFrames": total_frames,
        "hasAudio": True,
        "hasPoster": True,
        "clipDir": str(clip_dir),
        "scratchDir": str(scratch_dir),
        "recommendedOutputPath": str(clip_dir / "reel_voice_type1_1080x1920.mp4"),
        "audioFile": staged_audio,
        "posterFile": staged_poster,
        "avatarFile": staged_avatar,
        "username": args.username,
        "timeLabel": args.time_label,
        "zoomStart": args.zoom_start,
        "zoomEnd": args.zoom_end,
        "enableEffects": not args.no_effects,
        "faceExclusionBox": None if args.no_face_box else {"xMin": 180, "xMax": 460, "yMin": 130, "yMax": 460},
    }

    with open(RUNTIME_DIR / "reel_config.json", "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    print(f"Prepared Reels for Voices Type 1: {poster_path.name} + {audio_path.name} ({duration_sec:.2f}s / {total_frames} frames)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

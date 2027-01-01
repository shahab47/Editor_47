"""
Portable Environment Auto-Discovery (`shared/scripts/env_config.py`) for Editor_47.
Eliminates all hardcoded machine-specific paths so any project works out-of-the-box
on Windows / macOS / Linux when cloned from GitHub.

Resolution order for each binary:
  1. Environment variable (`FFMPEG_BIN`, `FFPROBE_BIN`, `SOUNDCRAFT_CLI`)
  2. Sibling binary (e.g., `ffprobe` next to discovered `ffmpeg`)
  3. System `PATH` (`shutil.which`)
  4. Common OS installation locations

Run directly (`python shared/scripts/env_config.py --require ffmpeg,ffprobe`) on any machine.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys


def _first_existing(candidates):
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return None


def find_ffmpeg():
    env_p = os.environ.get("FFMPEG_BIN")
    if env_p and os.path.exists(env_p):
        return env_p
    w = shutil.which("ffmpeg") or shutil.which("ffmpeg.exe")
    if w:
        return w
    candidates = []
    if sys.platform == "win32":
        candidates += sorted(glob.glob(r"C:\Program Files\FormatFactory*\ffmpeg.exe"), reverse=True)
        candidates += [
            r"C:\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", "ffmpeg.exe"),
        ]
    else:
        candidates += ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"]
    return _first_existing(candidates) or "ffmpeg"


def find_ffprobe(ffmpeg_path=None):
    env_p = os.environ.get("FFPROBE_BIN")
    if env_p and os.path.exists(env_p):
        return env_p
    w = shutil.which("ffprobe") or shutil.which("ffprobe.exe")
    if w:
        return w
    candidates = []
    if ffmpeg_path and os.path.isabs(ffmpeg_path):
        ff_dir = os.path.dirname(ffmpeg_path)
        ext = ".exe" if sys.platform == "win32" else ""
        candidates.append(os.path.join(ff_dir, f"ffprobe{ext}"))
    if sys.platform == "win32":
        candidates += sorted(glob.glob(r"C:\Program Files\FormatFactory*\ffprobe.exe"), reverse=True)
        candidates += [
            r"C:\ffmpeg\bin\ffprobe.exe",
            r"C:\Program Files\ffmpeg\bin\ffprobe.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", "ffprobe.exe"),
        ]
    else:
        candidates += ["/opt/homebrew/bin/ffprobe", "/usr/local/bin/ffprobe", "/usr/bin/ffprobe"]
    return _first_existing(candidates) or "ffprobe"


def find_soundcraft_cli():
    env_p = os.environ.get("SOUNDCRAFT_CLI")
    if env_p and os.path.exists(env_p):
        return env_p
    w = shutil.which("soundcraft-cli") or shutil.which("soundcraft-cli.exe")
    if w:
        return w
    candidates = []
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        prog = os.environ.get("ProgramFiles", r"C:\Program Files")
        candidates += [
            os.path.join(local_app, "Programs", "ArtCraft", "SoundCraft", "soundcraft-cli.exe"),
            os.path.join(local_app, "Programs", "SoundCraft", "soundcraft-cli.exe"),
            os.path.join(prog, "ArtCraft", "SoundCraft", "soundcraft-cli.exe"),
            os.path.join(prog, "SoundCraft", "soundcraft-cli.exe"),
        ]
    elif sys.platform == "darwin":
        candidates += [
            "/Applications/SoundCraft.app/Contents/MacOS/soundcraft-cli",
            "/usr/local/bin/soundcraft-cli",
            "/opt/homebrew/bin/soundcraft-cli",
        ]
    else:
        candidates += ["/usr/local/bin/soundcraft-cli", "/usr/bin/soundcraft-cli", os.path.expanduser("~/.local/bin/soundcraft-cli")]
    return _first_existing(candidates) or "soundcraft-cli"


def find_tinyasr_cli():
    env_p = os.environ.get("TINYASR_CLI")
    if env_p and os.path.exists(env_p):
        return env_p
    repo_root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    ext = ".exe" if sys.platform == "win32" else ""
    pkg_bin = os.path.join(repo_root, "packages", "tinyasr", "runtime_local", f"tinyasr-cli{ext}")
    if os.path.exists(pkg_bin):
        return pkg_bin
    w = shutil.which("tinyasr-cli") or shutil.which("tinyasr-cli.exe")
    return w or pkg_bin


def find_whisper_cli():
    env_p = os.environ.get("WHISPER_CLI_BIN")
    if env_p and os.path.exists(env_p):
        return env_p
    ext = ".exe" if sys.platform == "win32" else ""
    candidates = []
    env_dir = os.environ.get("WHISPER_CPP_DIR")
    if env_dir:
        candidates.append(os.path.join(env_dir, f"whisper-cli{ext}"))
    home = os.path.expanduser("~")
    candidates += [
        os.path.join(home, ".cache", "whisper_cpp_cuda", f"whisper-cli{ext}"),
        os.path.join(home, ".cache", "whisper_cpp", f"whisper-cli{ext}"),
    ]
    w = shutil.which("whisper-cli") or shutil.which("whisper-cli.exe")
    if w:
        candidates.append(w)
    return _first_existing(candidates) or f"whisper-cli{ext}"


FFMPEG = find_ffmpeg()
FFPROBE = find_ffprobe(FFMPEG)
CLI = find_soundcraft_cli()
TINYASR_CLI = find_tinyasr_cli()
WHISPER_CLI = find_whisper_cli()


def probe_tool(exe, arg):
    try:
        r = subprocess.run([exe, arg], capture_output=True, text=True, timeout=8)
        first = (r.stdout or r.stderr).strip().splitlines()
        return {"path": exe, "ok": r.returncode == 0, "version": first[0] if first else ""}
    except Exception as e:
        return {"path": exe, "ok": False, "error": str(e)}


def verify_environment():
    return {
        "platform": sys.platform,
        "python": {"path": sys.executable, "version": sys.version.split()[0], "ok": sys.version_info >= (3, 9)},
        "ffmpeg": probe_tool(FFMPEG, "-version"),
        "ffprobe": probe_tool(FFPROBE, "-version"),
        "soundcraft_cli": probe_tool(CLI, "--version"),
        "tinyasr_cli": probe_tool(TINYASR_CLI, "--version"),
        "whisper_cli": probe_tool(WHISPER_CLI, "--help"),
    }


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Shared portable environment discovery for Editor_47")
    ap.add_argument(
        "--require",
        default="ffmpeg,ffprobe",
        help="Comma-separated tools required for exit 0 (default: ffmpeg,ffprobe; options: ffmpeg,ffprobe,soundcraft_cli)",
    )
    args = ap.parse_args()
    rep = verify_environment()
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    required = [item.strip() for item in args.require.split(",") if item.strip()]
    ok = rep["python"]["ok"] and all(rep.get(name, {}).get("ok", False) for name in required)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

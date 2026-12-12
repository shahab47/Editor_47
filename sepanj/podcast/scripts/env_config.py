"""
Portable Environment Auto-Discovery (`env_config.py`) for Sepanj Podcast Editor.
Eliminates all hardcoded machine-specific paths so this repository works out-of-the-box
on ANY Windows / macOS / Linux machine when cloned from GitHub!

Resolution order for each binary:
  1. Environment variable (`SOUNDCRAFT_CLI`, `FFMPEG_BIN`)
  2. System `PATH` (`shutil.which`)
  3. Common OS installation locations (Windows LocalAppData, Program Files, macOS /Applications, /usr/local/bin)

Run directly (`python env_config.py --check`) on any new computer to verify setup!
"""
import glob
import json
import os
import shutil
import subprocess
import sys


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
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return "soundcraft-cli"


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
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return "ffmpeg"


CLI = find_soundcraft_cli()
FFMPEG = find_ffmpeg()


def verify_environment():
    def probe(exe, arg):
        try:
            r = subprocess.run([exe, arg], capture_output=True, text=True, timeout=8)
            first = (r.stdout or r.stderr).strip().splitlines()
            return {"path": exe, "ok": r.returncode == 0, "version": first[0] if first else ""}
        except Exception as e:
            return {"path": exe, "ok": False, "error": str(e)}

    return {
        "platform": sys.platform,
        "python": {"path": sys.executable, "version": sys.version.split()[0], "ok": sys.version_info >= (3, 9)},
        "soundcraft_cli": probe(CLI, "--version"),
        "ffmpeg": probe(FFMPEG, "-version"),
    }


if __name__ == "__main__":
    rep = verify_environment()
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    ok = rep["python"]["ok"] and rep["soundcraft_cli"]["ok"] and rep["ffmpeg"]["ok"]
    sys.exit(0 if ok else 1)

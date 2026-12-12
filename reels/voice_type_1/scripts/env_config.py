"""Portable Environment Auto-Discovery & Auto-Installer (`env_config.py`) for reels/voice_type_1.

Keeps reels/voice_type_1 self-contained and portable on ANY Windows/macOS/Linux machine.
"""

import argparse
import glob
import importlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SCRIPTS_DIR = Path(__file__).resolve().parent
REEL_ROOT = SCRIPTS_DIR.parent
REPO_ROOT = REEL_ROOT.parent.parent
STUDIO_DIR = REEL_ROOT / "studio"
ASSETS_DIR = REEL_ROOT / "assets"


def find_ffmpeg() -> str:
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


def find_ffprobe(ffmpeg_bin: str) -> str:
    env_p = os.environ.get("FFPROBE_BIN")
    if env_p and os.path.exists(env_p):
        return env_p
    w = shutil.which("ffprobe") or shutil.which("ffprobe.exe")
    if w:
        return w
    sibling = Path(ffmpeg_bin).parent / ("ffprobe.exe" if sys.platform == "win32" else "ffprobe")
    if sibling.exists():
        return str(sibling)
    return "ffprobe"


def npx_exe() -> str:
    return "npx.cmd" if platform.system() == "Windows" else "npx"


def npm_exe() -> str:
    return "npm.cmd" if platform.system() == "Windows" else "npm"


FFMPEG = find_ffmpeg()
FFPROBE = find_ffprobe(FFMPEG)


def probe_cmd(exe: str, arg: str) -> dict:
    try:
        r = subprocess.run([exe, arg], capture_output=True, text=True, timeout=8)
        lines = (r.stdout or r.stderr).strip().splitlines()
        return {"path": exe, "ok": r.returncode == 0, "version": lines[0] if lines else ""}
    except Exception as exc:
        return {"path": exe, "ok": False, "error": str(exc)}


def check_python_packages() -> dict:
    missing = []
    try:
        importlib.import_module("PIL")
    except ImportError:
        missing.append("pillow")
    return {"ok": len(missing) == 0, "missing": missing}


def check_studio() -> dict:
    nm = STUDIO_DIR / "node_modules"
    bin_name = "remotion.cmd" if platform.system() == "Windows" else "remotion"
    has_cli = (nm / ".bin" / bin_name).exists()
    chrome_dir = nm / ".remotion" / "chrome-headless-shell"
    has_chrome = chrome_dir.exists() and any(chrome_dir.rglob("chrome-headless-shell*"))
    has_runtime = (STUDIO_DIR / "src" / "runtime" / "reel_config.json").exists()
    return {
        "studio_dir": str(STUDIO_DIR),
        "node_modules": has_cli,
        "headless_browser": has_chrome,
        "runtime_initialized": has_runtime,
        "ok": has_cli and has_chrome and has_runtime,
    }


def _find_bundled_remotion_plugin() -> Path:
    local_plug = ASSETS_DIR / "remotion-plugin"
    if (local_plug / "plugin.json").exists():
        return local_plug
    return REPO_ROOT / "sepanj" / "video" / "assets" / "remotion-plugin"


def check_remotion_plugin() -> dict:
    target = Path.home() / ".gemini" / "config" / "plugins" / "remotion"
    installed = (target / "plugin.json").exists()
    agy = shutil.which("agy")
    if not installed and agy:
        try:
            out = subprocess.check_output([agy, "plugin", "list", "--json"], text=True, stderr=subprocess.DEVNULL)
            installed = any(p.get("name") == "remotion" for p in json.loads(out))
        except Exception:
            pass
    skill_dst = Path.home() / ".gemini" / "config" / "skills" / "voice-reels-type-1" / "SKILL.md"
    return {
        "plugin_ok": installed,
        "skill_synced": skill_dst.exists(),
        "bundled_source": str(_find_bundled_remotion_plugin()),
        "ok": installed,
    }


def verify_environment() -> dict:
    global FFMPEG, FFPROBE
    FFMPEG = find_ffmpeg()
    FFPROBE = find_ffprobe(FFMPEG)
    rep = {
        "platform": sys.platform,
        "python": {"path": sys.executable, "version": sys.version.split()[0], "ok": sys.version_info >= (3, 9)},
        "python_packages": check_python_packages(),
        "ffmpeg": probe_cmd(FFMPEG, "-version"),
        "ffprobe": probe_cmd(FFPROBE, "-version"),
        "node": probe_cmd("node", "--version"),
        "remotion_studio": check_studio(),
        "antigravity_plugin": check_remotion_plugin(),
    }
    rep["ok"] = (
        rep["python"]["ok"]
        and rep["python_packages"]["ok"]
        and rep["ffmpeg"]["ok"]
        and rep["ffprobe"]["ok"]
        and rep["node"]["ok"]
        and rep["remotion_studio"]["ok"]
        and rep["antigravity_plugin"]["ok"]
    )
    return rep


def run_bootstrap() -> int:
    print("[env_config] Bootstrapping reels/voice_type_1...", flush=True)

    init_js = STUDIO_DIR / "scripts" / "init_runtime.cjs"
    if shutil.which("node") and init_js.exists():
        subprocess.run(["node", str(init_js)], cwd=STUDIO_DIR, check=False)

    py_chk = check_python_packages()
    if not py_chk["ok"]:
        print(f"[env_config] Installing Python packages: {py_chk['missing']}", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(SCRIPTS_DIR / "requirements.txt")], check=True)

    if not probe_cmd(FFMPEG, "-version")["ok"]:
        if platform.system() == "Windows" and shutil.which("winget"):
            subprocess.run(
                ["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--accept-source-agreements", "--accept-package-agreements"],
                check=False,
            )
        elif platform.system() == "Darwin" and shutil.which("brew"):
            subprocess.run(["brew", "install", "ffmpeg"], check=False)

    if not shutil.which("node") or not shutil.which(npm_exe()):
        print("[env_config] ERROR: Node.js (>=20) is missing.", flush=True)
        return 1

    if not check_studio()["node_modules"]:
        print("[env_config] Running npm install inside reels/voice_type_1/studio/...", flush=True)
        subprocess.run([npm_exe(), "install"], cwd=STUDIO_DIR, check=True)

    if not check_studio()["headless_browser"]:
        print("[env_config] Ensuring Remotion headless browser...", flush=True)
        subprocess.run([npx_exe(), "remotion", "browser", "ensure"], cwd=STUDIO_DIR, check=False)

    plug_src = _find_bundled_remotion_plugin()
    plug_dst = Path.home() / ".gemini" / "config" / "plugins" / "remotion"
    if plug_src.exists() and not check_remotion_plugin()["plugin_ok"]:
        agy = shutil.which("agy")
        installed = False
        if agy:
            res = subprocess.run([agy, "plugin", "install", str(plug_src)], check=False)
            installed = res.returncode == 0
        if not installed:
            plug_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(plug_src, plug_dst, dirs_exist_ok=True)

    skill_src = REEL_ROOT / "SKILL.md"
    skill_dst = Path.home() / ".gemini" / "config" / "skills" / "voice-reels-type-1" / "SKILL.md"
    if skill_src.exists():
        skill_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(skill_src, skill_dst)

    rep = verify_environment()
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Verify or bootstrap reels/voice_type_1 tools.")
    ap.add_argument("--bootstrap", action="store_true", help="Auto-install missing dependencies and plugins.")
    args = ap.parse_args()
    if args.bootstrap:
        raise SystemExit(run_bootstrap())
    report = verify_environment()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["ok"] else 1)

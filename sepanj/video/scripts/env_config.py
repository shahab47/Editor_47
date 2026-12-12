"""Portable Environment Auto-Discovery & Auto-Installer (`env_config.py`) for Sepanj Video.

Follows Editor_47's zero-hardcoded-path standard:
  - Discovers `python`, `ffmpeg`, `ffprobe`, `node`, `npm`, `npx`, `agy`, Remotion `node_modules`, and Chromium headless shell.
  - Default execution (`python sepanj/video/scripts/env_config.py`): fast read-only JSON health report (EXIT=0 if ready).
  - `--bootstrap` execution: automatically installs missing Python libraries (`psd-tools`, `pillow`, `numpy`), FFmpeg (`winget`/`brew`), `npm install`, `npx remotion browser ensure`, and installs the bundled `remotion` Antigravity plugin + `sepanj-video-editor` skill on any new machine!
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
VIDEO_ROOT = SCRIPTS_DIR.parent
STUDIO_DIR = VIDEO_ROOT / "studio"
ASSETS_DIR = VIDEO_ROOT / "assets"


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
    ff_dir = Path(ffmpeg_bin).parent
    probe_name = "ffprobe.exe" if sys.platform == "win32" else "ffprobe"
    sibling = ff_dir / probe_name
    if sibling.exists():
        return str(sibling)
    return probe_name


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
    req = {"psd_tools": "psd-tools", "PIL": "pillow", "numpy": "numpy"}
    missing = []
    for mod, pkg in req.items():
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(pkg)
    return {"ok": len(missing) == 0, "missing": missing}


def check_remotion_studio() -> dict:
    nm = STUDIO_DIR / "node_modules"
    bin_name = "remotion.cmd" if platform.system() == "Windows" else "remotion"
    has_cli = (nm / ".bin" / bin_name).exists()
    chrome_dir = nm / ".remotion" / "chrome-headless-shell"
    has_chrome = chrome_dir.exists() and any(chrome_dir.rglob("chrome-headless-shell*"))
    has_runtime = (STUDIO_DIR / "src" / "runtime" / "sepanj_config.json").exists()
    return {
        "studio_dir": str(STUDIO_DIR),
        "node_modules": has_cli,
        "headless_browser": has_chrome,
        "runtime_initialized": has_runtime,
        "ok": has_cli and has_chrome and has_runtime,
    }


def check_remotion_plugin() -> dict:
    target = Path.home() / ".gemini" / "config" / "plugins" / "remotion"
    installed = (target / "plugin.json").exists()
    agy = shutil.which("agy")
    if not installed and agy:
        try:
            out = subprocess.check_output([agy, "plugin", "list", "--json"], text=True, stderr=subprocess.DEVNULL)
            plugins = json.loads(out)
            installed = any(p.get("name") == "remotion" for p in plugins)
        except Exception:
            pass
    skill_target = Path.home() / ".gemini" / "config" / "skills" / "sepanj-video-editor" / "SKILL.md"
    return {
        "plugin_ok": installed,
        "skill_synced": skill_target.exists(),
        "bundled_source": str(ASSETS_DIR / "remotion-plugin"),
        "ok": installed,
    }


def verify_environment() -> dict:
    global FFMPEG, FFPROBE
    FFMPEG = find_ffmpeg()
    FFPROBE = find_ffprobe(FFMPEG)
    rep = {
        "platform": sys.platform,
        "python": {
            "path": sys.executable,
            "version": sys.version.split()[0],
            "ok": sys.version_info >= (3, 9),
        },
        "python_packages": check_python_packages(),
        "ffmpeg": probe_cmd(FFMPEG, "-version"),
        "ffprobe": probe_cmd(FFPROBE, "-version"),
        "node": probe_cmd("node", "--version"),
        "remotion_studio": check_remotion_studio(),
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
    print("[env_config] Running automated bootstrap for Sepanj Video...", flush=True)

    # 1. Runtime defaults + public shared stroke
    init_js = STUDIO_DIR / "scripts" / "init_runtime.cjs"
    if shutil.which("node") and init_js.exists():
        subprocess.run(["node", str(init_js)], cwd=STUDIO_DIR, check=False)

    # 2. Python packages
    py_chk = check_python_packages()
    if not py_chk["ok"]:
        print(f"[env_config] Installing Python packages: {py_chk['missing']}", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(SCRIPTS_DIR / "requirements.txt")], check=True)

    # 3. FFmpeg / FFprobe
    if not probe_cmd(FFMPEG, "-version")["ok"]:
        if platform.system() == "Windows" and shutil.which("winget"):
            print("[env_config] Installing FFmpeg via winget...", flush=True)
            subprocess.run(
                ["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--accept-source-agreements", "--accept-package-agreements"],
                check=False,
            )
        elif platform.system() == "Darwin" and shutil.which("brew"):
            print("[env_config] Installing FFmpeg via Homebrew...", flush=True)
            subprocess.run(["brew", "install", "ffmpeg"], check=False)

    # 4. Node modules & Remotion Chromium
    if not shutil.which("node") or not shutil.which(npm_exe()):
        print("[env_config] ERROR: Node.js (>=20) is missing. Please install Node.js LTS.", flush=True)
        return 1

    st = check_remotion_studio()
    if not st["node_modules"]:
        print("[env_config] Running npm install inside sepanj/video/studio/...", flush=True)
        subprocess.run([npm_exe(), "install"], cwd=STUDIO_DIR, check=True)

    if not check_remotion_studio()["headless_browser"]:
        print("[env_config] Ensuring Remotion headless browser...", flush=True)
        subprocess.run([npx_exe(), "remotion", "browser", "ensure"], cwd=STUDIO_DIR, check=False)

    # 5. Antigravity Remotion plugin + skill sync
    plug_src = ASSETS_DIR / "remotion-plugin"
    plug_dst = Path.home() / ".gemini" / "config" / "plugins" / "remotion"
    if plug_src.exists() and not check_remotion_plugin()["plugin_ok"]:
        agy = shutil.which("agy")
        installed = False
        if agy:
            print("[env_config] Installing bundled Remotion plugin via agy...", flush=True)
            res = subprocess.run([agy, "plugin", "install", str(plug_src)], check=False)
            installed = res.returncode == 0
        if not installed:
            plug_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(plug_src, plug_dst, dirs_exist_ok=True)
            print(f"[env_config] Synced Remotion plugin to {plug_dst}", flush=True)

    skill_src = VIDEO_ROOT / "SKILL.md"
    skill_dst = Path.home() / ".gemini" / "config" / "skills" / "sepanj-video-editor" / "SKILL.md"
    if skill_src.exists():
        skill_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(skill_src, skill_dst)

    rep = verify_environment()
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Verify or bootstrap Sepanj Video tools.")
    ap.add_argument("--bootstrap", action="store_true", help="Auto-install missing Node/Python/FFmpeg/Remotion plugin deps.")
    args = ap.parse_args()
    if args.bootstrap:
        raise SystemExit(run_bootstrap())
    report = verify_environment()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["ok"] else 1)

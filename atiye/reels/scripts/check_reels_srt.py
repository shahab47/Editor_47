"""
Module entrypoint for Atiye Online Instagram Reels (.srt) validation and safe path resolution.
Delegates core logic to `shared/scripts/srt_validator.py` so rules stay unified across Editor_47.
"""
import sys
from pathlib import Path

MODULE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = MODULE_DIR.parent.parent
SHARED_SCRIPTS = REPO_ROOT / "shared" / "scripts"

if str(SHARED_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SHARED_SCRIPTS))

import srt_validator  # noqa: E402


DEFAULT_PRESET = {
    "max_lines": 1,
    "max_words": 7,
    "max_chars": 42,
    "min_dur": 700,
    "max_dur": 4500,
    "section_tol": 150,
}


def main() -> int:
    """Apply Atiye Reels default flags if omitted and run the shared SRT validator."""
    argv = sys.argv[1:]
    has_mode = any(flag in argv for flag in ("--srt", "--resolve-output", "--selftest", "-h", "--help"))
    if not has_mode:
        argv = ["--help"]

    # Inject Reels presets unless explicitly overridden on the CLI.
    defaults = [
        ("--max-lines", str(DEFAULT_PRESET["max_lines"])),
        ("--max-words", str(DEFAULT_PRESET["max_words"])),
        ("--max-chars", str(DEFAULT_PRESET["max_chars"])),
        ("--min-dur", str(DEFAULT_PRESET["min_dur"])),
        ("--max-dur", str(DEFAULT_PRESET["max_dur"])),
        ("--section-tol", str(DEFAULT_PRESET["section_tol"])),
    ]
    if "--srt" in argv:
        for flag, value in defaults:
            if not any(arg == flag or arg.startswith(f"{flag}=") for arg in argv):
                argv.extend([flag, value])

    sys.argv = [sys.argv[0], *argv]
    return srt_validator.main()


if __name__ == "__main__":
    raise SystemExit(main())

"""Entrypoint for the `yt-dlp` package (runs the isolated runtime_local copy)."""

from pathlib import Path
import sys

PACKAGE_DIR = Path(__file__).resolve().parent
RUNTIME_DIR = PACKAGE_DIR / "runtime_local"
if RUNTIME_DIR.is_dir():
    sys.path.insert(0, str(RUNTIME_DIR))


def main() -> int:
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        print(
            "yt-dlp not installed. Run: python shared/scripts/pkg.py install yt-dlp",
            file=sys.stderr,
        )
        return 1
    from yt_dlp import main as yt_main

    return yt_main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())

"""Thin Single-Source-of-Truth shim -> `shared/scripts/music_analyzer.py` (Editor_47)."""
import os, runpy, sys

_SHARED = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "shared", "scripts"))
if _SHARED not in sys.path:
    sys.path.insert(0, _SHARED)

if __name__ == "__main__":
    runpy.run_path(os.path.join(_SHARED, "music_analyzer.py"), run_name="__main__")
else:
    from music_analyzer import *  # noqa: F401,F403

"""Thin Single-Source-of-Truth shim -> `shared/scripts/env_config.py` (Editor_47)."""
import os, runpy, sys

_SHARED = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "shared", "scripts"))
if _SHARED not in sys.path:
    sys.path.insert(0, _SHARED)

if __name__ == "__main__":
    runpy.run_path(os.path.join(_SHARED, "env_config.py"), run_name="__main__")
else:
    from env_config import *  # noqa: F401,F403

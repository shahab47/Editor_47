"""
Portable, durable project-state memory for every Editor_47 module (`project_state.py` v1.0).

Why this file exists:
  Re-deriving a project's structure (tracks, clips, music slots, guest segments) on every
  chat was the single largest waste of time and tokens in real editing sessions. This
  module stores that structure once, in a small git-tracked JSON file, and answers a single
  question in milliseconds: "is the project still exactly what the machine last recorded?"

Contract (see `shared/docs/project_state_protocol.md`):
  missing -> no usable state; ONE full snapshot is allowed.
  fresh   -> state matches the project byte-for-byte; NEVER re-derive structure.
  changed -> a human (or another tool) touched the project; run `project_diff.py diff`,
             record the delta, then continue.

Pure standard library only. UTF-8 everywhere. Atomic writes.
"""

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime

SCHEMA_VERSION = 1
STATE_FILENAME = "state.json"
MARKDOWN_FILENAME = "STATE.md"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------------------
# Paths & fingerprints
# ---------------------------------------------------------------------------

def file_sha256(path: str) -> str:
    """Return the hex SHA-256 of a file, read in 1 MiB chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def repo_root(start: str | None = None) -> str:
    """Walk up from `start` (or this file) until a folder containing `shared/scripts` is found."""
    cur = os.path.abspath(start or os.path.dirname(os.path.abspath(__file__)))
    while True:
        if os.path.isdir(os.path.join(cur, "shared", "scripts")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return os.path.abspath(start or os.path.dirname(os.path.abspath(__file__)))
        cur = parent


def state_dir(module_dir: str, episode: str) -> str:
    """Durable, git-tracked state folder for one episode: `<module>/docs/state/<episode>`."""
    return os.path.join(os.path.abspath(module_dir), "docs", "state", episode)


def state_path(module_dir: str, episode: str) -> str:
    return os.path.join(state_dir(module_dir, episode), STATE_FILENAME)


def markdown_path(module_dir: str, episode: str) -> str:
    return os.path.join(state_dir(module_dir, episode), MARKDOWN_FILENAME)


# ---------------------------------------------------------------------------
# Load / save
# ---------------------------------------------------------------------------

def new_state(skill: str, episode: str) -> dict:
    """Skeleton state document (schema v1). Callers fill `project` and `structure`."""
    return {
        "schema_version": SCHEMA_VERSION,
        "skill": skill,
        "episode": episode,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "project": {"path": None, "sha256": None, "size": None, "mtime": None},
        "structure": {},
        "last_ai_change": None,
        "last_human_change": None,
        "pending_review": False,
        "analysis_cache": {},
        "notes": [],
    }


def load_state(path: str) -> dict | None:
    """Load a state document. Returns None when missing, corrupt, or written by another schema."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        return None
    return data


def save_state(path: str, data: dict) -> str:
    """Write the state document atomically (tmp file + os.replace), UTF-8, indent=2."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return path


# ---------------------------------------------------------------------------
# Freshness contract
# ---------------------------------------------------------------------------

def check_state(state_path: str, project_path: str) -> dict:
    """Decide whether stored state may be trusted for `project_path`.

    Returns {"status": "missing"|"fresh"|"changed", "expected_sha256", "current_sha256"}.
    """
    state = load_state(state_path)
    if state is None:
        return {"status": "missing", "expected_sha256": None, "current_sha256": None}

    expected = (state.get("project") or {}).get("sha256")
    if not project_path or not os.path.exists(project_path):
        return {"status": "changed", "expected_sha256": expected, "current_sha256": None}

    current = file_sha256(project_path)
    status = "fresh" if expected and current == expected else "changed"
    return {"status": status, "expected_sha256": expected, "current_sha256": current}


# ---------------------------------------------------------------------------
# Change records
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def record_ai_change(state: dict, *, stage: str, tool: str, summary: str, sha256: str) -> dict:
    """Record a machine edit pass and re-point the state at the current project bytes."""
    state["last_ai_change"] = {
        "time": _now(),
        "stage": stage,
        "tool": tool,
        "summary": summary,
        "sha256_after": sha256,
        "sha256_before": (state.get("project") or {}).get("sha256"),
    }
    state.setdefault("project", {})["sha256"] = sha256
    return state


def record_human_change(state: dict, diff: dict) -> dict:
    """Record a human edit detected by `project_diff.py diff` (compact, readable summary)."""
    summary = dict((diff or {}).get("summary") or {})
    shift = (diff or {}).get("human_global_shift") or {}
    summary["shift_s"] = shift.get("shift_s")
    state["last_human_change"] = {
        "time": (diff or {}).get("generated_at") or _now(),
        "diff_file": (diff or {}).get("scraft_path"),
        "sha256": (diff or {}).get("scraft_sha256"),
        "summary": summary,
    }
    if (diff or {}).get("human_insert_changes"):
        state.setdefault("structure", {})["human_insert_changes"] = diff["human_insert_changes"]
    return state


# ---------------------------------------------------------------------------
# Human-readable mirror
# ---------------------------------------------------------------------------

def render_markdown(state: dict) -> str:
    """Render a short, human-readable `STATE.md` from the machine state."""
    skill = state.get("skill") or "-"
    episode = state.get("episode") or "-"
    project = state.get("project") or {}
    sha = (project.get("sha256") or "-")[:12]
    lines = [f"# وضعیت پروژه — {episode}", ""]
    lines.append(f"- **skill:** `{skill}`")
    lines.append(f"- **schema:** `{state.get('schema_version')}`")
    lines.append(f"- **project sha256:** `{sha}`")
    lines.append(f"- **generated:** {state.get('generated_at') or '-'}")

    ai = state.get("last_ai_change") or {}
    if ai:
        lines.append(f"- **آخرین تغییر ماشین:** `{ai.get('stage')}` — {ai.get('time')} ({ai.get('summary')})")
    else:
        lines.append("- **آخرین تغییر ماشین:** -")

    human = state.get("last_human_change") or {}
    if human:
        s = human.get("summary") or {}
        shift = s.get("shift_s")
        shift_txt = f"{shift:+.3f}s" if isinstance(shift, (int, float)) else "-"
        lines.append(
            "- **آخرین تغییر انسان:** "
            f"{human.get('time')} | شیفت سراسری: {shift_txt}"
            f" | برش دستی: {s.get('global_human_cuts_count', '-')}"
        )
    else:
        lines.append("- **آخرین تغییر انسان:** -")

    lines.append(f"- **pending review:** {'بله' if state.get('pending_review') else 'خیر'}")

    tracks = ((state.get("structure") or {}).get("tracks")) or []
    if tracks:
        lines.append("")
        lines.append("## ساختار")
        lines.append("")
        lines.append("| لاین | تعداد کلیپ |")
        lines.append("|---|---|")
        for tr in tracks:
            lines.append(f"| `{tr.get('name')}` | {tr.get('clip_count')} |")

    slots = ((state.get("structure") or {}).get("music_slots")) or []
    if slots:
        lines.append("")
        lines.append("## قطعات موسیقی")
        lines.append("")
        lines.append("| کلیپ | شروع | پایان | گین |")
        lines.append("|---|---|---|---|")
        for sl in slots:
            lines.append(
                f"| `{sl.get('name') or sl.get('clip_id')}` | {sl.get('start_s')}s "
                f"| {sl.get('end_s')}s | {sl.get('gain_db')} dB |"
            )

    notes = state.get("notes") or []
    if notes:
        lines.append("")
        lines.append("## یادداشت‌ها")
        for n in notes:
            lines.append(f"- {n}")

    lines.append("")
    return "\n".join(lines)


def write_markdown(state_path: str, state: dict) -> str:
    """Write `STATE.md` beside `state.json` and return its path."""
    out = os.path.join(os.path.dirname(os.path.abspath(state_path)), MARKDOWN_FILENAME)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(render_markdown(state))
    return out


# ---------------------------------------------------------------------------
# Selftest (no pytest, no fixtures on disk)
# ---------------------------------------------------------------------------

def _selftest() -> int:
    import shutil
    import tempfile

    tmp = tempfile.mkdtemp(prefix="pstate_selftest_")
    try:
        proj = os.path.join(tmp, "sepanj 6.scraft")
        with open(proj, "w", encoding="utf-8") as f:
            f.write('{"tracks": [], "sources": []}')
        st_dir = state_dir(tmp, "sepanj6")
        st_path = os.path.join(st_dir, STATE_FILENAME)
        assert check_state(st_path, proj)["status"] == "missing"

        st = new_state("sepanj-podcast", "sepanj6")
        st["project"] = {"path": os.path.abspath(proj), "sha256": file_sha256(proj)}
        save_state(st_path, st)
        assert check_state(st_path, proj)["status"] == "fresh"

        with open(proj, "a", encoding="utf-8") as f:
            f.write(" ")
        assert check_state(st_path, proj)["status"] == "changed"

        st2 = record_ai_change(st, stage="s1", tool="apply_edits.py", summary="demo",
                               sha256=file_sha256(proj))
        assert st2["last_ai_change"]["stage"] == "s1"
        st3 = record_human_change(st2, {"summary": {"global_human_cuts_count": 0},
                                       "human_global_shift": {"shift_s": -77.307}})
        assert st3["last_human_change"]["summary"]["shift_s"] == -77.307
        assert "sepanj6" in render_markdown(st3)

        with open(st_path, "w", encoding="utf-8") as f:
            f.write("{not json")
        assert load_state(st_path) is None
        assert check_state(st_path, proj)["status"] == "missing"

        old = os.path.join(st_dir, "old.json")
        save_state(old, {"schema_version": 99, "episode": "x"})
        assert load_state(old) is None
        print("PROJECT_STATE SELFTEST: OK (9 checks)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Editor_47 durable project-state memory")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true", help="Print STATUS: missing|fresh|changed")
    ap.add_argument("--markdown", action="store_true", help="Regenerate STATE.md from state.json")
    ap.add_argument("--module", default=None, help="Module directory, e.g. sepanj/podcast")
    ap.add_argument("--episode", default=None, help="Episode folder name, e.g. sepanj6")
    ap.add_argument("--project", default=None, help="Project file to fingerprint (.scraft, .psd, ...)")
    args = ap.parse_args(argv)

    if args.selftest:
        return _selftest()
    if not args.module or not args.episode:
        ap.print_help()
        return 2

    sp = state_path(args.module, args.episode)
    if args.check:
        res = check_state(sp, args.project or ((load_state(sp) or {}).get("project") or {}).get("path") or "")
        print(f"STATUS: {res['status']}")
        print(f"state: {sp}")
        print(f"expected_sha256: {res['expected_sha256']}")
        print(f"current_sha256:  {res['current_sha256']}")
        return 0
    if args.markdown:
        state = load_state(sp)
        if state is None:
            print(f"STATUS: missing ({sp})")
            return 1
        print(f"STATE_MD: {write_markdown(sp, state)}")
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())

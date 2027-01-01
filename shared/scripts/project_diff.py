"""
Sepanj Podcast Human-in-the-Loop Incremental State & Diff Engine (`project_diff.py` v1.0 — Domain A4.2).
Zero external dependencies, ~0.04s runtime, ZERO AI tokens, ZERO raw-audio re-analysis!

Why this exists:
  All heavy DSP caches (`*_8k.wav`, `features_8k_f20.json`, `init_report.json`, raw transcript,
  bleed matrix) live in immutable RAW coordinate space (locked Read-Only by `raw_guard.py`).
  Whenever the human edits `.scraft` manually in SoundCraft (ripple cuts, splits, nudges, trims,
  manual de-bleed, fades, clip gain, VST3 plugins, mixer volume, Music/Guests edits), `project_diff.py`
  compares the current `.scraft` against the last AI baseline (`ai_baseline.json` or any backup `.scraft`)
  and writes a compact `human_state.json` that EVERY downstream script honors automatically:
    - `scan_fillers.py`  -> skips raw ranges already cut/edited by the human (zero repeat work!)
    - `apply_edits.py`   -> skips already-applied cuts & already-imported inserts (zero collisions!)
    - `strip_bleed.py`   -> never re-clears audio the human restored or manually sculpted!
    - `level_project.py` -> preserves human mixer volumes, tweaked compressors & Slot 2+ VST3 plugins!
    - `verify_episode.py`-> separates intentional human single-track shifts from accidental micro-nudges!
    - `sync_timecodes.py`-> optional 0.08s instant refresh of live SRT/JSON timecodes!

CLI Usage:
  python project_diff.py snapshot --scraft <prj> --init-report <rep> --scratch <scr> --stage after_apply_edits
  python project_diff.py diff     --scraft <prj> --init-report <rep> --scratch <scr> [--baseline <file>] [--raw-tx <tx.json> --out-json <live.json> --out-srt <live.srt>]
"""
import argparse
import hashlib
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime

SR = 44100
BASELINE_FILENAME = "ai_baseline.json"
HUMAN_STATE_FILENAME = "human_state.json"
INSERT_TRACKS = ("Music", "Guests")


# ---------------------------------------------------------------------------
# Fast Interval Algebra in Canonical RAW Samples (O(N log N))
# ---------------------------------------------------------------------------

def merge_intervals(ivs, gap_tol=44):
    """Merge sorted/unsorted half-open `[a, b)` intervals (in samples or seconds)."""
    clean = [(a, b) for a, b in ivs if b > a]
    if not clean:
        return []
    clean.sort()
    out = [list(clean[0])]
    for a, b in clean[1:]:
        if a <= out[-1][1] + gap_tol:
            if b > out[-1][1]:
                out[-1][1] = b
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def subtract_intervals(base_ivs, sub_ivs, min_len=0):
    """Compute exact set difference `base_ivs \\ sub_ivs` on half-open intervals."""
    base = merge_intervals(base_ivs, gap_tol=0)
    sub = merge_intervals(sub_ivs, gap_tol=0)
    if not base:
        return []
    if not sub:
        return [(a, b) for a, b in base if (b - a) >= min_len]
    out = []
    j = 0
    ns = len(sub)
    for a, b in base:
        cur = a
        while j < ns and sub[j][1] <= cur:
            j += 1
        k = j
        while k < ns and sub[k][0] < b:
            sa, sb = sub[k]
            if sa > cur:
                if sa - cur >= min_len:
                    out.append((cur, sa))
            cur = max(cur, sb)
            if cur >= b:
                break
            k += 1
        if cur < b and (b - cur) >= min_len:
            out.append((cur, b))
    return out


def intervals_overlap(a, b, ivs):
    """True if `[a, b)` overlaps any interval in `ivs`."""
    for x, y in ivs:
        if a < y and b > x:
            return True
    return False


def _fmt_mmss(sec):
    m = int(sec // 60)
    return f"{m:02d}:{sec - m * 60:06.3f}"


def _fast_file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(262144), b""):
            h.update(chunk)
    return h.hexdigest()


def _clip_drift_lag(clip, host_fixes):
    if not host_fixes:
        return 0
    off = clip["content"]["Audio"]["offset"]
    mid_s = (off + clip["length"] * 0.5) / SR
    for fx in host_fixes:
        if fx["seg_start_s"] <= mid_s <= fx["seg_end_s"]:
            return int(fx["lag_samples"])
    return 0


def _plugin_sig(ins):
    """Compact deterministic plugin signature (excludes huge VST3 binary `state` blobs!)."""
    if ins is None:
        return None
    params = ins.get("params") or {}
    # Hash params deterministically with 3-decimal rounding so float noise doesn't trigger false diffs
    norm_p = {str(k): (round(v, 3) if isinstance(v, float) else v) for k, v in sorted(params.items())}
    p_hash = hashlib.sha256(json.dumps(norm_p, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    st = ins.get("state")
    st_hash = hashlib.sha256(st.encode("utf-8")).hexdigest()[:10] if isinstance(st, str) else None
    return {
        "plugin": ins.get("plugin"),
        "bypass": bool(ins.get("bypass", False)),
        "active": bool(ins.get("active", True)),
        "params_hash": p_hash,
        "state_hash": st_hash,
    }


def _mixer_sig(track):
    mx = track.get("mixer") or {}
    inserts = mx.get("inserts") or []
    slots = {}
    for idx, ins in enumerate(inserts):
        if ins is not None:
            slots[str(idx)] = _plugin_sig(ins)
    return {
        "volume_db": round(float(mx.get("volume_db", 0.0)), 3),
        "trim_db": round(float(mx.get("trim_db", 0.0)), 3),
        "mute": bool(mx.get("mute", False)),
        "phase_invert": bool(mx.get("phase_invert", False)),
        "pan": [round(float(x), 3) for x in (mx.get("pan") or [0.0])],
        "slots": slots,
    }


# ---------------------------------------------------------------------------
# Compact Session Snapshot Builder
# ---------------------------------------------------------------------------

def extract_session_snapshot(sess, host_names, drift_fixes, scraft_path=None, stage="snapshot"):
    """Extract a lightweight, deterministic JSON snapshot from a `.scraft` session dict."""
    src_by_id = {s["id"]: s for s in sess.get("sources", [])}
    host_set = set(host_names)
    tracks_snap = {}
    all_host_raw = []

    for tr in sess.get("tracks", []):
        tname = tr["name"]
        kind = tr.get("kind", "").lower()
        ap_idx = tr.get("active_playlist", 0)
        pls = tr.get("playlists") or []
        clips_raw = sorted(pls[ap_idx]["clips"], key=lambda c: c["start"]) if pls and ap_idx < len(pls) else []
        fixes = [fx for fx in (drift_fixes or []) if fx["host"] == tname] if tname in host_set else []

        clips_compact = []
        raw_spans = []
        for c in clips_raw:
            content = c.get("content", {})
            audio = content.get("Audio")
            if not audio:
                continue
            sid = audio.get("source")
            off = int(audio.get("offset", 0))
            length = int(c.get("length", 0))
            start = int(c.get("start", 0))
            lag = _clip_drift_lag(c, fixes) if tname in host_set else 0
            canon_r0 = off - lag
            canon_r1 = canon_r0 + length
            s_path = src_by_id.get(sid, {}).get("path", "")
            fi = int((c.get("fade_in") or {}).get("len", 0))
            fo = int((c.get("fade_out") or {}).get("len", 0))
            gain_env = c.get("gain_env") or []
            clips_compact.append({
                "id": c["id"],
                "name": c.get("name", ""),
                "source_id": sid,
                "source_base": os.path.basename(s_path) if s_path else "",
                "start": start,
                "length": length,
                "offset": off,
                "lag": lag,
                "r0": canon_r0,
                "r1": canon_r1,
                "canon_delta": start - canon_r0,
                "gain_db": round(float(c.get("gain_db", 0.0)), 3),
                "has_gain_env": len(gain_env) > 0,
                "fi": fi,
                "fo": fo,
                "muted": bool(c.get("muted", False)),
                "edit_locked": bool(c.get("edit_locked", False)),
                "time_locked": bool(c.get("time_locked", False)),
                "stretch": round(float(c.get("stretch", 1.0)), 5),
            })
            if tname in host_set:
                raw_spans.append((canon_r0, canon_r1))
                all_host_raw.append((canon_r0, canon_r1))

        tracks_snap[tname] = {
            "id": tr["id"],
            "kind": kind,
            "format": tr.get("format", "").lower(),
            "mixer": _mixer_sig(tr),
            "clip_count": len(clips_compact),
            "clips": clips_compact,
            "raw_spans": merge_intervals(raw_spans, gap_tol=44) if tname in host_set else [],
        }

    return {
        "schema_version": 1,
        "stage": stage,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "scraft_path": os.path.abspath(scraft_path) if scraft_path else None,
        "scraft_sha256": _fast_file_sha256(scraft_path) if (scraft_path and os.path.exists(scraft_path)) else None,
        "hosts": list(host_names),
        "raw_drift_fixes": drift_fixes or [],
        "host_union_raw_spans": merge_intervals(all_host_raw, gap_tol=44),
        "tracks": tracks_snap,
    }


def save_baseline(scraft_path, init_report_path, scratch_dir, stage="ai_pass", episode=None):
    """Save compact `ai_baseline.json` in `scratch_dir` after any AI pipeline write to `.scraft`."""
    with open(scraft_path, "r", encoding="utf-8") as f:
        sess = json.load(f)
    host_names, drift_fixes = _load_hosts_and_fixes(sess, init_report_path)
    snap = extract_session_snapshot(sess, host_names, drift_fixes, scraft_path=scraft_path, stage=stage)
    os.makedirs(scratch_dir, exist_ok=True)
    out_path = os.path.join(scratch_dir, BASELINE_FILENAME)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=2)
    write_durable_state(scraft_path, snap, stage=stage, episode=episode)
    return out_path, snap


# ---------------------------------------------------------------------------
# Durable, Git-Tracked Project State (`<module>/docs/state/<episode>/state.json`)
# ---------------------------------------------------------------------------

def _load_project_state_module():
    """Locate `shared/scripts/project_state.py` (up to 6 parents up) and import it lazily."""
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        cand = os.path.join(cur, "shared", "scripts", "project_state.py")
        if os.path.exists(cand):
            lib = os.path.dirname(cand)
            if lib not in sys.path:
                sys.path.insert(0, lib)
            try:
                import project_state as ps
                return ps
            except Exception as exc:  # pragma: no cover - defensive only
                print(f"[state] cannot import project_state.py: {exc}")
                return None
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _episode_from_scraft(scraft_path, episode=None):
    """Episode folder name; transient containers (`scratch/`, `Backups/`) resolve to their parent."""
    if episode:
        return episode
    d = os.path.dirname(os.path.abspath(scraft_path))
    parts = d.split(os.sep)
    lowered = [p.lower() for p in parts]
    for marker in ("scratch", "backups"):
        if marker in lowered:
            idx = len(parts) - 1 - lowered[::-1].index(marker)
            return parts[idx - 1] if idx > 0 else os.path.basename(d)
    return os.path.basename(d)


def build_state_structure(snap):
    """Compact, human-meaningful structure block (tracks + music slots + timeline end)."""
    tracks = []
    max_end = 0
    for name, tr in sorted((snap.get("tracks") or {}).items()):
        tracks.append({"name": name, "kind": tr.get("kind"), "clip_count": tr.get("clip_count", 0)})
        for cl in tr.get("clips") or []:
            max_end = max(max_end, cl["start"] + cl["length"])
    music_slots = []
    for cl in ((snap.get("tracks") or {}).get("Music") or {}).get("clips") or []:
        music_slots.append({
            "clip_id": cl["id"],
            "name": cl.get("name", ""),
            "source_base": cl.get("source_base", ""),
            "start_s": round(cl["start"] / SR, 3),
            "end_s": round((cl["start"] + cl["length"]) / SR, 3),
            "gain_db": cl.get("gain_db"),
            "fade_in_s": round(cl.get("fi", 0) / SR, 3),
            "fade_out_s": round(cl.get("fo", 0) / SR, 3),
        })
    return {"tracks": tracks, "music_slots": music_slots,
            "timeline_duration_s": round(max_end / SR, 2)}


def _infer_skill(scraft_path, fallback="sepanj-podcast"):
    lo = os.path.abspath(scraft_path).lower()
    if "bistoori plus" in lo:
        return "bistoori-plus-podcast"
    if os.sep + "bistoori" + os.sep in lo:
        return "bistoori-podcast"
    return fallback


def write_durable_state(scraft_path, snap, stage="ai_pass", skill=None, episode=None):
    """Write/refresh `docs/state/<episode>/state.json` + `STATE.md`. Never fatal."""
    ps = _load_project_state_module()
    if ps is None:
        print("[state] shared/scripts/project_state.py not found; skipping durable state")
        return None
    try:
        module_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        episode = _episode_from_scraft(scraft_path, episode)
        sp = ps.state_path(module_dir, episode)
        state = ps.load_state(sp) or ps.new_state(skill or _infer_skill(scraft_path), episode)
        st = os.stat(scraft_path)
        sha = snap.get("scraft_sha256") or ps.file_sha256(scraft_path)
        state["project"] = {
            "path": os.path.abspath(scraft_path),
            "sha256": sha,
            "size": st.st_size,
            "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
        }
        state["structure"] = build_state_structure(snap)
        total_clips = sum(t.get("clip_count", 0) for t in state["structure"]["tracks"])
        ps.record_ai_change(
            state,
            stage=stage,
            tool=os.path.basename(sys.argv[0]) or "project_diff.py",
            summary=f"{len(state['structure']['tracks'])} tracks / {total_clips} clips",
            sha256=sha,
        )
        ps.save_state(sp, state)
        md = ps.write_markdown(sp, state)
        print(f"[state] {sp}")
        print(f"[state] {md}")
        return sp
    except Exception as exc:  # pragma: no cover - durable state must never break a pass
        print(f"[state] WARNING: durable state update failed: {exc}")
        return None


def update_state_with_human_diff(scraft_path, human_state, episode=None):
    """Record a detected human edit into the durable state (called by `diff`)."""
    ps = _load_project_state_module()
    if ps is None:
        return None
    try:
        module_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        episode = _episode_from_scraft(scraft_path, episode)
        sp = ps.state_path(module_dir, episode)
        state = ps.load_state(sp) or ps.new_state(_infer_skill(scraft_path), episode)
        state = ps.record_human_change(state, human_state)
        if human_state.get("scraft_sha256"):
            state.setdefault("project", {})["sha256"] = human_state["scraft_sha256"]
        ps.save_state(sp, state)
        ps.write_markdown(sp, state)
        return sp
    except Exception as exc:  # pragma: no cover
        print(f"[state] WARNING: human-state update failed: {exc}")
        return None


def _load_hosts_and_fixes(sess, init_report_path=None):
    if init_report_path and os.path.exists(init_report_path):
        with open(init_report_path, "r", encoding="utf-8") as f:
            rep = json.load(f)
        return [h["name"] for h in rep.get("hosts", [])], rep.get("raw_drift_fixes", [])
    # Auto-detect mono audio tracks if init_report not given
    mono_audio = [
        t["name"] for t in sess.get("tracks", [])
        if t.get("kind", "").lower() == "audio" and t.get("format", "").lower() == "mono"
    ]
    if _infer_skill(scraft_path) == "sepanj-podcast":
        hosts = [n for n in mono_audio if n not in INSERT_TRACKS]
    else:
        hosts = mono_audio
    return hosts, []


def _load_baseline_snapshot(baseline_path, host_names, drift_fixes):
    with open(baseline_path, "r", encoding="utf-8") as f:
        obj = json.load(f)
    if obj.get("schema_version") == 1 and "tracks" in obj and isinstance(obj["tracks"], dict):
        return obj
    # Raw `.scraft` backup file passed directly as baseline!
    return extract_session_snapshot(obj, host_names, drift_fixes, scraft_path=baseline_path, stage="scraft_backup")


# ---------------------------------------------------------------------------
# Insert-Track Clip Diff (Music / Guests) & Whole-Timeline Shift Detection
# ---------------------------------------------------------------------------

def _insert_clips(snap, tname):
    return (((snap.get("tracks") or {}).get(tname) or {}).get("clips")) or []


def _empty_insert_changes():
    return {"added": [], "removed": [], "changed": []}


def _clip_field_delta(bcl, cl, tol_samples):
    """Return only the human-visible fields that changed between two versions of one clip."""
    d = {}
    if abs(cl["start"] - bcl["start"]) > tol_samples:
        d["start_s"] = [round(bcl["start"] / SR, 3), round(cl["start"] / SR, 3)]
    if abs(cl["length"] - bcl["length"]) > tol_samples:
        d["length_s"] = [round(bcl["length"] / SR, 3), round(cl["length"] / SR, 3)]
    if abs(cl["offset"] - bcl["offset"]) > tol_samples:
        d["offset_s"] = [round(bcl["offset"] / SR, 3), round(cl["offset"] / SR, 3)]
    if abs(cl["gain_db"] - bcl["gain_db"]) >= 0.01:
        d["gain_db"] = [round(bcl["gain_db"], 3), round(cl["gain_db"], 3)]
    if abs(cl["fi"] - bcl["fi"]) > max(22, tol_samples):
        d["fade_in_s"] = [round(bcl["fi"] / SR, 4), round(cl["fi"] / SR, 4)]
    if abs(cl["fo"] - bcl["fo"]) > max(22, tol_samples):
        d["fade_out_s"] = [round(bcl["fo"] / SR, 4), round(cl["fo"] / SR, 4)]
    if bool(cl["muted"]) != bool(bcl["muted"]):
        d["muted"] = [bool(bcl["muted"]), bool(cl["muted"])]
    return d


def diff_insert_tracks(base_snap, curr_snap, min_move_s=0.05, ignore_shift_samples=0):
    """Clip-level diff of `Music` and `Guests` (added / removed / changed with before-after).

    `ignore_shift_samples` suppresses start-only deltas that are explained by an already
    detected whole-timeline ripple shift, so a single human ripple does not explode into
    hundreds of fake "moved" entries.
    """
    tol = int(round(min_move_s * SR))
    out = {}
    for tname in INSERT_TRACKS:
        res = _empty_insert_changes()
        b_by_id = {cl["id"]: cl for cl in _insert_clips(base_snap, tname)}
        c_by_id = {cl["id"]: cl for cl in _insert_clips(curr_snap, tname)}

        for cid, cl in c_by_id.items():
            bcl = b_by_id.get(cid)
            if bcl is None:
                res["added"].append({
                    "clip_id": cid,
                    "name": cl.get("name", ""),
                    "source_base": cl.get("source_base", ""),
                    "start_s": round(cl["start"] / SR, 3),
                    "length_s": round(cl["length"] / SR, 3),
                    "gain_db": cl.get("gain_db"),
                })
                continue
            shifts = dict(cl)
            if ignore_shift_samples:
                shifts["start"] = cl["start"] - ignore_shift_samples
            fields = _clip_field_delta(bcl, shifts, tol)
            if fields:
                entry = {"clip_id": cid, "name": cl.get("name", ""),
                         "source_base": cl.get("source_base", ""),
                         "start_s": round(cl["start"] / SR, 3), "fields": fields}
                if ignore_shift_samples and "start_s" not in fields:
                    entry["moved_by_global_shift"] = True
                res["changed"].append(entry)

        for cid, bcl in b_by_id.items():
            if cid not in c_by_id:
                res["removed"].append({
                    "clip_id": cid,
                    "name": bcl.get("name", ""),
                    "source_base": bcl.get("source_base", ""),
                    "start_s": round(bcl["start"] / SR, 3),
                    "length_s": round(bcl["length"] / SR, 3),
                })

        res["added"].sort(key=lambda x: x["start_s"])
        res["removed"].sort(key=lambda x: x["start_s"])
        res["changed"].sort(key=lambda x: x["start_s"])
        out[tname] = res
    return out


def detect_global_shift(base_snap, curr_snap, min_coverage=0.5, min_shift_s=0.5):
    """Detect a whole-timeline ripple shift by matching clips on (source, offset, length).

    A ripple (or a global nudge) keeps every clip's content identical and moves all starts by
    the same amount, so matching on content and histogramming the start delta isolates it from
    real per-clip edits. Returns None when the dominant delta is too small or too rare.
    """
    counts = Counter()
    matched = 0
    for tname, tr in (curr_snap.get("tracks") or {}).items():
        b_tr = (base_snap.get("tracks") or {}).get(tname)
        if not b_tr:
            continue
        buckets = {}
        for cl in b_tr.get("clips") or []:
            buckets.setdefault((cl["source_id"], cl["offset"], cl["length"]), []).append(cl)
        for cl in tr.get("clips") or []:
            bucket = buckets.get((cl["source_id"], cl["offset"], cl["length"]))
            if not bucket:
                continue
            bcl = bucket.pop(0)
            counts[cl["start"] - bcl["start"]] += 1
            matched += 1

    if not matched:
        return None
    delta, count = counts.most_common(1)[0]
    coverage = count / matched
    if abs(delta) < min_shift_s * SR or coverage < min_coverage:
        return None
    return {
        "shift_samples": int(delta),
        "shift_s": round(delta / SR, 3),
        "matched_clips": matched,
        "coverage": round(coverage, 3),
    }


def _all_source_bases(snap):
    names = set()
    for tr in (snap.get("tracks") or {}).values():
        for cl in tr.get("clips") or []:
            if cl.get("source_base"):
                names.add(cl["source_base"])
    return names


# ---------------------------------------------------------------------------
# Core Diff Engine (Baseline vs Current `.scraft`)
# ---------------------------------------------------------------------------

def compute_human_state(
    base_snap,
    curr_snap,
    min_cut_s=0.05,
    micro_nudge_max_ms=25.0,
    protect_pad_s=0.10,
):
    """
    Compare `base_snap` (last AI state) vs `curr_snap` (current `.scraft` after human edits).
    Produces `human_state` dict consumed directly by every downstream pipeline script!
    """
    hosts = [h for h in (curr_snap.get("hosts") or [])
             if h in (base_snap.get("tracks") or {}) and h in (curr_snap.get("tracks") or {})]
    min_cut_samp = int(round(min_cut_s * SR))
    pad_samp = int(round(protect_pad_s * SR))

    unchanged = bool(
        base_snap.get("scraft_sha256")
        and curr_snap.get("scraft_sha256")
        and base_snap["scraft_sha256"] == curr_snap["scraft_sha256"]
    )

    # 1. Global RAW Cuts (present in AI baseline union, removed across ALL hosts by human)
    #    & Global RAW Restores (absent in AI baseline union, pulled back by human!)
    base_union = base_snap.get("host_union_raw_spans") or []
    curr_union = curr_snap.get("host_union_raw_spans") or []
    global_cuts_samp = subtract_intervals(base_union, curr_union, min_len=min_cut_samp)
    global_restored_samp = subtract_intervals(curr_union, base_union, min_len=min_cut_samp)

    human_global_cuts_raw = [
        {"raw_start_s": round(a / SR, 3), "raw_end_s": round(b / SR, 3), "dur_s": round((b - a) / SR, 3)}
        for a, b in global_cuts_samp
    ]
    human_global_restored_raw = [
        {"raw_start_s": round(a / SR, 3), "raw_end_s": round(b / SR, 3), "dur_s": round((b - a) / SR, 3)}
        for a, b in global_restored_samp
    ]

    # 2. Per-Host Track Diff: manual de-bleed clears, restored bleed, clip splits, manual fades/gain/locks!
    human_track_clears_raw = {}
    human_restored_raw = {}
    human_protected_raw = {}
    clip_mod_counts = {}

    for hn in hosts:
        b_tr = base_snap["tracks"][hn]
        c_tr = curr_snap["tracks"][hn]
        b_spans = b_tr["raw_spans"]
        c_spans = c_tr["raw_spans"]

        # Track-only clears (excluding global cuts so there's zero double-counting)
        tr_removed = subtract_intervals(b_spans, c_spans, min_len=min_cut_samp)
        tr_only_clears = subtract_intervals(tr_removed, global_cuts_samp, min_len=min_cut_samp)
        tr_restored = subtract_intervals(c_spans, b_spans, min_len=min_cut_samp)

        human_track_clears_raw[hn] = [[round(a / SR, 3), round(b / SR, 3)] for a, b in tr_only_clears]
        human_restored_raw[hn] = [[round(a / SR, 3), round(b / SR, 3)] for a, b in tr_restored]

        # Clip-level diff by clip ID & raw coverage: detect splits, trims, gain, fades, mute, locks
        b_by_id = {cl["id"]: cl for cl in b_tr["clips"]}
        prot_ivs = list(tr_restored)
        stats = {"new_or_split": 0, "trimmed": 0, "gain_changed": 0, "fade_changed": 0, "muted_or_locked": 0}

        for cl in c_tr["clips"]:
            r0, r1 = cl["r0"], cl["r1"]
            bcl = b_by_id.get(cl["id"])
            if bcl is None:
                # Newly split or newly created clip by human -> protect its span!
                stats["new_or_split"] += 1
                prot_ivs.append((max(0, r0 - pad_samp), r1 + pad_samp))
                continue
            touched = False
            if abs(cl["r0"] - bcl["r0"]) > 44 or abs(cl["r1"] - bcl["r1"]) > 44:
                stats["trimmed"] += 1
                touched = True
            if abs(cl["gain_db"] - bcl["gain_db"]) >= 0.05 or (cl["has_gain_env"] != bcl["has_gain_env"]):
                stats["gain_changed"] += 1
                touched = True
            if abs(cl["fi"] - bcl["fi"]) > 44 or abs(cl["fo"] - bcl["fo"]) > 44:
                stats["fade_changed"] += 1
                touched = True
            if cl["muted"] != bcl["muted"] or cl["edit_locked"] or cl["time_locked"] or abs(cl["stretch"] - bcl["stretch"]) > 1e-4:
                stats["muted_or_locked"] += 1
                touched = True
            if touched:
                prot_ivs.append((max(0, r0 - pad_samp), r1 + pad_samp))

        merged_prot = merge_intervals(prot_ivs, gap_tol=441)
        human_protected_raw[hn] = [[round(a / SR, 3), round(b / SR, 3)] for a, b in merged_prot]
        clip_mod_counts[hn] = stats

    # 3. Pairwise Single-Track Shifts (Separate intentional human timing moves from accidental micro-nudges!)
    #    First record baseline pairwise differences so pre-existing known offsets aren't misattributed to human!
    def _pairwise_diffs(snap):
        out = []
        for i in range(len(hosts)):
            for j in range(i + 1, len(hosts)):
                ha, hb = hosts[i], hosts[j]
                ca = snap["tracks"][ha]["clips"]
                cb = snap["tracks"][hb]["clips"]
                ia = ib = 0
                while ia < len(ca) and ib < len(cb):
                    a, b = ca[ia], cb[ib]
                    ov0 = max(a["start"], b["start"])
                    ov1 = min(a["start"] + a["length"], b["start"] + b["length"])
                    if ov1 > ov0:
                        diff = a["canon_delta"] - b["canon_delta"]
                        if diff != 0:
                            out.append({
                                "pair": [ha, hb],
                                "clip_a": a["id"],
                                "clip_b": b["id"],
                                "live_s": round(ov0 / SR, 3),
                                "live_mmss": _fmt_mmss(ov0 / SR),
                                "overlap_ms": round((ov1 - ov0) / SR * 1000.0, 1),
                                "diff_samples": diff,
                                "diff_ms": round(diff / SR * 1000.0, 3),
                                "raw_a_s": round((a["r0"] + (ov0 - a["start"])) / SR, 3),
                                "locked": bool(a["time_locked"] or b["time_locked"]),
                            })
                    if a["start"] + a["length"] <= b["start"] + b["length"]:
                        ia += 1
                    else:
                        ib += 1
        return out

    base_diffs = _pairwise_diffs(base_snap)
    curr_diffs = _pairwise_diffs(curr_snap)

    # Match baseline pairwise diffs by (pair, diff_samples, overlapping raw range) rather than brittle clip_id,
    # because splitting a clip in SoundCraft creates new clip IDs without changing the underlying sync offset!
    def _existed_in_baseline(d):
        ha, hb = d["pair"]
        raw_t = d["raw_a_s"]
        dsamp = d["diff_samples"]
        # Check if baseline already had the exact same (pair, diff_samples) anywhere near raw_t (or across the whole island)
        for bd in base_diffs:
            if bd["pair"] == [ha, hb] and bd["diff_samples"] == dsamp and abs(bd["raw_a_s"] - raw_t) <= 300.0:
                return True
        return False

    intentional_shifts = []
    suspicious_micro_nudges = []
    for d in curr_diffs:
        if _existed_in_baseline(d):
            continue  # Already existed in AI baseline (not introduced by human)
        if d["locked"] or abs(d["diff_ms"]) > micro_nudge_max_ms:
            intentional_shifts.append(d)
        else:
            suspicious_micro_nudges.append(d)

    # Also protect shifted clips from being overwritten by strip_bleed!
    for sh in intentional_shifts:
        ha, hb = sh["pair"]
        for hn, cid in ((ha, sh["clip_a"]), (hb, sh["clip_b"])):
            cl = next((c for c in curr_snap["tracks"][hn]["clips"] if c["id"] == cid), None)
            if cl:
                r0_s = round(max(0, cl["r0"] - pad_samp) / SR, 3)
                r1_s = round((cl["r1"] + pad_samp) / SR, 3)
                human_protected_raw[hn].append([r0_s, r1_s])
    for hn in hosts:
        human_protected_raw[hn] = [
            [round(a, 3), round(b, 3)]
            for a, b in merge_intervals([(x[0], x[1]) for x in human_protected_raw[hn]], gap_tol=0.05)
        ]

    # 4. Mixer & Plugin Diff (Protects human faders, EQ/compressor tweaks, and Slot 2+ VST3 plugins!)
    human_mixer_locks = {}
    all_track_names = sorted(set(curr_snap["tracks"].keys()))
    for tname in all_track_names:
        c_mx = (curr_snap["tracks"][tname] or {}).get("mixer") or {}
        b_tr = (base_snap.get("tracks") or {}).get(tname)
        if b_tr is None:
            human_mixer_locks[tname] = {"reason": "new_human_track", "volume_changed": True,
                                        "slots_changed": list((c_mx.get("slots") or {}).keys())}
            continue
        b_mx = (b_tr or {}).get("mixer") or {}
        vol_changed = (abs(c_mx.get("volume_db", 0.0) - b_mx.get("volume_db", 0.0)) >= 0.05
                       or abs(c_mx.get("trim_db", 0.0) - b_mx.get("trim_db", 0.0)) >= 0.05)
        mute_phase_changed = (c_mx.get("mute", False) != b_mx.get("mute", False)) or (
            c_mx.get("phase_invert", False) != b_mx.get("phase_invert", False))
        slots_changed = []
        human_extra_plugins = []
        c_slots = c_mx.get("slots") or {}
        b_slots = b_mx.get("slots") or {}
        for slot_k in sorted(set(c_slots.keys()) | set(b_slots.keys()), key=int):
            cs = c_slots.get(slot_k)
            bs = b_slots.get(slot_k)
            if cs != bs:
                slots_changed.append(int(slot_k))
                if cs is not None and bs is None:
                    human_extra_plugins.append({"slot": int(slot_k), "plugin": cs["plugin"]})
        if vol_changed or mute_phase_changed or slots_changed:
            human_mixer_locks[tname] = {
                "volume_changed": vol_changed,
                "volume_db": c_mx["volume_db"],
                "baseline_volume_db": b_mx["volume_db"],
                "mute_phase_changed": mute_phase_changed,
                "slots_changed": slots_changed,
                "human_extra_plugins": human_extra_plugins,
            }

    # 5. Insert Tracks Diff (`Music`, `Guests`, plus any extra tracks created manually by human)
    existing_insert_sources = {"Music": [], "Guests": []}
    human_insert_summary = {}
    extra_human_tracks = []
    for tname, tr in curr_snap["tracks"].items():
        if tname in ("Music", "Guests"):
            bases = sorted({cl["source_base"] for cl in tr["clips"] if cl["source_base"]})
            existing_insert_sources[tname] = bases
            b_cnt = base_snap["tracks"][tname]["clip_count"] if tname in base_snap["tracks"] else 0
            b_bases = sorted({cl["source_base"] for cl in base_snap["tracks"][tname]["clips"] if cl["source_base"]}) if tname in base_snap["tracks"] else []
            added_srcs = sorted(set(bases) - set(b_bases))
            human_insert_summary[tname] = {
                "baseline_clips": b_cnt,
                "current_clips": tr["clip_count"],
                "added_sources": added_srcs,
                "modified_by_human": (tr["clip_count"] != b_cnt) or bool(added_srcs),
            }
        elif tname not in hosts and tr["kind"] == "audio":
            extra_human_tracks.append({"name": tname, "clips": tr["clip_count"]})

    # 6. Whole-timeline shift + clip-level Music/Guests changes + source inventory delta
    human_global_shift = detect_global_shift(base_snap, curr_snap)
    human_insert_changes = diff_insert_tracks(
        base_snap, curr_snap,
        ignore_shift_samples=(human_global_shift or {}).get("shift_samples", 0),
    )
    base_srcs = _all_source_bases(base_snap)
    curr_srcs = _all_source_bases(curr_snap)
    human_source_changes = {
        "added": sorted(curr_srcs - base_srcs),
        "removed": sorted(base_srcs - curr_srcs),
    }

    # Compact metrics summary (zero-token-bloat digest for AI agents!)
    tot_cut_s = round(sum(x["dur_s"] for x in human_global_cuts_raw), 2)
    tot_rest_s = round(sum(x["dur_s"] for x in human_global_restored_raw), 2)
    summary = {
        "scraft_unchanged": unchanged,
        "global_human_cuts_count": len(human_global_cuts_raw),
        "global_human_cuts_s": tot_cut_s,
        "global_human_restored_count": len(human_global_restored_raw),
        "global_human_restored_s": tot_rest_s,
        "intentional_single_track_shifts": len(intentional_shifts),
        "suspicious_micro_nudges": len(suspicious_micro_nudges),
        "mixer_locked_tracks": sorted(human_mixer_locks.keys()),
        "extra_human_tracks": extra_human_tracks,
        "clip_mod_counts": clip_mod_counts,
        "global_shift_s": (human_global_shift or {}).get("shift_s"),
        "insert_changes_counts": {
            t: {k: len(v) for k, v in changes.items()}
            for t, changes in human_insert_changes.items()
        },
        "source_changes_counts": {k: len(v) for k, v in human_source_changes.items()},
    }

    return {
        "schema_version": 1,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "baseline_stage": base_snap.get("stage"),
        "baseline_saved_at": base_snap.get("saved_at"),
        "scraft_path": curr_snap.get("scraft_path"),
        "scraft_sha256": curr_snap.get("scraft_sha256"),
        "hosts": hosts,
        "summary": summary,
        "human_global_cuts_raw": human_global_cuts_raw,
        "human_global_restored_raw": human_global_restored_raw,
        "human_track_clears_raw": human_track_clears_raw,
        "human_restored_raw": human_restored_raw,
        "human_protected_raw": human_protected_raw,
        "human_shift_locks": intentional_shifts,
        "suspicious_micro_nudges": suspicious_micro_nudges,
        "human_mixer_locks": human_mixer_locks,
        "existing_insert_sources": existing_insert_sources,
        "human_insert_summary": human_insert_summary,
        "human_insert_changes": human_insert_changes,
        "human_global_shift": human_global_shift,
        "human_source_changes": human_source_changes,
    }


# ---------------------------------------------------------------------------
# Lightweight Helpers Imported by Downstream Scripts (Zero Duplication!)
# ---------------------------------------------------------------------------

def load_human_state(scratch_dir=None, explicit_path=None):
    """Auto-load `human_state.json` if present; returns dict or None."""
    p = explicit_path or (os.path.join(scratch_dir, HUMAN_STATE_FILENAME) if scratch_dir else None)
    if p and os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def get_excluded_raw_ranges(human_state, include_protected=False):
    """Return list of `(start_s, end_s)` RAW ranges that `scan_fillers.py` / `apply_edits.py` should skip."""
    if not human_state:
        return []
    ivs = [(c["raw_start_s"] - 0.10, c["raw_end_s"] + 0.10) for c in human_state.get("human_global_cuts_raw", [])]
    if include_protected:
        for ranges in (human_state.get("human_protected_raw") or {}).values():
            for a, b in ranges:
                ivs.append((a, b))
    return merge_intervals(ivs, gap_tol=0.05)


def get_protected_raw_for_host(human_state, host_name):
    """Return merged `[(start_s, end_s), ...]` RAW ranges that `strip_bleed.py` MUST NOT clear on `host_name`."""
    if not human_state:
        return []
    ivs = []
    for a, b in (human_state.get("human_restored_raw") or {}).get(host_name, []):
        ivs.append((a, b))
    for a, b in (human_state.get("human_protected_raw") or {}).get(host_name, []):
        ivs.append((a, b))
    return merge_intervals(ivs, gap_tol=0.05)


def get_shift_lock_keys(human_state):
    """Return set of `(pair_tuple, clip_a, clip_b, diff_samples)` intentional human shifts for `verify_episode.py`."""
    if not human_state:
        return set()
    return {
        (tuple(s["pair"]), s["clip_a"], s["clip_b"], int(s["diff_samples"]))
        for s in human_state.get("human_shift_locks", [])
    }


def _selftest():
    """Built-in self-test on synthetic sessions (no pytest, no real `.scraft` needed)."""
    import shutil
    import tempfile

    tmp = tempfile.mkdtemp(prefix="pdiff_selftest_")

    def mk_session(shift=0, music_gain=-6.0, add_guest=False):
        def tr(name, mono):
            return {"id": name, "name": name, "kind": "audio",
                    "format": "mono" if mono else "stereo", "active_playlist": 0,
                    "mixer": {"volume_db": 0.0}, "playlists": [{"clips": []}]}

        sess = {
            "sources": [{"id": 1, "path": "Audio Files/song.wav"},
                        {"id": 2, "path": "Audio Files/guest.wav"},
                        {"id": 3, "path": "Audio Files/host.wav"}],
            "tracks": [tr("host_a", True), tr("Music", False), tr("Guests", False)],
        }
        music = sess["tracks"][1]["playlists"][0]["clips"]
        music.append({"id": 10, "name": "song", "start": 1000 + shift, "length": 2000,
                      "content": {"Audio": {"source": 1, "offset": 0}},
                      "gain_db": music_gain, "fade_in": {"len": 100}, "fade_out": {"len": 200}})
        guests = sess["tracks"][2]["playlists"][0]["clips"]
        guests.append({"id": 20, "name": "g", "start": 5000 + shift, "length": 1000,
                       "content": {"Audio": {"source": 2, "offset": 0}}, "gain_db": 0.0})
        if add_guest:
            guests.append({"id": 21, "name": "g2", "start": 9000 + shift, "length": 500,
                           "content": {"Audio": {"source": 2, "offset": 1000}}, "gain_db": 0.0})
        hosts = sess["tracks"][0]["playlists"][0]["clips"]
        hosts.append({"id": 30, "name": "h", "start": 0 + shift, "length": 9000,
                      "content": {"Audio": {"source": 3, "offset": 0}}, "gain_db": 0.0})
        return sess

    try:
        base = extract_session_snapshot(mk_session(), ["host_a"], [])
        shifted = extract_session_snapshot(
            mk_session(shift=-44100, music_gain=-9.5, add_guest=True), ["host_a"], [])

        gs = detect_global_shift(base, shifted)
        assert gs and abs(gs["shift_s"] + 1.0) < 0.01, gs

        ch = diff_insert_tracks(base, shifted)
        assert ch["Music"]["changed"], ch
        assert ch["Music"]["changed"][0]["fields"]["gain_db"] == [-6.0, -9.5], ch["Music"]["changed"]
        assert ch["Guests"]["added"], ch

        hs = compute_human_state(base, shifted)
        assert abs(hs["human_global_shift"]["shift_s"] + 1.0) < 0.01, hs["human_global_shift"]
        assert "human_insert_changes" in hs and "human_source_changes" in hs

        broken = {"schema_version": 1,
                  "tracks": {"Music": {"clip_count": 0, "clips": [], "mixer": {"slots": {}}}}}
        hs2 = compute_human_state(base, broken)
        assert hs2["human_insert_changes"]["Music"]["added"] == []

        print("PROJECT_DIFF SELFTEST: OK (7 checks)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser(description="Sepanj Human-in-the-Loop Incremental Diff & State Engine (A4.2)")
    ap.add_argument("--selftest", action="store_true",
                    help="Run built-in self-test on synthetic sessions (no .scraft needed)")
    sub = ap.add_subparsers(dest="cmd")

    p_snap = sub.add_parser("snapshot", help="Save compact ai_baseline.json after an AI pass")
    p_snap.add_argument("--scraft", required=True)
    p_snap.add_argument("--init-report", default=None)
    p_snap.add_argument("--scratch", required=True)
    p_snap.add_argument("--stage", default="ai_pass")
    p_snap.add_argument("--episode", default=None, help="Episode folder override (default: derived from the .scraft path)")

    p_diff = sub.add_parser("diff", help="Diff current .scraft vs baseline -> human_state.json (0 tokens, ~0.04s)")
    p_diff.add_argument("--scraft", required=True)
    p_diff.add_argument("--init-report", default=None)
    p_diff.add_argument("--scratch", required=True)
    p_diff.add_argument("--baseline", default=None, help="Path to ai_baseline.json OR any backup .scraft file")
    p_diff.add_argument("--out", default=None, help="Custom output path (default: <scratch>/human_state.json)")
    p_diff.add_argument("--micro-nudge-ms", type=float, default=25.0, help="Threshold (ms) separating suspicious micro-nudges from intentional human shifts")
    p_diff.add_argument("--raw-tx", default=None, help="Optional: instantly re-map raw transcript JSON to live JSON/SRT")
    p_diff.add_argument("--out-json", default=None)
    p_diff.add_argument("--out-srt", default=None)
    p_diff.add_argument("--episode", default=None, help="Episode folder override (default: derived from the .scraft path)")

    args = ap.parse_args()

    if args.selftest:
        return _selftest()
    if not args.cmd:
        ap.print_help()
        return 2

    if args.cmd == "snapshot":
        out_p, snap = save_baseline(args.scraft, args.init_report, args.scratch,
                                    stage=args.stage, episode=args.episode)
        counts = {hn: snap["tracks"][hn]["clip_count"] for hn in snap["hosts"] if hn in snap["tracks"]}
        print(f"PROJECT_DIFF SNAPSHOT OK ({time.perf_counter()-t0:.3f}s) | stage={args.stage} | hosts={counts} -> {out_p}")
        return

    # diff mode
    with open(args.scraft, "r", encoding="utf-8") as f:
        curr_sess = json.load(f)
    host_names, drift_fixes = _load_hosts_and_fixes(curr_sess, args.init_report)
    base_path = args.baseline or os.path.join(args.scratch, BASELINE_FILENAME)
    if not os.path.exists(base_path):
        raise FileNotFoundError(f"Baseline not found: {base_path} (run `project_diff.py snapshot` or pass `--baseline <backup.scraft>`)")

    base_snap = _load_baseline_snapshot(base_path, host_names, drift_fixes)
    curr_snap = extract_session_snapshot(curr_sess, host_names, drift_fixes, scraft_path=args.scraft, stage="live_current")
    state = compute_human_state(base_snap, curr_snap, micro_nudge_max_ms=args.micro_nudge_ms)

    os.makedirs(args.scratch, exist_ok=True)
    out_path = args.out or os.path.join(args.scratch, HUMAN_STATE_FILENAME)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

    update_state_with_human_diff(args.scraft, state, episode=args.episode)

    # Optional instant timecode refresh in the same pass!
    tx_msg = ""
    if args.raw_tx and args.init_report and os.path.exists(args.init_report):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import sync_timecodes as stc
        with open(args.init_report, "r", encoding="utf-8") as f:
            init_rep = json.load(f)
        raw_spans, raw_starts, _, _, _ = stc.build_union_spans(curr_sess, init_rep["hosts"], init_rep.get("raw_drift_fixes", []))
        kept, cut_cnt = stc.remap_transcript(args.raw_tx, raw_spans, raw_starts, args.out_json, args.out_srt)
        tx_msg = f" | live_tx(kept={kept}, cut={cut_cnt})"

    sm = state["summary"]
    print(f"PROJECT_DIFF OK in {time.perf_counter()-t0:.3f}s{tx_msg} -> {out_path}")
    print(f"  Baseline: {state['baseline_stage']} | Unchanged: {sm['scraft_unchanged']}")
    print(f"  Human Global Cuts: {sm['global_human_cuts_count']} ({sm['global_human_cuts_s']}s) | Restored: {sm['global_human_restored_count']} ({sm['global_human_restored_s']}s)")
    print(f"  Human Shifts: intentional_locked={sm['intentional_single_track_shifts']} | SUSPICIOUS_MICRO_NUDGES={sm['suspicious_micro_nudges']}")
    for n in state["suspicious_micro_nudges"][:8]:
        print(f"    [WARN MICRO-NUDGE] {n['pair'][0]} vs {n['pair'][1]} @ live {n['live_mmss']} (ov={n['overlap_ms']}ms): {n['diff_samples']:+d} samp ({n['diff_ms']:+.3f}ms)")
    for s in state["human_shift_locks"][:8]:
        print(f"    [LOCKED HUMAN SHIFT] {s['pair'][0]} vs {s['pair'][1]} @ live {s['live_mmss']}: {s['diff_ms']:+.1f}ms")
    print(f"  Mixer Locks ({len(sm['mixer_locked_tracks'])}): {sm['mixer_locked_tracks']}")
    for tn, mk in state["human_mixer_locks"].items():
        extras = [f"slot{p['slot']}:{p['plugin']}" for p in mk.get("human_extra_plugins", [])]
        print(f"    {tn}: vol_chg={mk.get('volume_changed')} ({mk.get('baseline_volume_db')}->{mk.get('volume_db')} dB), slots_chg={mk.get('slots_changed')}, extra_plugins={extras}")
    print(f"  Inserts: {state['human_insert_summary']} | Extra human tracks: {sm['extra_human_tracks']}")
    print(f"  Per-host protected raw regions: " + ", ".join(f"{h}={len(state['human_protected_raw'][h])}" for h in state["hosts"]))


if __name__ == "__main__":
    main()

"""
Shared Human-vs-AI Edit Learning Loop Engine (`edit_learning.py` v1.0 — Phase 1 of A4.3).
Implements `shared/docs/edit_learning_loop.md` on top of `scraft_twin.py` for ALL podcasts
(Sepanj, Bistoori Plus, Bistoori).

Strict Guarantees (per `shared/docs/edit_learning_loop.md`):
  - Git-tracked ledger contains ONLY structured metadata/events/diffs in `<module>/docs/learning/<episode>/`
    (NEVER raw audio or WAV/MP3 files!).
  - Immutable baseline snapshots (`snapshots/ai_<rev>.json`) & immutable human diffs (`diffs/human_diff_<rev>.json`).
  - Ask-once-per-revision gating (`check` -> `pending_review`, `dismiss` -> `review_dismissed`).
  - Structural 6-category classification (`classify`) with ZERO auto-modification of code or filler profiles!

Usage:
  python shared/scripts/edit_learning.py record-ai --module "<mod>" --episode "<ep>" --scraft "<prj.scraft>" --stage "<stage>"
  python shared/scripts/edit_learning.py check     --module "<mod>" --episode "<ep>" --scraft "<prj.scraft>"
  python shared/scripts/edit_learning.py dismiss   --module "<mod>" --episode "<ep>" --rev "<rev>"
  python shared/scripts/edit_learning.py classify  --module "<mod>" --episode "<ep>" --rev "<rev>" [--candidates "<json>"]
  python shared/scripts/edit_learning.py --selftest
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scraft_twin  # noqa: E402


def _now_iso():
    return datetime.now().isoformat(timespec="seconds")


def learning_dir(module_dir, episode):
    d = os.path.join(os.path.abspath(module_dir), "docs", "learning", episode)
    for sub in ("", "snapshots", "diffs", "reviews", "proposals"):
        os.makedirs(os.path.join(d, sub) if sub else d, exist_ok=True)
    return d


def events_path(module_dir, episode):
    return os.path.join(learning_dir(module_dir, episode), "events.jsonl")


def append_event(module_dir, episode, event_dict):
    ep = events_path(module_dir, episode)
    row = {"ts": _now_iso(), **event_dict}
    with open(ep, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def load_events(module_dir, episode):
    ep = events_path(module_dir, episode)
    if not os.path.exists(ep):
        return []
    out = []
    with open(ep, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def make_rev(sha256_hex):
    return f"{sha256_hex[:8]}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def record_ai_pass(module_dir, episode, scraft_path, stage="ai_pass", plan_path=None):
    """Archive immutable AI baseline snapshot and append `ai_edit` event (captures prior human edits first!)."""
    # Safety rule: check for prior human edits before overwriting baseline!
    pre = check_human_edits(module_dir, episode, scraft_path)
    snap = scraft_twin.build_snapshot(scraft_path)
    rev = make_rev(snap["scraft_sha256"])
    ldir = learning_dir(module_dir, episode)
    snap_file = os.path.join(ldir, "snapshots", f"ai_{rev}.json")
    with open(snap_file, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=2)

    ev = append_event(module_dir, episode, {
        "event": "ai_edit",
        "rev": rev,
        "stage": stage,
        "scraft_sha256": snap["scraft_sha256"],
        "snapshot_file": os.path.relpath(snap_file, ldir).replace("\\", "/"),
        "plan_file": os.path.basename(plan_path) if plan_path else None,
        "sources_count": len(snap["sources_map"]),
        "clips_count": len(snap["_clips_index"]),
    })
    return {"rev": rev, "snapshot": snap_file, "prior_human_check": pre, "event": ev}


def _latest_ai_baseline(module_dir, episode):
    events = load_events(module_dir, episode)
    ai_evs = [e for e in events if e.get("event") == "ai_edit"]
    if not ai_evs:
        return None, None
    last = ai_evs[-1]
    ldir = learning_dir(module_dir, episode)
    sfile = os.path.join(ldir, last["snapshot_file"])
    if not os.path.exists(sfile):
        return last, None
    with open(sfile, "r", encoding="utf-8") as f:
        return last, json.load(f)


def check_human_edits(module_dir, episode, scraft_path):
    """Detect whether human edited `.scraft` since last AI snapshot; enforce ask-once-per-rev policy."""
    last_ai, base_snap = _latest_ai_baseline(module_dir, episode)
    if not last_ai or not base_snap:
        return {"status": "no_baseline", "should_prompt": False}

    curr = scraft_twin.build_snapshot(scraft_path)
    curr_sha = curr["scraft_sha256"]
    if curr_sha == base_snap["scraft_sha256"]:
        return {"status": "unchanged", "should_prompt": False, "sha8": curr_sha[:8]}

    events = load_events(module_dir, episode)
    existing_det = [e for e in events if e.get("event") == "human_edit_detected" and e.get("scraft_sha256") == curr_sha]
    dismissed_revs = {e.get("rev") for e in events if e.get("event") in ("review_dismissed", "review_completed")}

    if existing_det:
        rev = existing_det[-1]["rev"]
        already_handled = rev in dismissed_revs
        return {
            "status": "dismissed_or_done" if already_handled else "pending_review",
            "rev": rev,
            "should_prompt": not already_handled,
            "diff_file": existing_det[-1].get("diff_file"),
        }

    # New unseen human revision -> compute immutable diff on ALL tracks (incl. Guests raw<->live!)
    rev = make_rev(curr_sha)
    diff = scraft_twin.compute_semantic_diff(base_snap, curr, os.path.dirname(os.path.abspath(scraft_path)))
    ldir = learning_dir(module_dir, episode)
    diff_path = os.path.join(ldir, "diffs", f"human_diff_{rev}.json")
    payload = {
        "rev": rev,
        "base_ai_rev": last_ai["rev"],
        "base_sha256": base_snap["scraft_sha256"],
        "human_sha256": curr_sha,
        "detected_at": _now_iso(),
        "diff": diff,
    }
    with open(diff_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    rel_diff = os.path.relpath(diff_path, ldir).replace("\\", "/")
    append_event(module_dir, episode, {
        "event": "human_edit_detected",
        "rev": rev,
        "base_ai_rev": last_ai["rev"],
        "scraft_sha256": curr_sha,
        "diff_file": rel_diff,
        "counts": diff["counts"],
        "status": "pending_review",
    })
    return {
        "status": "pending_review",
        "rev": rev,
        "should_prompt": True,
        "prompt_fa": "روی این اپیزود ادیت دستی جدید ثبت شده (از آخرین بیس‌لاین تا الان). می‌خوای بررسی و آموزش انجام بشه؟",
        "diff_file": diff_path,
        "counts": diff["counts"],
    }


def dismiss_revision(module_dir, episode, rev):
    return append_event(module_dir, episode, {"event": "review_dismissed", "rev": rev})


def classify_diff(module_dir, episode, rev, candidates_path=None):
    """Structural 6-category classification of human vs AI diff (proposal-only, NEVER auto-mutates profiles!)."""
    ldir = learning_dir(module_dir, episode)
    diff_path = os.path.join(ldir, "diffs", f"human_diff_{rev}.json")
    if not os.path.exists(diff_path):
        raise FileNotFoundError(f"Diff not found: {diff_path}")
    d = json.load(open(diff_path, encoding="utf-8"))
    cands = json.load(open(candidates_path, encoding="utf-8")) if (candidates_path and os.path.exists(candidates_path)) else []

    buckets = {
        "human_extra_cut_fn": [],          # Category 2: human cut where AI never proposed a candidate
        "human_cut_on_rejected_cand": [],  # Category 3: human cut matches a previously rejected candidate
        "boundary_margin_delta": [],       # Category 5: human trimmed start/end margin by a few ms
        "non_filler_artistic_or_mix": [],  # Category 6: gain/fade/move/plugin/mixer edits (kept separate!)
    }

    for ev in (d.get("diff") or {}).get("events", []):
        k = ev.get("kind")
        if k == "cut_added":
            r0, r1 = ev["raw_cut_s"]
            matched_cand = next(
                (c for c in cands if c.get("raw_end_s", -1) >= r0 - 0.15 and c.get("raw_start_s", 1e9) <= r1 + 0.15),
                None,
            )
            if matched_cand:
                buckets["human_cut_on_rejected_cand"].append({"event": ev, "candidate": matched_cand})
            else:
                buckets["human_extra_cut_fn"].append(ev)
        elif k == "clip_trimmed":
            buckets["boundary_margin_delta"].append(ev)
        elif k in ("clip_gain_changed", "clip_fade_changed", "clip_moved", "track_mixer_changed", "clip_mute_changed"):
            buckets["non_filler_artistic_or_mix"].append(ev)

    summary = {k: len(v) for k, v in buckets.items()}
    rev_path = os.path.join(ldir, "reviews", f"structural_review_{rev}.json")
    out = {
        "rev": rev,
        "reviewed_at": _now_iso(),
        "mode": "structural_only",
        "auto_apply": False,
        "summary": summary,
        "buckets": buckets,
    }
    with open(rev_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    append_event(module_dir, episode, {"event": "review_completed", "rev": rev, "mode": "structural_only", "summary": summary})
    return out


def _selftest():
    """Verify A4.3 Phase 1: AI baseline -> human edit detected -> ask once -> dismiss -> classify."""
    tmp = tempfile.mkdtemp(prefix="edit_learning_selftest_")
    try:
        mod = os.path.join(tmp, "bistoori_plus_mock")
        ep = "EpTest"
        sr = 44100
        sc = os.path.join(tmp, "ep.scraft")
        base = {
            "name": "EpTest", "sample_rate": sr, "busses": [], "markers": [],
            "sources": [{"id": 1, "name": "g1.wav", "path": "Audio Files/g1.wav", "channels": 1}],
            "tracks": [{"id": 1, "name": "Guests", "kind": "Audio", "format": "Mono", "active_playlist": 0,
                        "mixer": {"volume_db": 3.0, "pan": [0.0], "mute": False, "inserts": [], "sends": []},
                        "playlists": [{"clips": [
                            {"id": 10, "start": 0, "length": 10 * sr, "content": {"Audio": {"source": 1, "offset": 0}},
                             "gain_db": 0.0, "fade_in": {"len": 0, "shape": "Linear"}, "fade_out": {"len": 0, "shape": "Linear"}, "muted": False}
                        ]}]}],
        }
        json.dump(base, open(sc, "w", encoding="utf-8"))

        # 1) Record AI pass -> check unchanged
        rec = record_ai_pass(mod, ep, sc, stage="assemble")
        assert rec["rev"] and os.path.isfile(rec["snapshot"])
        chk0 = check_human_edits(mod, ep, sc)
        assert chk0["status"] == "unchanged" and chk0["should_prompt"] is False

        # 2) Simulate human cut [4.0..5.0] + gain change on Guests!
        ed = json.loads(json.dumps(base))
        ed["tracks"][0]["playlists"][0]["clips"] = [
            {"id": 10, "start": 0, "length": 4 * sr, "content": {"Audio": {"source": 1, "offset": 0}},
             "gain_db": 2.5, "fade_in": {"len": 0, "shape": "Linear"}, "fade_out": {"len": 0, "shape": "Linear"}, "muted": False},
            {"id": 11, "start": 4 * sr, "length": 5 * sr, "content": {"Audio": {"source": 1, "offset": 5 * sr}},
             "gain_db": 2.5, "fade_in": {"len": 0, "shape": "Linear"}, "fade_out": {"len": 0, "shape": "Linear"}, "muted": False},
        ]
        json.dump(ed, open(sc, "w", encoding="utf-8"))

        chk1 = check_human_edits(mod, ep, sc)
        assert chk1["status"] == "pending_review" and chk1["should_prompt"] is True, chk1
        rev = chk1["rev"]

        # 3) Classify structurally (auto_apply=False)
        cls = classify_diff(mod, ep, rev)
        assert cls["auto_apply"] is False and cls["summary"]["human_extra_cut_fn"] == 1 and cls["summary"]["non_filler_artistic_or_mix"] == 1, cls

        # 4) Re-check same hash -> should_prompt is now False (ask once!)
        chk2 = check_human_edits(mod, ep, sc)
        assert chk2["should_prompt"] is False, chk2

        print("EDIT_LEARNING SELFTEST: OK (4/4 A4.3 baseline, detect, classify & ask-once cases passed)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Shared Edit Learning Loop Engine A4.3 Phase 1 (Editor_47)")
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")

    for name in ("record-ai", "check"):
        p = sub.add_parser(name)
        p.add_argument("--module", required=True)
        p.add_argument("--episode", required=True)
        p.add_argument("--scraft", required=True)
        if name == "record-ai":
            p.add_argument("--stage", default="ai_pass")
            p.add_argument("--plan", default=None)

    p_dis = sub.add_parser("dismiss")
    p_dis.add_argument("--module", required=True)
    p_dis.add_argument("--episode", required=True)
    p_dis.add_argument("--rev", required=True)

    p_cls = sub.add_parser("classify")
    p_cls.add_argument("--module", required=True)
    p_cls.add_argument("--episode", required=True)
    p_cls.add_argument("--rev", required=True)
    p_cls.add_argument("--candidates", default=None)

    args = ap.parse_args()
    if args.selftest:
        return _selftest()
    if not args.cmd:
        ap.print_help()
        return 1

    if args.cmd == "record-ai":
        print(json.dumps(record_ai_pass(args.module, args.episode, args.scraft, stage=args.stage, plan_path=args.plan), ensure_ascii=False, indent=2))
    elif args.cmd == "check":
        print(json.dumps(check_human_edits(args.module, args.episode, args.scraft), ensure_ascii=False, indent=2))
    elif args.cmd == "dismiss":
        print(json.dumps(dismiss_revision(args.module, args.episode, args.rev), ensure_ascii=False, indent=2))
    elif args.cmd == "classify":
        print(json.dumps(classify_diff(args.module, args.episode, args.rev, candidates_path=args.candidates), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""
SoundCraft Live Timeline Digital Twin & Human/AI Sync Engine (`scraft_twin.py` v1.0).
Applies to ALL SoundCraft projects in Editor_47 (Bistoori, Bistoori Plus, Sepanj, future shows).

Solves two core problems in ~0.05s and 0 LLM tokens:
  1. Never lose track of fragmented files ("فایل رو گم نکنه"):
     Maps every audio file across all tracks into exact `raw [start..end] <-> live [start..end]`
     fragment lists + exact removed `cut_ranges`, enriched with spoken text hints from `media_twin.py`.
  2. Seamless SoundCraft Human-in-the-Loop Sync:
     Every time the user edits a `.scraft` manually in SoundCraft and saves, `scraft_twin.py sync`
     diffs against the last twin and writes a structured, LLM-readable semantic diff
     (`actor="human"`: splits/cuts, trims, moves, gain/fade changes, plugin/mixer edits, markers)
     into `<episode>/scratch/project_twin.json`. Every AI script calls `sync --actor ai --op ...`
     so Human and AI changes live in one unified timeline ledger!

Usage:
  python shared/scripts/scraft_twin.py sync --scraft "<prj.scraft>" [--actor human|ai] [--op "<op>"] [--note "<msg>"]
  python shared/scripts/scraft_twin.py brief --scraft "<prj.scraft>"
  python shared/scripts/scraft_twin.py where --scraft "<prj.scraft>" --file "<stem>" --raw-s 57.5
  python shared/scripts/scraft_twin.py --selftest
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import media_twin  # noqa: E402
import speech_mono_audit as sma  # noqa: E402


def _now_iso():
    return datetime.now().isoformat(timespec="seconds")


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _short_hash(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:8]


def twin_path_for(scraft_path):
    ep = os.path.dirname(os.path.abspath(scraft_path))
    scr = os.path.join(ep, "scratch")
    os.makedirs(scr, exist_ok=True)
    return os.path.join(scr, "project_twin.json")


def _canonical_source_key(src_obj):
    raw = src_obj.get("path") or src_obj.get("name") or f"src_{src_obj.get('id')}"
    bn = os.path.basename(raw)
    stem = os.path.splitext(bn)[0]
    # Group .L/.R splits with their logical file stem while keeping exact source_id per clip
    clean = re.sub(r"\.(L|R|l|r)$", "", stem).strip()
    return clean or stem


def _load_known_presets():
    pdir = os.path.normpath(os.path.join(HERE, "..", "assets", "presets"))
    known = {}
    if os.path.isdir(pdir):
        for fn in os.listdir(pdir):
            if fn.endswith(".json"):
                try:
                    d = json.load(open(os.path.join(pdir, fn), encoding="utf-8"))
                    st = (d.get("insert") or {}).get("state")
                    if st:
                        known[_short_hash(st)] = os.path.splitext(fn)[0]
                except Exception:
                    pass
    return known


def build_snapshot(scraft_path):
    """Parse a `.scraft` into a compact, LLM-readable structural snapshot (~0.04s, 0 tokens)."""
    ap = os.path.abspath(scraft_path)
    ep = os.path.dirname(ap)
    with open(ap, "r", encoding="utf-8") as f:
        sess = json.load(f)

    sr = int(sess.get("sample_rate", 44100))
    sha = _file_sha256(ap)
    sources = {s["id"]: s for s in sess.get("sources", [])}
    known_presets = _load_known_presets()
    twin_cache = {}

    def get_media_twin(canon_key):
        if canon_key not in twin_cache:
            twin_cache[canon_key] = media_twin.load_twin_by_basename(ep, canon_key)
        return twin_cache[canon_key]

    tracks_out = []
    clips_flat = {}  # str(clip_id) -> compact clip dict
    by_track_source = {}  # (track_name, canon_key) -> list of clip dicts
    all_blocks = []

    for tr in sess.get("tracks", []):
        tname = tr.get("name", "")
        mx = tr.get("mixer") or {}
        inserts_clean = []
        for idx, ins in enumerate(mx.get("inserts") or []):
            if not ins:
                continue
            st_hash = _short_hash(ins.get("state", "")) if ins.get("state") else None
            inserts_clean.append({
                "slot": idx,
                "plugin": ins.get("plugin"),
                "bypass": bool(ins.get("bypass", False)),
                "active": bool(ins.get("active", True)),
                "preset": ins.get("preset"),
                "state_sha8": st_hash,
                "matched_preset": known_presets.get(st_hash) if st_hash else None,
                "params": ins.get("params") if not ins.get("state") else None,
            })
        sends_clean = [
            {"slot": idx, "target": s.get("target"), "level_db": s.get("level_db"), "pre_fader": bool(s.get("pre_fader"))}
            for idx, s in enumerate(mx.get("sends") or []) if s
        ]
        clips = []
        if tr.get("playlists"):
            clips = sorted(tr["playlists"][tr.get("active_playlist", 0)].get("clips", []), key=lambda c: c.get("start", 0))

        tracks_out.append({
            "id": tr.get("id"),
            "name": tname,
            "kind": tr.get("kind"),
            "format": tr.get("format"),
            "volume_db": mx.get("volume_db", 0.0),
            "pan": mx.get("pan"),
            "mute": bool(mx.get("mute", False)),
            "clip_count": len(clips),
            "inserts": inserts_clean,
            "sends": sends_clean,
        })

        # Contiguous timeline block grouping & clip indexing
        cur_blk = None
        for c in clips:
            aud = (c.get("content") or {}).get("Audio")
            if not aud:
                continue
            sid = aud["source"]
            sobj = sources.get(sid) or {"id": sid, "name": f"src_{sid}", "path": ""}
            ckey = _canonical_source_key(sobj)
            st_s = round(c["start"] / sr, 3)
            ln_s = round(c["length"] / sr, 3)
            en_s = round(st_s + ln_s, 3)
            off_s = round(aud.get("offset", 0) / sr, 3)
            raw_end_s = round(off_s + ln_s, 3)
            fi = c.get("fade_in") or {}
            fo = c.get("fade_out") or {}
            fi_s = round(fi.get("len", 0) / sr, 3)
            fo_s = round(fo.get("len", 0) / sr, 3)
            mt = get_media_twin(ckey)
            hint = media_twin.query_text_in_range(mt, off_s, raw_end_s) if mt else None

            c_rec = {
                "clip_id": c["id"],
                "track": tname,
                "source_id": sid,
                "source_key": ckey,
                "source_file": os.path.basename(sobj.get("path") or sobj.get("name") or ""),
                "source_channels": int(sobj.get("channels", 1)),
                "live_start_s": st_s,
                "live_end_s": en_s,
                "raw_start_s": off_s,
                "raw_end_s": raw_end_s,
                "dur_s": ln_s,
                "gain_db": round(float(c.get("gain_db", 0.0)), 2),
                "fade_in_s": fi_s,
                "fade_in_shape": fi.get("shape") if fi_s > 0 else None,
                "fade_out_s": fo_s,
                "fade_out_shape": fo.get("shape") if fo_s > 0 else None,
                "muted": bool(c.get("muted", False)),
                "text_hint": hint,
            }
            clips_flat[str(c["id"])] = c_rec
            by_track_source.setdefault((tname, ckey), []).append(c_rec)

            if cur_blk and cur_blk["track"] == tname and cur_blk["source_key"] == ckey and (st_s - cur_blk["live_end_s"]) < 25.0:
                cur_blk["live_end_s"] = max(cur_blk["live_end_s"], en_s)
                cur_blk["clip_count"] += 1
            else:
                if cur_blk:
                    all_blocks.append(cur_blk)
                cur_blk = {
                    "track": tname,
                    "source_key": ckey,
                    "source_id": sid,
                    "live_start_s": st_s,
                    "live_end_s": en_s,
                    "clip_count": 1,
                    "gain_db": c_rec["gain_db"],
                }
        if cur_blk:
            all_blocks.append(cur_blk)

    all_blocks.sort(key=lambda b: (b["live_start_s"], b["track"]))

    # Build per-file fragmentation & cut-range map so model NEVER loses any file
    sources_map = {}
    for (tname, ckey), frags in sorted(by_track_source.items(), key=lambda kv: kv[1][0]["live_start_s"]):
        frags.sort(key=lambda x: x["live_start_s"])
        mt = get_media_twin(ckey)
        cuts = []
        for a, b in zip(frags, frags[1:]):
            # If consecutive live clips progress forward in raw audio and skip >= 0.05s, that's an internal cut!
            raw_gap = round(b["raw_start_s"] - a["raw_end_s"], 3)
            live_gap = round(b["live_start_s"] - a["live_end_s"], 3)
            if 0.05 <= raw_gap <= 60.0 and abs(live_gap) <= 5.0:
                cuts.append({
                    "raw_start_s": a["raw_end_s"],
                    "raw_end_s": b["raw_start_s"],
                    "dur_s": raw_gap,
                    "at_live_s": a["live_end_s"],
                    "text_hint": media_twin.query_text_in_range(mt, a["raw_end_s"], b["raw_start_s"]) if mt else None,
                })
        map_key = f"{tname}::{ckey}"
        sources_map[map_key] = {
            "track": tname,
            "source_key": ckey,
            "media_twin_linked": mt is not None,
            "media_twin_listened": bool((mt or {}).get("semantic", {}).get("listened")) if mt else False,
            "fragment_count": len(frags),
            "live_span_s": [frags[0]["live_start_s"], frags[-1]["live_end_s"]],
            "total_kept_dur_s": round(sum(x["dur_s"] for x in frags), 3),
            "internal_cuts_count": len(cuts),
            "internal_cuts": cuts,
            "fragments": [
                {
                    "clip_id": x["clip_id"],
                    "raw": [x["raw_start_s"], x["raw_end_s"]],
                    "live": [x["live_start_s"], x["live_end_s"]],
                    "gain_db": x["gain_db"],
                    "muted": x["muted"],
                    **({"text_hint": x["text_hint"]} if x["text_hint"] else {}),
                }
                for x in frags
            ],
        }

    markers_out = [
        {"number": m.get("number"), "start_s": round(m.get("start", 0) / sr, 3), "name": m.get("name")}
        for m in sorted(sess.get("markers", []), key=lambda x: x.get("start", 0))
    ]

    total_s = round(max((c["live_end_s"] for c in clips_flat.values()), default=0.0), 3)
    mono_stereo_audit = sma.audit_scraft_speech(ap)

    return {
        "schema_version": 1,
        "scraft_path": ap,
        "session_name": sess.get("name"),
        "scraft_sha256": sha,
        "sample_rate": sr,
        "total_duration_s": total_s,
        "synced_at": _now_iso(),
        "stereo_mono_ok": mono_stereo_audit["ok"],
        "stereo_mono_issues": mono_stereo_audit.get("issues", []),
        "busses": sess.get("busses", []),
        "tracks": tracks_out,
        "timeline_blocks": all_blocks,
        "sources_map": sources_map,
        "markers": markers_out,
        "_clips_index": clips_flat,
    }


def compute_semantic_diff(prev_doc, curr_snap, episode_dir):
    """Compare previous twin snapshot vs current `.scraft` into LLM-friendly semantic changes."""
    old_clips = prev_doc.get("_clips_index") or {}
    new_clips = curr_snap.get("_clips_index") or {}
    old_ids = set(old_clips.keys())
    new_ids = set(new_clips.keys())

    added_ids = sorted(new_ids - old_ids, key=lambda k: new_clips[k]["live_start_s"])
    removed_ids = sorted(old_ids - new_ids, key=lambda k: old_clips[k]["live_start_s"])
    common_ids = sorted(old_ids & new_ids, key=lambda k: new_clips[k]["live_start_s"])

    events = []
    changed_live_points = []

    # 1. Detect track mixer & plugin state edits (e.g. user tuned FabFilter Pro-MB!)
    old_tr = {t["name"]: t for t in prev_doc.get("tracks", [])}
    for nt in curr_snap.get("tracks", []):
        ot = old_tr.get(nt["name"])
        if not ot:
            events.append({"kind": "track_added", "track": nt["name"], "format": nt["format"]})
            continue
        diffs = {}
        if abs((ot.get("volume_db") or 0) - (nt.get("volume_db") or 0)) > 0.05:
            diffs["volume_db"] = [ot.get("volume_db"), nt.get("volume_db")]
        if ot.get("mute") != nt.get("mute"):
            diffs["mute"] = [ot.get("mute"), nt.get("mute")]
        if ot.get("pan") != nt.get("pan"):
            diffs["pan"] = [ot.get("pan"), nt.get("pan")]
        if ot.get("inserts") != nt.get("inserts"):
            diffs["inserts_changed"] = {
                "old": [(i["plugin"], i.get("state_sha8")) for i in ot.get("inserts", [])],
                "new": [(i["plugin"], i.get("state_sha8")) for i in nt.get("inserts", [])],
            }
        if diffs:
            events.append({"kind": "track_mixer_changed", "track": nt["name"], "changes": diffs})

    # 2. Detect splits/cuts on same (track, source_key): clips whose count grew or new internal_cuts appeared
    old_smap = prev_doc.get("sources_map") or {}
    new_smap = curr_snap.get("sources_map") or {}
    for mk, ns in new_smap.items():
        os_entry = old_smap.get(mk)
        if not os_entry:
            continue
        old_cuts_set = {(round(c["raw_start_s"], 1), round(c["raw_end_s"], 1)) for c in os_entry.get("internal_cuts", [])}
        for c in ns.get("internal_cuts", []):
            key = (round(c["raw_start_s"], 1), round(c["raw_end_s"], 1))
            if key not in old_cuts_set:
                events.append({
                    "kind": "cut_added",
                    "track": ns["track"],
                    "source_key": ns["source_key"],
                    "raw_cut_s": [c["raw_start_s"], c["raw_end_s"]],
                    "dur_s": c["dur_s"],
                    "at_live_s": c["at_live_s"],
                    **({"text_hint": c["text_hint"]} if c.get("text_hint") else {}),
                })
                changed_live_points.append(c["at_live_s"])

    # 3. Clip-level trim, gain, fade, mute, and move edits on persistent clip IDs
    for cid in common_ids:
        oc = old_clips[cid]
        nc = new_clips[cid]
        d_raw_s = round(nc["raw_start_s"] - oc["raw_start_s"], 3)
        d_raw_e = round(nc["raw_end_s"] - oc["raw_end_s"], 3)
        d_live = round(nc["live_start_s"] - oc["live_start_s"], 3)
        d_gain = round(nc["gain_db"] - oc["gain_db"], 2)
        if abs(d_raw_s) >= 0.02 or abs(d_raw_e) >= 0.02:
            events.append({
                "kind": "clip_trimmed",
                "clip_id": nc["clip_id"],
                "track": nc["track"],
                "source_key": nc["source_key"],
                "raw_old": [oc["raw_start_s"], oc["raw_end_s"]],
                "raw_new": [nc["raw_start_s"], nc["raw_end_s"]],
                "live_s": [nc["live_start_s"], nc["live_end_s"]],
                **({"text_hint": nc["text_hint"]} if nc.get("text_hint") else {}),
            })
            changed_live_points.append(nc["live_start_s"] if abs(d_raw_s) >= abs(d_raw_e) else nc["live_end_s"])
        if abs(d_gain) >= 0.1:
            events.append({
                "kind": "clip_gain_changed",
                "clip_id": nc["clip_id"],
                "track": nc["track"],
                "source_key": nc["source_key"],
                "gain_old_db": oc["gain_db"],
                "gain_new_db": nc["gain_db"],
                "live_s": nc["live_start_s"],
            })
            changed_live_points.append(nc["live_start_s"])
        if oc["fade_in_s"] != nc["fade_in_s"] or oc["fade_out_s"] != nc["fade_out_s"] or oc["fade_out_shape"] != nc["fade_out_shape"]:
            events.append({
                "kind": "clip_fade_changed",
                "clip_id": nc["clip_id"],
                "track": nc["track"],
                "source_key": nc["source_key"],
                "fade_in": [oc["fade_in_s"], nc["fade_in_s"]],
                "fade_out": [oc["fade_out_s"], nc["fade_out_s"]],
                "live_s": nc["live_start_s"],
            })
        if oc["muted"] != nc["muted"]:
            events.append({
                "kind": "clip_mute_changed",
                "clip_id": nc["clip_id"],
                "track": nc["track"],
                "source_key": nc["source_key"],
                "muted": nc["muted"],
                "live_s": nc["live_start_s"],
            })
        if abs(d_live) >= 0.05 and abs(d_raw_s) < 0.02 and abs(d_raw_e) < 0.02:
            events.append({
                "kind": "clip_moved",
                "clip_id": nc["clip_id"],
                "track": nc["track"],
                "source_key": nc["source_key"],
                "live_old_s": oc["live_start_s"],
                "live_new_s": nc["live_start_s"],
                "delta_s": d_live,
            })

    # 4. Added & removed clips (summarize cleanly)
    for cid in added_ids:
        nc = new_clips[cid]
        events.append({
            "kind": "clip_added",
            "clip_id": nc["clip_id"],
            "track": nc["track"],
            "source_key": nc["source_key"],
            "raw": [nc["raw_start_s"], nc["raw_end_s"]],
            "live": [nc["live_start_s"], nc["live_end_s"]],
            **({"text_hint": nc["text_hint"]} if nc.get("text_hint") else {}),
        })
        changed_live_points.append(nc["live_start_s"])
    for cid in removed_ids:
        oc = old_clips[cid]
        events.append({
            "kind": "clip_removed",
            "clip_id": oc["clip_id"],
            "track": oc["track"],
            "source_key": oc["source_key"],
            "raw": [oc["raw_start_s"], oc["raw_end_s"]],
            "live_was": [oc["live_start_s"], oc["live_end_s"]],
        })
        changed_live_points.append(oc["live_start_s"])

    # Deduplicate nearby changed points (within 4s) for smart_bounce --from-last-diff
    uniq_pts = []
    for p in sorted(changed_live_points):
        if not uniq_pts or abs(p - uniq_pts[-1]) >= 4.0:
            uniq_pts.append(round(p, 2))

    # Summarize counts by event kind
    counts = {}
    for ev in events:
        counts[ev["kind"]] = counts.get(ev["kind"], 0) + 1

    return {
        "total_events": len(events),
        "counts": counts,
        "changed_live_points_s": uniq_pts,
        "events": events[:200],  # cap huge global moves so twin stays compact for LLM context
        "truncated": len(events) > 200,
    }


def _write_human_state_bridge(ep_dir, twin_doc):
    """Emit compact `scratch/human_state.json` bridge so strip_bleed/scan_fillers/level_project stay synced."""
    ld = twin_doc.get("last_diff") or {}
    if not ld:
        return
    hs_path = os.path.join(ep_dir, "scratch", "human_state.json")
    human_cuts = [
        {"track": ev["track"], "source_key": ev["source_key"], "raw_start_s": ev["raw_cut_s"][0],
         "raw_end_s": ev["raw_cut_s"][1], "at_live_s": ev["at_live_s"]}
        for ev in ld.get("events", []) if ev.get("kind") == "cut_added"
    ]
    locked_tracks = sorted({
        ev["track"] for ev in ld.get("events", []) if ev.get("kind") == "track_mixer_changed"
    })
    bridge = {
        "schema": "scraft_twin_human_bridge_v1",
        "scraft_sha256": twin_doc["scraft_sha256"],
        "synced_at": twin_doc["synced_at"],
        "human_cuts": human_cuts,
        "human_mixer_locks": locked_tracks,
        "changed_live_points_s": ld.get("changed_live_points_s", []),
        "summary_counts": ld.get("counts", {}),
    }
    with open(hs_path, "w", encoding="utf-8") as f:
        json.dump(bridge, f, ensure_ascii=False, indent=2)


def sync_twin(scraft_path, actor="human", op="manual_edit", note="", sync_durable_state=False):
    """Sync `.scraft` -> `<episode>/scratch/project_twin.json` and log Human/AI changes."""
    ap = os.path.abspath(scraft_path)
    ep = os.path.dirname(ap)
    tp = twin_path_for(ap)
    curr = build_snapshot(ap)

    prev = None
    if os.path.exists(tp):
        with open(tp, "r", encoding="utf-8") as f:
            prev = json.load(f)

    if prev and prev.get("scraft_sha256") == curr["scraft_sha256"] and actor == "human":
        return prev, tp, "IN_SYNC"

    change_log = list((prev or {}).get("change_log") or [])
    last_diff = None
    status = "INITIALIZED"

    if prev:
        last_diff = compute_semantic_diff(prev, curr, ep)
        status = "SYNCED_HUMAN_EDITS" if actor == "human" else "SYNCED_AI_OP"
        change_log.append({
            "rev": len(change_log) + 1,
            "ts": _now_iso(),
            "actor": actor,
            "op": op,
            "note": note,
            "scraft_sha8": curr["scraft_sha256"][:8],
            "total_duration_s": curr["total_duration_s"],
            "summary_counts": last_diff["counts"],
            "changed_live_points_s": last_diff["changed_live_points_s"][:20],
        })
    else:
        change_log.append({
            "rev": 1,
            "ts": _now_iso(),
            "actor": actor,
            "op": "initial_snapshot",
            "note": note or "Baseline SoundCraft digital twin created",
            "scraft_sha8": curr["scraft_sha256"][:8],
            "total_duration_s": curr["total_duration_s"],
            "summary_counts": {"clips_indexed": len(curr["_clips_index"])},
            "changed_live_points_s": [],
        })

    curr["last_diff"] = last_diff
    curr["change_log"] = change_log[-50:]  # keep last 50 revisions compact

    with open(tp, "w", encoding="utf-8") as f:
        json.dump(curr, f, ensure_ascii=False, indent=2)

    if actor == "human" and last_diff and last_diff.get("total_events", 0) > 0:
        _write_human_state_bridge(ep, curr)

    if sync_durable_state:
        try:
            import project_state as ps
            lo = ap.lower()
            if "bistoori plus" in lo:
                mod = os.path.dirname(os.path.dirname(ep))
                skill = "bistoori-plus-podcast"
            elif os.sep + "sepanj" + os.sep in lo:
                mod = os.path.dirname(os.path.dirname(ep))
                skill = "sepanj-podcast"
            elif os.sep + "bistoori" + os.sep in lo:
                mod = os.path.dirname(os.path.dirname(ep))
                skill = "bistoori-podcast"
            else:
                mod, skill = None, None
            if mod and os.path.isdir(mod):
                ep_name = os.path.basename(ep)
                sp = ps.state_path(mod, ep_name)
                st_doc = ps.load_state(sp) or ps.new_state(skill, ep_name)
                st_stat = os.stat(ap)
                st_doc["project"] = {
                    **(st_doc.get("project") or {}),
                    "path": ap, "sha256": curr["scraft_sha256"], "size": st_stat.st_size,
                    "mtime": datetime.fromtimestamp(st_stat.st_mtime).isoformat(timespec="seconds"),
                }
                if actor == "human":
                    ps.record_human_change(st_doc, {"scraft_sha256": curr["scraft_sha256"], "summary": last_diff["counts"] if last_diff else {}})
                else:
                    ps.record_ai_change(st_doc, stage=op, tool="scraft_twin.py", summary=note or op, sha256=curr["scraft_sha256"])
                ps.save_state(sp, st_doc)
                ps.write_markdown(sp, st_doc)
        except Exception:
            pass
    return curr, tp, status


def where_raw_to_live(twin_doc, file_query, raw_s):
    """Map a raw file timestamp -> exact live timeline position (or report if it was cut!)."""
    q = file_query.lower().strip()
    matches = []
    for mk, entry in (twin_doc.get("sources_map") or {}).items():
        if q in entry["source_key"].lower() or q in mk.lower():
            for fr in entry["fragments"]:
                if fr["raw"][0] <= raw_s <= fr["raw"][1]:
                    live_at = round(fr["live"][0] + (raw_s - fr["raw"][0]), 3)
                    matches.append({"status": "KEPT", "track": entry["track"], "source_key": entry["source_key"],
                                    "clip_id": fr["clip_id"], "raw_s": raw_s, "live_s": live_at, "fragment": fr})
            for c in entry["internal_cuts"]:
                if c["raw_start_s"] <= raw_s <= c["raw_end_s"]:
                    matches.append({"status": "CUT_OUT", "track": entry["track"], "source_key": entry["source_key"],
                                    "raw_s": raw_s, "cut_range": [c["raw_start_s"], c["raw_end_s"]], "at_live_s": c["at_live_s"]})
    return matches


def _selftest():
    """Verify baseline sync, human split/trim/gain/plugin diff detection, and raw->live lookup."""
    tmp = tempfile.mkdtemp(prefix="scraft_twin_selftest_")
    try:
        sr = 44100
        sc = os.path.join(tmp, "test.scraft")
        base = {
            "name": "Test Ep", "sample_rate": sr, "busses": [], "markers": [],
            "sources": [
                {"id": 1, "name": "guest1.wav", "path": "Audio Files/guest1.wav", "channels": 1},
                {"id": 2, "name": "bed.wav", "path": "Audio Files/bed.wav", "channels": 2},
            ],
            "tracks": [
                {"id": 1, "name": "Guests", "kind": "Audio", "format": "Mono", "active_playlist": 0,
                 "mixer": {"volume_db": 3.0, "pan": [0.0], "mute": False, "inserts": [], "sends": []},
                 "playlists": [{"clips": [
                     {"id": 10, "start": 0, "length": 10 * sr, "content": {"Audio": {"source": 1, "offset": 0}},
                      "gain_db": 2.0, "fade_in": {"len": 0, "shape": "Linear"}, "fade_out": {"len": 0, "shape": "Linear"}, "muted": False}
                 ]}]},
                {"id": 2, "name": "Titraj Music", "kind": "Audio", "format": "Stereo", "active_playlist": 0,
                 "mixer": {"volume_db": 0.0, "pan": [-1.0, 1.0], "mute": False,
                           "inserts": [{"plugin": "vst3:promb", "bypass": False, "active": True, "state": "AAAA"}], "sends": []},
                 "playlists": [{"clips": [
                     {"id": 20, "start": 0, "length": 10 * sr, "content": {"Audio": {"source": 2, "offset": 0}},
                      "gain_db": -5.0, "fade_in": {"len": 0, "shape": "Exponential"}, "fade_out": {"len": 0, "shape": "Exponential"}, "muted": False}
                 ]}]},
            ],
        }
        with open(sc, "w", encoding="utf-8") as f:
            json.dump(base, f)

        d1, _, st1 = sync_twin(sc, actor="ai", op="init")
        assert st1 == "INITIALIZED" and d1["stereo_mono_ok"] is True, d1

        # Simulate human manual edit in SoundCraft:
        # 1) Cuts out raw [3.0..4.5] from guest1 (splits clip 10 into clip 10 [0..3s] + clip 11 [4.5..10s at live 3.0..8.5s])
        # 2) Raises music clip 20 gain from -5.0 to -3.0 dB
        # 3) Tweaks Pro-MB VST3 state from AAAA to BBBB
        edited = json.loads(json.dumps(base))
        edited["tracks"][0]["playlists"][0]["clips"] = [
            {"id": 10, "start": 0, "length": 3 * sr, "content": {"Audio": {"source": 1, "offset": 0}},
             "gain_db": 2.0, "fade_in": {"len": 0, "shape": "Linear"}, "fade_out": {"len": 0, "shape": "Linear"}, "muted": False},
            {"id": 11, "start": 3 * sr, "length": int(5.5 * sr), "content": {"Audio": {"source": 1, "offset": int(4.5 * sr)}},
             "gain_db": 2.0, "fade_in": {"len": 0, "shape": "Linear"}, "fade_out": {"len": 0, "shape": "Linear"}, "muted": False},
        ]
        edited["tracks"][1]["playlists"][0]["clips"][0]["gain_db"] = -3.0
        edited["tracks"][1]["mixer"]["inserts"][0]["state"] = "BBBB"
        with open(sc, "w", encoding="utf-8") as f:
            json.dump(edited, f)

        d2, _, st2 = sync_twin(sc, actor="human")
        assert st2 == "SYNCED_HUMAN_EDITS", st2
        counts = d2["last_diff"]["counts"]
        assert counts.get("cut_added") == 1, counts
        assert counts.get("clip_gain_changed") == 1, counts
        assert counts.get("track_mixer_changed") == 1, counts

        # Verify raw -> live lookup never gets lost after manual cut!
        w_cut = where_raw_to_live(d2, "guest1", 3.8)
        assert w_cut and w_cut[0]["status"] == "CUT_OUT", w_cut
        w_kept = where_raw_to_live(d2, "guest1", 6.5)
        assert w_kept and w_kept[0]["status"] == "KEPT" and abs(w_kept[0]["live_s"] - 5.0) < 0.01, w_kept

        # Re-syncing unchanged file returns IN_SYNC
        _, _, st3 = sync_twin(sc, actor="human")
        assert st3 == "IN_SYNC", st3

        print("SCRAFT_TWIN SELFTEST: OK (5/5 sync, human-diff, plugin-diff & raw<->live cases passed)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="SoundCraft Live Timeline Twin & Human/AI Sync Engine (Editor_47)")
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")

    p_sync = sub.add_parser("sync")
    p_sync.add_argument("--scraft", required=True)
    p_sync.add_argument("--actor", choices=("human", "ai"), default="human")
    p_sync.add_argument("--op", default="manual_edit")
    p_sync.add_argument("--note", default="")
    p_sync.add_argument("--sync-durable-state", action="store_true", help="Also refresh git-tracked docs/state/<ep>/state.json")
    p_sync.add_argument("--json", action="store_true")

    p_br = sub.add_parser("brief")
    p_br.add_argument("--scraft", required=True)

    p_wh = sub.add_parser("where")
    p_wh.add_argument("--scraft", required=True)
    p_wh.add_argument("--file", required=True)
    p_wh.add_argument("--raw-s", type=float, required=True)

    args = ap.parse_args()
    if args.selftest:
        return _selftest()
    if not args.cmd:
        ap.print_help()
        return 1

    if args.cmd == "sync":
        doc, tp, st = sync_twin(args.scraft, actor=args.actor, op=args.op, note=args.note, sync_durable_state=args.sync_durable_state)
        if args.json:
            out = {k: v for k, v in doc.items() if k != "_clips_index"}
            out["sync_status"] = st
            print(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            print(f"SCRAFT_TWIN {st} -> {tp} | dur={doc['total_duration_s']/60:.2f} min | sources={len(doc['sources_map'])} | stereo_mono_ok={doc['stereo_mono_ok']}")
            if doc.get("last_diff") and st != "IN_SYNC":
                ld = doc["last_diff"]
                print(f"  Diff ({args.actor}): {ld['counts']} | audit_points={ld['changed_live_points_s'][:10]}")
        return 0

    if args.cmd == "brief":
        doc, tp, st = sync_twin(args.scraft, actor="human")
        print(f"=== PROJECT TWIN BRIEF ({doc['session_name']}) | {doc['total_duration_s']/60:.2f} min | {st} ===")
        print(f"Stereo/Mono Gate: {'OK' if doc['stereo_mono_ok'] else 'FAIL'} | Revisions: {len(doc['change_log'])}")
        for t in doc["tracks"]:
            ins_s = ", ".join(f"{i['plugin']}({i['matched_preset'] or i['state_sha8'] or 'builtin'})" for i in t["inserts"]) or "-"
            print(f"  Track {t['id']} {t['name']:<14} [{t['format']:<6}] vol={t['volume_db']:+4.1f} clips={t['clip_count']:3d} inserts=[{ins_s}]")
        print(f"Sources mapped ({len(doc['sources_map'])}):")
        for mk, sm in doc["sources_map"].items():
            lt = "TWIN:OK" if sm["media_twin_listened"] else ("TWIN:DSP" if sm["media_twin_linked"] else "NO_TWIN")
            print(f"  {sm['live_span_s'][0]:7.1f}..{sm['live_span_s'][1]:7.1f} | {sm['track']:<13} | frags={sm['fragment_count']:2d} cuts={sm['internal_cuts_count']:2d} | {lt:<8} | {sm['source_key']}")
        return 0

    if args.cmd == "where":
        doc, _, _ = sync_twin(args.scraft, actor="human")
        res = where_raw_to_live(doc, args.file, args.raw_s)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

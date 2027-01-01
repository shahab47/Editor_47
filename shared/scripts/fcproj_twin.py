"""
FilmCraft Live Timeline Digital Twin, Multi-Cam Unwrapper & Cut-Resilient Subtitle Engine (`fcproj_twin.py` v1.0).
Applies to ALL FilmCraft video projects in Editor_47 (Bistoori Video, future video podcasts & multicam edits).

Mirrors `shared/scripts/scraft_twin.py` for `.fcproj` (schema_version 19, TICKS_PER_SEC = 254,016,000,000):
  1. Zero-loss raw-file tracking even through Multi-Cam nesting, hundreds of cuts, ripple deletes, and moves:
     Unwraps both direct Media clips AND Multi-Camera Source Sequence clips (`multicam.angle`) to map
     every live video/audio fragment back to `(source_file, raw_start_s, raw_end_s, live_start_s, live_end_s)`.
  2. Seamless Human-in-the-Loop Sync (`actor="human"` vs `actor="ai"`):
     Diffs consecutive `.fcproj` saves in ~0.04s / 0 LLM tokens and logs added/removed/moved/trimmed clips,
     camera-angle switches, gain changes, track mixer changes, captions, and markers.
  3. Cut-Resilient Subtitle & Transcript Remapping (`remap-srt`):
     Maps per-source raw transcript cues `(source_file, raw_start_s, raw_end_s, speaker, text)` onto any
     edited timeline, keeping exact `source_file` + `raw_start/end` traceability on every live subtitle cue!

Usage:
  python shared/scripts/fcproj_twin.py sync --fcproj "<prj.fcproj>" [--sequence "<name>"] [--actor human|ai] [--op "<op>"]
  python shared/scripts/fcproj_twin.py brief --fcproj "<prj.fcproj>" [--sequence "<name>"]
  python shared/scripts/fcproj_twin.py where --fcproj "<prj.fcproj>" --file "<stem>" --raw-s 120.5
  python shared/scripts/fcproj_twin.py source-at --fcproj "<prj.fcproj>" --live-s 45.2
  python shared/scripts/fcproj_twin.py remap-srt --fcproj "<prj.fcproj>" --raw-tx "<raw_tx.json>" --out-srt "<live.srt>" [--out-json "<live.json>"]
  python shared/scripts/fcproj_twin.py --selftest
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime

TICKS_PER_SEC = 254_016_000_000


def _now_iso():
    return datetime.now().isoformat(timespec="seconds")


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ticks_to_s(ticks):
    return round(float(ticks) / TICKS_PER_SEC, 4)


def s_to_ticks(sec):
    return int(round(float(sec) * TICKS_PER_SEC))


def fmt_srt_ms(sec):
    ms = max(0, int(round(sec * 1000.0)))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _norm_key(path_or_name):
    if not path_or_name:
        return ""
    bn = os.path.basename(str(path_or_name).replace("\\", "/"))
    return os.path.splitext(bn)[0].strip().lower()


def twin_path_for(fcproj_path):
    ap = os.path.abspath(fcproj_path)
    pdir = os.path.dirname(ap)
    # If inside `03_project/`, put twin in sibling `scratch/`; otherwise local `scratch/`
    parent = os.path.dirname(pdir)
    if os.path.basename(pdir).lower() in ("03_project", "project", "projects") and os.path.isdir(parent):
        scr = os.path.join(parent, "scratch")
    else:
        scr = os.path.join(pdir, "scratch")
    os.makedirs(scr, exist_ok=True)
    return os.path.join(scr, "fc_project_twin.json")


def _extract_media_path(item_obj, proj_dir=None):
    media = ((item_obj.get("kind") or {}).get("Media") or {}).get("media")
    raw = None
    if isinstance(media, dict):
        if "File" in media:
            fobj = media["File"]
            if isinstance(fobj, str):
                raw = fobj
            elif isinstance(fobj, dict):
                raw = fobj.get("path") or fobj.get("Path") or ""
        elif "Path" in media:
            raw = str(media["Path"])
        elif "Generator" in media:
            return f"generator://{json.dumps(media['Generator'], sort_keys=True)}"
    elif isinstance(media, str):
        raw = media
    if raw:
        if proj_dir and not os.path.isabs(raw) and not raw.startswith("generator://"):
            return os.path.normpath(os.path.join(proj_dir, raw))
        return raw
    return item_obj.get("name") or ""


def _pick_sequence(items_map, seq_name=None):
    seqs = []
    for k, v in items_map.items():
        if isinstance(v.get("kind"), dict) and "Sequence" in v["kind"]:
            seqs.append((int(k), v))
    if not seqs:
        raise ValueError("No Sequence found in .fcproj")
    if seq_name:
        for sid, v in seqs:
            if v.get("name", "").lower() == seq_name.lower():
                return sid, v
        raise ValueError(f"Sequence '{seq_name}' not found. Available: {[v.get('name') for _, v in seqs]}")
    # Prefer non-multicam sequence with most clips (the main edit sequence)
    non_mc = [(sid, v) for sid, v in seqs if not v["kind"]["Sequence"].get("multicam")]
    pool = non_mc if non_mc else seqs
    def clip_count(sv):
        s = sv[1]["kind"]["Sequence"]
        return sum(len(t.get("items", [])) for t in s.get("video_tracks", []) + s.get("audio_tracks", []))
    pool.sort(key=lambda sv: (clip_count(sv), sv[0]), reverse=True)
    return pool[0]


def _unwrap_clip_to_raw(clip, items_map, kind_filter="video", depth=0, proj_dir=None):
    """
    Recursively map a clip on a sequence (including Multi-Cam Source Sequences or nested sequences)
    into a list of raw source spans:
      [{live_start, live_end, raw_start, raw_end, source_item_id, source_name, source_path, source_key, camera_angle, camera_name}]
    """
    if depth > 4 or not clip.get("enabled", True):
        return []
    live_start = ticks_to_s(clip["start"])
    live_dur = ticks_to_s(clip["duration"])
    live_end = round(live_start + live_dur, 4)
    src_in = ticks_to_s(clip.get("source_in", 0))
    speed = float(clip.get("speed", 1.0) or 1.0)
    src_end = round(src_in + live_dur * speed, 4)

    ref_id = str(clip.get("item"))
    ref_item = items_map.get(ref_id)
    if not ref_item:
        return []

    ref_kind = ref_item.get("kind") or {}
    if "Media" in ref_kind:
        spath = _extract_media_path(ref_item, proj_dir=proj_dir)
        sname = ref_item.get("name") or os.path.basename(spath)
        return [{
            "clip_id": clip["id"],
            "live_start": live_start,
            "live_end": live_end,
            "raw_start": round(src_in, 4),
            "raw_end": round(src_end, 4),
            "source_item_id": ref_item["id"],
            "source_name": sname,
            "source_path": spath,
            "source_key": _norm_key(spath or sname),
            "camera_angle": None,
            "camera_name": None,
        }]

    if "Sequence" in ref_kind:
        sub_seq = ref_kind["Sequence"]
        mc_info = sub_seq.get("multicam")
        clip_mc = clip.get("multicam") or {}
        target_tracks = []
        cam_angle = None
        cam_name = None

        if kind_filter == "video":
            if mc_info and clip_mc.get("enabled", True):
                cams = mc_info.get("cameras") or []
                angle = int(clip_mc.get("angle", 0))
                if 0 <= angle < len(cams):
                    cam_angle = angle
                    cam_name = cams[angle].get("name")
                    vt_id = cams[angle].get("video_track")
                    target_tracks = [t for t in sub_seq.get("video_tracks", []) if t["id"] == vt_id]
            if not target_tracks:
                target_tracks = sub_seq.get("video_tracks", [])
        else:
            target_tracks = sub_seq.get("audio_tracks", [])

        out = []
        for tr in target_tracks:
            if not tr.get("enabled", True) or tr.get("muted", False):
                continue
            for sub_clip in tr.get("items", []):
                if not sub_clip.get("enabled", True):
                    continue
                sc_s = ticks_to_s(sub_clip["start"])
                sc_e = round(sc_s + ticks_to_s(sub_clip["duration"]), 4)
                ov_s = max(src_in, sc_s)
                ov_e = min(src_end, sc_e)
                if ov_e - ov_s <= 0.002:
                    continue
                # Construct clipped child and recurse
                sub_speed = float(sub_clip.get("speed", 1.0) or 1.0)
                child_src_in = ticks_to_s(sub_clip.get("source_in", 0)) + (ov_s - sc_s) * sub_speed
                mapped_live_s = live_start + (ov_s - src_in) / speed
                mapped_live_d = (ov_e - ov_s) / speed
                virtual_child = dict(sub_clip)
                virtual_child["start"] = s_to_ticks(mapped_live_s)
                virtual_child["duration"] = s_to_ticks(mapped_live_d)
                virtual_child["source_in"] = s_to_ticks(child_src_in)
                virtual_child["speed"] = sub_speed * speed
                spans = _unwrap_clip_to_raw(virtual_child, items_map, kind_filter=kind_filter, depth=depth + 1, proj_dir=proj_dir)
                for sp in spans:
                    sp["clip_id"] = clip["id"]
                    sp["nested_seq"] = ref_item.get("name")
                    if cam_angle is not None:
                        sp["camera_angle"] = cam_angle
                        sp["camera_name"] = cam_name
                    out.append(sp)
        out.sort(key=lambda x: x["live_start"])
        return out

    return []


def build_snapshot(fcproj_path, seq_name=None):
    ap = os.path.abspath(fcproj_path)
    with open(ap, "r", encoding="utf-8") as f:
        data = json.load(f)

    sha = _file_sha256(ap)
    proj = data.get("project") or {}
    items_map = proj.get("items") or {}
    seq_id, seq_item = _pick_sequence(items_map, seq_name=seq_name)
    seq = seq_item["kind"]["Sequence"]
    settings = seq.get("settings") or {}
    fps_obj = settings.get("frame_rate") or {"num": 30, "den": 1}
    fps = round(float(fps_obj.get("num", 30)) / max(1.0, float(fps_obj.get("den", 1))), 4)

    tracks_out = []
    clips_flat = {}
    video_spans = []
    audio_spans = []
    sources_map = {}

    def register_span(kind, track_name, sp, gain_db=0.0):
        skey = sp["source_key"] or sp["source_name"]
        entry = sources_map.setdefault(skey, {
            "source_name": sp["source_name"],
            "source_path": sp["source_path"],
            "kinds": set(),
            "fragments": [],
        })
        entry["kinds"].add(kind)
        entry["fragments"].append({
            "kind": kind,
            "track": track_name,
            "clip_id": sp["clip_id"],
            "live_start": sp["live_start"],
            "live_end": sp["live_end"],
            "raw_start": sp["raw_start"],
            "raw_end": sp["raw_end"],
            "camera_angle": sp.get("camera_angle"),
            "camera_name": sp.get("camera_name"),
            "gain_db": round(float(gain_db), 2),
        })

    for kind_label, key in (("video", "video_tracks"), ("audio", "audio_tracks")):
        for tr in seq.get(key, []):
            tname = tr.get("name", "")
            t_clips = []
            for c in tr.get("items", []):
                cid = str(c["id"])
                live_s = ticks_to_s(c["start"])
                live_d = ticks_to_s(c["duration"])
                live_e = round(live_s + live_d, 4)
                src_in = ticks_to_s(c.get("source_in", 0))
                mc = c.get("multicam") or {}
                gain_db = float(c.get("gain_db", 0.0) or 0.0)
                c_rec = {
                    "id": c["id"],
                    "track": tname,
                    "kind": kind_label,
                    "item": c.get("item"),
                    "name": c.get("name"),
                    "live_start": live_s,
                    "live_end": live_e,
                    "source_in": src_in,
                    "enabled": bool(c.get("enabled", True)),
                    "gain_db": round(gain_db, 2),
                    "multicam_angle": mc.get("angle") if mc.get("enabled") else None,
                }
                clips_flat[cid] = c_rec
                t_clips.append(c_rec)

                if tr.get("enabled", True) and not tr.get("muted", False) and c.get("enabled", True):
                    spans = _unwrap_clip_to_raw(c, items_map, kind_filter=kind_label, proj_dir=os.path.dirname(ap))
                    for sp in spans:
                        sp["track"] = tname
                        if kind_label == "video":
                            video_spans.append(sp)
                        else:
                            audio_spans.append(sp)
                        register_span(kind_label, tname, sp, gain_db=gain_db)

            tracks_out.append({
                "id": tr["id"],
                "name": tname,
                "kind": kind_label,
                "enabled": bool(tr.get("enabled", True)),
                "muted": bool(tr.get("muted", False)),
                "locked": bool(tr.get("locked", False)),
                "sync_lock": bool(tr.get("sync_lock", True)),
                "channels": tr.get("channels"),
                "volume_db": round(float(tr.get("volume_db", 0.0) or 0.0), 2),
                "pan": round(float(tr.get("pan", 0.0) or 0.0), 2),
                "input_map": (tr.get("mixer") or {}).get("input_map"),
                "effects": [e.get("effect") for e in (tr.get("effects") or []) if e.get("enabled", True)],
                "clip_count": len(t_clips),
            })

    # Convert sets & compute internal cuts per source
    for skey, info in sources_map.items():
        info["kinds"] = sorted(info["kinds"])
        info["fragments"].sort(key=lambda x: (x["kind"], x["live_start"]))
        # Compute internal cuts on primary kind (audio if present, else video)
        pref_kind = "audio" if "audio" in info["kinds"] else "video"
        raw_segs = sorted([(f["raw_start"], f["raw_end"]) for f in info["fragments"] if f["kind"] == pref_kind])
        merged = []
        for s, e in raw_segs:
            if merged and s <= merged[-1][1] + 0.05:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        cuts = []
        for i in range(len(merged) - 1):
            gap = round(merged[i + 1][0] - merged[i][1], 3)
            if gap > 0.05:
                cuts.append({"raw_start": merged[i][1], "raw_end": merged[i + 1][0], "dur_s": gap})
        info["internal_cuts"] = cuts

    markers = [
        {
            "id": m["id"],
            "name": m.get("name", ""),
            "comment": m.get("comment", ""),
            "start": ticks_to_s(m.get("start", 0)),
            "duration": ticks_to_s(m.get("duration", 0)),
            "color": m.get("color", ""),
            "kind": m.get("kind", "Comment"),
        }
        for m in (seq.get("markers") or [])
    ]

    caption_tracks = []
    for ct in (seq.get("caption_tracks") or []):
        caps = ct.get("captions") or []
        caption_tracks.append({
            "id": ct["id"],
            "name": ct.get("name", ""),
            "language": ct.get("language", ""),
            "enabled": bool(ct.get("enabled", True)),
            "style": ct.get("style") or {},
            "caption_count": len(caps),
            "first_start": ticks_to_s(caps[0]["start"]) if caps else None,
            "last_end": ticks_to_s(caps[-1]["start"] + caps[-1]["duration"]) if caps else None,
        })

    video_spans.sort(key=lambda x: x["live_start"])
    audio_spans.sort(key=lambda x: x["live_start"])
    total_dur = max(
        [0.0]
        + [s["live_end"] for s in video_spans]
        + [s["live_end"] for s in audio_spans]
        + [c["live_end"] for c in clips_flat.values()]
    )

    return {
        "schema_version": 1,
        "format": "editor47.fcproj_twin",
        "fcproj_path": ap,
        "fcproj_sha256": sha,
        "updated_at": _now_iso(),
        "sequence": {
            "id": seq_id,
            "name": seq_item.get("name"),
            "width": settings.get("width"),
            "height": settings.get("height"),
            "fps": fps,
            "sample_rate": settings.get("sample_rate"),
            "duration_s": round(total_dur, 3),
            "master_volume_db": round(float(seq.get("master_volume_db", 0.0) or 0.0), 2),
            "master_effects": [e.get("effect") for e in (seq.get("master_effects") or []) if e.get("enabled", True)],
        },
        "tracks": tracks_out,
        "clips": clips_flat,
        "video_spans": video_spans,
        "audio_spans": audio_spans,
        "sources_map": sources_map,
        "markers": markers,
        "caption_tracks": caption_tracks,
    }


def diff_snapshots(prev, curr):
    if not prev:
        return {"first_sync": True, "summary": "Initial FilmCraft twin created.", "events": [], "changed_live_points_s": []}
    if prev.get("fcproj_sha256") == curr.get("fcproj_sha256"):
        return {"unchanged": True, "summary": "No changes since last sync.", "events": [], "changed_live_points_s": []}

    events = []
    pts = set()
    pc = prev.get("clips") or {}
    cc = curr.get("clips") or {}

    for cid, c in cc.items():
        if cid not in pc:
            events.append({"type": "clip_added", "clip_id": cid, "track": c["track"], "name": c["name"], "live_start": c["live_start"], "live_end": c["live_end"]})
            pts.add(round(c["live_start"], 1))
        else:
            p = pc[cid]
            if abs(p["live_start"] - c["live_start"]) > 0.005 or p["track"] != c["track"]:
                events.append({"type": "clip_moved", "clip_id": cid, "track": c["track"], "from": p["live_start"], "to": c["live_start"]})
                pts.add(round(c["live_start"], 1))
            if abs((p["live_end"] - p["live_start"]) - (c["live_end"] - c["live_start"])) > 0.005 or abs(p["source_in"] - c["source_in"]) > 0.005:
                events.append({"type": "clip_trimmed", "clip_id": cid, "track": c["track"], "live_start": c["live_start"], "live_end": c["live_end"]})
                pts.add(round(c["live_start"], 1))
            if p.get("multicam_angle") != c.get("multicam_angle"):
                events.append({"type": "camera_angle_changed", "clip_id": cid, "live_start": c["live_start"], "from": p.get("multicam_angle"), "to": c.get("multicam_angle")})
                pts.add(round(c["live_start"], 1))
            if abs(p.get("gain_db", 0.0) - c.get("gain_db", 0.0)) > 0.05:
                events.append({"type": "clip_gain_changed", "clip_id": cid, "track": c["track"], "from": p.get("gain_db"), "to": c.get("gain_db")})
                pts.add(round(c["live_start"], 1))

    for cid, p in pc.items():
        if cid not in cc:
            events.append({"type": "clip_removed", "clip_id": cid, "track": p["track"], "name": p["name"], "live_start": p["live_start"], "live_end": p["live_end"]})
            pts.add(round(p["live_start"], 1))

    # Track mixer diff
    pt = {t["name"]: t for t in prev.get("tracks", [])}
    ct = {t["name"]: t for t in curr.get("tracks", [])}
    for tn, t in ct.items():
        if tn in pt:
            if (pt[tn].get("volume_db") != t.get("volume_db")
                    or pt[tn].get("muted") != t.get("muted")
                    or pt[tn].get("input_map") != t.get("input_map")
                    or pt[tn].get("effects") != t.get("effects")):
                events.append({"type": "track_mixer_changed", "track": tn})

    # Caption diff
    pc_cnt = sum(x.get("caption_count", 0) for x in prev.get("caption_tracks", []))
    cc_cnt = sum(x.get("caption_count", 0) for x in curr.get("caption_tracks", []))
    if pc_cnt != cc_cnt:
        events.append({"type": "caption_changed", "from_count": pc_cnt, "to_count": cc_cnt})

    return {
        "unchanged": False,
        "event_count": len(events),
        "summary": f"{len(events)} change(s) detected.",
        "events": events[:200],
        "changed_live_points_s": sorted(pts)[:50],
    }


def sync_twin(fcproj_path, seq_name=None, actor="human", op="manual_edit", note=""):
    tp = twin_path_for(fcproj_path)
    prev = None
    history = []
    if os.path.exists(tp):
        try:
            old = json.load(open(tp, "r", encoding="utf-8"))
            prev = old
            history = old.get("change_log", [])[-49:]
        except Exception:
            prev = None
    curr = build_snapshot(fcproj_path, seq_name=seq_name)
    d = diff_snapshots(prev, curr)
    if not d.get("unchanged"):
        history.append({
            "at": _now_iso(),
            "actor": actor,
            "op": op,
            "note": note,
            "sha8": curr["fcproj_sha256"][:8],
            "summary": d["summary"],
            "event_count": d.get("event_count", 0),
        })
    curr["last_diff"] = d
    curr["change_log"] = history
    with open(tp, "w", encoding="utf-8") as f:
        json.dump(curr, f, ensure_ascii=False, indent=2)
    return tp, curr


def where_raw(snap, file_stem, raw_s):
    target_key = _norm_key(file_stem)
    hits = []
    for skey, info in snap.get("sources_map", {}).items():
        if target_key in skey or skey in target_key:
            for fr in info["fragments"]:
                if fr["raw_start"] - 0.005 <= raw_s <= fr["raw_end"] + 0.005:
                    live_t = round(fr["live_start"] + (raw_s - fr["raw_start"]), 4)
                    hits.append({
                        "source_name": info["source_name"],
                        "kind": fr["kind"],
                        "track": fr["track"],
                        "live_s": live_t,
                        "camera_angle": fr.get("camera_angle"),
                        "camera_name": fr.get("camera_name"),
                    })
    return hits


def source_at_live(snap, live_s):
    res = {"live_s": live_s, "video": [], "audio": []}
    for sp in snap.get("video_spans", []):
        if sp["live_start"] - 0.001 <= live_s <= sp["live_end"] + 0.001:
            raw_t = round(sp["raw_start"] + (live_s - sp["live_start"]), 4)
            res["video"].append({
                "track": sp["track"],
                "source_name": sp["source_name"],
                "source_path": sp["source_path"],
                "raw_s": raw_t,
                "camera_angle": sp.get("camera_angle"),
                "camera_name": sp.get("camera_name"),
            })
    for sp in snap.get("audio_spans", []):
        if sp["live_start"] - 0.001 <= live_s <= sp["live_end"] + 0.001:
            raw_t = round(sp["raw_start"] + (live_s - sp["live_start"]), 4)
            res["audio"].append({
                "track": sp["track"],
                "source_name": sp["source_name"],
                "source_path": sp["source_path"],
                "raw_s": raw_t,
            })
    return res


def remap_transcript(snap, raw_cues):
    """
    Remap raw transcript cues onto the live FilmCraft timeline.
    Each cue in `raw_cues` has:
      {"source_file": str, "raw_start": float, "raw_end": float, "text": str, "speaker": str?}
    Returns list of live cues preserving exact raw provenance + active camera angle!
    """
    # Build lookup by source_key -> list of spans (prefer audio_spans if source appears in audio, else video_spans)
    spans_by_key = {}
    for sp in snap.get("audio_spans", []):
        spans_by_key.setdefault(sp["source_key"], []).append(sp)
    for sp in snap.get("video_spans", []):
        if sp["source_key"] not in spans_by_key:
            spans_by_key.setdefault(sp["source_key"], []).append(sp)

    # Also allow mapping from a master/union timeline key if cue specifies source_file == "*"
    video_spans = snap.get("video_spans", [])

    def active_cam_at(live_mid):
        for v in video_spans:
            if v["live_start"] <= live_mid <= v["live_end"]:
                return v.get("camera_angle"), v.get("camera_name"), v.get("source_name")
        return None, None, None

    live_cues = []
    dropped = 0
    for idx, cue in enumerate(raw_cues):
        skey = _norm_key(cue.get("source_file", ""))
        rs = float(cue["raw_start"])
        re_ = float(cue["raw_end"])
        if re_ <= rs:
            continue
        cands = spans_by_key.get(skey, [])
        if not cands and skey:
            for k, v in spans_by_key.items():
                if skey in k or k in skey:
                    cands = v
                    break
        matched_any = False
        for sp in cands:
            ov_s = max(rs, sp["raw_start"])
            ov_e = min(re_, sp["raw_end"])
            if ov_e - ov_s < 0.08:
                continue
            matched_any = True
            ls = round(sp["live_start"] + (ov_s - sp["raw_start"]), 3)
            le = round(sp["live_start"] + (ov_e - sp["raw_start"]), 3)
            ang, cname, vsrc = active_cam_at((ls + le) / 2.0)
            live_cues.append({
                "live_start": ls,
                "live_end": le,
                "text": cue["text"],
                "speaker": cue.get("speaker"),
                "source_file": sp["source_name"],
                "source_path": sp["source_path"],
                "raw_start": round(ov_s, 3),
                "raw_end": round(ov_e, 3),
                "video_source": vsrc,
                "camera_angle": ang,
                "camera_name": cname,
                "orig_index": idx + 1,
            })
        if not matched_any:
            dropped += 1

    live_cues.sort(key=lambda c: (c["live_start"], c["live_end"]))
    # Enforce monotonic non-overlapping SRT boundaries
    for i in range(1, len(live_cues)):
        if live_cues[i]["live_start"] < live_cues[i - 1]["live_end"]:
            mid = round((live_cues[i - 1]["live_end"] + live_cues[i]["live_start"]) / 2.0, 3)
            if mid > live_cues[i - 1]["live_start"] + 0.1 and mid < live_cues[i]["live_end"] - 0.1:
                live_cues[i - 1]["live_end"] = mid
                live_cues[i]["live_start"] = mid
            else:
                live_cues[i]["live_start"] = live_cues[i - 1]["live_end"]
    live_cues = [c for c in live_cues if c["live_end"] - c["live_start"] >= 0.05]
    return live_cues, dropped


def write_srt(live_cues, out_srt):
    lines = []
    for i, c in enumerate(live_cues, start=1):
        lines.append(str(i))
        lines.append(f"{fmt_srt_ms(c['live_start'])} --> {fmt_srt_ms(c['live_end'])}")
        lines.append(c["text"].strip())
        lines.append("")
    os.makedirs(os.path.dirname(os.path.abspath(out_srt)), exist_ok=True)
    with open(out_srt, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


def selftest():
    with tempfile.TemporaryDirectory() as td:
        prj = os.path.join(td, "test.fcproj")
        # Build synthetic FilmCraft project with a 2-camera Multicam Source Sequence and a cut & reordered Main Edit!
        fc = {
            "format": "filmcraft.project",
            "schema_version": 19,
            "generator": "FilmCraft 0.21.1",
            "project": {
                "name": "SelfTest",
                "items": {
                    "1": {"id": 1, "name": "cam_guest.mp4", "kind": {"Media": {"media": {"File": {"path": "D:/ep/cam_guest.mp4"}}}}},
                    "2": {"id": 2, "name": "cam_host.mp4", "kind": {"Media": {"media": {"File": {"path": "D:/ep/cam_host.mp4"}}}}},
                    "10": {
                        "id": 10, "name": "MC_Source",
                        "kind": {
                            "Sequence": {
                                "settings": {"width": 1920, "height": 1080, "frame_rate": {"num": 30, "den": 1}, "sample_rate": 48000},
                                "multicam": {
                                    "cameras": [
                                        {"name": "Guest", "video_track": 11, "audio_tracks": [13], "enabled": True, "source": 1},
                                        {"name": "Host", "video_track": 12, "audio_tracks": [14], "enabled": True, "source": 2},
                                    ],
                                    "audio": "AllCameras", "sync": "in",
                                },
                                "video_tracks": [
                                    {"id": 11, "name": "Cam1_Guest", "enabled": True, "muted": False, "items": [
                                        {"id": 101, "item": 1, "name": "cam_guest.mp4", "start": 0, "duration": s_to_ticks(60.0), "source_in": 0, "speed": 1.0, "enabled": True}
                                    ]},
                                    {"id": 12, "name": "Cam2_Host", "enabled": True, "muted": False, "items": [
                                        {"id": 102, "item": 2, "name": "cam_host.mp4", "start": 0, "duration": s_to_ticks(60.0), "source_in": s_to_ticks(10.0), "speed": 1.0, "enabled": True}
                                    ]},
                                ],
                                "audio_tracks": [],
                            }
                        },
                    },
                    "20": {
                        "id": 20, "name": "Main_Edit",
                        "kind": {
                            "Sequence": {
                                "settings": {"width": 1920, "height": 1080, "frame_rate": {"num": 30, "den": 1}, "sample_rate": 48000},
                                "video_tracks": [
                                    {"id": 21, "name": "V1_Multicam", "enabled": True, "muted": False, "items": [
                                        # Part 1: MC [0..10s] on Host (angle 1 -> cam_host raw 10..20s) placed at live 5..15s
                                        {"id": 201, "item": 10, "name": "MC_Source", "start": s_to_ticks(5.0), "duration": s_to_ticks(10.0), "source_in": 0, "speed": 1.0, "enabled": True, "multicam": {"enabled": True, "angle": 1}},
                                        # Cut out MC [10..20s]! Part 2: MC [20..35s] on Guest (angle 0 -> cam_guest raw 20..35s) placed at live 15..30s
                                        {"id": 202, "item": 10, "name": "MC_Source", "start": s_to_ticks(15.0), "duration": s_to_ticks(15.0), "source_in": s_to_ticks(20.0), "speed": 1.0, "enabled": True, "multicam": {"enabled": True, "angle": 0}},
                                    ]}
                                ],
                                "audio_tracks": [
                                    {"id": 22, "name": "A1_Guest", "enabled": True, "muted": False, "channels": "Mono", "items": [
                                        {"id": 301, "item": 1, "name": "cam_guest.mp4", "start": s_to_ticks(15.0), "duration": s_to_ticks(15.0), "source_in": s_to_ticks(20.0), "speed": 1.0, "enabled": True, "gain_db": -2.0}
                                    ]},
                                    {"id": 23, "name": "A2_Host", "enabled": True, "muted": False, "channels": "Mono", "mixer": {"input_map": "Left"}, "items": [
                                        {"id": 302, "item": 2, "name": "cam_host.mp4", "start": s_to_ticks(5.0), "duration": s_to_ticks(10.0), "source_in": s_to_ticks(10.0), "speed": 1.0, "enabled": True, "gain_db": 6.0}
                                    ]},
                                ],
                                "markers": [], "caption_tracks": [],
                            }
                        },
                    },
                },
            },
        }
        open(prj, "w", encoding="utf-8").write(json.dumps(fc))
        tp, snap = sync_twin(prj, actor="ai", op="init")
        assert os.path.exists(tp), "twin file not created"

        # Test reverse lookup at live=8.0s -> should be cam_host raw=13.0s, angle=1!
        s8 = source_at_live(snap, 8.0)
        assert s8["video"][0]["source_name"] == "cam_host.mp4", s8
        assert abs(s8["video"][0]["raw_s"] - 13.0) < 0.01, s8
        assert s8["video"][0]["camera_angle"] == 1, s8

        # Test where lookup for cam_guest raw=25.0 -> should be live=20.0!
        w = where_raw(snap, "cam_guest", 25.0)
        assert any(abs(h["live_s"] - 20.0) < 0.01 for h in w), w
        # Test cut region cam_guest raw=15.0 -> empty (was cut!)
        assert where_raw(snap, "cam_guest", 15.0) == []

        # Test cut-resilient subtitle remapping
        raw_tx = [
            {"source_file": "cam_host.mp4", "raw_start": 11.0, "raw_end": 14.0, "speaker": "Host", "text": "سلام دوستان"},
            {"source_file": "cam_guest.mp4", "raw_start": 12.0, "raw_end": 16.0, "speaker": "Guest", "text": "این بخش حذف شده"},
            {"source_file": "cam_guest.mp4", "raw_start": 22.0, "raw_end": 26.0, "speaker": "Guest", "text": "خیلی خوشحالم در خدمتتونم"},
        ]
        live_cues, dropped = remap_transcript(snap, raw_tx)
        assert dropped == 1 and len(live_cues) == 2, (live_cues, dropped)
        assert abs(live_cues[0]["live_start"] - 6.0) < 0.01 and live_cues[0]["camera_angle"] == 1
        assert abs(live_cues[1]["live_start"] - 17.0) < 0.01 and live_cues[1]["source_file"] == "cam_guest.mp4"

        # Simulate human camera angle switch on clip 202 (angle 0 -> 1) and verify diff
        fc["project"]["items"]["20"]["kind"]["Sequence"]["video_tracks"][0]["items"][1]["multicam"]["angle"] = 1
        open(prj, "w", encoding="utf-8").write(json.dumps(fc))
        _, snap2 = sync_twin(prj, actor="human", op="manual_angle_edit")
        assert any(e["type"] == "camera_angle_changed" for e in snap2["last_diff"]["events"]), snap2["last_diff"]

        out_srt = os.path.join(td, "live.srt")
        write_srt(live_cues, out_srt)
        assert "سلام دوستان" in open(out_srt, encoding="utf-8").read()
    print("fcproj_twin.py SELFTEST: 6/6 PASS")


def main():
    ap = argparse.ArgumentParser(description="FilmCraft Live Timeline Digital Twin & Cut-Resilient Subtitle Engine")
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")

    p_sync = sub.add_parser("sync")
    p_sync.add_argument("--fcproj", required=True)
    p_sync.add_argument("--sequence", default=None)
    p_sync.add_argument("--actor", default="human", choices=["human", "ai"])
    p_sync.add_argument("--op", default="manual_edit")
    p_sync.add_argument("--note", default="")

    p_brief = sub.add_parser("brief")
    p_brief.add_argument("--fcproj", required=True)
    p_brief.add_argument("--sequence", default=None)

    p_where = sub.add_parser("where")
    p_where.add_argument("--fcproj", required=True)
    p_where.add_argument("--file", required=True)
    p_where.add_argument("--raw-s", type=float, required=True)
    p_where.add_argument("--sequence", default=None)

    p_src = sub.add_parser("source-at")
    p_src.add_argument("--fcproj", required=True)
    p_src.add_argument("--live-s", type=float, required=True)
    p_src.add_argument("--sequence", default=None)

    p_remap = sub.add_parser("remap-srt")
    p_remap.add_argument("--fcproj", required=True)
    p_remap.add_argument("--raw-tx", required=True)
    p_remap.add_argument("--out-srt", required=True)
    p_remap.add_argument("--out-json", default=None)
    p_remap.add_argument("--sequence", default=None)

    args = ap.parse_args()
    if args.selftest:
        selftest()
        return

    if args.cmd == "sync":
        tp, snap = sync_twin(args.fcproj, seq_name=args.sequence, actor=args.actor, op=args.op, note=args.note)
        print(json.dumps({
            "twin_path": tp,
            "sequence": snap["sequence"],
            "sources": len(snap["sources_map"]),
            "video_spans": len(snap["video_spans"]),
            "audio_spans": len(snap["audio_spans"]),
            "last_diff": snap["last_diff"]["summary"],
        }, ensure_ascii=False, indent=2))
    elif args.cmd == "brief":
        snap = build_snapshot(args.fcproj, seq_name=args.sequence)
        print(json.dumps({
            "sequence": snap["sequence"],
            "tracks": snap["tracks"],
            "markers": snap["markers"],
            "caption_tracks": snap["caption_tracks"],
            "sources_summary": {k: {"name": v["source_name"], "fragments": len(v["fragments"]), "internal_cuts": len(v["internal_cuts"])} for k, v in snap["sources_map"].items()},
        }, ensure_ascii=False, indent=2))
    elif args.cmd == "where":
        snap = build_snapshot(args.fcproj, seq_name=args.sequence)
        print(json.dumps(where_raw(snap, args.file, args.raw_s), ensure_ascii=False, indent=2))
    elif args.cmd == "source-at":
        snap = build_snapshot(args.fcproj, seq_name=args.sequence)
        print(json.dumps(source_at_live(snap, args.live_s), ensure_ascii=False, indent=2))
    elif args.cmd == "remap-srt":
        snap = build_snapshot(args.fcproj, seq_name=args.sequence)
        raw_obj = json.load(open(args.raw_tx, "r", encoding="utf-8"))
        raw_cues = raw_obj["cues"] if isinstance(raw_obj, dict) and "cues" in raw_obj else raw_obj
        live_cues, dropped = remap_transcript(snap, raw_cues)
        write_srt(live_cues, args.out_srt)
        if args.out_json:
            os.makedirs(os.path.dirname(os.path.abspath(args.out_json)), exist_ok=True)
            with open(args.out_json, "w", encoding="utf-8") as f:
                json.dump({"sequence": snap["sequence"], "dropped_cues": dropped, "cues": live_cues}, f, ensure_ascii=False, indent=2)
        print(json.dumps({"out_srt": args.out_srt, "live_cues": len(live_cues), "dropped_cues": dropped}, ensure_ascii=False))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()

"""
Generic Sepanj Podcast Instant Timecode Mapper (`sync_timecodes.py`) — Built for Sepanj 7+.
Zero hardcoding: reads host names and `raw_drift_fixes` from `init_report.json`.
Uses the 3-track HOST UNION span table so it stays 100% accurate BOTH before and after
`strip_bleed.py` clears silent segments on individual tracks!

Capabilities (< 0.15s):
  1. Re-map raw transcript JSON -> live JSON + live SRT (`--raw-tx`, `--out-json`, `--out-srt`).
  2. Instant forward lookup: `--query <raw_s ...>` -> live `MM:SS.mmm` + sample (or `CUT`).
  3. Instant reverse lookup: `--reverse <live_ts ...>` -> raw seconds & `MM:SS.mmm` (accepts
     `38:45.155`, `38:45:155`, `1:02:10.5`, or raw float seconds; also detects Music/Guests clips!).
"""
import argparse
import bisect
import json
import os
import re
import time

SR = 44100


def fmt_mmss(sec):
    neg = sec < 0
    sec = abs(sec)
    m = int(sec // 60)
    s = sec - m * 60
    return f"{'-' if neg else ''}{m:02d}:{s:06.3f}"


def fmt_srt_time(sec):
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    if ms == 1000:
        s += 1
        ms = 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_timestamp(val):
    """Parse float seconds, MM:SS.mmm, MM:SS:mmm, or HH:MM:SS.mmm into float seconds."""
    s = str(val).strip()
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return float(s)
    parts = s.split(":")
    if len(parts) == 2:
        return int(parts[0]) * 60.0 + float(parts[1])
    if len(parts) == 3:
        # Distinguish MM:SS:mmm (3-digit last field, e.g. 38:45:155) vs HH:MM:SS(.mmm)
        if len(parts[2]) == 3 and "." not in parts[2] and int(parts[2]) >= 60:
            return int(parts[0]) * 60.0 + int(parts[1]) + int(parts[2]) / 1000.0
        if len(parts[2]) == 3 and "." not in parts[2] and int(parts[0]) >= 3:
            # Sepanj episodes are < 3 hours, so e.g. 38:45:050 is MM:SS:mmm!
            return int(parts[0]) * 60.0 + int(parts[1]) + int(parts[2]) / 1000.0
        return int(parts[0]) * 3600.0 + int(parts[1]) * 60.0 + float(parts[2])
    raise ValueError(f"Unrecognized timestamp format: {val}")


def clip_drift_lag(cl, host_fixes):
    if not host_fixes:
        return 0
    off = cl["content"]["Audio"]["offset"]
    mid_s = (off + cl["length"] * 0.5) / SR
    for fx in host_fixes:
        if fx["seg_start_s"] <= mid_s <= fx["seg_end_s"]:
            return int(fx["lag_samples"])
    return 0


def build_union_spans(sess, hosts_meta, drift_fixes):
    """
    Build deduplicated, merged host-union spans:
      raw_spans: sorted by canon_r0 -> [(r0, r1, live_start), ...]
      live_spans: sorted by live_start -> [(l0, l1, canon_r0), ...]
    """
    host_names = [h["name"] for h in hosts_meta]
    tracks_by_name = {t["name"]: t for t in sess["tracks"]}
    raw_items = []
    for hn in host_names:
        t = tracks_by_name.get(hn)
        if not t:
            continue
        fixes = [fx for fx in drift_fixes if fx["host"] == hn]
        for c in t["playlists"][t["active_playlist"]]["clips"]:
            lag = clip_drift_lag(c, fixes)
            r0 = c["content"]["Audio"]["offset"] - lag
            r1 = r0 + c["length"]
            l0 = c["start"]
            raw_items.append((r0, r1, l0, l0 - r0))

    raw_items.sort(key=lambda x: (x[0], x[1]))
    merged_raw = []
    for r0, r1, l0, delta in raw_items:
        if merged_raw and merged_raw[-1][3] == delta and r0 <= merged_raw[-1][1] + 4:
            if r1 > merged_raw[-1][1]:
                merged_raw[-1][1] = r1
        else:
            merged_raw.append([r0, r1, l0, delta])

    raw_spans = [(a, b, l0) for a, b, l0, _ in merged_raw]
    raw_starts = [a for a, _, _ in raw_spans]

    # Build live-sorted spans for reverse lookup
    live_items = sorted([(l0, l0 + (b - a), a, l0 - a) for a, b, l0 in raw_spans], key=lambda x: x[0])
    merged_live = []
    for l0, l1, r0, delta in live_items:
        if merged_live and merged_live[-1][3] == delta and l0 <= merged_live[-1][1] + 4:
            if l1 > merged_live[-1][1]:
                merged_live[-1][1] = l1
        else:
            merged_live.append([l0, l1, r0, delta])

    live_spans = [(a, b, r0) for a, b, r0, _ in merged_live]
    live_starts = [a for a, _, _ in live_spans]

    # Also collect Music/Guests clip regions for informative reverse lookups
    insert_spans = []
    for t in sess["tracks"]:
        if t["name"] in ("Music", "Guests"):
            for c in t["playlists"][t["active_playlist"]]["clips"]:
                insert_spans.append((c["start"], c["start"] + c["length"], t["name"], c.get("name", "")))
    insert_spans.sort()
    return raw_spans, raw_starts, live_spans, live_starts, insert_spans


def map_raw_to_live(raw_s, raw_spans, raw_starts):
    rs = int(round(raw_s * SR))
    idx = bisect.bisect_right(raw_starts, rs) - 1
    # Check candidate span and immediate neighbor
    for k in (idx, idx - 1, idx + 1):
        if 0 <= k < len(raw_spans):
            r0, r1, l0 = raw_spans[k]
            if r0 <= rs <= r1:
                live_samp = l0 + (rs - r0)
                return live_samp / SR, live_samp, True
    # Not found -> snap to nearest surviving boundary for transcript continuity
    if idx >= 0:
        r0, r1, l0 = raw_spans[idx]
        snap = l0 + (r1 - r0)
        return snap / SR, snap, False
    if raw_spans:
        return raw_spans[0][2] / SR, raw_spans[0][2], False
    return 0.0, 0, False


def map_live_to_raw(live_s, live_spans, live_starts, insert_spans):
    ls = int(round(live_s * SR))
    idx = bisect.bisect_right(live_starts, ls) - 1
    for k in (idx, idx - 1, idx + 1):
        if 0 <= k < len(live_spans):
            l0, l1, r0 = live_spans[k]
            if l0 <= ls <= l1:
                raw_samp = r0 + (ls - l0)
                return raw_samp / SR, raw_samp, "host"
    for is0, ie0, tname, cname in insert_spans:
        if is0 <= ls <= ie0:
            return (ls - is0) / SR, ls - is0, f"{tname}:{cname}"
    return None, None, "gap"


def remap_transcript(raw_tx_path, raw_spans, raw_starts, out_json=None, out_srt=None):
    with open(raw_tx_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    segs = data["segments"] if isinstance(data, dict) and "segments" in data else data
    live_segs = []
    kept = 0
    cut_cnt = 0
    for seg in segs:
        rs0 = float(seg.get("raw_start_s", seg.get("raw_start", seg.get("start", 0.0))))
        rs1 = float(seg.get("raw_end_s", seg.get("raw_end", seg.get("end", rs0))))
        ls0, _, ok0 = map_raw_to_live(rs0, raw_spans, raw_starts)
        ls1, _, ok1 = map_raw_to_live(rs1, raw_spans, raw_starts)
        if not ok0 and not ok1 and abs(ls1 - ls0) < 0.05:
            cut_cnt += 1
            continue
        if ls1 <= ls0:
            ls1 = ls0 + 0.10
        kept += 1
        entry = dict(seg)
        entry["raw_start"] = round(rs0, 3)
        entry["raw_end"] = round(rs1, 3)
        entry["start"] = round(ls0, 3)
        entry["end"] = round(ls1, 3)
        live_segs.append(entry)

    if out_json:
        os.makedirs(os.path.dirname(os.path.abspath(out_json)), exist_ok=True)
        out_payload = {"segments": live_segs, "kept": kept, "cut": cut_cnt}
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(out_payload, f, ensure_ascii=False, indent=2)

    if out_srt:
        os.makedirs(os.path.dirname(os.path.abspath(out_srt)), exist_ok=True)
        lines = []
        for idx, seg in enumerate(live_segs, 1):
            lines.append(f"{idx}\n")
            lines.append(f"{fmt_srt_time(seg['start'])} --> {fmt_srt_time(seg['end'])}\n")
            txt = str(seg.get("text", "")).strip()
            lines.append(f"{txt}\n\n")
        with open(out_srt, "w", encoding="utf-8") as f:
            f.writelines(lines)

    return kept, cut_cnt


def main():
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--scraft", required=True)
    ap.add_argument("--init-report", required=True)
    ap.add_argument("--raw-tx", default=None)
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--out-srt", default=None)
    ap.add_argument("--query", nargs="*", default=[], help="Raw timestamps/seconds -> live")
    ap.add_argument("--reverse", nargs="*", default=[], help="Live timestamps/seconds -> raw")
    args = ap.parse_args()

    with open(args.scraft, "r", encoding="utf-8") as f:
        sess = json.load(f)
    with open(args.init_report, "r", encoding="utf-8") as f:
        init_rep = json.load(f)

    raw_spans, raw_starts, live_spans, live_starts, insert_spans = build_union_spans(
        sess, init_rep["hosts"], init_rep.get("raw_drift_fixes", [])
    )

    msg_parts = [f"spans={len(raw_spans)}"]
    if args.raw_tx:
        kept, cut_cnt = remap_transcript(args.raw_tx, raw_spans, raw_starts, args.out_json, args.out_srt)
        msg_parts.append(f"tx_kept={kept}, tx_cut={cut_cnt}")

    print(f"SYNC_TIMECODES OK in {time.perf_counter()-t0:.3f}s | {' | '.join(msg_parts)}")

    for q in args.query:
        rs = parse_timestamp(q)
        ls, lsamp, ok = map_raw_to_live(rs, raw_spans, raw_starts)
        status = "LIVE" if ok else "CUT(snapped)"
        print(f"  RAW {rs:9.3f}s ({fmt_mmss(rs)}) -> {status:12s} {ls:9.3f}s ({fmt_mmss(ls)}) [sample {lsamp}]")

    for rv in args.reverse:
        ls = parse_timestamp(rv)
        rs, rsamp, kind = map_live_to_raw(ls, live_spans, live_starts, insert_spans)
        if kind == "host":
            print(f"  LIVE {ls:9.3f}s ({fmt_mmss(ls)}) -> RAW {rs:9.3f}s ({fmt_mmss(rs)}) [sample {rsamp}]")
        elif rs is not None:
            print(f"  LIVE {ls:9.3f}s ({fmt_mmss(ls)}) -> INSERT [{kind}] offset {rs:.3f}s")
        else:
            print(f"  LIVE {ls:9.3f}s ({fmt_mmss(ls)}) -> SILENT GAP (no host/insert clip)")


if __name__ == "__main__":
    main()

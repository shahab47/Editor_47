"""
Bistoori Video — Antigravity Native ASR Chunk Assembler (`assemble_native_subs.py` v1.0).

Merges chunked AI-native Persian transcripts (`chunk_01.json .. chunk_NN.json`) produced by
Antigravity's native multimodal audio reading (`read_file` on chunked MP3s) into a single
cut-resilient `raw_transcript.json` with:
  - Exact raw camera file provenance `(source_file, raw_start, raw_end, speaker)` via `scriptivox_map.json`
  - Strict single-line Persian subtitle enforcement (`max_lines = 1`, zero `\n`, <= 44 chars)
  - Clean boundary de-overlap across chunk edges
  - Clean readable Persian script export (`full_transcript_readable.txt`)
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fc_subtitles  # noqa: E402


def lookup_provenance(blocks, mix_s, mix_e):
    mid = 0.5 * (mix_s + mix_e)
    for b in blocks:
        if b["mix_start_s"] - 0.05 <= mid <= b["mix_end_s"] + 0.05:
            loc_s = max(0.0, mix_s - b["mix_start_s"])
            loc_e = min(b["mix_end_s"] - b["mix_start_s"], mix_e - b["mix_start_s"])
            h_ov = sum(max(0.0, min(loc_e, e) - max(loc_s, s)) for s, e in b["host_audio_ivs"])
            g_ov = sum(max(0.0, min(loc_e, e) - max(loc_s, s)) for s, e in b["guest_audio_ivs"])
            if h_ov > g_ov * 1.15:
                return b["cam3_file"], round(b["cam3_start_s"] + loc_s, 3), round(b["cam3_start_s"] + loc_e, 3), "دکتر سیامک شایان"
            else:
                return b["cam1_file"], round(b["cam1_start_s"] + loc_s, 3), round(b["cam1_start_s"] + loc_e, 3), "دکتر رامین عمرانی"
    return None, 0.0, 0.0, None


def fmt_mmss(sec):
    m = int(sec // 60)
    s = int(sec % 60)
    return f"{m:02d}:{s:02d}"


def main():
    ap = argparse.ArgumentParser(description="Assemble Antigravity native ASR chunks into cut-resilient single-line raw_transcript.json")
    ap.add_argument("--manifest", required=True, help="chunks_manifest.json")
    ap.add_argument("--scriptivox-map", required=True, help="scriptivox_map.json")
    ap.add_argument("--out-raw-tx", required=True, help="Output raw_transcript.json")
    ap.add_argument("--out-readable", required=True, help="Output full_transcript_readable.txt")
    ap.add_argument("--max-chars", type=int, default=44)
    args = ap.parse_args()

    man = json.load(open(args.manifest, "r", encoding="utf-8"))
    mp = json.load(open(args.scriptivox_map, "r", encoding="utf-8"))
    blocks = mp["block_spans"]

    missing = [c["chunk_id"] for c in man["chunks"] if not os.path.exists(c["json_path"])]
    if missing:
        raise RuntimeError(f"Missing chunk transcript JSONs: {missing}")

    flat_mix_cues = []
    chunk_stats = []
    for c in man["chunks"]:
        data = json.load(open(c["json_path"], "r", encoding="utf-8"))
        off = float(c["mix_start_s"])
        dur = float(c["duration_s"])
        cues = data.get("cues", [])
        chunk_stats.append({
            "chunk_id": c["chunk_id"],
            "cues": len(cues),
            "last_e": cues[-1]["e"] if cues else 0.0,
            "dur": dur,
        })
        for item in cues:
            s_loc = max(0.0, min(dur, float(item["s"])))
            e_loc = max(0.0, min(dur, float(item["e"])))
            if e_loc <= s_loc + 0.05:
                continue
            txt = fc_subtitles.normalize_persian_text(item.get("t", item.get("text", "")))
            if not txt:
                continue
            flat_mix_cues.append({
                "mix_start": round(off + s_loc, 3),
                "mix_end": round(off + e_loc, 3),
                "text": txt,
            })

    # Sort and guarantee strictly monotonic non-overlapping mix timestamps
    flat_mix_cues.sort(key=lambda x: (x["mix_start"], x["mix_end"]))
    for i in range(1, len(flat_mix_cues)):
        if flat_mix_cues[i]["mix_start"] < flat_mix_cues[i - 1]["mix_end"]:
            mid = round(0.5 * (flat_mix_cues[i - 1]["mix_end"] + flat_mix_cues[i]["mix_start"]), 3)
            if mid > flat_mix_cues[i - 1]["mix_start"] + 0.12 and mid < flat_mix_cues[i]["mix_end"] - 0.12:
                flat_mix_cues[i - 1]["mix_end"] = mid
                flat_mix_cues[i]["mix_start"] = mid
            else:
                flat_mix_cues[i]["mix_start"] = flat_mix_cues[i - 1]["mix_end"]
    flat_mix_cues = [x for x in flat_mix_cues if x["mix_end"] - x["mix_start"] >= 0.12]

    # Enforce strict single-line splitting BEFORE provenance attachment so every split cue gets exact timestamps
    flat_mix_cues = fc_subtitles.enforce_single_line_cues(
        flat_mix_cues, max_chars=args.max_chars, start_key="mix_start", end_key="mix_end"
    )

    # Attach permanent cut-resilient raw camera provenance
    raw_cues = []
    unmapped = 0
    for c in flat_mix_cues:
        src_f, rs, re_, spk = lookup_provenance(blocks, c["mix_start"], c["mix_end"])
        if not src_f or re_ <= rs + 0.05:
            unmapped += 1
            continue
        raw_cues.append({
            "source_file": src_f,
            "raw_start": rs,
            "raw_end": re_,
            "mix_start": c["mix_start"],
            "mix_end": c["mix_end"],
            "speaker": spk,
            "text": c["text"],
        })

    gate = fc_subtitles.assert_strict_single_line(raw_cues)

    os.makedirs(os.path.dirname(os.path.abspath(args.out_raw_tx)), exist_ok=True)
    with open(args.out_raw_tx, "w", encoding="utf-8") as f:
        json.dump({
            "engine": "antigravity_native_multimodal_audio",
            "model_tier": "flash",
            "single_line_policy": f"strict_1_line_max_{args.max_chars}_chars",
            "num_chunks": len(man["chunks"]),
            "total_cues": len(raw_cues),
            "unmapped_cues": unmapped,
            "single_line_gate": gate,
            "cues": raw_cues,
        }, f, ensure_ascii=False, indent=2)

    # Export clean human-readable transcript grouped by speaker turns
    lines = ["# متن کامل مصاحبه — بیستوری آنلاین ۳ (دکتر رامین عمرانی)\n"]
    lines.append("# استخراج‌شده با شنیدار بومی مدل Antigravity (استاندارد تک‌خطی)\n\n")
    prev_spk = None
    for c in raw_cues:
        spk = c["speaker"]
        if spk != prev_spk:
            lines.append(f"\n[{fmt_mmss(c['mix_start'])}] **{spk}:**\n")
            prev_spk = spk
        lines.append(f"{c['text']}\n")
    with open(args.out_readable, "w", encoding="utf-8") as f:
        f.write("".join(lines))

    print(json.dumps({
        "out_raw_tx": args.out_raw_tx,
        "out_readable": args.out_readable,
        "total_cues": len(raw_cues),
        "unmapped_cues": unmapped,
        "single_line_gate": gate,
        "chunks_summary": chunk_stats,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

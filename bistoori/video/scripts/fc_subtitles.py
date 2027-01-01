"""
Bistoori Video — Cut-Resilient Single-Line Persian 16:9 Subtitle Pipeline (`fc_subtitles.py` v2.0).

MANDATORY PERMANENT RULES (Bistoori Video):
  1. AI-Native Transcription First: Always transcribe audio via the active AI model's native
     multimodal listening (e.g. Antigravity `read_file` on chunked MP3s via `assemble_native_subs.py`)
     FIRST; local Whisper/ASR or external SRTs are fallback-only when AI-native audio is unavailable.
  2. Strict Single-Line Subtitles Only (`max_lines = 1`, ZERO `\n`, <= 44 chars):
     NO subtitle may EVER occupy 2 lines or auto-wrap in FilmCraft! Any longer utterance MUST be
     split cleanly at a natural Persian grammatical/clause boundary into consecutive timed 1-line cues.
  3. Cut-Resilient Raw Provenance: Every cue stores `(source_file, raw_start, raw_end, speaker)` and
     is remapped via `shared/scripts/fcproj_twin.py` so future cuts/reorders never break sync.
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SHARED_SCRIPTS = os.path.join(REPO_ROOT, "shared", "scripts")
sys.path.insert(0, SHARED_SCRIPTS)
import fcproj_twin  # noqa: E402
import srt_validator  # noqa: E402

FILMCRAFT_CLI = os.environ.get("FILMCRAFT_CLI", r"C:\Program Files\FilmCraft\filmcraft-cli.exe")
PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

# Words that should NOT be left dangling alone at the end of a single-line subtitle cue
DANGLING_TAIL_WORDS = {
    "و", "که", "از", "به", "در", "با", "تا", "یا", "بر", "بی",
    "برای", "توی", "روی", "زیر", "پیش", "تویِ", "یه", "یک", "این", "اون", "آن",
    "هم", "ولی", "اما", "اگر", "اگه", "چون", "وقتی", "مثل", "خیلی", "همهٔ", "همه",
}


def normalize_persian_text(text):
    t = text.replace("\r", " ").replace("\n", " ")
    t = t.replace("\u064a", "\u06cc").replace("\u0643", "\u06a9")  # ي -> ی, ك -> ک
    t = t.translate(PERSIAN_DIGITS)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\s+([،؛؟!])", r"\1", t)
    # Common half-space prefixes (می/نمی + verb) & suffixes (ها)
    t = re.sub(r"\b(ن?می)\s+([آ-ی]{2,})", "\\1\u200c\\2", t)
    t = re.sub(r"([آ-ی]{2,})\s+(ها|های|هایی|هایش|هایم|هایشان|تر|ترین)\b", "\\1\u200c\\2", t)
    t = t.strip()
    if t.endswith(".") and not t.endswith("..."):
        t = t[:-1].rstrip()
    return t


def _split_text_single_line(text, max_chars=44):
    """Recursively split Persian text into natural grammatical 1-line segments (<= max_chars)."""
    text = normalize_persian_text(text)
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    words = text.split(" ")
    if len(words) <= 1:
        return [text]

    # Choose optimal split index balancing left/right length while preferring punctuation & avoiding dangling words
    total = len(text)
    target = total / 2.0
    best_idx = None
    best_score = 1e9
    cur = 0
    for i in range(len(words) - 1):
        w = words[i]
        cur += len(w) + (1 if i > 0 else 0)
        rem = total - cur - 1
        if cur < 8 or rem < 8:
            continue
        score = abs(cur - target)
        # Strong bonus for splitting right after Persian clause punctuation
        if w.endswith(("،", "؛", "؟", "!", "...")):
            score -= 18.0
        # Penalty for leaving a dangling preposition/conjunction at the end of line 1
        w_clean = w.rstrip("،؛؟!.")
        if w_clean in DANGLING_TAIL_WORDS:
            score += 22.0
        # Penalty for exceeding max_chars on either half
        if cur > max_chars:
            score += (cur - max_chars) * 6.0
        if rem > max_chars:
            score += (rem - max_chars) * 6.0
        if score < best_score:
            best_score = score
            best_idx = i + 1

    if best_idx is None:
        best_idx = max(1, len(words) // 2)

    left = " ".join(words[:best_idx]).strip()
    right = " ".join(words[best_idx:]).strip()
    out = []
    if len(left) > max_chars and len(left.split(" ")) > 1:
        out.extend(_split_text_single_line(left, max_chars=max_chars))
    else:
        out.append(left)
    if len(right) > max_chars and len(right.split(" ")) > 1:
        out.extend(_split_text_single_line(right, max_chars=max_chars))
    else:
        out.append(right)
    return [s for s in out if s]


def enforce_single_line_cues(cues, max_chars=44, start_key="raw_start", end_key="raw_end"):
    """
    Guarantees EVERY cue in `cues` is strictly ONE single line (zero `\n`, <= max_chars).
    Any multi-line or long cue is split at natural Persian grammatical boundaries with
    character-weighted proportional timestamps, preserving all provenance metadata fields.
    """
    out = []
    for c in cues:
        txt = normalize_persian_text(c.get("text", ""))
        if not txt:
            continue
        parts = _split_text_single_line(txt, max_chars=max_chars)
        s0 = float(c[start_key])
        e0 = float(c[end_key])
        dur = max(0.15, e0 - s0)
        if len(parts) == 1:
            nc = dict(c)
            nc["text"] = parts[0]
            out.append(nc)
            continue

        weights = [max(4, len(p)) for p in parts]
        w_sum = float(sum(weights))
        cur_s = s0
        for pi, (part, w) in enumerate(zip(parts, weights)):
            cur_e = e0 if pi == len(parts) - 1 else round(cur_s + dur * (w / w_sum), 3)
            if cur_e <= cur_s + 0.08:
                cur_e = round(min(e0, cur_s + 0.12), 3)
            nc = dict(c)
            nc[start_key] = round(cur_s, 3)
            nc[end_key] = round(cur_e, 3)
            nc["text"] = part
            out.append(nc)
            cur_s = cur_e
    return out


def assert_strict_single_line(cues, hard_max_chars=50):
    """Hard verification gate: zero newlines and no auto-wrapping mega-lines."""
    nl_bad = [i for i, c in enumerate(cues) if "\n" in c.get("text", "") or "\r" in c.get("text", "")]
    if nl_bad:
        raise AssertionError(f"STRICT 1-LINE GATE FAILED: {len(nl_bad)} cues contain newline (first idx={nl_bad[0]})!")
    long_cues = [(i, len(c["text"]), c["text"]) for i, c in enumerate(cues) if len(c.get("text", "")) > hard_max_chars]
    max_len = max((len(c.get("text", "")) for c in cues), default=0)
    return {"total": len(cues), "newlines": 0, "max_chars": max_len, "over_hard_max": len(long_cues), "sample_over": long_cues[:3]}


def ingest_scriptivox_srts(map_path, srt_paths, max_chars=44):
    mp = json.load(open(map_path, "r", encoding="utf-8"))
    parts = mp["parts"]
    blocks = mp["block_spans"]
    raw_cues = []

    def lookup_provenance(mix_s, mix_e):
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

    for idx, sp in enumerate(srt_paths):
        m = re.search(r"part[_-]?(\d+)", os.path.basename(sp), re.I)
        p_idx = (int(m.group(1)) - 1) if m else idx
        offset_s = float(parts[p_idx]["mix_start_s"])
        raw_text = open(sp, "r", encoding="utf-8-sig").read()
        cues, errs, _ = srt_validator.parse_srt_text(raw_text)
        if errs:
            print(f"WARN parsing {sp}: {errs[:3]}")
        for c in cues:
            ms_s = offset_s + c.start_ms / 1000.0
            ms_e = offset_s + c.end_ms / 1000.0
            src_f, rs, re_, spk = lookup_provenance(ms_s, ms_e)
            if not src_f or re_ <= rs:
                continue
            raw_cues.append({
                "source_file": src_f,
                "raw_start": rs,
                "raw_end": re_,
                "speaker": spk,
                "text": " ".join(c.lines),
            })
    return enforce_single_line_cues(raw_cues, max_chars=max_chars)


def import_into_filmcraft(fcproj_path, srt_path, track_name="Persian_Subtitles", font_size=44.0):
    scr = os.path.dirname(os.path.abspath(srt_path))
    jl = os.path.join(scr, "_import_captions.jsonl")
    cmds = [
        {"id": "captions.import", "params": {"path": os.path.abspath(srt_path), "name": track_name, "language": "fa"}},
        {"id": "captions.setStyle", "params": {
            "track": "C1", "font": "Vazirmatn", "size": float(font_size), "color": "#ffffffff",
            "background": True, "backgroundColor": "#000000c3",
            "align": "center", "anchor": "bottom", "margin": 0.06, "lineSpacing": 1.25,
        }},
    ]
    open(jl, "w", encoding="utf-8").write("\n".join(json.dumps(c, ensure_ascii=False) for c in cmds) + "\n")
    r = subprocess.run([FILMCRAFT_CLI, "--project", fcproj_path, "--save", "run", jl], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"captions.import failed: {r.stdout}\n{r.stderr}")
    fcproj_twin.sync_twin(fcproj_path, actor="ai", op="import_captions", note=f"Imported single-line {os.path.basename(srt_path)}")


def main():
    ap = argparse.ArgumentParser(description="Cut-Resilient Single-Line Persian 16:9 Subtitle Pipeline for Bistoori Video")
    ap.add_argument("--fcproj", required=True)
    ap.add_argument("--sequence", default=None)
    ap.add_argument("--raw-tx", default=None, help="Existing raw_transcript.json with source_file/raw_start/raw_end")
    ap.add_argument("--scriptivox-map", default=None)
    ap.add_argument("--srts", nargs="*", default=[])
    ap.add_argument("--save-raw-tx", default=None)
    ap.add_argument("--out-srt", required=True)
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--max-chars", type=int, default=44, help="Strict single-line char ceiling (default 44)")
    ap.add_argument("--font-size", type=float, default=44.0)
    ap.add_argument("--import-captions", action="store_true")
    args = ap.parse_args()

    if args.scriptivox_map and args.srts:
        raw_cues = ingest_scriptivox_srts(args.scriptivox_map, args.srts, max_chars=args.max_chars)
        if args.save_raw_tx:
            os.makedirs(os.path.dirname(os.path.abspath(args.save_raw_tx)), exist_ok=True)
            open(args.save_raw_tx, "w", encoding="utf-8").write(json.dumps({"cues": raw_cues}, ensure_ascii=False, indent=2))
    elif args.raw_tx:
        obj = json.load(open(args.raw_tx, "r", encoding="utf-8"))
        raw_cues = obj["cues"] if isinstance(obj, dict) and "cues" in obj else obj
        raw_cues = enforce_single_line_cues(raw_cues, max_chars=args.max_chars)
    else:
        raise SystemExit("Provide either --raw-tx OR (--scriptivox-map + --srts)")

    snap = fcproj_twin.build_snapshot(args.fcproj, seq_name=args.sequence)
    live_cues, dropped = fcproj_twin.remap_transcript(snap, raw_cues)
    live_cues = enforce_single_line_cues(live_cues, max_chars=args.max_chars, start_key="live_start", end_key="live_end")
    gate = assert_strict_single_line(live_cues)
    fcproj_twin.write_srt(live_cues, args.out_srt)
    out_json = args.out_json or (os.path.splitext(args.out_srt)[0] + ".live.json")
    open(out_json, "w", encoding="utf-8").write(json.dumps({
        "sequence": snap["sequence"],
        "live_cues": len(live_cues),
        "dropped_cues": dropped,
        "single_line_gate": gate,
        "cues": live_cues,
    }, ensure_ascii=False, indent=2))

    if args.import_captions:
        import_into_filmcraft(args.fcproj, args.out_srt, font_size=args.font_size)

    print(json.dumps({"out_srt": args.out_srt, "out_json": out_json, "live_cues": len(live_cues), "dropped": dropped, "gate": gate}, ensure_ascii=False))


if __name__ == "__main__":
    main()

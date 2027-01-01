"""
Bistoori Video — 3-Tier Persian ASR & Subtitle Pipeline (`transcribe_bistoori.py` v2.0).

Follows the universal Editor_47 3-tier ASR policy (`shared/docs/asr_policy.md`):
  Tier 1 (Default)   : TinyASR (`packages/tinyasr`, offline INT4, Persian `fa` / `en-fa`)
  Tier 2 (Secondary) : Active AI Model (e.g. Antigravity native listening, exit 20 handoff)
  Tier 3 (Tertiary)  : Local Whisper (`whisper.cpp` CUDA/CPU -> `faster-whisper`)

Maps EVERY word and subtitle cue back to its exact raw camera file (`source_file`,
`raw_start`, `raw_end`, `speaker`) via `scriptivox_map.json`.

Outputs:
  - Cached per-part ASR JSONs (`04_transcripts/asr_cache/<engine>_part_XX.json`) — Listen-Once!
  - `04_transcripts/raw_transcript.json` (cut-resilient cues with raw-file provenance)
  - `04_transcripts/full_transcript_readable.txt` (timestamped readable script for teaser curation)
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SHARED_SCRIPTS = os.path.join(REPO_ROOT, "shared", "scripts")
sys.path.insert(0, SHARED_SCRIPTS)

import asr_transcribe  # noqa: E402

WHISPER_DIR = os.environ.get("WHISPER_CPP_DIR", r"C:\Users\shkh\.cache\whisper_cpp_cuda")
WHISPER_CLI = os.path.join(WHISPER_DIR, "whisper-cli.exe")
WHISPER_MODEL = os.path.join(WHISPER_DIR, "ggml-large-v3-turbo-q5_0.bin")

DEFAULT_PROMPT = (
    "دوستان عزیز سلام، با یک اپیزود تازه از پادکست بیستوری و مجلهٔ دندانه در خدمت شما هستیم. "
    "این سومین اپیزود آنلاین ماست. مصاحبهٔ دکتر سیامک شایان با دکتر رامین عمرانی، "
    "دندان‌پزشک و متخصص پریودنتیست و داور فوتبال در فرانسه. موضوعات: دندان‌پزشکی، "
    "مهاجرت به فرانسه، داوری فوتبال، کوهنوردی در کلمبیا، تاجیکستان، ایران، شعر مهرت از دل کی برون کنم."
)

PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

# Domain & common Whisper Persian ASR spelling corrections (safe, surgical fixes)
LEXICON_FIXES = [
    (r"پاکست|تاکست|فاتکست|فادکست|پاد\s+کست", "پادکست"),
    (r"اپیزوت", "اپیزود"),
    (r"بیس\s*توری|بیست\s+وری|بیستوری", "بیستوری"),
    (r"سوامین|سوومین", "سومین"),
    (r"رامیل\s+امرانی|رامین\s+امرانی|رامین\s+عمرانی", "رامین عمرانی"),
    (r"سیامت\s+شایان|سیامک\s+شایان\s*امین", "سیامک شایان"),
    (r"دکتور|دو\s+تور", "دکتر"),
    (r"پریودانتیست|پریو\s*دنتیست|پریودونتیست|پریود\s*انتیس\w*|پریاد\s*انتی\s*سری", "پریودنتیست"),
    (r"دندان\s+پزشک|در\s+دان\s+پزشک|دننام\s+پزشک|در\s+نام\s*پزشک|درنام\s*پزشک|دنوان\s+پزشک|دن\s+دام\s+پزشک|دنبان\s+پزشک|درمون\s+پزشک|درنو\s+پزشک|دندون\s+پزشک|درنون\s+پیزشک|درنون\s+پزشک|دنون\s+پزشک|دندان\s+فزش|در\s+نانفزشک", "دندان‌پزشک"),
    (r"دندان\s+پزشکی|در\s+دان\s+پزشکی|دننام\s+پزشکی|در\s+نام\s*پزشکی|درنام\s*پزشکی|دنوان\s+پزشکی|درمون\s+پزشکی|دندون\s+پزشکی|درنون\s+پیزشکی|درنون\s+پزشکی|در\s+نانفزشکی|درناپازشگی", "دندان‌پزشکی"),
    (r"دعاور|داغر|دعوار", "داور"),
    (r"دعاوری|دابری|دعوری", "داوری"),
    (r"\bفو[طت]بال\b|\bفتبال\b|\bفوتباط\b|\bقدوال\b|\bپوتفال\b|\bفوتفال\b", "فوتبال"),
    (r"\bفرانسا\b|\bفناسه\b|\bفراسه\b|\bفرنسه\b|\bفرناسه\b|\bطرانسه\b|\bفرانسان\b", "فرانسه"),
    (r"\bدربیرستان\b|\bدر\s+بیرستان\b|\bدویرستان\b|\bدا\s+بیر\s+اسلام\b", "دبیرستان"),
    (r"\bمساحبه\b", "مصاحبه"),
    (r"\bمترکرم\b", "متشکرم"),
    (r"\bخراستان\b", "خراسان"),
    (r"\bعبالغاسم\b", "ابوالقاسم"),
    (r"\bجراح\s+لطفه\b|\bجراحی\s+لسه\b", "جراح لثه"),
    (r"\bلطفه\b", "لثه"),
    (r"\bتحجب\b", "تعجب"),
    (r"\bحزینه\b|\bحضینه\b", "هزینه"),
    (r"\bحزینه‌های\b|\bحضین‌های\b", "هزینه‌های"),
    (r"\bسانیه\b", "ثانیه"),
    (r"\bکلومت\b|\bکلومتر\b", "کیلومتر"),
    (r"\bکلومتری\b", "کیلومتری"),
    (r"\bتحدید\b", "تهدید"),
    (r"\bبلاخره\b", "بالاخره"),
    (r"\bهاشیه\b", "حاشیه"),
    (r"\bهاشیه‌ها\b", "حاشیه‌ها"),
    (r"\bآشق\b", "عاشق"),
    (r"\bکونوارد\b", "کوهنورد"),
    (r"\bکونه\s*وردی\b|\bکهنوردی\b|\bکونویدی\b", "کوهنوردی"),
    (r"\bآقلانه\b|\bاقلانه\b", "عاقلانه"),
    (r"\bدوشبار\b|\bدوشباره\b", "دشوار"),
    (r"\bکمیت\s+انظباتی\b|\bکمیتن\s+زباطی\b", "کمیتهٔ انضباطی"),
    (r"\bبسیار\s+آلی\b", "بسیار عالی"),
    (r"\bاعتباط\b|\bاتباط\b", "ارتباط"),
    (r"\bاعتباطات\b|\bاختباطات\b", "ارتباطات"),
    (r"\bفامین\b", "فامیل"),
    (r"\bبادیگار\b", "بادیگارد"),
    (r"\bقضا\s+می‌?خوری\b", "غذا می‌خوری"),
    (r"\bکلومبیا\b|\bکولومبیا\b", "کلمبیا"),
    (r"\bتاجیک\s+ستان\b", "تاجیکستان"),
    (r"\bمحاجرت\b|\bمحاجره\b", "مهاجرت"),
    (r"\bسآل\b", "سوال"),
    (r"\bسآلی\b", "سوالی"),
    (r"\bسآلا\b", "سوالا"),
    (r"\bچلسالگی\b|\bچل\s+سالگی\b", "چهل‌سالگی"),
    (r"\bکلیمانجارا\b", "کلیمانجارو"),
    (r"\bعبر\s+بحار\b", "ابر بهار"),
    (r"\bهرفهی\b|\bهرشهی\b|\bهرفی\b", "حرفه‌ای"),
    (r"\bمعفق\b", "موفق"),
    (r"\bمعفقیت\b", "موفقیت"),
    (r"\bوگن\b", "وگان"),
    (r"\bاولمپیک\b", "المپیک"),
    (r"مهرت از دل کهی برون کنم", "مهرت از دل کِی برون کنم"),
    (r"برگو بی\s*مهر\s*تو چون کنم", "برگو بی‌مهر تو چون کنم"),
    (r"شکر شکن شبن همه توتیان هند", "شکرشکن شوند همه طوطیان هند"),
    (r"زینغند پارسی که به بنگاله می‌?رود", "زین قند پارسی که به بنگاله می‌رود"),
    (r"میازار موری که دانکش است", "میازار موری که دانه‌کش است"),
]


def normalize_persian(text):
    t = text.replace("\u064a", "\u06cc").replace("\u0643", "\u06a9")  # ي -> ی, ك -> ک
    t = t.replace("\u0629", "\u0647")  # ة -> ه
    t = t.translate(PERSIAN_DIGITS)
    # Strip any stray special tokens just in case
    t = re.sub(r"\[_[A-Za-z0-9۰-۹_]+\]", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    for pat, rep in LEXICON_FIXES:
        t = re.sub(pat, rep, t)
    # Half-spaces (نیم‌فاصله) for Persian verbs, plurals, comparatives, prefixes
    ZWNJ = "\u200c"
    t = re.sub(r"\b(ن?می)\s+([آ-ی]{2,})", "\\1" + ZWNJ + "\\2", t)
    t = re.sub(r"([آ-ی]{2,})\s+(ها|های|هایی|هایش|هایم|هایشان|تر|ترین)\b", "\\1" + ZWNJ + "\\2", t)
    t = re.sub(r"\b(به)\s+(هر|خصوص|ویژه|طور|صورت|عنوان|نظر|خاطر|راحتی|سختی|تازگی|شدت|تدریج)\b", "\\1" + ZWNJ + "\\2", t)
    t = re.sub(r"\s+([،؛؟!.])", r"\1", t)
    t = re.sub(r"([،؛؟!])([^\s\u200c»\)])", r"\1 \2", t)
    t = t.strip()
    if t.endswith(".") and not t.endswith("..."):
        t = t[:-1].rstrip()
    return t


def wrap_landscape_lines(text, max_line_chars=42):
    text = " ".join(text.split())
    if len(text) <= max_line_chars:
        return text
    words = text.split(" ")
    if len(words) <= 2:
        return text
    total = len(text)
    best_idx = None
    best_score = 1e9
    cur = 0
    for i in range(len(words) - 1):
        cur += len(words[i]) + (1 if i > 0 else 0)
        rem = total - cur - 1
        score = abs(cur - rem) + (max(0, cur - max_line_chars) + max(0, rem - max_line_chars)) * 12
        if score < best_score:
            best_score = score
            best_idx = i + 1
    return " ".join(words[:best_idx]) + "\n" + " ".join(words[best_idx:])


def decode_to_wav16k(mp3_path, wav_path):
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", mp3_path, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav_path],
        check=True,
    )


def run_whisper_part(wav_path, out_prefix):
    out_json = out_prefix + ".json"
    if os.path.exists(out_json) and os.path.getsize(out_json) > 500:
        print(f"  [CACHE HIT] {os.path.basename(out_json)}", flush=True)
        return out_json

    work_dir = os.path.join(WHISPER_DIR, "work")
    os.makedirs(work_dir, exist_ok=True)
    ascii_stem = os.path.basename(out_prefix)
    ascii_out_prefix = os.path.join(work_dir, ascii_stem)
    ascii_json = ascii_out_prefix + ".json"
    if os.path.exists(ascii_json):
        os.remove(ascii_json)

    env = os.environ.copy()
    env["PATH"] = WHISPER_DIR + os.pathsep + env.get("PATH", "")
    cmd = [
        WHISPER_CLI,
        "-m", WHISPER_MODEL,
        "-f", wav_path,
        "-l", "fa",
        "-t", "6",
        "-fa",
        "-bs", "2",
        "-bo", "2",
        "-mc", "32",
        "-et", "2.4",
        "-lpt", "-1.0",
        "--suppress-nst",
        "--output-json-full",
        "--output-file", ascii_out_prefix,
        "--no-prints",
    ]
    t0 = time.time()
    r = subprocess.run(cmd, env=env, cwd=WHISPER_DIR, capture_output=True, text=True, encoding="utf-8", errors="replace")
    dt = time.time() - t0
    if r.returncode != 0 or not os.path.exists(ascii_json):
        raise RuntimeError(f"whisper-cli failed (rc={r.returncode}) in {dt:.1f}s:\n{r.stderr[-1200:]}")
    shutil.move(ascii_json, out_json)
    print(f"  [OK] Transcribed {os.path.basename(wav_path)} in {dt:.1f}s -> {os.path.basename(out_json)}", flush=True)
    return out_json


def extract_words_from_whisper_json(json_path, part_offset_s):
    """
    Reconstruct clean UTF-8 Persian words with exact [start_s, end_s] timestamps from
    whisper.cpp `--output-json-full`. Handles split multi-byte UTF-8 tokens safely!
    """
    data = json.load(open(json_path, "r", encoding="utf-8"))
    words = []
    for seg in data.get("transcription", []):
        seg_s = seg["offsets"]["from"] / 1000.0 + part_offset_s
        seg_e = seg["offsets"]["to"] / 1000.0 + part_offset_s
        seg_txt = (seg.get("text") or "").strip()
        if not seg_txt:
            continue
        # Skip common Whisper silence hallucinations
        if seg_txt in {"...", "…", "[موسیقی]", "(موسیقی)", "موسیقی", "زیرنویس", "ممنون از تماشای شما"}:
            continue

        tokens = seg.get("tokens") or []
        # Filter out special whisper tokens ([_BEG_], [_TT_306], [_SOT_], etc.)
        real_toks = []
        for tk in tokens:
            tx = tk.get("text", "")
            if (tx.startswith("[_") and tx.endswith("]")) or (tx.startswith("<|") and tx.endswith("|>")):
                continue
            real_toks.append(tk)

        # Group tokens into words by whitespace boundaries while tracking exact timestamps
        seg_words = []
        cur_txt = ""
        cur_s = None
        cur_e = None
        for tk in real_toks:
            tx = tk.get("text", "")
            ts = tk["offsets"]["from"] / 1000.0 + part_offset_s
            te = tk["offsets"]["to"] / 1000.0 + part_offset_s
            if te < ts:
                te = ts
            # Does this token begin a new word?
            if tx.startswith(" ") or tx.startswith("\n"):
                if cur_txt.strip():
                    seg_words.append({"w": cur_txt.strip(), "s": cur_s, "e": cur_e})
                parts = tx.strip().split()
                if not parts:
                    cur_txt, cur_s, cur_e = "", None, None
                elif len(parts) == 1:
                    cur_txt, cur_s, cur_e = parts[0], ts, te
                else:
                    # Multiple words in one token: distribute time proportionally
                    d = max(0.05, te - ts) / len(parts)
                    for idx_p, pw in enumerate(parts[:-1]):
                        seg_words.append({"w": pw, "s": ts + idx_p * d, "e": ts + (idx_p + 1) * d})
                    cur_txt, cur_s, cur_e = parts[-1], ts + (len(parts) - 1) * d, te
            else:
                if cur_s is None:
                    cur_s = ts
                cur_e = max(cur_e or te, te)
                cur_txt += tx
        if cur_txt.strip():
            seg_words.append({"w": cur_txt.strip(), "s": cur_s, "e": cur_e})

        # Fallback if token texts had broken UTF-8 replacement chars (\ufffd): use clean seg_txt distributed over [seg_s, seg_e]
        joined_check = " ".join(x["w"] for x in seg_words)
        if not seg_words or "\ufffd" in joined_check:
            ws = seg_txt.split()
            if ws:
                total_ch = sum(len(w) for w in ws) or 1
                cur = seg_s
                dur = max(0.1, seg_e - seg_s)
                seg_words = []
                for w in ws:
                    wd = dur * (len(w) / total_ch)
                    seg_words.append({"w": w, "s": cur, "e": cur + wd})
                    cur += wd

        # De-hallucinate pathological repetition loops inside a single segment (e.g. same word 6+ times in a row)
        cleaned = []
        run_cnt = 0
        for item in seg_words:
            if cleaned and item["w"] == cleaned[-1]["w"]:
                run_cnt += 1
                if run_cnt >= 3:
                    continue
            else:
                run_cnt = 0
            # Clamp word timestamps strictly inside [seg_s, seg_e]
            item["s"] = round(max(seg_s, min(seg_e, item["s"])), 3)
            item["e"] = round(max(item["s"] + 0.04, min(seg_e + 0.05, item["e"])), 3)
            cleaned.append(item)
        words.extend(cleaned)
    return words


def build_provenance_lookup(map_path):
    mp = json.load(open(map_path, "r", encoding="utf-8"))
    blocks = mp["block_spans"]

    def lookup(mix_s, mix_e):
        mid = 0.5 * (mix_s + mix_e)
        for b in blocks:
            if b["mix_start_s"] - 0.05 <= mid <= b["mix_end_s"] + 0.05:
                loc_s = max(0.0, mix_s - b["mix_start_s"])
                loc_e = min(b["mix_end_s"] - b["mix_start_s"], mix_e - b["mix_start_s"])
                h_ov = sum(max(0.0, min(loc_e, e) - max(loc_s, s)) for s, e in b["host_audio_ivs"])
                g_ov = sum(max(0.0, min(loc_e, e) - max(loc_s, s)) for s, e in b["guest_audio_ivs"])
                if h_ov > g_ov * 1.15:
                    return {
                        "block": b["block"],
                        "source_file": b["cam3_file"],
                        "raw_start": round(b["cam3_start_s"] + loc_s, 3),
                        "raw_end": round(b["cam3_start_s"] + loc_e, 3),
                        "speaker": "دکتر سیامک شایان",
                        "speaker_role": "host",
                        "live_start_init": round(b["live_start_s"] + loc_s, 3),
                        "live_end_init": round(b["live_start_s"] + loc_e, 3),
                    }
                else:
                    return {
                        "block": b["block"],
                        "source_file": b["cam1_file"],
                        "raw_start": round(b["cam1_start_s"] + loc_s, 3),
                        "raw_end": round(b["cam1_start_s"] + loc_e, 3),
                        "speaker": "دکتر رامین عمرانی",
                        "speaker_role": "guest",
                        "live_start_init": round(b["live_start_s"] + loc_s, 3),
                        "live_end_init": round(b["live_start_s"] + loc_e, 3),
                    }
        return None

    return mp, lookup


def segment_words_into_16x9_cues(words, lookup_fn, max_chars=78, max_dur=4.8, pause_split=0.45):
    """
    Groups word-level timestamps into balanced 16:9 Persian broadcast cues:
      - Never crosses speaker changes or interview block boundaries!
      - Splits naturally on sentence punctuation, pauses >= 0.45s, max_chars <= 78 (~2 lines of 39), max_dur <= 4.8s.
    """
    # Tag every word with block & speaker
    tagged = []
    for w in words:
        prov = lookup_fn(w["s"], w["e"])
        if not prov:
            continue
        tagged.append({**w, "block": prov["block"], "speaker_role": prov["speaker_role"]})

    raw_cues = []
    buf = []

    def flush_buf():
        if not buf:
            return
        s = buf[0]["s"]
        e = buf[-1]["e"]
        if e - s < 0.25:
            e = s + 0.55
        prov = lookup_fn(s, e)
        if not prov or prov["raw_end"] <= prov["raw_start"]:
            buf.clear()
            return
        raw_txt = " ".join(x["w"] for x in buf)
        norm = normalize_persian(raw_txt)
        if not norm or len(norm) < 2:
            buf.clear()
            return
        wrapped = wrap_landscape_lines(norm, max_line_chars=42)
        raw_cues.append({
            "block": prov["block"],
            "source_file": prov["source_file"],
            "raw_start": prov["raw_start"],
            "raw_end": prov["raw_end"],
            "speaker": prov["speaker"],
            "speaker_role": prov["speaker_role"],
            "live_start_init": prov["live_start_init"],
            "live_end_init": prov["live_end_init"],
            "text": wrapped,
            "plain_text": norm,
        })
        buf.clear()

    for w in tagged:
        if buf:
            prev = buf[-1]
            gap = w["s"] - prev["e"]
            cur_text = " ".join(x["w"] for x in buf)
            cur_dur = w["e"] - buf[0]["s"]
            prev_ends_sent = prev["w"].endswith((".", "؟", "!", "…"))
            prev_ends_comma = prev["w"].endswith(("،", "؛", ","))

            must_split = (
                w["block"] != prev["block"]
                or w["speaker_role"] != prev["speaker_role"]
                or gap >= pause_split
                or (prev_ends_sent and (len(cur_text) >= 18 or (prev["e"] - buf[0]["s"]) >= 1.2))
                or (prev_ends_comma and (len(cur_text) >= 42 or cur_dur >= 3.2))
                or (len(cur_text) + 1 + len(w["w"]) > max_chars)
                or (cur_dur > max_dur and len(buf) >= 3)
            )
            if must_split:
                flush_buf()
        buf.append(w)
    flush_buf()
    return raw_cues


def fmt_mmss(sec):
    sec = max(0, int(round(sec)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def extract_words_from_asr_json(json_path, part_offset_s):
    """Extract normalized word list `[{'w', 's', 'e'}]` from either `asr_transcribe` JSON or legacy `whisper.cpp` JSON."""
    data = json.load(open(json_path, "r", encoding="utf-8"))
    if "words" in data and isinstance(data["words"], list):
        out = []
        for w in data["words"]:
            wt = str(w.get("text") or w.get("w") or "").strip()
            if not wt:
                continue
            s = round(float(w.get("start", w.get("s", 0.0))) + part_offset_s, 3)
            e = round(max(s + 0.04, float(w.get("end", w.get("e", s))) + part_offset_s), 3)
            out.append({"w": wt, "s": s, "e": e})
        return out
    return extract_words_from_whisper_json(json_path, part_offset_s)


def main():
    ap = argparse.ArgumentParser(
        description="3-Tier Persian ASR (1. TinyASR -> 2. Active AI -> 3. Whisper) + cut-resilient subtitle generator"
    )
    ap.add_argument("--scriptivox-map", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--parts", nargs="*", type=int, default=None, help="Optional 1-based part indices to transcribe")
    ap.add_argument("--engine", choices=("auto", "tinyasr", "ai", "whisper"), default="auto", help="ASR tier order (default: auto = TinyASR -> Active AI -> Whisper)")
    ap.add_argument("--ai-unavailable", action="store_true", help="Fall through Tier 2 to Tier 3 Whisper if Tier 1 fails")
    ap.add_argument("--context-title", default=DEFAULT_PROMPT, help="Optional context biasing prompt / episode names")
    ap.add_argument("--single-line", action="store_true", default=True, help="Keep strict single-line subtitles (default: on)")
    args = ap.parse_args()

    mp, lookup_fn = build_provenance_lookup(args.scriptivox_map)
    cache_dir = os.path.join(args.out_dir, "asr_cache")
    os.makedirs(cache_dir, exist_ok=True)
    legacy_whisper_cache = os.path.join(args.out_dir, "whisper_cache")

    map_dir = os.path.dirname(os.path.abspath(args.scriptivox_map))
    all_words = []
    engines_used = []
    t_all = time.time()
    for idx, part in enumerate(mp["parts"], start=1):
        if args.parts and idx not in args.parts:
            continue
        mp3_path = part["file"]
        if not os.path.isabs(mp3_path):
            mp3_path = os.path.join(map_dir, mp3_path)
        off_s = float(part["mix_start_s"])
        cached_asr = os.path.join(cache_dir, f"part_{idx:02d}.json")
        cached_legacy = os.path.join(legacy_whisper_cache, f"part_{idx:02d}.json")
        print(f"\n=== Part {idx}/{len(mp['parts'])}: {os.path.basename(mp3_path)} (offset={off_s:.1f}s, engine={args.engine}) ===", flush=True)

        if os.path.exists(cached_asr) and os.path.getsize(cached_asr) > 200:
            print(f"  [CACHE HIT] asr_cache/part_{idx:02d}.json", flush=True)
            json_to_read = cached_asr
            try:
                engines_used.append(json.load(open(cached_asr, encoding="utf-8")).get("engine", "cached"))
            except Exception:
                pass
        elif args.engine == "whisper" and os.path.exists(cached_legacy) and os.path.getsize(cached_legacy) > 500:
            print(f"  [CACHE HIT] whisper_cache/part_{idx:02d}.json", flush=True)
            json_to_read = cached_legacy
            engines_used.append("whisper")
        else:
            opts = {
                "lang": "fa",
                "model": "auto",
                "beam": 4,
                "threads": 4,
                "channel": "auto",
                "start": None,
                "duration": None,
                "no_para": False,
                "no_normalize": False,
                "allow_empty": False,
                "context_title": args.context_title,
                "context_desc": "",
                "context_caption": "",
                "context_score": 1.5,
            }
            rc, res = asr_transcribe.transcribe_with_fallback(
                Path(mp3_path),
                engine=args.engine,
                opts=opts,
                ai_unavailable=args.ai_unavailable,
                ai_chunks_dir=Path(args.out_dir) / "ai_tier2_chunks",
            )
            if rc == asr_transcribe.EXIT_NEEDS_AI_TIER2:
                print(json.dumps(res, ensure_ascii=False, indent=2), flush=True)
                raise SystemExit(rc)
            if rc != 0:
                raise RuntimeError(f"ASR failed for part {idx}: {json.dumps(res, ensure_ascii=False)}")
            with open(cached_asr, "w", encoding="utf-8") as cf:
                json.dump(res, cf, ensure_ascii=False, indent=2)
            print(
                f"  [OK] Tier {res.get('tier')} ({res.get('engine')}) transcribed Part {idx} "
                f"in {res.get('elapsed_s', 0)}s ({res.get('word_count', len(res.get('words', [])))} words)",
                flush=True,
            )
            engines_used.append(res.get("engine", "unknown"))
            json_to_read = cached_asr

        pw = extract_words_from_asr_json(json_to_read, off_s)
        print(f"  Extracted {len(pw)} words from Part {idx}", flush=True)
        all_words.extend(pw)

    raw_cues = segment_words_into_16x9_cues(all_words, lookup_fn, max_chars=42 if args.single_line else 78)
    if args.single_line:
        for c in raw_cues:
            c["text"] = " ".join(c["text"].splitlines()).strip()
    model_label = ",".join(sorted(set(engines_used))) or args.engine
    out_raw = os.path.join(args.out_dir, "raw_transcript.json")
    with open(out_raw, "w", encoding="utf-8") as f:
        json.dump({
            "episode": mp.get("episode", "bistoori_video"),
            "asr_policy": "tinyasr -> active_ai_model -> whisper",
            "engines_used": sorted(set(engines_used)),
            "model": model_label,
            "language": "fa",
            "total_words": len(all_words),
            "total_cues": len(raw_cues),
            "cues": raw_cues,
        }, f, ensure_ascii=False, indent=2)

    out_txt = os.path.join(args.out_dir, "full_transcript_readable.txt")
    lines = []
    last_block = None
    for i, c in enumerate(raw_cues, start=1):
        if c["block"] != last_block:
            lines.append(f"\n================ BLOCK {c['block']} ================")
            last_block = c["block"]
        spk = "HOST" if c["speaker_role"] == "host" else "GUEST"
        lines.append(f"[{i:04d} | {fmt_mmss(c['live_start_init'])}-{fmt_mmss(c['live_end_init'])} | {spk}] {c['plain_text']}")
    with open(out_txt, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"\n=== TRANSCRIPTION COMPLETE in {time.time()-t_all:.1f}s (engines={model_label}) ===", flush=True)
    print(json.dumps({"raw_transcript": out_raw, "readable_txt": out_txt, "engines": sorted(set(engines_used)), "words": len(all_words), "cues": len(raw_cues)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

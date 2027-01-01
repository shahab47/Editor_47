"""
Bistoori Video — Turn-Opening False-Start & Abandoned-Opening Scanner (`scan_turn_openings.py` v1.0).

Implements Rule `C5` (Turn-Opening False-Start & Pre-Roll Cleanup — Zero-Cost Head Trim):
  Scans every speaker-change boundary (`Host <-> Guest`) in `live.live.json` to flag candidate
  abandoned starts, repeated openings, or hesitant preambles occurring right after a camera cut
  (where trimming the incoming shot's head requires ZERO extra cuts and creates ZERO jump cuts!).

MANDATORY SAFETY RULE (`C5`):
  NEVER auto-delete false starts without audible confirmation! Outputs a structured candidate list
  (`turn_opening_candidates.json`) and optional stitched audition MP3 so every cut is audibly
  verified for authenticity (keeping emotional beats, humor, and thoughtful pauses) before being
  added to `verified_edits.json` and passed to `build_multicam_episode.py --excise-fillers`.
"""
import argparse
import json
import os
import re


FALSE_START_REGEXES = [
    ("ellipsis_restart", r"\.\.\."),
    ("dash_restart", r"—|–"),
    ("word_repeat", r"(?:^|\s)(\S{2,})\s+\1(?:\s|$|،)"),
    ("short_abandoned_clause", r"^.{2,18}،\s+\S+"),
]

# Polite/natural discourse markers that are NOT false starts when appearing alone before comma
SAFE_OPENERS = {
    "بله", "آره", "نه", "خیر", "دقیقاً", "واقعاً", "حتماً", "البته", "طبیعتاً",
    "بسیار عالی", "متشکرم", "سپاسگزارم", "ممنون", "درود بر شما", "سلام", "جانم",
    "با افتخار", "آها", "خیلی خب", "خوشبختانه", "متأسفانه", "حقیقتش", "اتفاقاً",
    "در واقع", "درسته", "عالی", "ببینید", "بفرمایید", "خواهش می‌کنم",
}


def fmt_tc(sec):
    f = int(round(sec * 30))
    h, r = f // 108000, f % 108000
    m, r = r // 1800, r % 1800
    return f"{h:02d}:{m:02d}:{r // 30:02d}:{r % 30:02d}"


def scan_turn_openings(live_json_path, out_json_path=None):
    data = json.load(open(live_json_path, "r", encoding="utf-8"))
    cues = data.get("cues", data) if isinstance(data, dict) else data
    cands = []
    prev_spk = None
    for idx, c in enumerate(cues):
        if c.get("slot") != "interview":
            continue
        spk = c.get("speaker")
        if prev_spk is not None and spk != prev_spk:
            txt = (c.get("text") or "").strip()
            nxt = (cues[idx + 1].get("text") or "").strip() if idx + 1 < len(cues) and cues[idx + 1].get("speaker") == spk else ""
            reasons = []
            for rname, pat in FALSE_START_REGEXES:
                if re.search(pat, txt):
                    if rname == "short_abandoned_clause":
                        head = txt.split("،", 1)[0].strip()
                        if head in SAFE_OPENERS:
                            continue
                    reasons.append(rname)
            # Also detect exact prefix repetition between cue[idx] and cue[idx+1] (e.g. "یه سری..." -> "یه سری امتحان...")
            t_clean = re.sub(r"[\.\u2026،؛!؟]+", "", txt).strip()
            n_clean = re.sub(r"[\.\u2026،؛!؟]+", "", nxt).strip()
            if t_clean and n_clean and len(t_clean.split()) <= 5 and n_clean.startswith(t_clean):
                reasons.append("cue_prefix_repeat")
            if reasons:
                cands.append({
                    "live_tc": fmt_tc(float(c["live_start"])),
                    "live_start": round(float(c["live_start"]), 3),
                    "live_end": round(float(c["live_end"]), 3),
                    "speaker": spk,
                    "source_file": c.get("source_file"),
                    "raw_start": round(float(c["raw_start"]), 3),
                    "raw_end": round(float(c["raw_end"]), 3),
                    "text": txt,
                    "next_text": nxt,
                    "reasons": sorted(set(reasons)),
                })
        prev_spk = spk

    if out_json_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_json_path)), exist_ok=True)
        json.dump({"total_candidates": len(cands), "candidates": cands}, open(out_json_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return cands


def main():
    ap = argparse.ArgumentParser(description="Scan speaker-turn openings for C5 false starts (Zero-Cost Head Trim)")
    ap.add_argument("--live-json", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cands = scan_turn_openings(args.live_json, args.out)
    print(f"Found {len(cands)} high-signal Turn-Opening False-Start candidates -> {args.out}")
    for c in cands:
        print(f"  [{c['live_tc']}] ({','.join(c['reasons'])}) {c['speaker']:18s} | {c['text']}  // next: {c['next_text']}")


if __name__ == "__main__":
    main()

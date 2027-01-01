"""
Bistoori Plus Episode Planner (`build_plan.py` v1.0) -- solo-guest podcast timeline builder.

Reads `<episode>/episode.json` (or auto-discovers the folder layout), validates every source file
(read-only; never touches raw files), probes durations with ffprobe and writes a gap-free ordered
timeline `<episode>/scratch/timeline.json` plus a Persian missing-files report.

Fixed running order (see SKILL.md):
  1 titraj  2 greeting  3 music_khali  4 intro  5 opening_music
  6..  guest_i, then song_i (optional per guest) ...  last: outro_variable, outro_fixed (music bed under both)

Usage:
  python build_plan.py --episode "Podcast/Episode Shabe Yalda" [--init]
  --init : write a starter episode.json next to the raw files (never overwrites).
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env_config import FFMPEG  # noqa: E402

AUDIO_EXT = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg")
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.normpath(os.path.join(HERE, "..", "assets"))


def ffprobe_bin():
    d, n = os.path.split(FFMPEG)
    cand = os.path.join(d, n.replace("ffmpeg", "ffprobe"))
    return cand if os.path.exists(cand) else "ffprobe"


def duration(path):
    try:
        out = subprocess.check_output(
            [ffprobe_bin(), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            stderr=subprocess.DEVNULL, text=True)
        return round(float(out.strip()), 3)
    except Exception:
        return None


def stem(p):
    return os.path.splitext(os.path.basename(p))[0]


def list_audio(folder):
    if not os.path.isdir(folder):
        return []
    return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(AUDIO_EXT))


def norm(s):
    s = s.lower().replace("آهنگ", "").replace("ahang", "")
    return "".join(ch for ch in s if ch.isalnum())


def match_song(guest_stem, songs, used):
    g = norm(guest_stem)
    for s in songs:
        if s in used:
            continue
        n = norm(stem(s))
        if n and g and (n in g or g in n):
            return s
    return None


def init_config(ep):
    guests = list_audio(os.path.join(ep, "mihman"))
    songs = list_audio(os.path.join(ep, "ahang"))
    used, gl = set(), []
    for g in guests:
        s = match_song(stem(g), songs, used)
        if s:
            used.add(s)
        gl.append({"name": stem(g), "voice": os.path.relpath(g, ep), "song": os.path.relpath(s, ep) if s else None})
    return {
        "episode_number": None, "month_fa": None, "year_fa": None,
        "titraj": "titraj/", "greeting": "greeting.wav", "music_khali": "MusicKhali Bistoori.mp3",
        "intro": "intro.wav", "opening_music": "opening_music.mp3",
        "guests": gl,
        "outro_variable": "outro_variable.wav", "outro_fixed": "outro_fixed.wav", "outro_music": "outro_music.mp3",
    }


def resolve(ep, rel):
    if rel is None:
        return None
    p = rel if os.path.isabs(rel) else os.path.join(ep, rel)
    if not os.path.exists(p):
        alt = os.path.join(ASSETS, os.path.basename(rel))  # permanent assets fallback
        if os.path.exists(alt):
            return alt
    return p


def _find_shared_script(name):
    """Walk up to 5 parents looking for `shared/scripts/<name>.py`; import lazily."""
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        cand = os.path.join(cur, "shared", "scripts", f"{name}.py")
        if os.path.exists(cand):
            lib = os.path.dirname(cand)
            if lib not in sys.path:
                sys.path.insert(0, lib)
            try:
                return __import__(name)
            except Exception as exc:  # pragma: no cover - defensive only
                print(f"[shared] cannot import {name}.py: {exc}")
                return None
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _find_shared_state_module():
    return _find_shared_script("project_state")


def write_durable_state(episode_dir, timeline, episode_json):
    """Create/update `<module>/docs/state/<episode>/state.json` + `STATE.md`; never fatal."""
    ps = _find_shared_state_module()
    if ps is None:
        print("[state] shared/scripts/project_state.py not found; skipping durable state")
        return None
    try:
        module_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        episode = os.path.basename(os.path.abspath(episode_dir))
        timeline_path = os.path.join(os.path.abspath(episode_dir), "scratch", "timeline.json")
        cfg_path = os.path.join(os.path.abspath(episode_dir), "episode.json")
        sp = ps.state_path(module_dir, episode)
        state = ps.load_state(sp) or ps.new_state("bistoori-plus-podcast", episode)

        st = os.stat(timeline_path)
        sha = ps.file_sha256(timeline_path)
        project = {
            "path": timeline_path,
            "sha256": sha,
            "size": st.st_size,
            "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            "episode_json_path": cfg_path if os.path.exists(cfg_path) else None,
            "episode_json_sha256": ps.file_sha256(cfg_path) if os.path.exists(cfg_path) else None,
        }
        state["project"] = project
        state["structure"] = {
            "timeline": [
                {"slot": s.get("slot"), "start_s": s.get("start_s"), "dur_s": s.get("dur_s"),
                 "source": os.path.basename(s.get("src") or s.get("path") or "")}
                for s in (timeline.get("slots") or [])
            ],
            "episode_number": timeline.get("episode"),
            "total_s": timeline.get("total_s"),
            "missing_slots": [m.get("slot") for m in (timeline.get("missing") or [])],
        }
        ps.record_ai_change(
            state,
            stage="build_plan",
            tool="build_plan.py",
            summary=f"{len(state['structure']['timeline'])} slots / {len(state['structure']['missing_slots'])} missing",
            sha256=sha,
        )
        ps.save_state(sp, state)
        md = ps.write_markdown(sp, state)
        print(f"[state] {sp}")
        print(f"[state] {md}")
        return sp
    except Exception as exc:  # pragma: no cover - durable state must never break a run
        print(f"[state] WARNING: durable state update failed: {exc}")
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--init", action="store_true")
    a = ap.parse_args()
    ep = os.path.abspath(a.episode)
    cfg_path = os.path.join(ep, "episode.json")

    if a.init:
        if os.path.exists(cfg_path):
            print("episode.json exists - not overwritten")
        else:
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(init_config(ep), f, ensure_ascii=False, indent=2)
            print("wrote", cfg_path)
        return 0

    cfg = json.load(open(cfg_path, encoding="utf-8")) if os.path.exists(cfg_path) else init_config(ep)
    slots, missing = [], []

    def add(slot, label, rel, required=True, role="voice"):
        if slot == "titraj":
            files = list_audio(rel if os.path.isabs(rel) else os.path.join(ep, rel)) if rel else []
            if not files and required:
                missing.append((slot, label, rel))
            for i, p in enumerate(files, 1):
                slots.append({"slot": f"titraj_{i}", "label": f"{label} {i}", "role": "voice", "src": p, "dur_s": duration(p)})
            return
        p = resolve(ep, rel)
        if p is None or not os.path.isfile(p):
            if required:
                missing.append((slot, label, rel))
            return
        slots.append({"slot": slot, "label": label, "role": role, "src": p, "dur_s": duration(p)})

    add("titraj", "تیتراژ", cfg.get("titraj"))
    add("greeting", "سلام و معرفی شماره", cfg.get("greeting"))
    add("music_khali", "موزیک خالی بیستوری", cfg.get("music_khali"), role="music")
    add("intro", "مقدمهٔ دکتر شایان‌امین", cfg.get("intro"))
    add("opening_music", "موزیک شروع پادکست", cfg.get("opening_music"), role="music")
    guests = cfg.get("guests", [])
    for i, g in enumerate(guests, 1):
        add(f"guest_{i}", f"مهمان {i}: {g['name']}", g["voice"], role="guest")
        if g.get("song"):
            add(f"song_{i}", f"آهنگ مهمان {i}", g["song"], role="music")
        else:
            missing.append((f"song_{i}", f"آهنگ مهمان {i}: {g['name']}", None))
    add("outro_variable", "اوترو - بخش متغیر (شمارهٔ اپیزود/ماه/سال)", cfg.get("outro_variable"))
    add("outro_fixed", "اوترو - بخش ثابت (تشکرها)", cfg.get("outro_fixed"))
    add("outro_music", "موزیک زیر اوترو", cfg.get("outro_music"), role="music")

    t = 0.0
    for s in slots:
        if s["role"] == "music" and s["slot"] == "outro_music":
            continue
        s["start_s"] = round(t, 3)
        t += s["dur_s"] or 0
    total = round(t, 3)
    for s in slots:
        if s["slot"] == "outro_music":  # bed spans both outro parts
            ov = next((x for x in slots if x["slot"] == "outro_variable"), None)
            s["start_s"] = ov["start_s"] if ov else 0.0

    out = {"episode": cfg.get("episode_number"), "total_s": total, "slots": slots,
           "missing": [{"slot": a_, "label": b, "expected": c} for a_, b, c in missing]}

    # Mandatory speech mono & L/R balance check on all non-music voice files
    sma = _find_shared_script("speech_mono_audit")
    speech_mono_warnings = []
    if sma is not None:
        for s in slots:
            if s.get("role") != "music" and s.get("src") and os.path.isfile(s["src"]):
                res = sma.analyze_speech_file(s["src"])
                s["speech_mono_audit"] = res
                if res.get("needs_action"):
                    speech_mono_warnings.append((s["slot"], os.path.basename(s["src"]), res))
        out["speech_mono_warnings"] = [
            {"slot": sl, "file": fn, "status": r["status"], "diff_lr_db": r["diff_lr_db"],
             "phase_corr": r["phase_corr"], "strategy": r["strategy"]}
            for sl, fn, r in speech_mono_warnings
        ]

    os.makedirs(os.path.join(ep, "scratch"), exist_ok=True)
    op = os.path.join(ep, "scratch", "timeline.json")
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"timeline: {op}  (speech+music total ~{total/60:.1f} min)")
    write_durable_state(ep, out, cfg)
    for s in slots:
        print(f"  {s['start_s']:9.2f}s  {s['dur_s']}s  {s['slot']:<16} {os.path.basename(s['src'])}")
    if speech_mono_warnings:
        print("\nهشدار مونو/بالانس چپ‌و‌راست گفتار (نیازمند مونوسازی اصولی در مونتاژ):")
        for sl, fn, r in speech_mono_warnings:
            print(f"  - [{r['status']}] {sl} ({fn}): L={r['l_rms_db']} dB, R={r['r_rms_db']} dB, "
                  f"diff={r['diff_lr_db']:+.2f} dB, corr={r['phase_corr']:+.3f} -> {r['strategy']}")
    if missing:
        print("\nفایل‌های کسری (فوری به کاربر اعلام شود):")
        for sl, lb, ex in missing:
            print(f"  - {lb}  [{sl}]  ({ex})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

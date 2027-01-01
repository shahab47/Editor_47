"""
Listen-Once Audio Digital Twin Engine (`media_twin.py` v1.0).
Applies to ALL Editor_47 audio/podcast/reels projects.

Core principle ("هر فایل فقط یک‌بار گوش داده شود"):
  - Every raw audio file (speech or music) gets a SHA-256-keyed JSON sidecar inside
    `<episode>/scratch/media_profiles/<stem>_<sha8>.json` (indexed in `media_index.json`).
  - Phase A (Zero-Token DSP Scan, ~0.25s/file): duration, sample_rate, channels, LUFS, RMS, True Peak,
    `speech_mono_audit` strategy (or `music_bed_level` gains for music), leading/trailing silence,
    compact speech islands (`vad_segments`) and silence valleys (`long_silences`).
  - Phase B (One-Time Semantic Annotation / SRT Import): speaker, gender, summary, suggested song,
    timestamped transcript segments, boundary-snapped Titraj quotes (`snap_cut`), and verified cuts.
  - Once `semantic.listened == true` and `sha256` matches, models MUST read this compact JSON
    instead of re-listening to raw audio files!

Usage:
  python shared/scripts/media_twin.py scan --episode "<ep_dir>" --file "<audio>" [--kind auto|speech|music]
  python shared/scripts/media_twin.py scan-dir --episode "<ep_dir>" --dir "<folder>" [--kind auto|speech|music]
  python shared/scripts/media_twin.py status --episode "<ep_dir>" [--json]
  python shared/scripts/media_twin.py import-srt --episode "<ep_dir>" --file "<audio>" --srt "<file.srt>"
  python shared/scripts/media_twin.py annotate --episode "<ep_dir>" --file "<audio>" --patch-json "<file_or_json>" [--snap-quotes]
  python shared/scripts/media_twin.py query --episode "<ep_dir>" --file "<audio>" [--at 58.0 | --start 50 --end 70]
  python shared/scripts/media_twin.py --selftest
"""
import argparse
import array
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    from env_config import FFMPEG  # noqa: E402
except ImportError:
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

import speech_mono_audit as sma  # noqa: E402
import music_bed_level as mbl  # noqa: E402
import snap_cut  # noqa: E402

AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".opus")
MUSIC_DIR_HINTS = ("ahang", "music", "song", "sfx", "bgm")


def _now_iso():
    return datetime.now().isoformat(timespec="seconds")


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def profiles_dir(episode_dir):
    d = os.path.join(os.path.abspath(episode_dir), "scratch", "media_profiles")
    os.makedirs(d, exist_ok=True)
    return d


def index_path(episode_dir):
    return os.path.join(profiles_dir(episode_dir), "media_index.json")


def load_index(episode_dir):
    p = index_path(episode_dir)
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"schema_version": 1, "episode_dir": os.path.abspath(episode_dir), "files": {}}


def save_index(episode_dir, idx):
    idx["updated_at"] = _now_iso()
    with open(index_path(episode_dir), "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=2)


def _safe_stem(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", stem).strip()
    return cleaned[:60] or "audio"


def profile_path_for(episode_dir, audio_path, sha):
    return os.path.join(profiles_dir(episode_dir), f"{_safe_stem(audio_path)}_{sha[:8]}.json")


def infer_kind(audio_path):
    parts = [p.lower() for p in os.path.normpath(audio_path).split(os.sep)]
    if any(any(h in p for h in MUSIC_DIR_HINTS) for p in parts[:-1]):
        return "music"
    bn = os.path.basename(audio_path).lower()
    if any(k in bn for k in ("آهنگ", "music", "تیتراژ نمونه", "musickhali", "song")):
        return "music"
    return "speech"


def _compute_vad_and_silences(path, channel="auto", step_ms=50, min_long_sil_s=1.0):
    """Fast 8kHz mono envelope -> leading/trailing silence, speech islands, and silence valleys."""
    ch = sma.probe_channels(path)
    cmd = [FFMPEG, "-hide_banner", "-v", "error", "-i", path]
    if channel == "L" and ch >= 2:
        cmd += ["-af", "pan=mono|c0=c0"]
    elif channel == "R" and ch >= 2:
        cmd += ["-af", "pan=mono|c0=c1"]
    cmd += ["-ar", "8000", "-ac", "1", "-f", "s16le", "-"]
    raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    n_smp = len(raw) // 2
    if n_smp == 0:
        return {"leading_silence_end_s": 0.0, "trailing_silence_start_s": 0.0, "vad_segments": [], "long_silences": []}
    samples = struct.unpack(f"<{n_smp}h", raw)
    step = int(8000 * step_ms / 1000.0)
    dbs = []
    for i in range(0, n_smp, step):
        seg = samples[i:i + step]
        if not seg:
            continue
        rms = math.sqrt(sum(s * s for s in seg) / len(seg)) / 32768.0
        dbs.append(20.0 * math.log10(max(rms, 1e-6)))
    if not dbs:
        return {"leading_silence_end_s": 0.0, "trailing_silence_start_s": 0.0, "vad_segments": [], "long_silences": []}

    s_dbs = sorted(dbs)
    p90 = s_dbs[min(len(s_dbs) - 1, int(0.90 * len(s_dbs)))]
    p10 = s_dbs[int(0.10 * len(s_dbs))]
    active_thresh = max(p10 + 5.0, min(-28.0, p90 - 20.0))

    dt = step_ms / 1000.0
    total_s = round(n_smp / 8000.0, 3)

    # First & last active frame
    active_idxs = [i for i, d in enumerate(dbs) if d > active_thresh]
    lead_end = round(active_idxs[0] * dt, 3) if active_idxs else 0.0
    trail_start = round((active_idxs[-1] + 1) * dt, 3) if active_idxs else total_s

    # Build contiguous speech islands (bridge micro-gaps <= 0.35s) & long silences (>= min_long_sil_s)
    bridge_frames = int(0.35 / dt)
    speech_mask = [d > active_thresh for d in dbs]
    # Bridge tiny pauses inside sentences
    i = 0
    while i < len(speech_mask):
        if not speech_mask[i]:
            j = i
            while j < len(speech_mask) and not speech_mask[j]:
                j += 1
            if i > 0 and j < len(speech_mask) and (j - i) <= bridge_frames:
                for k in range(i, j):
                    speech_mask[k] = True
            i = j
        else:
            i += 1

    vad_segments = []
    long_silences = []
    i = 0
    while i < len(speech_mask):
        j = i
        flag = speech_mask[i]
        while j < len(speech_mask) and speech_mask[j] == flag:
            j += 1
        t0, t1 = round(i * dt, 3), round(min(total_s, j * dt), 3)
        seg_dbs = dbs[i:j]
        if flag and (t1 - t0) >= 0.25:
            vad_segments.append({"start_s": t0, "end_s": t1, "mean_db": round(sum(seg_dbs) / len(seg_dbs), 1)})
        elif (not flag) and (t1 - t0) >= min_long_sil_s and i > 0 and j < len(speech_mask):
            long_silences.append({"start_s": t0, "end_s": t1, "dur_s": round(t1 - t0, 3), "min_db": round(min(seg_dbs), 1)})
        i = j

    return {
        "active_thresh_db": round(active_thresh, 1),
        "leading_silence_end_s": lead_end,
        "trailing_silence_start_s": trail_start,
        "vad_segments": vad_segments,
        "long_silences": long_silences,
    }


def _measure_speech_lufs_rms(path, channel="auto"):
    ch = sma.probe_channels(path)
    af_parts = []
    if channel == "L" and ch >= 2:
        af_parts.append("pan=mono|c0=c0")
    elif channel == "R" and ch >= 2:
        af_parts.append("pan=mono|c0=c1")
    elif ch >= 2:
        af_parts.append("pan=mono|c0=0.5*c0+0.5*c1")
    # Duplicate mono to dual-mono stereo so BS.1770 matches SoundCraft Mono + +3 dB pan-law comp
    af_parts.extend(["aformat=channel_layouts=mono", "pan=stereo|c0=c0|c1=c0", "ebur128=peak=true", "astats=metadata=0:reset=0"])
    res = subprocess.run(
        [FFMPEG, "-hide_banner", "-nostats", "-i", path, "-af", ",".join(af_parts), "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    txt = res.stderr
    m_i = re.findall(r"I:\s*([-\d.]+)\s*LUFS", txt)
    m_p = re.findall(r"Peak:\s*([-\d.]+)\s*dBFS", txt)
    overall_idx = txt.rfind("Overall")
    m_rms = re.findall(r"RMS level dB:\s*([-\d.]+)", txt[overall_idx:] if overall_idx >= 0 else txt)
    lufs = float(m_i[-1]) if m_i else -24.0
    peak = float(m_p[-1]) if m_p else -1.0
    rms = float(m_rms[-1]) if m_rms and m_rms[-1] != "-inf" else round(lufs - 2.0, 2)
    return round(lufs, 2), round(rms, 2), round(peak, 2)


def scan_file(episode_dir, audio_path, kind="auto", force=False):
    """Run zero-token DSP scan & create/reuse SHA-256 cached JSON Twin for one audio file."""
    ap = os.path.abspath(audio_path)
    ep = os.path.abspath(episode_dir)
    if not os.path.isfile(ap):
        raise FileNotFoundError(f"Audio file not found: {ap}")

    sha = file_sha256(ap)
    pp = profile_path_for(ep, ap, sha)
    rel = os.path.relpath(ap, ep).replace("\\", "/") if os.path.commonpath([ap, ep]) == ep else ap

    if os.path.exists(pp) and not force:
        with open(pp, "r", encoding="utf-8") as f:
            existing = json.load(f)
        if existing.get("sha256") == sha:
            # Ensure index points to it
            idx = load_index(ep)
            idx["files"][rel] = {
                "profile": os.path.basename(pp),
                "sha256": sha,
                "kind": existing["kind"],
                "duration_s": existing["dsp"]["duration_s"],
                "listened": bool(existing.get("semantic", {}).get("listened")),
            }
            save_index(ep, idx)
            return existing, pp, True  # cache hit!

    # Preserve prior semantic annotations if re-scanning with --force on same file
    prior_semantic = None
    prior_history = []
    if os.path.exists(pp):
        with open(pp, "r", encoding="utf-8") as f:
            old = json.load(f)
        prior_semantic = old.get("semantic")
        prior_history = old.get("history", [])

    resolved_kind = infer_kind(ap) if kind == "auto" else kind
    stream = mbl.probe_stream(ap)

    if resolved_kind == "music":
        # Single FFmpeg pass -> derive all 4 gain targets mathematically in O(1) (3x faster!)
        bed_standalone = mbl.analyze_music_bed(ap, mode="standalone")
        ml = bed_standalone["measured_lufs"]
        mp = bed_standalone["measured_true_peak_dbfs"]
        max_g = round(mbl.TRUE_PEAK_CEILING_DBFS - mp, 2)
        dsp = {
            "duration_s": stream["duration_s"],
            "sample_rate": stream["sample_rate"],
            "channels": stream["channels"],
            "stereo_ok": stream["channels"] >= 2,
            "lufs": ml,
            "rms_dbfs": bed_standalone["measured_rms_dbfs"],
            "true_peak_dbfs": mp,
            "music_gains_db": {
                "standalone_-17.5": round(min(-17.5 - ml, max_g), 2),
                "bed_sparse_sc5db": round(min(-32.0 + 5.0 - ml, max_g), 2),
                "bed_sparse_static": round(min(-32.0 - ml, max_g), 2),
                "bed_standard_static": round(min(-34.0 - ml, max_g), 2),
                "bed_dense_static": round(min(-37.0 - ml, max_g), 2),
            },
            "warnings": bed_standalone["warnings"],
        }
    else:
        sa = sma.analyze_speech_file(ap)
        ch_pick = "L" if sa["strategy"] == "use_left_only" else ("R" if sa["strategy"] == "use_right_only" else "auto")
        lufs, rms, peak = _measure_speech_lufs_rms(ap, channel=ch_pick)
        vad = _compute_vad_and_silences(ap, channel=ch_pick)
        dsp = {
            "duration_s": stream["duration_s"],
            "sample_rate": stream["sample_rate"],
            "channels": stream["channels"],
            "lufs_dualmono": lufs,
            "rms_dbfs": rms,
            "true_peak_dbfs": peak,
            "recommended_clip_gain_db": round(-16.0 - lufs, 2),
            "needs_preamp_folddown": lufs < -48.0,
            "stereo_audit": {
                "status": sa["status"],
                "strategy": sa["strategy"],
                "diff_lr_db": sa.get("diff_lr_db"),
                "phase_corr": sa.get("phase_corr"),
            },
            "active_channel": ch_pick,
            **vad,
        }

    semantic = prior_semantic or {
        "listened": False,
        "listened_at": None,
        "speaker": None,
        "gender": None,
        "role": None,
        "summary": None,
        "suggested_song": None,
        "transcript_segments": [],
        "titraj_candidates": [],
        "verified_cuts": [],
        "notes": "",
    }
    history = list(prior_history)
    history.append({"ts": _now_iso(), "event": "dsp_scan", "tool": "media_twin.py"})

    doc = {
        "schema_version": 1,
        "kind": resolved_kind,
        "file": os.path.basename(ap),
        "rel_path": rel,
        "abs_path": ap,
        "sha256": sha,
        "size_bytes": os.path.getsize(ap),
        "dsp": dsp,
        "semantic": semantic,
        "history": history,
    }
    with open(pp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)

    idx = load_index(ep)
    idx["files"][rel] = {
        "profile": os.path.basename(pp),
        "sha256": sha,
        "kind": resolved_kind,
        "duration_s": stream["duration_s"],
        "listened": bool(semantic.get("listened")),
    }
    save_index(ep, idx)
    return doc, pp, False


def _parse_srt_time(ts):
    h, m, rest = ts.strip().split(":")
    s, ms = rest.replace(".", ",").split(",")
    return round(int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0, 3)


def import_srt(episode_dir, audio_path, srt_path):
    """Ingest a timestamped .srt directly into a file's JSON Twin (0 tokens!) and mark listened=True."""
    doc, pp, _ = scan_file(episode_dir, audio_path)
    text = open(srt_path, "r", encoding="utf-8-sig").read()
    blocks = re.split(r"\r?\n\s*\r?\n", text.strip())
    segs = []
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        tline_idx = 1 if "-->" in lines[1] else (0 if "-->" in lines[0] else -1)
        if tline_idx < 0:
            continue
        a, b = lines[tline_idx].split("-->")
        body = " ".join(lines[tline_idx + 1:]).strip()
        segs.append({"start_s": _parse_srt_time(a), "end_s": _parse_srt_time(b), "text": body, "tag": "speech"})
    doc["semantic"]["transcript_segments"] = segs
    doc["semantic"]["listened"] = True
    doc["semantic"]["listened_at"] = _now_iso()
    doc["history"].append({"ts": _now_iso(), "event": "import_srt", "srt": os.path.basename(srt_path), "segments": len(segs)})
    with open(pp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    idx = load_index(episode_dir)
    if doc["rel_path"] in idx["files"]:
        idx["files"][doc["rel_path"]]["listened"] = True
        save_index(episode_dir, idx)
    return doc, pp


def annotate_file(episode_dir, audio_path, patch, snap_quotes=True):
    """Persist one-time listen annotations into a file's JSON Twin; optionally auto-snap quotes via snap_cut."""
    doc, pp, _ = scan_file(episode_dir, audio_path)
    sem = doc["semantic"]
    ch = doc["dsp"].get("active_channel", "auto")
    for k, v in patch.items():
        sem[k] = v
    if snap_quotes and doc["kind"] == "speech":
        for key in ("titraj_candidates",):
            for q in sem.get(key) or []:
                if "start_s" in q and "end_s" in q and not q.get("snapped"):
                    sr = snap_cut.snap_region(doc["abs_path"], q["start_s"], q["end_s"], channel=ch)
                    q["start_s"] = sr["snapped_start_s"]
                    q["end_s"] = sr["snapped_end_s"]
                    q["snapped"] = True
                    q["edge_clip_fixed"] = sr["edge_clip_detected"]
    if "listened" not in patch:
        sem["listened"] = True
    if sem.get("listened") and not sem.get("listened_at"):
        sem["listened_at"] = _now_iso()
    doc["history"].append({"ts": _now_iso(), "event": "annotate", "keys": sorted(patch.keys())})
    with open(pp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    idx = load_index(episode_dir)
    if doc["rel_path"] in idx["files"]:
        idx["files"][doc["rel_path"]]["listened"] = bool(sem.get("listened"))
        save_index(episode_dir, idx)
    return doc, pp


def load_twin_by_basename(episode_dir, basename_or_stem):
    """Find a loaded JSON Twin matching an audio filename or stem (used by scraft_twin.py)."""
    ep = os.path.abspath(episode_dir)
    idx = load_index(ep)
    target = os.path.splitext(os.path.basename(basename_or_stem))[0].lower()
    # Strip SoundCraft channel split suffixes (.L / .R)
    target_clean = re.sub(r"\.(l|r)$", "", target).strip()
    pdir = profiles_dir(ep)
    for rel, meta in idx.get("files", {}).items():
        st = os.path.splitext(os.path.basename(rel))[0].lower().strip()
        if st == target_clean or st.replace(" ", "") == target_clean.replace(" ", ""):
            pp = os.path.join(pdir, meta["profile"])
            if os.path.exists(pp):
                with open(pp, "r", encoding="utf-8") as f:
                    return json.load(f)
    return None


def query_text_in_range(twin, start_s, end_s):
    """Return transcript snippet overlapping [start_s..end_s] from a JSON Twin (0 tokens)."""
    if not twin:
        return None
    segs = (twin.get("semantic") or {}).get("transcript_segments") or []
    hits = [s["text"] for s in segs if s["end_s"] >= start_s and s["start_s"] <= end_s and s.get("text")]
    if hits:
        joined = " ".join(hits)
        return joined[:160] + ("..." if len(joined) > 160 else "")
    # Fallback: check titraj_candidates
    for q in (twin.get("semantic") or {}).get("titraj_candidates") or []:
        if q.get("end_s", 0) >= start_s and q.get("start_s", 0) <= end_s and q.get("text"):
            return q["text"][:160]
    return None


def _selftest():
    """Verify full Listen-Once JSON Twin lifecycle on synthetic speech + music WAVs."""
    tmp = tempfile.mkdtemp(prefix="media_twin_selftest_")
    try:
        ep = os.path.join(tmp, "EpTest")
        os.makedirs(os.path.join(ep, "mihman"), exist_ok=True)
        os.makedirs(os.path.join(ep, "ahang"), exist_ok=True)
        sr = 16000
        # 3s speech WAV: silence [0..0.5], speech [0.5..2.4], silence [2.4..3.0]
        smp = [0] * (sr * 3)
        for i in range(int(0.5 * sr), int(2.4 * sr)):
            smp[i] = int(9000 * math.sin(2 * math.pi * 350 * i / sr))
        sp_wav = os.path.join(ep, "mihman", "guest_test.wav")
        with wave.open(sp_wav, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(array.array("h", smp).tobytes())

        # 2s stereo music WAV
        st_smp = []
        for i in range(sr * 2):
            st_smp.extend([int(7000 * math.sin(2 * math.pi * 440 * i / sr)), int(7000 * math.sin(2 * math.pi * 550 * i / sr))])
        mu_wav = os.path.join(ep, "ahang", "song_test.wav")
        with wave.open(mu_wav, "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(array.array("h", st_smp).tobytes())

        # 1) Scan speech & verify cache hit on second call
        d1, pp1, hit1 = scan_file(ep, sp_wav)
        assert not hit1 and d1["kind"] == "speech" and d1["semantic"]["listened"] is False, d1
        d1b, _, hit1b = scan_file(ep, sp_wav)
        assert hit1b is True and d1b["sha256"] == d1["sha256"]

        # 2) Scan music & verify stereo_ok + bed gains
        dm, _, _ = scan_file(ep, mu_wav)
        assert dm["kind"] == "music" and dm["dsp"]["stereo_ok"] is True and "bed_standard_static" in dm["dsp"]["music_gains_db"]

        # 3) Import SRT -> marks listened=True and supports range query
        srt_p = os.path.join(ep, "guest.srt")
        with open(srt_p, "w", encoding="utf-8") as f:
            f.write("1\n00:00:00,500 --> 00:00:02,400\nیلدا شب امید و زندگی است\n")
        d2, _ = import_srt(ep, sp_wav, srt_p)
        assert d2["semantic"]["listened"] is True and len(d2["semantic"]["transcript_segments"]) == 1
        assert "یلدا" in (query_text_in_range(d2, 1.0, 1.5) or "")

        # 4) Annotate with deliberately clipped quote -> auto-snapped via snap_cut!
        d3, _ = annotate_file(ep, sp_wav, {
            "speaker": "مهمان تست",
            "gender": "F",
            "titraj_candidates": [{"start_s": 0.65, "end_s": 2.25, "text": "یلدا شب امید و زندگی است"}],
        }, snap_quotes=True)
        q0 = d3["semantic"]["titraj_candidates"][0]
        assert q0["snapped"] is True and q0["start_s"] <= 0.55 and q0["end_s"] >= 2.38, q0

        # 5) Lookup by .L split name works cleanly
        found = load_twin_by_basename(ep, "guest_test.L.wav")
        assert found is not None and found["semantic"]["speaker"] == "مهمان تست"

        print("MEDIA_TWIN SELFTEST: OK (5/5 Listen-Once JSON Twin cases passed)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Listen-Once Audio Digital Twin Engine (Editor_47)")
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")

    p_scan = sub.add_parser("scan")
    p_scan.add_argument("--episode", required=True)
    p_scan.add_argument("--file", required=True)
    p_scan.add_argument("--kind", choices=("auto", "speech", "music"), default="auto")
    p_scan.add_argument("--force", action="store_true")
    p_scan.add_argument("--json", action="store_true")

    p_sdir = sub.add_parser("scan-dir")
    p_sdir.add_argument("--episode", required=True)
    p_sdir.add_argument("--dir", required=True)
    p_sdir.add_argument("--kind", choices=("auto", "speech", "music"), default="auto")
    p_sdir.add_argument("--force", action="store_true")

    p_stat = sub.add_parser("status")
    p_stat.add_argument("--episode", required=True)
    p_stat.add_argument("--json", action="store_true")

    p_srt = sub.add_parser("import-srt")
    p_srt.add_argument("--episode", required=True)
    p_srt.add_argument("--file", required=True)
    p_srt.add_argument("--srt", required=True)

    p_ann = sub.add_parser("annotate")
    p_ann.add_argument("--episode", required=True)
    p_ann.add_argument("--file", required=True)
    p_ann.add_argument("--patch-json", required=True)
    p_ann.add_argument("--no-snap", action="store_true")

    p_q = sub.add_parser("query")
    p_q.add_argument("--episode", required=True)
    p_q.add_argument("--file", required=True)
    p_q.add_argument("--start", type=float, default=0.0)
    p_q.add_argument("--end", type=float, default=None)

    args = ap.parse_args()
    if args.selftest:
        return _selftest()
    if not args.cmd:
        ap.print_help()
        return 1

    if args.cmd == "scan":
        doc, pp, hit = scan_file(args.episode, args.file, kind=args.kind, force=args.force)
        if args.json:
            print(json.dumps(doc, ensure_ascii=False, indent=2))
        else:
            tag = "CACHE_HIT" if hit else "SCANNED"
            lt = "SKIP_LISTEN (already annotated)" if doc["semantic"]["listened"] else "NEEDS_ONE_TIME_LISTEN"
            print(f"[{tag}] {doc['file']} ({doc['kind']}, {doc['dsp']['duration_s']}s) -> {lt} | {os.path.basename(pp)}")
        return 0

    if args.cmd == "scan-dir":
        files = sorted(
            os.path.join(args.dir, fn) for fn in os.listdir(args.dir)
            if os.path.isfile(os.path.join(args.dir, fn)) and fn.lower().endswith(AUDIO_EXTS)
        )
        hits = 0
        for fp in files:
            doc, _, hit = scan_file(args.episode, fp, kind=args.kind, force=args.force)
            hits += int(hit)
            lt = "SKIP_LISTEN" if doc["semantic"]["listened"] else "NEEDS_LISTEN"
            print(f"  [{'HIT ' if hit else 'SCAN'}] {doc['kind']:6s} | {doc['dsp']['duration_s']:6.1f}s | {lt:12s} | {doc['file']}")
        print(f"MEDIA_TWIN SCAN-DIR OK: {len(files)} files ({hits} cache hits)")
        return 0

    if args.cmd == "status":
        idx = load_index(args.episode)
        if args.json:
            print(json.dumps(idx, ensure_ascii=False, indent=2))
        else:
            files = idx.get("files", {})
            done = sum(1 for v in files.values() if v.get("listened"))
            print(f"MEDIA TWIN STATUS: {done}/{len(files)} listened (cached profiles in scratch/media_profiles/)")
            for rel, meta in sorted(files.items()):
                st = "SKIP_LISTEN" if meta.get("listened") else "NEEDS_LISTEN"
                print(f"  [{st:12s}] {meta.get('kind','?'):6s} | {meta.get('duration_s',0):6.1f}s | {rel}")
        return 0

    if args.cmd == "import-srt":
        doc, pp = import_srt(args.episode, args.file, args.srt)
        print(f"IMPORTED SRT -> {pp} ({len(doc['semantic']['transcript_segments'])} segments, listened=True)")
        return 0

    if args.cmd == "annotate":
        patch = json.load(open(args.patch_json, encoding="utf-8")) if os.path.isfile(args.patch_json) else json.loads(args.patch_json)
        doc, pp = annotate_file(args.episode, args.file, patch, snap_quotes=not args.no_snap)
        print(f"ANNOTATED -> {pp} (listened={doc['semantic']['listened']})")
        return 0

    if args.cmd == "query":
        twin = load_twin_by_basename(args.episode, args.file)
        if not twin:
            print("NOT_FOUND")
            return 1
        end_s = args.end if args.end is not None else args.start + 5.0
        txt = query_text_in_range(twin, args.start, end_s)
        print(json.dumps({"file": twin["file"], "range": [args.start, end_s], "text": txt, "listened": twin["semantic"]["listened"]}, ensure_ascii=False, indent=2))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

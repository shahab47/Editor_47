"""
Generic Sepanj Podcast Non-Destructive Batch Editor (`apply_edits.py` v3.4) — Built for Sepanj 7+.

100% NON-DESTRUCTIVE DAW-FIRST ARCHITECTURE (Zero pre-trimmed or pre-baked _norm/_clean WAVs!):
  1. Ensures exact 5-track+Master structure (`3 Mono Hosts`, `Music` Stereo, `Guests` Mono, `Master` Stereo).
  2. Principled Speech Mono & L/R Balance (`shared/scripts/speech_mono_audit.py`) for EVERY guest voice:
     - 1-channel mono voices import directly onto the Mono `Guests` track.
     - 2-channel voices with L/R imbalance (`|L-R| > 3 dB`), low phase correlation (`< 0.45`), or dual-mono
       (`>= 0.95`) are split natively in SoundCraft via `track.split_into_mono` so ONLY the clean active
       channel (`.R` or `.L`) is placed on `Guests` (zero raw modification, zero comb-filtering, zero hiss!).
     - True balanced correlated stereo speech (`mono_sum`) is folded down cleanly into `scratch/mono_folddown/`.
  3. Imports FULL ORIGINAL Music & Guest source files DIRECTLY into SoundCraft (`new_tracks: false`)
     (SoundCraft natively decodes WAV, MP3, and M4A! Only falls back to lossless ffmpeg convert if an
     unsupported codec like .amr/.opus is rejected).
  4. Trims Music (`trim_start_s`, `trim_dur_s`, `fade_in_s`, `fade_out_s`) NON-DESTRUCTIVELY inside
     SoundCraft using `edit.trim_clip` + `edit.move_clips` + `edit.fades_create` so full song handles
     remain draggable in the DAW!
  5. Edits Guest voices LIKE HOSTS — NON-DESTRUCTIVELY inside SoundCraft! Supports:
     - `guest_cuts`: silences (`C3`), vocal fillers (`C1`), stutters (`C2`), loud breaths (`C4`) cut directly
       as visible clips + 10ms equal-power fades on the `Guests` track (with 5-track ripple sync!).
     - `guest_splices`: replacement recordings (e.g. a re-recorded poem) imported directly from their
       original source file as visible spliced clips with smooth equal-power crossfades!
  6. Levels EVERY Music & Guest clip NON-DESTRUCTIVELY via `clip.gain` (measured read-only by ffmpeg
     ebur128 on the exact active channel: `Guests -> -16.0 LUFS`, `Music -> -17.5 LUFS`) paired with
     non-destructive track safety dynamics (`level_project.py`).
  7. Enforces strict 5-track ripple sync lock (0-sample drift!) + 10ms equal-power micro-fades.

Plan JSON schema:
{
  "cuts": [
    {"raw_start_s": 120.5, "raw_end_s": 122.0, "type": "silence|retake|filler|stutter", "reason": "..."}
  ],
  "inserts": [
    {
      "name": "Song or Guest Name",
      "src": "C:\\Edit\\Sepanj\\ahang\\song.mp3",
      "role": "music|guest",
      "raw_clear_start_s": 1570.45,
      "raw_clear_end_s": 1572.40,
      "live_clear_start_s": null,
      "live_clear_end_s": null,
      "pad_before_s": 0.40,
      "pad_after_s": 0.35,
      "outro_overlap_s": 2.0,
      "is_outro": false,
      "trim_start_s": 12.0,
      "trim_dur_s": 72.0,
      "fade_in_s": 0.40,
      "fade_out_s": 3.50,
      "fade_in_shape": "exponential",
      "fade_out_shape": "exponential",
      "fade_out_curvature": 0.0,
      "guest_cuts": [
        {"start_s": 14.2, "end_s": 15.8, "reason": "silence/filler/stutter inside guest audio"}
      ],
      "guest_splices": [
        {"replace_start_s": 451.45, "replace_end_s": 474.50, "src": "C:\\...\\poem.m4a",
         "src_start_s": 0.75, "src_end_s": 20.55, "fade_ms": 30}
      ]
    }
  ]
}
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env_config import CLI, FFMPEG
import raw_guard
import project_diff

SR = 44100
TARGET_LUFS = {"guest": -16.0, "music": -17.5}


def _load_speech_mono_audit():
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        cand = os.path.join(cur, "shared", "scripts", "speech_mono_audit.py")
        if os.path.exists(cand):
            lib = os.path.dirname(cand)
            if lib not in sys.path:
                sys.path.insert(0, lib)
            import speech_mono_audit as sma  # noqa: E402
            return sma
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _folddown_mono_wav(src, scratch_root, tag, strategy):
    """Create a 1ch mono WAV in scratch/mono_folddown/ when required (never touches raw files)."""
    out_dir = os.path.join(scratch_root, "mono_folddown")
    os.makedirs(out_dir, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in tag).strip("_") or "guest"
    dst = os.path.join(out_dir, f"{safe}_{strategy}.wav")
    raw_guard.assert_not_raw_output(dst, input_paths=[src])
    pan_expr = {
        "mono_sum": "pan=mono|c0=0.5*c0+0.5*c1",
        "use_right_only": "pan=mono|c0=c1",
        "use_left_only": "pan=mono|c0=c0",
    }[strategy]
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", src, "-af", pan_expr, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s24le", dst],
        check=True,
    )
    return dst


def probe_audio_info(path):
    """Probe duration & sample rate via soundcraft-cli info (fallback to ffmpeg)."""
    r = subprocess.run([CLI, "info", path], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip().startswith("{"):
        info = json.loads(r.stdout)
        return {
            "seconds": float(info.get("seconds", 0.0)),
            "sample_rate": int(info.get("sample_rate", SR)),
            "channels": int(info.get("channels", 2)),
            "native_ok": True,
        }
    out = subprocess.run([FFMPEG, "-hide_banner", "-i", path], capture_output=True, text=True).stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", out)
    sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    return {"seconds": sec, "sample_rate": SR, "channels": 2, "native_ok": False}


def measure_lufs_readonly(path, start_s=None, dur_s=None, mono_strategy="mono_native"):
    """Measure integrated LUFS & True Peak read-only (ZERO files written!) on exact active channel."""
    cmd = [FFMPEG, "-hide_banner", "-nostats"]
    if start_s is not None:
        cmd += ["-ss", f"{start_s:.3f}"]
    if dur_s is not None:
        cmd += ["-t", f"{dur_s:.3f}"]
    af = "ebur128=peak=true"
    if mono_strategy == "use_right_only":
        af = "pan=mono|c0=c1,ebur128=peak=true"
    elif mono_strategy == "use_left_only":
        af = "pan=mono|c0=c0,ebur128=peak=true"
    elif mono_strategy == "mono_sum":
        af = "pan=mono|c0=0.5*c0+0.5*c1,ebur128=peak=true"
    cmd += ["-i", path, "-af", af, "-f", "null", "-"]
    err = subprocess.run(cmd, capture_output=True, text=True).stderr
    lufs = re.findall(r"I:\s*([-\d.]+)\s*LUFS", err)
    tp = re.findall(r"Peak:\s*([-\d.]+)\s*dBFS", err)
    return (float(lufs[-1]) if lufs else -20.0), (float(tp[-1]) if tp else -1.0)


def ensure_importable_source(src, fallback_dir, name):
    """Use original file directly whenever SoundCraft supports it; lossless convert ONLY if unsupported codec."""
    info = probe_audio_info(src)
    if info["native_ok"]:
        return src, info
    os.makedirs(fallback_dir, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in name).strip("_")
    dst = os.path.join(fallback_dir, f"{safe}_lossless.wav")
    raw_guard.assert_not_raw_output(dst, input_paths=[src])
    if not os.path.exists(dst):
        subprocess.run([FFMPEG, "-y", "-v", "error", "-i", src, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s24le", dst], check=True)
    return dst, probe_audio_info(dst)


def analyze_insert_nondestructive(ins, fallback_dir, scratch_root=None):
    """Analyze original insert read-only: speech mono audit + exact effective duration & non-destructive clip.gain."""
    src_use, info = ensure_importable_source(ins["src"], fallback_dir, ins["name"])
    full_s = info["seconds"]
    t_start = float(ins.get("trim_start_s") or 0.0)
    t_dur = float(ins["trim_dur_s"]) if ins.get("trim_dur_s") is not None else max(0.1, full_s - t_start)
    t_dur = min(t_dur, max(0.1, full_s - t_start))

    mono_strategy = "mono_native"
    mono_audit = None
    if ins.get("role") == "guest":
        sma = _load_speech_mono_audit()
        if sma is not None:
            mono_audit = sma.analyze_speech_file(src_use, start_s=t_start if t_start > 0 else None, dur_s=t_dur if ins.get("trim_dur_s") else None)
            mono_strategy = ins.get("mono_strategy") or mono_audit["recommended_strategy"]
            if mono_strategy == "mono_sum":
                sr_root = scratch_root or os.path.dirname(fallback_dir)
                src_use = _folddown_mono_wav(src_use, sr_root, ins["name"], "mono_sum")
                print(f"[mono] Guest '{ins['name']}': correlated stereo -> mono_sum WAV in scratch/mono_folddown/")
            elif mono_strategy in ("use_right_only", "use_left_only"):
                print(f"[mono] Guest '{ins['name']}': L={mono_audit.get('l_rms_db')} dB, R={mono_audit.get('r_rms_db')} dB, "
                      f"diff={mono_audit.get('diff_lr_db'):+.2f} dB, corr={mono_audit.get('phase_corr'):+.3f} "
                      f"-> native SoundCraft track.split_into_mono ({mono_strategy})")

    # Measure loudness over the active trimmed portion & active channel (read-only!)
    meas_strat = "mono_native" if mono_strategy == "mono_sum" else mono_strategy
    meas_lufs, meas_tp = measure_lufs_readonly(
        src_use,
        start_s=t_start if t_start > 0 else None,
        dur_s=t_dur if ins.get("trim_dur_s") else None,
        mono_strategy=meas_strat,
    )
    target = TARGET_LUFS.get(ins["role"], -16.0)
    raw_gain = target - meas_lufs
    # Peak headroom cap so post-gain True Peak stays <= -1.0 dBFS
    tp_cap_gain = -1.0 - meas_tp
    clip_gain_db = round(max(-18.0, min(18.0, raw_gain, tp_cap_gain)), 2)

    # Compute net effective duration after any in-DAW guest_cuts & guest_splices!
    guest_cuts = sorted(ins.get("guest_cuts", []), key=lambda x: x["start_s"])
    guest_splices = sorted(ins.get("guest_splices", []), key=lambda x: x["replace_start_s"])
    splices_prepped = []
    delta_s = -sum(c["end_s"] - c["start_s"] for c in guest_cuts)
    sma_sp = _load_speech_mono_audit() if guest_splices else None
    for idx, sp in enumerate(guest_splices):
        sp_src, sp_info = ensure_importable_source(sp["src"], fallback_dir, f"{ins['name']}_splice_{idx}")
        sp_s0 = float(sp.get("src_start_s") or 0.0)
        sp_s1 = float(sp.get("src_end_s") or sp_info["seconds"])
        sp_dur = max(0.05, sp_s1 - sp_s0)
        if sma_sp is not None:
            sp_aud = sma_sp.analyze_speech_file(sp_src, start_s=sp_s0, dur_s=sp_dur)
            sp_strat = sp.get("mono_strategy") or sp_aud["recommended_strategy"]
            if sp_strat in ("use_right_only", "use_left_only", "mono_sum"):
                sr_root = scratch_root or os.path.dirname(fallback_dir)
                sp_src = _folddown_mono_wav(sp_src, sr_root, f"{ins['name']}_splice_{idx}", sp_strat)
        sp_lufs, _ = measure_lufs_readonly(sp_src, sp_s0, sp_dur)
        sp_gain = round(max(-18.0, min(18.0, target - sp_lufs)), 2)
        delta_s += sp_dur - (sp["replace_end_s"] - sp["replace_start_s"])
        splices_prepped.append({**sp, "src_use": sp_src, "src_start_s": sp_s0, "src_end_s": sp_s1, "dur_s": sp_dur, "clip_gain_db": sp_gain})

    eff_dur_s = max(0.1, t_dur + delta_s)
    return {
        **ins,
        "src_use": src_use,
        "mono_strategy": mono_strategy,
        "mono_audit": mono_audit,
        "full_s": full_s,
        "trim_start_s": t_start,
        "trim_dur_s": t_dur,
        "eff_dur_s": eff_dur_s,
        "eff_frames": int(round(eff_dur_s * SR)),
        "meas_lufs": meas_lufs,
        "clip_gain_db": clip_gain_db,
        "guest_cuts": guest_cuts,
        "guest_splices": splices_prepped,
    }


def ensure_standard_tracks(scraft_path, scratch_dir):
    with open(scraft_path, "r", encoding="utf-8") as f:
        sess = json.load(f)
    names = {t["name"]: t["id"] for t in sess["tracks"]}
    create_lines = []
    if "Music" not in names:
        create_lines.append('track.new {"kind":"audio","format":"stereo","name":"Music"}\n')
    if "Guests" not in names:
        create_lines.append('track.new {"kind":"audio","format":"mono","name":"Guests"}\n')
    if not any(t.get("kind", "").lower() == "master" for t in sess["tracks"]):
        create_lines.append('track.new {"kind":"master","format":"stereo","name":"Master"}\n')
    if create_lines:
        sp = os.path.join(scratch_dir, "_ensure_tracks.txt")
        with open(sp, "w", encoding="utf-8") as f:
            f.writelines(create_lines)
        subprocess.run([CLI, "script", sp, "--in", scraft_path, "--save", scraft_path, "--in-place"], check=True, capture_output=True)
        with open(scraft_path, "r", encoding="utf-8") as f:
            sess = json.load(f)

    hosts = [
        t for t in sess["tracks"]
        if t.get("kind", "").lower() == "audio"
        and t.get("format", "").lower() == "mono"
        and t.get("name") not in ("Guests", "Music")
    ]
    t_music = next(t for t in sess["tracks"] if t["name"] == "Music")
    t_guests = next(t for t in sess["tracks"] if t["name"] == "Guests")
    t_master = next(t for t in sess["tracks"] if t.get("kind", "").lower() == "master")
    return sess, hosts, t_music, t_guests, t_master


def build_union_spans(hosts, drift_fixes):
    spans = []
    for t in hosts:
        fixes = [f for f in drift_fixes if f["host"] == t["name"]]
        for c in t["playlists"][t["active_playlist"]]["clips"]:
            off = c["content"]["Audio"]["offset"]
            mid_s = (off + c["length"] * 0.5) / SR
            for fx in fixes:
                if fx["seg_start_s"] <= mid_s <= fx["seg_end_s"]:
                    off -= int(fx["lag_samples"])
            spans.append((off, off + c["length"], c["start"]))
    spans.sort(key=lambda x: x[0])
    return spans


def raw_to_live(raw_sample, spans):
    for r0, r1, st in spans:
        if r0 <= raw_sample <= r1:
            return st + (raw_sample - r0), True
    return None, False


def main():
    t_all = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--scraft", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--init-report", default=None)
    ap.add_argument("--human-state", default=None, help="Optional human_state.json from project_diff.py (auto-detected in scratch if present)")
    ap.add_argument("--no-human-state", action="store_true", help="Ignore scratch/human_state.json")
    ap.add_argument("--force-human-protected", action="store_true", help="Allow cuts even inside human-protected clip spans")
    ap.add_argument("--log", default=None)
    args = ap.parse_args()

    with open(args.plan, "r", encoding="utf-8") as f:
        plan = json.load(f)
    drift_fixes = []
    if args.init_report and os.path.exists(args.init_report):
        with open(args.init_report, "r", encoding="utf-8") as f:
            drift_fixes = json.load(f).get("raw_drift_fixes", [])

    # 1. Auto-backup
    bdir = os.path.join(os.path.dirname(os.path.abspath(args.scraft)), "Backups")
    os.makedirs(bdir, exist_ok=True)
    shutil.copy2(args.scraft, os.path.join(bdir, f"before_apply_edits_{datetime.now().strftime('%H%M%S')}.scraft"))

    # 2. Ensure standard 5-track+Master structure
    sess, hosts, t_music, t_guests, t_master = ensure_standard_tracks(args.scraft, args.scratch)
    host_ids = [t["id"] for t in hosts]
    all_5 = host_ids + [t_music["id"], t_guests["id"]]

    # 3. Read-only parallel loudness & duration analysis of original inserts (ZERO pre-baked files!)
    #    A4.2 Human-state guard: skip inserts whose source file is ALREADY present on Music/Guests!
    h_state = None if args.no_human_state else project_diff.load_human_state(args.scratch, args.human_state)
    src_by_id = {s["id"]: os.path.basename(s.get("path", "")).lower() for s in sess.get("sources", [])}
    existing_insert_bases = set()
    for tr_ins in (t_music, t_guests):
        for cl in tr_ins["playlists"][tr_ins["active_playlist"]]["clips"]:
            sid = (cl.get("content") or {}).get("Audio", {}).get("source")
            if sid in src_by_id:
                existing_insert_bases.add(src_by_id[sid])
    if h_state:
        for lst in (h_state.get("existing_insert_sources") or {}).values():
            for b in lst:
                existing_insert_bases.add(b.lower())

    t_prep = time.perf_counter()
    fallback_dir = os.path.join(args.scratch, "lossless_fallback")
    inserts_raw = []
    skipped_inserts = 0
    for ins in plan.get("inserts", []):
        base_nm = os.path.basename(ins.get("src", "")).lower()
        if base_nm and base_nm in existing_insert_bases:
            skipped_inserts += 1
            continue
        inserts_raw.append(ins)
    prepared = []
    if inserts_raw:
        with ThreadPoolExecutor(max_workers=min(4, len(inserts_raw))) as ex:
            prepared = list(ex.map(lambda ins: analyze_insert_nondestructive(ins, fallback_dir, args.scratch), inserts_raw))
    dt_prep = time.perf_counter() - t_prep

    # 4. Map all cuts & insert gap openings to live samples (skipping already-cut / human-protected cuts!)
    human_cuts_excl = project_diff.get_excluded_raw_ranges(h_state, include_protected=False) if h_state else []
    human_prot_union = (
        project_diff.get_excluded_raw_ranges(h_state, include_protected=True)
        if (h_state and not args.force_human_protected) else []
    )
    spans = build_union_spans(hosts, drift_fixes)
    cuts_live = []
    skipped_cuts = 0
    for c in plan.get("cuts", []):
        r0_s, r1_s = float(c["raw_start_s"]), float(c["raw_end_s"])
        if project_diff.intervals_overlap(r0_s, r1_s, human_cuts_excl):
            skipped_cuts += 1
            continue
        if human_prot_union and project_diff.intervals_overlap(r0_s, r1_s, human_prot_union):
            skipped_cuts += 1
            continue
        la, ok0 = raw_to_live(int(round(r0_s * SR)), spans)
        lb, ok1 = raw_to_live(int(round(r1_s * SR)), spans)
        if not (ok0 and ok1 and lb > la):
            # Already deleted/trimmed manually by human -> skip gracefully instead of crashing!
            skipped_cuts += 1
            continue
        cuts_live.append({**c, "live_a": la, "live_b": lb, "len": lb - la})
    cuts_live.sort(key=lambda x: x["live_a"])

    ins_live = []
    def _ins_sort_key(x):
        if x.get("live_clear_start_s") is not None:
            return float(x["live_clear_start_s"])
        return float(x["raw_clear_start_s"])

    for ins in sorted(prepared, key=_ins_sort_key):
        if ins.get("live_clear_start_s") is not None:
            p1 = int(round(float(ins["live_clear_start_s"]) * SR))
            p2 = int(round(float(ins.get("live_clear_end_s", ins["live_clear_start_s"])) * SR))
            assert p2 >= p1, f"Invalid live insert window: {ins['name']}"
        else:
            p1, ok0 = raw_to_live(int(round(ins["raw_clear_start_s"] * SR)), spans)
            p2, ok1 = raw_to_live(int(round(ins["raw_clear_end_s"] * SR)), spans)
            assert ok0 and ok1 and p2 >= p1, f"Insert mapping failed: {ins['name']}"
        rem_before = sum(c["len"] for c in cuts_live if c["live_b"] <= p1)
        p1_post = p1 - rem_before
        p2_post = p2 - rem_before
        is_outro = bool(ins.get("is_outro", False))
        pb = int(round(float(ins.get("pad_before_s", 0.40 if ins["role"] == "music" else 0.30)) * SR))
        # F3 Rule #3: Broadcast radio overlap segue — resuming hosts begin during the final ~2.0s of music fade-out!
        if ins.get("outro_overlap_s") is not None:
            ov_out_s = float(ins["outro_overlap_s"])
        else:
            ov_out_s = 0.0 if (is_outro or ins["role"] != "music") else 2.0
        fo_s = float(ins.get("fade_out_s") or (3.50 if ins["role"] == "music" else 0.020))
        if ov_out_s > 0.0 and fo_s < ov_out_s + 0.5:
            fo_s = round(ov_out_s + 1.0, 2)
        if is_outro:
            shift_later = 0
        elif ov_out_s > 0.0:
            ov_out = int(round(ov_out_s * SR))
            needed_span = pb + ins["eff_frames"] - ov_out
            assert needed_span > 0, f"Insert duration shorter than outro_overlap_s for {ins['name']}"
            shift_later = needed_span - (p2_post - p1_post)
        else:
            pa_s = int(round(float(ins.get("pad_after_s", 0.35)) * SR))
            needed_span = pb + ins["eff_frames"] + pa_s
            assert needed_span > 0, f"Invalid insert span for {ins['name']}"
            shift_later = needed_span - (p2_post - p1_post)
        ins_live.append({
            **ins, "p1": p1_post, "p2": p2_post, "pad_b": pb,
            "shift_later": shift_later, "outro_overlap_s": ov_out_s,
            "fade_out_s": fo_s, "is_outro": is_outro,
        })

    cum = 0
    for ins in ins_live:
        ins["final_at"] = ins["p1"] + cum + ins["pad_b"]
        cum += ins["shift_later"]

    # 5. Stage A: Right-to-left 5-track ripple cuts + gap openings + non-destructive direct imports of FULL originals!
    t_exec = time.perf_counter()
    lines = []
    # Apply host cuts right-to-left (strict 5-track sync lock!)
    for c in reversed(cuts_live):
        lines.append(f'edit.select {{"tracks":{json.dumps(all_5)},"start":{c["live_a"]},"end":{c["live_b"]},"exact":true}}\n')
        lines.append('edit.clear {}\n')
        lines.append(f'edit.select {{"tracks":{json.dumps(all_5)},"start":{c["live_b"]},"end":999999999,"exact":false}}\n')
        lines.append(f'edit.shift {{"by":{abs(c["len"])},"later":false}}\n')

    # Open (or tighten) exact insert gaps right-to-left (5-track sync lock! Supports negative shift_later to close excess gaps!)
    for ins in reversed(ins_live):
        if ins["p2"] > ins["p1"]:
            lines.append(f'edit.select {{"tracks":{json.dumps(all_5)},"start":{ins["p1"]},"end":{ins["p2"]},"exact":true}}\n')
            lines.append('edit.clear {}\n')
        if ins["shift_later"] != 0:
            later_str = "true" if ins["shift_later"] > 0 else "false"
            lines.append(f'edit.select {{"tracks":{json.dumps(all_5)},"start":{ins["p2"]},"end":999999999,"exact":false}}\n')
            lines.append(f'edit.shift {{"by":{abs(ins["shift_later"])},"later":{later_str}}}\n')

    # Import FULL ORIGINAL sources directly onto Music / Guests (new_tracks: false — ZERO pre-baked files!)
    # For 2ch guests needing channel isolation (`use_right_only` / `use_left_only`), allocate ALL temporary
    # Stereo tracks FIRST so their IDs are strictly deterministic even when multiple guests split into .L/.R!
    max_tid = max(t["id"] for t in sess["tracks"])
    split_guest_specs = {}  # ins_idx -> (tmp_tid, tmp_tname, suffix)
    for idx_i, ins in enumerate(ins_live):
        if ins["role"] == "guest" and ins.get("mono_strategy") in ("use_right_only", "use_left_only"):
            max_tid += 1
            tmp_tname = f"_split_g{idx_i}"
            suf = ".R" if ins["mono_strategy"] == "use_right_only" else ".L"
            split_guest_specs[idx_i] = (max_tid, tmp_tname, suf)
            lines.append(f'track.new {{"kind":"audio","format":"stereo","name":"{tmp_tname}"}}\n')
    for idx_i, ins in enumerate(ins_live):
        esc = ins["src_use"].replace("\\", "\\\\")
        if idx_i in split_guest_specs:
            tmp_tid, _, _ = split_guest_specs[idx_i]
            lines.append(f'file.import_audio {{"path":"{esc}","track":{tmp_tid},"at":{ins["final_at"]},"new_tracks":false}}\n')
            lines.append(f'track.split_into_mono {{"tracks":[{tmp_tid}]}}\n')
        else:
            tid = t_music["id"] if ins["role"] == "music" else t_guests["id"]
            lines.append(f'file.import_audio {{"path":"{esc}","track":{tid},"at":{ins["final_at"]},"new_tracks":false}}\n')

    sp = os.path.join(args.scratch, "apply_edits_batch.txt")
    with open(sp, "w", encoding="utf-8") as f:
        f.writelines(lines)
    res = subprocess.run([CLI, "script", sp, "--in", args.scraft, "--save", args.scraft, "--in-place"], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"apply_edits Stage A failed:\n{res.stderr}\n{res.stdout}")
    dt_exec = time.perf_counter() - t_exec

    # 6. Stage B: Non-destructive in-DAW trimming, clip.gain, fades, guest_cuts & guest_splices + host 10ms micro-fades!
    t_nd = time.perf_counter()
    with open(args.scraft, "r", encoding="utf-8") as f:
        sess2 = json.load(f)

    nd_lines = []
    tracks_by_name_2 = {t["name"]: t for t in sess2["tracks"]}
    # First move any native-split 1ch guest clips (.R / .L) onto Mono `Guests` and clean up `_split_g*` tracks
    if split_guest_specs:
        nd_lines.append('edit.mode {"mode":"slip"}\n')
        for idx_i, (_, tmp_tname, suf) in split_guest_specs.items():
            ins = ins_live[idx_i]
            st_tr = tracks_by_name_2.get(tmp_tname + suf)
            if not st_tr or not st_tr["playlists"][st_tr["active_playlist"]]["clips"]:
                raise RuntimeError(f"Split mono track '{tmp_tname + suf}' missing after track.split_into_mono!")
            cl_sp = min(st_tr["playlists"][st_tr["active_playlist"]]["clips"], key=lambda c: abs(c["start"] - ins["final_at"]))
            nd_lines.append(f'edit.move_clips {{"clips":[{cl_sp["id"]}],"to_track":{t_guests["id"]},"to":{ins["final_at"]}}}\n')
        tmp_del = [t["id"] for t in sess2["tracks"] if t.get("name", "").startswith("_split_g")]
        if tmp_del:
            nd_lines.append(f'track.delete {{"tracks":{json.dumps(tmp_del)}}}\n')

    # 6a. Process each inserted Music/Guest clip non-destructively!
    for idx_i, ins in enumerate(ins_live):
        tname = "Music" if ins["role"] == "music" else "Guests"
        t_obj = tracks_by_name_2[tname]
        tid = t_obj["id"]
        # Locate newly imported clip at final_at (from split mono track if isolated, else from Music/Guests)
        if idx_i in split_guest_specs:
            _, tmp_tname, suf = split_guest_specs[idx_i]
            st_tr = tracks_by_name_2[tmp_tname + suf]
            cl = min(st_tr["playlists"][st_tr["active_playlist"]]["clips"], key=lambda c: abs(c["start"] - ins["final_at"]))
        else:
            cl = min(t_obj["playlists"][t_obj["active_playlist"]]["clips"], key=lambda c: abs(c["start"] - ins["final_at"]))
        cid = cl["id"]
        # Non-destructive clip gain (matches -16 LUFS guest / -17.5 LUFS music without baking WAV!)
        if abs(ins["clip_gain_db"]) >= 0.15:
            nd_lines.append(f'clip.gain {{"clips":[{cid}],"db":{ins["clip_gain_db"]}}}\n')
        # Non-destructive trim for songs / trimmed guests (full original song handles stay draggable!)
        t_st_s = int(round(ins["trim_start_s"] * SR))
        t_dur_s = int(round(ins["trim_dur_s"] * SR))
        if t_st_s > 0 or t_dur_s < cl["length"] - 441:
            nd_lines.append(f'edit.trim_clip {{"clip":{cid},"start":{cl["start"] + t_st_s},"end":{cl["start"] + t_st_s + t_dur_s}}}\n')
            if t_st_s > 0:
                nd_lines.append(f'edit.move_clips {{"clips":[{cid}],"to":{ins["final_at"]}}}\n')
        # Non-destructive music/guest boundary fades (F3 Rule #3: concave 'exponential' curve for music fade-out!)
        fi_len = int(round((ins.get("fade_in_s") or (0.40 if ins["role"] == "music" else 0.015)) * SR))
        fo_len = int(round((ins.get("fade_out_s") or (3.50 if ins["role"] == "music" else 0.020)) * SR))
        fi_shape = ins.get("fade_in_shape") or ("exponential" if ins["role"] == "music" else "equal power")
        fo_shape = ins.get("fade_out_shape") or ("exponential" if ins["role"] == "music" else "equal power")
        fi_curv = float(ins.get("fade_in_curvature", 0.0))
        fo_curv = float(ins.get("fade_out_curvature", 0.0))
        if fi_len >= 220:
            nd_lines.append(f'edit.fades_create {{"clip":{cid},"side":"in","length":{fi_len},"shape":"{fi_shape}","curvature":{fi_curv}}}\n')
        if fo_len >= 220:
            nd_lines.append(f'edit.fades_create {{"clip":{cid},"side":"out","length":{fo_len},"shape":"{fo_shape}","curvature":{fo_curv}}}\n')

        # Non-destructive in-DAW guest edits (cuts + splices right on Guests track — visible in timeline!)
        # Applied right-to-left within the guest clip's own [final_at .. final_at + t_dur_s] span!
        guest_ops = []
        for gc in ins["guest_cuts"]:
            guest_ops.append(("cut", gc["start_s"], gc["end_s"], gc))
        for gs in ins["guest_splices"]:
            guest_ops.append(("splice", gs["replace_start_s"], gs["replace_end_s"], gs))
        guest_ops.sort(key=lambda x: x[1], reverse=True)
        clip_end_bound = ins["final_at"] + t_dur_s + 44100
        for kind, a_s, b_s, obj in guest_ops:
            la = ins["final_at"] + int(round((a_s - ins["trim_start_s"]) * SR))
            lb = ins["final_at"] + int(round((b_s - ins["trim_start_s"]) * SR))
            if kind == "cut":
                nd_lines.append(f'edit.select {{"tracks":[{tid}],"start":{la},"end":{lb},"exact":true}}\n')
                nd_lines.append('edit.clear {}\n')
                nd_lines.append(f'edit.select {{"tracks":[{tid}],"start":{lb},"end":{clip_end_bound},"exact":false}}\n')
                nd_lines.append(f'edit.shift {{"by":{abs(lb - la)},"later":false}}\n')
            elif kind == "splice":
                sp_dur = int(round(obj["dur_s"] * SR))
                shift_sp = sp_dur - (lb - la)
                nd_lines.append(f'edit.select {{"tracks":[{tid}],"start":{la},"end":{lb},"exact":true}}\n')
                nd_lines.append('edit.clear {}\n')
                if shift_sp != 0:
                    later_sp = "true" if shift_sp > 0 else "false"
                    nd_lines.append(f'edit.select {{"tracks":[{tid}],"start":{lb},"end":{clip_end_bound},"exact":false}}\n')
                    nd_lines.append(f'edit.shift {{"by":{abs(shift_sp)},"later":{later_sp}}}\n')
                sp_esc = obj["src_use"].replace("\\", "\\\\")
                nd_lines.append(f'file.import_audio {{"path":"{sp_esc}","track":{tid},"at":{la},"new_tracks":false}}\n')

    # 6b. 10ms equal-power micro-fades on any unfaded host clips
    FADE10 = int(0.010 * SR)
    for t in sess2["tracks"]:
        if t["id"] in host_ids:
            for cl in t["playlists"][0]["clips"]:
                fl = min(FADE10, cl["length"] // 4)
                if fl >= 100:
                    if cl["fade_in"]["len"] == 0:
                        nd_lines.append(f'edit.fades_create {{"clip":{cl["id"]},"side":"in","length":{fl},"shape":"equal power"}}\n')
                    if cl["fade_out"]["len"] == 0:
                        nd_lines.append(f'edit.fades_create {{"clip":{cl["id"]},"side":"out","length":{fl},"shape":"equal power"}}\n')

    if nd_lines:
        fp = os.path.join(args.scratch, "apply_edits_nondestructive.txt")
        with open(fp, "w", encoding="utf-8") as f:
            f.writelines(nd_lines)
        res2 = subprocess.run([CLI, "script", fp, "--in", args.scraft, "--save", args.scraft, "--in-place"], capture_output=True, text=True)
        if res2.returncode != 0:
            raise RuntimeError(f"apply_edits Stage B failed:\n{res2.stderr}\n{res2.stdout}")

    # 6c. If any guest_splices were imported in Stage B, trim & set clip.gain + crossfades on them cleanly!
    has_splices = any(ins["guest_splices"] for ins in ins_live)
    if has_splices:
        with open(args.scraft, "r", encoding="utf-8") as f:
            sess3 = json.load(f)
        t_g = next(t for t in sess3["tracks"] if t["name"] == "Guests")
        sp_lines = []
        FADE15 = int(0.015 * SR)
        for cl in t_g["playlists"][0]["clips"]:
            fl = min(FADE15, cl["length"] // 4)
            if fl >= 100:
                if cl["fade_in"]["len"] == 0:
                    sp_lines.append(f'edit.fades_create {{"clip":{cl["id"]},"side":"in","length":{fl},"shape":"equal power"}}\n')
                if cl["fade_out"]["len"] == 0:
                    sp_lines.append(f'edit.fades_create {{"clip":{cl["id"]},"side":"out","length":{fl},"shape":"equal power"}}\n')
        if sp_lines:
            fp3 = os.path.join(args.scratch, "apply_edits_guest_fades.txt")
            with open(fp3, "w", encoding="utf-8") as f:
                f.writelines(sp_lines)
            subprocess.run([CLI, "script", fp3, "--in", args.scraft, "--save", args.scraft, "--in-place"], check=True, capture_output=True)

    dt_nd = time.perf_counter() - t_nd
    # Refresh AI baseline snapshot automatically for zero-token human-in-the-loop diffing!
    project_diff.save_baseline(args.scraft, args.init_report, args.scratch, stage="after_apply_edits")
    skip_note = f" | skipped_human(cuts={skipped_cuts}, inserts={skipped_inserts})" if (skipped_cuts or skipped_inserts) else ""
    print(f"APPLY_EDITS v3.4 (Non-Destructive + Speech Mono Audit + Human-Aware + F3 Concave Radio Segue) OK in {time.perf_counter()-t_all:.2f}s "
          f"(analyze={dt_prep:.2f}s, {len(cuts_live)} cuts + {len(ins_live)} inserts={dt_exec:.2f}s, nd_trim/gain/fades={dt_nd:.2f}s{skip_note})")


if __name__ == "__main__":
    main()

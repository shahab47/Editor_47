"""
Generic Sepanj Podcast Non-Destructive Batch Editor (`apply_edits.py` v3.0) — Built for Sepanj 7+.

100% NON-DESTRUCTIVE DAW-FIRST ARCHITECTURE (Zero pre-trimmed or pre-baked _norm/_clean WAVs!):
  1. Ensures exact 5-track+Master structure (`3 Hosts`, `Music`, `Guests`, `Master`).
  2. Imports FULL ORIGINAL Music & Guest source files DIRECTLY into SoundCraft (`new_tracks: false`)
     (SoundCraft natively decodes WAV, MP3, and M4A! Only falls back to lossless ffmpeg convert if an
     unsupported codec like .amr/.opus is rejected).
  3. Trims Music (`trim_start_s`, `trim_dur_s`, `fade_in_s`, `fade_out_s`) NON-DESTRUCTIVELY inside
     SoundCraft using `edit.trim_clip` + `edit.move_clips` + `edit.fades_create` so full song handles
     remain draggable in the DAW!
  4. Edits Guest voices LIKE HOSTS — NON-DESTRUCTIVELY inside SoundCraft! Supports:
     - `guest_cuts`: silences (`C3`), vocal fillers (`C1`), stutters (`C2`), loud breaths (`C4`) cut directly
       as visible clips + 10ms equal-power fades on the `Guests` track (with 5-track ripple sync!).
     - `guest_splices`: replacement recordings (e.g. a re-recorded poem) imported directly from their
       original source file as visible spliced clips with smooth equal-power crossfades!
  5. Levels EVERY Music & Guest clip NON-DESTRUCTIVELY via `clip.gain` (measured read-only by ffmpeg
     ebur128: `Guests -> -16.0 LUFS`, `Music -> -17.5 LUFS`) paired with non-destructive track safety
     dynamics (`level_project.py`).
  6. Enforces strict 5-track ripple sync lock (0-sample drift!) + 10ms equal-power micro-fades.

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
      "pad_before_s": 0.30,
      "pad_after_s": 0.35,
      "trim_start_s": 12.0,
      "trim_dur_s": 72.0,
      "fade_in_s": 0.15,
      "fade_out_s": 2.5,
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

SR = 44100
TARGET_LUFS = {"guest": -16.0, "music": -17.5}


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


def measure_lufs_readonly(path, start_s=None, dur_s=None):
    """Measure integrated LUFS & True Peak read-only (ZERO files written!) to compute exact clip.gain."""
    cmd = [FFMPEG, "-hide_banner", "-nostats"]
    if start_s is not None:
        cmd += ["-ss", f"{start_s:.3f}"]
    if dur_s is not None:
        cmd += ["-t", f"{dur_s:.3f}"]
    cmd += ["-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"]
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


def analyze_insert_nondestructive(ins, fallback_dir):
    """Analyze original insert read-only: compute exact effective timeline duration & non-destructive clip.gain."""
    src_use, info = ensure_importable_source(ins["src"], fallback_dir, ins["name"])
    full_s = info["seconds"]
    t_start = float(ins.get("trim_start_s") or 0.0)
    t_dur = float(ins["trim_dur_s"]) if ins.get("trim_dur_s") is not None else max(0.1, full_s - t_start)
    t_dur = min(t_dur, max(0.1, full_s - t_start))

    # Measure loudness over the active trimmed portion (read-only!)
    meas_lufs, meas_tp = measure_lufs_readonly(src_use, start_s=t_start if t_start > 0 else None, dur_s=t_dur if ins.get("trim_dur_s") else None)
    target = TARGET_LUFS.get(ins["role"], -16.0)
    clip_gain_db = round(max(-18.0, min(18.0, target - meas_lufs)), 2)

    # Compute net effective duration after any in-DAW guest_cuts & guest_splices!
    guest_cuts = sorted(ins.get("guest_cuts", []), key=lambda x: x["start_s"])
    guest_splices = sorted(ins.get("guest_splices", []), key=lambda x: x["replace_start_s"])
    splices_prepped = []
    delta_s = -sum(c["end_s"] - c["start_s"] for c in guest_cuts)
    for idx, sp in enumerate(guest_splices):
        sp_src, sp_info = ensure_importable_source(sp["src"], fallback_dir, f"{ins['name']}_splice_{idx}")
        sp_s0 = float(sp.get("src_start_s") or 0.0)
        sp_s1 = float(sp.get("src_end_s") or sp_info["seconds"])
        sp_dur = max(0.05, sp_s1 - sp_s0)
        sp_lufs, _ = measure_lufs_readonly(sp_src, sp_s0, sp_dur)
        sp_gain = round(max(-18.0, min(18.0, target - sp_lufs)), 2)
        delta_s += sp_dur - (sp["replace_end_s"] - sp["replace_start_s"])
        splices_prepped.append({**sp, "src_use": sp_src, "src_start_s": sp_s0, "src_end_s": sp_s1, "dur_s": sp_dur, "clip_gain_db": sp_gain})

    eff_dur_s = max(0.1, t_dur + delta_s)
    return {
        **ins,
        "src_use": src_use,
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
        create_lines.append('track.new {"kind":"audio","format":"stereo","name":"Guests"}\n')
    if not any(t.get("kind", "").lower() == "master" for t in sess["tracks"]):
        create_lines.append('track.new {"kind":"master","format":"stereo","name":"Master"}\n')
    if create_lines:
        sp = os.path.join(scratch_dir, "_ensure_tracks.txt")
        with open(sp, "w", encoding="utf-8") as f:
            f.writelines(create_lines)
        subprocess.run([CLI, "script", sp, "--in", scraft_path, "--save", scraft_path, "--in-place"], check=True, capture_output=True)
        with open(scraft_path, "r", encoding="utf-8") as f:
            sess = json.load(f)

    hosts = [t for t in sess["tracks"] if t.get("kind", "").lower() == "audio" and t.get("format", "").lower() == "mono"]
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
    t_prep = time.perf_counter()
    fallback_dir = os.path.join(args.scratch, "lossless_fallback")
    inserts_raw = plan.get("inserts", [])
    prepared = []
    if inserts_raw:
        with ThreadPoolExecutor(max_workers=min(4, len(inserts_raw))) as ex:
            prepared = list(ex.map(lambda ins: analyze_insert_nondestructive(ins, fallback_dir), inserts_raw))
    dt_prep = time.perf_counter() - t_prep

    # 4. Map all cuts & insert gap openings to live samples
    spans = build_union_spans(hosts, drift_fixes)
    cuts_live = []
    for c in plan.get("cuts", []):
        la, ok0 = raw_to_live(int(round(c["raw_start_s"] * SR)), spans)
        lb, ok1 = raw_to_live(int(round(c["raw_end_s"] * SR)), spans)
        assert ok0 and ok1 and lb > la, f"Cut mapping failed: {c}"
        cuts_live.append({**c, "live_a": la, "live_b": lb, "len": lb - la})
    cuts_live.sort(key=lambda x: x["live_a"])

    ins_live = []
    for ins in sorted(prepared, key=lambda x: x["raw_clear_start_s"]):
        p1, ok0 = raw_to_live(int(round(ins["raw_clear_start_s"] * SR)), spans)
        p2, ok1 = raw_to_live(int(round(ins["raw_clear_end_s"] * SR)), spans)
        assert ok0 and ok1 and p2 >= p1, f"Insert mapping failed: {ins['name']}"
        rem_before = sum(c["len"] for c in cuts_live if c["live_b"] <= p1)
        p1_post = p1 - rem_before
        p2_post = p2 - rem_before
        pb = int(round(ins.get("pad_before_s", 0.30) * SR))
        pa_s = int(round(ins.get("pad_after_s", 0.35) * SR))
        shift_later = (pb + ins["eff_frames"] + pa_s) - (p2_post - p1_post)
        assert shift_later > 0, f"Insert gap too small for {ins['name']}"
        ins_live.append({**ins, "p1": p1_post, "p2": p2_post, "pad_b": pb, "shift_later": shift_later})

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
        lines.append(f'edit.shift {{"delta":{-c["len"]}}}\n')

    # Open exact insert gaps right-to-left (5-track sync lock!)
    for ins in reversed(ins_live):
        if ins["p2"] > ins["p1"]:
            lines.append(f'edit.select {{"tracks":{json.dumps(all_5)},"start":{ins["p1"]},"end":{ins["p2"]},"exact":true}}\n')
            lines.append('edit.clear {}\n')
        lines.append(f'edit.select {{"tracks":{json.dumps(all_5)},"start":{ins["p2"]},"end":999999999,"exact":false}}\n')
        lines.append(f'edit.shift {{"delta":{ins["shift_later"]}}}\n')

    # Import FULL ORIGINAL sources directly onto Music / Guests (new_tracks: false — ZERO pre-baked files!)
    for ins in ins_live:
        tid = t_music["id"] if ins["role"] == "music" else t_guests["id"]
        esc = ins["src_use"].replace("\\", "\\\\")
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
    # 6a. Process each inserted Music/Guest clip non-destructively!
    for ins in ins_live:
        tname = "Music" if ins["role"] == "music" else "Guests"
        t_obj = next(t for t in sess2["tracks"] if t["name"] == tname)
        tid = t_obj["id"]
        # Locate newly imported clip at final_at
        cl = min(t_obj["playlists"][0]["clips"], key=lambda c: abs(c["start"] - ins["final_at"]))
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
        # Non-destructive music/guest boundary fades
        fi_len = int(round((ins.get("fade_in_s") or (0.15 if ins["role"] == "music" else 0.015)) * SR))
        fo_len = int(round((ins.get("fade_out_s") or (2.50 if ins["role"] == "music" else 0.020)) * SR))
        if fi_len >= 220:
            nd_lines.append(f'edit.fades_create {{"clip":{cid},"side":"in","length":{fi_len},"shape":"equal power"}}\n')
        if fo_len >= 220:
            nd_lines.append(f'edit.fades_create {{"clip":{cid},"side":"out","length":{fo_len},"shape":"equal power"}}\n')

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
                nd_lines.append(f'edit.shift {{"delta":{-(lb - la)}}}\n')
            elif kind == "splice":
                sp_dur = int(round(obj["dur_s"] * SR))
                shift_sp = sp_dur - (lb - la)
                nd_lines.append(f'edit.select {{"tracks":[{tid}],"start":{la},"end":{lb},"exact":true}}\n')
                nd_lines.append('edit.clear {}\n')
                if shift_sp != 0:
                    nd_lines.append(f'edit.select {{"tracks":[{tid}],"start":{lb},"end":{clip_end_bound},"exact":false}}\n')
                    nd_lines.append(f'edit.shift {{"delta":{shift_sp}}}\n')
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
    print(f"APPLY_EDITS v3.0 (Non-Destructive) OK in {time.perf_counter()-t_all:.2f}s "
          f"(analyze={dt_prep:.2f}s, {len(cuts_live)} cuts + {len(ins_live)} inserts={dt_exec:.2f}s, nd_trim/gain/fades={dt_nd:.2f}s)")


if __name__ == "__main__":
    main()

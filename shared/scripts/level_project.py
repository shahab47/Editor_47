"""
Sepanj Podcast One-Pass Non-Destructive Leveler & Master Safety Limiter v2.1 (Fast & Episode-Agnostic).
Speedups for Sepanj 7+:
  - Auto-reads `init_report.json` & computes Solo Active RMS directly from cached 20ms RMS (<0.5s!).
  - Creates/configures `Master` safety limiter (-1.5 dB ceiling), sets `Music`/`Guests` (+1.5 dB),
    and sets Host Slot-0 broadcast compressor + Slot-1 safety limiter (0.0 dB) in ONE single script!
  - Uses a fast 35-second active dialogue bounce (~4s vs 15s!) for closed-loop auto-calibration to -16.0 LUFS!
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env_config import CLI, FFMPEG
import raw_guard
import project_diff

SR = 44100


def compute_solo_rms_from_cache(hosts, drift_fixes, scratch_dir):
    """Compute true solo-speaking Active RMS (excluding silence & bleed) in <0.4s from features_8k_f20.json (auto-computes if absent)."""
    cache_path = os.path.join(scratch_dir, "features_8k_f20.json")
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            rms_map = json.load(f)["rms"]
    else:
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import scan_fillers as sf
        rms_map, _, _ = sf.get_or_compute_features(hosts, drift_fixes, scratch_dir, frame_ms=20)
    names = [h["name"] for h in hosts]
    L = min(len(rms_map[n]) for n in names)
    solo = {n: [] for n in names}
    for i in range(0, L, 2):  # 40ms sampling
        vals = [rms_map[n][i] for n in names]
        mx = max(vals)
        if mx < 0.01:  # -40 dBFS
            continue
        idx = vals.index(mx)
        others = max(vals[k] for k in range(len(names)) if k != idx)
        if mx >= 2.0 * max(others, 0.001):
            solo[names[idx]].append(mx * mx)
    out = {}
    for n in names:
        arr = solo[n]
        mean_ms = sum(arr) / max(len(arr), 1)
        out[n] = round(10.0 * math.log10(max(mean_ms, 1e-12)), 2)
    return out


def measure_wav_lufs(path):
    cmd = [FFMPEG, "-hide_banner", "-nostats", "-i", path,
           "-af", "ebur128=peak=true,astats=metadata=0:reset=0", "-f", "null", "-"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    err = res.stderr
    lufs = re.findall(r"I:\s*([-\d.]+)\s*LUFS", err)
    tp = re.findall(r"Peak:\s*([-\d.]+)\s*dBFS", err)
    rms = re.findall(r"RMS level dB:\s*([-\d.]+)", err)
    return {
        "lufs": float(lufs[-1]) if lufs else -70.0,
        "true_peak": float(tp[-1]) if tp else -70.0,
        "rms_db": float(rms[-1]) if rms and rms[-1] != "-inf" else -70.0,
    }


def bounce_window(scraft, start_s, end_s, out_wav, scratch_dir):
    esc = out_wav.replace("\\", "\\\\")
    sp = os.path.join(scratch_dir, "_lvl_bounce.txt")
    with open(sp, "w", encoding="utf-8") as f:
        f.write(f'file.bounce_mix {{"path":"{esc}","format":"wav","bit_depth":24,"start":{int(start_s*SR)},"end":{int(end_s*SR)},"normalize":false}}\n')
    subprocess.run([CLI, "script", sp, "--in", scraft], check=True, capture_output=True)
    return measure_wav_lufs(out_wav)


def apply_mixer_state(scraft, host_settings, t_music, t_guests, t_master, scratch_dir, locked_tracks=None):
    locked = set(locked_tracks or [])
    lim_host = {
        "threshold": -2.0, "ratio": 20.0, "knee": 0.0,
        "attack": 0.5, "release": 50.0, "makeup": 0.0,
        "mix": 100.0, "sc_hpf_on": 0.0, "sc_hpf_freq": 100.0,
        "limiter": 1.0, "lookahead": 3.0,
    }
    lim_master = {**lim_host, "attack": 0.2, "release": 60.0, "lookahead": 5.0}
    lines = []
    for h in host_settings:
        if h["name"] in locked:
            continue
        tid = h["id"]
        for sl in (1, 0):
            if h.get(f"has_slot{sl}"):
                lines.append(f'mix.insert_remove {{"track":{tid},"slot":{sl}}}\n')
        comp = {
            "threshold": h["threshold"], "ratio": 3.0, "knee": 8.0,
            "attack": 12.0, "release": 120.0, "makeup": h["makeup"],
            "mix": 100.0, "sc_hpf_on": 1.0, "sc_hpf_freq": 90.0,
            "limiter": 1.0, "lookahead": 3.0,
        }
        lines.append(f'mix.insert {{"track":{tid},"slot":0,"plugin":"compressor","params":{json.dumps(comp)}}}\n')
        lines.append(f'mix.insert {{"track":{tid},"slot":1,"plugin":"compressor","params":{json.dumps(lim_host)}}}\n')
        lines.append(f'mix.volume {{"tracks":[{tid}],"db":0.0}}\n')

    if t_music and t_music["name"] not in locked:
        m_ins = t_music.get("mixer", {}).get("inserts", [None])
        if m_ins and m_ins[0]:
            lines.append(f'mix.insert_remove {{"track":{t_music["id"]},"slot":0}}\n')
        lines.append(f'mix.insert {{"track":{t_music["id"]},"slot":0,"plugin":"compressor","params":{json.dumps(lim_host)}}}\n')
        lines.append(f'mix.volume {{"tracks":[{t_music["id"]}],"db":1.5}}\n')
    if t_guests and t_guests["name"] not in locked:
        g_ins = t_guests.get("mixer", {}).get("inserts", [None, None])
        for sl in (1, 0):
            if len(g_ins) > sl and g_ins[sl]:
                lines.append(f'mix.insert_remove {{"track":{t_guests["id"]},"slot":{sl}}}\n')
        guest_comp = {
            "threshold": -18.0, "ratio": 2.5, "knee": 8.0,
            "attack": 12.0, "release": 120.0, "makeup": 1.5,
            "mix": 100.0, "sc_hpf_on": 1.0, "sc_hpf_freq": 85.0,
            "limiter": 1.0, "lookahead": 3.0,
        }
        lines.append(f'mix.insert {{"track":{t_guests["id"]},"slot":0,"plugin":"compressor","params":{json.dumps(guest_comp)}}}\n')
        lines.append(f'mix.insert {{"track":{t_guests["id"]},"slot":1,"plugin":"compressor","params":{json.dumps(lim_host)}}}\n')
        # Mono `Guests` (speech_mono_audit, apply_edits v3.4) feeds each Master channel at -3 dB vs the
        # legacy Stereo `Guests` track -> +3.0 dB fader keeps the verified -16 LUFS guest calibration.
        g_vol = 1.5 + (3.0 if t_guests.get("format", "").lower() == "mono" else 0.0)
        lines.append(f'mix.volume {{"tracks":[{t_guests["id"]}],"db":{g_vol}}}\n')
    if t_master and t_master["name"] not in locked:
        if t_master["mixer"]["inserts"][0]:
            lines.append(f'mix.insert_remove {{"track":{t_master["id"]},"slot":0}}\n')
        lines.append(f'mix.insert {{"track":{t_master["id"]},"slot":0,"plugin":"compressor","params":{json.dumps(lim_master)}}}\n')
        lines.append(f'mix.volume {{"tracks":[{t_master["id"]}],"db":-1.5}}\n')

    if not lines:
        return False
    sp = os.path.join(scratch_dir, "_lvl_apply.txt")
    with open(sp, "w", encoding="utf-8") as f:
        f.writelines(lines)
    subprocess.run([CLI, "script", sp, "--in", scraft, "--save", scraft, "--in-place"], check=True, capture_output=True)
    return True


def main():
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--scraft", required=True)
    ap.add_argument("--init-report", required=True)
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--target-lufs", type=float, default=-16.0)
    ap.add_argument("--dialogue-start", type=float, default=300.0)
    ap.add_argument("--dialogue-dur", type=float, default=35.0)
    ap.add_argument("--human-state", default=None, help="Optional human_state.json from project_diff.py (auto-detected in scratch if present)")
    ap.add_argument("--no-human-state", action="store_true", help="Ignore scratch/human_state.json")
    ap.add_argument("--force-mixer", action="store_true", help="Override human mixer locks (still preserves Slot 2+ VST3 plugins)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    with open(args.init_report, "r", encoding="utf-8") as f:
        init_rep = json.load(f)
    hosts_meta = init_rep["hosts"]
    solo_rms = compute_solo_rms_from_cache(hosts_meta, init_rep.get("raw_drift_fixes", []), args.scratch)

    with open(args.scraft, "r", encoding="utf-8") as f:
        sess = json.load(f)

    # Ensure Master track exists if applying
    t_master = next((t for t in sess["tracks"] if t.get("kind", "").lower() == "master"), None)
    if not t_master and not args.dry_run:
        sp = os.path.join(args.scratch, "_mk_master.txt")
        with open(sp, "w", encoding="utf-8") as f:
            f.write('track.new {"kind":"master","format":"stereo","name":"Master"}\n')
        subprocess.run([CLI, "script", sp, "--in", args.scraft, "--save", args.scraft, "--in-place"], check=True, capture_output=True)
        with open(args.scraft, "r", encoding="utf-8") as f:
            sess = json.load(f)
        t_master = next(t for t in sess["tracks"] if t.get("kind", "").lower() == "master")

    t_music = next((t for t in sess["tracks"] if t["name"] == "Music"), None)
    t_guests = next((t for t in sess["tracks"] if t["name"] == "Guests"), None)

    host_settings = []
    for h in hosts_meta:
        t_obj = next(t for t in sess["tracks"] if t["name"] == h["name"])
        sr_db = solo_rms[h["name"]]
        # Empirically calibrated from Sepanj 6: thresh = solo+4, makeup = (-18 - solo) + 6.5 gives ~-16.0 LUFS immediately!
        thresh = round(max(-36.0, min(-14.0, sr_db + 4.0)), 1)
        makeup = round(max(0.0, min(24.0, (-18.0 - sr_db) + 6.5)), 2)
        ins = t_obj.get("mixer", {}).get("inserts", [None, None])
        host_settings.append({
            "id": t_obj["id"], "name": h["name"], "solo_rms": sr_db,
            "threshold": thresh, "makeup": makeup,
            "has_slot0": bool(ins[0]), "has_slot1": bool(len(ins) > 1 and ins[1]),
        })

    h_state = None if (args.no_human_state or args.force_mixer) else project_diff.load_human_state(args.scratch, args.human_state)
    locked_tracks = set((h_state.get("human_mixer_locks") or {}).keys()) if h_state else set()

    print(f"LEVEL_PROJECT v2.3 (Human-Mixer-Aware) Solo RMS computed in {time.perf_counter()-t0:.2f}s:")
    for h in host_settings:
        lk = " [HUMAN MIXER LOCKED - SKIP]" if h["name"] in locked_tracks else ""
        print(f"  {h['name']:10s} solo_RMS={h['solo_rms']:6.2f} dB -> thresh={h['threshold']}, makeup={h['makeup']} dB{lk}")
    if locked_tracks:
        print(f"  Respecting human mixer locks on: {sorted(locked_tracks)} (pass --force-mixer to override)")
    if args.dry_run:
        return

    bdir = os.path.join(os.path.dirname(args.scraft), "Backups")
    os.makedirs(bdir, exist_ok=True)
    shutil.copy2(args.scraft, os.path.join(bdir, f"before_level_{datetime.now().strftime('%H%M%S')}.scraft"))

    changed = apply_mixer_state(args.scraft, host_settings, t_music, t_guests, t_master, args.scratch, locked_tracks=locked_tracks)
    bwav = os.path.join(args.scratch, "_lvl_chk.wav")
    m1 = bounce_window(args.scraft, args.dialogue_start, args.dialogue_start + args.dialogue_dur, bwav, args.scratch)
    delta = args.target_lufs - m1["lufs"]
    if changed and abs(delta) > 0.6 and any(h["name"] not in locked_tracks for h in host_settings):
        for h in host_settings:
            h["makeup"] = round(max(0.0, min(24.0, h["makeup"] + delta)), 2)
            h["has_slot0"] = h["has_slot1"] = True
        with open(args.scraft, "r", encoding="utf-8") as f:
            sess = json.load(f)
        t_master = next(t for t in sess["tracks"] if t.get("kind", "").lower() == "master")
        apply_mixer_state(args.scraft, host_settings, t_music, t_guests, t_master, args.scratch, locked_tracks=locked_tracks)
        m1 = bounce_window(args.scraft, args.dialogue_start, args.dialogue_start + args.dialogue_dur, bwav, args.scratch)
    if os.path.exists(bwav):
        raw_guard.safe_remove(bwav, args.scratch)
    if changed:
        project_diff.save_baseline(args.scraft, args.init_report, args.scratch, stage="after_level_project")
    print(f"LEVEL_PROJECT v2.3 DONE in {time.perf_counter()-t0:.2f}s | Rendered Dialogue: LUFS={m1['lufs']:.2f}, TP={m1['true_peak']:.2f} dBTP, RMS={m1['rms_db']:.2f} dB")


if __name__ == "__main__":
    main()

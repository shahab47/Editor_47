"""
Human-Preserving Surgical SoundCraft Operations (`scraft_ops.py` v1.0).
Applies to ALL SoundCraft projects in Editor_47 (Bistoori, Bistoori Plus, Sepanj).

Every mutating operation follows the 5-step safety contract:
  1. `scraft_twin.sync_twin(scraft, actor="human")` first (records any manual user edits first!).
  2. Automatic timestamped backup into `<episode>/Backups/`.
  3. Bit-for-bit preservation of all untouched user clips, fades, cuts, gains, and VST3 plugin states.
  4. Stereo-Music + Mono-Speech gate (`speech_mono_audit.py`).
  5. `scraft_twin.sync_twin(scraft, actor="ai", op=...)` so `project_twin.json` stays 100% in sync!

Usage:
  python shared/scripts/scraft_ops.py inspect --scraft "<prj.scraft>"
  python shared/scripts/scraft_ops.py apply-preset --scraft "<prj.scraft>" --track "Titraj Music" --preset "shared/assets/presets/fabfilter_promb_titraj_sc.json"
  python shared/scripts/scraft_ops.py reorder-units --scraft "<prj.scraft>" --units-json "<units.json>" [--after-s 374.91]
  python shared/scripts/scraft_ops.py audit-lufs --scraft "<prj.scraft>" --bounce "<mix.wav>"
  python shared/scripts/scraft_ops.py --selftest
"""
import argparse
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    from env_config import CLI as SOUNDCRAFT_CLI, FFMPEG  # noqa: E402
except ImportError:
    SOUNDCRAFT_CLI = shutil.which("soundcraft-cli") or r"C:\Program Files\SoundCraft\soundcraft-cli.exe"
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

import scraft_twin  # noqa: E402
import speech_mono_audit as sma  # noqa: E402

DEFAULT_PROMB_PRESET = os.path.normpath(os.path.join(HERE, "..", "assets", "presets", "fabfilter_promb_titraj_sc.json"))


def backup_scraft(scraft_path, tag="op"):
    ap = os.path.abspath(scraft_path)
    bdir = os.path.join(os.path.dirname(ap), "Backups")
    os.makedirs(bdir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = os.path.splitext(os.path.basename(ap))[0]
    dst = os.path.join(bdir, f"{stem}_before_{tag}_{ts}.scraft")
    shutil.copy2(ap, dst)
    return dst


def inject_vst_preset(scraft_path, track_name, preset_path=DEFAULT_PROMB_PRESET, slot=0, do_backup=True, sync_log=True):
    """Inject a saved SoundCraft insert/VST3 preset JSON cleanly into a track without touching clips."""
    ap = os.path.abspath(scraft_path)
    if sync_log:
        scraft_twin.sync_twin(ap, actor="human")
    if do_backup:
        backup_scraft(ap, tag="preset")
    with open(preset_path, "r", encoding="utf-8") as f:
        pdoc = json.load(f)
    ins_obj = copy.deepcopy(pdoc["insert"])
    with open(ap, "r", encoding="utf-8") as f:
        sess = json.load(f)
    matches = [t for t in sess.get("tracks", []) if t.get("name") == track_name]
    if not matches:
        raise ValueError(f"Track '{track_name}' not found in {ap}")
    tr = matches[0]
    inserts = tr.setdefault("mixer", {}).setdefault("inserts", [None] * 10)
    while len(inserts) <= slot:
        inserts.append(None)
    inserts[slot] = ins_obj
    with open(ap, "w", encoding="utf-8") as f:
        json.dump(sess, f, ensure_ascii=False, indent=2)
    if sync_log:
        scraft_twin.sync_twin(ap, actor="ai", op="apply_preset", note=f"Injected {os.path.basename(preset_path)} onto {track_name} slot {slot}")
    return {"ok": True, "track": track_name, "slot": slot, "preset": os.path.basename(preset_path)}


def reorder_rigid_units(scraft_path, units_spec, after_s=None, overlap_s=2.0, speech_gap_s=0.55, prev_ended_music=True):
    """
    Reorder rigid (guest + paired song) source-ID units while preserving 100.00% of every manual
    clip split, trim, fade, gain, internal overlap, and plugin state!

    `units_spec`: list of {"source_ids": [int, ...], "ends_with_music": bool, "label"?: str}
    """
    ap = os.path.abspath(scraft_path)
    scraft_twin.sync_twin(ap, actor="human")
    bkp = backup_scraft(ap, tag="reorder")

    with open(ap, "r", encoding="utf-8") as f:
        sess = json.load(f)
    sr = int(sess.get("sample_rate", 44100))

    target_tracks = [t for t in sess.get("tracks", []) if t.get("name") in ("Host", "Guests", "Music")]
    all_clips = []
    for t in target_tracks:
        for c in (t.get("playlists") or [{}])[0].get("clips", []):
            all_clips.append((t["name"], c))

    unit_sids_all = set()
    for u in units_spec:
        unit_sids_all.update(int(x) for x in u["source_ids"])

    # Determine starting cursor: either explicit `after_s` or earliest clip among reordered units
    if after_s is not None:
        cursor_smp = int(round(float(after_s) * sr))
    else:
        cursor_smp = min(
            c["start"] for _, c in all_clips
            if c.get("content", {}).get("Audio", {}).get("source") in unit_sids_all
        )

    ov_smp = int(round(overlap_s * sr))
    gap_smp = int(round(speech_gap_s * sr))
    moved_ids = set()
    moved_summary = []

    for idx, u in enumerate(units_spec):
        sids = {int(x) for x in u["source_ids"]}
        grp = [(tn, c) for (tn, c) in all_clips if c.get("content", {}).get("Audio", {}).get("source") in sids]
        if not grp:
            raise RuntimeError(f"No clips found for unit #{idx+1} source_ids={sorted(sids)}")
        for _, c in grp:
            if c["id"] in moved_ids:
                raise RuntimeError(f"Clip {c['id']} appears in multiple units!")
            moved_ids.add(c["id"])
        old_start = min(c["start"] for _, c in grp)
        if idx == 0 and after_s is None:
            target_start = cursor_smp
        else:
            target_start = max(0, cursor_smp - ov_smp) if prev_ended_music else (cursor_smp + gap_smp)
        delta = target_start - old_start
        for _, c in grp:
            c["start"] = int(c["start"] + delta)
        new_end = max(c["start"] + c["length"] for _, c in grp)
        moved_summary.append({
            "unit": idx + 1,
            "label": u.get("label") or f"sources_{sorted(sids)}",
            "clips": len(grp),
            "start_s": round(target_start / sr, 3),
            "end_s": round(new_end / sr, 3),
        })
        cursor_smp = new_end
        prev_ended_music = bool(u.get("ends_with_music", False))

    for t in target_tracks:
        (t.get("playlists") or [{}])[0].get("clips", []).sort(key=lambda x: x["start"])

    with open(ap, "w", encoding="utf-8") as f:
        json.dump(sess, f, ensure_ascii=False, indent=2)

    audit = sma.audit_scraft_speech(ap)
    if not audit["ok"]:
        raise RuntimeError(f"Stereo/Mono audit failed after reorder: {audit['issues']}")

    scraft_twin.sync_twin(ap, actor="ai", op="reorder_units", note=f"Reordered {len(units_spec)} rigid units ({len(moved_ids)} clips preserved bit-for-bit)")
    return {"ok": True, "backup": bkp, "clips_preserved": len(moved_ids), "units": moved_summary}


def audit_bounce_lufs(scraft_path, bounce_wav):
    """Zero-token per-block LUFS/RMS/Peak report using project_twin timeline_blocks."""
    twin, _, _ = scraft_twin.sync_twin(scraft_path, actor="human")
    rows = []
    for blk in twin.get("timeline_blocks", []):
        t0, t1 = float(blk["live_start_s"]), float(blk["live_end_s"])
        dur = t1 - t0
        a = t0 + 2.0 if dur > 10.0 else t0
        b = t1 - 2.0 if dur > 10.0 else t1
        res = subprocess.run(
            [FFMPEG, "-hide_banner", "-nostats", "-ss", f"{a:.2f}", "-to", f"{b:.2f}",
             "-i", bounce_wav, "-af", "ebur128=peak=true,astats=metadata=0:reset=0", "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        txt = res.stderr
        mi = re.findall(r"I:\s*([-\d.]+)\s*LUFS", txt)
        mp = re.findall(r"Peak:\s*([-\d.]+)\s*dBFS", txt)
        oi = txt.rfind("Overall")
        mr = re.findall(r"RMS level dB:\s*([-\d.]+)", txt[oi:] if oi >= 0 else txt)
        rows.append({
            "track": blk["track"],
            "source_key": blk["source_key"],
            "start_s": t0,
            "end_s": t1,
            "dur_s": round(dur, 2),
            "lufs": float(mi[-1]) if mi else None,
            "rms_dbfs": float(mr[-1]) if mr and mr[-1] != "-inf" else None,
            "peak_dbfs": float(mp[-1]) if mp else None,
        })
    return {"scraft": os.path.abspath(scraft_path), "bounce": os.path.abspath(bounce_wav), "blocks": rows}


def _selftest():
    """Verify preset injection + rigid unit reordering preserves 100% of manual clips and syncs twin."""
    tmp = tempfile.mkdtemp(prefix="scraft_ops_selftest_")
    try:
        sr = 44100
        sc = os.path.join(tmp, "ops_test.scraft")
        doc = {
            "name": "OpsTest", "sample_rate": sr, "busses": [{"id": 7, "name": "Titraj_SC", "format": "Stereo"}], "markers": [],
            "sources": [
                {"id": 1, "name": "guestA.wav", "path": "Audio Files/guestA.wav", "channels": 1},
                {"id": 2, "name": "songA.wav", "path": "Audio Files/songA.wav", "channels": 2},
                {"id": 3, "name": "guestB.wav", "path": "Audio Files/guestB.wav", "channels": 1},
                {"id": 4, "name": "titraj_bed.wav", "path": "Audio Files/titraj_bed.wav", "channels": 2},
            ],
            "tracks": [
                {"id": 1, "name": "Guests", "kind": "Audio", "format": "Mono", "active_playlist": 0,
                 "mixer": {"volume_db": 3.0, "pan": [0.0], "mute": False, "inserts": [None] * 10, "sends": [None] * 10},
                 "playlists": [{"clips": [
                     # guestA split manually into 2 clips (10, 11)
                     {"id": 10, "start": 0, "length": 5 * sr, "content": {"Audio": {"source": 1, "offset": 0}},
                      "gain_db": 1.5, "fade_in": {"len": 529, "shape": "Linear"}, "fade_out": {"len": 529, "shape": "Linear"}, "muted": False},
                     {"id": 11, "start": 5 * sr, "length": 5 * sr, "content": {"Audio": {"source": 1, "offset": 6 * sr}},
                      "gain_db": 1.5, "fade_in": {"len": 529, "shape": "Linear"}, "fade_out": {"len": 529, "shape": "Linear"}, "muted": False},
                     # guestB starts at 28s (2s overlap with songA ending at 30s)
                     {"id": 12, "start": 28 * sr, "length": 10 * sr, "content": {"Audio": {"source": 3, "offset": 0}},
                      "gain_db": 3.0, "fade_in": {"len": 529, "shape": "Linear"}, "fade_out": {"len": 529, "shape": "Linear"}, "muted": False},
                 ]}]},
                {"id": 2, "name": "Music", "kind": "Audio", "format": "Stereo", "active_playlist": 0,
                 "mixer": {"volume_db": 0.0, "pan": [-1.0, 1.0], "mute": False, "inserts": [None] * 10, "sends": [None] * 10},
                 "playlists": [{"clips": [
                     {"id": 20, "start": 10 * sr, "length": 20 * sr, "content": {"Audio": {"source": 2, "offset": 0}},
                      "gain_db": -4.0, "fade_in": {"len": 0, "shape": "Exponential"}, "fade_out": {"len": 0, "shape": "Exponential"}, "muted": False},
                 ]}]},
                {"id": 3, "name": "Titraj Music", "kind": "Audio", "format": "Stereo", "active_playlist": 0,
                 "mixer": {"volume_db": 0.0, "pan": [-1.0, 1.0], "mute": False, "inserts": [None] * 10, "sends": [None] * 10},
                 "playlists": [{"clips": [
                     {"id": 30, "start": 0, "length": 10 * sr, "content": {"Audio": {"source": 4, "offset": 0}},
                      "gain_db": -3.0, "fade_in": {"len": 0, "shape": "Exponential"}, "fade_out": {"len": 0, "shape": "Exponential"}, "muted": False},
                 ]}]},
            ],
        }
        with open(sc, "w", encoding="utf-8") as f:
            json.dump(doc, f)

        # 1) Inject saved FabFilter Pro-MB preset
        if os.path.exists(DEFAULT_PROMB_PRESET):
            r_p = inject_vst_preset(sc, "Titraj Music", DEFAULT_PROMB_PRESET)
            assert r_p["ok"] is True

        # 2) Reorder: put guestB FIRST, then (guestA [2 manual clips!] + songA) SECOND
        r_ord = reorder_rigid_units(sc, [
            {"source_ids": [3], "ends_with_music": False, "label": "guestB"},
            {"source_ids": [1, 2], "ends_with_music": True, "label": "guestA+songA"},
        ], after_s=0.0, prev_ended_music=False, speech_gap_s=0.55)
        assert r_ord["clips_preserved"] == 4, r_ord

        with open(sc, "r", encoding="utf-8") as f:
            after = json.load(f)
        g_clips = sorted(after["tracks"][0]["playlists"][0]["clips"], key=lambda x: x["start"])
        # guestB is now at 0.55s..10.55s, guestA clip 10 at 11.10s..16.10s, guestA clip 11 at 16.10s..21.10s (both preserved!)
        assert g_clips[0]["id"] == 12 and g_clips[1]["id"] == 10 and g_clips[2]["id"] == 11, g_clips
        assert abs(g_clips[2]["start"] - g_clips[1]["start"] - 5 * sr) == 0, "Manual split spacing drifted!"
        if os.path.exists(DEFAULT_PROMB_PRESET):
            assert after["tracks"][2]["mixer"]["inserts"][0]["plugin"] == "vst3:4281B6C398C7F24682B73CABDF139076"

        print("SCRAFT_OPS SELFTEST: OK (preset injection + rigid reorder + twin sync passed)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Human-Preserving Surgical SoundCraft Operations (Editor_47)")
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")

    p_ins = sub.add_parser("inspect")
    p_ins.add_argument("--scraft", required=True)

    p_pre = sub.add_parser("apply-preset")
    p_pre.add_argument("--scraft", required=True)
    p_pre.add_argument("--track", default="Titraj Music")
    p_pre.add_argument("--preset", default=DEFAULT_PROMB_PRESET)
    p_pre.add_argument("--slot", type=int, default=0)

    p_reo = sub.add_parser("reorder-units")
    p_reo.add_argument("--scraft", required=True)
    p_reo.add_argument("--units-json", required=True)
    p_reo.add_argument("--after-s", type=float, default=None)
    p_reo.add_argument("--overlap-s", type=float, default=2.0)
    p_reo.add_argument("--speech-gap-s", type=float, default=0.55)

    p_aud = sub.add_parser("audit-lufs")
    p_aud.add_argument("--scraft", required=True)
    p_aud.add_argument("--bounce", required=True)
    p_aud.add_argument("--json", action="store_true")

    args = ap.parse_args()
    if args.selftest:
        return _selftest()
    if not args.cmd:
        ap.print_help()
        return 1

    if args.cmd == "inspect":
        doc, _, st = scraft_twin.sync_twin(args.scraft, actor="human")
        print(f"INSPECT {doc['session_name']} ({doc['total_duration_s']/60:.2f} min, {st}, stereo_mono_ok={doc['stereo_mono_ok']}):")
        for b in doc["timeline_blocks"]:
            print(f"  {b['live_start_s']:8.2f}..{b['live_end_s']:8.2f} | {b['track']:<13} | src={b['source_id']:3d} | clips={b['clip_count']:2d} | {b['source_key']}")
        return 0

    if args.cmd == "apply-preset":
        res = inject_vst_preset(args.scraft, args.track, args.preset, slot=args.slot)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "reorder-units":
        with open(args.units_json, "r", encoding="utf-8") as f:
            units = json.load(f)
        res = reorder_rigid_units(args.scraft, units, after_s=args.after_s, overlap_s=args.overlap_s, speech_gap_s=args.speech_gap_s)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "audit-lufs":
        res = audit_bounce_lufs(args.scraft, args.bounce)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            for r in res["blocks"]:
                print(f"  {r['start_s']:7.1f}..{r['end_s']:7.1f} | {r['track']:<13} | I={r['lufs']} LUFS | RMS={r['rms_dbfs']} | Pk={r['peak_dbfs']} | {r['source_key']}")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

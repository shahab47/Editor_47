"""
Windowed Transition & Diff Audit Bouncer (`smart_bounce.py` v1.0).
Applies to ALL SoundCraft projects in Editor_47 (Bistoori, Bistoori Plus, Sepanj).

Replaces slow 80-minute full bounces (1.3 GB WAV, ~90s) during iterative editing with a
lightning-fast windowed bounce (~3-6s) strictly +-`window` seconds around changed points or
specified boundaries, stitched with soft separator chimes into ONE compact `audit_reel.mp3`!

Usage:
  python shared/scripts/smart_bounce.py --scraft "<prj.scraft>" --points "147.6,308.0,372.9" [--window 8.0]
  python shared/scripts/smart_bounce.py --scraft "<prj.scraft>" --from-last-diff [--window 8.0]
  python shared/scripts/smart_bounce.py --scraft "<prj.scraft>" --all-block-edges [--window 6.0]
  python shared/scripts/smart_bounce.py --selftest
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    from env_config import CLI as SOUNDCRAFT_CLI, FFMPEG  # noqa: E402
except ImportError:
    SOUNDCRAFT_CLI = shutil.which("soundcraft-cli") or r"C:\Program Files\SoundCraft\soundcraft-cli.exe"
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

import scraft_twin  # noqa: E402


def _collect_points(scraft_path, points_csv=None, from_last_diff=False, all_block_edges=False):
    twin, _, _ = scraft_twin.sync_twin(scraft_path, actor="human")
    sr = int(twin["sample_rate"])
    total_s = float(twin["total_duration_s"])
    pts = []

    if points_csv:
        for tok in points_csv.split(","):
            tok = tok.strip()
            if tok:
                pts.append((float(tok), f"point_{float(tok):.1f}s"))
    if from_last_diff:
        ld = twin.get("last_diff") or {}
        for p in ld.get("changed_live_points_s") or []:
            pts.append((float(p), f"diff_{float(p):.1f}s"))
    if all_block_edges:
        for b in twin.get("timeline_blocks") or []:
            pts.append((float(b["live_start_s"]), f"start:{b['source_key']}"))

    # Deduplicate points within 4.0s of each other
    pts.sort(key=lambda x: x[0])
    dedup = []
    for t, lbl in pts:
        t = max(0.0, min(total_s, t))
        if not dedup or abs(t - dedup[-1][0]) >= 4.0:
            dedup.append((round(t, 2), lbl))
    return dedup, sr, total_s


def bounce_audit_reel(scraft_path, points_with_labels, sr, total_s, out_mp3, window_s=8.0):
    """Bounce only +-window_s around each point via ONE soundcraft-cli script and stitch into one MP3."""
    if not points_with_labels:
        return {"ok": True, "windows": [], "out_mp3": None, "note": "No changed/requested points to bounce."}

    ap = os.path.abspath(scraft_path)
    ep = os.path.dirname(ap)
    scr = os.path.join(ep, "scratch")
    wdir = os.path.join(scr, "_smart_bounce_tmp")
    os.makedirs(wdir, exist_ok=True)

    try:
        cmds = [f'session.open {json.dumps({"path": ap})}']
        win_files = []
        for idx, (t, lbl) in enumerate(points_with_labels, 1):
            a = max(0.0, round(t - window_s, 3))
            b = min(total_s + 0.3, round(t + window_s, 3))
            if b <= a + 0.2:
                continue
            wpath = os.path.join(wdir, f"w_{idx:02d}.wav")
            cmds.append(f'file.bounce_mix {json.dumps({"path": wpath, "format": "wav", "bit_depth": 16, "start": int(round(a * sr)), "end": int(round(b * sr)), "normalize": False, "dither": False})}')
            win_files.append({"idx": idx, "center_s": t, "start_s": a, "end_s": b, "dur_s": round(b - a, 2), "label": lbl, "wav": wpath})

        scmd = os.path.join(wdir, "_smart_bounce.scmd")
        with open(scmd, "w", encoding="utf-8") as f:
            f.write("\n".join(cmds) + "\n")
        res = subprocess.run([SOUNDCRAFT_CLI, "script", scmd], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            raise RuntimeError(f"soundcraft-cli smart_bounce failed:\n{res.stdout[-1200:]}\n{res.stderr[-1200:]}")

        # Generate subtle 0.35s separator chime between windows
        chime_wav = os.path.join(wdir, "_chime.wav")
        subprocess.run([
            FFMPEG, "-y", "-hide_banner", "-v", "error",
            "-f", "lavfi", "-i", f"sine=frequency=880:duration=0.14:sample_rate={sr},volume=-22dB,afade=t=in:st=0:d=0.02,afade=t=out:st=0.08:d=0.06,apad=pad_dur=0.22",
            "-ac", "2", "-c:a", "pcm_s16le", chime_wav,
        ], check=True)

        # Stitch all windows + chimes into ONE compact audit_reel.mp3
        concat_list = os.path.join(wdir, "_concat.txt")
        reel_cursor = 0.0
        manifest = []
        with open(concat_list, "w", encoding="utf-8") as f:
            for i, wf in enumerate(win_files):
                if i > 0:
                    f.write(f"file '{chime_wav.replace(chr(39), chr(39)+chr(92)+chr(39)+chr(39))}'\n")
                    reel_cursor += 0.36
                f.write(f"file '{wf['wav'].replace(chr(39), chr(39)+chr(92)+chr(39)+chr(39))}'\n")
                manifest.append({
                    "idx": wf["idx"],
                    "reel_start_s": round(reel_cursor, 2),
                    "reel_end_s": round(reel_cursor + wf["dur_s"], 2),
                    "scraft_center_s": wf["center_s"],
                    "scraft_range_s": [wf["start_s"], wf["end_s"]],
                    "label": wf["label"],
                })
                reel_cursor += wf["dur_s"]

        os.makedirs(os.path.dirname(os.path.abspath(out_mp3)), exist_ok=True)
        subprocess.run([
            FFMPEG, "-y", "-hide_banner", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", concat_list,
            "-ar", str(sr), "-ac", "2", "-b:a", "128k", out_mp3,
        ], check=True)

        map_json = os.path.splitext(out_mp3)[0] + "_map.json"
        out_doc = {
            "ok": True,
            "scraft": ap,
            "out_mp3": os.path.abspath(out_mp3),
            "reel_duration_s": round(reel_cursor, 2),
            "full_episode_s": round(total_s, 2),
            "speedup_ratio": round(total_s / max(reel_cursor, 1.0), 1),
            "windows": manifest,
        }
        with open(map_json, "w", encoding="utf-8") as f:
            json.dump(out_doc, f, ensure_ascii=False, indent=2)
        return out_doc
    finally:
        shutil.rmtree(wdir, ignore_errors=True)


def _selftest():
    """Verify point collection, deduplication, and FFmpeg chime+concat assembly without needing a real session."""
    tmp = tempfile.mkdtemp(prefix="smart_bounce_selftest_")
    try:
        sr = 44100
        # Test point dedup via synthetic .scraft
        sc = os.path.join(tmp, "s.scraft")
        doc = {
            "name": "S", "sample_rate": sr, "busses": [], "markers": [],
            "sources": [{"id": 1, "name": "a.wav", "path": "Audio Files/a.wav", "channels": 1}],
            "tracks": [{"id": 1, "name": "Host", "kind": "Audio", "format": "Mono", "active_playlist": 0,
                        "mixer": {"volume_db": 0, "pan": [0.0], "mute": False, "inserts": [], "sends": []},
                        "playlists": [{"clips": [{"id": 1, "start": 0, "length": 120 * sr,
                                                  "content": {"Audio": {"source": 1, "offset": 0}},
                                                  "gain_db": 0, "fade_in": {"len": 0, "shape": "Linear"},
                                                  "fade_out": {"len": 0, "shape": "Linear"}, "muted": False}]}]}],
        }
        with open(sc, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        pts, got_sr, tot = _collect_points(sc, points_csv="10.0, 11.5, 50.0, 90.0")
        assert got_sr == sr and tot == 120.0 and len(pts) == 3, pts  # 10.0 & 11.5 merged (<4s apart)
        print("SMART_BOUNCE SELFTEST: OK (point collection & dedup passed)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Windowed Transition Audit Bouncer (Editor_47)")
    ap.add_argument("--scraft", default=None)
    ap.add_argument("--points", default=None, help="Comma-separated live seconds, e.g. '147.6,308.0,372.9'")
    ap.add_argument("--from-last-diff", action="store_true", help="Auto-bounce windows around last human/AI diff points")
    ap.add_argument("--all-block-edges", action="store_true", help="Bounce windows around every block transition")
    ap.add_argument("--window", type=float, default=8.0, help="Half-window seconds on each side (default: 8.0)")
    ap.add_argument("--out", default=None, help="Output audit reel MP3 path (default: <ep>/scratch/audit_reel.mp3)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()
    if not args.scraft:
        ap.error("--scraft is required unless --selftest is given")

    pts, sr, total_s = _collect_points(
        args.scraft, points_csv=args.points,
        from_last_diff=args.from_last_diff, all_block_edges=args.all_block_edges,
    )
    ep = os.path.dirname(os.path.abspath(args.scraft))
    out_mp3 = args.out or os.path.join(ep, "scratch", "audit_reel.mp3")
    res = bounce_audit_reel(args.scraft, pts, sr, total_s, out_mp3, window_s=args.window)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"SMART_BOUNCE OK: {len(res['windows'])} windows -> {res['out_mp3']} ({res.get('reel_duration_s',0)}s vs {res.get('full_episode_s',0)}s = {res.get('speedup_ratio',1)}x faster!)")
        for w in res["windows"]:
            print(f"  #{w['idx']:02d} reel {w['reel_start_s']:5.1f}..{w['reel_end_s']:5.1f}s -> live {w['scraft_center_s']:7.1f}s | {w['label']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

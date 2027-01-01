"""
Shared Speech Mono & L/R Balance Auditor (`speech_mono_audit.py` v1.0).
Applies to BOTH Bistoori Plus (`bistoori plus/`) and Sepanj (`sepanj/podcast/`).

Why this exists:
  Voice / guest recordings from phones, cameras, or external recorders are sometimes 2-channel
  stereo with severe Left/Right imbalance or low/negative phase correlation (e.g., mic near mouth
  on Right channel and street/room noise on Left channel). Placing them on a Stereo track leaves
  the speaker panned to one ear in the final mix, while naively dropping them on a SoundCraft
  Mono track silently discards the Right channel (SoundCraft Mono tracks read channel 0 only!),
  and naively summing (L+R)/2 injects dead-channel hiss or comb-filtering when phase_corr < 0.45.

Principled Broadcast Strategy:
  - 1-channel audio                             -> `mono_native`    (OK; place on Mono track)
  - 2ch, |L-R| > 3.0 dB OR phase_corr < 0.45    -> `use_right_only` / `use_left_only`
                                                   (MUST isolate active channel via SoundCraft
                                                    `track.split_into_mono` onto a Mono track;
                                                    NEVER naive-sum L+R!)
  - 2ch, |L-R| <= 3.0 dB AND phase_corr >= 0.95 -> `use_left_only`  (true dual-mono; isolate L)
  - 2ch, |L-R| <= 3.0 dB AND 0.45 <= corr <0.95 -> `mono_sum`       (balanced stereo speech;
                                                    center pan [0,0] or 0.5*L+0.5*R mono mix)

Usage:
  python shared/scripts/speech_mono_audit.py --files <voice1> <voice2> ...
  python shared/scripts/speech_mono_audit.py --scraft <project.scraft>
  python shared/scripts/speech_mono_audit.py --mix <bounce.wav> --assembly-report <assembly_report.json>
  python shared/scripts/speech_mono_audit.py --selftest
"""
import argparse
import array
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from env_config import FFMPEG  # noqa: E402
except ImportError:
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

IMBALANCE_WARN_DB = 3.0
IMBALANCE_CRIT_DB = 6.0
PHASE_MIN_FOR_SUM = 0.45
PHASE_DUAL_MONO = 0.95
MIX_LR_TOL_DB = 0.5
MIX_MIN_CORR = 0.98
NON_SPEECH_TRACKS = {"music", "titraj music", "outro music", "sfx", "ambience", "music_bed", "outro_music"}


def _is_music_track(name):
    lo = (name or "").strip().lower()
    return lo in NON_SPEECH_TRACKS or "music" in lo or "sfx" in lo or "ambience" in lo


def _ffprobe_bin():
    d, n = os.path.split(FFMPEG)
    cand = os.path.join(d, n.replace("ffmpeg", "ffprobe").replace("FFMPEG", "ffprobe"))
    return cand if os.path.exists(cand) else (shutil.which("ffprobe") or "ffprobe")


def probe_channels(path):
    out = subprocess.check_output(
        [_ffprobe_bin(), "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=channels", "-of", "csv=p=0", path],
        stderr=subprocess.DEVNULL, text=True,
    ).strip()
    first = out.splitlines()[0].strip() if out else "1"
    return int(first)


def analyze_speech_file(path, start_s=None, dur_s=None, sample_rate=16000):
    """Audit a single speech audio file (or slice) for channels, L/R balance, and phase correlation."""
    ap = os.path.abspath(path)
    ch = probe_channels(ap)
    if ch <= 1:
        return {
            "path": ap,
            "file": os.path.basename(ap),
            "channels": ch,
            "l_rms_db": None,
            "r_rms_db": None,
            "diff_lr_db": 0.0,
            "phase_corr": 1.0,
            "status": "OK_MONO",
            "strategy": "mono_native",
            "needs_action": False,
            "ok": True,
        }

    cmd = [FFMPEG, "-hide_banner", "-v", "error"]
    if start_s is not None:
        cmd += ["-ss", f"{max(0.0, float(start_s)):.3f}"]
    if dur_s is not None:
        cmd += ["-t", f"{max(0.2, float(dur_s)):.3f}"]
    cmd += ["-i", ap, "-ar", str(sample_rate), "-ac", "2", "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    a = array.array("h")
    a.frombytes(raw)
    L = a[0::2]
    R = a[1::2]
    n = min(len(L), len(R))
    if n == 0:
        return {
            "path": ap, "file": os.path.basename(ap), "channels": ch,
            "diff_lr_db": 0.0, "phase_corr": 0.0,
            "status": "WARN_EMPTY", "strategy": "mono_native", "needs_action": False, "ok": True,
        }

    sum_l2 = sum(x * x for x in L[:n])
    sum_r2 = sum(x * x for x in R[:n])
    sum_lr = sum(L[i] * R[i] for i in range(n))
    rms_l = math.sqrt(sum_l2 / n) / 32768.0
    rms_r = math.sqrt(sum_r2 / n) / 32768.0
    db_l = 20.0 * math.log10(max(rms_l, 1e-9))
    db_r = 20.0 * math.log10(max(rms_r, 1e-9))
    diff_lr = db_l - db_r
    corr = sum_lr / max(math.sqrt(sum_l2 * sum_r2), 1e-9)

    abs_diff = abs(diff_lr)
    pick_single = "use_right_only" if db_r > db_l else "use_left_only"

    if abs_diff > IMBALANCE_CRIT_DB:
        status = "CRITICAL_ONE_SIDED"
        strategy = pick_single
        note = f"One channel is {abs_diff:.1f} dB louder (corr={corr:+.2f}); isolate active channel only (never L+R sum)."
    elif corr < PHASE_MIN_FOR_SUM:
        status = "CRITICAL_PHASE_ISSUE"
        strategy = pick_single
        note = f"Low/inverted phase correlation ({corr:+.2f}); isolate stronger single channel to prevent comb-filtering."
    elif abs_diff > IMBALANCE_WARN_DB:
        status = "WARN_LR_IMBALANCE"
        strategy = pick_single
        note = f"L/R imbalance {diff_lr:+.2f} dB exceeds {IMBALANCE_WARN_DB} dB; isolate stronger channel onto Mono track."
    elif corr >= PHASE_DUAL_MONO:
        status = "WARN_STEREO_DUAL_MONO"
        strategy = "use_left_only"
        note = f"Balanced dual-mono stereo (diff={diff_lr:+.2f} dB, corr={corr:+.3f}); convert/split to single-channel Mono."
    else:
        status = "WARN_STEREO_CORRELATED"
        strategy = "mono_sum"
        note = f"Correlated stereo speech (diff={diff_lr:+.2f} dB, corr={corr:+.2f}); sum 0.5*L+0.5*R to centered Mono."

    return {
        "path": ap,
        "file": os.path.basename(ap),
        "channels": ch,
        "l_rms_db": round(db_l, 2),
        "r_rms_db": round(db_r, 2),
        "diff_lr_db": round(diff_lr, 2),
        "phase_corr": round(corr, 4),
        "status": status,
        "strategy": strategy,
        "needs_action": True,
        "note": note,
        "ok": False if status.startswith("CRITICAL_") else True,
    }


def _resolve_source_path(scraft_dir, src_entry):
    raw_p = src_entry.get("path") or src_entry.get("file") or ""
    if not raw_p:
        return None
    if os.path.isabs(raw_p) and os.path.exists(raw_p):
        return raw_p
    cand = os.path.normpath(os.path.join(scraft_dir, raw_p))
    if os.path.exists(cand):
        return cand
    cand2 = os.path.join(scraft_dir, "Audio Files", os.path.basename(raw_p))
    if os.path.exists(cand2):
        return cand2
    return None


def audit_scraft_speech(scraft_path, speech_tracks=None):
    """Audit all speech tracks (must be Mono) AND music tracks (must be true 2ch Stereo) inside a `.scraft` project."""
    ap = os.path.abspath(scraft_path)
    scraft_dir = os.path.dirname(ap)
    with open(ap, "r", encoding="utf-8") as f:
        sess = json.load(f)

    sources = {s["id"]: s for s in sess.get("sources", [])}
    src_audit_cache = {}
    issues = []
    warnings = []
    checked = []
    music_checked = []

    for tr in sess.get("tracks", []):
        if tr.get("kind") != "Audio":
            continue
        tname = tr.get("name", "")
        fmt = tr.get("format", "Stereo")
        pan = (tr.get("mixer") or {}).get("pan", [])
        clips = tr["playlists"][tr.get("active_playlist", 0)]["clips"]
        used_src_ids = sorted({
            c["content"]["Audio"]["source"]
            for c in clips
            if "Audio" in (c.get("content") or {})
        })

        # Stereo Music Imaging Gate (Editor_47 universal rule: all music tracks MUST stay true 2ch Stereo!)
        if speech_tracks is None and _is_music_track(tname):
            mono_music_srcs = [
                (sid, (sources.get(sid) or {}).get("name") or os.path.basename((sources.get(sid) or {}).get("path", "")))
                for sid in used_src_ids
                if int((sources.get(sid) or {}).get("channels", 2)) < 2
            ]
            m_info = {
                "track": tname,
                "format": fmt,
                "pan": pan,
                "clips": len(clips),
                "mono_sources": [nm for _, nm in mono_music_srcs],
            }
            if fmt != "Stereo":
                issues.append(
                    f"Music track '{tname}' is {fmt} instead of Stereo — violates Editor_47 Stereo Music Imaging rule!"
                )
            elif len(pan) == 2 and (pan[0] > -0.95 or pan[1] < 0.95):
                issues.append(
                    f"Music track '{tname}' has narrowed pan={pan} instead of full Stereo [-1.0, 1.0]!"
                )
            for sid, nm in mono_music_srcs:
                issues.append(
                    f"Music track '{tname}' has 1ch mono clip source '{nm}' (id={sid}) — use original 2ch Stereo source to preserve stereo imaging!"
                )
            music_checked.append(m_info)
            continue

        if speech_tracks is not None and tname not in speech_tracks:
            continue

        t_info = {
            "track": tname,
            "format": fmt,
            "pan": pan,
            "clips": len(clips),
            "stereo_sources": [],
        }

        if fmt != "Mono" and clips:
            centered_stereo = (len(pan) == 2 and abs(pan[0]) < 1e-3 and abs(pan[1]) < 1e-3)
            if not centered_stereo:
                # Only warn if there are stereo clips, or flag non-mono speech track
                has_2ch = any((sources.get(sid) or {}).get("channels", 1) >= 2 for sid in used_src_ids)
                if has_2ch:
                    issues.append(
                        f"Speech track '{tname}' is {fmt} (pan={pan}) with 2ch clip(s) — L/R imbalance leaks into final mix!"
                    )
                else:
                    warnings.append(
                        f"Speech track '{tname}' is {fmt} (pan={pan}); prefer Mono track format for all speech tracks."
                    )

        for sid in used_src_ids:
            s = sources.get(sid) or {}
            sch = int(s.get("channels", 1))
            if sch >= 2:
                spath = _resolve_source_path(scraft_dir, s)
                if spath and spath not in src_audit_cache:
                    src_audit_cache[spath] = analyze_speech_file(spath)
                sa = src_audit_cache.get(spath)
                t_info["stereo_sources"].append({
                    "source_id": sid,
                    "name": s.get("name") or os.path.basename(spath or ""),
                    "channels": sch,
                    "audit": sa,
                })
                if sa:
                    if fmt == "Mono" and sa["strategy"] in ("use_right_only", "mono_sum"):
                        issues.append(
                            f"Track '{tname}' (Mono) has unsplit 2ch source '{t_info['stereo_sources'][-1]['name']}' "
                            f"needing {sa['strategy']} (diff={sa['diff_lr_db']:+.2f} dB, corr={sa['phase_corr']:+.2f}) — "
                            f"SoundCraft Mono tracks discard Right channel! Use track.split_into_mono."
                        )
                    elif fmt != "Mono" and sa["status"] in ("CRITICAL_ONE_SIDED", "CRITICAL_PHASE_ISSUE", "WARN_LR_IMBALANCE"):
                        issues.append(
                            f"Track '{tname}' ({fmt}) has imbalanced/out-of-phase 2ch source "
                            f"'{t_info['stereo_sources'][-1]['name']}' (diff={sa['diff_lr_db']:+.2f} dB, "
                            f"corr={sa['phase_corr']:+.2f}) -> recommended: {sa['strategy']}."
                        )

        checked.append(t_info)

    return {
        "scraft": ap,
        "ok": len(issues) == 0,
        "tracks_checked": checked,
        "music_tracks_checked": music_checked,
        "issues": issues,
        "warnings": warnings,
    }


def audit_mix_speech_balance(mix_path, slots, tol_db=MIX_LR_TOL_DB, min_corr=MIX_MIN_CORR):
    """Verify every speech slot in a bounced mix is dead-center mono (|L-R| <= tol_db, corr >= min_corr)."""
    results = []
    failures = []
    for s in slots:
        slot = s["slot"]
        start_s = float(s["start_s"])
        dur_s = float(s.get("dur_s", float(s.get("end_s", start_s)) - start_s))
        # Stay inside non-overlapping speech core (avoid 2s music segue tails)
        pad_in = 2.5 if dur_s > 8.0 else 0.5
        pad_out = 1.0 if dur_s > 6.0 else 0.3
        inner_dur = max(1.0, dur_s - pad_in - pad_out)
        res = analyze_speech_file(mix_path, start_s=start_s + pad_in, dur_s=inner_dur)
        diff = abs(float(res.get("diff_lr_db", 0.0)))
        corr = float(res.get("phase_corr", 1.0))
        slot_ok = (diff <= tol_db and corr >= min_corr)
        entry = {
            "slot": slot,
            "l_rms_db": res.get("l_rms_db"),
            "r_rms_db": res.get("r_rms_db"),
            "diff_lr_db": res.get("diff_lr_db"),
            "phase_corr": res.get("phase_corr"),
            "ok": slot_ok,
        }
        results.append(entry)
        if not slot_ok:
            failures.append(entry)
    return {"mix": os.path.abspath(mix_path), "ok": len(failures) == 0, "slots": results, "failures": failures}


def _selftest():
    """Verify all 4 acoustic scenarios with synthetic WAV fixtures."""
    tmp = tempfile.mkdtemp(prefix="speech_mono_audit_selftest_")
    try:
        sr = 16000
        n = sr  # 1 second
        tone = [int(14000 * math.sin(2 * math.pi * 300 * i / sr)) for i in range(n)]

        def write_wav(name, ch, samples):
            p = os.path.join(tmp, name)
            with wave.open(p, "wb") as w:
                w.setnchannels(ch)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes(array.array("h", samples).tobytes())
            return p

        # 1) Pure mono
        p_mono = write_wav("mono.wav", 1, tone)
        r1 = analyze_speech_file(p_mono)
        assert r1["status"] == "OK_MONO" and r1["strategy"] == "mono_native", r1

        # 2) One-sided stereo (Right loud, Left -12 dB quieter)
        st_right = []
        for s in tone:
            st_right.extend([int(s * 0.25), s])
        p_right = write_wav("right_only.wav", 2, st_right)
        r2 = analyze_speech_file(p_right)
        assert r2["status"] == "CRITICAL_ONE_SIDED" and r2["strategy"] == "use_right_only", r2

        # 3) Phase-inverted stereo (equal level, -1.0 correlation -> sum would cancel!)
        st_inv = []
        for s in tone:
            st_inv.extend([s, -s])
        p_inv = write_wav("inverted.wav", 2, st_inv)
        r3 = analyze_speech_file(p_inv)
        assert r3["status"] == "CRITICAL_PHASE_ISSUE" and r3["strategy"] in ("use_left_only", "use_right_only"), r3

        # 4) Dual-mono stereo (identical L & R)
        st_dm = []
        for s in tone:
            st_dm.extend([s, s])
        p_dm = write_wav("dual_mono.wav", 2, st_dm)
        r4 = analyze_speech_file(p_dm)
        assert r4["status"] == "WARN_STEREO_DUAL_MONO" and r4["strategy"] == "use_left_only", r4

        # 5) .scraft Stereo Music Imaging Gate (pass on 2ch Stereo Music, fail on Mono Music or 1ch clip on Music)
        def write_scraft(name, m_fmt, m_ch):
            sp = os.path.join(tmp, name)
            doc = {
                "sources": [
                    {"id": 1, "name": "host.wav", "path": p_mono, "channels": 1},
                    {"id": 2, "name": "song.wav", "path": p_dm if m_ch == 2 else p_mono, "channels": m_ch},
                ],
                "tracks": [
                    {"id": 1, "name": "Host", "kind": "Audio", "format": "Mono", "active_playlist": 0,
                     "mixer": {"pan": [0.0]}, "playlists": [{"clips": [{"id": 10, "content": {"Audio": {"source": 1}}}]}]},
                    {"id": 2, "name": "Titraj Music", "kind": "Audio", "format": m_fmt, "active_playlist": 0,
                     "mixer": {"pan": [-1.0, 1.0] if m_fmt == "Stereo" else [0.0]},
                     "playlists": [{"clips": [{"id": 11, "content": {"Audio": {"source": 2}}}]}]},
                ],
            }
            with open(sp, "w", encoding="utf-8") as f:
                json.dump(doc, f)
            return sp

        r5_ok = audit_scraft_speech(write_scraft("ok.scraft", "Stereo", 2))
        assert r5_ok["ok"] and len(r5_ok["music_tracks_checked"]) == 1, r5_ok
        r5_mono_tr = audit_scraft_speech(write_scraft("bad_track.scraft", "Mono", 2))
        assert not r5_mono_tr["ok"] and any("Stereo Music Imaging" in i for i in r5_mono_tr["issues"]), r5_mono_tr
        r5_mono_cl = audit_scraft_speech(write_scraft("bad_clip.scraft", "Stereo", 1))
        assert not r5_mono_cl["ok"] and any("1ch mono clip source" in i for i in r5_mono_cl["issues"]), r5_mono_cl

        print("SPEECH_MONO_AUDIT SELFTEST: OK (7/7 speech-mono + music-stereo cases passed)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Shared Speech Mono & L/R Balance Auditor (Bistoori Plus + Sepanj)")
    ap.add_argument("--files", nargs="+", default=None, help="Audit one or more speech audio files")
    ap.add_argument("--scraft", default=None, help="Audit speech tracks inside a .scraft project")
    ap.add_argument("--mix", default=None, help="Audit bounced mix L/R balance on speech slots")
    ap.add_argument("--assembly-report", default=None, help="assembly_report.json for --mix speech slot times")
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()

    out = {"ok": True}
    if args.files:
        fres = [analyze_speech_file(p) for p in args.files]
        out["files"] = fres
        if any(not x["ok"] for x in fres):
            out["ok"] = False
        for x in fres:
            if x["channels"] == 1:
                print(f"  [OK_MONO] {x['file']} (1ch)")
            else:
                print(f"  [{x['status']}] {x['file']} (2ch: L={x['l_rms_db']} dB, R={x['r_rms_db']} dB, "
                      f"diff={x['diff_lr_db']:+.2f} dB, corr={x['phase_corr']:+.3f}) -> {x['strategy']}")

    if args.scraft:
        sres = audit_scraft_speech(args.scraft)
        out["scraft_audit"] = sres
        if not sres["ok"]:
            out["ok"] = False
        print(f"SCRAFT SPEECH/MUSIC STEREO-MONO AUDIT: {'OK' if sres['ok'] else 'FAIL'} "
              f"({len(sres['tracks_checked'])} speech track(s), {len(sres.get('music_tracks_checked', []))} music track(s), "
              f"{len(sres['issues'])} issue(s), {len(sres['warnings'])} warning(s))")
        for iss in sres["issues"]:
            print(f"  ISSUE: {iss}")
        for w in sres["warnings"]:
            print(f"  WARN:  {w}")

    if args.mix and args.assembly_report:
        rep = json.load(open(args.assembly_report, encoding="utf-8"))
        speech_slots = [p for p in rep.get("placed", []) if p.get("track", "").lower() not in NON_SPEECH_TRACKS]
        mres = audit_mix_speech_balance(args.mix, speech_slots)
        out["mix_audit"] = mres
        if not mres["ok"]:
            out["ok"] = False
        print(f"BOUNCED MIX SPEECH L/R AUDIT: {'OK' if mres['ok'] else 'FAIL'} ({len(mres['slots'])} slots, {len(mres['failures'])} failure(s))")
        for sl in mres["slots"]:
            tag = "OK" if sl["ok"] else "FAIL"
            print(f"  [{tag}] {sl['slot']:<12} L={sl['l_rms_db']:6.2f} R={sl['r_rms_db']:6.2f} "
                  f"diff={sl['diff_lr_db']:+6.2f} dB corr={sl['phase_corr']:+.4f}")

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)

    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

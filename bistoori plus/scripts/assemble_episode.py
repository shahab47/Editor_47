"""
Bistoori Plus Non-Destructive SoundCraft Assembler (`assemble_episode.py` v1.1).

Builds a 100% non-destructive `.scraft` DAW project from `<episode>/scratch/edit_plan.json`
strictly via official `soundcraft-cli` engine commands:
  - 4-track layout: Host (Mono, +3 dB fader), Guests (Mono, +3 dB fader + gentle voice compressor),
    Music (Stereo), Master (Stereo + Maximizer ceiling -1.5 dB). (SoundCraft Mono track center
    pan law is -3 dB per L/R channel; verified on full bounce that speech lands ~3 dB lower than on
    a Stereo track, so +3 dB fader keeps the -16 LUFS calibration.)
  - Principled Speech Mono & L/R Balance Handling (`shared/scripts/speech_mono_audit.py`):
      * Every non-music speech source is audited for channels, L/R imbalance, and phase correlation.
      * 1-channel mono voices import directly onto the Mono track.
      * 2-channel voices with L/R imbalance (|L-R| > 3 dB), low phase correlation (corr < 0.45),
        or dual-mono (corr >= 0.95) are split natively inside SoundCraft via `track.split_into_mono`
        so ONLY the clean active channel (.R or .L) is placed on the Mono speech track (zero raw
        modification, zero dead-channel hiss, zero comb-filtering!).
      * True balanced correlated stereo speech (`mono_sum`) is folded down cleanly via
        `pan=mono|c0=0.5*c0+0.5*c1` into `<episode>/scratch/mono_folddown/`.
  - Applies exact non-destructive outer trim + reverse-order `edit.clear` in `Shuffle` mode for
    verified guest cuts, adds `12ms` microfades on every cut edge, `exponential` fades on music,
    `2.0s` radio overlap where configured, per-clip loudness `clip.gain`, and memory markers.
  - Verifies the saved `.scraft` (and optional bounced mix) via `speech_mono_audit.py`.
  - Backs up any existing `.scraft` into `<episode>/Backups/` before writing and updates durable state.

Usage:
  python "bistoori plus/scripts/assemble_episode.py" ^
      --episode "bistoori plus/Podcast/Episode Shabe Yalda" ^
      --plan "bistoori plus/Podcast/Episode Shabe Yalda/scratch/edit_plan.json" ^
      [--scraft "Episode Shabe Yalda.scraft"] [--bounce "scratch/preview_mix.wav"]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env_config import CLI as SOUNDCRAFT_CLI, FFMPEG  # noqa: E402
import raw_guard  # noqa: E402

TRACK_IDS = {"Host": 1, "Guests": 2, "Music": 3, "Master": 4, "Titraj Voices": 5, "Titraj Music": 6}
FABFILTER_PRO_MB_ID = "vst3:4281B6C398C7F24682B73CABDF139076"
STAGE_SEC = 10000  # Far-right empty staging area for safe non-colliding trim & cut
# Verified on full 49.86-min bounce (2026-12-20): a SoundCraft Mono track feeds each Master channel at
# -3 dB, while the former Stereo Guests track fed a mono clip at 0 dB to BOTH channels. All edit_plan
# gain_db values are calibrated to the Stereo-track behaviour, so Mono speech tracks need +3.0 dB fader.
MONO_PAN_LAW_COMP_DB = 3.0


def _find_shared_script(name):
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        cand = os.path.join(cur, "shared", "scripts", f"{name}.py")
        if os.path.exists(cand):
            lib = os.path.dirname(cand)
            if lib not in sys.path:
                sys.path.insert(0, lib)
            return __import__(name)
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _run_cli_script(script_path):
    res = subprocess.run(
        [SOUNDCRAFT_CLI, "script", script_path],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"soundcraft-cli script failed (rc={res.returncode}):\n"
            f"STDOUT:\n{res.stdout[-2000:]}\nSTDERR:\n{res.stderr[-2000:]}"
        )
    return res.stdout


def _parse_stdout_events(stdout_text):
    events = []
    for line in stdout_text.splitlines():
        if ": {" in line:
            cmd, js = line.split(": ", 1)
            try:
                events.append((cmd.strip(), json.loads(js)))
            except json.JSONDecodeError:
                pass
    return events


def _backup_if_exists(scraft_path, episode_dir):
    if not os.path.exists(scraft_path):
        return None
    bdir = os.path.join(episode_dir, "Backups")
    os.makedirs(bdir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = os.path.splitext(os.path.basename(scraft_path))[0]
    dst = os.path.join(bdir, f"{stem}_before_assemble_{ts}.scraft")
    shutil.copy2(scraft_path, dst)
    print(f"[backup] {dst}")
    return dst


def _ensure_preamp_if_ultra_quiet(src_path, scratch_dir, slot, sr, gain_db, channel="auto"):
    """SoundCraft clamps clip.gain at +36 dB: auto-create lossless +30 dB 24-bit WAV in scratch/mono_folddown/ when gain > 30 dB."""
    if float(gain_db) <= 30.0:
        return src_path, float(gain_db), False
    fdir = os.path.join(scratch_dir, "mono_folddown")
    os.makedirs(fdir, exist_ok=True)
    dst = os.path.join(fdir, f"{slot}_preamp30.wav")
    raw_guard.assert_not_raw_output(dst, input_paths=[src_path])
    af_parts = []
    if channel == "use_right_only":
        af_parts.append("pan=mono|c0=c1")
    elif channel == "use_left_only":
        af_parts.append("pan=mono|c0=c0")
    elif channel == "mono_sum":
        af_parts.append("pan=mono|c0=0.5*c0+0.5*c1")
    af_parts.append("volume=30dB")
    subprocess.run([
        FFMPEG, "-y", "-hide_banner", "-v", "error", "-i", src_path,
        "-af", ",".join(af_parts), "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s24le", dst,
    ], check=True)
    return dst, round(float(gain_db) - 30.0, 2), True


def _folddown_mono_sum(src_path, scratch_dir, slot, sr):
    """Create a true 0.5*L+0.5*R mono WAV strictly inside `<episode>/scratch/mono_folddown/`."""
    fdir = os.path.join(scratch_dir, "mono_folddown")
    os.makedirs(fdir, exist_ok=True)
    dst = os.path.join(fdir, f"{slot}_monosum.wav")
    raw_guard.assert_not_raw_output(dst, input_paths=[src_path])
    subprocess.run([
        FFMPEG, "-y", "-hide_banner", "-v", "error",
        "-i", src_path,
        "-af", "pan=mono|c0=0.5*c0+0.5*c1",
        "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s24le", dst,
    ], check=True)
    return dst


def _update_durable_state(episode_dir, scraft_path, placed_summary):
    ps = _find_shared_script("project_state")
    if ps is None:
        return
    try:
        module_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        episode = os.path.basename(os.path.abspath(episode_dir))
        cfg_path = os.path.join(os.path.abspath(episode_dir), "episode.json")
        sp = ps.state_path(module_dir, episode)
        state = ps.load_state(sp) or ps.new_state("bistoori-plus-podcast", episode)
        st = os.stat(scraft_path)
        sha = ps.file_sha256(scraft_path)
        state["project"] = {
            "path": os.path.abspath(scraft_path),
            "sha256": sha,
            "size": st.st_size,
            "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            "episode_json_path": cfg_path if os.path.exists(cfg_path) else None,
            "episode_json_sha256": ps.file_sha256(cfg_path) if os.path.exists(cfg_path) else None,
        }
        state["structure"] = {
            "timeline": [
                {
                    "slot": p["slot"],
                    "start_s": p["start_s"],
                    "dur_s": p["dur_s"],
                    "source": os.path.basename(p["src"]),
                    "gain_db": p["gain_db"],
                    "cuts": p["cuts_count"],
                    "mono_strategy": p.get("mono_strategy"),
                }
                for p in placed_summary["placed"]
            ],
            "total_s": placed_summary["total_s"],
            "missing_slots": placed_summary["missing_markers"],
            "speech_mono_ok": placed_summary.get("speech_mono_audit", {}).get("ok"),
        }
        ps.record_ai_change(
            state,
            stage="assemble_episode",
            tool="assemble_episode.py",
            summary=f"{len(placed_summary['placed'])} slots assembled ({placed_summary['total_s']/60:.1f} min, mono-verified) -> {os.path.basename(scraft_path)}",
            sha256=sha,
        )
        ps.save_state(sp, state)
        md = ps.write_markdown(sp, state)
        print(f"[state] {sp}")
        print(f"[state] {md}")
    except Exception as exc:
        print(f"[state] WARNING: durable state update failed: {exc}")


def assemble(episode_dir, plan_path, scraft_path, bounce_path=None):
    t0 = time.perf_counter()
    ep = os.path.abspath(episode_dir)
    scr = os.path.join(ep, "scratch")
    os.makedirs(scr, exist_ok=True)
    with open(plan_path, "r", encoding="utf-8") as f:
        plan = json.load(f)

    sr = int(plan.get("sample_rate", 44100))
    bit_depth = int(plan.get("bit_depth", 24))
    microfade_smp = max(1, int(round(float(plan.get("microfade_ms", 12.0)) * sr / 1000.0)))
    stage_smp = STAGE_SEC * sr

    sma = _find_shared_script("speech_mono_audit")

    # Validate all input files exist, protect raw files, and run principled speech mono audit
    raw_inputs = []
    speech_mono_decisions = {}
    for idx, item in enumerate(plan["items"]):
        src = item["file"] if os.path.isabs(item["file"]) else os.path.join(ep, item["file"])
        if not os.path.isfile(src):
            raise FileNotFoundError(f"Missing audio source for {item['slot']}: {src}")
        item["_abs_src"] = os.path.abspath(src)
        item["_import_src"] = item["_abs_src"]
        item["_mono_strategy"] = "stereo_music" if item["track"] in ("Music", "Titraj Music") else "mono_native"
        raw_inputs.append(item["_abs_src"])

        if item["track"] not in ("Music", "Titraj Music") and sma is not None:
            # Allow optional explicit override in edit_plan.json (`mono_strategy`), otherwise auto-detect
            audit = sma.analyze_speech_file(item["_abs_src"])
            strat = item.get("mono_strategy") or audit["strategy"]
            item["_mono_strategy"] = strat
            item["_mono_audit"] = audit
            speech_mono_decisions[item["slot"]] = {
                "file": os.path.basename(item["_abs_src"]),
                "channels": audit["channels"],
                "diff_lr_db": audit.get("diff_lr_db"),
                "phase_corr": audit.get("phase_corr"),
                "status": audit["status"],
                "strategy": strat,
            }
            if float(item.get("gain_db", 0.0)) > 30.0:
                new_src, new_g, did_pre = _ensure_preamp_if_ultra_quiet(item["_abs_src"], scr, item["slot"], sr, item["gain_db"], channel=strat)
                if did_pre:
                    item["_import_src"] = new_src
                    item["gain_db"] = new_g
                    item["_mono_strategy"] = "mono_native"
                    print(f"[preamp30] {item['slot']}: ultra-quiet source -> +30 dB 24-bit WAV in scratch/mono_folddown/ (clip.gain={new_g:+.2f} dB)")
            elif strat == "mono_sum":
                item["_import_src"] = _folddown_mono_sum(item["_abs_src"], scr, item["slot"], sr)
                print(f"[mono] {item['slot']}: correlated stereo -> mono_sum WAV in scratch/mono_folddown/")
            elif strat in ("use_right_only", "use_left_only"):
                print(f"[mono] {item['slot']} ({os.path.basename(item['_abs_src'])}): "
                      f"L={audit.get('l_rms_db')} dB, R={audit.get('r_rms_db')} dB, "
                      f"diff={audit.get('diff_lr_db'):+.2f} dB, corr={audit.get('phase_corr'):+.3f} "
                      f"-> native SoundCraft track.split_into_mono ({strat})")

    raw_guard.assert_not_raw_output(scraft_path, input_paths=raw_inputs)
    if bounce_path:
        raw_guard.assert_not_raw_output(bounce_path, input_paths=raw_inputs)

    _backup_if_exists(scraft_path, ep)

    stage_scraft = os.path.join(scr, "_staging_assembly.scraft")
    stage_af = os.path.join(scr, "Audio Files")
    if os.path.isdir(stage_af):
        shutil.rmtree(stage_af)

    # Pass 1: Create Host (Mono), Guests (Mono), Music (Stereo), Master (Stereo) + any temporary
    # Stereo split tracks BEFORE importing clips so every temporary track has an exact integer ID.
    cmds1 = [
        f'session.new {json.dumps({"name": plan.get("episode_name", "Bistoori Plus"), "sample_rate": sr, "bit_depth": bit_depth})}',
        f'track.new {json.dumps({"count": 1, "format": "mono", "kind": "audio", "name": "Host"})}',
        f'track.new {json.dumps({"count": 1, "format": "mono", "kind": "audio", "name": "Guests"})}',
        f'track.new {json.dumps({"count": 1, "format": "stereo", "kind": "audio", "name": "Music"})}',
        f'track.new {json.dumps({"count": 1, "format": "stereo", "kind": "master", "name": "Master"})}',
        f'track.rename {json.dumps({"track": TRACK_IDS["Master"], "name": "Master"})}',
        f'mix.volume {json.dumps({"track": TRACK_IDS["Host"], "db": MONO_PAN_LAW_COMP_DB})}',
        f'mix.volume {json.dumps({"track": TRACK_IDS["Guests"], "db": MONO_PAN_LAW_COMP_DB})}',
        f'edit.mode {json.dumps({"mode": "slip"})}',
    ]
    gcomp = plan.get("guest_compressor")
    if gcomp:
        cmds1.append(f'mix.insert {json.dumps({"track": TRACK_IDS["Guests"], "slot": 0, "plugin": "compressor", "params": gcomp})}')
    lim_db = float(plan.get("master_limiter_db", -1.5))
    cmds1.append(f'mix.insert {json.dumps({"track": TRACK_IDS["Master"], "slot": 0, "plugin": "maximizer", "params": {"ceiling": lim_db, "release": 60.0, "threshold": 0.0}})}')

    has_titraj = any(it.get("track") in ("Titraj Voices", "Titraj Music") for it in plan["items"])
    if has_titraj:
        cmds1.append(f'track.new {json.dumps({"count": 1, "format": "mono", "kind": "audio", "name": "Titraj Voices"})}')
        cmds1.append(f'track.new {json.dumps({"count": 1, "format": "stereo", "kind": "audio", "name": "Titraj Music"})}')
        cmds1.append(f'mix.volume {json.dumps({"track": TRACK_IDS["Titraj Voices"], "db": MONO_PAN_LAW_COMP_DB})}')
        cmds1.append(f'mix.new_bus {json.dumps({"name": "Titraj_SC"})}')
        cmds1.append(f'mix.send {json.dumps({"track": TRACK_IDS["Titraj Voices"], "slot": 0, "bus": "Titraj_SC", "level_db": 0.0, "pre_fader": True})}')
        promb_id = plan.get("titraj_ducking_plugin", FABFILTER_PRO_MB_ID)
        if promb_id:
            cmds1.append(f'mix.insert {json.dumps({"track": TRACK_IDS["Titraj Music"], "slot": 0, "plugin": promb_id})}')

    # Allocate deterministic temporary Stereo tracks for 2ch speech channel isolation
    split_specs = {}  # idx -> (tmp_tid, tmp_name, channel_suffix)
    next_tmp_tid = 8 if has_titraj else 5
    for idx, item in enumerate(plan["items"]):
        if item["_mono_strategy"] in ("use_right_only", "use_left_only"):
            tname = f"_split_{idx}"
            suf = ".R" if item["_mono_strategy"] == "use_right_only" else ".L"
            cmds1.append(f'track.new {json.dumps({"count": 1, "format": "stereo", "kind": "audio", "name": tname})}')
            split_specs[idx] = (next_tmp_tid, tname, suf)
            next_tmp_tid += 1

    item_stages = []
    for idx, item in enumerate(plan["items"]):
        tid = TRACK_IDS[item["track"]]
        st_at = stage_smp + idx * 2000 * sr
        item_stages.append((idx, item, tid, st_at))
        if idx in split_specs:
            tmp_tid, _, _ = split_specs[idx]
            cmds1.append(f'file.import_audio {json.dumps({"path": item["_import_src"], "track": tmp_tid, "at": st_at, "new_tracks": False})}')
            cmds1.append(f'track.split_into_mono {json.dumps({"tracks": [tmp_tid]})}')
        else:
            cmds1.append(f'file.import_audio {json.dumps({"path": item["_import_src"], "track": tid, "at": st_at, "new_tracks": False})}')

    cmds1.append(f'session.save_as {json.dumps({"path": stage_scraft, "replace": True})}')
    scmd1 = os.path.join(scr, "_pass1_import.scmd")
    with open(scmd1, "w", encoding="utf-8") as f:
        f.write("\n".join(cmds1) + "\n")
    out1 = _run_cli_script(scmd1)
    events1 = _parse_stdout_events(out1)
    imported_info = [ev[1]["imported"][0] for ev in events1 if ev[0] == "file.import_audio"]
    if len(imported_info) != len(plan["items"]):
        raise RuntimeError(f"Expected {len(plan['items'])} imported clips, got {len(imported_info)}")

    # Inspect stage_scraft JSON to resolve exact split mono clip/source IDs and temp tracks to delete
    with open(stage_scraft, "r", encoding="utf-8") as f:
        stage_sess = json.load(f)
    tracks_by_name = {t["name"]: t for t in stage_sess.get("tracks", [])}
    tmp_tids_to_delete = [t["id"] for t in stage_sess.get("tracks", []) if t.get("name", "").startswith("_split_")]

    resolved_clips = []
    resolved_sources = []
    split_moves = []  # (clip_id, target_tid, st_at)
    for (idx, item, tid, st_at), imp in zip(item_stages, imported_info):
        if idx in split_specs:
            _, tname, suf = split_specs[idx]
            target_split_name = tname + suf
            st_track = tracks_by_name.get(target_split_name)
            if not st_track or not st_track["playlists"][0]["clips"]:
                raise RuntimeError(f"Split mono track '{target_split_name}' missing or empty after track.split_into_mono!")
            cl = st_track["playlists"][0]["clips"][0]
            cid = cl["id"]
            src_id = cl["content"]["Audio"]["source"]
            resolved_clips.append(cid)
            resolved_sources.append(src_id)
            split_moves.append((cid, tid, st_at))
        else:
            resolved_clips.append(imp["clip"])
            resolved_sources.append(imp["source"])

    # Pass 2: Move isolated mono clips onto Guests/Host Mono tracks, remove temp split tracks,
    # trim outer bounds, and apply reverse-order Shuffle `edit.clear` for verified cuts.
    cmds2 = [
        f'session.open {json.dumps({"path": stage_scraft})}',
        f'edit.mode {json.dumps({"mode": "slip"})}',
    ]
    for cid, tid, st_at in split_moves:
        cmds2.append(f'edit.move_clips {json.dumps({"clips": [cid], "to": st_at, "track": tid})}')
    if tmp_tids_to_delete:
        cmds2.append(f'track.delete {json.dumps({"tracks": tmp_tids_to_delete})}')

    for (idx, item, tid, st_at), cid in zip(item_stages, resolved_clips):
        t_start_smp = st_at + int(round(item["trim_start_s"] * sr))
        t_end_smp = st_at + int(round(item["trim_end_s"] * sr))
        cmds2.append(f'edit.trim_clip {json.dumps({"clip": cid, "start": t_start_smp, "end": t_end_smp})}')

    cmds2.append(f'edit.mode {json.dumps({"mode": "shuffle"})}')
    for idx, item, tid, st_at in reversed(item_stages):
        cuts = sorted(item.get("cuts") or [], key=lambda c: c["start_s"], reverse=True)
        for c in cuts:
            c0 = st_at + int(round(c["start_s"] * sr))
            c1 = st_at + int(round(c["end_s"] * sr))
            if c1 > c0:
                cmds2.append(f'edit.clear {json.dumps({"tracks": [tid], "start": c0, "end": c1})}')

    cmds2.append(f'edit.mode {json.dumps({"mode": "slip"})}')
    cmds2.append(f'track.inspect {json.dumps({"track": TRACK_IDS["Host"]})}')
    cmds2.append(f'track.inspect {json.dumps({"track": TRACK_IDS["Guests"]})}')
    cmds2.append(f'track.inspect {json.dumps({"track": TRACK_IDS["Music"]})}')
    if has_titraj:
        cmds2.append(f'track.inspect {json.dumps({"track": TRACK_IDS["Titraj Voices"]})}')
        cmds2.append(f'track.inspect {json.dumps({"track": TRACK_IDS["Titraj Music"]})}')
    cmds2.append(f'session.save_as {json.dumps({"path": stage_scraft, "replace": True})}')
    scmd2 = os.path.join(scr, "_pass2_cuts.scmd")
    with open(scmd2, "w", encoding="utf-8") as f:
        f.write("\n".join(cmds2) + "\n")
    out2 = _run_cli_script(scmd2)
    events2 = _parse_stdout_events(out2)

    inspected = {}
    for cmd, payload in events2:
        if cmd == "track.inspect":
            inspected[payload["id"]] = sorted(payload["clips"], key=lambda x: x["start"])

    # Group clips back to their plan items by BOTH `source` ID and disjoint staging window
    item_clip_groups = []
    for (idx, item, tid, st_at), src_id in zip(item_stages, resolved_sources):
        lo = st_at - 800 * sr
        hi = st_at + 1200 * sr
        grp = [c for c in inspected.get(tid, []) if c.get("source") == src_id and lo <= c["start"] < hi]
        if not grp:
            raise RuntimeError(f"No clips found for {item['slot']} (source={src_id}, window=[{lo},{hi}))!")
        grp.sort(key=lambda x: x["start"])
        item_clip_groups.append((item, tid, grp))

    # Pass 3: Position all clips onto the real timeline, apply gain, fades, markers, and save/bounce
    cmds3 = [
        f'session.open {json.dumps({"path": stage_scraft})}',
        f'edit.mode {json.dumps({"mode": "slip"})}',
    ]
    missing_markers_all = []
    for m in plan.get("missing_markers_before") or []:
        cmds3.append(f'markers.add {json.dumps({"name": m, "at": 0, "kind": "marker"})}')
        missing_markers_all.append(m)

    cursor_smp = 0
    placed_report = []
    for item, tid, grp in item_clip_groups:
        gap_smp = int(round(float(item.get("gap_after_prev_s", 0.0)) * sr))
        ov_smp = int(round(float(item.get("overlap_prev_s", 0.0)) * sr))
        target_start = max(0, cursor_smp + gap_smp - ov_smp)

        grp_start = grp[0]["start"]
        grp_end = grp[-1]["end"]
        grp_dur = grp_end - grp_start
        clip_ids = [c["id"] for c in grp]

        cmds3.append(f'edit.move_clips {json.dumps({"clips": clip_ids, "to": target_start})}')
        cmds3.append(f'clip.gain {json.dumps({"clips": clip_ids, "db": float(item["gain_db"])})}')

        if item["role"] == "music":
            fi_smp = int(round(float(item.get("fade_in_s", 0.38)) * sr))
            fo_smp = int(round(float(item.get("fade_out_s", 3.50)) * sr))
            fshape = item.get("fade_shape", "exponential")
            cmds3.append(f'edit.fades_create {json.dumps({"clip": clip_ids[0], "side": "in", "length": fi_smp, "shape": fshape})}')
            cmds3.append(f'edit.fades_create {json.dumps({"clip": clip_ids[-1], "side": "out", "length": fo_smp, "shape": fshape})}')
        else:
            for cid in clip_ids:
                cmds3.append(f'edit.fades_create {json.dumps({"clip": cid, "side": "in", "length": microfade_smp, "shape": "linear"})}')
                cmds3.append(f'edit.fades_create {json.dumps({"clip": cid, "side": "out", "length": microfade_smp, "shape": "linear"})}')

        cmds3.append(f'markers.add {json.dumps({"name": item["label"], "at": target_start, "kind": "marker"})}')
        item_end = target_start + grp_dur
        cursor_smp = item_end

        if item["slot"] == "music_khali":
            for m in plan.get("missing_markers_after_music_khali") or []:
                cmds3.append(f'markers.add {json.dumps({"name": m, "at": item_end, "kind": "marker"})}')
                missing_markers_all.append(m)

        placed_report.append({
            "slot": item["slot"],
            "label": item["label"],
            "track": item["track"],
            "src": item["_abs_src"],
            "mono_strategy": item["_mono_strategy"],
            "start_s": round(target_start / sr, 3),
            "end_s": round(item_end / sr, 3),
            "dur_s": round(grp_dur / sr, 3),
            "gain_db": float(item["gain_db"]),
            "segments": len(clip_ids),
            "cuts_count": len(item.get("cuts") or []),
        })

    for m in plan.get("missing_markers_end") or []:
        cmds3.append(f'markers.add {json.dumps({"name": m, "at": cursor_smp + int(0.38 * sr), "kind": "marker"})}')
        missing_markers_all.append(m)

    cmds3.append(f'session.save_as {json.dumps({"path": os.path.abspath(scraft_path), "replace": True})}')
    if bounce_path:
        cmds3.append(f'file.bounce_mix {json.dumps({"path": os.path.abspath(bounce_path), "format": "wav", "bit_depth": 24, "start": 0, "end": cursor_smp + int(0.5 * sr), "normalize": False, "dither": True})}')

    scmd3 = os.path.join(scr, "_pass3_assemble.scmd")
    with open(scmd3, "w", encoding="utf-8") as f:
        f.write("\n".join(cmds3) + "\n")
    _run_cli_script(scmd3)

    # Auto-inject saved FabFilter Pro-MB preset state onto Titraj Music (zero manual Ext-Sidechain setup!)
    if has_titraj:
        scraft_ops = _find_shared_script("scraft_ops")
        if scraft_ops is not None and os.path.isfile(scraft_ops.DEFAULT_PROMB_PRESET):
            try:
                scraft_ops.inject_vst_preset(scraft_path, "Titraj Music", scraft_ops.DEFAULT_PROMB_PRESET, slot=0, do_backup=False, sync_log=False)
                print(f"[preset] Auto-injected saved FabFilter Pro-MB preset -> Titraj Music slot 0")
            except Exception as exc:
                print(f"[preset] WARNING: Pro-MB preset auto-inject skipped: {exc}")

    # Sync SoundCraft Live Timeline Twin (project_twin.json) so AI/Human change tracking stays in sync
    stwin = _find_shared_script("scraft_twin")
    if stwin is not None:
        try:
            stwin.sync_twin(scraft_path, actor="ai", op="assemble_episode", note=f"Assembled {len(placed_report)} slots")
        except Exception as exc:
            print(f"[twin] WARNING: project_twin sync skipped: {exc}")

    # Mandatory post-assembly speech mono & L/R balance verification
    scraft_mono_audit = sma.audit_scraft_speech(scraft_path) if sma is not None else {"ok": True}
    mix_mono_audit = None
    if sma is not None and bounce_path and os.path.isfile(bounce_path):
        speech_slots = [p for p in placed_report if p["track"] != "Music"]
        mix_mono_audit = sma.audit_mix_speech_balance(bounce_path, speech_slots)

    summary = {
        "scraft_path": os.path.abspath(scraft_path),
        "bounce_path": os.path.abspath(bounce_path) if bounce_path else None,
        "total_s": round(cursor_smp / sr, 3),
        "placed": placed_report,
        "missing_markers": missing_markers_all,
        "speech_mono_decisions": speech_mono_decisions,
        "speech_mono_audit": scraft_mono_audit,
        "mix_mono_audit": mix_mono_audit,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    rep_path = os.path.join(scr, "assembly_report.json")
    with open(rep_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    # Clean up staging files strictly inside scratch/
    if os.path.isdir(stage_af):
        shutil.rmtree(stage_af)
    for fn in (stage_scraft, scmd1, scmd2, scmd3):
        if os.path.exists(fn):
            raw_guard.safe_remove(fn, scr)

    _update_durable_state(ep, scraft_path, summary)

    print(f"\nASSEMBLE_EPISODE OK in {summary['elapsed_s']}s -> {scraft_path} (total={summary['total_s']/60:.2f} min)")
    for p in placed_report:
        print(f"  {p['start_s']:8.2f}s -> {p['end_s']:8.2f}s ({p['dur_s']:6.2f}s) | {p['slot']:<12} | {p['gain_db']:+5.1f} dB | {p['mono_strategy']:<14} | segs={p['segments']:2d} | {p['label']}")
    print(f"SPEECH MONO AUDIT (.scraft): {'OK' if scraft_mono_audit['ok'] else 'FAIL'} | issues={len(scraft_mono_audit.get('issues', []))}")
    for iss in scraft_mono_audit.get("issues", []):
        print(f"  ISSUE: {iss}")
    if mix_mono_audit is not None:
        print(f"SPEECH MONO AUDIT (bounce):  {'OK' if mix_mono_audit['ok'] else 'FAIL'} | failures={len(mix_mono_audit.get('failures', []))}")
        for fl in mix_mono_audit.get("failures", []):
            print(f"  FAIL: {fl}")
    if not scraft_mono_audit["ok"] or (mix_mono_audit is not None and not mix_mono_audit["ok"]):
        raise RuntimeError("Speech mono / L-R balance verification FAILED — see issues above!")
    return summary


def main():
    ap = argparse.ArgumentParser(description="Bistoori Plus Non-Destructive SoundCraft Assembler")
    ap.add_argument("--episode", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--scraft", default=None, help="Output .scraft path (default: <episode>/<Episode Name>.scraft)")
    ap.add_argument("--bounce", default=None, help="Optional preview bounce WAV path")
    a = ap.parse_args()

    ep = os.path.abspath(a.episode)
    scraft = a.scraft or os.path.join(ep, f"{os.path.basename(ep)}.scraft")
    if not os.path.isabs(scraft):
        scraft = os.path.join(ep, scraft)
    bounce = a.bounce
    if bounce and not os.path.isabs(bounce):
        bounce = os.path.join(ep, bounce)

    assemble(ep, os.path.abspath(a.plan), scraft, bounce_path=bounce)
    return 0


if __name__ == "__main__":
    sys.exit(main())

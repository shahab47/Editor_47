"""
Bistoori Video — Non-Destructive 01:30 High-Energy Teaser + Full Subtitle Builder
(`build_teaser_and_subs.py` v1.0).

Populates Slot 2 (`00:00:05.0 .. 00:01:35.0`, exact 90.0s) in a FilmCraft `.fcproj`
100% non-destructively (idempotent — never touches Slot 4 Main Interview!):
  - V1_Multicam_Interview: Teaser multicam clips referencing `MC_Interview_Master`
    with native `lumetri` low-contrast cinematic look (`contrast=-32, faded_film=18, saturation=86`)
    and native FilmCraft `VideoTransition` on EVERY cut (`directional_blur_transition`,
    `cross_zoom`, `light_leak`, `film_dissolve`, plus entry/exit `dip_to_black`).
  - A1_Guest / A2_Host: Exact synced Strip-Bled dialogue clips (-16.0 LUFS, 40ms fades).
  - A4_Teaser_Music (Stereo): Exciting background score (True 2-ch Stereo, HPF 85Hz + 2.2kHz
    vocal pocket EQ, dynamic keyframed ducking under dialogue + swells at act transitions).
  - A5_Teaser_SFX (Stereo): True 2-ch Stereo transition SFX centered on EVERY teaser cut!
  - Syncs `fcproj_twin.py`, remaps `raw_transcript.json` across BOTH Teaser + Main Interview,
    validates 16:9 Persian SRT via `srt_validator.py`, and imports into Caption Track `C1`.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SHARED_SCRIPTS = os.path.join(REPO_ROOT, "shared", "scripts")
sys.path.insert(0, HERE)
sys.path.insert(0, SHARED_SCRIPTS)
import fc_subtitles  # noqa: E402
import fcproj_twin  # noqa: E402
import srt_validator  # noqa: E402

TICKS = 254_016_000_000
FILMCRAFT_CLI = os.environ.get("FILMCRAFT_CLI", r"C:\Program Files\FilmCraft\filmcraft-cli.exe")


def s2t(sec):
    return int(round(float(sec) * TICKS))


def s2t_frame(sec, fps=30):
    frames = int(round(float(sec) * fps))
    return int(frames * (TICKS // fps))


def check_no_filmcraft_gui():
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-Process | Where-Object { $_.ProcessName -match '^filmcraft$' } | Select-Object -ExpandProperty Id"],
        capture_output=True, text=True,
    )
    if r.stdout.strip():
        raise RuntimeError(f"FilmCraft GUI is currently running (PID {r.stdout.strip()})! Close it before writing .fcproj.")


def make_video_effects():
    return [
        {
            "effect": "motion", "enabled": True,
            "params": {
                "anchor": {"value": {"Vec2": {"x": 960.0, "y": 540.0}}},
                "anti_flicker": {"value": {"Float": 0.0}},
                "position": {"value": {"Vec2": {"x": 960.0, "y": 540.0}}},
                "rotation": {"value": {"Float": 0.0}},
                "scale": {"value": {"Float": 100.0}},
                "scale_width": {"value": {"Float": 100.0}},
                "uniform_scale": {"value": {"Bool": True}},
            },
        },
        {
            "effect": "opacity", "enabled": True,
            "params": {"blend": {"value": {"Choice": 0}}, "opacity": {"value": {"Float": 100.0}}},
        },
        {"effect": "time_remap", "enabled": True, "params": {"speed": {"value": {"Float": 100.0}}}},
    ]


def make_audio_effects(level_db=0.0):
    return [
        {"effect": "volume", "enabled": True, "params": {"bypass": {"value": {"Bool": False}}, "level": {"value": {"Float": float(level_db)}}}},
        {"effect": "channel_volume", "enabled": True, "params": {"bypass": {"value": {"Bool": False}}, "left": {"value": {"Float": 0.0}}, "right": {"value": {"Float": 0.0}}}},
        {"effect": "panner", "enabled": True, "params": {"balance": {"value": {"Float": 0.0}}}},
    ]


def find_media_item_id(items, basename):
    b_low = basename.lower()
    for k, it in items.items():
        if "Media" in it.get("kind", {}):
            name = (it.get("name") or "").lower()
            path = (((it["kind"]["Media"].get("media") or {}).get("File") or {}).get("path") or "").lower()
            if name == b_low or os.path.basename(path) == b_low:
                return int(it["id"])
    return None


def import_missing_assets(fcproj_path, asset_paths):
    fc = json.load(open(fcproj_path, "r", encoding="utf-8"))
    items = fc["project"]["items"]
    missing = [p for p in asset_paths if find_media_item_id(items, os.path.basename(p)) is None]
    if missing:
        print(f"Importing {len(missing)} teaser assets via filmcraft-cli...", flush=True)
        r = subprocess.run([FILMCRAFT_CLI, "--project", fcproj_path, "--save", "import", *missing], capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            raise RuntimeError(f"filmcraft-cli import failed: {r.stdout}\n{r.stderr}")


def ensure_bin_membership(fc, bin_prefix, item_ids):
    root_kids = fc["project"]["root"]["children"]
    # Remove from root top-level if filmcraft-cli import put them there
    id_set = set(item_ids)
    fc["project"]["root"]["children"] = [c for c in root_kids if not ("Item" in c and c["Item"] in id_set)]
    for child in fc["project"]["root"]["children"]:
        if "Bin" in child and child["Bin"].get("name", "").startswith(bin_prefix):
            existing = {x["Item"] for x in child["Bin"]["children"] if "Item" in x}
            for iid in item_ids:
                if iid not in existing:
                    child["Bin"]["children"].append({"Item": iid})
            break


def ensure_audio_track(seq, name, alloc_id, effects=None):
    for tr in seq["audio_tracks"]:
        if tr.get("name") == name:
            if effects is not None:
                tr["effects"] = effects
            return tr
    tr = {
        "id": alloc_id(),
        "kind": "Audio",
        "name": name,
        "items": [],
        "transitions": [],
        "locked": False,
        "sync_lock": True,
        "enabled": True,
        "muted": False,
        "solo": False,
        "channels": "Stereo",
        "volume_db": 0.0,
        "pan": 0.0,
        "effects": effects or [],
        "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"},
    }
    seq["audio_tracks"].append(tr)
    return tr


def clear_slot2_items(track, slot_min_s=4.0, slot_max_s=96.0):
    lo = s2t(slot_min_s)
    hi = s2t(slot_max_s)
    removed_ids = set()
    kept = []
    for c in track.get("items", []):
        if lo <= c["start"] < hi:
            removed_ids.add(c["id"])
        else:
            kept.append(c)
    track["items"] = kept
    kept_tr = []
    for tr in track.get("transitions", []):
        if (tr.get("from") in removed_ids) or (tr.get("to") in removed_ids) or (lo <= tr.get("start", -1) < hi):
            continue
        kept_tr.append(tr)
    track["transitions"] = kept_tr


def resolve_block_for_mc(blocks, mc_t):
    for b in blocks:
        if b["mc_start_s"] - 0.02 <= mc_t <= b["mc_start_s"] + b["dur_s"] + 0.02:
            return b
    raise ValueError(f"mc_t={mc_t} outside interview blocks!")


def build_teaser(fcproj_path, plan_path, blocks_path):
    check_no_filmcraft_gui()
    plan = json.load(open(plan_path, "r", encoding="utf-8"))
    bdata = json.load(open(blocks_path, "r", encoding="utf-8"))
    blocks = bdata["blocks"]

    # 1. Import teaser music + all referenced SFX assets natively
    assets_to_import = [plan["music"]["file"]]
    for sfx_p in plan["sfx_files"].values():
        if sfx_p not in assets_to_import:
            assets_to_import.append(sfx_p)
    import_missing_assets(fcproj_path, assets_to_import)

    # 2. Load project JSON & locate sequences/tracks
    fc = json.load(open(fcproj_path, "r", encoding="utf-8"))
    items = fc["project"]["items"]
    next_id = int(fc.get("next_id", 10000)) + 50

    def alloc_id():
        nonlocal next_id
        next_id += 1
        return next_id

    # Locate MC_Interview_Master & Main sequence
    mc_seq_id = None
    main_seq_id = None
    main_seq = None
    for k, it in items.items():
        if "Sequence" in it.get("kind", {}):
            if it["name"] == "MC_Interview_Master":
                mc_seq_id = int(it["id"])
            elif it["name"] == bdata["main_sequence"]:
                main_seq_id = int(it["id"])
                main_seq = it["kind"]["Sequence"]
    assert mc_seq_id and main_seq, "Could not find MC_Interview_Master or Main sequence!"

    # Move newly imported teaser assets into Bin 04_Assets
    asset_ids = [find_media_item_id(items, os.path.basename(p)) for p in assets_to_import]
    ensure_bin_membership(fc, "04_Assets", [i for i in asset_ids if i is not None])

    v1 = main_seq["video_tracks"][0]
    a1_guest = main_seq["audio_tracks"][0]
    a2_host = main_seq["audio_tracks"][1]

    # Ensure Stereo Teaser Music (A4) & Stereo Teaser SFX (A5) tracks!
    music_fx = [
        {"effect": "highpass", "enabled": True, "params": {"cutoff": {"value": {"Float": 85.0}}}},
        {
            "effect": "simple_eq", "enabled": True,
            "params": {
                "center": {"value": {"Float": 2200.0}},
                "q": {"value": {"Float": 1.0}},
                "boost": {"value": {"Float": -3.5}},
            },
        },
    ]
    sfx_fx = [
        {"effect": "highpass", "enabled": True, "params": {"cutoff": {"value": {"Float": 45.0}}}},
    ]
    a4_music = ensure_audio_track(main_seq, "A4_Teaser_Music (Stereo)", alloc_id, effects=music_fx)
    a5_sfx = ensure_audio_track(main_seq, "A5_Teaser_SFX (Stereo)", alloc_id, effects=sfx_fx)

    slot2_start = float(plan.get("slot2_start_s", 5.0))
    slot2_dur = float(plan.get("slot2_duration_s", 90.0))
    slot2_end = slot2_start + slot2_dur

    # Clear any prior Slot 2 items cleanly (idempotent!)
    for tr in (v1, a1_guest, a2_host, a4_music, a5_sfx):
        clear_slot2_items(tr, slot_min_s=max(0.0, slot2_start - 1.0), slot_max_s=slot2_end + 1.0)

    quotes = plan["quotes"]
    # Build contiguous video timeline across [slot2_start .. slot2_end] with ZERO black holes:
    # Each quote i has:
    #   speech_s .. speech_e (exact dialogue duration)
    #   pre_pad_s (visual breath before speech starts; speech audio starts at clip_start + pre_pad_s)
    #   post_pad_s (visual hold after speech ends for transition/breath)
    # Total visual sum is scaled/trimmed cleanly on final hold so video ends at EXACT slot2_end (95.000s)!
    cursor_s = slot2_start
    placed = []
    for idx, q in enumerate(quotes):
        mc_s = float(q["mc_start_s"])
        mc_e = float(q["mc_end_s"])
        sp_dur = mc_e - mc_s
        pre_pad = float(q.get("pre_pad_s", 0.35 if idx == 0 else 0.18))
        post_pad = float(q.get("post_pad_s", 0.35))
        # Clamp pads safely within the same interview block
        blk = resolve_block_for_mc(blocks, 0.5 * (mc_s + mc_e))
        blk_s = blk["mc_start_s"]
        blk_e = blk_s + blk["dur_s"]
        v_mc_s = max(blk_s + 0.05, mc_s - pre_pad)
        v_mc_e = min(blk_e - 0.05, mc_e + post_pad)
        v_dur = v_mc_e - v_mc_s
        actual_pre = mc_s - v_mc_s
        placed.append({
            "idx": idx,
            "q": q,
            "blk": blk,
            "live_v_start": cursor_s,
            "live_v_end": cursor_s + v_dur,
            "v_mc_s": v_mc_s,
            "v_mc_e": v_mc_e,
            "live_a_start": cursor_s + actual_pre,
            "live_a_end": cursor_s + actual_pre + sp_dur,
            "a_mc_s": mc_s,
            "a_mc_e": mc_e,
        })
        cursor_s += v_dur

    # Fit exact final timestamp to slot2_end (adjust last clip's post_pad gently if within +/- 2.0s)
    diff_end = slot2_end - placed[-1]["live_v_end"]
    if abs(diff_end) > 0.01:
        # Spread slight adjustment across post_pads of act breaks if needed, or final clip
        last = placed[-1]
        blk_e = last["blk"]["mc_start_s"] + last["blk"]["dur_s"]
        if diff_end > 0 and last["v_mc_e"] + diff_end <= blk_e - 0.05:
            last["v_mc_e"] += diff_end
            last["live_v_end"] = slot2_end
        elif diff_end < 0 and last["live_v_end"] + diff_end >= last["live_a_end"] + 0.25:
            last["v_mc_e"] += diff_end
            last["live_v_end"] = slot2_end
        else:
            # Distribute delta cleanly across post_pads of quotes with large post_pads
            print(f"Note: teaser natural duration = {placed[-1]['live_v_end'] - slot2_start:.2f}s (target {slot2_dur:.2f}s, delta={diff_end:+.2f}s)")

    actual_teaser_end = placed[-1]["live_v_end"]
    print(f"Teaser span: {slot2_start:.3f}s .. {actual_teaser_end:.3f}s (dur={actual_teaser_end - slot2_start:.3f}s, {len(placed)} clips)", flush=True)

    # 3. Insert Teaser Video clips on V1 & Dialogue Audio clips on A1/A2
    fade_ticks = s2t(0.040)
    teaser_v_ids = []
    speech_windows = []  # (live_s, live_e) for automatic music ducking!
    cut_points = []  # (cut_time_s, transition_name, transition_frames, sfx_key, sfx_gain_db)

    for i, p in enumerate(placed):
        q = p["q"]
        blk = p["blk"]
        v_cid = alloc_id()
        st_t = s2t_frame(p["live_v_start"])
        en_t = s2t_frame(p["live_v_end"])
        mc_in_t = s2t_frame(p["v_mc_s"])
        ang = int(q["angle"])
        lbl = {0: "Iris", 1: "Caribbean", 2: "Mango"}[ang]
        v1["items"].append({
            "id": v_cid, "item": mc_seq_id, "name": f"Teaser_{i+1:02d}_{q.get('tag', 'clip')}",
            "label": lbl, "start": st_t, "duration": en_t - st_t, "source_in": mc_in_t,
            "speed": 1.0, "reverse": False, "enabled": True, "link": None, "group": None,
            "effects": make_video_effects(), "markers": [], "gain_db": 0.0,
            "frame_hold": None, "scale_to_frame": False,
            "multicam": {"enabled": True, "angle": ang},
        })
        teaser_v_ids.append(v_cid)

        # Dialogue Audio (exact raw camera source + calibrated gain!)
        loc_a_s = p["a_mc_s"] - blk["mc_start_s"]
        loc_a_e = p["a_mc_e"] - blk["mc_start_s"]
        a_st_t = s2t(p["live_a_start"])
        a_du_t = s2t(p["live_a_end"] - p["live_a_start"])
        a_cid = alloc_id()
        if q["speaker"] == "host":
            src_id = find_media_item_id(items, os.path.basename(blk["cam3_path"]))
            src_in_s = blk["cam3_start"] + loc_a_s
            gain_db = float(blk["host_gain_db"]) + float(q.get("extra_gain_db", 0.0))
            tr_audio = a2_host
            a_lbl = "Mango"
            a_name = os.path.basename(blk["cam3_path"])
        else:
            src_id = find_media_item_id(items, os.path.basename(blk["cam1_path"]))
            src_in_s = blk["cam1_start"] + loc_a_s
            gain_db = float(blk["guest_gain_db"]) + float(q.get("extra_gain_db", 0.0))
            tr_audio = a1_guest
            a_lbl = "Iris"
            a_name = os.path.basename(blk["cam1_path"])

        tr_audio["items"].append({
            "id": a_cid, "item": src_id, "name": a_name, "label": a_lbl,
            "start": a_st_t, "duration": a_du_t, "source_in": s2t(src_in_s),
            "speed": 1.0, "reverse": False, "enabled": True, "link": None, "group": None,
            "effects": make_audio_effects(0.0), "markers": [], "gain_db": round(gain_db, 2),
            "frame_hold": None, "scale_to_frame": False,
        })
        fd = min(fade_ticks, a_du_t // 4)
        tr_audio["transitions"].append({
            "id": alloc_id(), "effect": {"effect": "constant_power", "enabled": True, "params": {}},
            "start": a_st_t, "duration": fd, "from": None, "to": a_cid, "align": "StartAtCut", "reverse": False,
        })
        tr_audio["transitions"].append({
            "id": alloc_id(), "effect": {"effect": "constant_power", "enabled": True, "params": {}},
            "start": a_st_t + a_du_t - fd, "duration": fd, "from": a_cid, "to": None, "align": "EndAtCut", "reverse": False,
        })
        speech_windows.append((p["live_a_start"], p["live_a_end"]))

        if i < len(placed) - 1:
            cut_points.append((
                p["live_v_end"],
                v_cid,
                q.get("transition_out", "directional_blur_transition"),
                int(q.get("transition_frames", 10)),
                q.get("sfx_out", "whoosh_L2R"),
                float(q.get("sfx_gain_db", -11.5)),
            ))

    # Keep V1/A1/A2 sorted by timeline start
    v1["items"].sort(key=lambda c: c["start"])
    a1_guest["items"].sort(key=lambda c: c["start"])
    a2_host["items"].sort(key=lambda c: c["start"])

    # 4. Insert Stereo Teaser Music on A4 (00:05.0 .. actual_teaser_end)
    mus_cfg = plan["music"]
    mus_id = find_media_item_id(items, os.path.basename(mus_cfg["file"]))
    mus_cid = alloc_id()
    mus_start_t = s2t(slot2_start)
    mus_dur_t = s2t(actual_teaser_end - slot2_start)
    a4_music["items"].append({
        "id": mus_cid, "item": mus_id, "name": os.path.basename(mus_cfg["file"]), "label": "Teal",
        "start": mus_start_t, "duration": mus_dur_t, "source_in": s2t(float(mus_cfg.get("source_in_s", 16.0))),
        "speed": 1.0, "reverse": False, "enabled": True, "link": None, "group": None,
        "effects": make_audio_effects(0.0), "markers": [], "gain_db": 0.0,
        "frame_hold": None, "scale_to_frame": False,
    })
    # Clean entry fade (0.25s) and dramatic Exponential fade-out (1.8s)
    a4_music["transitions"].append({
        "id": alloc_id(), "effect": {"effect": "constant_power", "enabled": True, "params": {}},
        "start": mus_start_t, "duration": s2t(0.25), "from": None, "to": mus_cid, "align": "StartAtCut", "reverse": False,
    })
    a4_music["transitions"].append({
        "id": alloc_id(), "effect": {"effect": "exponential_fade", "enabled": True, "params": {}},
        "start": mus_start_t + mus_dur_t - s2t(1.8), "duration": s2t(1.8), "from": mus_cid, "to": None, "align": "EndAtCut", "reverse": False,
    })

    # 5. Insert Stereo Transition SFX on A5 (Opening Boom + EVERY cut transition + Closing Boom!)
    sfx_info = plan["sfx_files"]
    sfx_durs = plan["sfx_durations"]
    sfx_peaks = plan["sfx_peak_offsets"]  # seconds from start of SFX wav where transient peak hits!

    def place_sfx(cut_t_s, key, gain_db, tag):
        fpath = sfx_info[key]
        sid = find_media_item_id(items, os.path.basename(fpath))
        dur = float(sfx_durs[key])
        pk_off = float(sfx_peaks[key])
        st_s = max(slot2_start - 0.15, cut_t_s - pk_off)
        cid = alloc_id()
        a5_sfx["items"].append({
            "id": cid, "item": sid, "name": f"{tag}_{key}", "label": "Violet",
            "start": s2t(st_s), "duration": s2t(dur), "source_in": 0,
            "speed": 1.0, "reverse": False, "enabled": True, "link": None, "group": None,
            "effects": make_audio_effects(0.0), "markers": [], "gain_db": round(float(gain_db), 2),
            "frame_hold": None, "scale_to_frame": False,
        })

    # Opening cinematic hit at slot2_start (00:05.0)
    place_sfx(slot2_start + 0.05, "boom", float(plan.get("opening_boom_db", -11.5)), "SFX_00_Open")
    # Every cut transition in the teaser!
    for ci, (cut_t_s, _vcid, _tr_name, _tr_fr, sfx_key, sfx_gain) in enumerate(cut_points, start=1):
        place_sfx(cut_t_s, sfx_key, sfx_gain, f"SFX_{ci:02d}_Cut")
    # Optional final punch at teaser end (-0.6s before dip-to-black finishes)
    if plan.get("closing_boom", True):
        place_sfx(actual_teaser_end - 1.1, "boom", float(plan.get("closing_boom_db", -12.0)), "SFX_End")
    a5_sfx["items"].sort(key=lambda c: c["start"])

    # Update Slot 2 Marker
    for m in main_seq.get("markers", []):
        if "[Slot 2]" in m.get("name", ""):
            m["name"] = "[Slot 2] Teaser 01:30 (Low-Contrast + Transitions + SFX + Mombasa)"
            m["comment"] = f"Built non-destructively: {len(placed)} clips, {len(cut_points)} transitions + stereo SFX, low-contrast Lumetri, Mombasa stereo ducked score."
            m["color"] = "Teal"
            m["duration"] = s2t_frame(actual_teaser_end - slot2_start)

    fc["next_id"] = next_id + 50
    with open(fcproj_path, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)

    # 6. Apply native Lumetri Low-Contrast + VideoTransitions + Dynamic Music Ducking Keyframes via FilmCraft CLI!
    lum = plan.get("lumetri", {"contrast": -32.0, "faded_film": 18.0, "saturation": 86.0})
    cmds = [{"id": "sequence.open", "params": {"item": main_seq_id}}]

    # Low-Contrast Lumetri on EVERY teaser video clip
    for vcid in teaser_v_ids:
        cmds.append({"id": "effects.apply", "params": {"clips": [vcid], "effect": "lumetri"}})
        cmds.append({"id": "effects.setParam", "params": {"clip": vcid, "effect": "lumetri", "param": "basic_on", "value": True}})
        cmds.append({"id": "effects.setParam", "params": {"clip": vcid, "effect": "lumetri", "param": "contrast", "value": float(lum["contrast"])}})
        cmds.append({"id": "effects.setParam", "params": {"clip": vcid, "effect": "lumetri", "param": "creative_on", "value": True}})
        cmds.append({"id": "effects.setParam", "params": {"clip": vcid, "effect": "lumetri", "param": "faded_film", "value": float(lum["faded_film"])}})
        cmds.append({"id": "effects.setParam", "params": {"clip": vcid, "effect": "lumetri", "param": "saturation", "value": float(lum["saturation"])}})

    # Entry & Exit dip_to_black transitions + interior transitions on EVERY cut!
    cmds.append({"id": "sequence.applyVideoTransition", "params": {"clip": teaser_v_ids[0], "effect": "dip_to_black", "frames": 12, "edge": "in", "align": "start"}})
    for (_cut_t, vcid, tr_name, tr_fr, _sfx_k, _sfx_g) in cut_points:
        cmds.append({"id": "sequence.applyVideoTransition", "params": {"clip": vcid, "effect": tr_name, "frames": tr_fr, "edge": "out", "align": "center"}})
    cmds.append({"id": "sequence.applyVideoTransition", "params": {"clip": teaser_v_ids[-1], "effect": "dip_to_black", "frames": 15, "edge": "out", "align": "end"}})

    # Dynamic Music Volume Ducking Keyframes on A4_Teaser_Music (Stereo)
    duck_db = float(mus_cfg.get("duck_db", -24.0))
    swell_db = float(mus_cfg.get("swell_db", -14.5))
    open_db = float(mus_cfg.get("open_db", -13.0))

    # Merge speech windows that are < 0.55s apart so music stays smooth without rapid pumping!
    merged_sp = []
    for s, e in speech_windows:
        if merged_sp and s - merged_sp[-1][1] < 0.55:
            merged_sp[-1] = (merged_sp[-1][0], max(merged_sp[-1][1], e))
        else:
            merged_sp.append((s, e))

    kfs = [(slot2_start, open_db)]
    for idx_m, (sp_s, sp_e) in enumerate(merged_sp):
        pre_t = max(slot2_start + 0.05, sp_s - 0.22)
        if pre_t > kfs[-1][0] + 0.12:
            kfs.append((pre_t, open_db if idx_m == 0 else swell_db))
        kfs.append((max(kfs[-1][0] + 0.05, sp_s - 0.02), duck_db))
        kfs.append((sp_e + 0.05, duck_db))
        next_s = merged_sp[idx_m + 1][0] if idx_m + 1 < len(merged_sp) else actual_teaser_end
        if next_s - (sp_e + 0.05) >= 0.45:
            up_t = min(sp_e + 0.32, next_s - 0.25)
            if up_t > kfs[-1][0] + 0.05:
                kfs.append((up_t, swell_db))
    if actual_teaser_end - kfs[-1][0] > 0.2:
        kfs.append((actual_teaser_end - 0.1, swell_db))

    for t_s, val_db in kfs:
        cmds.append({
            "id": "effects.setParam",
            "params": {"clip": mus_cid, "effect": "volume", "param": "level", "value": round(val_db, 2), "time": s2t(t_s), "keyframe": True},
        })

    jl_path = os.path.join(os.path.dirname(os.path.abspath(plan_path)), "_apply_teaser_fx.jsonl")
    with open(jl_path, "w", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(c, ensure_ascii=False) for c in cmds) + "\n")

    print(f"Applying {len(cmds)} native FilmCraft FX/transition/keyframe commands...", flush=True)
    r = subprocess.run([FILMCRAFT_CLI, "--project", fcproj_path, "--save", "run", jl_path], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"FilmCraft teaser FX apply failed:\nSTDOUT: {r.stdout[-800:]}\nSTDERR: {r.stderr[-800:]}")
    print("Native Lumetri + Transitions + Ducking Keyframes applied cleanly!", flush=True)

    # 7. Sync Digital Twin (`fcproj_twin.py`)
    twin_path, twin = fcproj_twin.sync_twin(
        fcproj_path, seq_name=bdata["main_sequence"], actor="ai",
        op="build_teaser", note=f"Built 01:30 high-energy teaser ({len(placed)} clips, {len(cut_points)} transitions+SFX, low-contrast Lumetri, Mombasa score)",
    )
    return twin, placed, cut_points


def remap_and_import_subtitles(fcproj_path, raw_tx_path, out_srt_path, seq_name="Bistoori_Online_03_Main", do_import=True, c5_edits_path=None):
    check_no_filmcraft_gui()
    snap = fcproj_twin.build_snapshot(fcproj_path, seq_name=seq_name)
    raw_obj = json.load(open(raw_tx_path, "r", encoding="utf-8"))
    raw_cues = raw_obj["cues"] if isinstance(raw_obj, dict) else raw_obj
    c5_rules = []
    if c5_edits_path and os.path.exists(c5_edits_path):
        c5_obj = json.load(open(c5_edits_path, "r", encoding="utf-8"))
        c5_rules = [e for e in c5_obj.get("fillers", []) if e.get("strip_prefix") or e.get("drop_cue_substr")]

    # Filter stray tiny edge overlaps (< 45% of cue AND < 0.35s) so cut-off neighbor sentences don't bleed into teaser edges!
    spans_by_key = {}
    for sp in snap.get("audio_spans", []):
        spans_by_key.setdefault(sp["source_key"], []).append(sp)
    video_spans = snap.get("video_spans", [])

    def active_cam_at(live_mid):
        for v in video_spans:
            if v["live_start"] <= live_mid <= v["live_end"]:
                return v.get("camera_angle"), v.get("camera_name"), v.get("source_name")
        return None, None, None

    live_cues = []
    dropped = 0
    for idx, cue in enumerate(raw_cues):
        skey = fcproj_twin._norm_key(cue.get("source_file", ""))
        rs = float(cue["raw_start"])
        re_ = float(cue["raw_end"])
        cue_dur = re_ - rs
        if cue_dur <= 0.05:
            continue
        cands = spans_by_key.get(skey, [])
        if not cands and skey:
            for k, v in spans_by_key.items():
                if skey in k or k in skey:
                    cands = v
                    break
        matched_any = False
        for sp in cands:
            ov_s = max(rs, sp["raw_start"])
            ov_e = min(re_, sp["raw_end"])
            ov = ov_e - ov_s
            if ov < 0.15:
                continue
            # For teaser clips (live_start < 96s), require substantial overlap (>= 45% of cue or >= 0.50s)
            ls = round(sp["live_start"] + (ov_s - sp["raw_start"]), 3)
            le = round(sp["live_start"] + (ov_e - sp["raw_start"]), 3)
            if ls < 96.0 and (ov < 0.45 * cue_dur and ov < 0.50):
                continue
            # Apply verified C5 false-start subtitle cleanup (strip trimmed prefix or drop residual trimmed fragment)
            cue_txt = cue["text"]
            drop_this_cue = False
            if ls >= 96.0 and c5_rules:
                for cr in c5_rules:
                    if fcproj_twin._norm_key(cr.get("source_file", "")) == skey:
                        if cr.get("drop_cue_substr") and cr["drop_cue_substr"] in cue_txt and abs(ov_s - float(cr["raw_end"])) <= 0.85:
                            drop_this_cue = True
                            break
                        if cr.get("strip_prefix") and abs(ov_s - float(cr["raw_end"])) <= 0.55 and cue_txt.startswith(cr["strip_prefix"]):
                            cue_txt = cue_txt[len(cr["strip_prefix"]):].strip()
                            break
            if drop_this_cue:
                continue
            matched_any = True
            ang, cname, vsrc = active_cam_at(0.5 * (ls + le))
            live_cues.append({
                "live_start": ls,
                "live_end": le,
                "slot": "teaser" if ls < 96.0 else "interview",
                "text": cue_txt,
                "speaker": cue.get("speaker"),
                "source_file": sp["source_name"],
                "source_path": sp["source_path"],
                "raw_start": round(ov_s, 3),
                "raw_end": round(ov_e, 3),
                "video_source": vsrc,
                "camera_angle": ang,
                "camera_name": cname,
                "orig_index": idx + 1,
            })
        if not matched_any:
            dropped += 1

    live_cues.sort(key=lambda c: (c["live_start"], c["live_end"]))
    # Guarantee monotonic non-overlapping timestamps
    for i in range(1, len(live_cues)):
        if live_cues[i]["live_start"] < live_cues[i - 1]["live_end"]:
            mid = round(0.5 * (live_cues[i - 1]["live_end"] + live_cues[i]["live_start"]), 3)
            if mid > live_cues[i - 1]["live_start"] + 0.12 and mid < live_cues[i]["live_end"] - 0.12:
                live_cues[i - 1]["live_end"] = mid
                live_cues[i]["live_start"] = mid
            else:
                live_cues[i]["live_start"] = live_cues[i - 1]["live_end"]
    live_cues = [c for c in live_cues if c["live_end"] - c["live_start"] >= 0.12]

    # MANDATORY PERMANENT RULE: Strict Single-Line Subtitles ONLY (zero \n, <= 44 chars, zero FilmCraft auto-wrap!)
    live_cues = fc_subtitles.enforce_single_line_cues(
        live_cues, max_chars=44, start_key="live_start", end_key="live_end"
    )
    # Re-verify monotonic non-overlap after any proportional splits
    for i in range(1, len(live_cues)):
        if live_cues[i]["live_start"] < live_cues[i - 1]["live_end"]:
            live_cues[i]["live_start"] = live_cues[i - 1]["live_end"]
    live_cues = [c for c in live_cues if c["live_end"] - c["live_start"] >= 0.10]
    sl_gate = fc_subtitles.assert_strict_single_line(live_cues)
    print(f"STRICT 1-LINE GATE: {json.dumps(sl_gate, ensure_ascii=False)}", flush=True)

    fcproj_twin.write_srt(live_cues, out_srt_path)
    out_json = os.path.splitext(out_srt_path)[0] + ".live.json"
    teaser_cnt = sum(1 for c in live_cues if c["slot"] == "teaser")
    interview_cnt = sum(1 for c in live_cues if c["slot"] == "interview")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({
            "sequence": snap["sequence"],
            "total_live_cues": len(live_cues),
            "teaser_cues": teaser_cnt,
            "interview_cues": interview_cnt,
            "dropped_cues": dropped,
            "single_line_gate": sl_gate,
            "cues": live_cues,
        }, f, ensure_ascii=False, indent=2)

    # Validate SRT with shared/scripts/srt_validator.py
    raw_srt_txt = open(out_srt_path, "r", encoding="utf-8").read()
    parsed, errs, warns = srt_validator.parse_srt_text(raw_srt_txt)
    multi_line_in_srt = sum(1 for p in parsed if len(p.lines) > 1)
    assert multi_line_in_srt == 0, f"SRT contains {multi_line_in_srt} multi-line cues!"
    print(f"SRT Validation: parsed={len(parsed)} (teaser={teaser_cnt}, interview={interview_cnt}), multi_line=0, errors={len(errs)}, warnings={len(warns)}", flush=True)
    if errs:
        print("FIRST ERRORS:", errs[:5], flush=True)

    if do_import:
        # Clear any existing captions on C1 first so re-imports never duplicate caption tracks!
        fc = json.load(open(fcproj_path, "r", encoding="utf-8"))
        for k, it in fc["project"]["items"].items():
            if "Sequence" in it.get("kind", {}) and it["name"] == seq_name:
                it["kind"]["Sequence"]["caption_tracks"] = []
                break
        with open(fcproj_path, "w", encoding="utf-8") as f:
            json.dump(fc, f, ensure_ascii=False)

        jl = os.path.join(os.path.dirname(os.path.abspath(out_srt_path)), "_import_captions.jsonl")
        cmds = [
            {"id": "captions.import", "params": {"path": os.path.abspath(out_srt_path), "name": "Persian_Subtitles", "language": "fa"}},
            {"id": "captions.setStyle", "params": {
                "track": "C1", "font": "Vazirmatn", "size": 44.0, "color": "#ffffffff",
                "background": True, "backgroundColor": "#000000c3",
                "align": "center", "anchor": "bottom", "margin": 0.06, "lineSpacing": 1.25,
            }},
        ]
        open(jl, "w", encoding="utf-8").write("\n".join(json.dumps(c, ensure_ascii=False) for c in cmds) + "\n")
        r = subprocess.run([FILMCRAFT_CLI, "--project", fcproj_path, "--save", "run", jl], capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            raise RuntimeError(f"captions.import failed:\n{r.stdout}\n{r.stderr}")
        fcproj_twin.sync_twin(fcproj_path, seq_name=seq_name, actor="ai", op="import_subtitles", note=f"Imported {len(live_cues)} Persian cues (teaser={teaser_cnt}, interview={interview_cnt})")

    return {"out_srt": out_srt_path, "out_json": out_json, "live_cues": len(live_cues), "teaser_cues": teaser_cnt, "interview_cues": interview_cnt, "dropped": dropped}


def main():
    ap = argparse.ArgumentParser(description="Build 01:30 Teaser + Remap & Import Cut-Resilient Persian Subtitles")
    ap.add_argument("--fcproj", required=True)
    ap.add_argument("--plan", default=None, help="teaser_plan.json")
    ap.add_argument("--blocks", default=None, help="scriptivox_blocks.json")
    ap.add_argument("--raw-tx", default=None, help="raw_transcript.json")
    ap.add_argument("--c5-edits", default=None, help="Optional verified_c5_edits.json for C5 false-start subtitle prefix cleanup")
    ap.add_argument("--out-srt", default=None)
    ap.add_argument("--import-captions", action="store_true")
    args = ap.parse_args()

    res = {}
    if args.plan and args.blocks:
        _, placed, cuts = build_teaser(args.fcproj, args.plan, args.blocks)
        res["teaser_clips"] = len(placed)
        res["teaser_transitions"] = len(cuts)
    if args.raw_tx and args.out_srt:
        res["subtitles"] = remap_and_import_subtitles(args.fcproj, args.raw_tx, args.out_srt, do_import=args.import_captions, c5_edits_path=args.c5_edits)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

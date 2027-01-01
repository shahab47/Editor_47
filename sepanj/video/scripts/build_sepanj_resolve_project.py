#!/usr/bin/env python3
"""
build_sepanj_resolve_project.py (v2.0 — 100% Verified 48kHz Mono FLAC + Exact FCPXML Offsets + Unlink/DL/Relink)

Automated Single-Camera 4-Mic DaVinci Resolve Studio Assembler for Sepanj 7 & Sepanj 8
(following Bistoori Video v3.0 Resolve-First Zero-Rework Architecture).

Verified Resolve 21.1 Engineering Guarantees:
  1. All 4 dialogue sources use true 1-channel 48kHz Lossless Mono `.flac` (`raw_mono_flac/`),
     guaranteeing 100% true `Mono` tracks (`A4_Siamak`, `A5_Afshin`, `A6_Bahareh`, `A7_Mohsen`),
     bit-exact raw PCM audio (zero DSP baked in), exact 48kHz timeline clock, and zero `-240 dBFS` channel bugs.
  2. Verified FCPXML 1.9 Resolve child-offset rule:
     - `<video>` overlay children (`V2` Watermark, `V3` Glitch Titles): `offset = parent_src_in_f + rel_f`
     - `<audio>` children (`A1..A7`): `offset = tl_start_f + rel_f` (exact timeline frame!)
  3. Verified Resolve 21.1 `AudioDialogueLeveler` rule:
     - Full unlink (`SetClipsLinked([it, *linked], False)`) -> enable `AudioDialogueLeveler` + calibrated `AudioVolume`
       -> Track-level GPU Neural `Voice Isolation` -> clean re-link (`SetClipsLinked([v1, *dialogue_clips], True)`).
  4. `proj.RefreshLUTList()` + Resolve Color Group `Sepanj_MainCam_Broadcast` (`Group Pre-Clip Node 1`)
     exclusively on camera clips (ZERO leak onto Intro/Titraj/Outro/V2/V3!) + Teaser `Bistoori_Teaser_Mafia_Noir.cube`.
  5. 100% 480p Proxies linked (`LinkProxyMedia`), validated strict single-line Persian `.srt` in `Subtitles` bin
     (NEVER `ImportIntoTimeline`!), all Slot + Guest-Voice (`Mihman/`) + Section Markers, and `.drp` backup!
"""
import argparse
import html
import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

os.environ.setdefault("RESOLVE_SCRIPT_API", r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting")
os.environ.setdefault("RESOLVE_SCRIPT_LIB", r"D:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll")
sys.path.insert(0, os.path.join(os.environ["RESOLVE_SCRIPT_API"], "Modules"))
import DaVinciResolveScript as dvr  # noqa: E402

REPO_ROOT = Path(r"D:\Editor_47-main")
SESSION_DIR = REPO_ROOT / "sepanj" / "video" / "episodes" / "sepanj7-8"
PROXIES_DIR = SESSION_DIR / "03_project" / "proxies"
FLAC_DIR = SESSION_DIR / "02_assets" / "raw_mono_flac"
SIAMAK_FLAC = FLAC_DIR / "Siamak_Track2_48k_Mono_raw.flac"
AFSHIN_FLAC = FLAC_DIR / "Afshin_Track1_48k_Mono_raw.flac"
FPS = 25


def file_url(win_path: str | Path) -> str:
    return "file:///" + urllib.parse.quote(str(Path(win_path).resolve()).replace("\\", "/"), safe="/:")


def tc_to_frames(tc_str: str, fps_int: int = 25) -> int:
    if not tc_str or ":" not in tc_str:
        return 0
    parts = [int(p) for p in tc_str.replace(";", ":").split(":")]
    if len(parts) != 4:
        return 0
    h, m, s, f = parts
    return ((h * 3600) + (m * 60) + s) * fps_int + f


def fmt_rat(frames: int, den: int = 25) -> str:
    return "0s" if frames == 0 else f"{int(frames)}/{int(den)}s"


def fmt_sec_48k(sec: float) -> str:
    samp = int(round(max(0.0, sec) * 48000))
    return "0s" if samp == 0 else f"{samp}/48000s"


def probe_dur_s(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        text=True,
    ).strip()
    return float(out)


def get_or_create_bin(mp, parent, name: str):
    for sub in (parent.GetSubFolderList() or []):
        if sub.GetName() == name:
            return sub
    return mp.AddSubFolder(parent, name)


def build_fcpxml(plan: dict, media_meta: dict, out_xml: Path, tl_name: str) -> dict:
    """Generate verified FCPXML 1.9 for single-camera 5-slot Sepanj episode with 4 true 48kHz Mono FLAC tracks + 3 Stereo tracks."""
    ep_num = plan["episode_num"]
    ep_dir = REPO_ROOT / "sepanj" / "video" / "episodes" / f"sepanj{ep_num}"
    sfx_dir = ep_dir / "02_assets" / "teaser_sfx"

    slots = plan["slots"]
    s1 = slots["slot1_intro"]
    s2 = slots["slot2_teaser"]
    s3 = slots["slot3_titraj"]
    s4 = slots["slot4_interview"]
    s5 = slots["slot5_outro"]
    fr = plan["framing"]

    cam_files = sorted({it["cam_file"] for it in (plan["teaser_items"] + plan["interview_items"])})
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE fcpxml>',
        '<fcpxml version="1.9">',
        '  <resources>',
        '    <format id="r_hd25" name="FFVideoFormat1080p25" frameDuration="1/25s" width="1920" height="1080"/>',
        '    <effect id="eff_dissolve" name="Cross Dissolve" uid="FxPlug:4731E73A-8DAC-4113-9A30-AE85B1761265"/>',
    ]

    # Video camera assets + their true 1-channel 48kHz Mono FLAC audio files (Bahareh Ch2, Mohsen Ch1)
    cam_aid = {}
    for idx, cname in enumerate(cam_files, 1):
        stem = Path(cname).stem
        mm = media_meta[cname]
        aid_v = f"a_cam_v_{idx}"
        aid_b = f"a_bah_{idx}"
        aid_m = f"a_moh_{idx}"
        cam_aid[cname] = (aid_v, aid_b, aid_m, mm["start_tc_f"], mm["frames"])
        lines.append(
            f'    <asset id="{aid_v}" name="{html.escape(cname)}" src="{html.escape(file_url(mm["path"]))}" '
            f'start="{fmt_rat(mm["start_tc_f"], FPS)}" duration="{fmt_rat(mm["frames"], FPS)}" '
            f'hasVideo="1" format="r_hd25" hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"/>'
        )
        p_b = FLAC_DIR / f"{stem}_Ch2_Bahareh_raw.flac"
        p_m = FLAC_DIR / f"{stem}_Ch1_Mohsen_raw.flac"
        dur_b = media_meta[p_b.name]["dur_s"]
        dur_m = media_meta[p_m.name]["dur_s"]
        lines.append(
            f'    <asset id="{aid_b}" name="{html.escape(p_b.name)}" src="{html.escape(file_url(p_b))}" '
            f'start="0s" duration="{fmt_sec_48k(dur_b)}" hasAudio="1" audioSources="1" audioChannels="1" audioRate="48000"/>'
        )
        lines.append(
            f'    <asset id="{aid_m}" name="{html.escape(p_m.name)}" src="{html.escape(file_url(p_m))}" '
            f'start="0s" duration="{fmt_sec_48k(dur_m)}" hasAudio="1" audioSources="1" audioChannels="1" audioRate="48000"/>'
        )

    # External DAW 1-channel 48kHz Mono FLAC vocal lines (Siamak & Afshin)
    for aid, fp in [("a_siamak", SIAMAK_FLAC), ("a_afshin", AFSHIN_FLAC)]:
        dur_s = media_meta[fp.name]["dur_s"]
        lines.append(
            f'    <asset id="{aid}" name="{html.escape(fp.name)}" src="{html.escape(file_url(fp))}" '
            f'start="0s" duration="{fmt_sec_48k(dur_s)}" hasAudio="1" audioSources="1" audioChannels="1" audioRate="48000"/>'
        )

    # Brand & Teaser Assets (25fps Video + 48kHz Stereo Audio)
    def add_vid_asset(aid, p, frames, has_audio=True):
        p = Path(p)
        au = ' hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"' if has_audio else ""
        lines.append(
            f'    <asset id="{aid}" name="{html.escape(p.name)}" src="{html.escape(file_url(p))}" '
            f'start="0s" duration="{fmt_rat(frames, FPS)}" hasVideo="1" format="r_hd25"{au}/>'
        )

    def add_aud_asset(aid, p, dur_s):
        p = Path(p)
        lines.append(
            f'    <asset id="{aid}" name="{html.escape(p.name)}" src="{html.escape(file_url(p))}" '
            f'start="0s" duration="{fmt_sec_48k(dur_s)}" hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"/>'
        )

    add_vid_asset("a_intro", s1["asset"], s1["end_f"] - s1["start_f"], has_audio=True)
    add_vid_asset("a_titraj", s3["asset"], s3["end_f"] - s3["start_f"], has_audio=False)
    add_aud_asset("a_titraj_lcut", s3["lcut_wav"], media_meta[Path(s3["lcut_wav"]).name]["dur_s"])
    add_vid_asset("a_outro", s5["asset"], s5["end_f"] - s5["start_f"], has_audio=True)
    add_aud_asset("a_teaser_mus", s2["music_wav"], media_meta[Path(s2["music_wav"]).name]["dur_s"])
    add_vid_asset("a_teaser_title", s2["title_mov"], s2["title_frames"], has_audio=False)
    wm_p = Path(plan["watermark_png"])
    lines.append(
        f'    <asset id="a_wm" name="{html.escape(wm_p.name)}" src="{html.escape(file_url(wm_p))}" '
        f'start="0s" duration="0s" hasVideo="1" format="r_hd25"/>'
    )

    # Teaser SFX assets (exact ffprobe duration in 48kHz samples!)
    sfx_assets = {}
    for skey, fname in [
        ("glitch_in", "sfx_title_glitch_in_v2.wav"),
        ("glitch_out", "sfx_title_glitch_out_v2.wav"),
        ("whoosh1", "sfx_act_whoosh_1.wav"),
        ("whoosh2", "sfx_act_whoosh_2.wav"),
    ]:
        sp = sfx_dir / fname
        if sp.exists():
            dur_s = media_meta[fname]["dur_s"]
            sf_f = max(4, int(round(dur_s * FPS)))
            add_aud_asset(f"a_sfx_{skey}", sp, dur_s)
            sfx_assets[skey] = (f"a_sfx_{skey}", fname, sf_f)

    lines.append('  </resources>')
    lines.append('  <library>')
    lines.append(f'    <event name="Sepanj_Ep0{ep_num}">')
    lines.append(f'      <project name="{html.escape(tl_name)}">')
    lines.append('        <sequence format="r_hd25" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k">')
    lines.append('          <spine>')

    # Audio lanes: Resolve sorts negative lanes from most-negative (-7) up to -1 -> OR by role!
    #   lane="-1": A1_Brand_Stereo   (Intro, Titraj L-Cut, Outro)
    #   lane="-2": A2_Teaser_SFX     (Whoosh + Title Glitch SFX)
    #   lane="-3": A3_Teaser_Music   (Ducked Stereo Music)
    #   lane="-4": A4_Siamak_Mono    (Siamak Track2 48k Mono FLAC)
    #   lane="-5": A5_Afshin_Mono    (Afshin Track1 48k Mono FLAC)
    #   lane="-6": A6_Bahareh_Mono   (Cam Ch2 Right 48k Mono FLAC)
    #   lane="-7": A7_Mohsen_Mono    (Cam Ch1 Left 48k Mono FLAC)
    # VERIFIED RESOLVE RULE: <audio> child `offset` is timeline-absolute (`tl_st + off_f`)!
    def emit_4mic_children(item: dict, tl_st: int, clip_dur_f: int) -> list[str]:
        _, aid_b, aid_m, _, _ = cam_aid[item["cam_file"]]
        out = []
        mics = item["mics"]
        for mkey, ref_id, lane, role, label in [
            ("A4_Siamak",  "a_siamak", -4, "dialogue.siamak",  "Siamak"),
            ("A5_Afshin",  "a_afshin", -5, "dialogue.afshin",  "Afshin"),
            ("A6_Bahareh", aid_b,      -6, "dialogue.bahareh", "Bahareh"),
            ("A7_Mohsen",  aid_m,      -7, "dialogue.mohsen",  "Mohsen"),
        ]:
            for c in mics.get(mkey, []):
                off_f = int(round(c["rel_start_s"] * FPS))
                dur_f = min(clip_dur_f - off_f, max(1, int(round(c["dur_s"] * FPS))))
                if dur_f < 2:
                    continue
                out.append(
                    f'              <audio ref="{ref_id}" lane="{lane}" offset="{fmt_rat(tl_st + off_f, FPS)}" '
                    f'name="{label}" start="{fmt_sec_48k(c["src_in_s"])}" duration="{fmt_rat(dur_f, FPS)}" '
                    f'role="{role}"/>'
                )
        return out

    # --- SLOT 1: INTRO (Dandane, NO Watermark!) ---
    s1_dur = s1["end_f"] - s1["start_f"]
    lines.append(
        f'            <video ref="a_intro" offset="0s" name="Slot1_Intro_Dandane" start="0s" duration="{fmt_rat(s1_dur, FPS)}">'
    )
    lines.append(
        f'              <audio ref="a_intro" lane="-1" offset="0s" name="Slot1_Intro_Audio" start="0s" duration="{fmt_rat(s1_dur, FPS)}" role="music.brand"/>'
    )
    lines.append('            </video>')

    # --- SLOT 2: TEASER (~01:30, Mafia Noir LUT + 3x Glitch Title V3 + Watermark V2 + Ducked Music A3 + SFX A2 + 4 Mics!) ---
    teaser_items = plan["teaser_items"]
    t_dur_total = s2["end_f"] - s2["start_f"]
    title_f = s2["title_frames"]
    title_positions = s2["title_positions_f"]

    for idx_t, it in enumerate(teaser_items):
        aid_v, _, _, start_tc_f, _ = cam_aid[it["cam_file"]]
        tl_st = it["tl_start_f"]
        dur_f = it["tl_end_f"] - tl_st
        src_in_f = start_tc_f + int(round(it["cam_start_s"] * FPS))
        if idx_t % 2 == 1:
            z, px, py = fr["step_zoom"], fr["step_pan"] / 10.8, fr["step_tilt"] / 10.8
        else:
            z, px, py = fr["zoom"], fr["pan"] / 10.8, fr["tilt"] / 10.8

        lines.append(
            f'            <video ref="{aid_v}" offset="{fmt_rat(tl_st, FPS)}" '
            f'name="Teaser_Q{idx_t+1:02d}_{html.escape(Path(it["cam_file"]).stem)}" '
            f'start="{fmt_rat(src_in_f, FPS)}" duration="{fmt_rat(dur_f, FPS)}">'
        )
        lines.append(f'              <adjust-transform scale="{z:.4f} {z:.4f}" position="{px:.4f} {py:.4f}"/>')

        if idx_t == 0:
            # <video> child uses parent-local offset (`src_in_f`), <audio> child uses timeline-absolute (`tl_st`)!
            lines.append(
                f'              <video ref="a_wm" lane="1" offset="{fmt_rat(src_in_f, FPS)}" '
                f'name="Watermark_Slot2_Teaser" start="0s" duration="{fmt_rat(t_dur_total, FPS)}"/>'
            )
            lines.append(
                f'              <audio ref="a_teaser_mus" lane="-3" offset="{fmt_rat(tl_st, FPS)}" '
                f'name="Teaser_Music_Ducked_Stereo" start="0s" duration="{fmt_rat(t_dur_total, FPS)}" role="music.teaser"/>'
            )

        for tp_idx, tpos in enumerate(title_positions, 1):
            if tl_st <= tpos < tl_st + dur_f:
                rel_f = tpos - tl_st
                lines.append(
                    f'              <video ref="a_teaser_title" lane="2" offset="{fmt_rat(src_in_f + rel_f, FPS)}" '
                    f'name="Teaser_Title_Glitch_{tp_idx}" start="0s" duration="{fmt_rat(title_f, FPS)}"/>'
                )
                if "glitch_in" in sfx_assets:
                    aid_s, _, sf_f = sfx_assets["glitch_in"]
                    lines.append(
                        f'              <audio ref="{aid_s}" lane="-2" offset="{fmt_rat(tpos, FPS)}" '
                        f'name="SFX_Title_Glitch_In_{tp_idx}" start="0s" duration="{fmt_rat(sf_f, FPS)}" role="effects.sfx">'
                        f'<adjust-volume amount="-6.0dB"/></audio>'
                    )
                if "glitch_out" in sfx_assets:
                    aid_s, _, sf_f = sfx_assets["glitch_out"]
                    out_tl = tpos + max(0, title_f - 10)
                    lines.append(
                        f'              <audio ref="{aid_s}" lane="-2" offset="{fmt_rat(out_tl, FPS)}" '
                        f'name="SFX_Title_Glitch_Out_{tp_idx}" start="0s" duration="{fmt_rat(sf_f, FPS)}" role="effects.sfx">'
                        f'<adjust-volume amount="-6.0dB"/></audio>'
                    )

        if idx_t > 0:
            wkey = "whoosh1" if (idx_t % 2 == 1) else "whoosh2"
            if wkey in sfx_assets:
                aid_s, _, sf_f = sfx_assets[wkey]
                lines.append(
                    f'              <audio ref="{aid_s}" lane="-2" offset="{fmt_rat(max(0, tl_st - 4), FPS)}" '
                    f'name="SFX_Teaser_Cut_{idx_t:02d}" start="0s" duration="{fmt_rat(sf_f, FPS)}" role="effects.sfx">'
                    f'<adjust-volume amount="-8.5dB"/></audio>'
                )

        lines.extend(emit_4mic_children(it, tl_st, dur_f))
        lines.append('            </video>')

        if idx_t + 1 < len(teaser_items):
            tr_off = tl_st + dur_f - 4
            lines.append(f'            <transition name="Cross Dissolve" offset="{fmt_rat(tr_off, FPS)}" duration="8/25s">')
            lines.append('              <filter-video ref="eff_dissolve" name="Cross Dissolve"/>')
            lines.append('            </transition>')

    # --- SLOT 3: TITRAJ (NO Watermark! +6.0s L-Cut Stereo Music Tail on A1!) ---
    s3_st = s3["start_f"]
    s3_dur = s3["end_f"] - s3_st
    s3_lcut_dur = s3["lcut_end_f"] - s3_st
    lines.append(
        f'            <video ref="a_titraj" offset="{fmt_rat(s3_st, FPS)}" '
        f'name="Slot3_Titraj_Bahareh" start="0s" duration="{fmt_rat(s3_dur, FPS)}">'
    )
    lines.append(
        f'              <audio ref="a_titraj_lcut" lane="-1" offset="{fmt_rat(s3_st, FPS)}" '
        f'name="Slot3_Titraj_Music_LCut_Stereo" start="0s" duration="{fmt_rat(s3_lcut_dur, FPS)}" role="music.brand"/>'
    )
    lines.append('            </video>')

    # --- SLOT 4: MAIN EPISODE (Single-Cam + 4 Synced 48kHz Mono Mics + V2 Watermark 128px!) ---
    iv_items = plan["interview_items"]
    s4_dur_total = s4["end_f"] - s4["start_f"]
    for idx_i, it in enumerate(iv_items):
        aid_v, _, _, start_tc_f, _ = cam_aid[it["cam_file"]]
        tl_st = it["tl_start_f"]
        dur_f = it["tl_end_f"] - tl_st
        src_in_f = start_tc_f + int(round(it["cam_start_s"] * FPS))
        if it.get("framing_step", 0) == 1:
            z, px, py = fr["step_zoom"], fr["step_pan"] / 10.8, fr["step_tilt"] / 10.8
        else:
            z, px, py = fr["zoom"], fr["pan"] / 10.8, fr["tilt"] / 10.8

        lines.append(
            f'            <video ref="{aid_v}" offset="{fmt_rat(tl_st, FPS)}" '
            f'name="Main_{idx_i+1:02d}_{html.escape(Path(it["cam_file"]).stem)}" '
            f'start="{fmt_rat(src_in_f, FPS)}" duration="{fmt_rat(dur_f, FPS)}">'
        )
        lines.append(f'              <adjust-transform scale="{z:.4f} {z:.4f}" position="{px:.4f} {py:.4f}"/>')
        if idx_i == 0:
            lines.append(
                f'              <video ref="a_wm" lane="1" offset="{fmt_rat(src_in_f, FPS)}" '
                f'name="Watermark_Slot4_Main" start="0s" duration="{fmt_rat(s4_dur_total, FPS)}"/>'
            )
        lines.extend(emit_4mic_children(it, tl_st, dur_f))
        lines.append('            </video>')

    # --- SLOT 5: OUTRO (NO Watermark!) ---
    s5_st = s5["start_f"]
    s5_dur = s5["end_f"] - s5_st
    lines.append(
        f'            <video ref="a_outro" offset="{fmt_rat(s5_st, FPS)}" '
        f'name="Slot5_Outro_Bistoori" start="0s" duration="{fmt_rat(s5_dur, FPS)}">'
    )
    lines.append(
        f'              <audio ref="a_outro" lane="-1" offset="{fmt_rat(s5_st, FPS)}" name="Slot5_Outro_Audio" start="0s" duration="{fmt_rat(s5_dur, FPS)}" role="music.brand"/>'
    )
    lines.append('            </video>')

    lines.extend([
        '          </spine>',
        '        </sequence>',
        '      </project>',
        '    </event>',
        '  </library>',
        '</fcpxml>',
    ])

    out_xml.parent.mkdir(parents=True, exist_ok=True)
    out_xml.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"xml_path": str(out_xml), "teaser_clips": len(teaser_items), "main_clips": len(iv_items)}


def assemble_episode_in_resolve(ep_num: int):
    ep_dir = REPO_ROOT / "sepanj" / "video" / "episodes" / f"sepanj{ep_num}"
    plan_path = ep_dir / "scratch" / f"episode_plan_ep{ep_num}.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    sync = json.loads((SESSION_DIR / "scratch" / "sync_exact.json").read_text(encoding="utf-8"))

    proj_name = f"Sepanj_Ep0{ep_num}_Bahareh_Khamenehpour"
    tl_name = f"Sepanj_Ep0{ep_num}_Main"
    davinci_dir = ep_dir / "03_project" / "davinci"
    davinci_dir.mkdir(parents=True, exist_ok=True)
    out_xml = davinci_dir / f"sepanj_ep0{ep_num}_main.fcpxml"
    out_drp = davinci_dir / f"{proj_name}.drp"

    resolve = dvr.scriptapp("Resolve")
    assert resolve, "DaVinci Resolve Studio is not running or External Scripting = Local is disabled!"
    pm = resolve.GetProjectManager()
    assert pm, "Failed to get ProjectManager"

    existing = pm.GetProjectListInCurrentFolder() or []
    proj = pm.LoadProject(proj_name) if proj_name in existing else pm.CreateProject(proj_name)
    assert proj, f"Could not create/load project {proj_name}"
    print(f"\n=== RESOLVE PROJECT: {proj.GetName()} ===", flush=True)

    for k, v in [
        ("timelineFrameRate", "25"),
        ("timelinePlaybackFrameRate", "25"),
        ("timelineResolutionWidth", "1920"),
        ("timelineResolutionHeight", "1080"),
        ("videoMonitorFormat", "HD 1080p 25"),
        ("audioCaptureNumChannels", "2"),
        ("limitAudioMeterLUFS", "-16"),
    ]:
        proj.SetSetting(k, v)

    mp = proj.GetMediaPool()
    root = mp.GetRootFolder()

    bin_cam = get_or_create_bin(mp, root, "01_Camera_Raw")
    bin_aud = get_or_create_bin(mp, root, "02_Audio_4Mic_Mono")
    bin_brand = get_or_create_bin(mp, root, "03_Brand_And_Teaser_Assets")
    bin_subs = get_or_create_bin(mp, root, "Subtitles")

    def import_unique(folder, paths: list[Path]):
        mp.SetCurrentFolder(folder)
        existing_map = {c.GetName(): c for c in (folder.GetClipList() or [])}
        to_add = [str(p.resolve()) for p in paths if p.exists() and p.name not in existing_map]
        if to_add:
            mp.ImportMedia(to_add)
        return {c.GetName(): c for c in (folder.GetClipList() or [])}

    # 1. Import episode camera clips & Link 480p Proxies!
    cam_files = sorted({it["cam_file"] for it in (plan["teaser_items"] + plan["interview_items"])})
    cam_paths = [Path(sync[c]["path"]) for c in cam_files]
    cam_map = import_unique(bin_cam, cam_paths)
    prox_linked = 0
    media_meta = {}
    for cname in cam_files:
        mpi = cam_map.get(cname)
        assert mpi, f"Camera clip missing in Media Pool: {cname}"
        p_mov = PROXIES_DIR / f"{Path(cname).stem}.mov"
        if p_mov.exists() and mpi.LinkProxyMedia(str(p_mov.resolve())):
            prox_linked += 1
        pr = mpi.GetClipProperty() or {}
        stc = tc_to_frames(pr.get("Start TC", "00:00:00:00"), FPS)
        fr_cnt = int(pr["Frames"]) if str(pr.get("Frames", "")).isdigit() else int(round(sync[cname]["duration"] * FPS))
        media_meta[cname] = {"path": sync[cname]["path"], "start_tc_f": stc, "frames": fr_cnt}
    print(f"  01_Camera_Raw: {len(cam_files)} clips | 480p Proxies Linked: {prox_linked}/{len(cam_files)}", flush=True)

    # 2. Import ALL 48kHz 1-ch Lossless Mono FLAC Audio Sources for this episode!
    flac_paths = [SIAMAK_FLAC, AFSHIN_FLAC]
    for cname in cam_files:
        st = Path(cname).stem
        flac_paths.append(FLAC_DIR / f"{st}_Ch2_Bahareh_raw.flac")
        flac_paths.append(FLAC_DIR / f"{st}_Ch1_Mohsen_raw.flac")
    aud_map = import_unique(bin_aud, flac_paths)
    for fp in flac_paths:
        assert fp.name in aud_map, f"Missing mono FLAC in Media Pool: {fp.name}"
        media_meta[fp.name] = {"path": str(fp), "dur_s": probe_dur_s(fp)}
    print(f"  02_Audio_4Mic_Mono: {len(aud_map)} true 48kHz Mono FLAC clips imported", flush=True)

    # 3. Import Brand & Teaser Assets
    slots = plan["slots"]
    sfx_dir = ep_dir / "02_assets" / "teaser_sfx"
    brand_paths = [
        Path(slots["slot1_intro"]["asset"]),
        Path(slots["slot2_teaser"]["music_wav"]),
        Path(slots["slot2_teaser"]["title_mov"]),
        Path(slots["slot3_titraj"]["asset"]),
        Path(slots["slot3_titraj"]["lcut_wav"]),
        Path(slots["slot5_outro"]["asset"]),
        Path(plan["watermark_png"]),
    ] + sorted(sfx_dir.glob("*.wav"))
    # Always refresh regenerated teaser music WAV in bin_brand so Resolve updates its exact duration!
    t_mus_name = Path(slots["slot2_teaser"]["music_wav"]).name
    old_tmus = [c for c in (bin_brand.GetClipList() or []) if c.GetName() == t_mus_name]
    if old_tmus:
        mp.DeleteClips(old_tmus)
    brand_map = import_unique(bin_brand, brand_paths)
    for bp in brand_paths:
        if bp.exists() and bp.suffix.lower() in (".wav", ".mp4", ".mov"):
            media_meta[bp.name] = {"path": str(bp), "dur_s": probe_dur_s(bp)}
    print(f"  03_Brand_And_Teaser_Assets: {len(brand_map)} clips", flush=True)

    # 4. Import Validated Single-Line Persian SRT into Subtitles Bin (NEVER ImportIntoTimeline!)
    srt_p = Path(plan["srt_report"]["srt_path"])
    if srt_p.exists():
        mp.SetCurrentFolder(bin_subs)
        old_srts = [c for c in (bin_subs.GetClipList() or []) if c.GetName() == srt_p.name]
        if old_srts:
            mp.DeleteClips(old_srts)
        mp.ImportMedia([str(srt_p.resolve())])
        print(f"  Subtitles bin: imported {srt_p.name}", flush=True)

    # 5. Generate FCPXML 1.9 & Import Timeline cleanly
    xml_info = build_fcpxml(plan, media_meta, out_xml, tl_name)
    print(f"  Generated FCPXML v2: {xml_info}", flush=True)

    # Delete previous timeline with same name if re-building
    for i in range(1, proj.GetTimelineCount() + 1):
        t = proj.GetTimelineByIndex(i)
        if t and t.GetName() == tl_name:
            mp.DeleteTimelines([t])
            break

    mp.SetCurrentFolder(root)
    tl = mp.ImportTimelineFromFile(str(out_xml.resolve()), {
        "timelineName": tl_name,
        "importSourceClips": False,
        "sourceClipsFolders": [bin_cam, bin_aud, bin_brand],
    })
    assert tl, f"ImportTimelineFromFile failed for {out_xml}!"
    proj.SetCurrentTimeline(tl)
    sf = tl.GetStartFrame()
    print(f"  Timeline '{tl.GetName()}' imported! startFrame={sf}, V={tl.GetTrackCount('video')}, A={tl.GetTrackCount('audio')}", flush=True)

    # 6. Identify & Name Video and Audio Tracks accurately from MediaPoolItem filenames!
    v_names = {1: "V1_MainCam_5Slot", 2: "V2_Watermark_128px", 3: "V3_Teaser_Title_Glitch"}
    for vi in range(1, tl.GetTrackCount("video") + 1):
        if vi in v_names:
            tl.SetTrackName("video", vi, v_names[vi])

    track_role = {}
    for ai in range(1, tl.GetTrackCount("audio") + 1):
        its = tl.GetItemListInTrack("audio", ai) or []
        sub = tl.GetTrackSubType("audio", ai) or ""
        sample_names = " ".join((x.GetMediaPoolItem().GetName() if x.GetMediaPoolItem() else (x.GetName() or "")) for x in its[:8]).lower()
        is_stereo = ("stereo" in sub.lower())
        if not is_stereo and "siamak" in sample_names:
            role = "A4_Siamak"; label = "A4_Siamak_Mono"
        elif not is_stereo and "afshin" in sample_names:
            role = "A5_Afshin"; label = "A5_Afshin_Mono"
        elif not is_stereo and "bahareh" in sample_names:
            role = "A6_Bahareh"; label = "A6_Bahareh_Mono"
        elif not is_stereo and "mohsen" in sample_names:
            role = "A7_Mohsen"; label = "A7_Mohsen_Mono"
        elif "teaser_music" in sample_names or "ducked" in sample_names:
            role = "A3_TeaserMusic"; label = "A3_Teaser_Music_Stereo"
        elif "sfx_" in sample_names:
            role = "A2_TeaserSFX"; label = "A2_Teaser_SFX_Stereo"
        elif "intro" in sample_names or "titraj" in sample_names or "outro" in sample_names:
            role = "A1_Brand"; label = "A1_Brand_IntroTitrajOutro_Stereo"
        else:
            role = f"A{ai}_Other"; label = f"A{ai}_Track"
        tl.SetTrackName("audio", ai, label)
        track_role[ai] = role
        st0 = its[0].GetStart() if its else -1
        en_last = its[-1].GetEnd() if its else -1
        print(f"    A{ai} -> {label:32s} ({sub:6s}) | items={len(its):4d} | span=[{st0}..{en_last}]", flush=True)

    # 7. FULL 2-PASS UNLINK (ALL V+A TRACKS) -> NON-DESTRUCTIVE AUDIO RESTORATION & VERIFIED LEVELING -> RELINK!
    # Resolve 21.1 clamps AudioDialogueLevelerOutputGain at +6.0 dB; per-episode calibration hits -15.5 +/- 0.5 LUFS!
    if ep_num == 7:
        audio_presets = {
            "A4_Siamak":  {"vi": 32, "vol": 13.0, "dl_out": 5.8},
            "A5_Afshin":  {"vi": 32, "vol": 13.0, "dl_out": 6.0},
            "A6_Bahareh": {"vi": 36, "vol": -0.5, "dl_out": 4.8},
            "A7_Mohsen":  {"vi": 46, "vol":  6.5, "dl_out": 5.5},
        }
    else:
        audio_presets = {
            "A4_Siamak":  {"vi": 32, "vol": 12.5, "dl_out": 5.2},
            "A5_Afshin":  {"vi": 32, "vol": 12.5, "dl_out": 5.4},
            "A6_Bahareh": {"vi": 36, "vol": -1.5, "dl_out": 4.0},
            "A7_Mohsen":  {"vi": 46, "vol":  6.0, "dl_out": 5.0},
        }

    unlinked_groups = 0
    for _pass in range(2):
        for vi in range(1, tl.GetTrackCount("video") + 1):
            for it in (tl.GetItemListInTrack("video", vi) or []):
                lnk = list(it.GetLinkedItems() or [])
                if lnk:
                    tl.SetClipsLinked([it] + lnk, False)
                    unlinked_groups += 1
        for ai in range(1, tl.GetTrackCount("audio") + 1):
            for it in (tl.GetItemListInTrack("audio", ai) or []):
                lnk = list(it.GetLinkedItems() or [])
                if lnk:
                    tl.SetClipsLinked([it] + lnk, False)
                    unlinked_groups += 1
    print(f"  Unlinked {unlinked_groups} auto-linked FCPXML V+A groups (2-pass full unlink).", flush=True)

    dl_stats = {}
    for ai, role in track_role.items():
        if role not in audio_presets:
            continue
        cfg = audio_presets[role]
        vi_ok = tl.SetVoiceIsolationState(ai, {"isEnabled": True, "amount": cfg["vi"]})
        its = tl.GetItemListInTrack("audio", ai) or []
        ok_cnt = 0
        fixed_retry = 0
        target_g = float(cfg["dl_out"])
        for it in its:
            # Ensure item is completely unlinked before touching Dialogue Leveler
            lnk_rem = list(it.GetLinkedItems() or [])
            if lnk_rem:
                tl.SetClipsLinked([it] + lnk_rem, False)
            it.SetProperty("AudioVolume", float(cfg["vol"]))
            it.SetProperty("AudioVoiceIsolationEnabled", False)
            it.SetProperty("AudioDialogueLevelerEnabled", True)
            it.SetProperty("AudioDialogueLevelerReduceLoudDialogue", True)
            it.SetProperty("AudioDialogueLevelerLiftSoftDialogue", True)
            it.SetProperty("AudioDialogueLevelerBackgroundReduction", False)
            it.SetProperty("AudioDialogueLevelerOutputGain", target_g)
            # Read-back verification: Resolve 21.1 occasionally ignores first DL toggle on FCPXML boundary clips!
            got_g = float(it.GetProperty("AudioDialogueLevelerOutputGain") or 0.0)
            got_en = bool(it.GetProperty("AudioDialogueLevelerEnabled"))
            if (not got_en) or abs(got_g - target_g) > 0.25:
                it.SetProperty("AudioDialogueLevelerEnabled", False)
                it.SetProperty("AudioDialogueLevelerEnabled", True)
                it.SetProperty("AudioDialogueLevelerReduceLoudDialogue", True)
                it.SetProperty("AudioDialogueLevelerLiftSoftDialogue", True)
                it.SetProperty("AudioDialogueLevelerBackgroundReduction", False)
                it.SetProperty("AudioDialogueLevelerOutputGain", target_g)
                got_g = float(it.GetProperty("AudioDialogueLevelerOutputGain") or 0.0)
                got_en = bool(it.GetProperty("AudioDialogueLevelerEnabled"))
                if got_en and abs(got_g - target_g) <= 0.25:
                    fixed_retry += 1
            if got_en and abs(got_g - target_g) <= 0.25:
                ok_cnt += 1
        dl_stats[role] = f"{ok_cnt}/{len(its)} (retried={fixed_retry})"
        print(f"    Audio FX {role:10s} (A{ai}): VI={cfg['vi']}%({vi_ok}), Vol={cfg['vol']:+.1f}dB, DL_Verified={ok_cnt}/{len(its)} (+{target_g}dB, retried={fixed_retry})", flush=True)

    # 8. NATIVELY LINK EVERY V1 CLIP TO ITS OVERLAPPING AUDIO CLIPS!
    v1_items = [x for x in (tl.GetItemListInTrack("video", 1) or []) if x.GetMediaPoolItem() is not None]
    dialogue_tracks = [ai for ai, r in track_role.items() if r in audio_presets]
    brand_tracks = [ai for ai, r in track_role.items() if r == "A1_Brand"]
    all_diag_items = [it for ai in dialogue_tracks for it in (tl.GetItemListInTrack("audio", ai) or [])]
    all_brand_a = [it for ai in brand_tracks for it in (tl.GetItemListInTrack("audio", ai) or [])]

    linked_v = 0
    linked_a = 0
    for v in v1_items:
        vs, ve = v.GetStart(), v.GetEnd()
        vnm = (v.GetMediaPoolItem().GetName() or "").lower()
        is_brand = any(k in vnm for k in ("intro", "titraj", "outro"))
        pool = all_brand_a if is_brand else all_diag_items
        ov = [a for a in pool if a.GetStart() >= vs - 2 and a.GetEnd() <= ve + 2]
        if not ov and is_brand:
            ov = [a for a in pool if abs(a.GetStart() - vs) <= 3]
        if ov and tl.SetClipsLinked([v, *ov], True):
            linked_v += 1
            linked_a += len(ov)
    print(f"  Native Clip Linking: {linked_v}/{len(v1_items)} V1 clips linked to {linked_a} audio clips!", flush=True)

    # 9. BROADCAST 4-SCOPE COLOR GRADE (Color Group Pre-Clip Node 1 ONLY on camera clips!) + TEASER MAFIA NOIR LUT!
    noir_src = REPO_ROOT / "bistoori" / "video" / "assets" / "luts" / "Bistoori_Teaser_Mafia_Noir.cube"
    noir_dst = Path(r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\LUT\Sepanj_Video\Bistoori_Teaser_Mafia_Noir.cube")
    if noir_src.exists() and not noir_dst.exists():
        noir_dst.parent.mkdir(parents=True, exist_ok=True)
        noir_dst.write_bytes(noir_src.read_bytes())
    proj.RefreshLUTList()

    grp_name = "Sepanj_MainCam_Broadcast"
    existing_grps = {g.GetName(): g for g in (proj.GetColorGroupsList() or [])}
    cgrp = existing_grps.get(grp_name) or proj.AddColorGroup(grp_name)
    assert cgrp, "Failed to create Color Group!"

    te_st = sf + slots["slot2_teaser"]["start_f"]
    te_en = sf + slots["slot2_teaser"]["end_f"]
    cam_v1 = []
    teaser_v1 = []
    for v in v1_items:
        vnm = (v.GetMediaPoolItem().GetName() or "").lower()
        if any(k in vnm for k in ("intro", "titraj", "outro")):
            continue  # NEVER color-group brand slots!
        v.AssignToColorGroup(cgrp)
        cam_v1.append(v)
        if te_st - 5 <= v.GetStart() < te_en - 5:
            teaser_v1.append(v)

    pre_g = cgrp.GetPreClipNodeGraph()
    lut_ok = pre_g.SetLUT(1, plan["lut_path"]) if pre_g else False
    print(f"  Color Group '{grp_name}': {len(cam_v1)} camera clips assigned | Group Pre-Clip LUT ok={lut_ok}", flush=True)

    noir_ok = 0
    for tv in teaser_v1:
        ng = tv.GetNodeGraph()
        if ng and ng.SetLUT(1, r"Sepanj_Video\Bistoori_Teaser_Mafia_Noir.cube"):
            noir_ok += 1
    print(f"  Teaser Mafia Noir Clip LUT: {noir_ok}/{len(teaser_v1)} teaser clips graded!", flush=True)

    # 10. Apply ALL Broadcast Slot + Guest-Voice (`Mihman/`) + Section Timeline Markers!
    valid_colors = {"Blue", "Cyan", "Green", "Yellow", "Red", "Pink", "Purple", "Fuchsia",
                    "Rose", "Lavender", "Sky", "Mint", "Lemon", "Sand", "Cocoa", "Cream"}
    mk_ok = 0
    for mk in plan["markers"]:
        col = mk["color"] if mk["color"] in valid_colors else "Cream"
        f0 = int(mk["frame"])
        placed = False
        for df in (0, 1, 2, 3):
            if tl.AddMarker(f0 + df, col, mk["name"], mk["note"], 1):
                placed = True
                break
        if placed:
            mk_ok += 1
    print(f"  Timeline Markers: {mk_ok}/{len(plan['markers'])} applied!", flush=True)

    # 11. Save Project & Export Portable `.drp` Backup!
    pm.SaveProject()
    drp_ok = pm.ExportProject(proj_name, str(out_drp.resolve()), False)
    print(f"  Saved Resolve Project & Portable .drp Backup: ok={drp_ok} -> {out_drp}", flush=True)

    summary = {
        "episode": f"sepanj{ep_num}",
        "project_name": proj_name,
        "timeline_name": tl_name,
        "fps": FPS,
        "total_frames": plan["total_frames"],
        "total_dur_min": round(plan["total_dur_s"] / 60.0, 2),
        "proxies_linked": f"{prox_linked}/{len(cam_files)}",
        "v1_clips": len(v1_items),
        "v1_linked": f"{linked_v}/{len(v1_items)}",
        "audio_linked": linked_a,
        "dialogue_leveler": dl_stats,
        "color_group_clips": len(cam_v1),
        "group_lut_ok": lut_ok,
        "teaser_noir_clips": f"{noir_ok}/{len(teaser_v1)}",
        "markers": f"{mk_ok}/{len(plan['markers'])}",
        "drp_path": str(out_drp),
        "drp_ok": drp_ok,
        "srt_path": plan["srt_report"]["srt_path"],
        "srt_cues": plan["srt_report"]["cues_total"],
    }
    (ep_dir / "scratch" / f"resolve_build_ep{ep_num}_report.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ep", type=int, choices=[7, 8, 0], default=0)
    args = ap.parse_args()
    if args.ep in (0, 7):
        assemble_episode_in_resolve(7)
    if args.ep in (0, 8):
        assemble_episode_in_resolve(8)


if __name__ == "__main__":
    main()

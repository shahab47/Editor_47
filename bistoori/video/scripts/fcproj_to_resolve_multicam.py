"""
Bistoori Video — Universal FilmCraft (.fcproj) -> Native LINKED Live DaVinci Resolve Multicam Converter
(`fcproj_to_resolve_multicam.py` v2.0).

MANDATORY UNIVERSAL RULES:
  1. Whenever a video episode has >= 2 simultaneous cameras, ALL editing in DaVinci Resolve Studio,
     Premiere Pro, or FilmCraft MUST use a native LIVE Multicam Clip (`MC_Interview_Master` + `<mc-clip>`)
     so the editor can shift any shot to any angle with keys 1-2-3 / Multicam Viewer at any time.
  2. LINKED VIDEO + AUDIO MULTICAM (`v2.0` — Mandatory!):
     - Every dialogue clip (`A_Guest` Mono, `A_Host` Mono-L) is sliced cleanly at every `V1` `<mc-clip>`
       boundary (zero-dip contiguous Through-Edits + gentle flush-edge alignment for near-boundary pads)
       and NATIVELY LINKED to its `V1` Multicam clip via DaVinci Resolve's `Timeline.SetClipsLinked(...)`!
     - Dragging/trimming/moving/deleting EITHER video OR audio moves BOTH together in 100% lockstep!
     - Holding `Alt + Drag` lets the editor create manual J-Cuts / L-Cuts anytime!
     - Switching cameras (`1/2/3`) ONLY changes V1 angle and NEVER breaks Strip-Bleed or switches to
       noisy Cam2 room audio!
  3. TRUE MONO SPEECH / TRUE STEREO MUSIC & SFX (`shared/docs/audio_standards.md`):
     - Speech assets use `audioSources="2" audioChannels="1"` + `srcCh="1"` so Resolve imports `A_Guest`
       and `A_Host` onto true `Mono` tracks (Sony Left-only mic plays centered in BOTH ears!).
     - Teaser Music (`-24.5 dB`) & Teaser SFX remain true 2-channel `Stereo` tracks!
  4. Accurate Markers copied directly from `.fcproj` (tracking tightened silences!), Teaser Low-Contrast
     Color Grade copied cleanly, 16/16 480p proxies kept linked, optional `.srt` Media Pool refresh,
     and safe backup of previous Resolve timeline + portable `.drp` export.
"""
import argparse
import html
import json
import os
import sys
import urllib.parse

sys.path.insert(0, r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting\Modules")
os.environ.setdefault("RESOLVE_SCRIPT_API", r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting")
os.environ.setdefault("RESOLVE_SCRIPT_LIB", r"D:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll")

import DaVinciResolveScript as dvr

TICKS = 254_016_000_000

FC_COLOR_TO_RESOLVE = {
    "Cerulean": "Cyan",
    "Mango": "Yellow",
    "Lavender": "Purple",
    "Green": "Green",
    "Iris": "Blue",
    "Rose": "Rose",
    "Forest": "Green",
}


def tc_to_frames(tc_str, fps_int):
    if not tc_str or ":" not in tc_str:
        return 0
    parts = [int(p) for p in tc_str.replace(";", ":").split(":")]
    if len(parts) != 4:
        return 0
    h, m, s, f = parts
    return ((h * 3600) + (m * 60) + s) * fps_int + f


def file_url(win_path):
    return "file:///" + urllib.parse.quote(win_path.replace("\\", "/"), safe="/:")


def t2f(ticks, fps_int=30):
    return int(round((float(ticks) / TICKS) * fps_int))


def fmt_rat(frames, den=30):
    if frames == 0:
        return "0s"
    return f"{int(frames)}/{int(den)}s"


def extract_motion(clip, is_4k=False):
    mot = next((e for e in clip.get("effects", []) if e.get("effect") == "motion"), None)
    if not mot:
        return (1.0, 1.0, 0.0, 0.0, 0.0)
    p = mot.get("params", {})
    fc_scale = float(p.get("scale", {}).get("value", {}).get("Float", 100.0))
    fc_scale_w = float(p.get("scale_width", {}).get("value", {}).get("Float", fc_scale))
    rot = float(p.get("rotation", {}).get("value", {}).get("Float", 0.0))
    pos = p.get("position", {}).get("value", {}).get("Vec2", {"x": 960.0, "y": 540.0})
    px = float(pos.get("x", 960.0))
    py = float(pos.get("y", 540.0))
    mult = 2.0 if is_4k else 1.0
    zoom_y = abs(fc_scale / 100.0) * mult
    zoom_x = (-zoom_y if fc_scale_w < 0.0 else zoom_y)
    pan_px = px - 960.0
    tilt_px = -(py - 540.0)
    return (round(zoom_x, 4), round(zoom_y, 4), round(pan_px, 2), round(tilt_px, 2), round(rot, 4))


def slice_dialogue_to_v1_boundaries(audio_events, mc_spans, snap_margin_f=14):
    """
    Slice A_Guest (lane -1) and A_Host (lane -2) audio events cleanly at every V1 <mc-clip> boundary
    [v_start, v_end] so every V1 clip and its dialogue clip(s) share exact trim edges for Resolve
    `SetClipsLinked`!
      - Contiguous splits across a camera cut have frame-exact source_in continuation (ZERO audio dip/click!).
      - If a dialogue clip's silent pad stops within `snap_margin_f` (~0.45s) of a V1 boundary AND the
        opposite dialogue lane isn't active in that sliver, gently snap flush to the V1 boundary so
        dragging either edge of V1 ALWAYS drags Video + Audio together!
    """
    non_dialogue = [ae for ae in audio_events if ae["lane"] not in (-1, -2)]
    dialogue = [ae for ae in audio_events if ae["lane"] in (-1, -2)]
    if not mc_spans:
        return audio_events

    # Quick helper to check if opposite dialogue lane has audio in [f0, f1)
    by_lane = {-1: [], -2: []}
    for ae in dialogue:
        by_lane[ae["lane"]].append((ae["start_f"], ae["start_f"] + ae["dur_f"]))

    def opp_active(lane, f0, f1):
        opp = -2 if lane == -1 else -1
        for os_, oe_ in by_lane[opp]:
            if os_ < f1 and oe_ > f0:
                return True
        return False

    # Gently snap near-boundary pads on active dialogue spans before slicing (only if source asset has room!)
    snapped_dialogue = []
    for ae in dialogue:
        st = ae["start_f"]
        en = st + ae["dur_f"]
        src_in_f = ae["src_in_f"]
        fps = ae["asset"]["fps"]
        min_src_f = ae["asset"]["start_tc_f"]
        max_src_f = min_src_f + ae["asset"]["dur_f"]

        for vs, ve in mc_spans:
            # Left edge just slightly inside V1 clip
            if vs < st <= vs + snap_margin_f and not opp_active(ae["lane"], vs, st):
                delta_30 = st - vs
                delta_src = int(round(delta_30 * fps / 30.0))
                if src_in_f - delta_src >= min_src_f:
                    st = vs
                    src_in_f -= delta_src
            # Right edge just slightly inside V1 clip
            if ve - snap_margin_f <= en < ve and not opp_active(ae["lane"], en, ve):
                new_dur_30 = ve - st
                if src_in_f + int(round(new_dur_30 * fps / 30.0)) <= max_src_f:
                    en = ve

        if en > st:
            na = dict(ae)
            na["start_f"] = st
            na["dur_f"] = en - st
            na["src_in_f"] = src_in_f
            snapped_dialogue.append(na)

    # Now slice every dialogue event at every V1 <mc-clip> boundary!
    cut_points = sorted({p for vs, ve in mc_spans for p in (vs, ve)})
    sliced = []
    for ae in snapped_dialogue:
        st = ae["start_f"]
        en = st + ae["dur_f"]
        fps = ae["asset"]["fps"]
        pts = [st] + [cp for cp in cut_points if st < cp < en] + [en]
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            if p1 - p0 < 2:
                continue
            off_30 = p0 - st
            sub_src_in = ae["src_in_f"] + int(round(off_30 * fps / 30.0))
            sub = dict(ae)
            sub["start_f"] = p0
            sub["dur_f"] = p1 - p0
            sub["src_in_f"] = sub_src_in
            sliced.append(sub)

    return non_dialogue + sliced


def build_fcpxml(
    fcproj_path,
    resolve_media_info,
    out_xml_path,
    mc_name="MC_Interview_Master",
    tl_name="Bistoori_Online_03_Multicam",
    brand_assets=None,
):
    proj_dir = os.path.dirname(os.path.abspath(fcproj_path))
    fc = json.load(open(fcproj_path, "r", encoding="utf-8"))
    items = fc["project"]["items"]

    mc_seq = None
    main_seq = None
    for _k, it in items.items():
        if "Sequence" in it.get("kind", {}):
            if it["name"] == "MC_Interview_Master":
                mc_seq = it["kind"]["Sequence"]
            elif "Main" in it["name"]:
                main_seq = it["kind"]["Sequence"]
    assert mc_seq and main_seq, "MC_Interview_Master or Main sequence missing in .fcproj!"

    # Map FilmCraft media item_id -> asset metadata enriched with Resolve Media Pool exact TC/FPS/Frames
    assets = {}
    for _k, it in items.items():
        if "Media" not in it.get("kind", {}):
            continue
        iid = int(it["id"])
        nm = it["name"]
        m = it["kind"]["Media"]
        rel = ((m.get("media") or {}).get("File") or {}).get("path", "")
        abs_p = rel if os.path.isabs(rel) else os.path.normpath(os.path.join(proj_dir, rel))
        info = m.get("info") or {}
        vid = info.get("video")
        aud = info.get("audio_streams") or []

        rm = resolve_media_info.get(nm, {})
        if rm.get("file_path"):
            abs_p = rm["file_path"]
        is_video = bool(vid)
        w = int(vid["width"]) if vid else 0
        h = int(vid["height"]) if vid else 0
        fps_int = int(round(float(rm.get("fps") or (vid["frame_rate"]["num"] / vid["frame_rate"]["den"] if vid else 30.0))))
        start_tc_f = tc_to_frames(rm.get("start_tc", "00:00:00:00"), fps_int) if is_video else 0
        if rm.get("frames"):
            dur_f = int(rm["frames"])
        else:
            dur_f = max(1, t2f(info.get("duration", TICKS), fps_int))
        fmt_id = "r_4k25" if (w >= 3800 and fps_int == 25) else ("r_hd30" if is_video else None)

        assets[iid] = {
            "aid": f"a_{iid}",
            "aid_mono": f"am_{iid}",
            "name": nm,
            "path": abs_p,
            "url": file_url(abs_p),
            "is_video": is_video,
            "is_4k": w >= 3800,
            "w": w, "h": h,
            "fps": fps_int,
            "start_tc_f": start_tc_f,
            "dur_f": dur_f,
            "fmt_id": fmt_id,
            "has_audio": len(aud) > 0 or (not is_video),
            "audio_ch": int(aud[0]["channels"]) if aud else 2,
            "audio_rate": int(aud[0]["sample_rate"]) if aud else 48000,
        }

    lines = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append('<!DOCTYPE fcpxml>')
    lines.append('<fcpxml version="1.9">')
    lines.append('  <resources>')
    lines.append('    <format id="r_hd30" name="FFVideoFormat1080p30" frameDuration="1/30s" width="1920" height="1080"/>')
    lines.append('    <format id="r_4k25" name="FFVideoFormat3840x2160p25" frameDuration="1/25s" width="3840" height="2160"/>')
    lines.append('    <effect id="eff_dissolve" name="Cross Dissolve" uid="FxPlug:4731E73A-8DAC-4113-9A30-AE85B1761265"/>')

    for iid in sorted(assets.keys()):
        a = assets[iid]
        # Primary asset (used for Video angles + Stereo Music/SFX)
        attrs = [
            f'id="{a["aid"]}"',
            f'name="{html.escape(a["name"])}"',
            f'src="{html.escape(a["url"])}"',
            f'start="{fmt_rat(a["start_tc_f"], a["fps"])}"',
            f'duration="{fmt_rat(a["dur_f"], a["fps"])}"',
        ]
        if a["is_video"]:
            attrs.append(f'hasVideo="1" format="{a["fmt_id"]}"')
        if a["has_audio"]:
            attrs.append(f'hasAudio="1" audioSources="1" audioChannels="{a["audio_ch"]}" audioRate="{a["audio_rate"]}"')
        lines.append(f'    <asset {" ".join(attrs)}/>')

        # Dedicated MONO dialogue asset alias for video cameras (`audioSources="2" audioChannels="1"`)
        # -> DaVinci Resolve automatically creates TRUE `Mono` tracks AND maps `srcCh="1"` (Sony Left-only) centered in BOTH ears!
        if a["is_video"] and a["has_audio"]:
            m_attrs = [
                f'id="{a["aid_mono"]}"',
                f'name="{html.escape(a["name"])}"',
                f'src="{html.escape(a["url"])}"',
                f'start="{fmt_rat(a["start_tc_f"], a["fps"])}"',
                f'duration="{fmt_rat(a["dur_f"], a["fps"])}"',
                f'hasVideo="1" format="{a["fmt_id"]}"',
                f'hasAudio="1" audioSources="{max(1, a["audio_ch"])}" audioChannels="1" audioRate="{a["audio_rate"]}"',
            ]
            lines.append(f'    <asset {" ".join(m_attrs)}/>')

    # Optional Official Brand Assets (Slot 1 Intro, Slot 3 AE Titraj, Slot 5 Outro, V2 Corner Watermark)
    brand_assets = brand_assets or {}
    brand_res = {}
    for bkey in ("slot1", "slot3", "slot5"):
        binfo = brand_assets.get(bkey)
        if binfo and os.path.exists(binfo["path"]):
            bn = os.path.basename(binfo["path"])
            burl = file_url(binfo["path"])
            bf = max(1, int(binfo["frames"]))
            lines.append(
                f'    <asset id="a_brand_{bkey}" name="{html.escape(bn)}" src="{html.escape(burl)}" '
                f'start="0s" duration="{fmt_rat(bf, 30)}" hasVideo="1" format="r_hd30" '
                f'hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"/>'
            )
            brand_res[bkey] = {"aid": f"a_brand_{bkey}", "name": bn, "frames": bf}

    wm_info = brand_assets.get("watermark")
    if wm_info and os.path.exists(wm_info["path"]):
        wn = os.path.basename(wm_info["path"])
        wurl = file_url(wm_info["path"])
        lines.append(
            f'    <asset id="a_brand_wm" name="{html.escape(wn)}" src="{html.escape(wurl)}" '
            f'start="0s" duration="0s" hasVideo="1" format="r_hd30"/>'
        )
        brand_res["watermark"] = {"aid": "a_brand_wm", "name": wn}

    # Build <media id="mc_master"><multicam> with ONLY the 3 pure synced calibrated camera angles!
    angle_ids = ["cam1", "cam2", "cam3"]
    mc_total_f = max(t2f(c["start"] + c["duration"], 30) for tr in mc_seq["video_tracks"] for c in tr["items"])

    lines.append(f'    <media id="mc_master" name="{html.escape(mc_name)}">')
    lines.append('      <multicam format="r_hd30" tcStart="0s" tcFormat="NDF">')
    for ti, tr in enumerate(mc_seq["video_tracks"][:3]):
        aid_angle = angle_ids[ti]
        aname = tr["name"]
        lines.append(f'        <mc-angle name="{html.escape(aname)}" angleID="{aid_angle}">')
        cur_f = 0
        clips_sorted = sorted(tr["items"], key=lambda c: c["start"])
        for c in clips_sorted:
            st_f = t2f(c["start"], 30)
            du_f = t2f(c["duration"], 30)
            if du_f <= 0:
                continue
            if st_f > cur_f:
                lines.append(f'          <gap name="Gap" offset="{fmt_rat(cur_f, 30)}" start="0s" duration="{fmt_rat(st_f - cur_f, 30)}"/>')
                cur_f = st_f
            elif st_f < cur_f:
                trim = cur_f - st_f
                du_f -= trim
                st_f = cur_f
                if du_f <= 0:
                    continue
            a = assets[int(c["item"])]
            src_in_f = a["start_tc_f"] + t2f(c["source_in"], a["fps"])
            zoom_x, zoom_y, pan_px, tilt_px, rot = extract_motion(c, is_4k=a["is_4k"])
            pos_x = pan_px / 10.8
            pos_y = tilt_px / 10.8
            rot_attr = f' rotation="{rot:.4f}"' if abs(rot) > 1e-4 else ""
            lines.append(
                f'          <asset-clip ref="{a["aid"]}" offset="{fmt_rat(cur_f, 30)}" '
                f'name="{html.escape(a["name"])}" start="{fmt_rat(src_in_f, a["fps"])}" '
                f'duration="{fmt_rat(du_f, 30)}" format="{a["fmt_id"]}" tcFormat="NDF">'
            )
            lines.append(f'            <adjust-transform scale="{zoom_x:.4f} {zoom_y:.4f}" position="{pos_x:.4f} {pos_y:.4f}"{rot_attr}/>')
            lines.append('          </asset-clip>')
            cur_f += du_f
        if cur_f < mc_total_f:
            lines.append(f'          <gap name="Gap" offset="{fmt_rat(cur_f, 30)}" start="0s" duration="{fmt_rat(mc_total_f - cur_f, 30)}"/>')
        lines.append('        </mc-angle>')
    lines.append('      </multicam>')
    lines.append('    </media>')
    lines.append('  </resources>')

    # Build primary <spine> from Main Sequence V1 (Slot 1 Intro -> Slot 2 Teaser MC -> Slot 3 Titraj -> Slot 4 Interview MC -> Slot 5 Outro!)
    v1 = main_seq["video_tracks"][0]
    v1_clips = sorted(v1["items"], key=lambda c: c["start"])

    # Determine Slot 2 & Slot 4 ranges cleanly (from markers / gaps)
    slot2_start_f = t2f(v1_clips[0]["start"], 30) if v1_clips else 0
    teaser_end_limit_f = slot2_start_f + 30 * 92  # Teaser is 90s right after Slot 1!

    spine_elems = []
    mc_spans = []
    gap_idx = 0
    cur_f = 0
    for c in v1_clips:
        st_f = t2f(c["start"], 30)
        du_f = t2f(c["duration"], 30)
        if du_f <= 0:
            continue
        if st_f > cur_f:
            gap_dur = st_f - cur_f
            if gap_idx == 0 and "slot1" in brand_res:
                spine_elems.append({"kind": "brand", "bkey": "slot1", "offset_f": cur_f, "dur_f": min(gap_dur, brand_res["slot1"]["frames"]), "audio": []})
                if gap_dur > brand_res["slot1"]["frames"]:
                    spine_elems.append({"kind": "gap", "offset_f": cur_f + brand_res["slot1"]["frames"], "dur_f": gap_dur - brand_res["slot1"]["frames"], "audio": []})
            elif gap_idx == 1 and "slot3" in brand_res:
                spine_elems.append({"kind": "brand", "bkey": "slot3", "offset_f": cur_f, "dur_f": min(gap_dur, brand_res["slot3"]["frames"]), "audio": []})
                if gap_dur > brand_res["slot3"]["frames"]:
                    spine_elems.append({"kind": "gap", "offset_f": cur_f + brand_res["slot3"]["frames"], "dur_f": gap_dur - brand_res["slot3"]["frames"], "audio": []})
            else:
                spine_elems.append({"kind": "gap", "offset_f": cur_f, "dur_f": gap_dur, "audio": []})
            gap_idx += 1
            cur_f = st_f
        elif st_f < cur_f:
            trim = cur_f - st_f
            du_f -= trim
            st_f = cur_f
            if du_f <= 0:
                continue
        ang_idx = int((c.get("multicam") or {}).get("angle", 0))
        ang_id = angle_ids[max(0, min(2, ang_idx))]
        mc_in_f = t2f(c["source_in"], 30)
        spine_elems.append({
            "kind": "mc",
            "offset_f": cur_f,
            "dur_f": du_f,
            "mc_in_f": mc_in_f,
            "angle_id": ang_id,
            "name": c.get("name", mc_name),
            "is_teaser": cur_f < teaser_end_limit_f,
            "audio": [],
        })
        mc_spans.append((cur_f, cur_f + du_f))
        cur_f += du_f

    # Compute exact Slot 2 (Teaser) & Slot 4 (Interview) contiguous spans for V2 Corner Watermark!
    teaser_mcs = [e for e in spine_elems if e["kind"] == "mc" and e["is_teaser"]]
    interview_mcs = [e for e in spine_elems if e["kind"] == "mc" and not e["is_teaser"]]
    wm_spans = []
    if teaser_mcs:
        wm_spans.append(("Slot2_Teaser", teaser_mcs[0]["offset_f"], teaser_mcs[-1]["offset_f"] + teaser_mcs[-1]["dur_f"]))
    if interview_mcs:
        wm_spans.append(("Slot4_Interview", interview_mcs[0]["offset_f"], interview_mcs[-1]["offset_f"] + interview_mcs[-1]["dur_f"]))

    # Append Slot 5 Outro cleanly at the end of Interview (NO watermark!)
    if "slot5" in brand_res:
        bf5 = brand_res["slot5"]["frames"]
        spine_elems.append({"kind": "brand", "bkey": "slot5", "offset_f": cur_f, "dur_f": bf5, "audio": []})
        cur_f += bf5

    # Collect ALL Audio clips from Main Sequence tracks
    #   lane -1 : A1_Guest (Mono dialogue -> aid_mono + srcCh="1")
    #   lane -2 : A2_Host  (Mono Sony Left-ch dialogue -> aid_mono + srcCh="1")
    #   lane -3 : A4_Teaser_Music (True Stereo Mombasa, -24.5 dB -> aid)
    #   lane -4 : A5_Teaser_SFX   (True Stereo Transition SFX -> aid)
    audio_events = []
    for tr in main_seq["audio_tracks"]:
        tname = tr.get("name", "")
        if not tr.get("items"):
            continue
        if "Guest" in tname or tname.startswith("A1"):
            lane, role, fixed_gain, src_ch, use_mono = -1, "dialogue.guest", None, "1", True
        elif "Host" in tname or tname.startswith("A2"):
            lane, role, fixed_gain, src_ch, use_mono = -2, "dialogue.host", None, "1", True
        elif "Music" in tname or tname.startswith("A4"):
            lane, role, fixed_gain, src_ch, use_mono = -3, "music.teaser", -24.5, None, False
        elif "SFX" in tname or tname.startswith("A5"):
            lane, role, fixed_gain, src_ch, use_mono = -4, "effects.sfx", None, None, False
        else:
            lane, role, fixed_gain, src_ch, use_mono = -5, "dialogue.other", None, None, False

        for c in sorted(tr["items"], key=lambda x: x["start"]):
            a = assets.get(int(c["item"]))
            if not a:
                continue
            st_f = t2f(c["start"], 30)
            du_f = t2f(c["duration"], 30)
            if du_f <= 0:
                continue
            src_in_f = a["start_tc_f"] + t2f(c["source_in"], a["fps"])
            gain_db = fixed_gain if fixed_gain is not None else float(c.get("gain_db", 0.0))
            audio_events.append({
                "start_f": st_f, "dur_f": du_f, "lane": lane, "role": role,
                "asset": a, "use_mono": use_mono and a["is_video"],
                "src_in_f": src_in_f, "gain_db": round(gain_db, 2),
                "src_ch": src_ch, "name": c.get("name", a["name"]),
            })

    # Slice dialogue clips cleanly at every V1 <mc-clip> boundary for 100% flush Linked Multicam trimming!
    audio_events = slice_dialogue_to_v1_boundaries(audio_events, mc_spans, snap_margin_f=14)

    # Attach each audio event to the spine element covering its start_f
    for ae in audio_events:
        placed = False
        for el in spine_elems:
            if el["offset_f"] <= ae["start_f"] < el["offset_f"] + el["dur_f"]:
                el["audio"].append(ae)
                placed = True
                break
        if not placed and spine_elems:
            spine_elems[-1]["audio"].append(ae)

    # Mark exact spine elements that anchor the 2 continuous V2 Corner Watermark spans (Slot 2 Teaser & Slot 4 Interview)
    wm_anchors = {}
    if "watermark" in brand_res:
        for wlbl, ws_f, we_f in wm_spans:
            for idx_el, el in enumerate(spine_elems):
                if el["kind"] == "mc" and el["offset_f"] == ws_f:
                    wm_anchors[idx_el] = (wlbl, we_f - ws_f)
                    break

    lines.append('  <library>')
    lines.append('    <event name="Bistoori_Online_03">')
    lines.append(f'      <project name="{html.escape(tl_name)}">')
    lines.append('        <sequence format="r_hd30" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k">')
    lines.append('          <spine>')

    def emit_audio_tag(ae, local_off_f):
        a = ae["asset"]
        ref_id = a["aid_mono"] if ae.get("use_mono") else a["aid"]
        src_ch_attr = f' srcCh="{ae["src_ch"]}"' if ae["src_ch"] else ""
        out = [
            f'              <audio ref="{ref_id}" lane="{ae["lane"]}" '
            f'offset="{fmt_rat(local_off_f, 30)}" name="{html.escape(ae["name"])}" '
            f'start="{fmt_rat(ae["src_in_f"], a["fps"])}" duration="{fmt_rat(ae["dur_f"], 30)}"'
            f'{src_ch_attr} role="{ae["role"]}">'
        ]
        if abs(ae["gain_db"]) > 0.01:
            out.append(f'                <adjust-volume amount="{ae["gain_db"]}dB"/>')
        out.append('              </audio>')
        return out

    for idx_el, el in enumerate(spine_elems):
        if el["kind"] == "gap":
            if not el["audio"]:
                lines.append(f'            <gap name="Gap" offset="{fmt_rat(el["offset_f"], 30)}" start="0s" duration="{fmt_rat(el["dur_f"], 30)}"/>')
            else:
                lines.append(f'            <gap name="Gap" offset="{fmt_rat(el["offset_f"], 30)}" start="0s" duration="{fmt_rat(el["dur_f"], 30)}">')
                for ae in el["audio"]:
                    lines.extend(emit_audio_tag(ae, ae["start_f"] - el["offset_f"]))
                lines.append('            </gap>')
        elif el["kind"] == "brand":
            br_info = brand_res[el["bkey"]]
            lines.append(
                f'            <video ref="{br_info["aid"]}" offset="{fmt_rat(el["offset_f"], 30)}" '
                f'name="{html.escape(br_info["name"])}" start="0s" duration="{fmt_rat(el["dur_f"], 30)}">'
            )
            lines.append(
                f'              <audio ref="{br_info["aid"]}" lane="-5" offset="0s" '
                f'name="{html.escape(br_info["name"])}" start="0s" duration="{fmt_rat(el["dur_f"], 30)}" role="music.brand"/>'
            )
            for ae in el["audio"]:
                lines.extend(emit_audio_tag(ae, ae["start_f"] - el["offset_f"]))
            lines.append('            </video>')
        else:
            lines.append(
                f'            <mc-clip ref="mc_master" offset="{fmt_rat(el["offset_f"], 30)}" '
                f'name="{html.escape(mc_name)}" start="{fmt_rat(el["mc_in_f"], 30)}" '
                f'duration="{fmt_rat(el["dur_f"], 30)}">'
            )
            lines.append(f'              <mc-source angleID="{el["angle_id"]}" srcEnable="video"/>')
            if idx_el in wm_anchors:
                wlbl, wdur_f = wm_anchors[idx_el]
                lines.append(
                    f'              <video ref="{brand_res["watermark"]["aid"]}" lane="1" '
                    f'offset="{fmt_rat(el["mc_in_f"], 30)}" name="Bistoori_Watermark_{wlbl}" '
                    f'start="0s" duration="{fmt_rat(wdur_f, 30)}"/>'
                )
            for ae in el["audio"]:
                lines.extend(emit_audio_tag(ae, el["mc_in_f"] + (ae["start_f"] - el["offset_f"])))
            lines.append('            </mc-clip>')
            if el["is_teaser"] and idx_el + 1 < len(spine_elems) and spine_elems[idx_el + 1]["kind"] == "mc" and spine_elems[idx_el + 1]["is_teaser"]:
                tr_off = el["offset_f"] + el["dur_f"] - 5
                lines.append(f'            <transition name="Cross Dissolve" offset="{fmt_rat(tr_off, 30)}" duration="10/30s">')
                lines.append('              <filter-video ref="eff_dissolve" name="Cross Dissolve"/>')
                lines.append('            </transition>')

    lines.append('          </spine>')
    lines.append('        </sequence>')
    lines.append('      </project>')
    lines.append('    </event>')
    lines.append('  </library>')
    lines.append('</fcpxml>')

    os.makedirs(os.path.dirname(os.path.abspath(out_xml_path)), exist_ok=True)
    with open(out_xml_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # Also return .fcproj markers directly so tightened Block/Outro timestamps stay 100% accurate!
    fc_markers = []
    for mk in main_seq.get("markers", []):
        fc_markers.append({
            "frame": t2f(mk.get("start", 0), 30),
            "duration": max(1, t2f(mk.get("duration", 0), 30)),
            "color": FC_COLOR_TO_RESOLVE.get(mk.get("color", "Blue"), "Blue"),
            "name": mk.get("name", ""),
            "note": mk.get("comment", ""),
        })

    return {
        "xml_path": out_xml_path,
        "mc_clips_count": sum(1 for e in spine_elems if e["kind"] == "mc"),
        "brand_clips_count": sum(1 for e in spine_elems if e["kind"] == "brand"),
        "audio_events_count": len(audio_events),
        "total_frames": cur_f,
        "fc_markers": fc_markers,
        "wm_spans": wm_spans,
    }


def link_v1_and_dialogue_audio(tl):
    """
    Natively link EVERY V1 Multicam clip to its matching dialogue audio clip(s) on Mono tracks
    using DaVinci Resolve Studio's `Timeline.SetClipsLinked([v, *a_items], True)`!
    """
    v1_items = [x for x in (tl.GetItemListInTrack("video", 1) or []) if x.GetMediaPoolItem() is not None]
    # Identify dialogue audio tracks (Mono tracks, or any track holding camera files instead of Music/SFX)
    dialogue_items = []
    for ai in range(1, tl.GetTrackCount("audio") + 1):
        sub = (tl.GetTrackSubType("audio", ai) or "").lower()
        tname = (tl.GetTrackName("audio", ai) or "").lower()
        its = tl.GetItemListInTrack("audio", ai) or []
        if not its:
            continue
        is_music_or_sfx = any(k in tname for k in ("music", "sfx", "brand", "intro", "titraj", "outro")) or any(
            any(k in (it.GetName() or "").lower() for k in ("mombasa", "sfx_", "whoosh", "boom", "swish", "slot1_", "slot5_", "titraj"))
            for it in its[:5]
        )
        if (sub == "mono" or not is_music_or_sfx) and not is_music_or_sfx:
            dialogue_items.extend(its)

    # Cache (start, end, item) ONCE upfront (O(N) IPC instead of O(N^2)!)
    diag_cached = [(ax.GetStart(), ax.GetEnd(), ax) for ax in dialogue_items]
    diag_cached.sort(key=lambda x: x[0])
    v1_cached = [(vi.GetStart(), vi.GetEnd(), vi) for vi in v1_items]
    v1_cached.sort(key=lambda x: x[0])

    linked_v_ok = 0
    linked_a_total = 0
    ptr = 0
    n_diag = len(diag_cached)
    for vs, ve, vi in v1_cached:
        while ptr < n_diag and diag_cached[ptr][1] <= vs:
            ptr += 1
        matched = []
        k = ptr
        while k < n_diag and diag_cached[k][0] < ve:
            as_, ae_, ax = diag_cached[k]
            mid = 0.5 * (as_ + ae_)
            if vs <= mid <= ve:
                matched.append(ax)
            k += 1
        if matched:
            ok = tl.SetClipsLinked([vi] + matched, True)
            if ok:
                linked_v_ok += 1
                linked_a_total += len(matched)
    return len(v1_items), linked_v_ok, linked_a_total


def name_audio_tracks_cleanly(tl):
    """Identify & label each Resolve audio track clearly based on its content & mono/stereo type."""
    for ai in range(1, tl.GetTrackCount("audio") + 1):
        its = tl.GetItemListInTrack("audio", ai) or []
        if not its:
            continue
        names = " ".join((x.GetName() or "").lower() for x in its[:10])
        sub = (tl.GetTrackSubType("audio", ai) or "").lower()
        if "sfx_" in names or "whoosh" in names or "boom" in names:
            tl.SetTrackName("audio", ai, "A_Teaser_SFX (Stereo)")
        elif "slot1_" in names or "slot5_" in names or "titraj" in names:
            tl.SetTrackName("audio", ai, "A_Brand_Intro_Titraj_Outro (Stereo)")
        elif "mombasa" in names or "music" in names or ".mp3" in names:
            tl.SetTrackName("audio", ai, "A_Teaser_Music (Stereo)")
        elif "c460" in names or "c46" in names:
            tl.SetTrackName("audio", ai, f"A_Host_Siamak ({sub.title()}-L)")
        elif "20261114" in names:
            tl.SetTrackName("audio", ai, f"A_Guest_Ramin ({sub.title()})")
    if tl.GetTrackCount("video") >= 2:
        tl.SetTrackName("video", 1, "V1_Multicam_And_Slots")
        tl.SetTrackName("video", 2, "V2_Bistoori_Corner_Watermark")


def refresh_srt_in_subtitles_bin(mp, root, srt_path):
    """Update the `.srt` file inside Resolve Media Pool `Subtitles` bin (NEVER calling ImportIntoTimeline on .srt!)."""
    if not srt_path or not os.path.exists(srt_path):
        return False
    sub_bin = None
    for sf in (root.GetSubFolderList() or []):
        if sf.GetName().lower() == "subtitles":
            sub_bin = sf
            break
    if sub_bin is None:
        sub_bin = mp.AddSubFolder(root, "Subtitles")
    mp.SetCurrentFolder(sub_bin)
    old_srts = [c for c in (sub_bin.GetClipList() or []) if (c.GetName() or "").lower().endswith(".srt")]
    if old_srts:
        mp.DeleteClips(old_srts)
    added = mp.ImportMedia([os.path.abspath(srt_path)])
    mp.SetCurrentFolder(root)
    return bool(added)


def main():
    ap = argparse.ArgumentParser(description="Convert FilmCraft .fcproj into native LINKED LIVE Multicam Timeline in DaVinci Resolve Studio (v2.0)")
    ap.add_argument("--fcproj", required=True)
    ap.add_argument("--out-xml", required=True)
    ap.add_argument("--mc-name", default="MC_Interview_Master")
    ap.add_argument("--tl-name", default="Bistoori_Online_03_Multicam")
    ap.add_argument("--source-tl", default="Bistoori_Online_03_Main", help="Existing Resolve timeline to copy Teaser grade from")
    ap.add_argument("--srt", default=None, help="Freshly remapped live .srt to refresh in Media Pool Subtitles bin")
    ap.add_argument("--slot1-mp4", default=None, help="Slot 1 Intro video (30fps H.264 Stereo -17.5 LUFS)")
    ap.add_argument("--slot3-mp4", default=None, help="Slot 3 Rendered AE Titraj video (30fps H.264 Stereo -17.5 LUFS)")
    ap.add_argument("--slot5-mp4", default=None, help="Slot 5 Outro video (30fps H.264 Stereo -17.5 LUFS)")
    ap.add_argument("--watermark-png", default=None, help="1920x1080 transparent Corner Watermark PNG (strictly Slot 2 & Slot 4)")
    ap.add_argument("--backup-old-name", default=None, help="If target timeline exists, rename it to this backup name instead of deleting")
    ap.add_argument("--drp-out", default=None)
    ap.add_argument("--verify-dir", default=None)
    args = ap.parse_args()

    resolve = dvr.scriptapp("Resolve")
    if not resolve:
        raise SystemExit("DaVinci Resolve Studio is not running or external scripting is disabled!")
    pm = resolve.GetProjectManager()
    proj = pm.GetCurrentProject()
    mp = proj.GetMediaPool()
    root = mp.GetRootFolder()

    # 1. Read exact Start TC, Frames, FPS, File Path from Resolve Media Pool
    resolve_media_info = {}
    for c in (root.GetClipList() or []):
        p = c.GetClipProperty() or {}
        resolve_media_info[c.GetName()] = {
            "start_tc": p.get("Start TC", "00:00:00:00"),
            "frames": int(p.get("Frames") or 0) if str(p.get("Frames") or "").isdigit() else 0,
            "fps": float(p.get("FPS") or 30.0) if p.get("FPS") else 30.0,
            "file_path": p.get("File Path", ""),
        }

    # 1b. Import/refresh Official Brand Assets (Slot 1 Intro, Slot 3 Titraj, Slot 5 Outro, V2 Watermark) into Brand_Assets bin!
    brand_assets = {}
    brand_bin = None
    brand_paths = [
        ("slot1", args.slot1_mp4),
        ("slot3", args.slot3_mp4),
        ("slot5", args.slot5_mp4),
        ("watermark", args.watermark_png),
    ]
    if any(p for _, p in brand_paths):
        for sf_b in (root.GetSubFolderList() or []):
            if sf_b.GetName() == "Brand_Assets":
                brand_bin = sf_b
                break
        if brand_bin is None:
            brand_bin = mp.AddSubFolder(root, "Brand_Assets")
        mp.SetCurrentFolder(brand_bin)
        existing_b = {c.GetName(): c for c in (brand_bin.GetClipList() or [])}
        for bkey, bp in brand_paths:
            if not bp or not os.path.exists(bp):
                continue
            bn = os.path.basename(bp)
            if bn in existing_b:
                # Re-import so freshly updated renders (like Titraj or Watermark) always reflect latest file!
                mp.DeleteClips([existing_b[bn]])
            added = mp.ImportMedia([os.path.abspath(bp)])
            clip_obj = added[0] if added else None
            frames_cnt = 0
            if clip_obj:
                pr = clip_obj.GetClipProperty() or {}
                if str(pr.get("Frames") or "").isdigit():
                    frames_cnt = int(pr["Frames"])
            brand_assets[bkey] = {"path": os.path.abspath(bp), "frames": frames_cnt, "mpi": clip_obj}
            print(f"Brand Asset '{bkey}': {bn} -> frames={frames_cnt}", flush=True)
        mp.SetCurrentFolder(root)

    # 2. Generate LINKED LIVE Multicam + 5-Slot Brand Assets + V2 Corner Watermark FCPXML 1.9
    stats = build_fcpxml(
        args.fcproj,
        resolve_media_info,
        args.out_xml,
        mc_name=args.mc_name,
        tl_name=args.tl_name,
        brand_assets=brand_assets,
    )
    print(f"Generated FCPXML v2.2: mc_clips={stats['mc_clips_count']}, brand_clips={stats['brand_clips_count']}, audio_events={stats['audio_events_count']}, wm_spans={stats['wm_spans']}, frames={stats['total_frames']}", flush=True)

    # 3. Backup or replace previous timeline cleanly (keep MC backup if requested!)
    src_tl = None
    existing_backup = None
    existing_target = None
    for i in range(1, proj.GetTimelineCount() + 1):
        t = proj.GetTimelineByIndex(i)
        if not t:
            continue
        if t.GetName() == args.source_tl:
            src_tl = t
        elif t.GetName() == args.tl_name:
            existing_target = t
        elif args.backup_old_name and t.GetName() == args.backup_old_name:
            existing_backup = t

    if existing_target:
        if args.backup_old_name and not existing_backup:
            existing_target.SetName(args.backup_old_name)
            print(f"Preserved previous timeline safely as '{args.backup_old_name}'", flush=True)
        else:
            if src_tl:
                proj.SetCurrentTimeline(src_tl)
            elif existing_backup:
                proj.SetCurrentTimeline(existing_backup)
            mp.DeleteTimelines([existing_target])

    # Keep MC_Interview_Master clean (only delete unreferenced old temp/master if no backup needs it)
    mc_import_name = args.mc_name
    if not args.backup_old_name:
        old_mcs = [c for c in (root.GetClipList() or []) if c.GetClipProperty("Type") == "Multicam" and (c.GetName() == args.mc_name or c.GetName().startswith("_TMP_MC_"))]
        if old_mcs:
            mp.DeleteClips(old_mcs)

    # 4. Import FCPXML as native LIVE Multicam Timeline reusing ALL existing Media Pool clips & 16/16 linked 480p proxies!
    mp.SetCurrentFolder(root)
    src_folders = [root] + ([brand_bin] if brand_bin else [])
    new_tl = mp.ImportTimelineFromFile(args.out_xml, {
        "timelineName": args.tl_name,
        "importSourceClips": False,
        "sourceClipsFolders": src_folders,
    })
    assert new_tl, f"ImportTimelineFromFile failed for {args.out_xml}!"
    proj.SetCurrentTimeline(new_tl)

    # Verify V2 Corner Watermark items exist & span full Slot 2 and Slot 4 cleanly
    v2_items = new_tl.GetItemListInTrack("video", 2) or [] if new_tl.GetTrackCount("video") >= 2 else []
    print(f"V2 Corner Watermark items imported: {len(v2_items)}", flush=True)
    for w_it in v2_items:
        print(f"  V2: {w_it.GetName()} [{w_it.GetStart() - new_tl.GetStartFrame()}..{w_it.GetEnd() - new_tl.GetStartFrame()}] ({w_it.GetDuration()} frames)", flush=True)

    # 5. Label Audio tracks cleanly, ensure ALL 3 Brand Slots have Stereo Audio linked on A1, & Link EVERY V1 Multicam Clip!
    name_audio_tracks_cleanly(new_tl)
    if brand_assets:
        v1_all_b = [x for x in (new_tl.GetItemListInTrack("video", 1) or []) if x.GetMediaPoolItem() is not None]
        a1_existing = {x.GetName(): x for x in (new_tl.GetItemListInTrack("audio", 1) or [])}
        b_mpi_by_name = {os.path.basename(v["path"]): v.get("mpi") for k, v in brand_assets.items() if k in ("slot1", "slot3", "slot5") and v.get("mpi")}
        for vb in v1_all_b:
            bnm = vb.GetName()
            if bnm not in b_mpi_by_name:
                continue
            if bnm in a1_existing:
                new_tl.SetClipsLinked([vb, a1_existing[bnm]], True)
            else:
                res_a = mp.AppendToTimeline([{
                    "mediaPoolItem": b_mpi_by_name[bnm],
                    "startFrame": 0,
                    "endFrame": max(1, vb.GetDuration() - 1),
                    "trackIndex": 1,
                    "recordFrame": vb.GetStart(),
                    "mediaType": 2,
                }])
                if res_a and res_a[0]:
                    new_tl.SetClipsLinked([vb, res_a[0]], True)
    v_tot, v_linked, a_linked = link_v1_and_dialogue_audio(new_tl)

    v1_new = [x for x in (new_tl.GetItemListInTrack("video", 1) or []) if x.GetMediaPoolItem() is not None]
    mc_type_cnt = sum(1 for x in v1_new if (x.GetMediaPoolItem().GetClipProperty("Type") == "Multicam"))
    print(f"Imported '{new_tl.GetName()}': V1={len(v1_new)} clips (LIVE Multicam={mc_type_cnt}, LINKED V1={v_linked}/{v_tot}, linkedAudio={a_linked})", flush=True)
    for ai in range(1, new_tl.GetTrackCount("audio") + 1):
        aitems = new_tl.GetItemListInTrack("audio", ai) or []
        print(f"  A{ai} ({new_tl.GetTrackName('audio', ai)}, {new_tl.GetTrackSubType('audio', ai)}): {len(aitems)} items", flush=True)

    # 6. Apply exact Slot/Block Markers from `.fcproj` (matches tightened timestamps!)
    mk_ok = 0
    for mk in stats["fc_markers"]:
        if new_tl.AddMarker(int(mk["frame"]), mk["color"], mk["name"], mk["note"], int(mk["duration"])):
            mk_ok += 1
    print(f"Applied {mk_ok}/{len(stats['fc_markers'])} exact tightened Slot/Block markers from .fcproj", flush=True)

    # 7. Copy Teaser Low-Contrast Color Grade from source timeline onto ALL 9 live Teaser multicam clips!
    if src_tl and stats.get("wm_spans"):
        src_v1 = [x for x in (src_tl.GetItemListInTrack("video", 1) or []) if x.GetMediaPoolItem() is not None]
        ts_f, te_f = stats["wm_spans"][0][1], stats["wm_spans"][0][2]
        sf_new = new_tl.GetStartFrame()
        teaser_new = [
            x for x in v1_new
            if ts_f - 5 <= (x.GetStart() - sf_new) < te_f - 5
            and (x.GetMediaPoolItem().GetClipProperty("Type") == "Multicam")
        ]
        if src_v1 and teaser_new and hasattr(src_v1[0], "CopyGrades"):
            g_ok = src_v1[0].CopyGrades(teaser_new)
            print(f"Copied Low-Contrast Teaser Grade onto {len(teaser_new)} live Teaser multicam clips: ok={g_ok}", flush=True)

    # 8. Refresh remapped `.srt` in Media Pool `Subtitles` bin (safe — never calls ImportIntoTimeline on .srt!)
    if args.srt:
        srt_ok = refresh_srt_in_subtitles_bin(mp, root, args.srt)
        print(f"Refreshed synced single-line SRT in Media Pool 'Subtitles' bin: ok={srt_ok} ({args.srt})", flush=True)

    # 9. Verify 16/16 proxies are STILL linked in Media Pool!
    all_v = [c for c in (root.GetClipList() or []) if c.GetClipProperty("Type") == "Video + Audio"]
    p_linked = sum(1 for c in all_v if (c.GetClipProperty("Proxy") or "") not in ("", "None"))
    print(f"Media Pool 480p Proxies still linked: {p_linked}/{len(all_v)}", flush=True)

    # 10. Optional visual verification stills
    if args.verify_dir:
        try:
            from PIL import Image, ImageDraw
            has_pil = True
        except ImportError:
            has_pil = False
        os.makedirs(args.verify_dir, exist_ok=True)
        resolve.OpenPage("color")
        def frames_to_tc(frame_int):
            h = frame_int // (3600 * 30)
            rem = frame_int % (3600 * 30)
            m = rem // (60 * 30)
            rem %= (60 * 30)
            return f"{h:02d}:{m:02d}:{rem // 30:02d}:{rem % 30:02d}"

        picks = [
            ("Teaser_Cam2_MC",   lambda st, nm: st < 20.0 and "Cam2" in nm),
            ("Main_Cam3_0410",   lambda st, nm: 225.0 <= st <= 265.0 and "Cam3" in nm),
            ("Main_Cam1_0400",   lambda st, nm: 225.0 <= st <= 265.0 and "Cam1" in nm),
            ("Main_Cam2_0400",   lambda st, nm: 225.0 <= st <= 275.0 and "Cam2" in nm),
            ("Main_Cam3_4K_MC",  lambda st, nm: 100.0 <= st <= 145.0 and "Cam3" in nm),
            ("Main_Cam2_Late",   lambda st, nm: st >= 7200.0 and "Cam2" in nm),
        ]
        tiles = []
        for tag, pred in picks:
            hit = None
            for it in v1_new:
                st = (it.GetStart() - new_tl.GetStartFrame()) / 30.0
                if pred(st, it.GetName()):
                    hit = it
                    break
            if not hit:
                continue
            mid = (hit.GetStart() + hit.GetEnd()) // 2
            tc = frames_to_tc(mid)
            new_tl.SetCurrentTimecode(tc)
            out_j = os.path.join(args.verify_dir, f"mc_{tag}.jpg")
            ok = proj.ExportCurrentFrameAsStill(out_j)
            print(f"Verify Still {tag:18s} @ {tc} ({hit.GetName()}) -> ok={ok}", flush=True)
            if ok and os.path.exists(out_j):
                tiles.append((f"LINKED MC: {tag}", out_j))
        if tiles and has_pil:
            cw, ch = 960, 540
            sheet = Image.new("RGB", (3 * cw, 2 * ch), (15, 15, 18))
            dr = ImageDraw.Draw(sheet)
            for idx, (lbl, pth) in enumerate(tiles[:6]):
                im = Image.open(pth).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)
                ox, oy = (idx % 3) * cw, (idx // 3) * ch
                sheet.paste(im, (ox, oy))
                dr.rectangle([ox, oy, ox + 360, oy + 26], fill=(0, 0, 0))
                dr.text((ox + 8, oy + 6), lbl, fill=(120, 255, 160))
            sh = os.path.join(args.verify_dir, "resolve_multicam_v2_verify.jpg")
            sheet.save(sh, quality=92)
            print("Saved LINKED Multicam v2 QA sheet:", sh, flush=True)

    resolve.OpenPage("edit")
    new_tl.SetCurrentTimecode("00:03:55:00")
    saved = pm.SaveProject()
    if args.drp_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.drp_out)), exist_ok=True)
        exp = pm.ExportProject(proj.GetName(), args.drp_out, False)
        print(f"SaveProject={saved} | ExportProject(.drp)={exp} -> {args.drp_out}", flush=True)
    else:
        print(f"SaveProject={saved}", flush=True)


if __name__ == "__main__":
    main()

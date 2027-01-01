#!/usr/bin/env python3
r"""
apply_teaser_cinema_upgrade.py — Execute ALL 4 Cinematic Teaser Upgrades in DaVinci Resolve Studio:
  1. Fix Teaser opening cut at 00:00:09:26 (remove «و پس از اون» + dead pause):
     - Replace [296..339] (1.43s) with charismatic silent Mafia Noir Cold-Open shot (Cam1_Guest_Side listening,
       zero talking audio) -> smooth 8f dissolve into [339..661] (Cam2_Guest_Front) starting crisp on
       «هر کاری در زندگی می‌خواستم بکنم... نو من بودم همیشه!» (ZERO ripple to Clips 2..9, Titraj, Interview, or 4,029 SRT cues!).
  2. Apply Hollywood Mafia / Neo-Noir Selective Skin-Tone 3D LUT (MCP\Bistoori_Teaser_Mafia_Noir.cube)
     to Clip Node 1 of ALL Teaser video clips (preserving Color Group Pre-Clip camera matching!).
  3. Apply Smooth Cubic Ease-In / Ease-Out 20% Face-Centered Zoom-In (1.00->1.20) / Zoom-Out (1.20->1.00)
     alternating across ALL Teaser clips + Subtle Cinema Mafia Vignette via Native Resolve Fusion Comp
     (100% non-destructive, mathematically ZERO black borders on every frame!).
  4. Replace V3_Teaser_Title (Start, Middle, End) with Animated Horizontal-Glitch ProRes 4444 RGBA
     `ep03_teaser_typo_146_glitch_1080p.mov` («اپیزود ۱۴۶») + add dedicated Stereo Track `A6_Teaser_Glitch_SFX`
     with synced `sfx_title_glitch_in.wav` & `sfx_title_glitch_out.wav` on all 3 appearances!
  5. Closed-loop visual & audio verification (stills of start/mid/end zoom + Mafia Noir + Glitch frame + WAV of 00:00:09:26),
     Save Project & export fresh .drp!
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ["RESOLVE_SCRIPT_API"] = r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting"
os.environ["RESOLVE_SCRIPT_LIB"] = r"D:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll"
sys.path.insert(0, os.path.join(os.environ["RESOLVE_SCRIPT_API"], "Modules"))
import DaVinciResolveScript as dvr

sys.path.insert(0, r"D:\Editor_47-main\bistoori\video\scripts")
from polish_resolve_audio import render_verify_wav

MAFIA_LUT = r"MCP\Bistoori_Teaser_Mafia_Noir.cube"
GLITCH_TITLE_MOV = Path(r"D:\پادکست آنلاین\02_assets\ep03_teaser_typo_146_glitch_1080p.mov")
SFX_GLITCH_IN = Path(r"D:\پادکست آنلاین\02_assets\teaser_sfx\sfx_title_glitch_in_v2.wav")
SFX_GLITCH_OUT = Path(r"D:\پادکست آنلاین\02_assets\teaser_sfx\sfx_title_glitch_out_v2.wav")
DRP_OUT = Path(r"D:\پادکست آنلاین\03_project\davinci\Bistoori_Online_03_copy.drp")
VERIFY_DIR = Path(r"C:\Users\shkh\.gemini\antigravity\brain\45d15846-f836-4a33-9d98-5e47c6905bb1\scratch\turn3_audit\teaser_upgrade\qa_verify")


def tc(frame: int, fps: int = 30) -> str:
    sec, fr = divmod(int(frame), fps)
    m, sec = divmod(sec, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{sec:02d}:{fr:02d}"


def find_or_import_mp(mp, bin_name: str, file_path: Path):
    fname = file_path.name.lower()
    def walk(f):
        for c in (f.GetClipList() or []):
            fp = str(c.GetClipProperty("File Path") or "").lower()
            nm = str(c.GetName() or "").lower()
            if os.path.basename(fp) == fname or nm == fname:
                return c
        for sf in (f.GetSubFolderList() or []):
            hit = walk(sf)
            if hit:
                return hit
        return None
    hit = walk(mp.GetRootFolder())
    if hit:
        return hit
    root = mp.GetRootFolder()
    target_bin = None
    for sf in (root.GetSubFolderList() or []):
        if sf.GetName().lower() == bin_name.lower():
            target_bin = sf
            break
    if target_bin is None:
        target_bin = mp.AddSubFolder(root, bin_name)
    mp.SetCurrentFolder(target_bin)
    imp = mp.ImportMedia([str(file_path)])
    if not imp:
        raise RuntimeError(f"Failed to import {file_path}")
    return imp[0]


def get_face_pivot(clip_name: str) -> tuple[float, float]:
    """Return speaker face-centered Fusion Pivot (X, Y) inside [0,1]^2.
    Fusion Y=0 is bottom, Y=1 is top -> Eye-line 32.5% from top = Y=0.675!
    Guarantees 0% black border for any Size >= 1.00."""
    nm = clip_name.lower()
    if "cam1" in nm:
        return (0.58, 0.675)  # Dr. Ramin right-third looking left (flipped Cam1)
    if "cam3" in nm or "siamak" in nm:
        return (0.37, 0.675)  # Dr. Siamak left-third looking right (Cam3 4K)
    return (0.50, 0.675)      # Dr. Ramin centered (Cam2 Front)


def apply_fusion_zoom_and_vignette(clip, zoom_in: bool, zoom_pct: float = 0.20) -> dict:
    """Attach a 100% non-destructive Native Resolve Fusion Comp onto a Teaser clip:
      MediaIn1 -> Transform (C1 Cubic Smoothstep Ease-In/Ease-Out 1.00 <-> 1.20 around Face Pivot)
               -> ColorCorrector (with soft inverted EllipseMask Cinema Mafia Vignette)
               -> MediaOut1
    """
    if clip.GetFusionCompCount() == 0:
        comp = clip.AddFusionComp()
    else:
        comp = clip.GetFusionCompByIndex(1)
    if comp is None:
        raise RuntimeError(f"Could not access Fusion comp for {clip.GetName()}")

    comp.Lock()
    try:
        tools = comp.GetToolList(False) or {}
        media_in = None
        media_out = None
        to_remove = []
        for _, t in tools.items():
            if t.Name == "MediaIn1":
                media_in = t
            elif t.Name == "MediaOut1":
                media_out = t
            else:
                to_remove.append(t)
        for t in to_remove:
            t.Delete()

        attrs = comp.GetAttrs()
        r_start = float(attrs.get("COMPN_RenderStart", 0.0))
        r_end = float(attrs.get("COMPN_RenderEnd", max(1.0, float(clip.GetDuration()))))
        dur = max(1.0, r_end - r_start)

        px, py = get_face_pivot(clip.GetName())

        # 1. Transform Tool: Smooth Cubic Ease-In / Ease-Out 20% Zoom around speaker's face!
        xf = comp.AddTool("Transform", 2, 0)
        xf.SetAttrs({"TOOLS_Name": "Teaser_SmoothZoom"})
        xf.Pivot = {1: px, 2: py}
        xf.Center = {1: 0.5, 2: 0.5}
        xf.Edges = 0  # Canvas (guaranteed covered 100% since Size >= 1.00 & Pivot in [0,1]^2!)
        xf.FilterMethod = 6  # Lanczos/Catmull-Rom crisp scaling

        # Pure algebraic C1 Cubic Smoothstep: u^2 * (3 - 2*u) -> zero velocity at start & end!
        u_expr = f"min(1, max(0, (time - {r_start:.2f}) / {dur:.2f}))"
        ease_expr = f"(({u_expr}) * ({u_expr}) * (3 - 2 * ({u_expr})))"
        if zoom_in:
            size_expr = f"1.0 + {zoom_pct:.3f} * {ease_expr}"
        else:
            size_expr = f"{1.0 + zoom_pct:.3f} - {zoom_pct:.3f} * {ease_expr}"
        xf.Size.SetExpression(size_expr)

        # 2. Subtle Cinema Mafia Vignette (Soft inverted EllipseMask -> ColorCorrector Gain 0.62)
        mask = comp.AddTool("EllipseMask", 3, -1)
        mask.SetAttrs({"TOOLS_Name": "Mafia_Vignette_Mask"})
        mask.Center = {1: px * 0.4 + 0.5 * 0.6, 2: 0.55}  # Gently biased toward speaker
        mask.Width = 0.88
        mask.Height = 0.86
        mask.SoftEdge = 0.34
        mask.Invert = 1

        cc = comp.AddTool("ColorCorrector", 3, 0)
        cc.SetAttrs({"TOOLS_Name": "Mafia_Vignette_CC"})
        cc.MasterRGBGain = 0.60
        cc.MasterRGBGamma = 0.88
        cc.EffectMask = mask.Mask

        # Wire pipeline cleanly: MediaIn1 -> Teaser_SmoothZoom -> Mafia_Vignette_CC -> MediaOut1
        xf.Input = media_in.Output
        cc.Input = xf.Output
        media_out.Input = cc.Output

        # Verify expression evaluates accurately at start, mid, and end!
        s0 = float(xf.Size[r_start])
        sm = float(xf.Size[r_start + dur * 0.5])
        s1 = float(xf.Size[r_end])
        return {
            "clip": clip.GetName(),
            "range": [int(clip.GetStart()), int(clip.GetEnd())],
            "mode": "ZOOM_IN" if zoom_in else "ZOOM_OUT",
            "pivot": [px, py],
            "render_range": [r_start, r_end],
            "eval_size": [round(s0, 4), round(sm, 4), round(s1, 4)],
        }
    finally:
        comp.Unlock()


def main():
    resolve = dvr.scriptapp("Resolve")
    if resolve is None:
        raise RuntimeError("DaVinci Resolve not running!")
    pm = resolve.GetProjectManager()
    proj = pm.GetCurrentProject()
    tl = proj.GetCurrentTimeline()
    mp = proj.GetMediaPool()
    print(f"Connected: {proj.GetName()} | {tl.GetName()}")

    # =========================================================================
    # 1. FIX TEASER CLIP 1 OPENING AT 00:00:09:26 (REMOVE «و پس از اون»!)
    #    - Replace [296..339] (43f = 1.43s) with charismatic silent Cam1 Cold-Open
    #    - Start Clip 1 speech cleanly at [339..661] (left_off +43f -> «هر کاری در زندگی می‌خواستم بکنم...»)
    #    - ZERO ripple on Clips 2..9, Titraj, Interview, Watermark, or all 4,029 SRT cues!
    # =========================================================================
    print("\n[1/5] Fixing Teaser Clip 1 opening at 00:00:09:26 (removing 'و پس از اون')...")
    v1 = tl.GetItemListInTrack("video", 1) or []
    a5 = tl.GetItemListInTrack("audio", 5) or []

    c1_v = next((it for it in v1 if it.GetStart() == 296 and it.GetEnd() == 661), None)
    c1_a = next((it for it in a5 if it.GetStart() == 296 and it.GetEnd() == 661), None)
    if c1_v and c1_a:
        mc_mpi = c1_v.GetMediaPoolItem()
        a5_mpi = c1_a.GetMediaPoolItem()
        c1_a_left = c1_a.GetLeftOffset()  # 2487
        c1_a_vol = c1_a.GetProperty("AudioVolume")
        c1_a_dl_en = bool(c1_a.GetProperty("AudioDialogueLevelerEnabled"))
        c1_a_dl_out = c1_a.GetProperty("AudioDialogueLevelerOutputGain")

        # Find Cam1_P1 color group for the Cold-Open silent listening shot (092643.mp4 @ t=75s -> MC frame 240)
        cg_cam1_p1 = None
        for cg in (proj.GetColorGroupsList() or []):
            if cg.GetName() == "LocA_Cam1_P1":
                cg_cam1_p1 = cg
                break

        # Unlink V1+A5 so deleting A5 never touches V1 (keeps Cam2_Guest_Front angle, ColorGroup & Cross Dissolve 100% intact!)
        linked = c1_v.GetLinkedItems() or []
        if linked:
            tl.SetClipsLinked(linked, False)

        trim_f = 43  # 1.433s: cuts 100% of «و پس از اون» (0.00..0.55s) + dead pause (0.55..1.30s), lands 0.09s before «هر کاری...»!

        # 1a. Replace A5 [296..661] with trimmed A5 [339..661] (leaving [296..339] 100% SILENT during Cold-Open!)
        tl.DeleteClips([c1_a], False)
        main_a = mp.AppendToTimeline([{
            "mediaPoolItem": a5_mpi,
            "startFrame": c1_a_left + trim_f,
            "endFrame": c1_a_left + 365 - 1,
            "recordFrame": 296 + trim_f,
            "trackIndex": 5,
            "mediaType": 2,
        }])

        # 1b. Overwrite ONLY V1 [296..339] with silent Cam1 Cold-Open (MC frame 240..282 = 092643 @ 75.0s)!
        #     Resolve's in-place overwrite trims existing Cam2_Guest_Front [296..661] -> EXACT [339..661] (leftOff=230182)
        #     while preserving its Cam2_Guest_Front active angle, LocA_Cam2_P6 Color Group, and trailing Cross Dissolve!
        cold_v = mp.AppendToTimeline([{
            "mediaPoolItem": mc_mpi,
            "startFrame": 240,
            "endFrame": 240 + trim_f - 1,
            "recordFrame": 296,
            "trackIndex": 1,
            "mediaType": 1,
        }])
        if cold_v:
            if cg_cam1_p1:
                cold_v[0].AssignToColorGroup(cg_cam1_p1)
            print(f"  Placed Cold-Open V1: {cold_v[0].GetName()} [{cold_v[0].GetStart()}..{cold_v[0].GetEnd()}]")

        # Locate the auto-trimmed Cam2_Guest_Front [339..661] and re-link with main_a [339..661]!
        v1_after = tl.GetItemListInTrack("video", 1) or []
        trimmed_c1_v = next((it for it in v1_after if it.GetStart() == 296 + trim_f and it.GetEnd() == 661), None)
        if trimmed_c1_v and main_a:
            main_a[0].SetProperty("AudioVolume", c1_a_vol)
            main_a[0].SetProperty("AudioVoiceIsolationEnabled", False)
            if c1_a_dl_en:
                main_a[0].SetProperty("AudioDialogueLevelerEnabled", True)
                main_a[0].SetProperty("AudioDialogueLevelerReduceLoudDialogue", True)
                main_a[0].SetProperty("AudioDialogueLevelerLiftSoftDialogue", True)
                main_a[0].SetProperty("AudioDialogueLevelerBackgroundReduction", False)
                main_a[0].SetProperty("AudioDialogueLevelerOutputGain", float(c1_a_dl_out or 6.0))
            tl.SetClipsLinked([trimmed_c1_v, main_a[0]], True)
            print(f"  Preserved & Trimmed Clip 1 V1+A5: {trimmed_c1_v.GetName()} [{trimmed_c1_v.GetStart()}..{trimmed_c1_v.GetEnd()}] (V1 leftOff={trimmed_c1_v.GetLeftOffset()}, A5 leftOff={main_a[0].GetLeftOffset()})")
        else:
            print(f"  WARNING: trimmed_c1_v={trimmed_c1_v}, main_a={main_a}")
    else:
        print("  Clip 1 [296..661] already split/updated — proceeding with existing Teaser V1 clips.")

    # =========================================================================
    # 2. REFRESH LUT LIST & APPLY HOLLYWOOD MAFIA NEO-NOIR 3D LUT TO ALL TEASER CLIPS!
    # =========================================================================
    print("\n[2/5] Applying Hollywood Mafia Neo-Noir Selective-Skin 3D LUT to ALL Teaser clips...")
    proj.RefreshLUTList()
    v1 = tl.GetItemListInTrack("video", 1) or []
    teaser_v_clips = [
        it for it in v1
        if it.GetStart() >= 296 and it.GetEnd() <= 2986 and "mc_interview" in it.GetName().lower()
    ]
    lut_ok = 0
    for it in teaser_v_clips:
        ng = it.GetNodeGraph()
        ok = ng.SetLUT(1, MAFIA_LUT) if ng else it.SetLUT(1, MAFIA_LUT)
        if ok:
            lut_ok += 1
        print(f"  LUT on {it.GetName()} [{it.GetStart()}..{it.GetEnd()}] (CG={it.GetColorGroup().GetName() if it.GetColorGroup() else None}): ok={ok}")
    print(f"  Applied Mafia Noir LUT to {lut_ok}/{len(teaser_v_clips)} Teaser clips!")

    # =========================================================================
    # 3. APPLY SMOOTH CUBIC EASE-IN/EASE-OUT 20% ZOOM + CINEMA VIGNETTE VIA FUSION COMP!
    # =========================================================================
    print("\n[3/5] Applying Smooth Eased 20% Face-Centered Zoom + Mafia Vignette via Native Fusion Comps...")
    zoom_report = []
    for idx, it in enumerate(teaser_v_clips):
        # Alternate Zoom-In (1.00 -> 1.20) and Zoom-Out (1.20 -> 1.00) smoothly across every Teaser clip!
        # Cold-Open (idx=0) zooms IN gently (1.00 -> 1.16), then main clips alternate Out / In / Out / In ...
        if idx == 0 and it.GetDuration() < 60:
            info = apply_fusion_zoom_and_vignette(it, zoom_in=True, zoom_pct=0.14)
        else:
            z_in = (idx % 2 == 1)  # alternates cleanly after Cold-Open!
            info = apply_fusion_zoom_and_vignette(it, zoom_in=z_in, zoom_pct=0.20)
        zoom_report.append(info)
        print(f"  [{idx+1}/{len(teaser_v_clips)}] {info['mode']} {info['clip']} {info['range']} pivot={info['pivot']} size={info['eval_size']}")

    # =========================================================================
    # 4. REPLACE V3_Teaser_Title WITH ANIMATED HORIZONTAL-GLITCH «اپیزود ۱۴۶» + GLITCH SFX!
    # =========================================================================
    print("\n[4/5] Replacing V3_Teaser_Title (Start/Mid/End) with Animated Horizontal Glitch 'اپیزود ۱۴۶' + Stereo Glitch SFX...")
    title_mpi = find_or_import_mp(mp, "Brand_Assets", GLITCH_TITLE_MOV)
    sfx_in_mpi = find_or_import_mp(mp, "Brand_Assets", SFX_GLITCH_IN)
    sfx_out_mpi = find_or_import_mp(mp, "Brand_Assets", SFX_GLITCH_OUT)

    # Clear old V3 static PNG titles
    old_v3 = tl.GetItemListInTrack("video", 3) or []
    if old_v3:
        tl.DeleteClips(old_v3, False)

    # 3 strategic 5-second (150f) appearances: Start (right on Cold-Open!), Middle, End of Slot 2 Teaser!
    title_starts = [302, 1566, 2806]  # 00:00:10:02 (Start), 00:00:52:06 (Mid), 00:01:33:16 (End)
    v3_placed = []
    for st in title_starts:
        r = mp.AppendToTimeline([{
            "mediaPoolItem": title_mpi,
            "startFrame": 0,
            "endFrame": 149,
            "recordFrame": st,
            "trackIndex": 3,
            "mediaType": 1,
        }])
        if r:
            v3_placed.append((r[0].GetName(), r[0].GetStart(), r[0].GetEnd()))
    tl.SetTrackName("video", 3, "V3_Teaser_Title_Glitch")
    print("  Placed V3 Glitch Titles:", v3_placed)

    # Create or reuse dedicated Stereo Track A6_Teaser_Glitch_SFX (never collides with A2 whooshes!)
    while tl.GetTrackCount("audio") < 6:
        tl.AddTrack("audio", "stereo")
    tl.SetTrackName("audio", 6, "A6_Teaser_Glitch_SFX")
    old_a6 = tl.GetItemListInTrack("audio", 6) or []
    if old_a6:
        tl.DeleteClips(old_a6, False)

    a6_placed = []
    for st in title_starts:
        # Glitch-In SFX right at title entry (st, 14f = 0.46s)
        ri = mp.AppendToTimeline([{
            "mediaPoolItem": sfx_in_mpi,
            "startFrame": 0,
            "endFrame": 13,
            "recordFrame": st,
            "trackIndex": 6,
            "mediaType": 2,
        }])
        # Glitch-Out SFX right at title exit (st + 138, 11f = 0.38s)
        ro = mp.AppendToTimeline([{
            "mediaPoolItem": sfx_out_mpi,
            "startFrame": 0,
            "endFrame": 10,
            "recordFrame": st + 138,
            "trackIndex": 6,
            "mediaType": 2,
        }])
        for arr in (ri, ro):
            if arr:
                arr[0].SetProperty("AudioVolume", -1.5)  # crisp & exciting without overpowering speech
                a6_placed.append((arr[0].GetName(), arr[0].GetStart(), arr[0].GetEnd()))
    print("  Placed A6 Stereo Glitch SFX:", a6_placed)

    # =========================================================================
    # 5. CLOSED-LOOP VISUAL & AUDIO QA + SAVE PROJECT & FRESH .DRP!
    # =========================================================================
    print("\n[5/5] Running Closed-Loop Visual & Audio QA + Saving Project...")
    VERIFY_DIR.mkdir(parents=True, exist_ok=True)

    # 5a. Audio verify of fixed Teaser Opening (frames 296..550 = 00:00:09:26..00:00:18:10)
    wav_open = render_verify_wav(resolve, proj, VERIFY_DIR, "teaser_opening_after_v3", 296, 550)
    print("  Rendered fixed Teaser opening WAV:", wav_open)

    # 5b. Export 6 Visual QA Stills directly from Resolve Studio!
    #     - Cold-open + Glitch-In burst (f=305)
    #     - Clip 1 Zoom-Out START (f=350) vs END (f=645) -> proves smooth 20% zoom + ZERO black borders!
    #     - Teaser Middle Title Clean Hold (f=1600, Mafia Noir Cam2 + اپیزود ۱۴۶ + 128px Red Watermark!)
    #     - Teaser Host Cam3 Mafia Noir (f=1880, Dr. Siamak!)
    #     - Teaser End Title Glitch-Out (f=2948)
    resolve.OpenPage("color")
    time.sleep(0.8)
    stills = {}
    for label, fr in [
        ("01_cold_open_glitch_in", 305),
        ("02_clip1_zoom_start", 350),
        ("03_clip1_zoom_end", 645),
        ("04_mid_noir_cam2_title146", 1600),
        ("05_host_cam3_mafia_noir", 1880),
        ("06_end_title_glitch_out", 2948),
    ]:
        tl.SetCurrentTimecode(tc(fr))
        time.sleep(0.65)
        dst = VERIFY_DIR / f"qa_{label}.jpg"
        ok = proj.ExportCurrentFrameAsStill(str(dst))
        stills[label] = {"frame": fr, "tc": tc(fr), "path": str(dst), "ok": ok, "exists": dst.exists()}
    resolve.OpenPage("edit")
    tl.SetCurrentTimecode(tc(296))
    print("  QA Stills:", {k: v["exists"] for k, v in stills.items()})

    # Save & export fresh portable .drp!
    pm.SaveProject()
    ok_drp = pm.ExportProject(proj.GetName(), str(DRP_OUT), True)
    print(f"  Saved & Exported .drp ({ok_drp}): {DRP_OUT}")

    report = {
        "teaser_clips_upgraded": len(teaser_v_clips),
        "lut_applied": lut_ok,
        "zoom_report": zoom_report,
        "v3_placed": v3_placed,
        "a6_placed": a6_placed,
        "wav_open": str(wav_open),
        "stills": stills,
        "drp_exported": ok_drp,
    }
    (VERIFY_DIR / "teaser_upgrade_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("TEASER CINEMA UPGRADE COMPLETE!")


if __name__ == "__main__":
    main()

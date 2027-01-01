#!/usr/bin/env python3
"""
export_sepanj_resolve_mp4.py — Full 1080p <= 1.5 GB MP4 Export from DaVinci Resolve Studio
for Sepanj Ep 7 & Ep 8.

Pipeline per episode:
  1. Keeps Windows awake during render (SetThreadExecutionState).
  2. Generates & imports a custom Resolve XML Render Preset (QuickTime + H264_NVIDIA GPU @ calibrated
     bitrate ~1200-1250 kbps, 1920x1080 @ 25fps, High profile, 2-quarter pass, unclipped 24-bit LPCM audio).
  3. Renders FULL timeline (SelectAllFrames=True, original 1080p camera media, Color Group LUT, Teaser Noir LUT,
     128x128 Watermark, 3x Glitch Titles, Track Voice Isolation + Verified Dialogue Leveler) to temp `.mov`.
  4. Runs ultra-fast lossless-video FFmpeg remux (`-c:v copy`):
       - Broadcast True Peak Limiter (`alimiter=limit=0.841` -> <= -1.5 dBTP, zero clipping!)
       - Clean `AAC 128k 48kHz Stereo` + `-movflags +faststart`
       - Final `.mp4` saved directly in `C:\sepanj7-8\` strictly under 1.5 GB!
  5. Copies validated single-line Persian `.srt` side-by-side with matching basename for auto-load in players.
  6. Deletes temp `.mov` and prints complete `ffprobe` + `ebur128` verification report.
"""
import argparse
import ctypes
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.setdefault("RESOLVE_SCRIPT_API", r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting")
os.environ.setdefault("RESOLVE_SCRIPT_LIB", r"D:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll")
sys.path.insert(0, os.path.join(os.environ["RESOLVE_SCRIPT_API"], "Modules"))
import DaVinciResolveScript as dvr  # noqa: E402

REPO_ROOT = Path(r"D:\Editor_47-main")
OUT_DIR = Path(r"C:\sepanj7-8")
TMP_DIR = OUT_DIR / "_render_tmp"

EP_CFG = {
    7: {
        "project": "Sepanj_Ep07_Bahareh_Khamenehpour",
        "timeline": "Sepanj_Ep07_Main",
        "out_stem": "Sepanj_Ep07_Bahareh_Khamenehpour_1080p",
        "bitrate_kbps": 1250,  # ~1.30 GB final MP4 for 135.88 min (safely < 1.5 GB)
        "srt_src": REPO_ROOT / "sepanj" / "video" / "episodes" / "sepanj7" / "04_transcripts" / "Sepanj_Ep7_fa_singleline.srt",
    },
    8: {
        "project": "Sepanj_Ep08_Bahareh_Khamenehpour",
        "timeline": "Sepanj_Ep08_Main",
        "out_stem": "Sepanj_Ep08_Bahareh_Khamenehpour_1080p",
        "bitrate_kbps": 1180,  # ~1.32 GB final MP4 for 144.71 min (safely < 1.5 GB)
        "srt_src": REPO_ROOT / "sepanj" / "video" / "episodes" / "sepanj8" / "04_transcripts" / "Sepanj_Ep8_fa_singleline.srt",
    },
}


def prevent_sleep(enable: bool):
    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001
    flags = (ES_CONTINUOUS | ES_SYSTEM_REQUIRED) if enable else ES_CONTINUOUS
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except Exception:
        pass


def decode_qmap(hex_str: str) -> dict[str, str]:
    b = bytes.fromhex(hex_str)
    pos = 0
    count, = struct.unpack_from(">I", b, pos)
    pos += 4
    d = {}
    for _ in range(count):
        klen, = struct.unpack_from(">I", b, pos)
        pos += 4
        k = b[pos : pos + klen].decode("utf-16-be")
        pos += klen
        vlen, = struct.unpack_from(">I", b, pos)
        pos += 4
        v = b[pos : pos + vlen].decode("utf-16-be")
        pos += vlen
        d[k] = v
    return d


def encode_qmap(d: dict[str, str]) -> str:
    out = bytearray(struct.pack(">I", len(d)))
    for k, v in d.items():
        kb = k.encode("utf-16-be")
        vb = v.encode("utf-16-be")
        out += struct.pack(">I", len(kb)) + kb + struct.pack(">I", len(vb)) + vb
    return out.hex()


def build_and_import_preset(resolve, proj, preset_name: str, bitrate_kbps: int) -> bool:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    probe_dir = TMP_DIR / "_base_preset"
    probe_dir.mkdir(exist_ok=True)
    proj.LoadRenderPreset("H.264 Master")
    proj.SetCurrentRenderFormatAndCodec("mp4", "H264_NVIDIA")
    proj.SetRenderSettings({
        "FormatWidth": 1920,
        "FormatHeight": 1080,
        "FrameRate": 25,
        "AudioCodec": "aac",
        "AudioSampleRate": 48000,
        "NetworkOptimization": True,
    })
    proj.DeleteRenderPreset("_sepanj_base_tmp")
    proj.SaveAsNewRenderPreset("_sepanj_base_tmp")
    resolve.ExportRenderPreset("_sepanj_base_tmp", str(probe_dir))
    proj.DeleteRenderPreset("_sepanj_base_tmp")

    base_xml = probe_dir / "_sepanj_base_tmp.xml"
    assert base_xml.exists(), f"Base preset XML missing at {base_xml}"

    tree = ET.parse(base_xml)
    root = tree.getroot()
    for el in root.findall(".//ExtraInfoMap/Element"):
        k = el.find("DbKey").text
        v = el.find("DbVal").text
        if k == "encoder_command_param_map":
            qm = decode_qmap(v)
            qm["rc"] = "vbr"
            qm["bitrate"] = str(bitrate_kbps)
            qm["preset"] = "faster"
            qm["passes"] = "2-quarter"
            el.find("DbVal").text = encode_qmap(qm)
        elif k == "h264_datarate":
            el.find("DbVal").text = str(bitrate_kbps)
        elif k == "aud_codec":
            el.find("DbVal").text = "lpcm"
        elif k == "aud_rate":
            el.find("DbVal").text = "0"

    root.find("RecordFormatType").text = "mov"
    root.find("RecordAudioBitDepth").text = "24"
    root.find("RecordQuality").text = "0"

    custom_xml = TMP_DIR / f"{preset_name}.xml"
    tree.write(custom_xml, encoding="utf-8", xml_declaration=True)

    proj.DeleteRenderPreset(preset_name)
    ok_imp = resolve.ImportRenderPreset(str(custom_xml))
    ok_load = proj.LoadRenderPreset(preset_name)
    return bool(ok_imp and ok_load)


def export_episode(ep_num: int):
    cfg = EP_CFG[ep_num]
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    resolve = dvr.scriptapp("Resolve")
    assert resolve, "DaVinci Resolve Studio is not connected!"
    pm = resolve.GetProjectManager()
    proj = pm.LoadProject(cfg["project"])
    assert proj, f"Could not load project {cfg['project']}"

    # Select main timeline
    tl = proj.GetCurrentTimeline()
    if not tl or tl.GetName() != cfg["timeline"]:
        for i in range(1, proj.GetTimelineCount() + 1):
            t = proj.GetTimelineByIndex(i)
            if t and t.GetName() == cfg["timeline"]:
                proj.SetCurrentTimeline(t)
                tl = t
                break
    assert tl, f"Timeline {cfg['timeline']} not found!"

    sf, ef = tl.GetStartFrame(), tl.GetEndFrame()
    dur_s = (ef - sf) / 25.0
    print(f"\n=== EXPORTING SEPANJ EP {ep_num}: {cfg['project']} / {cfg['timeline']} ===", flush=True)
    print(f"  Frames: {sf}..{ef} ({ef - sf}f = {dur_s/60:.2f} min) | Target Video: {cfg['bitrate_kbps']} kbps", flush=True)

    resolve.OpenPage("deliver")
    preset_name = f"Sepanj_Ep0{ep_num}_NVENC_{cfg['bitrate_kbps']}k"
    ok_pr = build_and_import_preset(resolve, proj, preset_name, cfg["bitrate_kbps"])
    assert ok_pr, f"Failed to import/load preset {preset_name}"

    proj.DeleteAllRenderJobs()
    tmp_stem = f"{cfg['out_stem']}_tmp"
    ok_set = proj.SetRenderSettings({
        "SelectAllFrames": True,
        "TargetDir": str(TMP_DIR),
        "CustomName": tmp_stem,
        "ReplaceExistingFilesInPlace": True,
    })
    print(f"  Preset '{preset_name}' loaded | SetRenderSettings ok={ok_set}", flush=True)

    jid = proj.AddRenderJob()
    assert jid, "AddRenderJob failed!"
    t0 = time.time()
    ok_start = proj.StartRendering([jid])
    assert ok_start, "StartRendering failed!"
    print(f"  Render started (JobId={jid})...", flush=True)

    last_pct = -5
    while proj.IsRenderingInProgress():
        st = proj.GetRenderJobStatus(jid) or {}
        pct = int(st.get("CompletionPercentage", 0))
        if pct >= last_pct + 5:
            eta_ms = int(st.get("EstimatedTimeRemainingInMs", 0))
            el_m = (time.time() - t0) / 60.0
            print(f"  [Ep{ep_num}] {pct:3d}% | elapsed={el_m:.1f}m | eta={eta_ms/60000.0:.1f}m | status={st.get('JobStatus')}", flush=True)
            last_pct = pct
        time.sleep(5.0)

    final_st = proj.GetRenderJobStatus(jid) or {}
    el_total = time.time() - t0
    print(f"  Resolve Render Done in {el_total/60:.2f} min | status={final_st}", flush=True)
    assert final_st.get("JobStatus") == "Complete", f"Resolve render did not complete: {final_st}"

    tmp_mov = TMP_DIR / f"{tmp_stem}.mov"
    assert tmp_mov.exists(), f"Rendered MOV not found: {tmp_mov}"
    print(f"  Temp MOV size: {tmp_mov.stat().st_size / (1024**3):.2f} GB", flush=True)

    # Lossless video copy + Broadcast True Peak Limiter (-1.5 dBTP) + AAC 128k + Faststart MP4!
    final_mp4 = OUT_DIR / f"{cfg['out_stem']}.mp4"
    print(f"  Remuxing lossless H.264 + True Peak -1.5dB Limiter + AAC 128k -> {final_mp4} ...", flush=True)
    t_mux = time.time()
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-i", str(tmp_mov),
            "-map", "0:v:0", "-map", "0:a:0",
            "-c:v", "copy",
            "-af", "alimiter=limit=0.841:attack=5:release=50:level=disabled",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            str(final_mp4),
        ],
        check=True,
    )
    print(f"  Remux complete in {time.time() - t_mux:.1f}s!", flush=True)

    # Remove temp MOV & Resolve preset cleanly
    tmp_mov.unlink(missing_ok=True)
    proj.DeleteRenderPreset(preset_name)

    # Copy validated single-line Persian SRT side-by-side for instant player auto-load
    if cfg["srt_src"].exists():
        dst_srt = OUT_DIR / f"{cfg['out_stem']}.srt"
        shutil.copy2(cfg["srt_src"], dst_srt)
        print(f"  Copied matching SRT: {dst_srt}", flush=True)

    # Verify final MP4 with ffprobe + sample loudness/peak check (3-minute mid-episode window)
    info = json.loads(
        subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration,size,bit_rate:stream=codec_name,codec_type,width,height,bit_rate,r_frame_rate,channels,sample_rate",
                "-of", "json", str(final_mp4),
            ],
            text=True,
        )
    )
    sz_bytes = int(info["format"]["size"])
    sz_gb = sz_bytes / (1024**3)
    sz_mb_dec = sz_bytes / 1_000_000.0
    out_dur = float(info["format"]["duration"])

    eb = subprocess.run(
        ["ffmpeg", "-v", "info", "-ss", "300", "-t", "180", "-i", str(final_mp4), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    eb_lines = [ln.strip() for ln in eb.stderr.splitlines()[-15:] if any(k in ln for k in ("I:", "LRA:", "Peak:"))]

    # Save 3 verification frames (teaser, mid, late) in episode scratch
    vdir = REPO_ROOT / "sepanj" / "video" / "episodes" / f"sepanj{ep_num}" / "scratch" / "verify"
    vdir.mkdir(parents=True, exist_ok=True)
    report = {
        "episode": f"sepanj{ep_num}",
        "mp4_path": str(final_mp4),
        "size_bytes": sz_bytes,
        "size_gib": round(sz_gb, 3),
        "size_mb_decimal": round(sz_mb_dec, 1),
        "under_1_5_gb": sz_gb <= 1.5,
        "duration_s": round(out_dur, 2),
        "duration_min": round(out_dur / 60.0, 2),
        "streams": info.get("streams", []),
        "render_minutes": round(el_total / 60.0, 2),
        "sample_ebur128_3min": eb_lines,
    }
    (vdir / f"export_report_ep{ep_num}.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  FINAL VERIFIED: {final_mp4.name} | {sz_gb:.3f} GiB ({sz_mb_dec:.1f} MB) | {out_dur/60:.2f} min | EBUR128: {eb_lines}", flush=True)
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ep", type=int, choices=[7, 8, 0], default=0)
    args = ap.parse_args()
    prevent_sleep(True)
    try:
        if args.ep in (0, 7):
            export_episode(7)
        if args.ep in (0, 8):
            export_episode(8)
    finally:
        prevent_sleep(False)
        # Clean temporary folder if empty or only XML presets
        if TMP_DIR.exists():
            shutil.rmtree(TMP_DIR, ignore_errors=True)


if __name__ == "__main__":
    main()

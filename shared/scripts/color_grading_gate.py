#!/usr/bin/env python3
"""
Universal Opt-In Color Grading Gate, Anti-Redundancy Planner & State CLI for Editor_47
(`shared/scripts/color_grading_gate.py` v1.0).

Purpose:
  1. Enforces the mandatory 1-time user Opt-In Gate across ALL video/visual projects
     ("می‌خوای کالر گریدینگ هم انجام بشه یا نه؟") so agents NEVER run unapproved grading
     and NEVER re-ask once the user decides.
  2. Eliminates redundant/unnecessary work:
     - Reuses raw checksums from `scratch/_raw_manifest.json` (`raw_guard.py`)
     - Caches `ffprobe` metadata per `(path, size, mtime)` in `color_state.json`
     - Detects existing proxies (`03_project/proxies/`) and timeline twins (`project_twin.json`, `build_report.json`)
     - Computes the minimal ordered `stage_plan` (skipping multicam matching, motion tracking, or AE when inapplicable)
     - Extracts 5 temporal sample frames into ONE labeled contact sheet via `shared/scripts/contact_sheet.py`
  3. Maintains versioned `color_state.json` (schema v1.1.0, optimistic locking via `--expected-version`),
     checkpoints, change log, QC tracking with 2-failure mandatory stop, and optional git-safe
     durable decision stamp (`color_grading_decision.json` without local absolute paths).

Pure Python stdlib (uses `ffprobe`/`ffmpeg` when available, optional `PIL`/`numpy` for frame telemetry).
100% non-destructive: NEVER modifies, moves, or overwrites raw media files.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_VERSION = "1.1.0"
PACKAGE_REL_DIR = "packages/color-grading"
STATE_SUBPATH = Path("scratch") / "color_grading" / "color_state.json"
DURABLE_DECISION_FILENAME = "color_grading_decision.json"

VIDEO_EXTS = {
    ".mp4", ".mov", ".mxf", ".mkv", ".avi", ".mts", ".m2ts",
    ".braw", ".r3d", ".crm", ".dng", ".webm", ".ts", ".m4v",
}
IMAGE_EXTS = {".psd", ".psb", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr", ".dpx"}
SKIP_DIR_NAMES = {"proxies", "proxy", "scratch", "backups", "node_modules", ".git", "__pycache__"}

OPT_IN_PROMPT_FA = (
    "آیا می‌خواهید **کالر گریدینگ (تصحیح و یکسان‌سازی رنگ)** هم روی این پروژه/اپیزود انجام شود؟\n"
    "  ۱) خیر — بدون کالرگریدینگ ادامه بده\n"
    "  ۲) بله — تصحیح فنی و یکسان‌سازی دوربین‌ها (وایت‌بالانس، نوردهی، پوست، اسکوپ‌ها و پیوستگی)\n"
    "  ۳) بله — تصحیح فنی + Look خلاقانه (اصلاح فنی جداگانه + طراحی فضای رنگی و look)"
)


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_json(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)
    return path


def _load_json(path: Path) -> dict | None:
    if not path or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def state_file_for(episode_dir: Path) -> Path:
    return episode_dir.resolve() / STATE_SUBPATH


def durable_file_for(durable_state_dir: Path | None) -> Path | None:
    if not durable_state_dir:
        return None
    return durable_state_dir.resolve() / DURABLE_DECISION_FILENAME


def _default_state(episode_dir: Path, module: str | None = None, episode: str | None = None) -> dict:
    ep_name = episode or episode_dir.resolve().name
    proj_id = hashlib.sha1(f"{module or ''}:{ep_name}".encode("utf-8")).hexdigest()[:12]
    return {
        "schema_version": SCHEMA_VERSION,
        "opt_in": {
            "decision": "pending",
            "asked_at": None,
            "decided_at": None,
            "decided_by": None,
            "scope": "none",
            "nle_target": "auto",
            "notes": "",
        },
        "reused_from": {
            "raw_manifest": None,
            "project_twin": None,
            "proxies_dir": None,
            "durable_state": None,
        },
        "stage_plan": [],
        "project": {
            "id": proj_id,
            "name": ep_name,
            "module": module,
            "episode": ep_name,
            "project_type": "other",
            "intent": {
                "description": "",
                "references": [],
                "approved_by": None,
            },
            "deliverable": {
                "dynamic_range": "SDR",
                "color_space": "Rec.709",
                "resolution": "1920x1080",
                "frame_rate": "unknown",
                "codec": "H.264",
            },
            "software": [],
            "protected_slots_or_tracks": [],
            "state_version": 1,
            "status": "pending",
        },
        "assets": [],
        "cameras": [],
        "scenes": [],
        "shots": [],
        "color_pipeline": {
            "working_space": "pending",
            "input_transform_policy": "pending",
            "output_transform": "pending",
            "look_id": None,
            "ocio_config_hash": None,
            "double_transform_check": "pending",
        },
        "checkpoints": [],
        "changes": [],
        "qc": {
            "status": "not_run",
            "failed_attempts": 0,
            "issues": [],
            "reviewed_shots": [],
            "proof_sheets": [],
        },
    }


def detect_reusable_artifacts(episode_dir: Path) -> dict:
    """Discover existing Editor_47 artifacts so color grading never repeats completed work."""
    ep = episode_dir.resolve()
    raw_manifest = None
    for cand in (
        ep / "scratch" / "_raw_manifest.json",
        ep.parent / "scratch" / "_raw_manifest.json",
    ):
        if cand.is_file():
            raw_manifest = str(cand)
            break

    project_twin = None
    for cand in (
        ep / "scratch" / "project_twin.json",
        ep / "scratch" / "build_report.json",
        ep / "scratch" / "project_state.json",
    ):
        if cand.is_file():
            project_twin = str(cand)
            break

    proxies_dir = None
    for cand in (
        ep / "03_project" / "proxies",
        ep / "proxies",
    ):
        if cand.is_dir() and any(cand.iterdir()):
            proxies_dir = str(cand)
            break

    return {
        "raw_manifest": raw_manifest,
        "project_twin": project_twin,
        "proxies_dir": proxies_dir,
    }


def _sync_durable_decision(durable_dir: Path | None, state: dict) -> Path | None:
    """Write a tiny git-safe decision stamp (zero absolute local paths)."""
    df = durable_file_for(durable_dir)
    if not df:
        return None
    opt = state.get("opt_in") or {}
    proj = state.get("project") or {}
    qc = state.get("qc") or {}
    payload = {
        "schema_version": SCHEMA_VERSION,
        "module": proj.get("module"),
        "episode": proj.get("episode") or proj.get("name"),
        "project_type": proj.get("project_type"),
        "decision": opt.get("decision", "pending"),
        "scope": opt.get("scope", "none"),
        "nle_target": opt.get("nle_target", "auto"),
        "project_status": proj.get("status", "pending"),
        "qc_status": qc.get("status", "not_run"),
        "decided_at": opt.get("decided_at"),
        "updated_at": _now_iso(),
        "notes": opt.get("notes", ""),
    }
    return _atomic_write_json(df, payload)


def load_or_recover_state(episode_dir: Path, durable_dir: Path | None = None) -> tuple[dict | None, str]:
    """Load working color_state.json, or recover the opt-in decision from durable state if scratch was wiped."""
    sp = state_file_for(episode_dir)
    st = _load_json(sp)
    if st is not None:
        return st, "working"

    df = durable_file_for(durable_dir)
    dur = _load_json(df) if df else None
    if dur is not None and dur.get("decision") in {"accepted", "declined", "deferred"}:
        recovered = _default_state(
            episode_dir,
            module=dur.get("module"),
            episode=dur.get("episode"),
        )
        recovered["opt_in"].update(
            {
                "decision": dur["decision"],
                "decided_at": dur.get("decided_at"),
                "decided_by": "user",
                "scope": dur.get("scope", "none"),
                "nle_target": dur.get("nle_target", "auto"),
                "notes": dur.get("notes", ""),
            }
        )
        recovered["project"]["project_type"] = dur.get("project_type") or "other"
        recovered["project"]["status"] = dur.get("project_status") or dur["decision"]
        recovered["qc"]["status"] = dur.get("qc_status") or "not_run"
        recovered["reused_from"]["durable_state"] = str(df)
        return recovered, "recovered_from_durable"

    return None, "missing"


def _bump_version(state: dict, expected_version: int | None = None) -> int:
    proj = state.setdefault("project", {})
    cur = int(proj.get("state_version", 1))
    if expected_version is not None and cur != expected_version:
        raise ValueError(
            f"STALE_WRITE_BLOCKED: expected state_version={expected_version}, actual={cur}. "
            "Reload color_state.json before writing."
        )
    nxt = cur + 1
    proj["state_version"] = nxt
    return nxt


# ---------------------------------------------------------------------------
# Anti-Redundancy Stage Planner
# ---------------------------------------------------------------------------

def build_stage_plan(
    state: dict,
    episode_dir: Path,
    *,
    camera_count: int | None = None,
    has_motion: bool = False,
    has_vfx: bool = False,
    has_multiple_lighting: bool = False,
    project_type_override: str | None = None,
    nle_override: str | None = None,
) -> list[dict]:
    opt = state.get("opt_in") or {}
    proj = state.get("project") or {}
    reused = detect_reusable_artifacts(episode_dir)
    state.setdefault("reused_from", {}).update(reused)

    ptype = project_type_override or proj.get("project_type") or "other"
    nle = nle_override or opt.get("nle_target") or "auto"
    scope = opt.get("scope") or "technical_match"
    assets = state.get("assets") or []

    if camera_count is None:
        cam_ids = {a.get("camera_id") for a in assets if a.get("camera_id")}
        if cam_ids:
            camera_count = len(cam_ids)
        elif ptype == "multicam_interview":
            camera_count = 2
        else:
            camera_count = 1

    is_graphics_only = ptype == "motion_graphics" or nle == "remotion"
    plan: list[dict] = []

    # 1. Intake & Conform
    reuse_notes = []
    if reused.get("raw_manifest"):
        reuse_notes.append("reuse _raw_manifest.json checksums")
    if reused.get("proxies_dir"):
        reuse_notes.append("reuse existing 480p proxies")
    if assets and all(a.get("conform_status") != "needs_review" for a in assets):
        intake_status = "reused"
        intake_reason = f"ffprobe metadata already cached for {len(assets)} asset(s)"
    else:
        intake_status = "required"
        intake_reason = "extract/verify real stream metadata & color tags via ffprobe"
    if reuse_notes:
        intake_reason += f" ({'; '.join(reuse_notes)})"
    plan.append({
        "stage": "project_intake_conform",
        "status": intake_status,
        "reference": f"{PACKAGE_REL_DIR}/references/project-intake-conform.md",
        "reason": intake_reason,
    })

    # 2. Scene & Camera Analysis
    if is_graphics_only and scope == "quick_qc":
        plan.append({
            "stage": "scene_camera_analysis",
            "status": "skipped",
            "reference": None,
            "reason": "static graphics/Remotion project in quick_qc mode — no camera map required",
        })
    else:
        reason = "scene breakdown, lighting groups & contact-sheet camera map"
        if reused.get("project_twin"):
            reason += " (reuse timeline/cut map from existing project_twin/build_report)"
        plan.append({
            "stage": "scene_camera_analysis",
            "status": "required",
            "reference": f"{PACKAGE_REL_DIR}/references/scene-camera-analysis.md",
            "reason": reason,
        })

    # 3. Color Science Policy
    plan.append({
        "stage": "color_science_policy",
        "status": "required",
        "reference": f"{PACKAGE_REL_DIR}/references/color-science-policy.md",
        "reason": (
            "lightweight display-referred Rec.709 check (skip RAW/Log/ACES)"
            if is_graphics_only
            else "define input -> working -> output transforms, double-transform audit & separate technical vs look"
        ),
    })

    # 4a. Motion-Aware Grading (ONLY when moving cameras or variable lighting)
    if has_motion and not is_graphics_only:
        plan.append({
            "stage": "motion_aware_grading",
            "status": "required",
            "reference": f"{PACKAGE_REL_DIR}/references/motion-aware-grading.md",
            "reason": "moving camera / dynamic lighting detected — tracking, mask stability & flicker policy required",
        })
    else:
        plan.append({
            "stage": "motion_aware_grading",
            "status": "skipped",
            "reference": None,
            "reason": "locked/static framing — 5-frame temporal stability check in QC is sufficient (no tracking overhead)",
        })

    # 4b. Shot & Camera Matching (ONLY when >=2 cameras or multiple lighting setups)
    if (camera_count >= 2 or has_multiple_lighting or ptype == "multicam_interview") and not is_graphics_only:
        plan.append({
            "stage": "shot_camera_matching",
            "status": "required",
            "reference": f"{PACKAGE_REL_DIR}/references/shot-camera-matching.md",
            "reason": f"camera_count={camera_count}, multiple_lighting={has_multiple_lighting} — cross-camera perceptual matching & location grouping required",
        })
    else:
        plan.append({
            "stage": "shot_camera_matching",
            "status": "skipped",
            "reference": None,
            "reason": "single camera & uniform setup — cross-camera matching skipped",
        })

    # 5a. Primary NLE Application
    if nle in ("resolve", "auto"):
        plan.append({
            "stage": "davinci_resolve_color_workflow",
            "status": "required",
            "reference": f"{PACKAGE_REL_DIR}/references/davinci-resolve-color-workflow.md",
            "reason": "primary Editor_47 NLE: Resolve Color Groups (Pre-Clip), 4-scope proof, brand-slot protection & .drp checkpoint",
        })
        plan.append({
            "stage": "premiere_color_workflow",
            "status": "skipped",
            "reference": None,
            "reason": f"target NLE is {nle}, not Premiere Pro",
        })
    elif nle == "premiere":
        plan.append({
            "stage": "premiere_color_workflow",
            "status": "required",
            "reference": f"{PACKAGE_REL_DIR}/references/premiere-color-workflow.md",
            "reason": "target NLE is Adobe Premiere Pro: Clip Modify, Lumetri separation, scopes & versioned .prproj",
        })
        plan.append({
            "stage": "davinci_resolve_color_workflow",
            "status": "skipped",
            "reference": None,
            "reason": "target NLE is Premiere Pro, not DaVinci Resolve",
        })
    elif nle in ("filmcraft", "remotion"):
        plan.append({
            "stage": f"{nle}_display_referred_pass",
            "status": "required",
            "reference": f"{PACKAGE_REL_DIR}/references/color-science-policy.md",
            "reason": f"target is {nle} — apply lightweight display-referred Rec.709 grading without Resolve/Premiere overhead",
        })
    elif nle == "ae":
        plan.append({
            "stage": "davinci_resolve_color_workflow",
            "status": "skipped",
            "reference": None,
            "reason": "target NLE is After Effects only",
        })

    # 5b. After Effects (ONLY when VFX/Compositing/AE Titraj involved or nle==ae)
    if has_vfx or nle == "ae":
        plan.append({
            "stage": "after_effects_color_workflow",
            "status": "required",
            "reference": f"{PACKAGE_REL_DIR}/references/after-effects-color-workflow.md",
            "reason": "VFX/compositing/AE shots present — OCIO/ACES working space & round-trip check required",
        })
    else:
        plan.append({
            "stage": "after_effects_color_workflow",
            "status": "skipped",
            "reference": None,
            "reason": "no VFX/compositing/AE color shots involved",
        })

    # 6. Independent QC (always required!)
    plan.append({
        "stage": "quality_control",
        "status": "required",
        "reference": f"{PACKAGE_REL_DIR}/references/quality-control.md",
        "reason": "mandatory independent QC (integrity, pipeline, scopes, continuity, temporal, export) + rollback on FAIL",
    })

    # 7. Delivery & Archive
    plan.append({
        "stage": "delivery_archive",
        "status": "required",
        "reference": f"{PACKAGE_REL_DIR}/references/delivery-archive.md",
        "reason": "final delivery from source (never proxy), LUT/OCIO archive, checksums & rollback manifest after QC PASS",
    })

    return plan


# ---------------------------------------------------------------------------
# FFprobe Intake & Raw-Manifest Checksum Reuse
# ---------------------------------------------------------------------------

def _load_raw_manifest_checksums(raw_manifest_path: str | None) -> dict[str, str]:
    """Load filename/normpath -> sha256 map from Editor_47 `raw_guard.py` manifest."""
    if not raw_manifest_path:
        return {}
    data = _load_json(Path(raw_manifest_path))
    if not data:
        return {}
    mapping: dict[str, str] = {}
    entries = data.get("files") if isinstance(data.get("files"), (list, dict)) else data
    if isinstance(entries, dict):
        for k, v in entries.items():
            if isinstance(v, dict) and v.get("sha256"):
                sha = str(v["sha256"])
                mapping[os.path.normcase(os.path.abspath(k))] = sha
                mapping[os.path.basename(k).lower()] = sha
            elif isinstance(v, str) and len(v) == 64:
                mapping[os.path.normcase(os.path.abspath(k))] = v
                mapping[os.path.basename(k).lower()] = v
    elif isinstance(entries, list):
        for item in entries:
            if not isinstance(item, dict):
                continue
            sha = item.get("sha256") or item.get("checksum")
            p = item.get("path") or item.get("file") or item.get("rel_path")
            if sha and p:
                mapping[os.path.normcase(os.path.abspath(str(p)))] = str(sha)
                mapping[os.path.basename(str(p)).lower()] = str(sha)
    return mapping


def _parse_fps(rate_str: str | None) -> float | None:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return None
    try:
        if "/" in rate_str:
            num, den = rate_str.split("/", 1)
            d = float(den)
            return float(num) / d if d != 0 else None
        return float(rate_str)
    except ValueError:
        return None


def _bit_depth_from_pix_fmt(pix_fmt: str | None) -> tuple[int | None, str | None]:
    if not pix_fmt:
        return None, None
    pf = pix_fmt.lower()
    sub = None
    for s in ("444", "422", "420", "411"):
        if s in pf:
            sub = f"4:{s[1]}:{s[2]}"
            break
    if "16" in pf:
        return 16, sub
    if "12" in pf:
        return 12, sub
    if "10" in pf:
        return 10, sub
    if pf.startswith(("yuv", "rgb", "bgr", "rgba", "bgra", "nv12", "nv21", "gray")):
        return 8, sub
    return None, sub


def probe_media_file(path: Path) -> tuple[dict, list[str], str, str]:
    """Run ffprobe on a single media file. Returns (metadata, flags, source_color_space, conform_status)."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return (
            {"container": path.suffix.lstrip(".").lower(), "codec": "unknown"},
            ["FFPROBE_NOT_FOUND"],
            "unknown",
            "needs_review",
        )

    cmd = [
        ffprobe, "-v", "error",
        "-print_format", "json",
        "-show_format", "-show_streams",
        str(path),
    ]
    cp = subprocess.run(cmd, capture_output=True, text=True)
    if cp.returncode != 0:
        return (
            {"container": path.suffix.lstrip(".").lower(), "codec": "decode_error"},
            ["DECODE_OR_PROBE_ERROR"],
            "unknown",
            "needs_review",
        )

    raw = json.loads(cp.stdout or "{}")
    fmt = raw.get("format") or {}
    streams = raw.get("streams") or []
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    flags: list[str] = []
    if not vstream:
        return (
            {"container": fmt.get("format_name", ""), "codec": "no_video_stream"},
            ["NO_VIDEO_STREAM"],
            "unknown",
            "needs_review",
        )

    r_fps_s = vstream.get("r_frame_rate") or "0/0"
    avg_fps_s = vstream.get("avg_frame_rate") or "0/0"
    r_fps = _parse_fps(r_fps_s)
    avg_fps = _parse_fps(avg_fps_s)
    is_vfr = False
    if r_fps and avg_fps and r_fps > 0:
        if abs(r_fps - avg_fps) / r_fps > 0.015:
            is_vfr = True
            flags.append("VFR_DETECTED")

    field_order = (vstream.get("field_order") or "unknown").lower()
    if field_order in ("progressive", ""):
        scan = "progressive"
    elif field_order == "unknown":
        scan = "unknown"
    else:
        scan = "interlaced"
        flags.append(f"INTERLACED:{field_order}")

    rotation = None
    for sd in vstream.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                rotation = int(round(float(sd["rotation"])))
            except (TypeError, ValueError):
                pass
    if rotation is None:
        rot_tag = (vstream.get("tags") or {}).get("rotate")
        if rot_tag is not None:
            try:
                rotation = int(round(float(rot_tag)))
            except (TypeError, ValueError):
                pass
    if rotation and rotation % 360 != 0:
        flags.append(f"ROTATED:{rotation}")

    pix_fmt = vstream.get("pix_fmt")
    bit_depth, subsampling = _bit_depth_from_pix_fmt(pix_fmt)
    if vstream.get("bits_per_raw_sample"):
        try:
            bit_depth = int(vstream["bits_per_raw_sample"])
        except ValueError:
            pass

    primaries = vstream.get("color_primaries")
    transfer = vstream.get("color_transfer")
    matrix = vstream.get("color_space")
    crange = vstream.get("color_range")

    src_cs = "unknown"
    if transfer in ("arib-std-b67", "smpte2084"):
        src_cs = f"HDR/{primaries or 'unknown'}/{transfer}"
        flags.append("HDR_SIGNAL_DETECTED")
    elif primaries == "bt709" and transfer in ("bt709", "iec61966-2-1", None, "unknown"):
        src_cs = "Rec.709"
    elif primaries == "bt2020":
        src_cs = f"BT.2020/{transfer or 'unknown'}"
        flags.append("WIDE_GAMUT_DETECTED")
    elif primaries in (None, "unknown") and transfer in (None, "unknown"):
        src_cs = "unknown"
        flags.append("UNKNOWN_COLOR_TAGS")
    else:
        src_cs = f"{primaries or 'unknown'}/{transfer or 'unknown'}"

    if bit_depth and bit_depth >= 10 and src_cs == "unknown":
        flags.append("POSSIBLE_LOG_10BIT_NEEDS_CONFIRMATION")

    tc = (vstream.get("tags") or {}).get("timecode") or (fmt.get("tags") or {}).get("timecode")
    dur = None
    try:
        dur = round(float(fmt.get("duration") or vstream.get("duration") or 0.0), 3)
    except ValueError:
        dur = None

    metadata = {
        "container": fmt.get("format_name") or path.suffix.lstrip(".").lower(),
        "codec": vstream.get("codec_name") or "unknown",
        "profile": vstream.get("profile"),
        "bit_depth": bit_depth,
        "chroma_subsampling": subsampling,
        "pix_fmt": pix_fmt,
        "width": int(vstream.get("width") or 0),
        "height": int(vstream.get("height") or 0),
        "frame_rate": f"{r_fps:.3f}" if r_fps else r_fps_s,
        "avg_frame_rate": f"{avg_fps:.3f}" if avg_fps else avg_fps_s,
        "is_vfr": is_vfr,
        "duration_s": dur,
        "scan": scan,
        "rotation": rotation or 0,
        "pixel_aspect": vstream.get("sample_aspect_ratio") or "1:1",
        "gamma": transfer,
        "gamut": primaries,
        "color_primaries": primaries,
        "transfer_characteristics": transfer,
        "matrix_coefficients": matrix,
        "color_range": crange,
        "timecode": tc,
        "audio_sample_rate": int(astream["sample_rate"]) if astream and astream.get("sample_rate") else None,
        "audio_channels": int(astream["channels"]) if astream and astream.get("channels") else None,
    }

    needs_review = any(
        f in flags or f.startswith(("INTERLACED:", "HDR_", "POSSIBLE_LOG"))
        for f in ("VFR_DETECTED", "UNKNOWN_COLOR_TAGS", "DECODE_OR_PROBE_ERROR")
    ) or any(f.startswith(("INTERLACED:", "HDR_", "POSSIBLE_LOG")) for f in flags)
    conform_status = "needs_review" if needs_review else "native"
    return metadata, flags, src_cs, conform_status


def discover_media_files(media_dirs: list[Path], explicit_files: list[Path]) -> list[Path]:
    found: list[Path] = []
    seen: set[str] = set()

    def _add(p: Path) -> None:
        if not p.is_file():
            return
        ext = p.suffix.lower()
        if ext not in VIDEO_EXTS and ext not in IMAGE_EXTS:
            return
        key = os.path.normcase(str(p.resolve()))
        if key not in seen:
            seen.add(key)
            found.append(p.resolve())

    for f in explicit_files:
        _add(f)

    for d in media_dirs:
        if not d.is_dir():
            continue
        for root, dirs, files in os.walk(d):
            dirs[:] = [dn for dn in sorted(dirs) if dn.lower() not in SKIP_DIR_NAMES]
            for fn in sorted(files):
                _add(Path(root) / fn)
    return found


# ---------------------------------------------------------------------------
# Temporal Frame Sampler + Contact Sheet + Lightweight Scope Telemetry
# ---------------------------------------------------------------------------

def _measure_still_telemetry(img_path: Path) -> dict | None:
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return None
    try:
        im = Image.open(img_path).convert("RGB").resize((320, 180), Image.Resampling.BILINEAR)
        arr = np.asarray(im, dtype=np.float32) / 255.0
        y = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
        y_ire = y * 100.0
        return {
            "luma_p2_ire": round(float(np.percentile(y_ire, 2)), 1),
            "luma_p50_ire": round(float(np.percentile(y_ire, 50)), 1),
            "luma_p98_ire": round(float(np.percentile(y_ire, 98)), 1),
            "clip_high_pct": round(float(np.mean(y_ire >= 98.5) * 100.0), 2),
            "crush_low_pct": round(float(np.mean(y_ire <= 1.5) * 100.0), 2),
            "mean_rgb": [
                round(float(np.mean(arr[..., 0]) * 255.0), 1),
                round(float(np.mean(arr[..., 1]) * 255.0), 1),
                round(float(np.mean(arr[..., 2]) * 255.0), 1),
            ],
        }
    except Exception:
        return None


def sample_shot_frames(
    episode_dir: Path,
    media_path: Path,
    shot_id: str,
    points: list[float],
    tile_w: int = 640,
    cols: int = 3,
    out_sheet: Path | None = None,
) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH")
    meta, _, _, _ = probe_media_file(media_path)
    dur = meta.get("duration_s") or 0.0
    if dur <= 0:
        raise RuntimeError(f"Could not determine positive duration for {media_path}")

    frames_dir = episode_dir.resolve() / "scratch" / "color_grading" / "frames" / shot_id
    frames_dir.mkdir(parents=True, exist_ok=True)
    labels = ["start", "q25", "middle", "q75", "end"]
    extracted: list[dict] = []
    img_paths: list[str] = []

    for idx, frac in enumerate(points):
        t = max(0.0, min(dur - 0.05, dur * frac))
        reason = labels[idx] if idx < len(labels) else f"p{int(round(frac * 100))}"
        out_img = frames_dir / f"{shot_id}_{idx + 1:02d}_{reason}_{int(round(t))}s.jpg"
        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{t:.3f}", "-i", str(media_path),
            "-frames:v", "1", "-q:v", "2", str(out_img),
        ]
        cp = subprocess.run(cmd, capture_output=True, text=True)
        if cp.returncode == 0 and out_img.is_file():
            img_paths.append(str(out_img))
            telem = _measure_still_telemetry(out_img)
            h = int(t // 3600)
            m = int((t % 3600) // 60)
            s = t % 60
            extracted.append({
                "timecode": f"{h:02d}:{m:02d}:{s:06.3f}",
                "reason": reason,
                "path": str(out_img),
                "telemetry": telem,
            })

    sheet_path = out_sheet or (frames_dir / f"{shot_id}_contact_sheet.jpg")
    stitched = None
    if img_paths:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        try:
            import contact_sheet as cs  # type: ignore
            stitched = cs.build_contact_sheet(img_paths, str(sheet_path), cols=cols, tile_w=tile_w)
        except Exception:
            stitched = None

    # Detect temporal luma shifts across the sampled points
    warnings: list[str] = []
    p50s = [e["telemetry"]["luma_p50_ire"] for e in extracted if e.get("telemetry")]
    if len(p50s) >= 2 and (max(p50s) - min(p50s)) > 8.0:
        warnings.append(f"TEMPORAL_LUMA_SHIFT:{min(p50s):.1f}..{max(p50s):.1f}_IRE")
    if any((e.get("telemetry") or {}).get("clip_high_pct", 0) > 2.0 for e in extracted):
        warnings.append("HIGHLIGHT_CLIPPING_CANDIDATE")

    return {
        "shot_id": shot_id,
        "media": str(media_path),
        "duration_s": dur,
        "frames": extracted,
        "contact_sheet": stitched,
        "temporal_warnings": warnings,
    }


# ---------------------------------------------------------------------------
# CLI Handlers
# ---------------------------------------------------------------------------

def cmd_status(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).resolve()
    dur_dir = Path(args.durable_state_dir).resolve() if args.durable_state_dir else None
    state, source = load_or_recover_state(ep_dir, dur_dir)
    reused = detect_reusable_artifacts(ep_dir)

    if state is None:
        gate_status = "PENDING"
        out = {
            "gate_status": gate_status,
            "state_source": source,
            "state_file": str(state_file_for(ep_dir)),
            "reusable_artifacts": reused,
            "action_required": "ASK_USER_OPT_IN_ONCE",
            "prompt_fa": OPT_IN_PROMPT_FA,
        }
    else:
        opt = state.get("opt_in") or {}
        proj = state.get("project") or {}
        qc = state.get("qc") or {}
        dec = opt.get("decision", "pending")
        if dec == "declined":
            gate_status = "DECLINED"
            action = "SKIP_COLOR_GRADING"
        elif dec == "deferred":
            gate_status = "DEFERRED"
            action = "ASK_BEFORE_FINAL_RENDER"
        elif dec == "accepted":
            if qc.get("status") in {"pass", "conditional"} and proj.get("status") == "delivery":
                gate_status = "COMPLETED"
                action = "SKIP_ALREADY_COMPLETED_UNLESS_USER_REQUESTS_REGRADE"
            else:
                gate_status = "ACCEPTED"
                action = "CONTINUE_COLOR_PIPELINE"
        else:
            gate_status = "PENDING"
            action = "ASK_USER_OPT_IN_ONCE"

        out = {
            "gate_status": gate_status,
            "state_source": source,
            "state_file": str(state_file_for(ep_dir)),
            "state_version": proj.get("state_version", 1),
            "decision": dec,
            "scope": opt.get("scope"),
            "nle_target": opt.get("nle_target"),
            "project_type": proj.get("project_type"),
            "project_status": proj.get("status"),
            "qc_status": qc.get("status"),
            "failed_attempts": qc.get("failed_attempts", 0),
            "assets_cached": len(state.get("assets") or []),
            "reusable_artifacts": reused,
            "action_required": action,
            "prompt_fa": OPT_IN_PROMPT_FA if gate_status == "PENDING" else None,
        }

    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"GATE_STATUS: {out['gate_status']}")
        print(f"action: {out['action_required']}")
        print(f"state_source: {out['state_source']} ({out['state_file']})")
        if out.get("scope"):
            print(
                f"scope: {out['scope']} | nle: {out['nle_target']} | "
                f"project_status: {out['project_status']} | qc: {out['qc_status']} | v{out['state_version']}"
            )
        found_reused = [f"{k}={v}" for k, v in reused.items() if v]
        if found_reused:
            print("reusable_artifacts: " + ", ".join(found_reused))
        if out["gate_status"] == "PENDING":
            print("\n--- پرسش یک‌باره از کاربر ---")
            print(OPT_IN_PROMPT_FA)
    return 0


def cmd_decide(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).resolve()
    dur_dir = Path(args.durable_state_dir).resolve() if args.durable_state_dir else None
    state, _ = load_or_recover_state(ep_dir, dur_dir)
    if state is None:
        state = _default_state(ep_dir, module=args.module, episode=args.episode)
    else:
        prev_dec = (state.get("opt_in") or {}).get("decision")
        if prev_dec in {"accepted", "declined"} and prev_dec != _map_decision(args.decision) and not args.force:
            print(
                f"ERROR: decision is already '{prev_dec}'. Pass --force only if the user explicitly changed their mind.",
                file=sys.stderr,
            )
            return 2
        _bump_version(state)

    mapped = _map_decision(args.decision)
    scope = args.scope
    if not scope:
        scope = "technical_match" if mapped == "accepted" else "none"

    now = _now_iso()
    state["opt_in"].update({
        "decision": mapped,
        "asked_at": state["opt_in"].get("asked_at") or now,
        "decided_at": now,
        "decided_by": "user",
        "scope": scope,
        "nle_target": args.nle or state["opt_in"].get("nle_target") or "auto",
        "notes": args.notes or state["opt_in"].get("notes") or "",
    })
    proj = state["project"]
    if args.module:
        proj["module"] = args.module
    if args.episode:
        proj["episode"] = args.episode
        proj["name"] = args.episode
    if args.project_type:
        proj["project_type"] = args.project_type
    if args.intent:
        proj["intent"]["description"] = args.intent
        proj["intent"]["approved_by"] = "user"
    if args.protected:
        proj["protected_slots_or_tracks"] = [x.strip() for x in args.protected.split(",") if x.strip()]

    proj["status"] = "intake" if mapped == "accepted" else mapped
    reused = detect_reusable_artifacts(ep_dir)
    state["reused_from"].update(reused)

    sp = _atomic_write_json(state_file_for(ep_dir), state)
    dp = _sync_durable_decision(dur_dir, state)

    payload = {
        "ok": True,
        "decision": mapped,
        "scope": scope,
        "nle_target": state["opt_in"]["nle_target"],
        "state_version": proj["state_version"],
        "state_file": str(sp),
        "durable_file": str(dp) if dp else None,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"DECISION_SAVED: {mapped} (scope={scope}, nle={payload['nle_target']}, v{payload['state_version']})")
        print(f"state_file: {sp}")
        if dp:
            print(f"durable_file: {dp}")
    return 0


def _map_decision(raw: str) -> str:
    return {"accept": "accepted", "decline": "declined", "defer": "deferred"}.get(raw, raw)


def cmd_plan(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).resolve()
    dur_dir = Path(args.durable_state_dir).resolve() if args.durable_state_dir else None
    state, _ = load_or_recover_state(ep_dir, dur_dir)
    if state is None:
        print("BLOCKED: Opt-In decision is PENDING. Ask user and run `decide` first.", file=sys.stderr)
        return 3
    dec = (state.get("opt_in") or {}).get("decision", "pending")
    if dec != "accepted":
        print(f"SKIP: Opt-In decision is '{dec}'. Do not run color grading.", file=sys.stderr)
        return 4

    plan = build_stage_plan(
        state,
        ep_dir,
        camera_count=args.camera_count,
        has_motion=args.has_motion,
        has_vfx=args.has_vfx,
        has_multiple_lighting=args.has_multiple_lighting,
        project_type_override=args.project_type,
        nle_override=args.nle,
    )
    state["stage_plan"] = plan
    _bump_version(state)
    sp = _atomic_write_json(state_file_for(ep_dir), state)

    active_refs = []
    for item in plan:
        if item["status"] == "required" and item["reference"] and item["reference"] not in active_refs:
            active_refs.append(item["reference"])

    out = {
        "ok": True,
        "state_version": state["project"]["state_version"],
        "state_file": str(sp),
        "reused_from": state["reused_from"],
        "active_references": active_refs,
        "stage_plan": plan,
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"STAGE_PLAN (v{out['state_version']} | active_refs={len(active_refs)}):")
        for item in plan:
            ref = item["reference"] or "-"
            print(f"  [{item['status'].upper():8s}] {item['stage']:32s} -> {ref}")
            print(f"             reason: {item['reason']}")
    return 0


def cmd_intake(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).resolve()
    dur_dir = Path(args.durable_state_dir).resolve() if args.durable_state_dir else None
    state, _ = load_or_recover_state(ep_dir, dur_dir)
    if state is None:
        print("BLOCKED: Opt-In decision is PENDING. Ask user and run `decide` first.", file=sys.stderr)
        return 3
    if (state.get("opt_in") or {}).get("decision") != "accepted":
        print("SKIP: Opt-In decision is not accepted.", file=sys.stderr)
        return 4

    reused = detect_reusable_artifacts(ep_dir)
    state.setdefault("reused_from", {}).update(reused)
    manifest_shas = _load_raw_manifest_checksums(reused.get("raw_manifest"))

    media_dirs = [Path(d) for d in (args.media_dir or [])]
    explicit_files = [Path(f) for f in (args.files or [])]
    if not media_dirs and not explicit_files:
        default_raw = ep_dir / "01_raw"
        media_dirs = [default_raw if default_raw.is_dir() else ep_dir]

    files = discover_media_files(media_dirs, explicit_files)
    prev_by_path = {
        os.path.normcase(str(a.get("path", ""))): a
        for a in (state.get("assets") or [])
        if a.get("path")
    }

    updated_assets: list[dict] = []
    cached_hits = 0
    probed_now = 0
    fps_set: set[str] = set()

    for idx, fp in enumerate(files, 1):
        norm = os.path.normcase(str(fp))
        st_stat = fp.stat()
        prev = prev_by_path.get(norm)
        if (
            prev
            and prev.get("size_bytes") == st_stat.st_size
            and abs((prev.get("mtime_epoch") or 0) - st_stat.st_mtime) < 1.0
            and not args.force_reprobe
        ):
            asset = prev
            cached_hits += 1
        else:
            meta, flags, src_cs, conform_status = probe_media_file(fp)
            probed_now += 1
            sha = manifest_shas.get(norm) or manifest_shas.get(fp.name.lower())
            sha_src = "raw_manifest" if sha else "skipped"
            if not sha and args.compute_missing_sha:
                sha = _sha256_file(fp)
                sha_src = "computed"
            asset = {
                "asset_id": f"asset_{idx:03d}_{fp.stem[:24]}",
                "path": str(fp),
                "size_bytes": st_stat.st_size,
                "mtime_epoch": round(st_stat.st_mtime, 2),
                "checksum": sha,
                "checksum_source": sha_src,
                "camera_id": None,
                "metadata": meta,
                "source_color_space": src_cs,
                "input_transform": "none" if src_cs == "Rec.709" else "pending",
                "conform_status": conform_status,
                "flags": flags,
            }
        fr = (asset.get("metadata") or {}).get("frame_rate")
        if fr and fr != "0/0":
            fps_set.add(str(fr))
        updated_assets.append(asset)

    global_warnings: list[str] = []
    if len(fps_set) > 1:
        global_warnings.append(f"MIXED_FPS_ACROSS_ASSETS:{sorted(fps_set)}")
    needs_review_count = sum(1 for a in updated_assets if a.get("conform_status") == "needs_review")

    state["assets"] = updated_assets
    state["project"]["status"] = "needs_human_review" if needs_review_count > 0 else "analysis"
    _bump_version(state)
    sp = _atomic_write_json(state_file_for(ep_dir), state)

    summary = {
        "ok": True,
        "state_version": state["project"]["state_version"],
        "state_file": str(sp),
        "total_assets": len(updated_assets),
        "cached_hits": cached_hits,
        "probed_now": probed_now,
        "needs_review": needs_review_count,
        "global_warnings": global_warnings,
        "assets": updated_assets,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(
            f"INTAKE_OK: {len(updated_assets)} asset(s) "
            f"(cached={cached_hits}, probed={probed_now}, needs_review={needs_review_count})"
        )
        for gw in global_warnings:
            print(f"  WARN: {gw}")
        for a in updated_assets:
            m = a["metadata"]
            print(
                f"  - {Path(a['path']).name}: {m.get('width')}x{m.get('height')} @ {m.get('frame_rate')}fps | "
                f"{m.get('codec')} {m.get('bit_depth') or '?'}b {m.get('chroma_subsampling') or '?'} | "
                f"src={a['source_color_space']} | sha={a['checksum_source']} | status={a['conform_status']}"
                + (f" | flags={a['flags']}" if a["flags"] else "")
            )
    return 0


def cmd_sample_frames(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).resolve()
    media = Path(args.media).resolve()
    if not media.is_file():
        print(f"ERROR: media file not found: {media}", file=sys.stderr)
        return 1
    points = [float(x.strip()) for x in args.points.split(",") if x.strip()]
    out_sheet = Path(args.out_sheet).resolve() if args.out_sheet else None
    res = sample_shot_frames(
        ep_dir, media, args.shot_id, points,
        tile_w=args.tile_w, cols=args.cols, out_sheet=out_sheet,
    )

    state, _ = load_or_recover_state(ep_dir)
    if state is not None:
        shots = state.setdefault("shots", [])
        existing = next((s for s in shots if s.get("shot_id") == args.shot_id), None)
        shot_entry = existing or {
            "shot_id": args.shot_id,
            "asset_ids": [str(media)],
            "scene_id": "scene_01",
            "camera_id": args.camera_id,
            "start_timecode": "00:00:00.000",
            "end_timecode": f"{res['duration_s']:.3f}s",
            "camera_motion": "unknown",
            "motion_confidence": 0.0,
            "representative_frames": [],
            "contact_sheet": None,
            "reference_shot_id": None,
            "grade_status": "ungraded",
        }
        shot_entry["representative_frames"] = res["frames"]
        shot_entry["contact_sheet"] = res["contact_sheet"]
        if not existing:
            shots.append(shot_entry)
        _bump_version(state)
        _atomic_write_json(state_file_for(ep_dir), state)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"SAMPLE_FRAMES_OK: {len(res['frames'])} frames | contact_sheet={res['contact_sheet']}")
        if res["temporal_warnings"]:
            print("  TEMPORAL_WARNINGS: " + ", ".join(res["temporal_warnings"]))
    return 0


def cmd_checkpoint(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).resolve()
    state, _ = load_or_recover_state(ep_dir)
    if state is None:
        print("ERROR: color_state.json missing; run `decide` first.", file=sys.stderr)
        return 1
    art = Path(args.artifact).resolve() if args.artifact else None
    sha = _sha256_file(art) if (art and art.is_file()) else None
    ck_id = args.id or f"ckpt_{len(state.get('checkpoints') or []) + 1:03d}_{args.stage}"
    entry = {
        "checkpoint_id": ck_id,
        "created_at": _now_iso(),
        "stage": args.stage,
        "artifact_path": str(art) if art else "",
        "sha256": sha,
        "note": args.note or "",
    }
    state.setdefault("checkpoints", []).append(entry)
    _bump_version(state, expected_version=args.expected_version)
    _atomic_write_json(state_file_for(ep_dir), state)
    if args.json:
        print(json.dumps({"ok": True, "checkpoint": entry, "state_version": state["project"]["state_version"]}, ensure_ascii=False, indent=2))
    else:
        print(f"CHECKPOINT_SAVED: {ck_id} (sha={(sha or '-')[:12]}, v{state['project']['state_version']})")
    return 0


def cmd_record_change(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).resolve()
    state, _ = load_or_recover_state(ep_dir)
    if state is None:
        print("ERROR: color_state.json missing; run `decide` first.", file=sys.stderr)
        return 1
    try:
        new_ver = _bump_version(state, expected_version=args.expected_version)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    change_id = args.change_id or f"chg_{len(state.get('changes') or []) + 1:04d}"
    entry = {
        "change_id": change_id,
        "timestamp": _now_iso(),
        "state_version": new_ver,
        "skill": args.skill,
        "target": args.target,
        "before": json.loads(args.before) if args.before else {},
        "after": json.loads(args.after) if args.after else {},
        "reason": args.reason,
        "evidence": [x.strip() for x in (args.evidence or "").split(",") if x.strip()],
        "tests": [x.strip() for x in (args.tests or "").split(",") if x.strip()],
        "result": args.result,
        "rollback_checkpoint": args.rollback_checkpoint or "",
    }
    state.setdefault("changes", []).append(entry)
    if args.project_status:
        state["project"]["status"] = args.project_status
    _atomic_write_json(state_file_for(ep_dir), state)
    if args.json:
        print(json.dumps({"ok": True, "change": entry, "state_version": new_ver}, ensure_ascii=False, indent=2))
    else:
        print(f"CHANGE_RECORDED: {change_id} ({args.skill} -> {args.target}, result={args.result}, v{new_ver})")
    return 0


def cmd_qc_record(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).resolve()
    dur_dir = Path(args.durable_state_dir).resolve() if args.durable_state_dir else None
    state, _ = load_or_recover_state(ep_dir, dur_dir)
    if state is None:
        print("ERROR: color_state.json missing; run `decide` first.", file=sys.stderr)
        return 1
    try:
        new_ver = _bump_version(state, expected_version=args.expected_version)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    qc = state.setdefault("qc", {"status": "not_run", "failed_attempts": 0, "issues": [], "reviewed_shots": [], "proof_sheets": []})
    qc["status"] = args.status
    if args.proof_sheet:
        if args.proof_sheet not in qc.setdefault("proof_sheets", []):
            qc["proof_sheets"].append(args.proof_sheet)
    if args.reviewed_shots:
        for s in args.reviewed_shots.split(","):
            s = s.strip()
            if s and s not in qc.setdefault("reviewed_shots", []):
                qc["reviewed_shots"].append(s)
    if args.issue:
        for raw_issue in args.issue:
            sev, _, msg = raw_issue.partition(":")
            if not msg:
                sev, msg = "INFO", raw_issue
            qc.setdefault("issues", []).append({
                "severity": sev.strip().upper(),
                "message": msg.strip(),
                "timestamp": _now_iso(),
            })

    stop_triggered = False
    if args.status == "fail":
        qc["failed_attempts"] = int(qc.get("failed_attempts", 0)) + 1
        if qc["failed_attempts"] >= 2:
            state["project"]["status"] = "blocked"
            stop_triggered = True
        else:
            state["project"]["status"] = "rollback"
    elif args.status in {"pass", "conditional"}:
        qc["failed_attempts"] = 0
        state["project"]["status"] = "delivery"
    elif args.status == "needs_review":
        state["project"]["status"] = "needs_human_review"

    _atomic_write_json(state_file_for(ep_dir), state)
    _sync_durable_decision(dur_dir, state)

    payload = {
        "ok": True,
        "qc_status": qc["status"],
        "failed_attempts": qc["failed_attempts"],
        "project_status": state["project"]["status"],
        "mandatory_stop_triggered": stop_triggered,
        "state_version": new_ver,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"QC_RECORDED: {qc['status'].upper()} (failed_attempts={qc['failed_attempts']}, "
            f"project_status={state['project']['status']}, v{new_ver})"
        )
        if stop_triggered:
            print("MANDATORY_STOP: QC failed twice consecutively. STOP, report to user, and await human decision.")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).resolve()
    state, _ = load_or_recover_state(ep_dir)
    if state is None:
        print("ERROR: color_state.json missing.", file=sys.stderr)
        return 1
    ckpts = state.get("checkpoints") or []
    match = next((c for c in ckpts if c.get("checkpoint_id") == args.checkpoint_id), None)
    if not match:
        print(f"ERROR: checkpoint not found: {args.checkpoint_id}", file=sys.stderr)
        return 1
    new_ver = _bump_version(state)
    state["project"]["status"] = "rollback"
    state.setdefault("changes", []).append({
        "change_id": f"rollback_{len(state.get('changes') or []) + 1:04d}",
        "timestamp": _now_iso(),
        "state_version": new_ver,
        "skill": "quality-control",
        "target": args.checkpoint_id,
        "before": {},
        "after": {"restored_checkpoint": args.checkpoint_id, "artifact": match.get("artifact_path")},
        "reason": args.reason,
        "evidence": [],
        "tests": ["rollback_registered"],
        "result": "needs_review",
        "rollback_checkpoint": args.checkpoint_id,
    })
    _atomic_write_json(state_file_for(ep_dir), state)
    print(f"ROLLBACK_RECORDED: target={args.checkpoint_id} | artifact={match.get('artifact_path') or '-'} | v{new_ver}")
    return 0


# ---------------------------------------------------------------------------
# Offline Selftest
# ---------------------------------------------------------------------------

def selftest() -> int:
    checks = 0

    def ok(cond: bool, msg: str) -> None:
        nonlocal checks
        if not cond:
            raise AssertionError(msg)
        checks += 1
        print(f"  ok {checks}: {msg}")

    with tempfile.TemporaryDirectory(prefix="cg_gate_selftest_") as td:
        root = Path(td)
        ep = root / "ep_demo"
        dur = root / "docs" / "state" / "ep_demo"
        (ep / "scratch").mkdir(parents=True)
        (ep / "03_project" / "proxies").mkdir(parents=True)
        (ep / "03_project" / "proxies" / "cam1_proxy.mp4").write_bytes(b"proxy")

        # Fake raw manifest from raw_guard.py
        fake_raw = ep / "01_raw" / "cam1.mp4"
        fake_raw.parent.mkdir(parents=True)
        fake_raw.write_bytes(b"dummy-video-bytes")
        fake_sha = "a" * 64
        (ep / "scratch" / "_raw_manifest.json").write_text(
            json.dumps({"files": {str(fake_raw): {"sha256": fake_sha}}}),
            encoding="utf-8",
        )

        # 1. Status starts PENDING
        st, src = load_or_recover_state(ep, dur)
        ok(st is None and src == "missing", "fresh episode starts with PENDING/missing state")

        # 2. Decline persists to working + durable, and blocks `plan`
        rc = main(["decide", "--episode-dir", str(ep), "--durable-state-dir", str(dur), "--decision", "decline", "--module", "bistoori/video", "--episode", "ep_demo"])
        ok(rc == 0 and (dur / DURABLE_DECISION_FILENAME).is_file(), "decline writes both working and git-safe durable decision")
        dur_data = json.loads((dur / DURABLE_DECISION_FILENAME).read_text(encoding="utf-8"))
        ok("ep_demo" == dur_data["episode"] and str(ep) not in json.dumps(dur_data), "durable decision contains zero local absolute paths")
        rc_plan = main(["plan", "--episode-dir", str(ep)])
        ok(rc_plan == 4, "plan refuses to run when user declined color grading")

        # 3. Changing decision without --force is rejected; with --force succeeds
        rc_noforce = main(["decide", "--episode-dir", str(ep), "--decision", "accept"])
        ok(rc_noforce == 2, "changing an existing decision without --force is blocked")
        rc_accept = main([
            "decide", "--episode-dir", str(ep), "--durable-state-dir", str(dur),
            "--decision", "accept", "--scope", "technical_match", "--nle", "resolve",
            "--project-type", "single_cam", "--protected", "Slot1_Intro,Slot3_Titraj,Slot5_Outro,V2_Watermark",
            "--force",
        ])
        ok(rc_accept == 0, "accept decision with --force succeeds")

        # 4. Anti-redundancy plan skips multicam, motion, premiere & AE for locked single-cam Resolve
        st_acc, _ = load_or_recover_state(ep, dur)
        assert st_acc is not None
        p_single = build_stage_plan(st_acc, ep, camera_count=1, has_motion=False, has_vfx=False)
        by_stage = {x["stage"]: x["status"] for x in p_single}
        ok(
            by_stage["shot_camera_matching"] == "skipped"
            and by_stage["motion_aware_grading"] == "skipped"
            and by_stage["after_effects_color_workflow"] == "skipped"
            and by_stage["davinci_resolve_color_workflow"] == "required",
            "locked single-cam Resolve plan skips matching/motion/AE and activates Resolve",
        )
        ok(
            bool(st_acc["reused_from"]["raw_manifest"]) and bool(st_acc["reused_from"]["proxies_dir"]),
            "plan detects reusable _raw_manifest.json and existing proxies",
        )

        # 5. Multicam + motion + VFX enables matching, motion, and AE
        p_multi = build_stage_plan(
            st_acc, ep, camera_count=3, has_motion=True, has_vfx=True, project_type_override="multicam_interview"
        )
        by_m = {x["stage"]: x["status"] for x in p_multi}
        ok(
            by_m["shot_camera_matching"] == "required"
            and by_m["motion_aware_grading"] == "required"
            and by_m["after_effects_color_workflow"] == "required",
            "multicam + motion + VFX plan activates matching, motion, and AE references",
        )

        # 6. Raw manifest checksum reuse lookup works
        shas = _load_raw_manifest_checksums(st_acc["reused_from"]["raw_manifest"])
        ok(shas.get(os.path.normcase(str(fake_raw.resolve()))) == fake_sha, "_raw_manifest.json SHA-256 reused without rehashing")

        # 7. Checkpoint + optimistic locking + 2-strike QC mandatory stop + rollback
        rc_ck = main(["checkpoint", "--episode-dir", str(ep), "--stage", "pre_grade", "--artifact", str(fake_raw), "--id", "ckpt_pre"])
        ok(rc_ck == 0, "checkpoint saved with artifact SHA-256")

        rc_stale = main([
            "record-change", "--episode-dir", str(ep), "--skill", "davinci-resolve-color-workflow",
            "--target", "LocA_Cam1", "--reason", "WB fix", "--result", "pass", "--expected-version", "999",
        ])
        ok(rc_stale == 2, "stale write with wrong --expected-version is rejected")

        st_now, _ = load_or_recover_state(ep)
        assert st_now is not None
        cur_v = st_now["project"]["state_version"]
        rc_chg = main([
            "record-change", "--episode-dir", str(ep), "--skill", "davinci-resolve-color-workflow",
            "--target", "LocA_Cam1", "--reason", "WB fix", "--result", "pass",
            "--rollback-checkpoint", "ckpt_pre", "--expected-version", str(cur_v),
        ])
        ok(rc_chg == 0, "record-change succeeds with matching --expected-version")

        main(["qc-record", "--episode-dir", str(ep), "--durable-state-dir", str(dur), "--status", "fail", "--issue", "MAJOR:Cam2 green cast"])
        st_f1, _ = load_or_recover_state(ep)
        assert st_f1 is not None
        ok(st_f1["project"]["status"] == "rollback" and st_f1["qc"]["failed_attempts"] == 1, "first QC fail triggers rollback")

        main(["qc-record", "--episode-dir", str(ep), "--durable-state-dir", str(dur), "--status", "fail", "--issue", "MAJOR:Still clipping"])
        st_f2, _ = load_or_recover_state(ep)
        assert st_f2 is not None
        ok(st_f2["project"]["status"] == "blocked" and st_f2["qc"]["failed_attempts"] == 2, "second consecutive QC fail triggers mandatory BLOCKED stop")

        rc_rb = main(["rollback", "--episode-dir", str(ep), "--checkpoint-id", "ckpt_pre", "--reason", "QC failed"])
        ok(rc_rb == 0, "rollback to ckpt_pre recorded cleanly")

        # 8. Recovery from durable decision after scratch/ is deleted
        shutil.rmtree(ep / "scratch")
        st_rec, rec_src = load_or_recover_state(ep, dur)
        ok(
            st_rec is not None and rec_src == "recovered_from_durable" and st_rec["opt_in"]["decision"] == "accepted",
            "decision recovers from git-safe durable file even after scratch/ cleanup",
        )

    print(f"COLOR_GRADING_GATE SELFTEST: OK ({checks} checks)")
    return 0


# ---------------------------------------------------------------------------
# Argument Parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="color_grading_gate.py",
        description="Editor_47 Opt-In Color Grading Gate, Anti-Redundancy Planner & Versioned State CLI",
    )
    ap.add_argument("--selftest", action="store_true", help="Run offline self-test")
    sub = ap.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Check opt-in decision and reusable artifacts")
    p_st.add_argument("--episode-dir", required=True)
    p_st.add_argument("--durable-state-dir", default=None)
    p_st.add_argument("--json", action="store_true")

    p_dec = sub.add_parser("decide", help="Persist user's 1-time opt-in/opt-out decision")
    p_dec.add_argument("--episode-dir", required=True)
    p_dec.add_argument("--decision", required=True, choices=["accept", "decline", "defer"])
    p_dec.add_argument("--scope", choices=["none", "quick_qc", "technical_match", "full_look"], default=None)
    p_dec.add_argument("--nle", choices=["auto", "resolve", "premiere", "ae", "filmcraft", "remotion"], default="auto")
    p_dec.add_argument(
        "--project-type",
        choices=["multicam_interview", "single_cam", "reels_footage", "motion_graphics", "documentary", "film", "commercial", "music_video", "event", "other"],
        default=None,
    )
    p_dec.add_argument("--module", default=None)
    p_dec.add_argument("--episode", default=None)
    p_dec.add_argument("--intent", default=None)
    p_dec.add_argument("--protected", default=None, help="Comma-separated brand slots/tracks never to grade")
    p_dec.add_argument("--durable-state-dir", default=None)
    p_dec.add_argument("--notes", default="")
    p_dec.add_argument("--force", action="store_true")
    p_dec.add_argument("--json", action="store_true")

    p_pl = sub.add_parser("plan", help="Generate minimal anti-redundancy stage plan and active reference list")
    p_pl.add_argument("--episode-dir", required=True)
    p_pl.add_argument("--durable-state-dir", default=None)
    p_pl.add_argument("--camera-count", type=int, default=None)
    p_pl.add_argument("--has-motion", action="store_true")
    p_pl.add_argument("--has-vfx", action="store_true")
    p_pl.add_argument("--has-multiple-lighting", action="store_true")
    p_pl.add_argument("--project-type", default=None)
    p_pl.add_argument("--nle", default=None)
    p_pl.add_argument("--json", action="store_true")

    p_in = sub.add_parser("intake", help="Probe & cache real stream metadata (reuses _raw_manifest.json)")
    p_in.add_argument("--episode-dir", required=True)
    p_in.add_argument("--durable-state-dir", default=None)
    p_in.add_argument("--media-dir", action="append", default=[])
    p_in.add_argument("--files", nargs="*", default=[])
    p_in.add_argument("--compute-missing-sha", action="store_true")
    p_in.add_argument("--force-reprobe", action="store_true")
    p_in.add_argument("--json", action="store_true")

    p_sf = sub.add_parser("sample-frames", help="Extract 5 temporal frames & stitch ONE contact sheet")
    p_sf.add_argument("--episode-dir", required=True)
    p_sf.add_argument("--media", required=True)
    p_sf.add_argument("--shot-id", required=True)
    p_sf.add_argument("--camera-id", default=None)
    p_sf.add_argument("--points", default="0.02,0.25,0.50,0.75,0.98")
    p_sf.add_argument("--tile-w", type=int, default=640)
    p_sf.add_argument("--cols", type=int, default=3)
    p_sf.add_argument("--out-sheet", default=None)
    p_sf.add_argument("--json", action="store_true")

    p_ck = sub.add_parser("checkpoint", help="Register a rollback checkpoint artifact")
    p_ck.add_argument("--episode-dir", required=True)
    p_ck.add_argument("--stage", required=True)
    p_ck.add_argument("--artifact", default=None)
    p_ck.add_argument("--id", default=None)
    p_ck.add_argument("--note", default="")
    p_ck.add_argument("--expected-version", type=int, default=None)
    p_ck.add_argument("--json", action="store_true")

    p_ch = sub.add_parser("record-change", help="Append versioned grade/transform change with optimistic lock")
    p_ch.add_argument("--episode-dir", required=True)
    p_ch.add_argument("--skill", required=True)
    p_ch.add_argument("--target", required=True)
    p_ch.add_argument("--reason", required=True)
    p_ch.add_argument("--result", required=True, choices=["pass", "fail", "needs_review"])
    p_ch.add_argument("--change-id", default=None)
    p_ch.add_argument("--before", default=None, help="JSON object string")
    p_ch.add_argument("--after", default=None, help="JSON object string")
    p_ch.add_argument("--evidence", default=None, help="Comma-separated evidence items")
    p_ch.add_argument("--tests", default=None, help="Comma-separated tests run")
    p_ch.add_argument("--rollback-checkpoint", default=None)
    p_ch.add_argument("--project-status", default=None)
    p_ch.add_argument("--expected-version", type=int, default=None)
    p_ch.add_argument("--json", action="store_true")

    p_qc = sub.add_parser("qc-record", help="Record independent QC outcome (enforces 2-fail mandatory stop)")
    p_qc.add_argument("--episode-dir", required=True)
    p_qc.add_argument("--durable-state-dir", default=None)
    p_qc.add_argument("--status", required=True, choices=["pass", "conditional", "fail", "needs_review"])
    p_qc.add_argument("--issue", action="append", default=[], help="SEVERITY:message (e.g. MAJOR:Cam2 green cast)")
    p_qc.add_argument("--reviewed-shots", default=None)
    p_qc.add_argument("--proof-sheet", default=None)
    p_qc.add_argument("--expected-version", type=int, default=None)
    p_qc.add_argument("--json", action="store_true")

    p_rb = sub.add_parser("rollback", help="Register rollback to an existing checkpoint")
    p_rb.add_argument("--episode-dir", required=True)
    p_rb.add_argument("--checkpoint-id", required=True)
    p_rb.add_argument("--reason", required=True)

    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.command:
        ap.print_help()
        return 1
    dispatch = {
        "status": cmd_status,
        "decide": cmd_decide,
        "plan": cmd_plan,
        "intake": cmd_intake,
        "sample-frames": cmd_sample_frames,
        "checkpoint": cmd_checkpoint,
        "record-change": cmd_record_change,
        "qc-record": cmd_qc_record,
        "rollback": cmd_rollback,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())

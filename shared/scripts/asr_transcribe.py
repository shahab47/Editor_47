"""Universal 3-Tier ASR (Speech-to-Text) Orchestrator for ALL Editor_47 projects.

Enforces the mandatory Editor_47 ASR fallback policy (`shared/docs/asr_policy.md`):
  Tier 1 (Primary)   : TinyASR (`packages/tinyasr`, offline INT4, Persian `fa` / `en-fa`)
  Tier 2 (Secondary) : Active AI Model (e.g., Antigravity native audio listening, or custom AI hook)
  Tier 3 (Tertiary)  : Whisper (`whisper.cpp` CUDA/CPU -> `faster-whisper` -> `whisper` CLI)

If Tier 1 fails or cannot transcribe, control moves to Tier 2; if Tier 2 is unavailable
or fails, control falls back to Tier 3 (Whisper). Every output records `engine`, `tier`,
and the full `attempts` audit trail.

Usage:
  python shared/scripts/asr_transcribe.py status [--json]
  python shared/scripts/asr_transcribe.py transcribe "<media>" [--lang fa] [--out-json ...] [--out-srt ...]
  python shared/scripts/asr_transcribe.py --selftest
"""

from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
TINYASR_PKG_DIR = REPO_ROOT / "packages" / "tinyasr"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if str(TINYASR_PKG_DIR) not in sys.path:
    sys.path.insert(0, str(TINYASR_PKG_DIR))

try:
    from env_config import FFMPEG, FFPROBE  # noqa: E402
except ImportError:
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
    FFPROBE = shutil.which("ffprobe") or "ffprobe"

import run as tinyasr_mod  # noqa: E402  (packages/tinyasr/run.py)

EXIT_NEEDS_AI_TIER2 = 20


# ---------------------------------------------------------------------------
# Discovery helpers (Tier 1 TinyASR, Tier 2 Active AI, Tier 3 Whisper)
# ---------------------------------------------------------------------------

def find_whisper_cpp() -> tuple[Path | None, Path | None]:
    """Locate local whisper.cpp binary and GGML model without hardcoded user paths."""
    candidate_dirs: list[Path] = []
    env_dir = os.environ.get("WHISPER_CPP_DIR")
    if env_dir:
        candidate_dirs.append(Path(env_dir))
    home = Path.home()
    candidate_dirs.extend(
        [
            home / ".cache" / "whisper_cpp_cuda",
            home / ".cache" / "whisper_cpp",
            home / ".cache" / "whisper.cpp",
            REPO_ROOT / "packages" / "whisper" / "runtime_local",
        ]
    )

    cli_path: Path | None = None
    env_bin = os.environ.get("WHISPER_CLI_BIN")
    if env_bin and Path(env_bin).is_file():
        cli_path = Path(env_bin)

    exe_names = ("whisper-cli.exe", "main.exe") if sys.platform == "win32" else ("whisper-cli", "main")
    if cli_path is None:
        for d in candidate_dirs:
            for name in exe_names:
                cand = d / name
                if cand.is_file():
                    cli_path = cand
                    break
            if cli_path is not None:
                break
    if cli_path is None:
        for name in ("whisper-cli", "whisper-cli.exe"):
            w = shutil.which(name)
            if w:
                cli_path = Path(w)
                break

    model_path: Path | None = None
    env_model = os.environ.get("WHISPER_MODEL_PATH")
    if env_model and Path(env_model).is_file():
        model_path = Path(env_model)

    search_dirs = []
    if cli_path is not None:
        search_dirs.append(cli_path.parent)
    search_dirs.extend(candidate_dirs)

    preferred_patterns = (
        "ggml-large-v3-turbo*.bin",
        "ggml-large-v3*.bin",
        "ggml-medium*.bin",
        "ggml-*.bin",
    )
    if model_path is None:
        seen = set()
        for d in search_dirs:
            if not d or str(d) in seen or not d.is_dir():
                continue
            seen.add(str(d))
            for pat in preferred_patterns:
                hits = sorted(glob.glob(str(d / pat)))
                if hits:
                    model_path = Path(hits[0])
                    break
            if model_path is not None:
                break

    return cli_path, model_path


def find_whisper_cli_python() -> str | None:
    """Locate fallback `whisper` CLI or `faster-whisper` Python module."""
    w = shutil.which("whisper") or shutil.which("whisper.exe")
    if w:
        return w
    if importlib.util.find_spec("faster_whisper") is not None:
        return "python:faster_whisper"
    if importlib.util.find_spec("whisper") is not None:
        return "python:whisper"
    return None


def probe_all_tiers() -> dict:
    """Inspect live readiness of all 3 ASR tiers on the current machine."""
    t1 = tinyasr_mod.get_status()
    ai_cmd = os.environ.get("EDITOR47_AI_ASR_CMD", "").strip()
    w_cli, w_model = find_whisper_cpp()
    w_py = find_whisper_cli_python()
    w_ready = bool((w_cli and w_model) or w_py)
    return {
        "policy": "tinyasr -> active_ai_model -> whisper",
        "tier_1_tinyasr": {
            "ready": t1["ready"],
            "binary": t1["binary"],
            "binary_version": t1["binary_version"],
            "models": t1["installed_models"],
            "support_files": t1["support_files"],
        },
        "tier_2_active_ai": {
            "ready": True,
            "mode": "command_hook" if ai_cmd else "agent_native_handoff",
            "hook_configured": bool(ai_cmd),
            "note": "Active AI model (e.g. Antigravity read_file); pass --ai-unavailable to step straight to Tier 3.",
        },
        "tier_3_whisper": {
            "ready": w_ready,
            "whisper_cpp_cli": str(w_cli) if w_cli else None,
            "whisper_cpp_model": str(w_model) if w_model else None,
            "python_fallback": w_py,
        },
    }


def probe_duration_s(media_path: Path) -> float:
    try:
        cp = subprocess.run(
            [
                FFPROBE,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(media_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if cp.returncode == 0 and cp.stdout.strip():
            return float(cp.stdout.strip())
    except Exception:  # noqa: BLE001
        pass
    return 0.0


# ---------------------------------------------------------------------------
# Tier execution backends
# ---------------------------------------------------------------------------

def _validate_transcript_result(res: dict, duration_s: float, allow_empty: bool = False) -> None:
    text = (res.get("text") or "").strip()
    if "\ufffd" in text:
        raise RuntimeError("transcript contains corrupted UTF-8 replacement characters")
    if not allow_empty and duration_s >= 2.0 and not text:
        raise RuntimeError("transcript is empty for non-trivial audio")


def run_tier1_tinyasr(media_path: Path, opts: dict) -> dict:
    res = tinyasr_mod.transcribe_media(
        media_path,
        lang=opts["lang"],
        model=opts["model"],
        beam=opts["beam"],
        threads=opts["threads"],
        use_para=not opts["no_para"],
        channel=opts["channel"],
        start_s=opts["start"],
        duration_s=opts["duration"],
        context_title=opts["context_title"],
        context_desc=opts["context_desc"],
        context_caption=opts["context_caption"],
        context_score=opts["context_score"],
        do_normalize=not opts["no_normalize"],
    )
    dur = float(res.get("audio_duration_s") or probe_duration_s(media_path))
    _validate_transcript_result(res, dur, allow_empty=opts["allow_empty"])
    res["engine"] = "tinyasr"
    res["tier"] = 1
    return res


def prepare_ai_chunks(media_path: Path, out_dir: Path, chunk_min: float = 8.0) -> list[dict]:
    """Slice long media into <=8-minute lightweight mono MP3 chunks for Tier 2 AI native listening."""
    out_dir.mkdir(parents=True, exist_ok=True)
    dur = probe_duration_s(media_path)
    chunk_s = max(60.0, chunk_min * 60.0)
    if dur <= 0 or dur <= chunk_s:
        return [{"index": 1, "start_s": 0.0, "end_s": round(dur, 2), "file": str(media_path)}]

    chunks: list[dict] = []
    idx = 1
    cur = 0.0
    stem = media_path.stem[:40]
    while cur < dur - 0.25:
        seg_dur = min(chunk_s, dur - cur)
        out_mp3 = out_dir / f"{stem}_ai_chunk_{idx:02d}.mp3"
        subprocess.run(
            [
                FFMPEG,
                "-y",
                "-hide_banner",
                "-v",
                "error",
                "-ss",
                f"{cur:.3f}",
                "-i",
                str(media_path),
                "-t",
                f"{seg_dur:.3f}",
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-b:a",
                "32k",
                str(out_mp3),
            ],
            check=True,
        )
        chunks.append(
            {
                "index": idx,
                "start_s": round(cur, 3),
                "end_s": round(cur + seg_dur, 3),
                "file": str(out_mp3),
            }
        )
        cur += seg_dur
        idx += 1
    return chunks


def run_tier2_ai_hook(media_path: Path, ai_cmd_template: str, opts: dict) -> dict:
    """Invoke a configured Tier 2 AI transcription hook command."""
    with tempfile.TemporaryDirectory(prefix="editor47-ai-asr-") as td:
        out_json = Path(td) / "ai_out.json"
        cmd_str = ai_cmd_template.format(
            media=str(media_path),
            lang=opts["lang"],
            out_json=str(out_json),
        )
        cp = subprocess.run(cmd_str, shell=True, capture_output=True, text=True, timeout=600)
        if cp.returncode != 0:
            raise RuntimeError(f"AI hook failed (rc={cp.returncode}): {(cp.stderr or cp.stdout)[-500:]}")
        if out_json.is_file():
            res = json.loads(out_json.read_text(encoding="utf-8"))
        elif cp.stdout.strip().startswith("{"):
            res = json.loads(cp.stdout)
        else:
            res = {"text": cp.stdout.strip(), "words": [], "segments": []}
    dur = float(res.get("audio_duration_s") or probe_duration_s(media_path))
    _validate_transcript_result(res, dur, allow_empty=opts["allow_empty"])
    res["engine"] = "ai"
    res["tier"] = 2
    res.setdefault("language", opts["lang"])
    res.setdefault("source_file", str(media_path))
    res.setdefault("words", [])
    res.setdefault("segments", [])
    return res


def _extract_words_from_whisper_cpp_json(data: dict) -> tuple[str, list[dict], list[dict]]:
    words: list[dict] = []
    segments: list[dict] = []
    hallucinations = {"...", "…", "[موسیقی]", "(موسیقی)", "موسیقی", "زیرنویس", "ممنون از تماشای شما"}

    for seg in data.get("transcription", []):
        seg_s = float(seg["offsets"]["from"]) / 1000.0
        seg_e = float(seg["offsets"]["to"]) / 1000.0
        seg_txt = (seg.get("text") or "").strip()
        if not seg_txt or seg_txt in hallucinations:
            continue

        tokens = [
            tk
            for tk in (seg.get("tokens") or [])
            if not (
                (str(tk.get("text", "")).startswith("[_") and str(tk.get("text", "")).endswith("]"))
                or (str(tk.get("text", "")).startswith("<|") and str(tk.get("text", "")).endswith("|>"))
            )
        ]
        seg_words: list[dict] = []
        cur_txt = ""
        cur_s: float | None = None
        cur_e: float | None = None
        for tk in tokens:
            tx = str(tk.get("text", ""))
            ts = float(tk["offsets"]["from"]) / 1000.0
            te = max(ts, float(tk["offsets"]["to"]) / 1000.0)
            if tx.startswith((" ", "\n")):
                if cur_txt.strip():
                    seg_words.append({"text": cur_txt.strip(), "start": cur_s, "end": cur_e})
                parts = tx.strip().split()
                if not parts:
                    cur_txt, cur_s, cur_e = "", None, None
                elif len(parts) == 1:
                    cur_txt, cur_s, cur_e = parts[0], ts, te
                else:
                    step = max(0.05, te - ts) / len(parts)
                    for idx_p, pw in enumerate(parts[:-1]):
                        seg_words.append(
                            {"text": pw, "start": ts + idx_p * step, "end": ts + (idx_p + 1) * step}
                        )
                    cur_txt, cur_s, cur_e = parts[-1], ts + (len(parts) - 1) * step, te
            else:
                if cur_s is None:
                    cur_s = ts
                cur_e = max(cur_e or te, te)
                cur_txt += tx
        if cur_txt.strip():
            seg_words.append({"text": cur_txt.strip(), "start": cur_s, "end": cur_e})

        if not seg_words or "\ufffd" in " ".join(w["text"] for w in seg_words):
            ws = seg_txt.split()
            total_ch = sum(len(w) for w in ws) or 1
            cur = seg_s
            dur = max(0.1, seg_e - seg_s)
            seg_words = []
            for w in ws:
                wd = dur * (len(w) / total_ch)
                seg_words.append({"text": w, "start": round(cur, 3), "end": round(cur + wd, 3)})
                cur += wd
        else:
            for item in seg_words:
                item["start"] = round(max(seg_s, min(seg_e, float(item["start"]))), 3)
                item["end"] = round(max(item["start"] + 0.04, min(seg_e + 0.05, float(item["end"]))), 3)

        segments.append(
            {
                "start": round(seg_s, 3),
                "end": round(seg_e, 3),
                "text": seg_txt,
                "words": seg_words,
            }
        )
        words.extend(seg_words)

    full_text = " ".join(s["text"] for s in segments).strip()
    return full_text, segments, words


def run_tier3_whisper(media_path: Path, opts: dict) -> dict:
    w_cli, w_model = find_whisper_cpp()
    if w_cli and w_model:
        t0 = time.time()
        with tempfile.TemporaryDirectory(prefix="e47_wcpp_") as td:
            wav_path = Path(td) / "input_16k.wav"
            out_prefix = Path(td) / "out"
            ff_cmd = [FFMPEG, "-y", "-hide_banner", "-v", "error"]
            if opts["start"] is not None and opts["start"] > 0:
                ff_cmd += ["-ss", f"{opts['start']:.3f}"]
            ff_cmd += ["-i", str(media_path)]
            if opts["duration"] is not None and opts["duration"] > 0:
                ff_cmd += ["-t", f"{opts['duration']:.3f}"]
            ff_cmd += ["-vn"]
            if opts["channel"] == "L":
                ff_cmd += ["-af", "pan=mono|c0=c0"]
            elif opts["channel"] == "R":
                ff_cmd += ["-af", "pan=mono|c0=c1"]
            else:
                ff_cmd += ["-ac", "1"]
            ff_cmd += ["-ar", "16000", "-c:a", "pcm_s16le", str(wav_path)]
            subprocess.run(ff_cmd, check=True)

            env = os.environ.copy()
            env["PATH"] = str(w_cli.parent) + os.pathsep + env.get("PATH", "")
            lang_arg = "auto" if opts["lang"].lower() == "auto" else opts["lang"].split("-")[0].lower()
            cmd = [
                str(w_cli),
                "-m",
                str(w_model),
                "-f",
                str(wav_path),
                "-l",
                lang_arg,
                "-t",
                str(max(1, opts["threads"])),
                "-fa",
                "-bs",
                str(max(1, min(5, opts["beam"]))),
                "-bo",
                "2",
                "-mc",
                "32",
                "-et",
                "2.4",
                "-lpt",
                "-1.0",
                "--suppress-nst",
                "--output-json-full",
                "--output-file",
                str(out_prefix),
                "--no-prints",
            ]
            prompt_parts = [p for p in (opts["context_title"], opts["context_desc"], opts["context_caption"]) if p]
            if prompt_parts:
                cmd += ["--prompt", " ".join(prompt_parts)]

            cp = subprocess.run(
                cmd,
                env=env,
                cwd=str(w_cli.parent),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=1800,
            )
            json_out = Path(str(out_prefix) + ".json")
            if cp.returncode != 0 or not json_out.is_file():
                raise RuntimeError(f"whisper-cli failed (rc={cp.returncode}): {cp.stderr[-800:]}")
            raw_data = json.loads(json_out.read_text(encoding="utf-8"))
        elapsed = round(time.time() - t0, 3)
        text, segments, words = _extract_words_from_whisper_cpp_json(raw_data)
        do_norm = not opts["no_normalize"] and opts["lang"].lower().startswith("fa")
        if do_norm:
            text = tinyasr_mod.normalize_persian(text)
            for seg in segments:
                seg["text"] = tinyasr_mod.normalize_persian(seg["text"])
        dur = probe_duration_s(media_path)
        res = {
            "engine": "whisper",
            "whisper_backend": "whisper.cpp",
            "model_file": w_model.name,
            "tier": 3,
            "language": opts["lang"],
            "source_file": str(media_path),
            "audio_duration_s": round(dur, 3),
            "elapsed_s": elapsed,
            "rtf": round(elapsed / dur, 4) if dur > 0 else 0.0,
            "word_count": len(words),
            "text": text,
            "segments": segments,
            "words": words,
        }
        _validate_transcript_result(res, dur, allow_empty=opts["allow_empty"])
        return res

    py_fb = find_whisper_cli_python()
    if py_fb == "python:faster_whisper":
        from faster_whisper import WhisperModel  # type: ignore

        t0 = time.time()
        model = WhisperModel(os.environ.get("FASTER_WHISPER_MODEL", "large-v3-turbo"), compute_type="int8")
        lang_arg = None if opts["lang"].lower() == "auto" else opts["lang"].split("-")[0].lower()
        seg_iter, info = model.transcribe(str(media_path), language=lang_arg, word_timestamps=True)
        segments, words = [], []
        for s in seg_iter:
            sw = [
                {"text": w.word.strip(), "start": round(float(w.start), 3), "end": round(float(w.end), 3)}
                for w in (s.words or [])
                if w.word.strip()
            ]
            segments.append({"start": round(float(s.start), 3), "end": round(float(s.end), 3), "text": s.text.strip(), "words": sw})
            words.extend(sw)
        text = " ".join(s["text"] for s in segments).strip()
        if not opts["no_normalize"] and opts["lang"].lower().startswith("fa"):
            text = tinyasr_mod.normalize_persian(text)
        dur = float(getattr(info, "duration", 0.0) or probe_duration_s(media_path))
        elapsed = round(time.time() - t0, 3)
        res = {
            "engine": "whisper",
            "whisper_backend": "faster-whisper",
            "tier": 3,
            "language": opts["lang"],
            "source_file": str(media_path),
            "audio_duration_s": round(dur, 3),
            "elapsed_s": elapsed,
            "rtf": round(elapsed / dur, 4) if dur > 0 else 0.0,
            "word_count": len(words),
            "text": text,
            "segments": segments,
            "words": words,
        }
        _validate_transcript_result(res, dur, allow_empty=opts["allow_empty"])
        return res

    raise RuntimeError(
        "Whisper (Tier 3) is not available on this system "
        "(neither whisper.cpp + GGML model nor faster-whisper found)."
    )


# ---------------------------------------------------------------------------
# 3-Tier Fallback Orchestrator (injectable backends for offline selftest!)
# ---------------------------------------------------------------------------

def transcribe_with_fallback(
    media_path: Path,
    *,
    engine: str = "auto",
    opts: dict,
    ai_unavailable: bool = False,
    ai_cmd: str = "",
    ai_chunks_dir: Path | None = None,
    tier1_fn=run_tier1_tinyasr,
    tier2_hook_fn=run_tier2_ai_hook,
    tier3_fn=run_tier3_whisper,
) -> tuple[int, dict]:
    """Execute the universal 3-tier ASR order: 1. TinyASR -> 2. Active AI Model -> 3. Whisper."""
    attempts: list[dict] = []

    if engine == "tinyasr":
        order = ("tinyasr",)
    elif engine == "ai":
        order = ("ai",)
    elif engine == "whisper":
        order = ("whisper",)
    else:
        order = ("tinyasr", "ai", "whisper")

    for step in order:
        if step == "tinyasr":
            try:
                res = tier1_fn(media_path, opts)
                attempts.append({"tier": 1, "engine": "tinyasr", "ok": True})
                res["attempts"] = attempts
                res["status"] = "OK"
                return 0, res
            except Exception as exc:  # noqa: BLE001
                attempts.append({"tier": 1, "engine": "tinyasr", "ok": False, "error": str(exc)})
                continue

        if step == "ai":
            hook = (ai_cmd or os.environ.get("EDITOR47_AI_ASR_CMD", "")).strip()
            if hook:
                try:
                    res = tier2_hook_fn(media_path, hook, opts)
                    attempts.append({"tier": 2, "engine": "ai", "ok": True, "mode": "command_hook"})
                    res["attempts"] = attempts
                    res["status"] = "OK"
                    return 0, res
                except Exception as exc:  # noqa: BLE001
                    attempts.append({"tier": 2, "engine": "ai", "ok": False, "mode": "command_hook", "error": str(exc)})
                    continue
            if ai_unavailable:
                attempts.append(
                    {
                        "tier": 2,
                        "engine": "ai",
                        "ok": False,
                        "skipped": True,
                        "reason": "active AI model marked unavailable (--ai-unavailable)",
                    }
                )
                continue

            chunks = (
                prepare_ai_chunks(media_path, ai_chunks_dir)
                if ai_chunks_dir is not None and media_path.is_file()
                else [{"index": 1, "start_s": 0.0, "file": str(media_path)}]
            )
            attempts.append(
                {
                    "tier": 2,
                    "engine": "ai",
                    "ok": False,
                    "handoff": True,
                    "reason": "awaiting active AI model native audio transcription",
                }
            )
            return EXIT_NEEDS_AI_TIER2, {
                "status": "NEEDS_AI_TIER2",
                "tier": 2,
                "engine": "ai",
                "source_file": str(media_path),
                "language": opts["lang"],
                "attempts": attempts,
                "chunks": chunks,
                "instructions": (
                    "Tier 1 (TinyASR) did not succeed. Tier 2 (Active AI Model, e.g. Antigravity) "
                    "should transcribe the listed audio chunk(s) natively via read_file. "
                    "If the active AI model cannot process audio or hits a limit, re-run with "
                    "`--ai-unavailable` to fall back to Tier 3 (Whisper)."
                ),
            }

        if step == "whisper":
            try:
                res = tier3_fn(media_path, opts)
                attempts.append({"tier": 3, "engine": "whisper", "ok": True})
                res["attempts"] = attempts
                res["status"] = "OK"
                return 0, res
            except Exception as exc:  # noqa: BLE001
                attempts.append({"tier": 3, "engine": "whisper", "ok": False, "error": str(exc)})
                continue

    return 1, {
        "status": "FAILED",
        "source_file": str(media_path),
        "language": opts["lang"],
        "attempts": attempts,
        "error": "All configured ASR tiers failed.",
    }


def _import_into_media_twin(episode_dir: Path, media_path: Path, srt_path: Path) -> None:
    twin_py = HERE / "media_twin.py"
    if not twin_py.is_file():
        return
    subprocess.run(
        [
            sys.executable,
            str(twin_py),
            "import-srt",
            "--episode",
            str(episode_dir),
            "--file",
            str(media_path),
            "--srt",
            str(srt_path),
        ],
        check=False,
    )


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

    fake_media = Path("dummy_sample.mp3")
    base_opts = {
        "lang": "fa",
        "model": "auto",
        "beam": 4,
        "threads": 4,
        "channel": "auto",
        "start": None,
        "duration": None,
        "no_para": False,
        "no_normalize": False,
        "allow_empty": False,
        "context_title": "",
        "context_desc": "",
        "context_caption": "",
        "context_score": 1.5,
    }

    def ok_t1(_m, _o):
        return {"engine": "tinyasr", "tier": 1, "text": "سلام دنیا", "words": [{"text": "سلام", "start": 0.0, "end": 0.4}, {"text": "دنیا", "start": 0.4, "end": 0.9}], "segments": []}

    def fail_t1(_m, _o):
        raise RuntimeError("tinyasr unavailable")

    def ok_t2(_m, _cmd, _o):
        return {"engine": "ai", "tier": 2, "text": "متن از مدل هوش مصنوعی", "words": [], "segments": []}

    def fail_t2(_m, _cmd, _o):
        raise RuntimeError("ai quota exceeded")

    def ok_t3(_m, _o):
        return {"engine": "whisper", "tier": 3, "text": "متن از ویسپر", "words": [], "segments": []}

    def fail_t3(_m, _o):
        raise RuntimeError("whisper missing")

    # 1. Tier 1 succeeds -> stops at Tier 1
    rc, res = transcribe_with_fallback(fake_media, opts=base_opts, tier1_fn=ok_t1, tier2_hook_fn=fail_t2, tier3_fn=fail_t3)
    ok(rc == 0 and res["tier"] == 1 and res["engine"] == "tinyasr" and len(res["attempts"]) == 1, "Tier 1 success stops immediately")

    # 2. Tier 1 fails -> hands off to Tier 2 (Active AI Model) with EXIT_NEEDS_AI_TIER2 (20)
    rc, res = transcribe_with_fallback(fake_media, opts=base_opts, tier1_fn=fail_t1, tier3_fn=ok_t3)
    ok(rc == EXIT_NEEDS_AI_TIER2 and res["status"] == "NEEDS_AI_TIER2" and res["tier"] == 2, "Tier 1 failure routes to Tier 2 Active AI handoff")

    # 3. Tier 1 fails + Tier 2 hook succeeds -> returns Tier 2 result
    rc, res = transcribe_with_fallback(fake_media, opts=base_opts, ai_cmd="echo ok", tier1_fn=fail_t1, tier2_hook_fn=ok_t2, tier3_fn=ok_t3)
    ok(rc == 0 and res["tier"] == 2 and res["engine"] == "ai" and len(res["attempts"]) == 2, "Tier 1 failure -> Tier 2 hook success")

    # 4. Tier 1 fails + Tier 2 unavailable -> falls back to Tier 3 (Whisper)
    rc, res = transcribe_with_fallback(fake_media, opts=base_opts, ai_unavailable=True, tier1_fn=fail_t1, tier3_fn=ok_t3)
    ok(rc == 0 and res["tier"] == 3 and res["engine"] == "whisper" and len(res["attempts"]) == 3, "Tier 1 fail + Tier 2 unavailable -> Tier 3 Whisper fallback")

    # 5. Tier 1 fails + Tier 2 hook fails -> falls back to Tier 3 (Whisper)
    rc, res = transcribe_with_fallback(fake_media, opts=base_opts, ai_cmd="fake", tier1_fn=fail_t1, tier2_hook_fn=fail_t2, tier3_fn=ok_t3)
    ok(rc == 0 and res["tier"] == 3 and res["engine"] == "whisper" and not res["attempts"][1]["ok"], "Tier 1 fail + Tier 2 fail -> Tier 3 Whisper fallback")

    # 6. All 3 tiers fail -> clean structured failure with 3 recorded attempts
    rc, res = transcribe_with_fallback(fake_media, opts=base_opts, ai_unavailable=True, tier1_fn=fail_t1, tier3_fn=fail_t3)
    ok(rc == 1 and res["status"] == "FAILED" and len(res["attempts"]) == 3, "All 3 tiers failing reports full audit trail")

    # 7. Probe status structure
    st = probe_all_tiers()
    ok(st["policy"] == "tinyasr -> active_ai_model -> whisper" and "tier_1_tinyasr" in st and "tier_3_whisper" in st, "probe_all_tiers returns 3-tier status")

    print(f"PASS: asr_transcribe selftest ({checks} checks)")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="asr_transcribe.py",
        description="Universal 3-tier ASR orchestrator for Editor_47: 1. TinyASR -> 2. Active AI Model -> 3. Whisper",
    )
    ap.add_argument("--selftest", action="store_true", help="run offline 3-tier fallback self-test")
    sub = ap.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="check readiness of Tier 1 (TinyASR), Tier 2 (Active AI), Tier 3 (Whisper)")
    p_st.add_argument("--json", action="store_true")

    p_tr = sub.add_parser("transcribe", help="transcribe media using 3-tier fallback chain")
    p_tr.add_argument("media", help="input audio or video path")
    p_tr.add_argument("--engine", choices=("auto", "tinyasr", "ai", "whisper"), default="auto")
    p_tr.add_argument("--lang", default="fa", help="language code (default: fa, or 'auto')")
    p_tr.add_argument("--model", default="auto", help="TinyASR model pack (auto, fa, en-fa, ...)")
    p_tr.add_argument("--beam", type=int, default=4)
    p_tr.add_argument("--threads", type=int, default=4)
    p_tr.add_argument("--channel", choices=("auto", "L", "R"), default="auto")
    p_tr.add_argument("--start", type=float, default=None)
    p_tr.add_argument("--duration", type=float, default=None)
    p_tr.add_argument("--no-para", action="store_true")
    p_tr.add_argument("--no-normalize", action="store_true")
    p_tr.add_argument("--allow-empty", action="store_true")
    p_tr.add_argument("--context-title", default="")
    p_tr.add_argument("--context-desc", default="")
    p_tr.add_argument("--context-caption", default="")
    p_tr.add_argument("--context-score", type=float, default=1.5)
    p_tr.add_argument("--ai-unavailable", action="store_true", help="skip Tier 2 handoff and go straight to Tier 3 Whisper if Tier 1 fails")
    p_tr.add_argument("--ai-cmd", default="", help="optional Tier 2 AI CLI hook command ({media}, {lang}, {out_json})")
    p_tr.add_argument("--ai-chunks-dir", default=None, help="optional scratch dir to slice <=8 min MP3 chunks if Tier 2 handoff is needed")
    p_tr.add_argument("--out-json", default=None)
    p_tr.add_argument("--out-srt", default=None)
    p_tr.add_argument("--out-txt", default=None)
    p_tr.add_argument("--single-line", action="store_true", default=True)
    p_tr.add_argument("--max-chars", type=int, default=42)
    p_tr.add_argument("--max-dur", type=float, default=4.2)
    p_tr.add_argument("--episode", default=None, help="optional episode dir to auto-import SRT into media_twin.py (Listen-Once)")
    p_tr.add_argument("--json", action="store_true", help="print JSON payload to stdout")
    return ap


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    ap = build_parser()
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    if args.command == "status":
        st = probe_all_tiers()
        if args.json:
            print(json.dumps(st, ensure_ascii=False, indent=2))
        else:
            print(f"Policy : {st['policy']}")
            t1 = st["tier_1_tinyasr"]
            t2 = st["tier_2_active_ai"]
            t3 = st["tier_3_whisper"]
            print(f"Tier 1 (TinyASR)   : {'READY' if t1['ready'] else 'NOT INSTALLED'} | {t1['binary_version'] or '-'} | models={t1['models']}")
            print(f"Tier 2 (Active AI) : READY ({t2['mode']})")
            print(f"Tier 3 (Whisper)   : {'READY' if t3['ready'] else 'NOT FOUND'} | cli={t3['whisper_cpp_cli'] or t3['python_fallback']} | model={t3['whisper_cpp_model'] or '-'}")
        return 0

    if args.command == "transcribe":
        media = Path(args.media).resolve()
        if not media.is_file():
            print(f"ERROR: media file not found: {media}", file=sys.stderr)
            return 1

        opts = {
            "lang": args.lang,
            "model": args.model,
            "beam": args.beam,
            "threads": args.threads,
            "channel": args.channel,
            "start": args.start,
            "duration": args.duration,
            "no_para": args.no_para,
            "no_normalize": args.no_normalize,
            "allow_empty": args.allow_empty,
            "context_title": args.context_title,
            "context_desc": args.context_desc,
            "context_caption": args.context_caption,
            "context_score": args.context_score,
        }
        chunks_dir = Path(args.ai_chunks_dir).resolve() if args.ai_chunks_dir else None
        rc, res = transcribe_with_fallback(
            media,
            engine=args.engine,
            opts=opts,
            ai_unavailable=args.ai_unavailable,
            ai_cmd=args.ai_cmd,
            ai_chunks_dir=chunks_dir,
        )

        if rc == 0:
            cues = tinyasr_mod.build_cues_from_words(
                res.get("words", []),
                max_chars=args.max_chars,
                max_dur=args.max_dur,
                do_normalize=not args.no_normalize,
                single_line=args.single_line,
            )
            res["cues"] = cues
            srt_text = tinyasr_mod.render_srt(cues)

            if args.out_json:
                out_p = Path(args.out_json).resolve()
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            if args.out_srt:
                out_p = Path(args.out_srt).resolve()
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(srt_text, encoding="utf-8")
                if args.episode:
                    _import_into_media_twin(Path(args.episode).resolve(), media, out_p)
            elif args.episode and cues:
                with tempfile.NamedTemporaryFile("w", suffix=".srt", delete=False, encoding="utf-8") as tf:
                    tf.write(srt_text)
                    tmp_srt = Path(tf.name)
                try:
                    _import_into_media_twin(Path(args.episode).resolve(), media, tmp_srt)
                finally:
                    tmp_srt.unlink(missing_ok=True)
            if args.out_txt:
                out_p = Path(args.out_txt).resolve()
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text((res.get("text") or "") + "\n", encoding="utf-8")

            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(res.get("text") or "")
            return 0

        print(json.dumps(res, ensure_ascii=False, indent=2))
        return rc

    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

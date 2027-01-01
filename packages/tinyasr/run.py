"""Entrypoint CLI for Editor_47 `packages/tinyasr`.

Wraps the locally compiled `runtime_local/tinyasr-cli` binary + FFmpeg streaming
audio decoding (16 kHz mono f32le) so any audio or video format can be transcribed
offline with ~46 MB RAM, word-level timestamps, Persian normalization, and SRT/JSON output.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parents[1]
SHARED_SCRIPTS = REPO_ROOT / "shared" / "scripts"
if str(SHARED_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SHARED_SCRIPTS))

try:
    from env_config import FFMPEG  # noqa: E402
except ImportError:
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

RUNTIME_DIR = PACKAGE_DIR / "runtime_local"
MODELS_DIR = RUNTIME_DIR / "models"
CLI_BIN = RUNTIME_DIR / ("tinyasr-cli.exe" if sys.platform == "win32" else "tinyasr-cli")

PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
POPULAR_MODELS = (
    ("fa", "فارسی خالص (~35.8 MiB gz، دقت FLEURS WER 5.5%)"),
    ("en-fa", "دوزبانه انگلیسی-فارسی (~30.1 MiB gz)"),
    ("en-ru-uk", "انگلیسی-روسی-اوکراینی (~31.9 MiB gz)"),
    ("ar", "عربی (~35 MiB gz)"),
    ("tr", "ترکی استانبولی"),
    ("de", "آلمانی"),
    ("fr", "فرانسوی"),
)


def caller_cwd() -> Path:
    raw = os.environ.get("EDITOR47_PKG_CALLER_CWD")
    return Path(raw).resolve() if raw else Path.cwd()


def resolve_user_path(raw: str | None) -> Path | None:
    if not raw:
        return None
    p = Path(raw)
    if p.is_absolute():
        return p
    return (caller_cwd() / p).resolve()


def installed_models() -> list[str]:
    if not MODELS_DIR.is_dir():
        return []
    return sorted(p.stem for p in MODELS_DIR.glob("*.tzf") if p.is_file())


def support_files_status() -> dict[str, bool]:
    return {
        "silero_vad": (MODELS_DIR / "silero_vad.onnx").is_file(),
        "tinypar": (MODELS_DIR / "tinypar.tpar").is_file(),
        "tinylid": (MODELS_DIR / "tinylid.bin").is_file(),
    }


def resolve_model_file(model_arg: str, lang: str) -> Path:
    if model_arg and model_arg != "auto":
        direct = resolve_user_path(model_arg)
        if direct and direct.is_file():
            return direct
        clean = model_arg.removesuffix(".tzf")
        cand = MODELS_DIR / f"{clean}.tzf"
        if cand.is_file():
            return cand
        raise FileNotFoundError(
            f"TinyASR model '{model_arg}' not found in {MODELS_DIR}. "
            f"Installed: {installed_models()}. Download with: "
            f"python shared/scripts/pkg.py run tinyasr download-model {clean}"
        )

    base_lang = (lang or "fa").split("-")[0].split("_")[0].lower()
    preferred = [base_lang]
    if base_lang == "fa":
        preferred.append("en-fa")
    elif base_lang == "en":
        preferred.extend(["en-fa", "en-ru-uk"])

    for name in preferred:
        cand = MODELS_DIR / f"{name}.tzf"
        if cand.is_file():
            return cand
    # Try any installed pack containing the language prefix
    for name in installed_models():
        parts = [p.lower() for p in name.split("-")]
        if base_lang in parts:
            return MODELS_DIR / f"{name}.tzf"
    raise FileNotFoundError(
        f"No installed TinyASR model supports language '{lang}'. "
        f"Installed: {installed_models()}. Run: python shared/scripts/pkg.py install tinyasr"
    )


def normalize_persian(text: str, strip_trailing_period: bool = False) -> str:
    t = text.replace("\u064a", "\u06cc").replace("\u0643", "\u06a9")
    t = t.replace("\u0629", "\u0647")
    t = t.translate(PERSIAN_DIGITS)
    t = re.sub(r"[ \t]+", " ", t)
    zwnj = "\u200c"
    t = re.sub(r"\b(ن?می)\s+([آ-ی]{2,})", "\\1" + zwnj + "\\2", t)
    t = re.sub(
        r"([آ-ی]{2,})\s+(ها|های|هایی|هایش|هایم|هایشان|تر|ترین)\b",
        "\\1" + zwnj + "\\2",
        t,
    )
    t = re.sub(r"\s+([،؛؟!.])", r"\1", t)
    t = re.sub(r"([،؛؟!])([^\s\u200c»\)])", r"\1 \2", t)
    t = t.strip()
    if strip_trailing_period and t.endswith(".") and not t.endswith("..."):
        t = t[:-1].rstrip()
    return t


def fmt_srt_time(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000.0)))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_cues_from_words(
    words: list[dict],
    max_chars: int = 42,
    max_dur: float = 4.2,
    pause_split: float = 0.45,
    do_normalize: bool = True,
    single_line: bool = True,
) -> list[dict]:
    """Group word timestamps into balanced cues (default: strict single-line Persian)."""
    cues: list[dict] = []
    buf: list[dict] = []

    def flush() -> None:
        if not buf:
            return
        start = float(buf[0]["start"])
        end = float(buf[-1]["end"])
        if end - start < 0.25:
            end = start + 0.50
        raw = ""
        for w in buf:
            wt = str(w.get("text", "")).strip()
            if not wt:
                continue
            if raw and not w.get("join"):
                raw += " "
            raw += wt
        txt = normalize_persian(raw, strip_trailing_period=single_line) if do_normalize else raw.strip()
        if single_line:
            txt = " ".join(txt.splitlines()).strip()
        if txt:
            cues.append({"start": round(start, 3), "end": round(end, 3), "text": txt})
        buf.clear()

    for w in words:
        wt = str(w.get("text", "")).strip()
        if not wt:
            continue
        if buf:
            prev = buf[-1]
            gap = float(w["start"]) - float(prev["end"])
            cur_text = " ".join(str(x["text"]).strip() for x in buf)
            cur_dur = float(w["end"]) - float(buf[0]["start"])
            prev_txt = str(prev["text"]).strip()
            prev_end_sent = prev_txt.endswith((".", "؟", "?", "!", "…"))
            prev_end_comma = prev_txt.endswith(("،", "؛", ","))
            must_split = (
                gap >= pause_split
                or (prev_end_sent and (len(cur_text) >= 14 or (float(prev["end"]) - float(buf[0]["start"])) >= 1.0))
                or (prev_end_comma and (len(cur_text) >= max(24, max_chars - 10) or cur_dur >= 2.8))
                or (len(cur_text) + 1 + len(wt) > max_chars)
                or (cur_dur > max_dur and len(buf) >= 2)
            )
            if must_split:
                flush()
        buf.append(w)
    flush()
    return cues


def render_srt(cues: list[dict]) -> str:
    blocks = []
    for idx, cue in enumerate(cues, start=1):
        blocks.append(
            f"{idx}\n{fmt_srt_time(cue['start'])} --> {fmt_srt_time(cue['end'])}\n{cue['text']}\n"
        )
    return "\n".join(blocks)


def _ffmpeg_pcm_cmd(
    media_path: Path,
    channel: str = "auto",
    start_s: float | None = None,
    duration_s: float | None = None,
) -> list[str]:
    cmd = [FFMPEG, "-hide_banner", "-v", "error"]
    if start_s is not None and start_s > 0:
        cmd += ["-ss", f"{start_s:.3f}"]
    cmd += ["-i", str(media_path)]
    if duration_s is not None and duration_s > 0:
        cmd += ["-t", f"{duration_s:.3f}"]
    cmd += ["-vn"]
    if channel == "L":
        cmd += ["-af", "pan=mono|c0=c0"]
    elif channel == "R":
        cmd += ["-af", "pan=mono|c0=c1"]
    else:
        cmd += ["-ac", "1"]
    cmd += ["-ar", "16000", "-f", "f32le", "-"]
    return cmd


def _run_piped_cli(ffmpeg_cmd: list[str], cli_cmd: list[str], timeout_s: int = 1800) -> dict:
    ff = subprocess.Popen(
        ffmpeg_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert ff.stdout is not None
    cli = subprocess.Popen(
        cli_cmd,
        stdin=ff.stdout,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    ff.stdout.close()  # Allow SIGPIPE / broken pipe propagation if cli exits early
    try:
        cli_out, cli_err = cli.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        cli.kill()
        ff.kill()
        raise RuntimeError(f"tinyasr-cli timed out after {timeout_s}s")
    ff_err = ff.stderr.read() if ff.stderr else b""
    ff_rc = ff.wait(timeout=30)

    if cli.returncode != 0:
        err_msg = cli_err.decode("utf-8", errors="replace").strip()
        ff_msg = ff_err.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"tinyasr-cli failed (rc={cli.returncode}): {err_msg or ff_msg}")
    if ff_rc != 0 and not cli_out.strip():
        raise RuntimeError(f"ffmpeg failed (rc={ff_rc}): {ff_err.decode('utf-8', errors='replace').strip()}")
    text = cli_out.decode("utf-8", errors="replace").strip()
    if not text:
        raise RuntimeError("tinyasr-cli returned empty stdout")
    return json.loads(text)


def detect_language(
    media_path: Path,
    candidates: list[str] | None = None,
    threads: int = 4,
    channel: str = "auto",
) -> dict:
    if not CLI_BIN.is_file():
        raise FileNotFoundError(
            "tinyasr-cli is not installed. Run: python shared/scripts/pkg.py install tinyasr"
        )
    lid_path = MODELS_DIR / "tinylid.bin"
    vad_path = MODELS_DIR / "silero_vad.onnx"
    if not lid_path.is_file():
        raise FileNotFoundError(f"tinylid.bin missing in {MODELS_DIR}")
    cli_cmd = [str(CLI_BIN), "detect-lang", "--lid", str(lid_path), "--threads", str(threads), "--pcm-stdin"]
    if vad_path.is_file():
        cli_cmd += ["--vad", str(vad_path)]
    if candidates:
        cli_cmd += ["--candidates", ",".join(candidates)]
    ff_cmd = _ffmpeg_pcm_cmd(media_path, channel=channel, duration_s=60.0)
    return _run_piped_cli(ff_cmd, cli_cmd, timeout_s=120)


def transcribe_media(
    media_path: Path,
    *,
    lang: str = "fa",
    model: str = "auto",
    beam: int = 4,
    threads: int = 4,
    use_para: bool = True,
    channel: str = "auto",
    start_s: float | None = None,
    duration_s: float | None = None,
    context_title: str = "",
    context_desc: str = "",
    context_caption: str = "",
    context_score: float = 1.5,
    do_normalize: bool = True,
) -> dict:
    if not CLI_BIN.is_file():
        raise FileNotFoundError(
            "tinyasr-cli is not installed. Run: python shared/scripts/pkg.py install tinyasr"
        )
    if not media_path.is_file():
        raise FileNotFoundError(f"media file not found: {media_path}")
    vad_path = MODELS_DIR / "silero_vad.onnx"
    if not vad_path.is_file():
        raise FileNotFoundError(f"silero_vad.onnx missing in {MODELS_DIR}")

    resolved_lang = lang
    detected_info = None
    if resolved_lang.lower() == "auto":
        det = detect_language(media_path, candidates=["fa", "en", "ar", "tr"], threads=threads, channel=channel)
        detected_info = det
        resolved_lang = det.get("language") or "fa"

    model_path = resolve_model_file(model, resolved_lang)
    cli_cmd = [
        str(CLI_BIN),
        "transcribe",
        "--model",
        str(model_path),
        "--vad",
        str(vad_path),
        "--lang",
        resolved_lang,
        "--beam",
        str(max(1, beam)),
        "--threads",
        str(max(1, threads)),
        "--pcm-stdin",
    ]
    para_path = MODELS_DIR / "tinypar.tpar"
    if use_para and para_path.is_file():
        cli_cmd += ["--para", str(para_path)]
    if context_title:
        cli_cmd += ["--context-title", context_title]
    if context_desc:
        cli_cmd += ["--context-desc", context_desc]
    if context_caption:
        cli_cmd += ["--context-caption", context_caption]
    if context_score and context_score > 0:
        cli_cmd += ["--context-score", f"{context_score:.2f}"]

    ff_cmd = _ffmpeg_pcm_cmd(media_path, channel=channel, start_s=start_s, duration_s=duration_s)
    result = _run_piped_cli(ff_cmd, cli_cmd)
    result["model_file"] = model_path.name
    result["source_file"] = str(media_path)
    if detected_info is not None:
        result["detected_language"] = detected_info

    if do_normalize and resolved_lang.lower().startswith("fa"):
        result["raw_text"] = result.get("text", "")
        result["text"] = "\n".join(
            normalize_persian(line) if line.strip() else ""
            for line in result.get("text", "").splitlines()
        ).strip()
        for seg in result.get("segments", []):
            seg["text"] = normalize_persian(seg.get("text", ""))
    return result


def get_status() -> dict:
    bin_ok = CLI_BIN.is_file()
    bin_ver = None
    if bin_ok:
        try:
            cp = subprocess.run([str(CLI_BIN), "--version"], capture_output=True, text=True, timeout=10)
            if cp.returncode == 0:
                bin_ver = cp.stdout.strip()
        except Exception:  # noqa: BLE001
            bin_ver = None
    sup = support_files_status()
    mods = installed_models()
    ready = bool(bin_ok and bin_ver and sup["silero_vad"] and len(mods) > 0)
    return {
        "ready": ready,
        "binary": str(CLI_BIN),
        "binary_exists": bin_ok,
        "binary_version": bin_ver,
        "models_dir": str(MODELS_DIR),
        "installed_models": mods,
        "support_files": sup,
        "ffmpeg": FFMPEG,
    }


def selftest() -> int:
    checks = 0

    def ok(cond: bool, msg: str) -> None:
        nonlocal checks
        if not cond:
            raise AssertionError(msg)
        checks += 1
        print(f"  ok {checks}: {msg}")

    ok(fmt_srt_time(0.0) == "00:00:00,000", "fmt_srt_time zero")
    ok(fmt_srt_time(3661.255) == "01:01:01,255", "fmt_srt_time hours/ms")
    norm = normalize_persian("مي خواهم 123 كتاب ها را ببينم.", strip_trailing_period=True)
    ok("می\u200cخواهم" in norm and "۱۲۳" in norm and "کتاب\u200cها" in norm and not norm.endswith("."), "normalize_persian ZWNJ/digits/period")

    sample_words = [
        {"text": "سلام", "start": 0.10, "end": 0.45},
        {"text": "دوستان", "start": 0.46, "end": 0.90},
        {"text": "عزیز.", "start": 0.91, "end": 1.40},
        {"text": "این", "start": 2.10, "end": 2.30},
        {"text": "تست", "start": 2.31, "end": 2.60},
        {"text": "است.", "start": 2.61, "end": 3.00},
    ]
    cues = build_cues_from_words(sample_words, max_chars=42, single_line=True)
    ok(len(cues) == 2, f"build_cues_from_words splits on pause ({len(cues)} cues)")
    ok(all("\n" not in c["text"] for c in cues), "single-line cues have zero newlines")
    srt = render_srt(cues)
    ok("00:00:00,100 --> 00:00:01,400" in srt and "سلام دوستان عزیز" in srt, "render_srt formats valid SubRip")

    st = get_status()
    ok(isinstance(st, dict) and "ready" in st and "installed_models" in st, "get_status returns structured dict")
    print(f"PASS: tinyasr selftest ({checks} checks)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="tinyasr",
        description="Editor_47 TinyASR offline speech-to-text CLI (Tier 1 ASR)",
    )
    ap.add_argument("--version", action="store_true", help="show installed TinyASR CLI version and models")
    ap.add_argument("--selftest", action="store_true", help="run offline self-test")
    sub = ap.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="check binary and installed models")
    p_st.add_argument("--json", action="store_true")

    sub.add_parser("models", help="list installed and downloadable models")

    p_dl = sub.add_parser("download-model", help="download an additional TinyASR language pack (.tzf.gz)")
    p_dl.add_argument("name", help="model pack name (e.g. fa, en-fa, ar, tr, de, fr)")
    p_dl.add_argument("--force", action="store_true")

    p_lid = sub.add_parser("detect-lang", help="detect spoken language with tinylid")
    p_lid.add_argument("media", help="input audio or video path")
    p_lid.add_argument("--candidates", default="fa,en,ar,tr", help="comma-separated language codes")
    p_lid.add_argument("--threads", type=int, default=4)
    p_lid.add_argument("--channel", choices=("auto", "L", "R"), default="auto")

    p_tr = sub.add_parser("transcribe", help="transcribe audio or video offline")
    p_tr.add_argument("media", help="input audio or video path")
    p_tr.add_argument("--lang", default="fa", help="language code (default: fa; or 'auto' via tinylid)")
    p_tr.add_argument("--model", default="auto", help="model name (auto, fa, en-fa, or path to .tzf)")
    p_tr.add_argument("--beam", type=int, default=4, help="beam width (default: 4; 1=greedy)")
    p_tr.add_argument("--threads", type=int, default=4)
    p_tr.add_argument("--channel", choices=("auto", "L", "R"), default="auto")
    p_tr.add_argument("--start", type=float, default=None, help="optional start offset in seconds")
    p_tr.add_argument("--duration", type=float, default=None, help="optional duration slice in seconds")
    p_tr.add_argument("--no-para", action="store_true", help="disable tinypar paragraphing")
    p_tr.add_argument("--no-normalize", action="store_true", help="keep raw unnormalized text")
    p_tr.add_argument("--context-title", default="", help="high-priority context biasing text (e.g. episode title / guest names)")
    p_tr.add_argument("--context-desc", default="", help="secondary context biasing text (e.g. topic glossary)")
    p_tr.add_argument("--context-caption", default="", help="caption context biasing text")
    p_tr.add_argument("--context-score", type=float, default=1.5)
    p_tr.add_argument("--out-json", default=None, help="write full JSON output to file")
    p_tr.add_argument("--out-srt", default=None, help="write SRT subtitle output to file")
    p_tr.add_argument("--out-txt", default=None, help="write plain UTF-8 transcript to file")
    p_tr.add_argument("--single-line", action="store_true", default=True, help="strict single-line SRT cues (default: on)")
    p_tr.add_argument("--max-chars", type=int, default=42, help="max characters per SRT cue (default: 42)")
    p_tr.add_argument("--max-dur", type=float, default=4.2, help="max seconds per SRT cue (default: 4.2)")
    p_tr.add_argument("--json", action="store_true", help="print full JSON result to stdout")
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

    if args.version:
        st = get_status()
        if not st["binary_exists"]:
            print(
                "tinyasr not installed. Run: python shared/scripts/pkg.py install tinyasr",
                file=sys.stderr,
            )
            return 1
        mods = ", ".join(st["installed_models"]) or "(none)"
        print(f"{st['binary_version'] or 'tinyasr-cli'} | models: {mods}")
        return 0

    if args.command == "status":
        st = get_status()
        if args.json:
            print(json.dumps(st, ensure_ascii=False, indent=2))
        else:
            print(f"ready   : {st['ready']}")
            print(f"binary  : {st['binary_version'] or 'MISSING'} ({st['binary']})")
            print(f"models  : {', '.join(st['installed_models']) or '(none)'}")
            print(f"support : {st['support_files']}")
        return 0 if st["ready"] else 1

    if args.command == "models":
        inst = set(installed_models())
        print("Installed models in runtime_local/models/:")
        for m in sorted(inst):
            sz = (MODELS_DIR / f"{m}.tzf").stat().st_size / (1024 * 1024)
            print(f"  [installed] {m:12} ({sz:.1f} MiB)")
        if not inst:
            print("  (none — run: python shared/scripts/pkg.py install tinyasr)")
        print("\nPopular TelegramMessenger/TinyASR packs:")
        for name, desc in POPULAR_MODELS:
            mark = "installed" if name in inst else "available"
            print(f"  [{mark:9}] {name:12} {desc}")
        return 0

    if args.command == "download-model":
        import install as installer  # local module in same directory

        try:
            rec = installer.download_model_pack(RUNTIME_DIR, args.name, force=args.force)
            print(json.dumps(rec, ensure_ascii=False, indent=2))
            return 0
        except Exception as exc:  # noqa: BLE001
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    if args.command == "detect-lang":
        media = resolve_user_path(args.media)
        assert media is not None
        cands = [c.strip() for c in args.candidates.split(",") if c.strip()]
        try:
            res = detect_language(media, candidates=cands, threads=args.threads, channel=args.channel)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        except Exception as exc:  # noqa: BLE001
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    if args.command == "transcribe":
        media = resolve_user_path(args.media)
        assert media is not None
        try:
            res = transcribe_media(
                media,
                lang=args.lang,
                model=args.model,
                beam=args.beam,
                threads=args.threads,
                use_para=not args.no_para,
                channel=args.channel,
                start_s=args.start,
                duration_s=args.duration,
                context_title=args.context_title,
                context_desc=args.context_desc,
                context_caption=args.context_caption,
                context_score=args.context_score,
                do_normalize=not args.no_normalize,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

        cues = build_cues_from_words(
            res.get("words", []),
            max_chars=args.max_chars,
            max_dur=args.max_dur,
            do_normalize=not args.no_normalize,
            single_line=args.single_line,
        )
        res["cues"] = cues

        if args.out_json:
            out_p = resolve_user_path(args.out_json)
            assert out_p is not None
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if args.out_srt:
            out_p = resolve_user_path(args.out_srt)
            assert out_p is not None
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(render_srt(cues), encoding="utf-8")
        if args.out_txt:
            out_p = resolve_user_path(args.out_txt)
            assert out_p is not None
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text((res.get("text") or "") + "\n", encoding="utf-8")

        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(res.get("text") or "")
        return 0

    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

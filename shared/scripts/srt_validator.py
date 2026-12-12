"""
Shared SubRip (.srt) Validator & Output Path Resolver (`shared/scripts/srt_validator.py`).
Pure Python 3.9+ (zero third-party pip dependencies). Reusable across all subtitle projects
in Editor_47 (e.g., `atiye/reels/`) so formatting, single-line rules, timestamp monotonicity,
jump-cut isolation, media duration checks, and Persian typography stay consistent everywhere.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import env_config  # noqa: E402
import raw_guard  # noqa: E402

TS_RE = re.compile(r"^(\d{2,3}):([0-5]\d):([0-5]\d),(\d{3})\s*-->\s*(\d{2,3}):([0-5]\d):([0-5]\d),(\d{3})(?:\s+.*)?$")
ARABIC_CHAR_RE = re.compile(r"[\u064a\u0643]")
ASCII_DIGIT_RE = re.compile(r"[0-9]")


@dataclass
class SrtCue:
    """Single parsed SubRip cue."""
    index: int
    start_ms: int
    end_ms: int
    lines: List[str]

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms


def to_ms(hours: str, minutes: str, seconds: str, millis: str) -> int:
    return ((int(hours) * 3600) + (int(minutes) * 60) + int(seconds)) * 1000 + int(millis)


def format_ms(ms: int) -> str:
    ms = max(0, int(ms))
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def parse_srt_text(raw_text: str) -> Tuple[List[SrtCue], List[str], List[str]]:
    """Parse SRT content into cues alongside structural errors and warnings."""
    errors: List[str] = []
    warnings: List[str] = []
    cues: List[SrtCue] = []

    if raw_text.startswith("\ufeff"):
        warnings.append("UTF-8 BOM detected; prefer UTF-8 without BOM for maximum tool compatibility.")
        raw_text = raw_text.lstrip("\ufeff")

    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return [], ["SRT file is empty."], warnings

    blocks = re.split(r"\n\s*\n", normalized)
    for pos, block in enumerate(blocks, start=1):
        lines = [ln.rstrip() for ln in block.split("\n")]
        if len(lines) < 3:
            errors.append(f"Block #{pos}: malformed cue (expected at least index, timing, and text).")
            continue

        try:
            idx = int(lines[0].strip())
        except ValueError:
            errors.append(f"Block #{pos}: invalid numeric cue index '{lines[0].strip()}'.")
            continue

        if idx != pos:
            errors.append(f"Cue #{idx}: expected sequential index {pos}, got {idx}.")

        match = TS_RE.match(lines[1].strip())
        if not match:
            errors.append(f"Cue #{idx}: invalid SRT timestamp line '{lines[1].strip()}'.")
            continue

        start_ms = to_ms(*match.groups()[:4])
        end_ms = to_ms(*match.groups()[4:8])
        text_lines = [ln for ln in lines[2:] if ln.strip() != ""]
        if not text_lines:
            errors.append(f"Cue #{idx}: empty subtitle text.")
            continue

        cues.append(SrtCue(index=idx, start_ms=start_ms, end_ms=end_ms, lines=text_lines))

    return cues, errors, warnings


def probe_media_duration_ms(media_path: Path) -> int:
    """Return total duration of an audio/video file in milliseconds via ffprobe."""
    cmd = [
        env_config.FFPROBE,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    out = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT).strip()
    return int(round(float(out) * 1000.0))


def resolve_output_srt_path(input_path: Path, suffix: str = "_Reels") -> Path:
    """
    Resolve safe `.srt` destination strictly inside the source file's directory.
    - Audio/video `clip.mp3` -> `clip.srt` (or `clip_Reels.srt` if `clip.srt` exists or is protected)
    - Raw `.srt` draft `seq.srt` -> `seq_Reels.srt` (never overwrites input)
    """
    src = Path(input_path).resolve()
    parent = src.parent
    if src.suffix.lower() == ".srt":
        candidate = parent / f"{src.stem}{suffix}.srt"
    else:
        candidate = parent / f"{src.stem}.srt"
        if candidate.exists():
            candidate = parent / f"{src.stem}{suffix}.srt"

    if candidate.exists():
        raw_guard.assert_not_raw_output(str(candidate), input_paths=[str(src)])
        counter = 2
        while True:
            alt = parent / f"{src.stem}{suffix}_{counter}.srt"
            if not alt.exists():
                candidate = alt
                break
            counter += 1

    raw_guard.assert_not_raw_output(str(candidate), input_paths=[str(src)])
    return candidate


def _check_cue_timing_and_text(
    cues: List[SrtCue],
    max_lines: int,
    max_words: int,
    max_chars: int,
    min_dur_ms: int,
    max_dur_ms: int,
) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    prev_end: Optional[int] = None

    for cue in cues:
        if cue.start_ms >= cue.end_ms:
            errors.append(
                f"Cue #{cue.index}: start >= end ({format_ms(cue.start_ms)} --> {format_ms(cue.end_ms)})."
            )
        if prev_end is not None and cue.start_ms < prev_end:
            errors.append(
                f"Cue #{cue.index}: overlaps previous cue ({format_ms(cue.start_ms)} < {format_ms(prev_end)})."
            )
        prev_end = cue.end_ms

        if len(cue.lines) > max_lines:
            errors.append(f"Cue #{cue.index}: has {len(cue.lines)} lines (max allowed: {max_lines}).")

        joined = " ".join(cue.lines).strip()
        word_count = len(joined.split())
        char_count = len(joined)

        if word_count > max_words:
            warnings.append(f"Cue #{cue.index}: {word_count} words exceeds target {max_words} ('{joined}').")
        if char_count > max_chars:
            warnings.append(f"Cue #{cue.index}: {char_count} chars exceeds target {max_chars} ('{joined}').")
        if cue.duration_ms < min_dur_ms:
            warnings.append(f"Cue #{cue.index}: short duration {cue.duration_ms}ms (< {min_dur_ms}ms).")
        if cue.duration_ms > max_dur_ms:
            warnings.append(f"Cue #{cue.index}: long duration {cue.duration_ms}ms (> {max_dur_ms}ms).")

        if ARABIC_CHAR_RE.search(joined):
            warnings.append(f"Cue #{cue.index}: contains Arabic 'ي'/'ك' instead of Persian 'ی'/'ک'.")
        if ASCII_DIGIT_RE.search(joined):
            warnings.append(f"Cue #{cue.index}: contains Western ASCII digits; prefer Persian digits (۰-۹).")
        if joined.endswith(".") and not joined.endswith("..."):
            warnings.append(f"Cue #{cue.index}: ends with period '.' (prefer clean Reels ending).")
        if "  " in joined:
            warnings.append(f"Cue #{cue.index}: contains double space.")

    return errors, warnings


def _check_sections(cues: List[SrtCue], section_cues: List[SrtCue], tolerance_ms: int) -> List[str]:
    """Ensure every cue stays strictly inside one section [start - tol, end + tol] with zero bleed."""
    errors: List[str] = []
    for cue in cues:
        inside_any = any(
            (sec.start_ms - tolerance_ms) <= cue.start_ms and cue.end_ms <= (sec.end_ms + tolerance_ms)
            for sec in section_cues
        )
        if not inside_any:
            errors.append(
                f"Cue #{cue.index} ({format_ms(cue.start_ms)} --> {format_ms(cue.end_ms)}): "
                "crosses outside section boundaries or bleeds across jump-cut."
            )
    return errors


def validate_srt_file(
    srt_path: Path,
    max_lines: int = 1,
    max_words: int = 7,
    max_chars: int = 42,
    min_dur_ms: int = 700,
    max_dur_ms: int = 4500,
    media_path: Optional[Path] = None,
    section_srt_path: Optional[Path] = None,
    section_tolerance_ms: int = 150,
    strict_warnings: bool = False,
) -> Dict[str, object]:
    """Validate an SRT file against structural, Reels readability, timing, and section rules."""
    if not srt_path.exists():
        return {"ok": False, "cue_count": 0, "errors": [f"File not found: {srt_path}"], "warnings": []}

    try:
        raw_text = srt_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        return {"ok": False, "cue_count": 0, "errors": [f"Invalid UTF-8 encoding: {exc}"], "warnings": []}

    cues, errors, warnings = parse_srt_text(raw_text)
    if cues:
        t_errors, t_warnings = _check_cue_timing_and_text(
            cues, max_lines=max_lines, max_words=max_words, max_chars=max_chars,
            min_dur_ms=min_dur_ms, max_dur_ms=max_dur_ms,
        )
        errors.extend(t_errors)
        warnings.extend(t_warnings)

    media_duration_ms: Optional[int] = None
    if media_path is not None and cues:
        if not media_path.exists():
            errors.append(f"Media file not found: {media_path}")
        else:
            media_duration_ms = probe_media_duration_ms(media_path)
            last_end = cues[-1].end_ms
            if last_end > media_duration_ms + 250:
                errors.append(
                    f"Last cue ends at {format_ms(last_end)}, exceeding media duration {format_ms(media_duration_ms)}."
                )
            elif last_end > media_duration_ms:
                warnings.append(
                    f"Last cue ends slightly past media duration ({format_ms(last_end)} vs {format_ms(media_duration_ms)})."
                )

    if section_srt_path is not None and cues:
        if not section_srt_path.exists():
            errors.append(f"Section SRT file not found: {section_srt_path}")
        else:
            sec_cues, sec_errs, _ = parse_srt_text(section_srt_path.read_text(encoding="utf-8"))
            if sec_errs:
                errors.extend([f"Section SRT error: {e}" for e in sec_errs])
            else:
                errors.extend(_check_sections(cues, sec_cues, tolerance_ms=section_tolerance_ms))

    ok = (len(errors) == 0) and (not strict_warnings or len(warnings) == 0)
    return {
        "ok": ok,
        "srt_path": str(srt_path),
        "cue_count": len(cues),
        "total_subtitle_span_ms": cues[-1].end_ms if cues else 0,
        "media_duration_ms": media_duration_ms,
        "errors": errors,
        "warnings": warnings,
    }


def run_selftest() -> None:
    """Self-test suite verifying single-line enforcement, overlap detection, section isolation, and path safety."""
    with tempfile.TemporaryDirectory(prefix="srt_validator_test_") as tmp:
        root = Path(tmp)

        valid_srt = root / "clip.srt"
        valid_srt.write_text(
            "1\n00:00:00,000 --> 00:00:02,000\nامروز روز مهمیه\n\n"
            "2\n00:00:02,000 --> 00:00:04,200\nبا ۵ میلیون تومن\n",
            encoding="utf-8",
        )
        res_ok = validate_srt_file(valid_srt)
        assert res_ok["ok"] and res_ok["cue_count"] == 2 and not res_ok["warnings"], f"Test 1 FAIL: {res_ok}"

        multiline_srt = root / "multi.srt"
        multiline_srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nخط اول\nخط دوم\n", encoding="utf-8")
        res_ml = validate_srt_file(multiline_srt, max_lines=1)
        assert not res_ml["ok"] and "2 lines" in res_ml["errors"][0], f"Test 2 FAIL: {res_ml}"

        overlap_srt = root / "overlap.srt"
        overlap_srt.write_text(
            "1\n00:00:00,000 --> 00:00:03,000\nبخش اول\n\n"
            "2\n00:00:02,500 --> 00:00:04,500\nبخش دوم\n",
            encoding="utf-8",
        )
        res_ov = validate_srt_file(overlap_srt)
        assert not res_ov["ok"] and "overlaps" in res_ov["errors"][0], f"Test 3 FAIL: {res_ov}"

        sec_srt = root / "sections.srt"
        sec_srt.write_text(
            "1\n00:00:00,000 --> 00:00:05,000\nسرفصل یک\n\n"
            "2\n00:00:05,500 --> 00:00:10,000\nسرفصل دو\n",
            encoding="utf-8",
        )
        bleed_srt = root / "bleed.srt"
        bleed_srt.write_text("1\n00:00:04,000 --> 00:00:06,500\nعبور از کات\n", encoding="utf-8")
        res_sec = validate_srt_file(bleed_srt, section_srt_path=sec_srt, section_tolerance_ms=100)
        assert not res_sec["ok"] and "section boundaries" in res_sec["errors"][0], f"Test 4 FAIL: {res_sec}"

        ortho_srt = root / "ortho.srt"
        ortho_srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nياد 12 روز بخير.\n", encoding="utf-8")
        res_or = validate_srt_file(ortho_srt, strict_warnings=True)
        assert (not res_or["ok"]) and len(res_or["warnings"]) >= 3, f"Test 5 FAIL: {res_or}"

        audio_dummy = root / "ep09.mp3"
        audio_dummy.write_bytes(b"ID3")
        ep_srt = root / "ep09.srt"
        ep_srt.write_text("1\n00:00:00,000 --> 00:00:01,500\nسلام\n", encoding="utf-8")
        out_path = resolve_output_srt_path(audio_dummy)
        assert out_path.name == "ep09_Reels.srt", f"Test 6 FAIL: got {out_path}"

    print("SRT_VALIDATOR SELFTEST: 6/6 TESTS PASSED!")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    ap = argparse.ArgumentParser(description="Shared SRT Validator & Safe Output Path Resolver for Editor_47")
    ap.add_argument("--srt", help="Path to generated .srt file to validate")
    ap.add_argument("--media", help="Optional audio/video file to enforce duration bounds via ffprobe")
    ap.add_argument("--section-srt", help="Optional rough section .srt to enforce jump-cut isolation")
    ap.add_argument("--resolve-output", help="Compute safe same-folder .srt output path for a source file")
    ap.add_argument("--max-lines", type=int, default=1)
    ap.add_argument("--max-words", type=int, default=7)
    ap.add_argument("--max-chars", type=int, default=42)
    ap.add_argument("--min-dur", type=int, default=700, help="Minimum cue duration in ms")
    ap.add_argument("--max-dur", type=int, default=4500, help="Maximum cue duration in ms")
    ap.add_argument("--section-tol", type=int, default=150, help="Section boundary tolerance in ms")
    ap.add_argument("--strict-warnings", action="store_true", help="Fail with exit 1 if any warnings occur")
    ap.add_argument("--json", action="store_true", help="Output JSON report")
    ap.add_argument("--selftest", action="store_true", help="Run built-in validator tests")
    args = ap.parse_args()

    if args.selftest:
        run_selftest()
        return 0

    if args.resolve_output:
        resolved = resolve_output_srt_path(Path(args.resolve_output))
        print(str(resolved))
        return 0

    if not args.srt:
        ap.error("Provide --srt <file.srt>, --resolve-output <source>, or --selftest.")

    report = validate_srt_file(
        srt_path=Path(args.srt),
        max_lines=args.max_lines,
        max_words=args.max_words,
        max_chars=args.max_chars,
        min_dur_ms=args.min_dur,
        max_dur_ms=args.max_dur,
        media_path=Path(args.media) if args.media else None,
        section_srt_path=Path(args.section_srt) if args.section_srt else None,
        section_tolerance_ms=args.section_tol,
        strict_warnings=args.strict_warnings,
    )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        status = "OK" if report["ok"] else "FAIL"
        print(f"SRT VALIDATION {status}: cues={report['cue_count']} | errors={len(report['errors'])} | warnings={len(report['warnings'])}")
        for err in report["errors"]:
            print(f"  [ERROR] {err}")
        for warn in report["warnings"]:
            print(f"  [WARN]  {warn}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

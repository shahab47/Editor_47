"""Build the YouTube cover thumbnail from the episode Photoshop (.psd) design.

The cover is the flattened Photoshop composite (the same design used by the
video), center-cropped to 16:9 and saved as a 1280x720 progressive JPEG
under `<episode_dir>/scratch/` (git-ignored). The raw `.psd` is only read.

Usage:
  python sepanj/video/scripts/make_cover.py --dir "<episode_dir>"
  python sepanj/video/scripts/make_cover.py --psd "<file.psd>" --out "<cover.jpg>" --meta "<upload.json>"
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Optional

from PIL import Image, ImageOps
from psd_tools import PSDImage

COVER_SIZE = (1280, 720)
MAX_BYTES = 2_000_000  # YouTube thumbnail limit is 2 MB.
DEFAULT_QUALITY = 93


def find_psd(episode_dir: Path, explicit: Optional[str]) -> Path:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"PSD file not found: {path}")
        return path
    candidates = sorted(episode_dir.glob("*.psd"))
    if not candidates:
        raise FileNotFoundError(f"no .psd file found in {episode_dir}")
    if len(candidates) > 1:
        names = ", ".join(p.name for p in candidates)
        raise RuntimeError(
            f"multiple .psd files found in {episode_dir} ({names}); pass --psd explicitly"
        )
    return candidates[0].resolve()


def default_output(episode_dir: Path, psd_path: Path) -> Path:
    scratch = episode_dir / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    videos = sorted(episode_dir.glob("podcast_ep*_full_1080p_1mbps.mp4"))
    stem = videos[0].stem if videos else psd_path.stem
    return scratch / f"{stem}.thumbnail.jpg"


def render_cover(psd_path: Path, out_path: Path, quality: int = DEFAULT_QUALITY) -> dict:
    psd = PSDImage.open(str(psd_path))
    merged = psd.topil()
    if merged is None:
        merged = psd.composite()
    if merged is None:
        raise RuntimeError(f"cannot read composite image from PSD: {psd_path}")
    image = ImageOps.fit(merged.convert("RGB"), COVER_SIZE, method=Image.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    used_quality = quality
    while used_quality >= 60:
        image.save(
            out_path,
            format="JPEG",
            quality=used_quality,
            optimize=True,
            progressive=True,
        )
        if out_path.stat().st_size <= MAX_BYTES:
            break
        used_quality -= 5
    size = out_path.stat().st_size
    if size > MAX_BYTES:
        raise RuntimeError(
            f"cover {out_path} is {size} bytes, above YouTube's 2 MB limit"
        )
    return {
        "psd": str(psd_path),
        "psdSize": list(psd.size),
        "out": str(out_path),
        "size": size,
        "dimensions": list(COVER_SIZE),
        "quality": used_quality,
    }


def update_metadata(meta_path: Path, cover_path: Path) -> str:
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"cannot read metadata JSON {meta_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"metadata JSON must be an object: {meta_path}")
    rel = os.path.relpath(cover_path.resolve(), meta_path.resolve().parent)
    rel = rel.replace("\\", "/")
    data["thumbnail"] = rel
    meta_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return rel


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a 1280x720 YouTube cover JPEG from the episode PSD."
    )
    parser.add_argument("--dir", default=None, help="Episode directory containing the .psd.")
    parser.add_argument("--psd", default=None, help="Explicit .psd path (overrides --dir search).")
    parser.add_argument("--out", default=None, help="Output cover JPEG path.")
    parser.add_argument("--meta", default=None, help="Upload metadata JSON to set 'thumbnail' in.")
    parser.add_argument("--quality", type=int, default=DEFAULT_QUALITY, help="JPEG quality (60-95).")
    args = parser.parse_args()

    if not args.dir and not args.psd:
        parser.error("either --dir or --psd is required")
    episode_dir = (
        Path(args.dir).expanduser().resolve()
        if args.dir
        else Path(args.psd).expanduser().resolve().parent
    )
    psd_path = find_psd(episode_dir, args.psd)
    out_path = Path(args.out).expanduser().resolve() if args.out else default_output(episode_dir, psd_path)
    quality = max(60, min(95, int(args.quality)))
    result = render_cover(psd_path, out_path, quality=quality)
    if args.meta:
        meta_path = Path(args.meta).expanduser().resolve()
        result["meta"] = str(meta_path)
        result["thumbnail"] = update_metadata(meta_path, out_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

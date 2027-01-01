#!/usr/bin/env python
"""build_raw_manifest.py — مانیفست سریع و غیرمخرب فایل‌های خام (اثرانگشت: اندازه + mtime + SHA-256 سر/ته 4MB + ffprobe).
خروجی: <episode>/scratch/_raw_manifest.json . هیچ فایل خامی لمس نمی‌شود.
"""
import argparse, hashlib, json, subprocess
from pathlib import Path

def edge_hash(p: Path, n=4 << 20):
    h = hashlib.sha256(); sz = p.stat().st_size
    with open(p, "rb") as f:
        h.update(f.read(n))
        if sz > 2 * n:
            f.seek(-n, 2); h.update(f.read(n))
    return h.hexdigest()

def probe(p: Path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate,channels,sample_rate",
                        "-of", "json", str(p)], capture_output=True, text=True)
    try:
        j = json.loads(r.stdout)
        return {"duration": float(j["format"]["duration"]), "streams": j["streams"]}
    except Exception:
        return None

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--episode", required=True); a = ap.parse_args()
    ep = Path(a.episode); out = {}
    for p in sorted((ep / "01_raw").rglob("*")):
        if p.is_file() and p.suffix.lower() in {".mov", ".mp4", ".wav", ".jpg", ".cr2", ".xml", ".ctg", ".bin"}:
            st = p.stat()
            e = {"size": st.st_size, "mtime": st.st_mtime, "edge_sha256": edge_hash(p)}
            if p.suffix.lower() in {".mov", ".mp4", ".wav"}:
                e["probe"] = probe(p)
            out[str(p.relative_to(ep))] = e
    (ep / "scratch" / "_raw_manifest.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(len(out), "files")

if __name__ == "__main__":
    main()

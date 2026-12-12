"""
4-Gate Raw-File Protection System (`raw_guard.py`) for Editor_47 / sepanj / video.

Protects raw audio recordings (.mp3/.wav/.m4a/...) and Photoshop source designs (.psd/.psb):
  - Gate 1 (Manifest + Optional OS Lock): records byte size + fast SHA-256 fingerprint in
    `scratch/_raw_manifest.json`. Locks raw audio Read-Only (`--lock-psd` optional so Photoshop Ctrl+S works).
  - Gate 2 (Canonical Code Guards):
      * `safe_remove(path, allowed_scratch_root)`: physically refuses deletion outside `<episode>/scratch/`
        or on manifest-protected / Read-Only files.
      * `assert_not_raw_output(dst_path, input_paths, scratch_dir)`: blocks overwriting raw inputs or
        writing outputs inside sacred directories (`assets`, `raw`, `originals`).
  - Gate 3 (Integrity Verification): `verify_raw_manifest(scratch_dir)` verifies raw integrity & locks.
  - Gate 4 (CLI Selftest): `python raw_guard.py selftest` (7 adversarial bypass tests).
"""
import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from datetime import datetime

RAW_MEDIA_EXTS = {
    ".psd", ".psb",
    ".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".wma", ".aif", ".aiff", ".opus",
    ".mov", ".mkv", ".avi", ".mxf", ".mts", ".webm",
}
AUDIO_LOCK_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".wma", ".aif", ".aiff", ".opus"}
SKIP_DIRS = {"scratch", "chunks", "extracted_assets", "backups", "__pycache__"}
SACRED_DIR_NAMES = {"assets", "ahang", "mihman", "raw", "originals"}


def norm_canon(path):
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def is_strictly_inside(child_path, parent_dir):
    c = norm_canon(child_path)
    p = norm_canon(parent_dir)
    if c == p:
        return False
    try:
        return os.path.commonpath([c, p]) == p
    except ValueError:
        return False


def fast_fingerprint(path, chunk_bytes=262144):
    size = os.path.getsize(path)
    h = hashlib.sha256()
    h.update(str(size).encode("ascii"))
    with open(path, "rb") as f:
        head = f.read(chunk_bytes)
        h.update(head)
        if size > chunk_bytes:
            f.seek(max(0, size - chunk_bytes))
            h.update(f.read(chunk_bytes))
    return size, h.hexdigest()


def is_readonly(path):
    try:
        return not bool(os.stat(path).st_mode & stat.S_IWRITE)
    except OSError:
        return False


def set_readonly(path):
    mode = os.stat(path).st_mode
    os.chmod(path, mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def discover_raw_files(episode_dir, extra_files=None):
    found = set()
    ep_c = norm_canon(episode_dir)
    if os.path.isdir(ep_c):
        for root, dirs, files in os.walk(episode_dir):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            for fn in files:
                ext = os.path.splitext(fn)[1].lower()
                if ext in RAW_MEDIA_EXTS:
                    found.add(os.path.realpath(os.path.join(root, fn)))
    for ef in (extra_files or []):
        if ef and os.path.isfile(ef):
            found.add(os.path.realpath(ef))
    return sorted(found)


def manifest_path_for(scratch_dir):
    return os.path.join(scratch_dir, "_raw_manifest.json")


def lock_and_record(episode_dir, scratch_dir, extra_files=None, lock_psd=False, refresh_raw=False):
    os.makedirs(scratch_dir, exist_ok=True)
    mpath = manifest_path_for(scratch_dir)
    existing = {}
    if os.path.exists(mpath) and not refresh_raw:
        with open(mpath, "r", encoding="utf-8") as f:
            old = json.load(f)
            existing = {norm_canon(e["path"]): e for e in old.get("files", [])}

    raw_files = discover_raw_files(episode_dir, extra_files=extra_files)
    entries = dict(existing)
    newly_locked = 0
    for p in raw_files:
        cp = norm_canon(p)
        ext = os.path.splitext(p)[1].lower()
        size, sha = fast_fingerprint(p)
        should_os_lock = (ext in AUDIO_LOCK_EXTS) or (lock_psd and ext in {".psd", ".psb"})
        if cp in entries:
            if entries[cp]["size"] != size or entries[cp]["sha256_fast"] != sha:
                raise RuntimeError(
                    f"RAW_GUARD TAMPER ALERT: raw file changed since lock: {p} "
                    f"(if you intentionally updated this raw file, pass --refresh-raw)"
                )
        else:
            entries[cp] = {
                "path": p,
                "canon": cp,
                "size": size,
                "sha256_fast": sha,
                "os_locked": should_os_lock,
                "locked_at": datetime.now().isoformat(timespec="seconds"),
            }
            newly_locked += 1
        if should_os_lock and not is_readonly(p):
            set_readonly(p)

    payload = {
        "schema": "raw_guard_video_v1",
        "episode_dir": os.path.realpath(episode_dir),
        "scratch_dir": os.path.realpath(scratch_dir),
        "file_count": len(entries),
        "files": sorted(entries.values(), key=lambda x: x["path"]),
    }
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return {"manifest": mpath, "total_protected": len(entries), "newly_locked": newly_locked}


def load_protected_set(scratch_dir=None, manifest_path=None):
    mp = manifest_path or (manifest_path_for(scratch_dir) if scratch_dir else None)
    if not mp or not os.path.exists(mp):
        return set()
    with open(mp, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {norm_canon(e["path"]) for e in data.get("files", [])}


def verify_raw_manifest(scratch_dir=None, manifest_path=None):
    mp = manifest_path or (manifest_path_for(scratch_dir) if scratch_dir else None)
    if not mp or not os.path.exists(mp):
        return {"ok": True, "checked": 0, "errors": [], "note": "no _raw_manifest.json found"}
    with open(mp, "r", encoding="utf-8") as f:
        data = json.load(f)
    errors = []
    files = data.get("files", [])
    for entry in files:
        p = entry["path"]
        if not os.path.exists(p):
            errors.append(f"MISSING RAW FILE: {p}")
            continue
        size, sha = fast_fingerprint(p)
        if size != entry["size"]:
            errors.append(f"SIZE CHANGED on {p}: expected {entry['size']}, got {size}")
        elif sha != entry["sha256_fast"]:
            errors.append(f"CHECKSUM MISMATCH on {p}")
        if entry.get("os_locked", False) and not is_readonly(p):
            set_readonly(p)
            errors.append(f"READ-ONLY BIT WAS STRIPPED (re-locked now): {p}")
    return {"ok": len(errors) == 0, "checked": len(files), "errors": errors}


def assert_not_raw_output(dst_path, input_paths=None, scratch_dir=None):
    dst_c = norm_canon(dst_path)
    for inp in (input_paths or []):
        if inp and norm_canon(inp) == dst_c:
            raise PermissionError(f"RAW_GUARD BLOCKED OVERWRITE: destination equals input source ({dst_path})")
    protected = load_protected_set(scratch_dir=scratch_dir)
    if dst_c in protected:
        raise PermissionError(f"RAW_GUARD BLOCKED OVERWRITE: destination is in _raw_manifest ({dst_path})")
    if os.path.exists(dst_path) and is_readonly(dst_path):
        raise PermissionError(f"RAW_GUARD BLOCKED OVERWRITE: destination is OS Read-Only ({dst_path})")
    parts_low = {part.lower() for part in norm_canon(dst_path).split(os.sep)}
    if parts_low & SACRED_DIR_NAMES:
        raise PermissionError(f"RAW_GUARD BLOCKED WRITE into sacred media directory ({dst_path})")


def safe_remove(target_path, allowed_scratch_root):
    if not allowed_scratch_root:
        raise PermissionError("RAW_GUARD BLOCKED DELETE: allowed_scratch_root is required!")
    if not is_strictly_inside(target_path, allowed_scratch_root):
        raise PermissionError(f"RAW_GUARD BLOCKED DELETE outside scratch root: {target_path} (root={allowed_scratch_root})")
    tc = norm_canon(target_path)
    if tc in load_protected_set(scratch_dir=allowed_scratch_root):
        raise PermissionError(f"RAW_GUARD BLOCKED DELETE of manifest-protected file: {target_path}")
    if os.path.exists(target_path) and is_readonly(target_path):
        raise PermissionError(f"RAW_GUARD BLOCKED DELETE of OS Read-Only file: {target_path}")
    if os.path.exists(target_path):
        os.remove(target_path)


def safe_rmtree_in_scratch(target_dir, allowed_scratch_root):
    if not is_strictly_inside(target_dir, allowed_scratch_root):
        raise PermissionError(f"RAW_GUARD BLOCKED RMTREE outside scratch root: {target_dir}")
    if os.path.isdir(target_dir):
        for root, dirs, files in os.walk(target_dir, topdown=False):
            for fn in files:
                safe_remove(os.path.join(root, fn), allowed_scratch_root)
            for dn in dirs:
                dpath = os.path.join(root, dn)
                if is_strictly_inside(dpath, allowed_scratch_root):
                    os.rmdir(dpath)
        os.rmdir(target_dir)


def run_adversarial_selftest():
    with tempfile.TemporaryDirectory(prefix="raw_guard_video_test_") as root:
        ep = os.path.join(root, "sepanj_test")
        scr = os.path.join(ep, "scratch")
        os.makedirs(scr, exist_ok=True)
        raw_mp3 = os.path.join(ep, "sepanj5.mp3")
        with open(raw_mp3, "wb") as f:
            f.write(b"ID3" + b"\x01\x02\x03\x04" * 1024)
        tmp_mp4 = os.path.join(scr, "chunk_00.mp4")
        with open(tmp_mp4, "wb") as f:
            f.write(b"TEMP" * 100)

        res = lock_and_record(ep, scr)
        assert res["total_protected"] == 1 and is_readonly(raw_mp3), "Test 1 FAIL: lock failed"

        for fn in (lambda: os.remove(raw_mp3), lambda: open(raw_mp3, "wb").write(b"X")):
            try:
                fn()
                raise AssertionError("FAIL: OS allowed mutation of locked raw file")
            except PermissionError:
                pass

        for bad in (
            lambda: safe_remove(os.path.join(scr, "..", "sepanj5.mp3"), scr),
            lambda: assert_not_raw_output(os.path.join(ep, "SEPANJ5.MP3"), input_paths=[raw_mp3], scratch_dir=scr),
            lambda: assert_not_raw_output(os.path.join(root, "assets", "dashed_stroke_only.png")),
        ):
            try:
                bad()
                raise AssertionError("FAIL: guard bypassed")
            except PermissionError:
                pass

        safe_remove(tmp_mp4, scr)
        assert not os.path.exists(tmp_mp4)

        assert verify_raw_manifest(scr)["ok"]
        os.chmod(raw_mp3, stat.S_IWRITE | stat.S_IREAD)
        v_catch = verify_raw_manifest(scr)
        assert (not v_catch["ok"]) and is_readonly(raw_mp3)
        os.chmod(raw_mp3, stat.S_IWRITE | stat.S_IREAD)

    print("RAW_GUARD_VIDEO SELFTEST: 7/7 ADVERSARIAL TESTS PASSED!")


def main():
    ap = argparse.ArgumentParser(description="4-Gate Raw-File Protection System for sepanj/video")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_lk = sub.add_parser("lock")
    p_lk.add_argument("episode_dir")
    p_lk.add_argument("scratch_dir")
    p_lk.add_argument("--refresh-raw", action="store_true")
    p_vr = sub.add_parser("verify")
    p_vr.add_argument("scratch_dir")
    sub.add_parser("selftest")
    args = ap.parse_args()

    if args.cmd == "lock":
        out = lock_and_record(args.episode_dir, args.scratch_dir, refresh_raw=args.refresh_raw)
        print(f"RAW_GUARD LOCK OK: protected={out['total_protected']} (new={out['newly_locked']}) -> {out['manifest']}")
    elif args.cmd == "verify":
        out = verify_raw_manifest(args.scratch_dir)
        print(f"RAW_GUARD VERIFY: {'OK' if out['ok'] else 'FAIL'} | checked={out['checked']} | errors={out['errors']}")
        sys.exit(0 if out["ok"] else 1)
    elif args.cmd == "selftest":
        run_adversarial_selftest()


if __name__ == "__main__":
    main()

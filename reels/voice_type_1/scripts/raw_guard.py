"""4-Gate Raw-File Protection System (`raw_guard.py`) for Editor_47 / reels / voice_type_1."""

import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from datetime import datetime

RAW_AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".wma", ".aif", ".aiff", ".opus"}
SKIP_DIRS = {"scratch", "backups", "__pycache__"}
SACRED_DIR_NAMES = {"assets", "raw", "originals"}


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


def discover_raw_files(clip_dir, extra_files=None):
    found = set()
    cp = norm_canon(clip_dir)
    if os.path.isdir(cp):
        for root, dirs, files in os.walk(clip_dir):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            for fn in files:
                ext = os.path.splitext(fn)[1].lower()
                if ext in RAW_AUDIO_EXTS:
                    found.add(os.path.realpath(os.path.join(root, fn)))
    for ef in (extra_files or []):
        if ef and os.path.isfile(ef):
            found.add(os.path.realpath(ef))
    return sorted(found)


def manifest_path_for(scratch_dir):
    return os.path.join(scratch_dir, "_raw_manifest.json")


def lock_and_record(clip_dir, scratch_dir, extra_files=None, refresh_raw=False):
    os.makedirs(scratch_dir, exist_ok=True)
    mpath = manifest_path_for(scratch_dir)
    existing = {}
    if os.path.exists(mpath) and not refresh_raw:
        with open(mpath, "r", encoding="utf-8") as f:
            old = json.load(f)
            existing = {norm_canon(e["path"]): e for e in old.get("files", [])}

    raw_files = discover_raw_files(clip_dir, extra_files=extra_files)
    entries = dict(existing)
    newly_locked = 0
    for p in raw_files:
        cp = norm_canon(p)
        size, sha = fast_fingerprint(p)
        if cp in entries:
            if entries[cp]["size"] != size or entries[cp]["sha256_fast"] != sha:
                raise RuntimeError(f"RAW_GUARD TAMPER ALERT: raw file changed since lock: {p} (use --refresh-raw if intentional)")
        else:
            entries[cp] = {
                "path": p,
                "canon": cp,
                "size": size,
                "sha256_fast": sha,
                "locked_at": datetime.now().isoformat(timespec="seconds"),
            }
            newly_locked += 1
        if not is_readonly(p):
            set_readonly(p)

    payload = {
        "schema": "raw_guard_reel_v1",
        "clip_dir": os.path.realpath(clip_dir),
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
            errors.append(f"SIZE CHANGED on {p}")
        elif sha != entry["sha256_fast"]:
            errors.append(f"CHECKSUM MISMATCH on {p}")
        if not is_readonly(p):
            set_readonly(p)
            errors.append(f"READ-ONLY BIT WAS STRIPPED (re-locked now): {p}")
    return {"ok": len(errors) == 0, "checked": len(files), "errors": errors}


def assert_not_raw_output(dst_path, input_paths=None, scratch_dir=None):
    dst_c = norm_canon(dst_path)
    for inp in (input_paths or []):
        if inp and norm_canon(inp) == dst_c:
            raise PermissionError(f"RAW_GUARD BLOCKED OVERWRITE: destination equals input source ({dst_path})")
    if dst_c in load_protected_set(scratch_dir=scratch_dir):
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
        raise PermissionError(f"RAW_GUARD BLOCKED DELETE outside scratch root: {target_path}")
    tc = norm_canon(target_path)
    if tc in load_protected_set(scratch_dir=allowed_scratch_root):
        raise PermissionError(f"RAW_GUARD BLOCKED DELETE of manifest-protected file: {target_path}")
    if os.path.exists(target_path) and is_readonly(target_path):
        raise PermissionError(f"RAW_GUARD BLOCKED DELETE of OS Read-Only file: {target_path}")
    if os.path.exists(target_path):
        os.remove(target_path)


def run_adversarial_selftest():
    with tempfile.TemporaryDirectory(prefix="raw_guard_reel_test_") as root:
        ep = os.path.join(root, "reel_test")
        scr = os.path.join(ep, "scratch")
        os.makedirs(scr, exist_ok=True)
        raw_mp3 = os.path.join(ep, "voice.mp3")
        with open(raw_mp3, "wb") as f:
            f.write(b"ID3" + b"\x01\x02\x03\x04" * 512)
        tmp_f = os.path.join(scr, "temp.txt")
        with open(tmp_f, "w") as f:
            f.write("tmp")

        res = lock_and_record(ep, scr)
        assert res["total_protected"] == 1 and is_readonly(raw_mp3)

        for fn in (lambda: os.remove(raw_mp3), lambda: open(raw_mp3, "wb").write(b"X")):
            try:
                fn()
                raise AssertionError("FAIL: OS allowed mutation")
            except PermissionError:
                pass

        for bad in (
            lambda: safe_remove(os.path.join(scr, "..", "voice.mp3"), scr),
            lambda: assert_not_raw_output(os.path.join(ep, "VOICE.MP3"), input_paths=[raw_mp3], scratch_dir=scr),
            lambda: assert_not_raw_output(os.path.join(root, "assets", "default_avatar.png")),
        ):
            try:
                bad()
                raise AssertionError("FAIL: guard bypassed")
            except PermissionError:
                pass

        safe_remove(tmp_f, scr)
        assert not os.path.exists(tmp_f)
        assert verify_raw_manifest(scr)["ok"]
        os.chmod(raw_mp3, stat.S_IWRITE | stat.S_IREAD)
        v_catch = verify_raw_manifest(scr)
        assert (not v_catch["ok"]) and is_readonly(raw_mp3)
        os.chmod(raw_mp3, stat.S_IWRITE | stat.S_IREAD)

    print("RAW_GUARD_REEL SELFTEST: 7/7 ADVERSARIAL TESTS PASSED!")


def main():
    ap = argparse.ArgumentParser(description="4-Gate Raw-File Protection System for reels/voice_type_1")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_lk = sub.add_parser("lock")
    p_lk.add_argument("clip_dir")
    p_lk.add_argument("scratch_dir")
    p_lk.add_argument("--refresh-raw", action="store_true")
    p_vr = sub.add_parser("verify")
    p_vr.add_argument("scratch_dir")
    sub.add_parser("selftest")
    args = ap.parse_args()

    if args.cmd == "lock":
        out = lock_and_record(args.clip_dir, args.scratch_dir, refresh_raw=args.refresh_raw)
        print(f"RAW_GUARD LOCK OK: protected={out['total_protected']} -> {out['manifest']}")
    elif args.cmd == "verify":
        out = verify_raw_manifest(args.scratch_dir)
        print(f"RAW_GUARD VERIFY: {'OK' if out['ok'] else 'FAIL'} | checked={out['checked']} | errors={out['errors']}")
        sys.exit(0 if out["ok"] else 1)
    elif args.cmd == "selftest":
        run_adversarial_selftest()


if __name__ == "__main__":
    main()

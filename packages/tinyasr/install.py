"""Local installer for Editor_47 `packages/tinyasr`.

Downloads the pinned official `dkaraush/tinyasr` Rust library source, builds the
native zero-dependency `tinyasr-cli` binary, and downloads + decompresses the
official quantized INT4 models (`fa`, `en-fa`, `silero_vad`, `tinypar`, `tinylid`)
from `TelegramMessenger/TinyASR` on HuggingFace — strictly inside `runtime_local/`.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request

PACKAGE_DIR = Path(__file__).resolve().parent
NATIVE_CLI_MAIN = PACKAGE_DIR / "native_cli" / "main.rs"

UPSTREAM_GH_REPO = "dkaraush/tinyasr"
UPSTREAM_GH_COMMIT = "39021c5372df3d311c9968583c60331e03ab097b"
UPSTREAM_HF_REPO = "TelegramMessenger/TinyASR"
UPSTREAM_HF_REVISION = "7a22af6ecb5b28aab96afb92be6b528b079a4d7d"

DEFAULT_ASR_MODELS = ("fa", "en-fa")
SUPPORT_MODELS = (
    ("models/silero_vad.onnx.gz", "silero_vad.onnx"),
    ("models/tinypar.tpar.gz", "tinypar.tpar"),
    ("models/tinylid.bin.gz", "tinylid.bin"),
)
MAX_DOWNLOAD_BYTES = 120 * 1024 * 1024


def binary_name() -> str:
    return "tinyasr-cli.exe" if sys.platform == "win32" else "tinyasr-cli"


def validate_target_dir(target: Path) -> Path:
    resolved = target.resolve()
    if resolved.parent != PACKAGE_DIR.resolve() or not resolved.name.endswith("_local"):
        raise ValueError(
            f"install target must be a direct *_local folder inside {PACKAGE_DIR}: {target}"
        )
    return resolved


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_url(url: str, dest: Path, max_bytes: int = MAX_DOWNLOAD_BYTES) -> int:
    req = urllib.request.Request(url, headers={"User-Agent": "Editor47-tinyasr-install/1.0"})
    total = 0
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as out:
            while True:
                chunk = resp.read(512 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError(f"download exceeds {max_bytes} bytes: {url}")
                out.write(chunk)
        os.replace(tmp, dest)
        return total
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def safe_extract_github_tarball(archive_path: Path, dest_dir: Path) -> None:
    """Safely extract the top-level GitHub archive folder into `dest_dir`."""
    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()
    with tarfile.open(archive_path, "r:gz") as tf:
        for member in tf.getmembers():
            if not (member.isfile() or member.isdir()):
                continue
            parts = PurePosixPath(member.name.replace("\\", "/")).parts
            if len(parts) <= 1:
                continue
            rel = PurePosixPath(*parts[1:])
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError(f"unsafe archive member path: {member.name}")
            out_path = (dest_resolved / Path(*rel.parts)).resolve()
            out_path.relative_to(dest_resolved)
            if member.isdir():
                out_path.mkdir(parents=True, exist_ok=True)
            else:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(member)
                if src is None:
                    continue
                with src, open(out_path, "wb") as dst:
                    shutil.copyfileobj(src, dst)


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Editor47-tinyasr-install/1.0",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ensure_upstream_source(target: Path, force: bool = False) -> Path:
    """Download ONLY Rust source files (`Cargo.toml`, `LICENSE`, `src/**`, `include/**`)
    from `dkaraush/tinyasr` (~300 KB) — skipping the 1.36 GB `models/` folder in the repo."""
    src_dir = target / "src"
    stamp = src_dir / ".commit"
    if not force and stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == UPSTREAM_GH_COMMIT:
        if (src_dir / "Cargo.toml").is_file() and (src_dir / "src" / "lib.rs").is_file():
            print(f"[tinyasr] Upstream source already present ({UPSTREAM_GH_COMMIT[:10]})", flush=True)
            return src_dir

    tree_url = f"https://api.github.com/repos/{UPSTREAM_GH_REPO}/git/trees/{UPSTREAM_GH_COMMIT}?recursive=1"
    print(f"[tinyasr] Fetching source tree for {UPSTREAM_GH_REPO}@{UPSTREAM_GH_COMMIT[:10]} ...", flush=True)
    tree = fetch_json(tree_url).get("tree") or []
    wanted_paths = sorted(
        e["path"]
        for e in tree
        if e.get("type") == "blob"
        and (
            e["path"] in {"Cargo.toml", "LICENSE", "README.md"}
            or e["path"].startswith(("src/", "include/"))
        )
    )
    if not wanted_paths:
        raise RuntimeError("upstream git tree returned no Rust source files")

    if src_dir.exists():
        shutil.rmtree(src_dir)
    src_dir.mkdir(parents=True, exist_ok=True)
    src_resolved = src_dir.resolve()
    total_bytes = 0
    for rel in wanted_paths:
        rel_posix = PurePosixPath(rel)
        if rel_posix.is_absolute() or ".." in rel_posix.parts:
            raise ValueError(f"unsafe upstream path: {rel}")
        out_path = (src_resolved / Path(*rel_posix.parts)).resolve()
        out_path.relative_to(src_resolved)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        raw_url = f"https://raw.githubusercontent.com/{UPSTREAM_GH_REPO}/{UPSTREAM_GH_COMMIT}/{urllib.parse.quote(rel, safe='/')}"
        total_bytes += download_url(raw_url, out_path, max_bytes=10 * 1024 * 1024)

    stamp.write_text(UPSTREAM_GH_COMMIT + "\n", encoding="utf-8")
    print(
        f"[tinyasr] Downloaded {len(wanted_paths)} Rust source files ({total_bytes / 1024:.1f} KiB)",
        flush=True,
    )
    return src_dir


def build_native_cli(target: Path, src_dir: Path, keep_build: bool = False, force: bool = False) -> Path:
    bin_path = target / binary_name()
    cli_src_hash = sha256_file(NATIVE_CLI_MAIN)
    build_stamp = target / ".cli_build_stamp.json"

    if not force and bin_path.is_file() and build_stamp.is_file():
        try:
            prev = json.loads(build_stamp.read_text(encoding="utf-8"))
            if (
                prev.get("commit") == UPSTREAM_GH_COMMIT
                and prev.get("main_rs_sha256") == cli_src_hash
            ):
                print(f"[tinyasr] Native CLI up-to-date: {bin_path}")
                return bin_path
        except (OSError, json.JSONDecodeError):
            pass

    cargo = shutil.which("cargo") or shutil.which("cargo.exe")
    if not cargo:
        raise RuntimeError(
            "Rust toolchain (`cargo`) is required to compile `tinyasr-cli` natively. "
            "Install Rust from https://rustup.rs/ and re-run `python shared/scripts/pkg.py install tinyasr`."
        )

    cli_build = target / "cli_build"
    (cli_build / "src").mkdir(parents=True, exist_ok=True)
    shutil.copy2(NATIVE_CLI_MAIN, cli_build / "src" / "main.rs")

    cargo_toml = (
        "[package]\n"
        'name = "tinyasr-cli"\n'
        'version = "0.1.0"\n'
        'edition = "2024"\n\n'
        "[dependencies]\n"
        'tinyasr = { path = "../src" }\n\n'
        "[profile.release]\n"
        "opt-level = 3\n"
        'lto = "thin"\n'
        "codegen-units = 1\n"
        'panic = "abort"\n'
    )
    (cli_build / "Cargo.toml").write_text(cargo_toml, encoding="utf-8")

    cmd = [cargo, "build", "--release", "--manifest-path", str(cli_build / "Cargo.toml")]
    print(f"[tinyasr] Compiling native CLI: {' '.join(cmd)}", flush=True)
    cp = subprocess.run(cmd)
    if cp.returncode != 0:
        raise RuntimeError(f"cargo build failed with exit code {cp.returncode}")

    built_bin = cli_build / "target" / "release" / binary_name()
    if not built_bin.is_file():
        raise RuntimeError(f"expected compiled binary not found: {built_bin}")

    tmp_bin = target / (binary_name() + ".part")
    shutil.copy2(built_bin, tmp_bin)
    if os.name != "nt":
        os.chmod(tmp_bin, 0o755)
    os.replace(tmp_bin, bin_path)

    if not keep_build:
        shutil.rmtree(cli_build / "target", ignore_errors=True)

    build_stamp.write_text(
        json.dumps(
            {
                "commit": UPSTREAM_GH_COMMIT,
                "main_rs_sha256": cli_src_hash,
                "binary_sha256": sha256_file(bin_path),
                "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[tinyasr] Built native CLI: {bin_path} ({bin_path.stat().st_size / 1024:.1f} KiB)")
    return bin_path


def download_hf_gzip_model(
    hf_rel_path: str,
    dest_file: Path,
    revision: str = UPSTREAM_HF_REVISION,
    force: bool = False,
) -> dict:
    dest_file.parent.mkdir(parents=True, exist_ok=True)
    if not force and dest_file.is_file() and dest_file.stat().st_size > 1024:
        print(f"[tinyasr] Model ready (cached): {dest_file.name} ({dest_file.stat().st_size / (1024 * 1024):.2f} MiB)")
        return {
            "file": dest_file.name,
            "hf_path": hf_rel_path,
            "bytes": dest_file.stat().st_size,
            "cached": True,
        }

    quoted = urllib.parse.quote(hf_rel_path, safe="/")
    urls = [
        f"https://huggingface.co/{UPSTREAM_HF_REPO}/resolve/{revision}/{quoted}",
        f"https://raw.githubusercontent.com/{UPSTREAM_GH_REPO}/{UPSTREAM_GH_COMMIT}/{quoted}",
    ]
    print(f"[tinyasr] Downloading {UPSTREAM_HF_REPO}/{hf_rel_path} ...", flush=True)
    with tempfile.TemporaryDirectory(prefix="tinyasr-model-") as td:
        gz_path = Path(td) / Path(hf_rel_path).name
        gz_bytes = 0
        last_err: Exception | None = None
        for url in urls:
            try:
                gz_bytes = download_url(url, gz_path)
                last_err = None
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                print(f"[tinyasr] Mirror fallback after error ({url}): {exc}", flush=True)
        if last_err is not None:
            raise last_err
        tmp_out = dest_file.with_suffix(dest_file.suffix + ".part")
        try:
            with gzip.open(gz_path, "rb") as src, open(tmp_out, "wb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
            os.replace(tmp_out, dest_file)
        except Exception:
            tmp_out.unlink(missing_ok=True)
            raise
    out_bytes = dest_file.stat().st_size
    print(
        f"[tinyasr] Installed {dest_file.name}: "
        f"{gz_bytes / (1024 * 1024):.2f} MiB gz -> {out_bytes / (1024 * 1024):.2f} MiB raw",
        flush=True,
    )
    return {
        "file": dest_file.name,
        "hf_path": hf_rel_path,
        "gz_bytes": gz_bytes,
        "bytes": out_bytes,
        "sha256": sha256_file(dest_file),
        "cached": False,
    }


def download_model_pack(target: Path, model_name: str, force: bool = False) -> dict:
    clean = model_name.strip().removesuffix(".tzf.gz").removesuffix(".tzf")
    if not clean or "/" in clean or "\\" in clean or ".." in clean:
        raise ValueError(f"invalid TinyASR model name: {model_name!r}")
    models_dir = target / "models"
    return download_hf_gzip_model(f"models/{clean}.tzf.gz", models_dir / f"{clean}.tzf", force=force)


def write_install_manifest(target: Path, model_records: list[dict]) -> None:
    manifest = {
        "installed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "upstream_github": {
            "repo": UPSTREAM_GH_REPO,
            "commit": UPSTREAM_GH_COMMIT,
            "license": "GPL-3.0-or-later",
        },
        "upstream_huggingface": {
            "repo": UPSTREAM_HF_REPO,
            "revision": UPSTREAM_HF_REVISION,
            "license": "GPL-3.0-or-later",
        },
        "binary": binary_name(),
        "models": model_records,
    }
    (target / "install_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Install TinyASR native CLI and models into runtime_local")
    ap.add_argument(
        "--target",
        default=str(PACKAGE_DIR / "runtime_local"),
        help="Install directory (must be a direct *_local folder inside packages/tinyasr)",
    )
    ap.add_argument(
        "--models",
        default=",".join(DEFAULT_ASR_MODELS),
        help="Comma-separated ASR model packs to install (default: fa,en-fa)",
    )
    ap.add_argument("--skip-build", action="store_true", help="Only download models, skip cargo build")
    ap.add_argument("--keep-build", action="store_true", help="Keep intermediate cargo target directory")
    ap.add_argument("--force", action="store_true", help="Force re-download and rebuild")
    args = ap.parse_args(argv)

    try:
        target = validate_target_dir(Path(args.target))
        target.mkdir(parents=True, exist_ok=True)
        if not args.skip_build:
            src_dir = ensure_upstream_source(target, force=args.force)
            build_native_cli(target, src_dir, keep_build=args.keep_build, force=args.force)

        models_dir = target / "models"
        models_dir.mkdir(parents=True, exist_ok=True)
        records: list[dict] = []
        for hf_rel, local_name in SUPPORT_MODELS:
            records.append(
                download_hf_gzip_model(hf_rel, models_dir / local_name, force=args.force)
            )
        wanted = [m.strip() for m in args.models.split(",") if m.strip()]
        for m in wanted:
            records.append(download_model_pack(target, m, force=args.force))

        write_install_manifest(target, records)
        print(f"[tinyasr] Installation complete in {target}")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: tinyasr install failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

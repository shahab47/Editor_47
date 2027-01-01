"""General package registry CLI and helpers for Editor_47 (`packages/`, `connections/`).

Each general tool/library/skill lives in `packages/<id>/package.json`.
External service connectors (YouTube, Telegram, ...) live in
`connections/<id>/package.json` so they never mix with the general package
categories. Both use the same manifest fields (`kind`, `whenToUse`, `tasks`,
`entrypoint`, optional `runtime`/`upstreamId`) so agents can find a component
from a task description (Persian or English) and run/install it.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[2]
_DIR_CHARS = re.compile(r"[\u200c\u200d\u200e\u200f]")
_TOKEN_RE = re.compile(r"[^\s,.;:/\\|()\[\]{}<>\"']+")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_TAG_RE = re.compile(r"^[A-Za-z0-9._+-]+$")
_MAX_BINARY_DOWNLOAD = 100 * 1024 * 1024
_MAX_BINARY_EXTRACT = 200 * 1024 * 1024
# `connections/` comes first so a connector wins during a migration where the
# same id may still exist in `packages/`.
SECTIONS = ("connections", "packages")


def normalize_text(value) -> str:
    """Normalize Persian ZWNJ/direction marks and case for search."""
    text = _DIR_CHARS.sub(" ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip().casefold()


def tokenize(value) -> list[str]:
    return [t for t in _TOKEN_RE.findall(normalize_text(value)) if t]


def iter_packages(root, sections=None) -> list[dict]:
    """Load every `<section>/<id>/package.json` under *root*.

    Sections default to `connections/` then `packages/` (see `SECTIONS`).
    Each returned manifest gets `_section`, `_dir` and `_manifest` keys.
    """
    wanted = tuple(sections) if sections else SECTIONS
    out = []
    for section in wanted:
        section_dir = Path(root) / section
        if not section_dir.is_dir():
            continue
        for child in sorted(section_dir.iterdir()):
            if not child.is_dir() or child.name.startswith(("_", ".")):
                continue
            manifest_path = child / "package.json"
            if not manifest_path.is_file():
                continue
            try:
                data = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                print(f"WARN: skipping {manifest_path}: {exc}", file=sys.stderr)
                continue
            if not isinstance(data, dict) or not data.get("name"):
                continue
            data["id"] = child.name
            data["_section"] = section
            data["_dir"] = str(child)
            data["_manifest"] = str(manifest_path)
            out.append(data)
    return out


def find_package(root, key, section=None):
    """Find a package by folder id, scoped npm name, or unscoped name."""
    wanted = str(key or "").strip().casefold()
    if not wanted:
        return None
    sections = (section,) if section else None
    for pkg in iter_packages(root, sections=sections):
        name = str(pkg.get("name", ""))
        candidates = {
            pkg["id"].casefold(),
            name.casefold(),
            name.split("/")[-1].casefold(),
        }
        if wanted in candidates:
            return pkg
    return None


def _score_package(pkg: dict, query: str) -> int:
    normalized_query = normalize_text(query)
    if not normalized_query:
        return 0
    query_tokens = tokenize(query)

    when_to_use = " ".join(str(x) for x in (pkg.get("whenToUse") or []))
    tasks = " ".join(str(x) for x in (pkg.get("tasks") or []))
    tags = " ".join(str(x) for x in (pkg.get("tags") or []))

    wt_norm = normalize_text(when_to_use)
    name_norm = normalize_text(f"{pkg.get('name', '')} {pkg.get('id', '')}")
    desc_norm = normalize_text(pkg.get("description", ""))
    tasks_norm = normalize_text(tasks)
    tags_norm = normalize_text(tags)
    haystack = " ".join([wt_norm, name_norm, desc_norm, tasks_norm, tags_norm])
    hay_tokens = tokenize(haystack)

    score = 0
    if normalized_query in wt_norm:
        score += 20
    if normalized_query in name_norm:
        score += 12
    if normalized_query in desc_norm or normalized_query in tasks_norm:
        score += 8

    matched_any = False
    for token in query_tokens:
        matched = False
        if token in wt_norm:
            score += 6
            matched = True
        if token in name_norm:
            score += 3
            matched = True
        if token in desc_norm:
            score += 2
            matched = True
        if token in tasks_norm:
            score += 2
            matched = True
        if token in tags_norm:
            score += 2
            matched = True
        if not matched and len(token) >= 3:
            if any(
                h.startswith(token) or (len(h) >= 3 and token.startswith(h))
                for h in hay_tokens
            ):
                score += 1
                matched = True
        matched_any = matched_any or matched
    return score if matched_any else 0


def search_packages(root, query: str, section=None) -> list[tuple[dict, int]]:
    """Return `(package, score)` sorted best-first for a task query."""
    results = []
    sections = (section,) if section else None
    for pkg in iter_packages(root, sections=sections):
        score = _score_package(pkg, query)
        if score > 0:
            results.append((pkg, score))
    results.sort(key=lambda item: (-item[1], item[0]["id"]))
    return results


def run_package(root, pkg: dict, args: list[str], capture: bool = False):
    """Execute the package entrypoint inside its package folder."""
    entry_name = pkg.get("entrypoint")
    package_dir = Path(pkg["_dir"]).resolve()
    if not entry_name:
        msg = "ERROR: package has no entrypoint in package.json"
        print(msg, file=sys.stderr)
        return subprocess.CompletedProcess([], 1, "", msg + "\n")

    entry = (package_dir / str(entry_name)).resolve()
    try:
        entry.relative_to(package_dir)
    except ValueError:
        msg = f"ERROR: entrypoint must stay inside package folder: {entry_name}"
        print(msg, file=sys.stderr)
        return subprocess.CompletedProcess([], 1, "", msg + "\n")
    if not entry.is_file():
        msg = f"ERROR: package entrypoint not found: {entry}"
        print(msg, file=sys.stderr)
        return subprocess.CompletedProcess([], 1, "", msg + "\n")

    clean_args = [str(a) for a in args]
    if clean_args and clean_args[0] == "--":
        clean_args = clean_args[1:]
    if entry.suffix.lower() in {".md", ".markdown", ".txt"}:
        text = entry.read_text(encoding="utf-8")
        print(text, end="" if text.endswith("\n") else "\n")
        return subprocess.CompletedProcess([str(entry)], 0, text, "")
    if entry.suffix.lower() == ".py":
        cmd = [sys.executable, str(entry), *clean_args]
    else:
        cmd = [str(entry), *clean_args]
    env = os.environ.copy()
    caller_cwd = os.getcwd()
    env.setdefault("EDITOR47_PKG_CALLER_CWD", caller_cwd)
    env["EDITOR47_PKG_DIR"] = str(package_dir)
    return subprocess.run(
        cmd,
        cwd=caller_cwd,
        capture_output=capture,
        text=capture,
        env=env,
    )


def platform_asset_key(system: str | None = None, machine: str | None = None) -> str:
    """Normalize OS/arch to a manifest asset key such as `windows-amd64`."""
    sysname = (system if system is not None else platform.system()).strip().lower()
    mach = (machine if machine is not None else platform.machine()).strip().lower()
    sysmap = {
        "windows": "windows",
        "win32": "windows",
        "linux": "linux",
        "darwin": "macos",
        "macos": "macos",
    }
    archmap = {
        "x86_64": "amd64",
        "amd64": "amd64",
        "x64": "amd64",
        "arm64": "arm64",
        "aarch64": "arm64",
        "i386": "386",
        "i686": "386",
    }
    return f"{sysmap.get(sysname, sysname)}-{archmap.get(mach, mach)}"


def runtime_os_name(system: str | None = None) -> str:
    sysname = (system if system is not None else platform.system()).strip().lower()
    return {"win32": "windows", "darwin": "macos"}.get(sysname, sysname)


def resolve_runtime_target(pkg: dict, runtime: dict) -> tuple[Path | None, str | None]:
    """Validate that runtime.target is a direct `*_local` dir inside the package."""
    target_name = str(runtime.get("target") or "")
    if not target_name or not target_name.endswith("_local"):
        return None, f"runtime.target must end with _local (ignored by git): {target_name!r}"
    package_dir = Path(pkg["_dir"]).resolve()
    target = (package_dir / target_name).resolve()
    if target.parent != package_dir or target == package_dir:
        return (
            None,
            f"runtime.target must be a direct _local folder inside {package_dir}",
        )
    return target, None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_file(url: str, dest: Path, expected_sha256: str) -> str:
    """Download *url* to *dest* with a size cap and verify its SHA-256."""
    digest = hashlib.sha256()
    total = 0
    req = urllib.request.Request(
        url, headers={"User-Agent": "Editor47-pkg-install/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as out:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > _MAX_BINARY_DOWNLOAD:
                    raise ValueError(
                        f"download exceeds {_MAX_BINARY_DOWNLOAD} bytes: {url}"
                    )
                digest.update(chunk)
                out.write(chunk)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"download failed: HTTP {exc.code} {url}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"download failed: {exc.reason}") from exc
    except (TimeoutError, OSError) as exc:
        raise RuntimeError(f"download failed: {exc}") from exc
    actual = digest.hexdigest()
    if actual != expected_sha256.lower():
        raise ValueError(
            f"sha256 mismatch for {dest.name}: expected {expected_sha256}, got {actual}"
        )
    return actual


def _copy_limited(src, dst, max_bytes: int, label: str) -> None:
    total = 0
    while True:
        chunk = src.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValueError(f"archive member {label!r} exceeds {max_bytes} bytes")
        dst.write(chunk)


def extract_binary_from_archive(
    archive_path: Path,
    binary_name: str,
    dest: Path,
    max_bytes: int = _MAX_BINARY_EXTRACT,
) -> None:
    """Extract only the single named binary member, never the whole archive.

    Matching by basename and streaming directly to *dest* avoids path-traversal
    issues from archive entries such as `../evil` while keeping other archive
    files (README/LICENSE or anything unexpected) out of `runtime_local`.
    """
    archive_path = Path(archive_path)
    dest = Path(dest)
    name_lower = archive_path.name.lower()
    members = []
    if name_lower.endswith(".zip"):
        with zipfile.ZipFile(archive_path) as zf:
            infos = [
                info
                for info in zf.infolist()
                if not info.is_dir()
                and PurePosixPath(info.filename.replace("\\", "/")).name == binary_name
            ]
            if len(infos) != 1:
                raise ValueError(
                    f"expected exactly one {binary_name!r} in {archive_path.name}, "
                    f"found {len(infos)}"
                )
            with zf.open(infos[0]) as src, open(dest, "wb") as dst:
                _copy_limited(src, dst, max_bytes, binary_name)
        members = infos
    elif name_lower.endswith((".tar.gz", ".tgz")):
        with tarfile.open(archive_path, "r:*") as tf:
            found = [
                m
                for m in tf.getmembers()
                if m.isfile()
                and PurePosixPath(m.name.replace("\\", "/")).name == binary_name
            ]
            if len(found) != 1:
                raise ValueError(
                    f"expected exactly one {binary_name!r} in {archive_path.name}, "
                    f"found {len(found)}"
                )
            src = tf.extractfile(found[0])
            if src is None:
                raise ValueError(f"could not read {binary_name!r} from archive")
            with src, open(dest, "wb") as dst:
                _copy_limited(src, dst, max_bytes, binary_name)
            members = found
    else:
        raise ValueError(f"unsupported archive type: {archive_path.name}")
    if members and dest.stat().st_size == 0:
        dest.unlink(missing_ok=True)
        raise ValueError(f"archive member {binary_name!r} is empty")
    if os.name != "nt":
        os.chmod(dest, 0o755)


def install_release_binary(root, pkg: dict) -> int:
    """Install a pinned GitHub release asset into the ignored `*_local` folder."""
    rid = pkg.get("id")
    runtime = pkg.get("runtime") or {}
    target, target_error = resolve_runtime_target(pkg, runtime)
    if target_error:
        print(f"ERROR: {target_error}", file=sys.stderr)
        return 1
    assert target is not None

    repo = str(runtime.get("repo") or "")
    tag = str(runtime.get("tag") or "")
    if not _REPO_SLUG_RE.fullmatch(repo):
        print(f"ERROR: {rid} runtime.repo is invalid: {repo!r}", file=sys.stderr)
        return 1
    if not _TAG_RE.fullmatch(tag):
        print(f"ERROR: {rid} runtime.tag is invalid: {tag!r}", file=sys.stderr)
        return 1
    assets = runtime.get("assets") or {}
    if not isinstance(assets, dict):
        print(f"ERROR: {rid} runtime.assets must be an object", file=sys.stderr)
        return 1
    key = platform_asset_key()
    asset = assets.get(key)
    if not isinstance(asset, dict):
        supported = ", ".join(sorted(assets)) or "(none)"
        print(
            f"ERROR: {rid} has no runtime asset for platform {key!r} "
            f"(supported: {supported})",
            file=sys.stderr,
        )
        return 1
    asset_name = str(asset.get("name") or "")
    expected_sha = str(asset.get("sha256") or "").lower()
    if (
        not asset_name
        or "/" in asset_name
        or "\\" in asset_name
        or PurePosixPath(asset_name).name != asset_name
    ):
        print(f"ERROR: {rid} runtime asset name is invalid: {asset_name!r}", file=sys.stderr)
        return 1
    if not _SHA256_RE.fullmatch(expected_sha):
        print(
            f"ERROR: {rid} runtime asset {asset_name} needs a pinned 64-char sha256",
            file=sys.stderr,
        )
        return 1

    binary_field = runtime.get("binary")
    if isinstance(binary_field, dict):
        binary_name = binary_field.get(runtime_os_name()) or binary_field.get("default")
    else:
        binary_name = binary_field
    binary_name = str(binary_name or "")
    if (
        not binary_name
        or "/" in binary_name
        or "\\" in binary_name
        or PurePosixPath(binary_name).name != binary_name
        or binary_name in {".", ".."}
    ):
        print(f"ERROR: {rid} runtime.binary is invalid: {binary_name!r}", file=sys.stderr)
        return 1

    target.mkdir(parents=True, exist_ok=True)
    asset_url = (
        f"https://github.com/{repo}/releases/download/"
        f"{urllib.parse.quote(tag, safe='')}/{urllib.parse.quote(asset_name)}"
    )
    print(f"Downloading {repo} {tag} asset: {asset_name}")
    part_path = target / f"{binary_name}.part"
    with tempfile.TemporaryDirectory(prefix="editor47-pkg-") as td:
        archive_path = Path(td) / asset_name
        try:
            download_file(asset_url, archive_path, expected_sha)
            extract_binary_from_archive(archive_path, binary_name, part_path)
            os.replace(part_path, target / binary_name)
        except Exception as exc:  # noqa: BLE001 - report install failures cleanly
            part_path.unlink(missing_ok=True)
            print(
                f"ERROR: failed to install binary runtime for {rid}: {exc}",
                file=sys.stderr,
            )
            return 1
    installed = target / binary_name
    print(f"Installed binary: {installed} (sha256 verified: {expected_sha})")
    verify_args = runtime.get("verify_args") or []
    if verify_args:
        verify = run_package(root, pkg, [str(a) for a in verify_args])
        return verify.returncode
    return 0


def install_package_script(root, pkg: dict) -> int:
    """Run a package-local installer script targeting the ignored `*_local` folder."""
    rid = pkg.get("id")
    runtime = pkg.get("runtime") or {}
    target, target_error = resolve_runtime_target(pkg, runtime)
    if target_error:
        print(f"ERROR: {target_error}", file=sys.stderr)
        return 1
    assert target is not None

    script_name = str(runtime.get("script") or "")
    if not script_name:
        print(f"ERROR: {rid} runtime.script is empty", file=sys.stderr)
        return 1
    package_dir = Path(pkg["_dir"]).resolve()
    script_path = (package_dir / script_name).resolve()
    try:
        script_path.relative_to(package_dir)
    except ValueError:
        print(
            f"ERROR: {rid} runtime.script must stay inside package folder: {script_name}",
            file=sys.stderr,
        )
        return 1
    if not script_path.is_file():
        print(f"ERROR: {rid} runtime.script not found: {script_path}", file=sys.stderr)
        return 1

    extra_args = [str(a) for a in (runtime.get("args") or [])]
    cmd = [sys.executable, str(script_path), "--target", str(target), *extra_args]
    print("Installing via package script:", " ".join(cmd))
    cp = subprocess.run(cmd, cwd=str(package_dir))
    if cp.returncode != 0:
        return cp.returncode
    verify_args = runtime.get("verify_args") or []
    if verify_args:
        verify = run_package(root, pkg, [str(a) for a in verify_args])
        return verify.returncode
    return 0


def install_package(root, pkg: dict) -> int:
    """Install a package runtime into its ignored `*_local` target folder."""
    runtime = pkg.get("runtime") or {}
    runtime_type = runtime.get("type")
    if runtime_type == "github-release-binary":
        return install_release_binary(root, pkg)
    if runtime_type == "package-installer":
        return install_package_script(root, pkg)
    if runtime_type != "python-pip":
        print(
            f"ERROR: {pkg.get('id')} has no supported runtime install definition "
            "(expected runtime.type = python-pip, github-release-binary, or package-installer)",
            file=sys.stderr,
        )
        return 1
    packages = [str(x) for x in (runtime.get("packages") or []) if str(x).strip()]
    if not packages:
        print(f"ERROR: {pkg.get('id')} runtime.packages is empty", file=sys.stderr)
        return 1
    target, target_error = resolve_runtime_target(pkg, runtime)
    if target_error:
        print(f"ERROR: {target_error}", file=sys.stderr)
        return 1
    assert target is not None
    target.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-input",
        "--upgrade",
        "--target",
        str(target),
        *packages,
    ]
    print("Installing:", " ".join(cmd))
    cp = subprocess.run(cmd)
    if cp.returncode != 0:
        return cp.returncode
    verify_args = runtime.get("verify_args") or []
    if verify_args:
        verify = run_package(root, pkg, [str(a) for a in verify_args])
        return verify.returncode
    return 0


def _public_package(pkg: dict) -> dict:
    result = {k: v for k, v in pkg.items() if not k.startswith("_")}
    result["section"] = pkg.get("_section", "packages")
    result["packageDir"] = f"{result['section']}/{pkg['id']}"
    return result


def _print_package_row(pkg: dict) -> None:
    when = "; ".join(str(x) for x in (pkg.get("whenToUse") or []))
    if len(when) > 96:
        when = when[:93] + "..."
    print(
        f"{pkg['id']:22} {str(pkg.get('kind', '?')):11} "
        f"{str(pkg.get('version', '-')):12} {when}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pkg.py",
        description="Search, inspect, install and run Editor_47 general packages.",
    )
    parser.add_argument("--selftest", action="store_true", help="run offline self-test")
    parser.add_argument("--packages-root", default=None, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command")

    p_list = sub.add_parser("list", help="list packages/connections")
    p_list.add_argument("--json", action="store_true")
    p_list.add_argument("--section", choices=SECTIONS, default=None)

    p_search = sub.add_parser("search", help="find packages/connections by task description")
    p_search.add_argument("query", nargs="+")
    p_search.add_argument("--limit", type=int, default=5)
    p_search.add_argument("--json", action="store_true")
    p_search.add_argument("--section", choices=SECTIONS, default=None)

    p_show = sub.add_parser("show", help="show one package/connection manifest and paths")
    p_show.add_argument("id")
    p_show.add_argument("--json", action="store_true")
    p_show.add_argument("--section", choices=SECTIONS, default=None)

    p_install = sub.add_parser("install", help="install a package/connection runtime locally")
    p_install.add_argument("id")
    p_install.add_argument("--section", choices=SECTIONS, default=None)

    p_run = sub.add_parser("run", help="run a package/connection entrypoint")
    p_run.add_argument("id")
    p_run.add_argument("--section", choices=SECTIONS, default=None)
    p_run.add_argument("args", nargs=argparse.REMAINDER)
    return parser


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()

    root = Path(args.packages_root).resolve() if args.packages_root else REPO_ROOT
    if not args.command:
        parser.print_help()
        return 1

    if args.command == "list":
        sections = (args.section,) if args.section else None
        pkgs = iter_packages(root, sections=sections)
        if args.json:
            print(json.dumps([_public_package(p) for p in pkgs], ensure_ascii=False, indent=2))
        elif not pkgs:
            print("No packages or connections found.")
        else:
            for section in (sections or SECTIONS):
                group = [p for p in pkgs if p.get("_section") == section]
                if not group:
                    continue
                print(f"[{section}]")
                print(f"{'id':22} {'kind':11} {'version':12} whenToUse")
                for pkg in group:
                    _print_package_row(pkg)
                print()
        return 0

    if args.command == "search":
        query = " ".join(args.query)
        matches = search_packages(root, query, section=args.section)[
            : max(1, args.limit)
        ]
        if args.json:
            payload = [
                {"package": _public_package(pkg), "score": score}
                for pkg, score in matches
            ]
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        elif not matches:
            print(f"No package matched: {query}")
        else:
            print(f"Matches for: {query}")
            for pkg, score in matches:
                _print_package_row(pkg)
                print(
                    f"    score={score}  "
                    f"dir={pkg.get('_section', 'packages')}/{pkg['id']}"
                )
        return 0 if matches else 1

    if args.command == "show":
        pkg = find_package(root, args.id, section=args.section)
        if not pkg:
            print(f"Package not found: {args.id}", file=sys.stderr)
            return 1
        section = pkg.get("_section", "packages")
        if args.json:
            print(json.dumps(_public_package(pkg), ensure_ascii=False, indent=2))
            return 0
        print(f"id          : {pkg['id']}")
        print(f"section     : {section}")
        print(f"name        : {pkg.get('name')}")
        print(f"version     : {pkg.get('version', '-')}")
        print(f"kind        : {pkg.get('kind', '-')}")
        print(f"license     : {pkg.get('license', '-')}")
        print(f"description : {pkg.get('description', '')}")
        print("whenToUse   :")
        for item in pkg.get("whenToUse") or []:
            print(f"  - {item}")
        if pkg.get("tasks"):
            print(f"tasks       : {', '.join(str(x) for x in pkg['tasks'])}")
        print(f"entrypoint  : {section}/{pkg['id']}/{pkg.get('entrypoint', '-')}")
        if pkg.get("upstreamId"):
            print(f"upstreamId  : {pkg['upstreamId']}")
        if pkg.get("doc"):
            print(f"doc         : {section}/{pkg['id']}/{pkg['doc']}")
        return 0

    if args.command == "install":
        pkg = find_package(root, args.id, section=args.section)
        if not pkg:
            print(f"Package not found: {args.id}", file=sys.stderr)
            return 1
        print(f"Installing package {pkg['id']} ({pkg.get('version', '-')})...")
        return install_package(root, pkg)

    if args.command == "run":
        pkg = find_package(root, args.id, section=args.section)
        if not pkg:
            print(f"Package not found: {args.id}", file=sys.stderr)
            return 1
        return run_package(root, pkg, args.args).returncode

    parser.print_help()
    return 1


def selftest() -> int:
    checks = 0

    def ok(cond, msg):
        nonlocal checks
        if not cond:
            raise AssertionError(msg)
        checks += 1
        print(f"  ok {checks}: {msg}")

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        packages = root / "packages"

        demo = packages / "demo-tool"
        demo.mkdir(parents=True)
        (demo / "package.json").write_text(
            json.dumps(
                {
                    "name": "@editor47/demo-tool",
                    "version": "1.0.0",
                    "description": "Demo downloader for tests",
                    "kind": "tool",
                    "license": "MIT",
                    "private": True,
                    "whenToUse": [
                        "دانلود ویدیو از URL",
                        "download video from a site",
                    ],
                    "tasks": ["media.download.video"],
                    "entrypoint": "run.py",
                    "runtime": {
                        "type": "python-pip",
                        "packages": ["demo-tool==1.0.0"],
                        "target": "runtime_local",
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (demo / "run.py").write_text(
            "import sys\nprint('|'.join(sys.argv[1:]))\n", encoding="utf-8"
        )

        skill = packages / "skill-audio-panel-3"
        skill.mkdir(parents=True)
        (skill / "package.json").write_text(
            json.dumps(
                {
                    "name": "@editor47/skill-audio-panel-3",
                    "version": "1.0.0",
                    "description": "General recipe for editing a 3-person podcast audio",
                    "kind": "skill",
                    "license": "UNLICENSED",
                    "private": True,
                    "whenToUse": [
                        "تدوین صدای سه‌نفره",
                        "3-person audio edit",
                    ],
                    "tasks": ["audio.edit.panel-3"],
                    "entrypoint": "SKILL.md",
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (skill / "SKILL.md").write_text("# demo skill\n", encoding="utf-8")

        connections = root / "connections"
        conn = connections / "demo-connection"
        conn.mkdir(parents=True)
        (conn / "package.json").write_text(
            json.dumps(
                {
                    "name": "@editor47/demo-connection",
                    "version": "2.0.0",
                    "description": "Demo external service connection",
                    "kind": "connection",
                    "license": "MIT",
                    "private": True,
                    "whenToUse": [
                        "اتصال به سرویس بیرونی",
                        "connect to external service",
                    ],
                    "tasks": ["service.connect.demo"],
                    "entrypoint": "run.py",
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (conn / "run.py").write_text(
            "import sys\nprint('conn:' + '|'.join(sys.argv[1:]))\n", encoding="utf-8"
        )

        bad = packages / "bad-tool"
        bad.mkdir(parents=True)
        (bad / "package.json").write_text(
            json.dumps(
                {
                    "name": "@editor47/bad-tool",
                    "version": "1.0.0",
                    "description": "Broken fixture",
                    "kind": "tool",
                    "whenToUse": ["broken fixture"],
                    "entrypoint": "missing.py",
                    "runtime": {
                        "type": "python-pip",
                        "packages": ["nope==0.0.0"],
                        "target": "../outside_local",
                    },
                }
            ),
            encoding="utf-8",
        )

        pkgs = iter_packages(root)
        ok(
            {p["id"] for p in pkgs}
            == {"demo-tool", "skill-audio-panel-3", "bad-tool", "demo-connection"},
            "iter_packages finds manifests in packages/ and connections/",
        )
        ok(
            find_package(root, "demo-connection")["_section"] == "connections"
            and find_package(root, "demo-tool")["_section"] == "packages",
            "find_package records the section of each manifest",
        )
        ok(
            [p["id"] for p in iter_packages(root, sections=("packages",))]
            == ["bad-tool", "demo-tool", "skill-audio-panel-3"],
            "iter_packages can be limited to one section",
        )
        ok(
            _public_package(find_package(root, "demo-connection"))["packageDir"]
            == "connections/demo-connection",
            "public package metadata uses the real section path",
        )
        ok(
            find_package(root, "demo-tool")["name"] == "@editor47/demo-tool",
            "find_package matches folder id",
        )
        ok(
            find_package(root, "@editor47/skill-audio-panel-3")["id"]
            == "skill-audio-panel-3",
            "find_package matches scoped name",
        )
        ok(
            find_package(root, "skill-audio-panel-3")["kind"] == "skill",
            "find_package matches unscoped name",
        )

        res = search_packages(root, "دانلود ویدیو")
        ok(res and res[0][0]["id"] == "demo-tool", "search matches Persian whenToUse")
        res = search_packages(root, "download video from site")
        ok(res and res[0][0]["id"] == "demo-tool", "search matches English whenToUse")
        res = search_packages(root, "سه نفره")
        ok(
            res and res[0][0]["id"] == "skill-audio-panel-3",
            "search normalizes ZWNJ in Persian phrase",
        )
        res = search_packages(root, "اتصال به سرویس", section="connections")
        ok(
            res and res[0][0]["id"] == "demo-connection",
            "search can be limited to the connections section",
        )
        ok(
            search_packages(root, "zzzz-no-such-task") == [],
            "search returns empty for unknown query",
        )

        cp = run_package(root, find_package(root, "demo-connection"), ["a"], capture=True)
        ok(
            cp.returncode == 0 and cp.stdout.strip() == "conn:a",
            "run_package executes a connection entrypoint",
        )

        cp = run_package(root, find_package(root, "demo-tool"), ["a", "b"], capture=True)
        ok(
            cp.returncode == 0 and cp.stdout.strip() == "a|b",
            "run_package executes python entrypoint with args",
        )

        # Verify caller CWD is preserved (relative -o paths resolve in caller CWD, not package_dir!)
        (packages / "demo-tool" / "cwd_check.py").write_text("import os; print(os.getcwd())\n", encoding="utf-8")
        cwd_pkg = dict(find_package(root, "demo-tool"), entrypoint="cwd_check.py")
        cp_cwd = run_package(root, cwd_pkg, [], capture=True)
        ok(
            cp_cwd.returncode == 0 and Path(cp_cwd.stdout.strip()).resolve() == Path.cwd().resolve(),
            "run_package preserves caller working directory for relative paths",
        )

        cp = run_package(root, find_package(root, "skill-audio-panel-3"), [], capture=True)
        ok(
            cp.returncode == 0 and "# demo skill" in cp.stdout,
            "run_package prints markdown entrypoint content",
        )

        cp = run_package(root, find_package(root, "bad-tool"), [], capture=True)
        err = ((cp.stdout or "") + (cp.stderr or "")).lower()
        ok(
            cp.returncode != 0 and "not found" in err,
            "run_package reports missing entrypoint without crashing",
        )

        outside = root / "outside_local"
        bad_pkg = find_package(root, "bad-tool")
        rc = install_package(root, bad_pkg)
        ok(
            rc != 0 and not outside.exists(),
            "install_package rejects target outside package _local dir",
        )

        ok(
            platform_asset_key("Windows", "AMD64") == "windows-amd64"
            and platform_asset_key("Darwin", "arm64") == "macos-arm64",
            "platform_asset_key normalizes OS/arch keys",
        )

        work = root / "extract-test"
        work.mkdir()
        archive = work / "demo.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("../evil.bin", b"outside")
            zf.writestr("nested/demo.exe", b"binary-bytes")
        extracted = work / "demo.exe"
        extract_binary_from_archive(archive, "demo.exe", extracted)
        ok(
            extracted.read_bytes() == b"binary-bytes"
            and not (root / "evil.bin").exists()
            and sha256_file(extracted) == hashlib.sha256(b"binary-bytes").hexdigest(),
            "extract_binary_from_archive extracts only the named binary safely",
        )

        too_big = work / "too-big.exe"
        oversized = False
        try:
            extract_binary_from_archive(archive, "demo.exe", too_big, max_bytes=4)
        except ValueError:
            oversized = True
        ok(
            oversized,
            "extract_binary_from_archive enforces the extracted binary size cap",
        )

        bad_binary = packages / "bad-binary"
        bad_binary.mkdir()
        (bad_binary / "package.json").write_text(
            json.dumps(
                {
                    "name": "@editor47/bad-binary",
                    "version": "1.0.0",
                    "description": "Broken binary fixture",
                    "kind": "tool",
                    "whenToUse": ["broken binary fixture"],
                    "entrypoint": "run.py",
                    "runtime": {
                        "type": "github-release-binary",
                        "repo": "demo/demo",
                        "tag": "v1.0.0",
                        "assets": {},
                        "binary": "demo.exe",
                        "target": "../outside_binary_local",
                    },
                }
            ),
            encoding="utf-8",
        )
        (bad_binary / "run.py").write_text("print('x')\n", encoding="utf-8")
        rc = install_package(root, find_package(root, "bad-binary"))
        ok(
            rc != 0 and not (root / "outside_binary_local").exists(),
            "install_release_binary rejects target outside package _local dir",
        )

        scripted = packages / "demo-scripted"
        scripted.mkdir()
        (scripted / "package.json").write_text(
            json.dumps(
                {
                    "name": "@editor47/demo-scripted",
                    "version": "1.0.0",
                    "description": "Scripted local installer fixture",
                    "kind": "tool",
                    "whenToUse": ["scripted local installer"],
                    "entrypoint": "run.py",
                    "runtime": {
                        "type": "package-installer",
                        "script": "install.py",
                        "target": "runtime_local",
                        "verify_args": ["--version"],
                    },
                }
            ),
            encoding="utf-8",
        )
        (scripted / "install.py").write_text(
            "import argparse, pathlib\n"
            "ap = argparse.ArgumentParser()\n"
            "ap.add_argument('--target', required=True)\n"
            "args = ap.parse_args()\n"
            "p = pathlib.Path(args.target)\n"
            "p.mkdir(parents=True, exist_ok=True)\n"
            "(p / 'ok.txt').write_text('installed', encoding='utf-8')\n",
            encoding="utf-8",
        )
        (scripted / "run.py").write_text(
            "import pathlib, sys\n"
            "p = pathlib.Path(__file__).parent / 'runtime_local' / 'ok.txt'\n"
            "sys.exit(0 if p.is_file() else 1)\n",
            encoding="utf-8",
        )
        rc = install_package(root, find_package(root, "demo-scripted"))
        ok(
            rc == 0 and (scripted / "runtime_local" / "ok.txt").is_file(),
            "install_package_script installs into package *_local and runs verify_args",
        )

    print(f"PKG SELFTEST: OK ({checks} checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

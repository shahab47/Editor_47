"""Entrypoint for the `youtube` connection (manifest alias: `youtube-upload`).

Two modes:
  1. `upload <video> ...` — reads a JSON metadata sidecar (Persian-friendly UTF-8),
     validates it, writes a temporary upstream metaJSON, and calls youtubeuploader.
  2. Any other flag (e.g. `-version`, `-filename ...`) — raw pass-through to the
     pinned youtubeuploader binary, with safe defaults for `-secrets` and `-cache`
     pointing into the ignored `runtime_local/` folder.
"""

from __future__ import annotations

from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parents[1]
CHANNELS_SCRIPT = REPO_ROOT / "shared" / "scripts" / "channels.py"


def _load_channel_registry_module():
    spec = importlib.util.spec_from_file_location("editor47_channels", CHANNELS_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load channel registry helper: {CHANNELS_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


channel_registry = _load_channel_registry_module()
RUNTIME_DIR = PACKAGE_DIR / "runtime_local"
CALLER_CWD = Path(os.environ.get("EDITOR47_PKG_CALLER_CWD") or Path.cwd()).resolve()
DEFAULT_SECRETS = RUNTIME_DIR / "client_secrets.json"
DEFAULT_TOKEN = RUNTIME_DIR / "request.token"

UPSTREAM_META_KEYS = {
    "title",
    "description",
    "tags",
    "privacyStatus",
    "madeForKids",
    "embeddable",
    "license",
    "publicStatsViewable",
    "publishAt",
    "categoryId",
    "recordingDate",
    "playlistIds",
    "playlistTitles",
    "language",
    "localizations",
    "containsSyntheticMedia",
    "hasPaidProductPlacement",
}
WRAPPER_META_KEYS = {"thumbnail", "caption", "secrets", "cache", "metaJSONout"}
BOOL_META_KEYS = {
    "madeForKids",
    "embeddable",
    "publicStatsViewable",
    "containsSyntheticMedia",
    "hasPaidProductPlacement",
}
STRING_LIST_KEYS = {"tags", "playlistIds", "playlistTitles"}
PRIVACY_VALUES = {"private", "unlisted", "public"}
RESERVED_EXTRA_FLAGS = {
    "filename",
    "metaJSON",
    "secrets",
    "cache",
    "metaJSONout",
    "thumbnail",
    "caption",
}
INFO_FLAGS = {
    "-h",
    "--help",
    "-help",
    "-version",
    "--version",
    "-version=true",
    "--version=true",
}

USAGE = """youtube — upload/schedule videos on YouTube via youtubeuploader

Usage:
  pkg.py run youtube upload <video> [options] [-- <extra youtubeuploader flags>]
  pkg.py run youtube -version
  pkg.py run youtube <raw youtubeuploader flags...>
  pkg.py run youtube --selftest

(`youtube-upload` is accepted as an alias of the same connection.)

Upload options:
  --meta FILE       Metadata JSON (default: <video-stem>.upload.json, then upload.json)
  --channel ID      Channel id from shared/channels/registry.json (default: infer from video path)
  --secrets FILE    Google OAuth client_secrets.json (default: channel credentials folder)
  --cache FILE      OAuth token cache (default: channel credentials folder)
  --meta-out FILE   Write uploaded video metadata receipt JSON to this path
  --dry-run         Validate metadata and print the plan without uploading
  --                Everything after this is passed to youtubeuploader as extra flags

The metadata JSON accepts youtubeuploader metaJSON keys (title, description, tags,
privacyStatus, publishAt, categoryId, language, playlistIds, localizations, ...)
plus wrapper-only keys: thumbnail, caption, secrets, cache, metaJSONout.

Channels are defined in shared/channels/registry.json (tracked; public metadata only).
Per-channel OAuth secrets/tokens live in git-ignored
channels_local/<platform>/<channel-id>/client_secrets.json and request.token.
Channels with privacyPolicy "private_only" accept only privacyStatus "private"
and reject publishAt. After upload, the returned channelId is verified.
"""


class UsageError(Exception):
    """Command-line usage error (exit code 2)."""


class UserError(Exception):
    """Validation or configuration error (exit code 1)."""


def _reconfigure_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass


def find_binary() -> Path | None:
    for name in ("youtubeuploader.exe", "youtubeuploader"):
        candidate = RUNTIME_DIR / name
        if candidate.is_file():
            return candidate
    return None


def caller_path(value: str) -> Path:
    p = Path(str(value)).expanduser()
    if not p.is_absolute():
        p = CALLER_CWD / p
    return p.resolve()


def is_url(value: str) -> bool:
    return urlparse(str(value)).scheme.lower() in {"http", "https"}


def resolve_meta_ref(value: str, meta_dir: Path) -> str:
    """Resolve a path from metadata JSON relative to the metadata file's folder."""
    if is_url(value):
        return str(value)
    p = Path(str(value)).expanduser()
    if not p.is_absolute():
        p = meta_dir / p
    return str(p.resolve())


def parse_upload_args(args: list[str]) -> dict:
    result = {
        "help": False,
        "video": None,
        "meta": None,
        "channel": None,
        "secrets": None,
        "cache": None,
        "meta_out": None,
        "dry_run": False,
        "extra": [],
    }
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            result["extra"] = list(args[i + 1 :])
            break
        if arg in {"-h", "--help"}:
            result["help"] = True
            i += 1
            continue
        if arg == "--dry-run":
            result["dry_run"] = True
            i += 1
            continue
        if arg in {"--meta", "--channel", "--secrets", "--cache", "--meta-out"}:
            if i + 1 >= len(args):
                raise UsageError(f"{arg} requires a value")
            key = {
                "--meta": "meta",
                "--channel": "channel",
                "--secrets": "secrets",
                "--cache": "cache",
                "--meta-out": "meta_out",
            }[arg]
            result[key] = args[i + 1]
            i += 2
            continue
        matched = False
        for prefix, key in (
            ("--meta=", "meta"),
            ("--channel=", "channel"),
            ("--secrets=", "secrets"),
            ("--cache=", "cache"),
            ("--meta-out=", "meta_out"),
        ):
            if arg.startswith(prefix):
                result[key] = arg.split("=", 1)[1]
                matched = True
                break
        if matched:
            i += 1
            continue
        if arg.startswith("-"):
            raise UsageError(
                f"unknown upload option {arg!r}; put extra youtubeuploader flags after `--`"
            )
        if result["video"] is None:
            result["video"] = arg
        else:
            raise UsageError(f"unexpected positional argument: {arg!r}")
        i += 1
    return result


def discover_meta(video_path: Path, explicit: str | None) -> Path:
    if explicit:
        meta_path = caller_path(explicit)
        if not meta_path.is_file():
            raise UserError(f"metadata file not found: {meta_path}")
        return meta_path
    candidates = [
        video_path.with_name(f"{video_path.stem}.upload.json"),
        video_path.with_name("upload.json"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    names = ", ".join(c.name for c in candidates)
    raise UserError(
        f"no metadata file found next to {video_path.name} "
        f"(looked for {names}); create one or pass --meta"
    )


def load_metadata(meta_path: Path) -> dict:
    try:
        text = meta_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise UserError(f"cannot read metadata file {meta_path}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise UserError(f"invalid JSON in {meta_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise UserError(f"metadata JSON must be an object: {meta_path}")
    unknown = sorted(set(data) - UPSTREAM_META_KEYS - WRAPPER_META_KEYS)
    if unknown:
        raise UserError(
            "unknown metadata key(s): "
            + ", ".join(unknown)
            + "; allowed keys are youtubeuploader metaJSON keys plus "
            + ", ".join(sorted(WRAPPER_META_KEYS))
        )
    return data


def _validate_meta(meta: dict) -> None:
    title = meta.get("title")
    if not isinstance(title, str) or not title.strip():
        raise UserError("metadata.title is required and must be a non-empty string")
    if "description" in meta and not isinstance(meta["description"], str):
        raise UserError("metadata.description must be a string")
    for key in STRING_LIST_KEYS:
        if key in meta:
            value = meta[key]
            if not isinstance(value, list) or not all(
                isinstance(item, str) for item in value
            ):
                raise UserError(f"metadata.{key} must be a list of strings")
    for key in BOOL_META_KEYS:
        if key in meta and not isinstance(meta[key], bool):
            raise UserError(f"metadata.{key} must be true or false")
    for key in ("categoryId", "language", "recordingDate", "license"):
        if key in meta and (not isinstance(meta[key], str) or not meta[key].strip()):
            raise UserError(f"metadata.{key} must be a non-empty string")
    if "license" in meta and meta["license"] not in {"youtube", "creativeCommon"}:
        raise UserError("metadata.license must be 'youtube' or 'creativeCommon'")
    if meta.get("privacyStatus", "private") not in PRIVACY_VALUES:
        raise UserError(
            "metadata.privacyStatus must be one of: " + ", ".join(sorted(PRIVACY_VALUES))
        )
    if "localizations" in meta:
        loc = meta["localizations"]
        if not isinstance(loc, dict):
            raise UserError("metadata.localizations must be an object")
        for lang, entry in loc.items():
            if not isinstance(lang, str) or not isinstance(entry, dict):
                raise UserError(
                    "metadata.localizations entries must be objects keyed by language"
                )
            extra = set(entry) - {"title", "description"}
            if extra:
                raise UserError(
                    f"metadata.localizations.{lang} has unknown key(s): "
                    + ", ".join(sorted(extra))
                )
            for field in ("title", "description"):
                if field in entry and not isinstance(entry[field], str):
                    raise UserError(
                        f"metadata.localizations.{lang}.{field} must be a string"
                    )
    if "publishAt" in meta:
        value = meta["publishAt"]
        if not isinstance(value, str) or not value.strip():
            raise UserError(
                "metadata.publishAt must be yyyy-mm-dd or yyyy-mm-ddThh:mm:ss+zz:zz"
            )
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise UserError(
                "metadata.publishAt must be yyyy-mm-dd or yyyy-mm-ddThh:mm:ss+zz:zz"
            ) from exc
        if meta.get("privacyStatus", "private") != "private":
            raise UserError(
                "metadata.publishAt requires metadata.privacyStatus to be 'private' "
                "(YouTube keeps scheduled videos private until publishAt)"
            )


def _validate_wrapper_string(meta: dict, key: str) -> str | None:
    if key not in meta:
        return None
    value = meta[key]
    if not isinstance(value, str) or not value.strip():
        raise UserError(f"metadata.{key} must be a non-empty string")
    return value


def _validate_extra_args(extra: list[str]) -> None:
    for arg in extra:
        match = re.match(r"^--?([A-Za-z][A-Za-z0-9]*)(?:=|$)", arg)
        if match and match.group(1) in RESERVED_EXTRA_FLAGS:
            raise UserError(
                f"flag -{match.group(1)} is managed by the upload wrapper; "
                "set it in metadata JSON or the upload options instead"
            )


def _load_registry_file(registry_path: Path | str | None = None):
    try:
        return channel_registry.load_registry(registry_path, allow_missing=True)
    except channel_registry.ChannelError as exc:
        raise UserError(str(exc)) from exc


def resolve_channel_info(
    channel_arg: str | None,
    video_path: Path,
    meta_path: Path | None = None,
    *,
    registry_path: Path | str | None = None,
    repo_root: Path | None = None,
):
    """Return (channel, credentials, registry) for a path/explicit channel id.

    Legacy behavior is kept only when the channel registry file is absent.
    """
    registry = _load_registry_file(registry_path)
    if registry is None and not channel_arg:
        return None, None, None
    if registry is None:
        raise UserError(
            f"channel {channel_arg!r} cannot be resolved: "
            "shared/channels/registry.json was not found"
        )
    base = Path(repo_root).resolve() if repo_root else REPO_ROOT
    if channel_arg:
        try:
            channel = channel_registry.get_channel(channel_arg, registry=registry)
        except channel_registry.ChannelError as exc:
            raise UserError(str(exc)) from exc
    else:
        found: list[str] = []
        for candidate in (video_path, meta_path):
            if candidate is None:
                continue
            cid = channel_registry.infer_channel(
                candidate, registry=registry, repo_root=base
            )
            if cid and cid not in found:
                found.append(cid)
        if len(found) > 1:
            raise UserError(
                "video and metadata resolve to different channels "
                f"({', '.join(found)}); pass --channel explicitly"
            )
        if found:
            channel = channel_registry.get_channel(found[0], registry=registry)
        elif len(registry["channels"]) == 1:
            sole_id = next(iter(registry["channels"]))
            channel = channel_registry.get_channel(sole_id, registry=registry)
        else:
            available = ", ".join(sorted(registry["channels"])) or "(none)"
            raise UserError(
                f"cannot determine channel for {video_path}; pass --channel <id> "
                f"({available}) or bind this project in shared/channels/registry.json"
            )
    try:
        creds = channel_registry.channel_credentials(
            channel["id"], registry=registry, repo_root=base
        )
    except channel_registry.ChannelError as exc:
        raise UserError(str(exc)) from exc
    return channel, creds, registry


def apply_channel_policy(meta: dict, channel: dict | None) -> None:
    if not channel:
        return
    if channel["privacyPolicy"] == "private_only":
        if "publishAt" in meta:
            raise UserError(
                f"channel {channel['id']!r} uses privacyPolicy 'private_only'; "
                "metadata.publishAt is not allowed"
            )
        if meta.get("privacyStatus", "private") != "private":
            raise UserError(
                f"channel {channel['id']!r} uses privacyPolicy 'private_only'; "
                "metadata.privacyStatus must be 'private'"
            )


def extract_channel_ids(payload: object) -> set[str]:
    found: set[str] = set()
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key == "channelId" and isinstance(value, str) and value:
                found.add(value)
            else:
                found |= extract_channel_ids(value)
    elif isinstance(payload, list):
        for item in payload:
            found |= extract_channel_ids(item)
    return found


def verify_upload_channel(receipt_path: Path, channel: dict | None) -> int:
    if not channel:
        return 0
    expected = channel["youtubeChannelId"]
    if not receipt_path.is_file():
        print(
            f"WARNING: upload receipt not found at {receipt_path}; "
            "cannot verify uploaded channel",
            file=sys.stderr,
        )
        return 0
    try:
        payload = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(
            f"WARNING: cannot read upload receipt {receipt_path} to verify channel: {exc}",
            file=sys.stderr,
        )
        return 0
    ids = extract_channel_ids(payload)
    if not ids:
        print(
            f"WARNING: upload receipt {receipt_path} has no channelId; "
            "cannot verify uploaded channel",
            file=sys.stderr,
        )
        return 0
    if expected not in ids:
        print(
            f"ERROR: uploaded video channel mismatch for channel {channel['id']!r}: "
            f"expected {expected}, receipt has {', '.join(sorted(ids))}",
            file=sys.stderr,
        )
        return 1
    print(f"Channel verified: {channel['id']} ({channel['name']}, {expected})")
    return 0


def build_plan(
    video_arg: str,
    meta_arg: str | None = None,
    secrets_arg: str | None = None,
    cache_arg: str | None = None,
    meta_out_arg: str | None = None,
    extra_args: list[str] | None = None,
    channel_arg: str | None = None,
    repo_root: Path | None = None,
    registry_path: Path | str | None = None,
) -> dict:
    if not video_arg:
        raise UsageError("upload requires a <video> path")
    video_path = caller_path(video_arg)
    if not video_path.is_file():
        raise UserError(f"video file not found: {video_path}")
    meta_path = discover_meta(video_path, meta_arg)
    raw_meta = load_metadata(meta_path)
    meta_dir = meta_path.parent

    meta = {k: v for k, v in raw_meta.items() if k in UPSTREAM_META_KEYS}
    if "privacyStatus" not in meta:
        meta["privacyStatus"] = "private"
    channel, creds, _registry = resolve_channel_info(
        channel_arg,
        video_path,
        meta_path,
        registry_path=registry_path,
        repo_root=repo_root,
    )
    apply_channel_policy(meta, channel)
    _validate_meta(meta)

    extra = list(extra_args or [])
    _validate_extra_args(extra)

    thumbnail = None
    caption = None
    for key in ("thumbnail", "caption"):
        ref = _validate_wrapper_string(raw_meta, key)
        if not ref:
            continue
        resolved = resolve_meta_ref(ref, meta_dir)
        if not is_url(resolved) and not Path(resolved).is_file():
            raise UserError(f"metadata.{key} file not found: {resolved}")
        if key == "thumbnail":
            thumbnail = resolved
        else:
            caption = resolved

    meta_secrets = _validate_wrapper_string(raw_meta, "secrets")
    meta_cache = _validate_wrapper_string(raw_meta, "cache")
    meta_out = _validate_wrapper_string(raw_meta, "metaJSONout")

    channel_secrets = Path(creds["secrets"]) if creds else None
    channel_cache = Path(creds["cache"]) if creds else None

    if secrets_arg:
        secrets_path = caller_path(secrets_arg)
    elif meta_secrets:
        if is_url(meta_secrets):
            raise UserError("metadata.secrets must be a local file path")
        secrets_path = Path(resolve_meta_ref(meta_secrets, meta_dir))
    elif os.environ.get("YOUTUBE_CLIENT_SECRETS"):
        secrets_path = caller_path(os.environ["YOUTUBE_CLIENT_SECRETS"])
    elif channel_secrets is not None:
        secrets_path = channel_secrets
    else:
        secrets_path = DEFAULT_SECRETS

    if cache_arg:
        cache_path = caller_path(cache_arg)
    elif meta_cache:
        if is_url(meta_cache):
            raise UserError("metadata.cache must be a local file path")
        cache_path = Path(resolve_meta_ref(meta_cache, meta_dir))
    elif os.environ.get("YOUTUBE_TOKEN_CACHE"):
        cache_path = caller_path(os.environ["YOUTUBE_TOKEN_CACHE"])
    elif channel_cache is not None:
        cache_path = channel_cache
    else:
        cache_path = DEFAULT_TOKEN

    if meta_out_arg:
        meta_out_path = caller_path(meta_out_arg)
    elif meta_out:
        if is_url(meta_out):
            raise UserError("metadata.metaJSONout must be a local file path")
        meta_out_path = Path(resolve_meta_ref(meta_out, meta_dir))
    else:
        meta_out_path = None

    return {
        "video": video_path,
        "metadataFile": meta_path,
        "channel": channel,
        "youtubeMetadata": meta,
        "thumbnail": thumbnail,
        "caption": caption,
        "secrets": secrets_path,
        "cache": cache_path,
        "metaJSONout": meta_out_path,
        "extraArgs": extra,
    }


def compose_command(binary: Path, plan: dict, meta_json_path: str) -> list[str]:
    cmd = [str(binary)]
    cmd += ["-filename", str(plan["video"])]
    cmd += ["-metaJSON", meta_json_path]
    cmd += ["-secrets", str(plan["secrets"])]
    cmd += ["-cache", str(plan["cache"])]
    if plan.get("thumbnail"):
        cmd += ["-thumbnail", str(plan["thumbnail"])]
    if plan.get("caption"):
        cmd += ["-caption", str(plan["caption"])]
    if plan.get("metaJSONout"):
        cmd += ["-metaJSONout", str(plan["metaJSONout"])]
    cmd += list(plan.get("extraArgs") or [])
    return cmd


def cmd_upload(args: list[str]) -> int:
    options = parse_upload_args(args)
    if options["help"]:
        print(USAGE, end="")
        return 0
    plan = build_plan(
        options["video"],
        meta_arg=options["meta"],
        secrets_arg=options["secrets"],
        cache_arg=options["cache"],
        meta_out_arg=options["meta_out"],
        extra_args=options["extra"],
        channel_arg=options["channel"],
    )
    binary = find_binary()
    binary_display = binary or (RUNTIME_DIR / "youtubeuploader.exe")
    preview = compose_command(binary_display, plan, "<generated-metaJSON>")
    if options["dry_run"]:
        payload = {
            "dryRun": True,
            "binaryInstalled": bool(binary),
            "binary": str(binary_display),
            "video": str(plan["video"]),
            "metadataFile": str(plan["metadataFile"]),
            "channel": plan["channel"],
            "youtubeMetadata": plan["youtubeMetadata"],
            "thumbnail": plan["thumbnail"],
            "caption": plan["caption"],
            "secrets": str(plan["secrets"]),
            "secretsExists": Path(plan["secrets"]).is_file(),
            "cache": str(plan["cache"]),
            "metaJSONout": str(plan["metaJSONout"]) if plan["metaJSONout"] else None,
            "extraArgs": plan["extraArgs"],
            "commandPreview": preview,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if not binary:
        print(
            "ERROR: youtubeuploader is not installed. Run: "
            "python shared/scripts/pkg.py install youtube",
            file=sys.stderr,
        )
        return 1
    if not Path(plan["secrets"]).is_file():
        if plan["channel"]:
            hint = (
                f"Channel {plan['channel']['id']!r} expects OAuth client secrets at "
                f"{plan['secrets']} (git-ignored), or pass --secrets."
            )
        else:
            hint = (
                "Create a Google Cloud OAuth client and save client_secrets.json "
                "in the channel credentials folder "
                "(channels_local/youtube/<channel-id>/, ignored) or pass --secrets."
            )
        print(
            f"ERROR: OAuth client secrets not found: {plan['secrets']}\n"
            f"{hint}\nSee connections/youtube/README.md.",
            file=sys.stderr,
        )
        return 1
    cache_parent = Path(plan["cache"]).parent
    if not cache_parent.is_dir():
        print(f"ERROR: token cache folder does not exist: {cache_parent}", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory(prefix="editor47-youtube-") as td:
        meta_file = Path(td) / "upload-meta.json"
        meta_file.write_text(
            json.dumps(plan["youtubeMetadata"], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        receipt_path = plan["metaJSONout"]
        upload_plan = plan
        if plan["channel"]:
            if receipt_path is None:
                receipt_path = Path(td) / "upload-receipt.json"
                upload_plan = dict(plan, metaJSONout=receipt_path)
        cmd = compose_command(binary, upload_plan, str(meta_file))
        rc = subprocess.call(cmd, cwd=str(CALLER_CWD))
        if rc != 0:
            return rc
        if plan["channel"] and receipt_path is not None:
            return verify_upload_channel(receipt_path, plan["channel"])
        return 0


def _has_flag(args: list[str], name: str) -> bool:
    return any(re.match(rf"^--?{re.escape(name)}(?:=|$)", arg) for arg in args)


def _extract_channel_flag(args: list[str]) -> tuple[str | None, list[str]]:
    channel: str | None = None
    rest: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--channel":
            if i + 1 >= len(args):
                raise UsageError("--channel requires a value")
            channel = args[i + 1]
            i += 2
            continue
        if arg.startswith("--channel="):
            channel = arg.split("=", 1)[1]
            i += 1
            continue
        rest.append(arg)
        i += 1
    return channel, rest


def _extract_proxy_flag_value(args: list[str], name: str) -> str | None:
    for i, arg in enumerate(args):
        if arg in {f"-{name}", f"--{name}"}:
            if i + 1 < len(args):
                return args[i + 1]
        for prefix in (f"-{name}=", f"--{name}="):
            if arg.startswith(prefix):
                return arg.split("=", 1)[1]
    return None


def inject_proxy_defaults(
    args: list[str],
    secrets_path: Path | None = None,
    cache_path: Path | None = None,
) -> list[str]:
    """Keep raw pass-through secrets/token inside the resolved (ignored) folders."""
    out = list(args)
    cache_default = cache_path if cache_path is not None else DEFAULT_TOKEN
    secrets_default = secrets_path if secrets_path is not None else DEFAULT_SECRETS
    if not _has_flag(out, "cache"):
        out = ["-cache", str(cache_default), *out]
    if not _has_flag(out, "secrets"):
        out = ["-secrets", str(secrets_default), *out]
    return out


def _is_info_only(args: list[str]) -> bool:
    return any(arg in INFO_FLAGS for arg in args)


def _enforce_proxy_policy(args: list[str], channel: dict | None) -> None:
    if not channel or channel["privacyPolicy"] != "private_only":
        return
    meta_ref = _extract_proxy_flag_value(args, "metaJSON")
    if not meta_ref:
        raise UserError(
            f"channel {channel['id']!r} uses privacyPolicy 'private_only'; "
            "raw pass-through uploads require -metaJSON with privacyStatus 'private' "
            "(or use the upload subcommand)"
        )
    meta_path = caller_path(meta_ref)
    if not meta_path.is_file():
        raise UserError(f"metadata file not found: {meta_path}")
    apply_channel_policy(load_metadata(meta_path), channel)


def cmd_proxy(args: list[str]) -> int:
    channel_arg, upstream_args = _extract_channel_flag(args)
    binary = find_binary()
    if not binary:
        print(
            "ERROR: youtubeuploader is not installed. Run: "
            "python shared/scripts/pkg.py install youtube",
            file=sys.stderr,
        )
        return 1
    if _is_info_only(upstream_args):
        return subprocess.call([str(binary), *upstream_args], cwd=str(CALLER_CWD))

    registry = _load_registry_file()
    filename = _extract_proxy_flag_value(upstream_args, "filename")
    target_path = (
        CALLER_CWD
        if not filename or is_url(filename)
        else caller_path(filename)
    )
    channel = None
    creds = None
    if registry is not None or channel_arg:
        channel, creds, _registry = resolve_channel_info(channel_arg, target_path)
    _enforce_proxy_policy(upstream_args, channel)
    secrets_path = Path(creds["secrets"]) if creds else DEFAULT_SECRETS
    cache_path = Path(creds["cache"]) if creds else DEFAULT_TOKEN
    final_args = inject_proxy_defaults(upstream_args, secrets_path, cache_path)
    rc = subprocess.call([str(binary), *final_args], cwd=str(CALLER_CWD))
    if rc != 0:
        return rc
    if channel:
        receipt = _extract_proxy_flag_value(final_args, "metaJSONout")
        if receipt:
            return verify_upload_channel(caller_path(receipt), channel)
    return 0


def selftest() -> int:
    checks = 0

    def ok(cond: bool, msg: str) -> None:
        nonlocal checks
        if not cond:
            raise AssertionError(msg)
        checks += 1
        print(f"  ok {checks}: {msg}")

    def expect_error(fn, needle: str, msg: str) -> None:
        nonlocal checks
        try:
            fn()
        except (UserError, UsageError) as exc:
            if needle.casefold() not in str(exc).casefold():
                raise AssertionError(f"{msg}: unexpected message: {exc}") from exc
            checks += 1
            print(f"  ok {checks}: {msg}")
            return
        raise AssertionError(f"{msg}: expected an error")

    missing_registry = (
        Path(tempfile.gettempdir()) / f"editor47-selftest-no-registry-{os.getpid()}.json"
    )
    previous_registry_env = os.environ.get("EDITOR47_CHANNELS_REGISTRY")
    os.environ["EDITOR47_CHANNELS_REGISTRY"] = str(missing_registry)

    with tempfile.TemporaryDirectory(prefix="editor47-yt-selftest-") as td:
        root = Path(td)
        secrets = root / "secrets.json"
        secrets.write_text("{}", encoding="utf-8")
        (root / "cover.jpg").write_bytes(b"jpg")
        (root / "subs.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nسلام\n", encoding="utf-8")
        video = root / "episode.mp4"
        video.write_bytes(b"mp4")

        meta = {
            "title": "قسمت ششم — آزمون",
            "description": "توضیح فارسی\nخط دوم",
            "tags": ["پادکست", "آزمون"],
            "privacyStatus": "private",
            "publishAt": "2027-01-01T12:00:00+03:30",
            "thumbnail": "cover.jpg",
            "caption": "subs.srt",
            "secrets": "secrets.json",
            "language": "fa",
        }
        meta_path = root / "episode.upload.json"
        meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

        plan = build_plan(str(video), None)
        ok(
            plan["metadataFile"] == meta_path
            and plan["thumbnail"] == str(root / "cover.jpg")
            and plan["caption"] == str(root / "subs.srt")
            and plan["secrets"] == secrets.resolve()
            and plan["youtubeMetadata"]["privacyStatus"] == "private",
            "auto-discovers <stem>.upload.json and resolves relative paths",
        )

        minimal = root / "second.mp4"
        minimal.write_bytes(b"mp4")
        (root / "upload.json").write_text(
            json.dumps({"title": "بدون privacyStatus"}, ensure_ascii=False),
            encoding="utf-8",
        )
        plan2 = build_plan(str(minimal), None)
        ok(
            plan2["metadataFile"] == root / "upload.json"
            and plan2["youtubeMetadata"]["privacyStatus"] == "private",
            "falls back to upload.json and defaults privacy to private",
        )

        cmd = compose_command(Path("youtubeuploader.exe"), plan, "<meta>")
        ok(
            cmd[0].endswith("youtubeuploader.exe")
            and "-metaJSON" in cmd
            and "-thumbnail" in cmd
            and "-caption" in cmd
            and "-secrets" in cmd
            and "-cache" in cmd,
            "compose_command includes metadata, files, secrets and cache flags",
        )

        (root / "upload.json").write_text(
            json.dumps({"title": "x", "privacy": "public"}), encoding="utf-8"
        )
        expect_error(
            lambda: build_plan(str(minimal), None),
            "unknown metadata key",
            "rejects unknown metadata keys",
        )

        (root / "upload.json").write_text(
            json.dumps(
                {
                    "title": "x",
                    "privacyStatus": "public",
                    "publishAt": "2027-01-01T12:00:00+03:30",
                }
            ),
            encoding="utf-8",
        )
        expect_error(
            lambda: build_plan(str(minimal), None),
            "requires metadata.privacyStatus",
            "requires private privacyStatus when publishAt is set",
        )

        (root / "upload.json").write_text(
            json.dumps({"title": "x", "secrets": "https://example.com/s.json"}),
            encoding="utf-8",
        )
        expect_error(
            lambda: build_plan(str(minimal), None),
            "must be a local file path",
            "rejects URL values for secrets/cache/metaJSONout",
        )

        (root / "upload.json").write_text(
            json.dumps({"title": "x"}), encoding="utf-8"
        )
        expect_error(
            lambda: build_plan(
                str(minimal),
                None,
                extra_args=["-secrets", "other.json"],
            ),
            "managed by the upload wrapper",
            "rejects reserved flags in extra arguments",
        )

        ok(
            inject_proxy_defaults(["-filename", "x.mp4"])
            == [
                "-secrets",
                str(DEFAULT_SECRETS),
                "-cache",
                str(DEFAULT_TOKEN),
                "-filename",
                "x.mp4",
            ]
            and inject_proxy_defaults(["-secrets", "s.json", "-cache=t", "-quiet"])
            == ["-secrets", "s.json", "-cache=t", "-quiet"],
            "proxy injects runtime_local defaults without overriding explicit flags",
        )
        ok(
            _is_info_only(["-version"]) and not _is_info_only(["-filename", "x.mp4"]),
            "version/help proxy calls skip secrets/cache injection",
        )
        ok(
            inject_proxy_defaults(
                ["-filename", "x.mp4"], Path("s.json"), Path("t.token")
            )
            == [
                "-secrets",
                "s.json",
                "-cache",
                "t.token",
                "-filename",
                "x.mp4",
            ],
            "proxy injects resolved channel credentials when given",
        )

        # Channel-aware resolution, per-channel credentials and privacy policies.
        import contextlib
        import io

        repo = (root / "repo").resolve()
        project_dir = repo / "sepanj" / "video"
        project_dir.mkdir(parents=True)
        project_video = project_dir / "episode.mp4"
        project_video.write_bytes(b"mp4")
        project_meta = project_dir / "episode.upload.json"
        project_meta.write_text(
            json.dumps({"title": "قسمت", "privacyStatus": "private"}, ensure_ascii=False),
            encoding="utf-8",
        )
        registry_file = root / "registry.json"
        channel_id_bistoori = "UCKIk_UQPNQRREkhPaLzfRCQ"
        channel_id_atiye = "UC1111111111111111111111"
        registry_file.write_text(
            json.dumps(
                {
                    "version": 1,
                    "channels": {
                        "bistoori": {
                            "name": "bistoori podcast",
                            "platform": "youtube",
                            "youtubeChannelId": channel_id_bistoori,
                            "language": "fa",
                            "privacyPolicy": "private_only",
                        },
                        "atiye": {
                            "name": "Atiye Online",
                            "platform": "youtube",
                            "youtubeChannelId": channel_id_atiye,
                            "language": "fa",
                            "privacyPolicy": "private_default",
                        },
                    },
                    "projects": {"sepanj": "bistoori", "atiye": "atiye"},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        ch_plan = build_plan(
            str(project_video), None, repo_root=repo, registry_path=registry_file
        )
        ok(
            ch_plan["channel"]["id"] == "bistoori"
            and ch_plan["secrets"]
            == repo / "channels_local" / "youtube" / "bistoori" / "client_secrets.json"
            and ch_plan["cache"]
            == repo / "channels_local" / "youtube" / "bistoori" / "request.token",
            "infers channel from project path and uses per-channel credentials folder",
        )
        explicit_plan = build_plan(
            str(project_video),
            None,
            channel_arg="atiye",
            repo_root=repo,
            registry_path=registry_file,
        )
        ok(
            explicit_plan["channel"]["id"] == "atiye"
            and explicit_plan["secrets"]
            == repo / "channels_local" / "youtube" / "atiye" / "client_secrets.json"
            and explicit_plan["cache"]
            == repo / "channels_local" / "youtube" / "atiye" / "request.token",
            "--channel overrides inferred channel and credentials folder",
        )

        unknown_dir = repo / "unknown"
        unknown_dir.mkdir()
        unknown_video = unknown_dir / "clip.mp4"
        unknown_video.write_bytes(b"mp4")
        (unknown_dir / "clip.upload.json").write_text(
            json.dumps({"title": "x", "privacyStatus": "private"}), encoding="utf-8"
        )
        expect_error(
            lambda: build_plan(
                str(unknown_video), None, repo_root=repo, registry_path=registry_file
            ),
            "cannot determine channel",
            "errors instead of guessing when multiple channels exist and project is unbound",
        )

        project_meta.write_text(
            json.dumps({"title": "x", "privacyStatus": "public"}),
            encoding="utf-8",
        )
        expect_error(
            lambda: build_plan(
                str(project_video), None, repo_root=repo, registry_path=registry_file
            ),
            "private_only",
            "private_only channel rejects non-private privacyStatus",
        )
        public_plan = build_plan(
            str(project_video),
            None,
            channel_arg="atiye",
            repo_root=repo,
            registry_path=registry_file,
        )
        ok(
            public_plan["youtubeMetadata"]["privacyStatus"] == "public",
            "private_default channel still allows explicit privacyStatus",
        )

        project_meta.write_text(
            json.dumps(
                {
                    "title": "x",
                    "privacyStatus": "private",
                    "publishAt": "2027-01-01T12:00:00+03:30",
                }
            ),
            encoding="utf-8",
        )
        expect_error(
            lambda: build_plan(
                str(project_video), None, repo_root=repo, registry_path=registry_file
            ),
            "publishAt is not allowed",
            "private_only channel rejects publishAt scheduling",
        )

        bistoori_channel = {
            "id": "bistoori",
            "name": "bistoori podcast",
            "platform": "youtube",
            "youtubeChannelId": channel_id_bistoori,
            "privacyPolicy": "private_only",
        }
        raw_bad = root / "raw-public.json"
        raw_bad.write_text(
            json.dumps({"title": "x", "privacyStatus": "public"}), encoding="utf-8"
        )
        expect_error(
            lambda: _enforce_proxy_policy(
                ["-filename", "x.mp4", "-metaJSON", str(raw_bad)], bistoori_channel
            ),
            "private_only",
            "raw pass-through enforces private_only metadata policy",
        )
        expect_error(
            lambda: _enforce_proxy_policy(["-filename", "x.mp4"], bistoori_channel),
            "require -metaJSON",
            "raw pass-through private_only requires metadata JSON",
        )
        raw_good = root / "raw-private.json"
        raw_good.write_text(
            json.dumps({"title": "x", "privacyStatus": "private"}), encoding="utf-8"
        )
        _enforce_proxy_policy(["-metaJSON", str(raw_good)], bistoori_channel)
        ok(True, "raw pass-through accepts private metadata on private_only channel")

        receipt = root / "receipt.json"
        receipt.write_text(
            json.dumps({"snippet": {"channelId": channel_id_bistoori}}),
            encoding="utf-8",
        )
        with contextlib.redirect_stdout(io.StringIO()):
            accepted = verify_upload_channel(receipt, bistoori_channel)
        wrong_receipt = root / "receipt-wrong.json"
        wrong_receipt.write_text(
            json.dumps({"snippet": {"channelId": channel_id_atiye}}),
            encoding="utf-8",
        )
        with contextlib.redirect_stderr(io.StringIO()):
            rejected = verify_upload_channel(wrong_receipt, bistoori_channel)
        ok(
            accepted == 0 and rejected == 1,
            "verifies returned channelId against registry channel",
        )

        ok(
            _extract_channel_flag(["--channel", "bistoori", "-version"])
            == ("bistoori", ["-version"]),
            "raw pass-through extracts wrapper --channel without forwarding it",
        )
        expect_error(
            lambda: _extract_channel_flag(["--channel"]),
            "requires a value",
            "--channel without value is a usage error",
        )

    if previous_registry_env is None:
        os.environ.pop("EDITOR47_CHANNELS_REGISTRY", None)
    else:
        os.environ["EDITOR47_CHANNELS_REGISTRY"] = previous_registry_env

    print(f"YOUTUBE-UPLOAD SELFTEST: OK ({checks} checks)")
    return 0


def main(argv: list[str] | None = None) -> int:
    _reconfigure_streams()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(USAGE, end="", file=sys.stderr)
        return 1
    if args[0] == "--selftest":
        return selftest()
    if args[0] in {"help", "upload"} and len(args) > 1 and args[1] in {"-h", "--help"}:
        print(USAGE, end="")
        return 0
    if args[0] == "help":
        print(USAGE, end="")
        return 0
    try:
        if args[0] == "upload":
            return cmd_upload(args[1:])
        return cmd_proxy(args)
    except UsageError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except UserError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

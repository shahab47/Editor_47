"""Editor_47 channel registry and per-channel credential paths.

Each project (or project sub-path) can be bound to a channel; multiple
projects may share one channel. Public channel metadata and project bindings
live in the git-tracked `shared/channels/registry.json`. Secrets never live
there: OAuth client secrets and tokens are stored per channel under the
git-ignored `channels_local/<platform>/<channel-id>/` tree.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REGISTRY = REPO_ROOT / "shared" / "channels" / "registry.json"
CHANNEL_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
YOUTUBE_CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
PRIVACY_POLICIES = {"private_only", "private_default"}
CHANNEL_KEYS = {
    "name",
    "platform",
    "youtubeChannelId",
    "language",
    "privacyPolicy",
}
TOP_KEYS = {"version", "channels", "projects"}


class ChannelError(Exception):
    """Invalid channel registry or unknown channel/binding."""


def _reconfigure_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass


def registry_path() -> Path:
    override = os.environ.get("EDITOR47_CHANNELS_REGISTRY")
    return Path(override).resolve() if override else DEFAULT_REGISTRY


def _normalize_prefix(value: str) -> str:
    normalized = value.replace("\\", "/").strip("/")
    if not normalized:
        raise ChannelError("project binding path must not be empty")
    if any(part in {"", ".", ".."} for part in normalized.split("/")):
        raise ChannelError(f"invalid project binding path: {value!r}")
    return normalized


def _validate_channel(channel_id: str, entry: object) -> dict:
    if not isinstance(channel_id, str) or not CHANNEL_SLUG_RE.fullmatch(channel_id):
        raise ChannelError(
            f"invalid channel id {channel_id!r}; use lowercase letters, digits, - or _"
        )
    if not isinstance(entry, dict):
        raise ChannelError(f"channel {channel_id!r} must be an object")
    unknown = sorted(set(entry) - CHANNEL_KEYS)
    if unknown:
        raise ChannelError(
            f"channel {channel_id!r} has unknown key(s): " + ", ".join(unknown)
        )
    name = entry.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ChannelError(f"channel {channel_id!r} requires a non-empty name")
    platform = entry.get("platform")
    if not isinstance(platform, str) or not CHANNEL_SLUG_RE.fullmatch(platform):
        raise ChannelError(f"channel {channel_id!r} requires a valid platform slug")
    if platform != "youtube":
        raise ChannelError(
            f"channel {channel_id!r} platform {platform!r} is not supported yet"
        )
    youtube_id = entry.get("youtubeChannelId")
    if not isinstance(youtube_id, str) or not YOUTUBE_CHANNEL_ID_RE.fullmatch(youtube_id):
        raise ChannelError(
            f"channel {channel_id!r} requires a valid youtubeChannelId (UC...)"
        )
    if "language" in entry:
        language = entry["language"]
        if not isinstance(language, str) or not language.strip():
            raise ChannelError(f"channel {channel_id!r} language must be a non-empty string")
    policy = entry.get("privacyPolicy")
    if policy not in PRIVACY_POLICIES:
        raise ChannelError(
            f"channel {channel_id!r} privacyPolicy must be one of: "
            + ", ".join(sorted(PRIVACY_POLICIES))
        )
    result = {
        "name": name.strip(),
        "platform": platform,
        "youtubeChannelId": youtube_id,
        "privacyPolicy": policy,
    }
    if "language" in entry:
        result["language"] = entry["language"].strip()
    return result


def load_registry(path: Path | str | None = None, *, allow_missing: bool = False) -> dict:
    registry_file = Path(path) if path else registry_path()
    if not registry_file.is_file():
        if allow_missing:
            return None  # type: ignore[return-value]
        raise ChannelError(f"channel registry not found: {registry_file}")
    try:
        data = json.loads(registry_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ChannelError(f"cannot read channel registry {registry_file}: {exc}") from exc
    if not isinstance(data, dict):
        raise ChannelError("channel registry JSON must be an object")
    unknown = sorted(set(data) - TOP_KEYS)
    if unknown:
        raise ChannelError("registry has unknown key(s): " + ", ".join(unknown))
    if data.get("version") != 1:
        raise ChannelError("registry.version must be 1")
    raw_channels = data.get("channels")
    if not isinstance(raw_channels, dict):
        raise ChannelError("registry.channels must be an object")
    channels = {
        channel_id: _validate_channel(channel_id, entry)
        for channel_id, entry in raw_channels.items()
    }
    raw_projects = data.get("projects", {})
    if not isinstance(raw_projects, dict):
        raise ChannelError("registry.projects must be an object")
    projects: dict[str, str] = {}
    seen_folded: set[str] = set()
    for raw_prefix, channel_id in raw_projects.items():
        if not isinstance(raw_prefix, str):
            raise ChannelError("registry.projects keys must be strings")
        prefix = _normalize_prefix(raw_prefix)
        folded = prefix.casefold()
        if folded in seen_folded:
            raise ChannelError(f"duplicate project binding (case-insensitive): {raw_prefix!r}")
        seen_folded.add(folded)
        if not isinstance(channel_id, str) or channel_id not in channels:
            raise ChannelError(
                f"project {raw_prefix!r} binds unknown channel {channel_id!r}"
            )
        projects[prefix] = channel_id
    return {"version": 1, "channels": channels, "projects": projects}


def get_channel(channel_id: str, registry: dict | None = None) -> dict:
    reg = registry if registry is not None else load_registry()
    if not isinstance(channel_id, str) or not CHANNEL_SLUG_RE.fullmatch(channel_id):
        raise ChannelError(f"invalid channel id: {channel_id!r}")
    if channel_id not in reg["channels"]:
        available = ", ".join(sorted(reg["channels"])) or "(none)"
        raise ChannelError(
            f"unknown channel {channel_id!r}; available channels: {available}"
        )
    return {"id": channel_id, **reg["channels"][channel_id]}


def infer_channel(
    target_path: str | Path,
    registry: dict | None = None,
    *,
    repo_root: Path | str | None = None,
) -> str | None:
    """Return the bound channel for a file path inside the repo (longest prefix)."""
    reg = registry if registry is not None else load_registry()
    root = Path(repo_root) if repo_root else REPO_ROOT
    try:
        relative = Path(target_path).resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return None
    rel_parts = [part.casefold() for part in relative.parts]
    if not rel_parts:
        return None
    rel_text = "/".join(rel_parts)
    best: tuple[int, str] | None = None
    for prefix, channel_id in reg["projects"].items():
        prefix_parts = [part.casefold() for part in prefix.split("/")]
        prefix_text = "/".join(prefix_parts)
        if rel_text == prefix_text or rel_text.startswith(prefix_text + "/"):
            score = len(prefix_parts)
            if best is None or score > best[0]:
                best = (score, channel_id)
    return best[1] if best else None


def channel_credentials(
    channel_id: str,
    registry: dict | None = None,
    *,
    repo_root: Path | str | None = None,
) -> dict:
    channel = get_channel(channel_id, registry=registry)
    root = Path(repo_root) if repo_root else REPO_ROOT
    base = root / "channels_local" / channel["platform"] / channel_id
    return {
        "channel": channel,
        "dir": base,
        "secrets": base / "client_secrets.json",
        "cache": base / "request.token",
    }


def _resolve_project_arg(value: str) -> Path:
    candidate = Path(value)
    if candidate.is_absolute() or candidate.exists():
        return candidate.resolve()
    return (REPO_ROOT / value).resolve()


def cmd_list(rest: list[str]) -> int:
    as_json = "--json" in rest
    rest = [arg for arg in rest if arg != "--json"]
    if rest:
        print(f"ERROR: unexpected argument: {rest[0]}", file=sys.stderr)
        return 2
    registry = load_registry()
    if as_json:
        print(json.dumps(registry, ensure_ascii=False, indent=2))
        return 0
    projects_by_channel: dict[str, list[str]] = {}
    for prefix, channel_id in registry["projects"].items():
        projects_by_channel.setdefault(channel_id, []).append(prefix)
    for channel_id, channel in registry["channels"].items():
        projects = ", ".join(sorted(projects_by_channel.get(channel_id, []))) or "(none)"
        print(
            f"{channel_id} | {channel['name']} | {channel['youtubeChannelId']} | "
            f"{channel['privacyPolicy']} | projects: {projects}"
        )
    return 0


def cmd_resolve(rest: list[str]) -> int:
    as_json = "--json" in rest
    rest = [arg for arg in rest if arg != "--json"]
    if len(rest) == 2 and rest[0] == "--project":
        target = rest[1]
    elif len(rest) == 1 and not rest[0].startswith("-"):
        target = rest[0]
    else:
        print("ERROR: usage: channels.py resolve --project <path|project> [--json]", file=sys.stderr)
        return 2
    registry = load_registry()
    path = _resolve_project_arg(target)
    channel_id = infer_channel(path, registry=registry)
    if not channel_id:
        print(
            f"ERROR: no channel binding for {target!r}; add it in shared/channels/registry.json",
            file=sys.stderr,
        )
        return 1
    creds = channel_credentials(channel_id, registry=registry)
    if as_json:
        payload = {
            "channel": channel_id,
            "name": creds["channel"]["name"],
            "platform": creds["channel"]["platform"],
            "youtubeChannelId": creds["channel"]["youtubeChannelId"],
            "privacyPolicy": creds["channel"]["privacyPolicy"],
            "secrets": str(creds["secrets"]),
            "cache": str(creds["cache"]),
            "secretsExists": creds["secrets"].is_file(),
            "cacheExists": creds["cache"].is_file(),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(channel_id)
    return 0


def cmd_check(rest: list[str]) -> int:
    as_json = "--json" in rest
    rest = [arg for arg in rest if arg != "--json"]
    if rest:
        print(f"ERROR: unexpected argument: {rest[0]}", file=sys.stderr)
        return 2
    registry = load_registry()
    rows = []
    for channel_id in sorted(registry["channels"]):
        creds = channel_credentials(channel_id, registry=registry)
        rows.append(
            {
                "channel": channel_id,
                "youtubeChannelId": creds["channel"]["youtubeChannelId"],
                "privacyPolicy": creds["channel"]["privacyPolicy"],
                "secrets": str(creds["secrets"]),
                "secretsExists": creds["secrets"].is_file(),
                "cache": str(creds["cache"]),
                "cacheExists": creds["cache"].is_file(),
            }
        )
    payload = {
        "ok": True,
        "channels": len(registry["channels"]),
        "projects": len(registry["projects"]),
        "rows": rows,
    }
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"CHANNELS REGISTRY: OK | channels={payload['channels']} | "
            f"projects={payload['projects']}"
        )
        for row in rows:
            print(
                f"  {row['channel']}: secrets={'present' if row['secretsExists'] else 'missing'} "
                f"token={'present' if row['cacheExists'] else 'missing'} | {row['secrets']}"
            )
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
        except ChannelError as exc:
            if needle.casefold() not in str(exc).casefold():
                raise AssertionError(f"{msg}: unexpected message: {exc}") from exc
            checks += 1
            print(f"  ok {checks}: {msg}")
            return
        raise AssertionError(f"{msg}: expected ChannelError")

    with tempfile.TemporaryDirectory(prefix="editor47-channels-") as td:
        root = Path(td)
        reg_dir = root / "shared" / "channels"
        reg_dir.mkdir(parents=True)
        reg_file = reg_dir / "registry.json"
        valid = {
            "version": 1,
            "channels": {
                "bistoori": {
                    "name": "bistoori podcast",
                    "platform": "youtube",
                    "youtubeChannelId": "UCKIk_UQPNQRREkhPaLzfRCQ",
                    "language": "fa",
                    "privacyPolicy": "private_only",
                },
                "atiye": {
                    "name": "Atiye Online",
                    "platform": "youtube",
                    "youtubeChannelId": "UC1111111111111111111111",
                    "language": "fa",
                    "privacyPolicy": "private_default",
                },
            },
            "projects": {
                "sepanj": "bistoori",
                "bistoori plus": "bistoori",
                "sepanj/video": "atiye",
                "atiye": "atiye",
            },
        }
        reg_file.write_text(json.dumps(valid, ensure_ascii=False), encoding="utf-8")
        registry = load_registry(reg_file)
        ok(
            len(registry["channels"]) == 2 and len(registry["projects"]) == 4,
            "loads and validates a multi-channel registry",
        )
        ok(
            get_channel("bistoori", registry)["youtubeChannelId"]
            == "UCKIk_UQPNQRREkhPaLzfRCQ"
            and get_channel("bistoori", registry)["privacyPolicy"] == "private_only",
            "get_channel returns channel metadata and policy",
        )
        expect_error(
            lambda: get_channel("missing", registry),
            "unknown channel",
            "rejects unknown channel ids",
        )
        ok(
            infer_channel(root / "sepanj" / "podcast" / "ep.mp3", registry, repo_root=root)
            == "bistoori"
            and infer_channel(root / "bistoori plus" / "Podcast" / "ep.mp3", registry, repo_root=root)
            == "bistoori",
            "maps several projects to one channel",
        )
        ok(
            infer_channel(root / "sepanj" / "video" / "Episode 6" / "ep.mp4", registry, repo_root=root)
            == "atiye",
            "longest project path prefix wins",
        )
        ok(
            infer_channel(root / "atiye" / "reels" / "clip.mp4", registry, repo_root=root)
            == "atiye"
            and infer_channel(root / "unknown" / "x.mp4", registry, repo_root=root) is None
            and infer_channel(root.parent / "outside.mp4", registry, repo_root=root) is None,
            "unbound or outside-repo paths resolve to None",
        )
        creds = channel_credentials("bistoori", registry, repo_root=root)
        ok(
            creds["secrets"] == root / "channels_local" / "youtube" / "bistoori" / "client_secrets.json"
            and creds["cache"] == root / "channels_local" / "youtube" / "bistoori" / "request.token"
            and creds["dir"].name == "bistoori",
            "stores per-channel credentials under channels_local/<platform>/<channel>",
        )
        missing_reg = reg_dir / "missing.json"
        ok(
            load_registry(missing_reg, allow_missing=True) is None,
            "allow_missing returns None for an absent registry",
        )
        for name, mutate, needle in (
            ("invalid privacyPolicy", lambda d: d["channels"]["bistoori"].update({"privacyPolicy": "public_ok"}), "privacyPolicy"),
            ("invalid youtubeChannelId", lambda d: d["channels"]["bistoori"].update({"youtubeChannelId": "bad"}), "youtubeChannelId"),
            ("unknown channel key", lambda d: d["channels"]["bistoori"].update({"privacy": "private"}), "unknown key"),
            ("binding unknown channel", lambda d: d["projects"].update({"sepanj": "nope"}), "unknown channel"),
        ):
            bad = json.loads(json.dumps(valid))
            mutate(bad)
            bad_file = reg_dir / "bad.json"
            bad_file.write_text(json.dumps(bad), encoding="utf-8")
            expect_error(
                lambda f=bad_file: load_registry(f),
                needle,
                f"rejects {name}",
            )

    print(f"CHANNELS SELFTEST: OK ({checks} checks)")
    return 0


USAGE = """channels — Editor_47 project/channel registry

Usage:
  python shared/scripts/channels.py list [--json]
  python shared/scripts/channels.py resolve --project <path|project> [--json]
  python shared/scripts/channels.py check [--json]
  python shared/scripts/channels.py --selftest

Registry (tracked, no secrets): shared/channels/registry.json
Per-channel secrets (git-ignored): channels_local/<platform>/<channel-id>/
"""


def main(argv: list[str] | None = None) -> int:
    _reconfigure_streams()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help", "help"}:
        print(USAGE, end="")
        return 0 if args else 2
    try:
        if args[0] == "--selftest":
            return selftest()
        if args[0] == "list":
            return cmd_list(args[1:])
        if args[0] == "resolve":
            return cmd_resolve(args[1:])
        if args[0] == "check":
            return cmd_check(args[1:])
        print(f"ERROR: unknown command {args[0]!r}", file=sys.stderr)
        return 2
    except ChannelError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

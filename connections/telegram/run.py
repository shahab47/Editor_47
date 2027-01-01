"""Entrypoint for the `telegram` connection (Telethon, user account only).

Commands:
  setup     save api_id/api_hash/phone into the git-ignored connections_local/
  login     interactive Telegram sign-in (code + optional 2FA) and save session
  status    show config/session presence; --online checks the logged-in account
  me        show the current account
  dialogs   list dialogs (users, groups, channels)
  send      send a message to a username/phone/channel/id
  --version print the installed Telethon version
  --selftest offline checks (no network, no Telethon import)

Secrets (config.json, api_hash, session files) are stored only under
`connections_local/telegram/<profile>/` (git-ignored by `**/*_local/`).
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
from pathlib import Path
import re
import sys
import tempfile

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parents[1]
RUNTIME_DIR = PACKAGE_DIR / "runtime_local"
CALLER_CWD = Path(os.environ.get("EDITOR47_PKG_CALLER_CWD") or Path.cwd()).resolve()
LOCAL_ROOT = REPO_ROOT / "connections_local" / "telegram"
DEFAULT_PROFILE = "default"
PROFILE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
API_HASH_RE = re.compile(r"^[0-9a-fA-F]{32}$")

USAGE = """telegram — Telegram user-account connection (Telethon)

Usage:
  pkg.py run telegram setup [--profile NAME] [--force]
  pkg.py run telegram login [--profile NAME] [--phone +98...]
  pkg.py run telegram status [--profile NAME] [--online] [--json]
  pkg.py run telegram me [--profile NAME] [--json]
  pkg.py run telegram dialogs [--profile NAME] [--limit N] [--json]
  pkg.py run telegram send <target> <message> [--profile NAME]
  pkg.py run telegram send <target> --file message.txt [--profile NAME]
  pkg.py run telegram --version
  pkg.py run telegram --selftest

Secrets/config/session live only in git-ignored:
  connections_local/telegram/<profile>/config.json
  connections_local/telegram/<profile>/<profile>.session
Get api_id/api_hash from https://my.telegram.org > API development tools.
"""


class ConfigError(Exception):
    """Missing or invalid local configuration (exit code 1)."""


class DependencyError(Exception):
    """Runtime dependency is not installed (exit code 1)."""


class UsageError(Exception):
    """Command-line usage error (exit code 2)."""


def _reconfigure_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass


# ---------------------------------------------------------------------------
# Paths, validation and config (pure stdlib; covered by --selftest)
# ---------------------------------------------------------------------------

def validate_profile(value) -> str:
    profile = str(value or "").strip()
    if not PROFILE_RE.fullmatch(profile):
        raise ConfigError(
            "invalid profile name; use 1-32 lowercase letters/digits/_- "
            f"(got {value!r})"
        )
    return profile


def resolve_profile(args) -> str:
    raw = getattr(args, "profile", None) or os.environ.get("TELEGRAM_PROFILE") or DEFAULT_PROFILE
    return validate_profile(raw)


def profile_dir(profile: str, local_root: Path | str | None = None) -> Path:
    root = Path(local_root) if local_root else LOCAL_ROOT
    return root / validate_profile(profile)


def config_path(profile: str, local_root: Path | str | None = None) -> Path:
    return profile_dir(profile, local_root) / "config.json"


def session_path(profile: str, local_root: Path | str | None = None) -> Path:
    return profile_dir(profile, local_root) / f"{profile}.session"


def validate_api_id(value) -> int:
    if isinstance(value, bool):
        raise ConfigError("api_id must be a positive integer")
    try:
        api_id = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ConfigError("api_id must be a positive integer") from exc
    if api_id <= 0 or api_id > 2_147_483_647:
        raise ConfigError("api_id must be a positive integer")
    return api_id


def validate_api_hash(value) -> str:
    text = str(value or "").strip()
    if not API_HASH_RE.fullmatch(text):
        raise ConfigError("api_hash must be exactly 32 hexadecimal characters")
    return text


def mask_phone(value) -> str | None:
    if not value:
        return None
    text = str(value)
    if len(text) <= 4:
        return "***"
    return text[:3] + "*" * max(3, len(text) - 5) + text[-2:]


def load_config(
    profile: str,
    *,
    local_root: Path | str | None = None,
    require: bool = True,
) -> dict | None:
    path = config_path(profile, local_root)
    file_data: dict = {}
    if path.is_file():
        try:
            file_data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ConfigError(f"cannot read Telegram config {path}: {exc}") from exc
        if not isinstance(file_data, dict):
            raise ConfigError(f"Telegram config must be a JSON object: {path}")
    api_id_raw = os.environ.get("TELEGRAM_API_ID") or file_data.get("api_id")
    api_hash_raw = os.environ.get("TELEGRAM_API_HASH") or file_data.get("api_hash")
    phone_raw = os.environ.get("TELEGRAM_PHONE") or file_data.get("phone")
    if not api_id_raw or not api_hash_raw:
        if not require:
            return None
        raise ConfigError(
            f"Telegram config not found or incomplete: {path}\n"
            f"Run: python shared/scripts/pkg.py run telegram setup --profile {profile}"
        )
    return {
        "profile": profile,
        "api_id": validate_api_id(api_id_raw),
        "api_hash": validate_api_hash(api_hash_raw),
        "phone": str(phone_raw).strip() if phone_raw else None,
        "configPath": str(path),
        "sessionPath": str(session_path(profile, local_root)),
    }


def write_config(
    profile: str,
    api_id,
    api_hash,
    phone=None,
    *,
    local_root: Path | str | None = None,
) -> Path:
    path = config_path(profile, local_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "api_id": validate_api_id(api_id),
        "api_hash": validate_api_hash(api_hash),
    }
    if phone and str(phone).strip():
        data["phone"] = str(phone).strip()
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def redact_config(config: dict | None) -> dict:
    """Return a display-safe view of a config (never exposes api_hash)."""
    if not config:
        return {
            "api_id": None,
            "api_hash": "missing",
            "phone": None,
        }
    return {
        "api_id": config.get("api_id"),
        "api_hash": "present" if config.get("api_hash") else "missing",
        "phone": mask_phone(config.get("phone")),
    }


def format_user(user) -> dict:
    return {
        "id": getattr(user, "id", None),
        "username": getattr(user, "username", None),
        "firstName": getattr(user, "first_name", None),
        "lastName": getattr(user, "last_name", None),
        "phone": mask_phone(getattr(user, "phone", None)),
    }


def resolve_message(message_arg: str | None, file_arg: str | None, caller_cwd: Path | None = None) -> str:
    if message_arg and file_arg:
        raise UsageError("pass either a message argument or --file, not both")
    if file_arg:
        path = Path(file_arg).expanduser()
        if not path.is_absolute():
            path = (caller_cwd or CALLER_CWD) / path
        path = path.resolve()
        if not path.is_file():
            raise ConfigError(f"message file not found: {path}")
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ConfigError(f"cannot read message file {path}: {exc}") from exc
    elif message_arg is not None:
        text = message_arg
    else:
        raise UsageError("a message argument or --file is required")
    if not text.strip():
        raise UsageError("message must not be empty")
    return text


def target_value(raw: str):
    text = str(raw or "").strip()
    if not text:
        raise UsageError("target is required")
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    return text


# ---------------------------------------------------------------------------
# Telethon runtime (lazy import; only needed by online commands)
# ---------------------------------------------------------------------------

def import_telethon():
    runtime_str = str(RUNTIME_DIR)
    if RUNTIME_DIR.is_dir() and runtime_str not in sys.path:
        sys.path.insert(0, runtime_str)
    try:
        import telethon  # type: ignore
    except ImportError as exc:
        raise DependencyError(
            "Telethon is not installed. Run: "
            "python shared/scripts/pkg.py install telegram"
        ) from exc
    return telethon


def create_client(telethon, config: dict, profile: str):
    return telethon.TelegramClient(
        config["sessionPath"],
        config["api_id"],
        config["api_hash"],
        connection_retries=3,
        timeout=30,
    )


def _require_session(config: dict, profile: str) -> None:
    path = Path(config["sessionPath"])
    if not path.is_file():
        raise ConfigError(
            f"Telegram session not found: {path}\n"
            f"Run: python shared/scripts/pkg.py run telegram login --profile {profile}"
        )


def _prompt(label: str, *, hidden: bool = False) -> str:
    try:
        return (getpass.getpass(label) if hidden else input(label)).strip()
    except (EOFError, KeyboardInterrupt) as exc:
        raise ConfigError("interactive input cancelled") from exc


def _format_telegram_error(telethon, exc: Exception) -> str:
    flood = getattr(getattr(telethon, "errors", None), "FloodWaitError", None)
    if flood and isinstance(exc, flood):
        seconds = getattr(exc, "seconds", None)
        return f"Telegram rate limit (FloodWait): retry after {seconds}s"
    rpc = getattr(getattr(telethon, "errors", None), "RPCError", None)
    if rpc and isinstance(exc, rpc):
        return f"Telegram RPC error: {exc.__class__.__name__}: {exc}"
    return f"Telegram error: {exc.__class__.__name__}: {exc}"


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_setup(args) -> int:
    profile = resolve_profile(args)
    path = config_path(profile)
    if path.exists() and not args.force:
        raise ConfigError(
            f"config already exists: {path}; use --force to overwrite "
            "(existing session is not removed)"
        )
    print("Telegram user-account setup (Telethon)")
    print("Get api_id and api_hash from https://my.telegram.org > API development tools.")
    print("Secrets are stored only in the git-ignored connections_local/ folder.")
    api_id = _prompt("api_id: ")
    api_hash = _prompt("api_hash (input hidden): ", hidden=True)
    phone = _prompt("phone with country code (optional, e.g. +98...): ")
    saved = write_config(profile, api_id, api_hash, phone or None)
    print(f"Saved config: {saved}")
    print(f"Next: python shared/scripts/pkg.py run telegram login --profile {profile}")
    return 0


def cmd_login(args) -> int:
    profile = resolve_profile(args)
    config = load_config(profile)
    telethon = import_telethon()
    phone = str(args.phone or config.get("phone") or "").strip()
    if not phone:
        phone = _prompt("phone with country code: ")
    if not phone:
        raise ConfigError("phone is required")
    Path(config["sessionPath"]).parent.mkdir(parents=True, exist_ok=True)

    def password_cb():
        return getpass.getpass("Two-factor password (if enabled): ")

    def code_cb():
        return input("Telegram login code: ").strip()

    async def _run() -> dict:
        client = create_client(telethon, config, profile)
        try:
            await client.start(
                phone=phone,
                password=password_cb,
                code_callback=code_cb,
            )
            me = await client.get_me()
            return format_user(me)
        finally:
            await client.disconnect()

    try:
        user = asyncio.run(_run())
    except ConfigError:
        raise
    except Exception as exc:  # noqa: BLE001 - normalize Telethon errors
        raise ConfigError(_format_telegram_error(telethon, exc)) from exc
    print(f"Logged in as: {user.get('firstName') or ''} (@{user.get('username') or '-'}) id={user.get('id')}")
    print(f"Session: {config['sessionPath']}")
    return 0


def cmd_status(args) -> int:
    profile = resolve_profile(args)
    config_file = config_path(profile)
    session_file = session_path(profile)
    offline = load_config(profile, require=False)
    payload = {
        "profile": profile,
        "configPath": str(config_file),
        "configExists": config_file.is_file(),
        **redact_config(offline),
        "sessionPath": str(session_file),
        "sessionExists": session_file.is_file(),
        "online": False,
    }
    if args.online:
        if not offline or not session_file.is_file():
            raise ConfigError(
                "cannot check online status: config or session is missing "
                "(run setup/login first)"
            )
        telethon = import_telethon()

        async def _run() -> dict | None:
            client = create_client(telethon, offline, profile)
            try:
                await client.connect()
                if not await client.is_user_authorized():
                    return None
                return format_user(await client.get_me())
            finally:
                await client.disconnect()

        try:
            payload["me"] = asyncio.run(_run())
        except Exception as exc:  # noqa: BLE001
            raise ConfigError(_format_telegram_error(telethon, exc)) from exc
        payload["online"] = True
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"profile : {payload['profile']}")
        print(f"config  : {'present' if payload['configExists'] else 'missing'} {payload['configPath']}")
        print(f"api_id  : {payload['api_id']}")
        print(f"api_hash: {payload['api_hash']}")
        print(f"phone   : {payload['phone']}")
        print(f"session : {'present' if payload['sessionExists'] else 'missing'} {payload['sessionPath']}")
        if payload.get("online"):
            me = payload.get("me")
            if me:
                print(f"account : {me.get('firstName') or ''} (@{me.get('username') or '-'}) id={me.get('id')}")
            else:
                print("account : not authorized (run login)")
        else:
            print("account : not checked (use --online)")
    return 0


def cmd_me(args) -> int:
    profile = resolve_profile(args)
    config = load_config(profile)
    _require_session(config, profile)
    telethon = import_telethon()

    async def _run() -> dict:
        client = create_client(telethon, config, profile)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                raise ConfigError("session is not authorized; run login")
            return format_user(await client.get_me())
        finally:
            await client.disconnect()

    try:
        user = asyncio.run(_run())
    except ConfigError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ConfigError(_format_telegram_error(telethon, exc)) from exc
    if args.json:
        print(json.dumps(user, ensure_ascii=False, indent=2))
    else:
        print(f"id       : {user.get('id')}")
        print(f"name     : {user.get('firstName') or ''} {user.get('lastName') or ''}".rstrip())
        print(f"username : @{user.get('username')}" if user.get("username") else "username : -")
        print(f"phone    : {user.get('phone') or '-'}")
    return 0


def cmd_dialogs(args) -> int:
    profile = resolve_profile(args)
    config = load_config(profile)
    _require_session(config, profile)
    telethon = import_telethon()
    limit = max(1, min(int(args.limit), 500))

    async def _run() -> list[dict]:
        items: list[dict] = []
        client = create_client(telethon, config, profile)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                raise ConfigError("session is not authorized; run login")
            async for dialog in client.iter_dialogs(limit=limit):
                entity = dialog.entity
                if getattr(entity, "is_user", False):
                    kind = "user"
                elif getattr(entity, "is_channel", False):
                    kind = "channel"
                elif getattr(entity, "is_group", False):
                    kind = "group"
                else:
                    kind = entity.__class__.__name__.lower()
                items.append(
                    {
                        "id": dialog.id,
                        "name": dialog.name,
                        "kind": kind,
                        "username": getattr(entity, "username", None),
                    }
                )
        finally:
            await client.disconnect()
        return items

    try:
        items = asyncio.run(_run())
    except ConfigError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ConfigError(_format_telegram_error(telethon, exc)) from exc
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
    else:
        for item in items:
            username = f"@{item['username']}" if item.get("username") else "-"
            print(f"{item['id']} | {item['kind']:7} | {username:24} | {item['name']}")
    return 0


def cmd_send(args) -> int:
    profile = resolve_profile(args)
    target = target_value(args.target)
    message = resolve_message(args.message, args.message_file)
    config = load_config(profile)
    _require_session(config, profile)
    telethon = import_telethon()

    async def _run() -> dict:
        client = create_client(telethon, config, profile)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                raise ConfigError("session is not authorized; run login")
            sent = await client.send_message(target, message)
            return {"messageId": getattr(sent, "id", None), "chatId": getattr(sent, "chat_id", None)}
        finally:
            await client.disconnect()

    try:
        result = asyncio.run(_run())
    except ConfigError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ConfigError(_format_telegram_error(telethon, exc)) from exc
    print(f"Sent message {result['messageId']} to chat {result['chatId']}")
    return 0


def cmd_version(_args=None) -> int:
    telethon = import_telethon()
    print(f"Telethon {getattr(telethon, '__version__', 'unknown')}")
    return 0


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def _add_profile(parser: argparse.ArgumentParser, *, suppress: bool = False) -> None:
    kwargs = {"help": "profile name (default: TELEGRAM_PROFILE or 'default')"}
    if suppress:
        kwargs["default"] = argparse.SUPPRESS
    parser.add_argument("--profile", **kwargs)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="telegram",
        description="Telegram user-account connection (Telethon).",
    )
    _add_profile(parser)
    sub = parser.add_subparsers(dest="command", required=True)

    p_setup = sub.add_parser("setup", help="save api_id/api_hash/phone (interactive)")
    _add_profile(p_setup, suppress=True)
    p_setup.add_argument("--force", action="store_true", help="overwrite existing config")
    p_setup.set_defaults(func=cmd_setup)

    p_login = sub.add_parser("login", help="sign in and create the session file")
    _add_profile(p_login, suppress=True)
    p_login.add_argument("--phone", default=None, help="phone with country code")
    p_login.set_defaults(func=cmd_login)

    p_status = sub.add_parser("status", help="show config/session status")
    _add_profile(p_status, suppress=True)
    p_status.add_argument("--online", action="store_true", help="connect and check account")
    p_status.add_argument("--json", action="store_true")
    p_status.set_defaults(func=cmd_status)

    p_me = sub.add_parser("me", help="show the current account")
    _add_profile(p_me, suppress=True)
    p_me.add_argument("--json", action="store_true")
    p_me.set_defaults(func=cmd_me)

    p_dialogs = sub.add_parser("dialogs", help="list dialogs")
    _add_profile(p_dialogs, suppress=True)
    p_dialogs.add_argument("--limit", type=int, default=20)
    p_dialogs.add_argument("--json", action="store_true")
    p_dialogs.set_defaults(func=cmd_dialogs)

    p_send = sub.add_parser("send", help="send a message")
    _add_profile(p_send, suppress=True)
    p_send.add_argument("target", help="@username, +phone, channel username or numeric id")
    p_send.add_argument("message", nargs="?", default=None)
    p_send.add_argument("--file", dest="message_file", default=None)
    p_send.set_defaults(func=cmd_send)

    return parser


# ---------------------------------------------------------------------------
# Offline self-test
# ---------------------------------------------------------------------------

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
        except (ConfigError, UsageError) as exc:
            if needle.casefold() not in str(exc).casefold():
                raise AssertionError(f"{msg}: unexpected message: {exc}") from exc
            checks += 1
            print(f"  ok {checks}: {msg}")
            return
        raise AssertionError(f"{msg}: expected an error")

    ok(validate_api_id("1234567") == 1234567, "validate_api_id accepts digits")
    for bad in ("abc", "0", "-5", True):
        expect_error(
            lambda b=bad: validate_api_id(b),
            "api_id",
            f"validate_api_id rejects {bad!r}",
        )
    good_hash = "0123456789abcdef" * 2
    ok(validate_api_hash(good_hash) == good_hash, "validate_api_hash accepts 32 hex chars")
    for bad in ("xyz", "0" * 31, "g" * 32):
        expect_error(
            lambda b=bad: validate_api_hash(b),
            "api_hash",
            f"validate_api_hash rejects {bad!r}",
        )
    ok(validate_profile("default") == "default" and validate_profile("work-1") == "work-1",
       "validate_profile accepts lowercase profiles")
    for bad in ("../x", "UPPER", "", "a b"):
        expect_error(
            lambda b=bad: validate_profile(b),
            "invalid profile",
            f"validate_profile rejects {bad!r}",
        )

    with tempfile.TemporaryDirectory(prefix="editor47-telegram-selftest-") as td:
        root = Path(td)
        ok(
            config_path("default", root) == root / "default" / "config.json"
            and session_path("default", root) == root / "default" / "default.session",
            "config/session paths stay under the profile folder",
        )
        ok(
            load_config("default", local_root=root, require=False) is None,
            "missing config returns None when not required",
        )
        expect_error(
            lambda: load_config("default", local_root=root),
            "setup",
            "missing config explains how to run setup",
        )
        saved = write_config("default", "1234567", good_hash, "+989123456789", local_root=root)
        ok(saved.is_file() and saved.parent == root / "default", "write_config creates config.json")
        loaded = load_config("default", local_root=root)
        ok(
            loaded["api_id"] == 1234567
            and loaded["api_hash"] == good_hash
            and loaded["phone"] == "+989123456789",
            "load_config reads api_id/api_hash/phone",
        )
        safe = redact_config(loaded)
        ok(
            safe["api_hash"] == "present" and good_hash not in json.dumps(safe),
            "redact_config never exposes api_hash",
        )
        ok(
            mask_phone("+989123456789") != "+989123456789"
            and mask_phone("+989123456789").endswith("89")
            and "***" in mask_phone("+989123456789"),
            "mask_phone hides most digits",
        )
        (root / "default" / "config.json").write_text(
            json.dumps({"api_id": "bad", "api_hash": good_hash}), encoding="utf-8"
        )
        expect_error(
            lambda: load_config("default", local_root=root),
            "api_id",
            "load_config rejects an invalid api_id",
        )

        msg_file = root / "message.txt"
        msg_file.write_text("سلام تلگرام\n", encoding="utf-8")
        ok(
            resolve_message(None, "message.txt", caller_cwd=root) == "سلام تلگرام\n"
            and resolve_message("hello", None) == "hello",
            "resolve_message reads a UTF-8 file or a direct argument",
        )
        expect_error(
            lambda: resolve_message("x", "message.txt", caller_cwd=root),
            "not both",
            "resolve_message rejects both argument and --file",
        )
        expect_error(
            lambda: resolve_message(None, "missing.txt", caller_cwd=root),
            "not found",
            "resolve_message reports a missing file",
        )

        parser = build_parser()
        parsed = parser.parse_args(["--profile", "work", "status", "--online"])
        ok(
            parsed.profile == "work" and parsed.command == "status" and parsed.online,
            "parser keeps global --profile for a subcommand",
        )
        parsed = parser.parse_args(["send", "@channel", "hello"])
        ok(
            parsed.command == "send" and parsed.target == "@channel" and parsed.message == "hello",
            "parser parses send target and message",
        )
        parsed = parser.parse_args(["dialogs", "--limit", "5", "--json"])
        ok(
            parsed.limit == 5 and parsed.json and parsed.command == "dialogs",
            "parser parses dialogs options",
        )
        parsed = parser.parse_args(["status", "--profile", "other"])
        ok(
            parsed.profile == "other",
            "parser allows per-subcommand --profile override",
        )
        ok(target_value("-1001234567890") == -1001234567890 and target_value("@chan") == "@chan",
           "target_value converts numeric ids and keeps usernames")

        class FakeUser:
            id = 42
            username = "demo"
            first_name = "Demo"
            last_name = ""
            phone = "+989123456789"

        shown = format_user(FakeUser())
        ok(
            shown["id"] == 42
            and shown["phone"] == mask_phone("+989123456789")
            and shown["phone"] != "+989123456789",
            "format_user masks the phone number",
        )

    print(f"TELEGRAM SELFTEST: OK ({checks} checks)")
    return 0


def main(argv: list[str] | None = None) -> int:
    _reconfigure_streams()
    args_list = list(sys.argv[1:] if argv is None else argv)
    if not args_list:
        print(USAGE, end="", file=sys.stderr)
        return 1
    if args_list[0] in {"-h", "--help", "help"}:
        print(USAGE, end="")
        return 0
    if args_list[0] in {"--version", "version"}:
        try:
            return cmd_version()
        except DependencyError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
    if args_list[0] == "--selftest":
        return selftest()
    parser = build_parser()
    parsed = parser.parse_args(args_list)
    try:
        return parsed.func(parsed)
    except UsageError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (ConfigError, DependencyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

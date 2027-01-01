"""
Upstream library update watcher for Editor_47 (`upstream_check.py` v1.0).

Why this file exists:
  The user introduces upstream GitHub repositories whose skills, effects, motions or
  engines we may import into Editor_47. For every registered repository we keep:
    - a human review in `docs/upstream-libraries/<id>.md` (URL, licence, limits,
      integration paths), and
    - a machine baseline in `docs/upstream-libraries/upstreams.json` (head commit,
      version, release, tracked collections of skills/effects/motions, watched files).

  One command answers: "what do WE have in the baseline, and what changed UPSTREAM?"
  and points the AI agent to the review + baseline-update step.

Usage:
  python shared/scripts/upstream_check.py                         # check all repos
  python shared/scripts/upstream_check.py --repo opus-motion-library
  python shared/scripts/upstream_check.py --json                  # machine output
  python shared/scripts/upstream_check.py --strict                # exit 2 on changes
  python shared/scripts/upstream_check.py --update-baseline       # accept reviewed state
  python shared/scripts/upstream_check.py --list
  python shared/scripts/upstream_check.py --selftest              # offline checks

Notes:
  - Pure standard library only (urllib). GitHub API unauthenticated limit is 60 req/h;
    set `GITHUB_TOKEN` or `GH_TOKEN` for higher limits (public repos need no scopes).
  - Unchanged repos cost 1 API request (head commit compare); changed/new repos fetch
    the recursive tree, version file and latest release.
  - No retries: network/auth errors are reported once and left for the agent/user.
  - UTF-8 everywhere. Atomic writes for the manifest.
"""

import argparse
import http.client
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import PurePosixPath

SCHEMA_VERSION = 1
MANIFEST_REL = os.path.join("docs", "upstream-libraries", "upstreams.json")
DEFAULT_TIMEOUT = 60

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------------------
# Paths & IO
# ---------------------------------------------------------------------------

def repo_root(start: str | None = None) -> str:
    """Walk up from `start` (or this file) until `shared/scripts` + `docs/upstream-libraries` exist."""
    cur = os.path.abspath(start or os.path.dirname(os.path.abspath(__file__)))
    while True:
        if os.path.isdir(os.path.join(cur, "shared", "scripts")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return os.path.abspath(start or os.path.dirname(os.path.abspath(__file__)))
        cur = parent


def default_manifest_path() -> str:
    return os.path.join(repo_root(), MANIFEST_REL)


def load_manifest(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("repos"), list):
        raise ValueError("manifest must contain a `repos` list")
    return data


def atomic_write_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Glob matching & collection extraction
# ---------------------------------------------------------------------------

def glob_to_regex(pattern: str) -> re.Pattern:
    """Convert a POSIX path glob (`*` = one segment, `**` = any depth) to a regex."""
    i, out = 0, ["^"]
    n = len(pattern)
    while i < n:
        c = pattern[i]
        if c == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                if i + 2 < n and pattern[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                else:
                    out.append(".*")
                    i += 2
            else:
                out.append("[^/]*")
                i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(c))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def glob_match(path: str, pattern: str) -> bool:
    return glob_to_regex(pattern).match(path) is not None


def extract_name(path: str, extract: str) -> str:
    p = PurePosixPath(path)
    if extract == "parent":
        return p.parent.name
    if extract == "stem":
        return p.stem
    if extract == "basename":
        return p.name
    if extract == "path":
        return path
    raise ValueError(f"unknown extract mode: {extract}")


def collect_collection(tree: list, spec: dict) -> list[str]:
    """Return the sorted unique names of blobs matching `spec['glob']`."""
    pattern = spec["glob"]
    extract = spec.get("extract", "stem")
    rx = glob_to_regex(pattern)
    names = set()
    for entry in tree:
        if entry.get("type") != "blob":
            continue
        path = entry.get("path", "")
        if rx.match(path):
            names.add(extract_name(path, extract))
    return sorted(names)


def tree_blob_map(tree: list) -> dict:
    return {e["path"]: e.get("sha", "") for e in tree if e.get("type") == "blob"}


def collect_state(tree: list, repo_cfg: dict) -> dict:
    blob_map = tree_blob_map(tree)
    collections = {}
    for spec in repo_cfg.get("collections", []):
        collections[spec["id"]] = collect_collection(tree, spec)
    files = {}
    for path in repo_cfg.get("watched_files", []):
        files[path] = blob_map.get(path)
    return {"collections": collections, "files": files}


# ---------------------------------------------------------------------------
# Diffing
# ---------------------------------------------------------------------------

def diff_sets(base: list, current: list) -> tuple[list, list]:
    b, c = set(base or []), set(current or [])
    return sorted(c - b), sorted(b - c)


def diff_state(baseline: dict, current: dict, repo_cfg: dict) -> dict:
    """Compare a baseline snapshot with a freshly fetched current state."""
    result = {
        "has_changes": False,
        "commit_changed": False,
        "commit_from": baseline.get("commit"),
        "commit_to": current.get("commit"),
        "commit_date": current.get("commit_date"),
        "commit_message": current.get("commit_message"),
        "version_from": baseline.get("version"),
        "version_to": current.get("version"),
        "version_changed": False,
        "release_from": (baseline.get("latest_release") or {}).get("tag_name"),
        "release_to": (current.get("latest_release") or {}).get("tag_name"),
        "release_changed": False,
        "collections": [],
        "files_changed": [],
    }
    if result["commit_from"] != result["commit_to"]:
        result["commit_changed"] = True
    if result["version_from"] != result["version_to"]:
        result["version_changed"] = True
    if result["release_from"] != result["release_to"]:
        result["release_changed"] = True
    base_cols = baseline.get("collections") or {}
    cur_cols = current.get("collections") or {}
    col_ids = [s["id"] for s in repo_cfg.get("collections", [])]
    for cid in col_ids:
        added, removed = diff_sets(base_cols.get(cid), cur_cols.get(cid))
        if added or removed:
            result["collections"].append({
                "id": cid,
                "added": added,
                "removed": removed,
                "base_count": len(base_cols.get(cid) or []),
                "current_count": len(cur_cols.get(cid) or []),
            })
    base_files = baseline.get("files") or {}
    cur_files = current.get("files") or {}
    for path in repo_cfg.get("watched_files", []):
        if base_files.get(path) != cur_files.get(path):
            result["files_changed"].append(path)
    result["has_changes"] = bool(
        result["commit_changed"] or result["version_changed"]
        or result["release_changed"] or result["collections"] or result["files_changed"]
    )
    return result


# ---------------------------------------------------------------------------
# GitHub fetching
# ---------------------------------------------------------------------------

class UpstreamError(RuntimeError):
    pass


class GitHub:
    def __init__(self, token: str | None = None, timeout: int = DEFAULT_TIMEOUT):
        self.token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        self.timeout = timeout

    def _request(self, url: str, raw: bool = False):
        headers = {
            "User-Agent": "Editor47-upstream-check/1.0",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token and ("api.github.com" in url or "raw.githubusercontent.com" in url):
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                if raw:
                    return body
                return json.loads(body)
        except urllib.error.HTTPError as e:
            remaining = e.headers.get("X-RateLimit-Remaining") if e.headers else None
            reset = e.headers.get("X-RateLimit-Reset") if e.headers else None
            if e.code in (403, 429) and remaining == "0":
                when = ""
                if reset and reset.isdigit():
                    when = datetime.fromtimestamp(int(reset), timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                raise UpstreamError(
                    f"GitHub API rate limit reached (resets {when or 'soon'}). "
                    "Set GITHUB_TOKEN or GH_TOKEN env var and retry."
                )
            if e.code == 404:
                raise UpstreamError(f"GitHub API 404: {url}")
            if e.code in (401, 403):
                raise UpstreamError(f"GitHub API {e.code} (auth/token problem or forbidden): {url}")
            raise UpstreamError(f"GitHub API HTTP {e.code}: {url}")
        except urllib.error.URLError as e:
            raise UpstreamError(f"network error: {e.reason}")
        except (TimeoutError, http.client.HTTPException, OSError) as e:
            raise UpstreamError(f"network error ({type(e).__name__}): {url}")

    def api(self, path: str):
        return self._request("https://api.github.com" + path)

    def raw(self, slug: str, ref: str, path: str) -> str:
        quoted = urllib.parse.quote(path, safe="/")
        return self._request(
            f"https://raw.githubusercontent.com/{slug}/{ref}/{quoted}", raw=True
        )

    def huggingface_model(self, model_id: str) -> dict:
        return self._request(f"https://huggingface.co/api/models/{model_id}")


def fetch_hf_state(gh: GitHub, repo_cfg: dict, baseline: dict | None = None,
                   force: bool = False) -> tuple[dict, bool]:
    """Fetch a HuggingFace model repo's current revision (head sha)."""
    data = gh.huggingface_model(repo_cfg["slug"])
    sha = data.get("sha")
    if not sha:
        raise UpstreamError(f"no sha returned for huggingface model {repo_cfg['slug']}")
    state = {
        "commit": sha,
        "commit_date": data.get("lastModified"),
        "commit_message": None,
        "tree_sha": None,
        "version": data.get("pipeline_tag"),
    }
    if baseline and baseline.get("commit") == sha and not force:
        for key in ("latest_release", "collections", "files"):
            state[key] = baseline.get(key) if baseline.get(key) is not None else {}
        state["latest_release"] = baseline.get("latest_release")
        state["version"] = baseline.get("version", state["version"])
        return state, True
    state["latest_release"] = None
    state["collections"] = {}
    state["files"] = {}
    return state, False


def pick_head(payload, label: str = "repo") -> dict:
    """GET /commits/{ref} returns one object; tolerate a one-item list as well."""
    if isinstance(payload, dict) and payload.get("sha"):
        return payload
    if isinstance(payload, list) and payload and isinstance(payload[0], dict) and payload[0].get("sha"):
        return payload[0]
    raise UpstreamError(f"no commit returned for {label}")


# ---------------------------------------------------------------------------
# Codeberg (Gitea API) + PyPI fetching
# ---------------------------------------------------------------------------

class Codeberg:
    """Minimal Codeberg/Gitea API client for public upstream repositories."""

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        self.timeout = timeout

    def _request(self, url: str, raw: bool = False):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Editor47-upstream-check/1.0",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                if raw:
                    return body
                return json.loads(body)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise UpstreamError(f"Codeberg API 404: {url}")
            if e.code == 429:
                raise UpstreamError(f"Codeberg API rate limit reached: {url}")
            raise UpstreamError(f"Codeberg API HTTP {e.code}: {url}")
        except urllib.error.URLError as e:
            raise UpstreamError(f"network error: {e.reason}")
        except (TimeoutError, http.client.HTTPException, OSError) as e:
            raise UpstreamError(f"network error ({type(e).__name__}): {url}")

    def api(self, path: str):
        return self._request("https://codeberg.org/api/v1" + path)

    def raw(self, slug: str, ref: str, path: str) -> str:
        return self._request(codeberg_raw_url(slug, ref, path), raw=True)


def codeberg_raw_url(slug: str, ref: str, path: str) -> str:
    quoted_path = urllib.parse.quote(path, safe="/")
    quoted_ref = urllib.parse.quote(ref, safe="")
    return (
        f"https://codeberg.org/api/v1/repos/{slug}/raw/{quoted_path}"
        f"?ref={quoted_ref}"
    )


def pypi_release_from_payload(payload: dict) -> dict:
    """Extract the latest version/release time from a PyPI JSON response."""
    info = payload.get("info") or {}
    version = info.get("version") if isinstance(info, dict) else None
    if not version:
        raise UpstreamError("PyPI response has no info.version")
    uploaded = None
    urls = payload.get("urls") or []
    if urls and isinstance(urls[0], dict):
        uploaded = urls[0].get("upload_time_iso_8601") or urls[0].get("upload_time")
    return {"version": version, "published_at": uploaded}


def fetch_pypi_release(package: str, timeout: int = DEFAULT_TIMEOUT) -> dict:
    url = f"https://pypi.org/pypi/{urllib.parse.quote(package)}/json"
    req = urllib.request.Request(
        url, headers={"User-Agent": "Editor47-upstream-check/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpstreamError(f"PyPI package not found: {package}")
        raise UpstreamError(f"PyPI API HTTP {e.code}: {url}")
    except urllib.error.URLError as e:
        raise UpstreamError(f"network error: {e.reason}")
    except (TimeoutError, http.client.HTTPException, OSError, ValueError) as e:
        raise UpstreamError(f"network/PyPI error: {e}")
    return pypi_release_from_payload(payload)


def fetch_codeberg_state(cb: Codeberg, repo_cfg: dict, baseline: dict | None = None,
                         force: bool = False) -> tuple[dict, bool, bool]:
    """Fetch commit (and optionally tree/version) from Codeberg + version from PyPI."""
    slug = repo_cfg["slug"]
    branch = repo_cfg.get("branch", "main")
    commits = cb.api(
        f"/repos/{slug}/commits?limit=1&sha={urllib.parse.quote(branch, safe='')}"
    )
    head = pick_head(commits, f"{slug}@{branch}")
    sha = head.get("sha")
    commit_meta = head.get("commit") or {}
    commit_date = (commit_meta.get("committer") or {}).get("date") or \
                  (commit_meta.get("author") or {}).get("date")
    message = (commit_meta.get("message") or "").splitlines()[0] if commit_meta.get("message") else ""

    pypi_version = None
    pypi_release = None
    pypi_package = repo_cfg.get("pypi_package")
    if pypi_package:
        pypi_release = fetch_pypi_release(pypi_package)
        pypi_version = pypi_release["version"]

    state = {
        "commit": sha,
        "commit_date": commit_date,
        "commit_message": message,
        "version": pypi_version,
        "latest_release": (
            {"tag_name": f"v{pypi_version}", "published_at": pypi_release.get("published_at")}
            if pypi_version else None
        ),
    }
    if (
        baseline
        and baseline.get("commit") == sha
        and baseline.get("version") == (pypi_version if pypi_version is not None else baseline.get("version"))
        and not force
    ):
        for key in ("collections", "files", "tree_sha"):
            state[key] = baseline.get(key)
        return state, True, False

    truncated = False
    if repo_cfg.get("track_tree", False):
        tree = []
        page = 1
        last_resp = {}
        while True:
            last_resp = cb.api(
                f"/repos/{slug}/git/trees/{urllib.parse.quote(str(sha), safe='')}"
                f"?recursive=true&per_page=1000&page={page}"
            )
            chunk = last_resp.get("tree") or []
            tree.extend(chunk)
            total = last_resp.get("total_count")
            truncated = bool(last_resp.get("truncated"))
            if (
                not chunk
                or len(chunk) < 1000
                or (isinstance(total, int) and len(tree) >= total)
                or page >= 50
            ):
                break
            page += 1
        state["tree_sha"] = last_resp.get("sha")
        state.update(collect_state(tree, repo_cfg))
    else:
        state["tree_sha"] = None
        state["collections"] = {}
        state["files"] = {}

    version_file = repo_cfg.get("version_file")
    if version_file and pypi_version is None:
        try:
            raw = cb.raw(slug, branch, version_file)
            vrx = repo_cfg.get("version_regex")
            if vrx:
                m = re.search(vrx, raw, re.MULTILINE)
                state["version"] = m.group(1) if m else None
            else:
                state["version"] = json.loads(raw).get("version")
        except UpstreamError:
            state["version"] = None
        except (ValueError, AttributeError):
            state["version"] = None

    if repo_cfg.get("watch_release") and state["latest_release"] is None:
        try:
            rels = cb.api(f"/repos/{slug}/releases?limit=1")
            if isinstance(rels, list) and rels:
                state["latest_release"] = {
                    "tag_name": rels[0].get("tag_name"),
                    "published_at": rels[0].get("published_at"),
                }
        except UpstreamError as e:
            if "404" in str(e):
                state["latest_release"] = None
            else:
                raise
    return state, False, truncated


def fetch_pypi_state(repo_cfg: dict, baseline: dict | None = None,
                     force: bool = False) -> tuple[dict, bool, bool]:
    """Fetch a package's latest release from PyPI (no git tree/commit)."""
    rel = fetch_pypi_release(repo_cfg["pypi_package"])
    version = rel["version"]
    state = {
        "commit": None,
        "commit_date": rel.get("published_at"),
        "commit_message": None,
        "tree_sha": None,
        "version": version,
        "latest_release": {
            "tag_name": f"v{version}",
            "published_at": rel.get("published_at"),
        },
        "collections": {},
        "files": {},
    }
    unchanged = bool(
        baseline and baseline.get("version") == version and not force
    )
    return state, unchanged, False


def fetch_remote_state(gh: GitHub, repo_cfg: dict, baseline: dict | None = None,
                       force: bool = False) -> tuple[dict, bool, bool]:
    """
    Fetch the current state of one repo.

    Returns (state, unchanged, tree_truncated). If the head commit equals the baseline
    commit and `force` is False, only the commit endpoint is called and the baseline
    snapshot is returned as the current state.
    """
    slug = repo_cfg["slug"]
    branch = repo_cfg.get("branch", "main")
    payload = gh.api(f"/repos/{slug}/commits/{urllib.parse.quote(branch, safe='')}?per_page=1")
    head = pick_head(payload, f"{slug}@{branch}")
    sha = head.get("sha")
    commit_meta = head.get("commit") or {}
    commit_date = (commit_meta.get("committer") or {}).get("date") or \
                  (commit_meta.get("author") or {}).get("date")
    message = (commit_meta.get("message") or "").splitlines()[0] if commit_meta.get("message") else ""
    state = {
        "commit": sha,
        "commit_date": commit_date,
        "commit_message": message,
    }
    if baseline and baseline.get("commit") == sha and not force:
        for key in ("version", "latest_release", "collections", "files", "tree_sha"):
            state[key] = baseline.get(key)
        return state, True, False

    truncated = False
    if repo_cfg.get("track_tree", True):
        tree_resp = gh.api(f"/repos/{slug}/git/trees/{urllib.parse.quote(branch, safe='')}?recursive=1")
        tree = tree_resp.get("tree", [])
        truncated = bool(tree_resp.get("truncated"))
        state["tree_sha"] = tree_resp.get("sha")
        state.update(collect_state(tree, repo_cfg))
    else:
        state["tree_sha"] = None
        state["collections"] = {}
        state["files"] = {}

    version_file = repo_cfg.get("version_file")
    state["version"] = None
    if version_file:
        try:
            raw = gh.raw(slug, urllib.parse.quote(branch, safe=""), version_file)
            vrx = repo_cfg.get("version_regex")
            if vrx:
                m = re.search(vrx, raw, re.MULTILINE)
                state["version"] = m.group(1) if m else None
            else:
                state["version"] = json.loads(raw).get("version")
        except UpstreamError:
            state["version"] = None
        except (ValueError, AttributeError):
            state["version"] = None

    state["latest_release"] = None
    if repo_cfg.get("watch_release"):
        try:
            rel = gh.api(f"/repos/{slug}/releases/latest")
            state["latest_release"] = {
                "tag_name": rel.get("tag_name"),
                "published_at": rel.get("published_at"),
            }
        except UpstreamError as e:
            if "404" in str(e):
                state["latest_release"] = None
            else:
                raise
    return state, False, truncated


def compact_state(state: dict) -> dict:
    """Small JSON-friendly view of a state (no long name lists) for agent output."""
    cols = state.get("collections") or {}
    return {
        "commit": state.get("commit"),
        "commit_date": state.get("commit_date"),
        "commit_message": state.get("commit_message"),
        "tree_sha": state.get("tree_sha"),
        "version": state.get("version"),
        "latest_release": state.get("latest_release"),
        "collection_counts": {k: len(v) for k, v in cols.items()},
        "files": state.get("files"),
    }


def baseline_from_state(state: dict) -> dict:
    return {
        "captured_at": utc_now(),
        "commit": state.get("commit"),
        "commit_date": state.get("commit_date"),
        "commit_message": state.get("commit_message"),
        "tree_sha": state.get("tree_sha"),
        "version": state.get("version"),
        "latest_release": state.get("latest_release"),
        "collections": state.get("collections") or {},
        "files": state.get("files") or {},
    }


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def format_names(names: list, limit: int = 12) -> str:
    shown = ", ".join(names[:limit])
    if len(names) > limit:
        shown += f", … (+{len(names) - limit} more)"
    return shown


def print_human(results: list, manifest_path: str, drift_only: bool = False) -> None:
    changed_total = 0
    for res in results:
        rid = res["repo"]
        doc = res.get("doc", "")
        print(f"\n=== {rid} · {res.get('url', '')} ===")
        if res.get("error"):
            print(f"  ERROR : {res['error']}")
            continue
        d = res.get("diff") or {}
        state = res.get("current") or {}
        if res.get("unchanged"):
            print(f"  commit : {state.get('commit', '?')[:10]} ({state.get('commit_date', '?')}) unchanged")
            print(f"  version: {state.get('version')} | release: {(state.get('latest_release') or {}).get('tag_name')}")
            if not drift_only:
                cols = state.get("collections")
                counts = state.get("collection_counts")
                if cols:
                    summary = ", ".join(f"{k}={len(v)}" for k, v in cols.items())
                    print(f"  tracked: {summary}")
                elif counts:
                    summary = ", ".join(f"{k}={v}" for k, v in counts.items())
                    print(f"  tracked: {summary}")
            print("  status : UP-TO-DATE")
            continue
        if not d.get("has_changes"):
            print(f"  commit : {state.get('commit', '?')[:10]} ({state.get('commit_date', '?')}) — metadata refreshed, tracked items identical")
            print("  status : UP-TO-DATE")
            continue
        changed_total += 1
        print(f"  commit : {str(d.get('commit_from'))[:10]} -> {str(d.get('commit_to'))[:10]} ({d.get('commit_date')}) {d.get('commit_message') or ''}")
        if d.get("version_changed"):
            print(f"  version: {d.get('version_from')} -> {d.get('version_to')}")
        if d.get("release_changed"):
            print(f"  release: {d.get('release_from')} -> {d.get('release_to')}")
        if d.get("files_changed"):
            print(f"  files  : {', '.join(d['files_changed'])}")
        for c in d.get("collections", []):
            print(f"  [{c['id']}] {c['base_count']} -> {c['current_count']}")
            if c["added"]:
                print(f"    + {len(c['added'])}: {format_names(c['added'])}")
            if c["removed"]:
                print(f"    - {len(c['removed'])}: {format_names(c['removed'])}")
        print("  status : UPDATED")
        if doc:
            print(f"  review : docs/upstream-libraries/{doc}")

    print("\n--- summary ---")
    errors = [r for r in results if r.get("error")]
    print(f"repos checked: {len(results)} | updated: {changed_total} | up-to-date: "
          f"{len(results) - changed_total - len(errors)} | errors: {len(errors)}")
    if changed_total:
        if drift_only:
            print("This was a dry check; baseline was NOT modified.")
        print("Next: read the changed upstream files/collections, update the repo review doc(s), "
              "then run:")
        print(f"  python shared/scripts/upstream_check.py --update-baseline")
    if errors:
        print("Some repos could not be checked — see ERROR lines above.")
    if not changed_total and not errors:
        print("All registered upstream repos match the stored baseline.")


# ---------------------------------------------------------------------------
# Selftest (offline)
# ---------------------------------------------------------------------------

def selftest() -> int:
    checks = 0
    def ok(cond, msg):
        nonlocal checks
        if not cond:
            raise AssertionError(msg)
        checks += 1

    ok(glob_match("skills/a/SKILL.md", "skills/*/SKILL.md"), "single segment * matches")
    ok(not glob_match("skills/a/b/SKILL.md", "skills/*/SKILL.md"), "* must not cross /")
    ok(glob_match("src/motions/3d/foo.tsx", "src/motions/**/*.tsx"), "**/ matches one dir")
    ok(glob_match("src/motions/foo.tsx", "src/motions/**/*.tsx"), "**/ matches zero dirs")
    ok(extract_name("skills/a/SKILL.md", "parent") == "a", "parent extraction")
    ok(extract_name("recipes/hero-x.json", "stem") == "hero-x", "stem extraction")

    tree = [
        {"type": "blob", "path": "skills/alpha/SKILL.md", "sha": "1"},
        {"type": "blob", "path": "skills/beta/SKILL.md", "sha": "2"},
        {"type": "blob", "path": "styles/rain/style.js", "sha": "3"},
        {"type": "blob", "path": "styles/rain/extra.js", "sha": "4"},
        {"type": "tree", "path": "skills/alpha", "sha": "5"},
    ]
    cfg = {
        "collections": [
            {"id": "skills", "glob": "skills/*/SKILL.md", "extract": "parent"},
            {"id": "styles", "glob": "styles/*/style.js", "extract": "parent"},
        ],
        "watched_files": ["CHANGELOG.md"],
    }
    state = collect_state(tree, cfg)
    ok(state["collections"]["skills"] == ["alpha", "beta"], "collect skills sorted")
    ok(state["collections"]["styles"] == ["rain"], "collect styles dedupes dirs")
    ok(state["files"]["CHANGELOG.md"] is None, "missing watched file is None")

    base = {
        "commit": "aaa", "version": "1.0.0", "latest_release": {"tag_name": "v1.0.0"},
        "collections": {"skills": ["alpha"], "styles": ["rain"]},
        "files": {"CHANGELOG.md": "oldsha"},
    }
    cur = {
        "commit": "bbb", "commit_date": "2026-12-20T00:00:00Z", "commit_message": "add beta",
        "version": "1.1.0", "latest_release": {"tag_name": "v1.1.0"},
        "collections": {"skills": ["alpha", "beta"], "styles": ["rain"]},
        "files": {"CHANGELOG.md": "newsha"},
    }
    diff = diff_state(base, cur, cfg)
    ok(diff["has_changes"] and diff["commit_changed"], "commit change detected")
    ok(diff["version_changed"] and diff["release_changed"], "version/release change detected")
    ok(diff["collections"] == [{"id": "skills", "added": ["beta"], "removed": [],
                                "base_count": 1, "current_count": 2}], "collection delta")
    ok(diff["files_changed"] == ["CHANGELOG.md"], "watched file delta")

    same = diff_state(cur, cur, cfg)
    ok(not same["has_changes"], "identical state has no changes")

    ok(pick_head({"sha": "abc"})["sha"] == "abc", "pick_head single object")
    ok(pick_head([{"sha": "def"}])["sha"] == "def", "pick_head one-item list")
    try:
        pick_head([])
        ok(False, "pick_head should reject empty payload")
    except UpstreamError:
        ok(True, "pick_head rejects empty payload")

    pypi = pypi_release_from_payload(
        {
            "info": {"version": "1.46.0"},
            "urls": [{"upload_time_iso_8601": "2026-11-17T19:46:46Z"}],
        }
    )
    ok(
        pypi == {"version": "1.46.0", "published_at": "2026-11-17T19:46:46Z"},
        "pypi_release_from_payload extracts version and upload time",
    )
    ok(
        codeberg_raw_url("Lonami/Telethon", "v1", "telethon/version.py")
        == "https://codeberg.org/api/v1/repos/Lonami/Telethon/raw/telethon/version.py?ref=v1",
        "codeberg_raw_url builds the Gitea raw endpoint",
    )

    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "upstreams.json")
        m = {"schema_version": SCHEMA_VERSION, "repos": [{"id": "x", "baseline": {}}]}
        atomic_write_json(p, m)
        loaded = load_manifest(p)
        loaded["repos"][0]["baseline"] = baseline_from_state(cur)
        atomic_write_json(p, loaded)
        again = load_manifest(p)
        ok(again["repos"][0]["baseline"]["collections"]["skills"] == ["alpha", "beta"],
           "manifest roundtrip")

    print(f"UPSTREAM_CHECK SELFTEST: OK ({checks} checks)")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Compare registered upstream GitHub libraries with the stored baseline."
    )
    ap.add_argument("--repo", action="append", default=None, metavar="ID",
                    help="check only this repo id (repeatable)")
    ap.add_argument("--manifest", default=None, help="path to upstreams.json")
    ap.add_argument("--json", action="store_true", help="machine-readable JSON output")
    ap.add_argument("--full", action="store_true",
                    help="with --json, include full tracked name lists (default: compact counts)")
    ap.add_argument("--strict", action="store_true", help="exit 2 when any repo changed")
    ap.add_argument("--update-baseline", action="store_true",
                    help="fetch current state and accept it as the new baseline")
    ap.add_argument("--list", action="store_true", help="list registered repos")
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    manifest_path = args.manifest or default_manifest_path()
    try:
        manifest = load_manifest(manifest_path)
    except (OSError, ValueError) as e:
        print(f"ERROR: cannot load manifest {manifest_path}: {e}", file=sys.stderr)
        return 1

    repos = manifest["repos"]
    if args.repo:
        wanted = set(args.repo)
        known = {r["id"] for r in repos}
        unknown = wanted - known
        if unknown:
            print(f"ERROR: unknown repo id(s): {', '.join(sorted(unknown))}; known: {', '.join(sorted(known))}",
                  file=sys.stderr)
            return 1
        repos = [r for r in repos if r["id"] in wanted]

    if args.list:
        for r in repos:
            b = r.get("baseline") or {}
            print(f"{r['id']:24} {r.get('category', '-'):20} {r['url']}  [{r.get('license', '?')}]  baseline={str(b.get('commit') or '-')[:10]}  doc={r.get('doc', '')}")
        return 0

    gh = GitHub(timeout=args.timeout)
    cb = Codeberg(timeout=args.timeout)
    results = []
    updated_any = False
    for repo_cfg in repos:
        res = {
            "repo": repo_cfg["id"],
            "url": repo_cfg.get("url"),
            "doc": repo_cfg.get("doc"),
        }
        baseline = repo_cfg.get("baseline") or {}
        try:
            provider = repo_cfg.get("provider", "github")
            if provider == "huggingface":
                state, unchanged = fetch_hf_state(
                    gh, repo_cfg, baseline=baseline, force=args.update_baseline
                )
                truncated = False
            elif provider == "codeberg":
                state, unchanged, truncated = fetch_codeberg_state(
                    cb, repo_cfg, baseline=baseline, force=args.update_baseline
                )
            elif provider == "pypi":
                state, unchanged, truncated = fetch_pypi_state(
                    repo_cfg, baseline=baseline, force=args.update_baseline
                )
            else:
                state, unchanged, truncated = fetch_remote_state(
                    gh, repo_cfg, baseline=baseline, force=args.update_baseline
                )
            res["unchanged"] = unchanged
            res["tree_truncated"] = truncated
            res["current"] = state if args.full else compact_state(state)
            if args.update_baseline:
                repo_cfg["baseline"] = baseline_from_state(state)
                res["diff"] = {"has_changes": True}
                updated_any = True
            else:
                res["diff"] = diff_state(baseline, state, repo_cfg)
        except UpstreamError as e:
            res["error"] = str(e)
            res["unchanged"] = False
        results.append(res)

    if args.update_baseline:
        manifest["updated_at"] = utc_now()
        manifest["schema_version"] = SCHEMA_VERSION
        atomic_write_json(manifest_path, manifest)

    if args.json:
        payload = {
            "manifest": manifest_path,
            "updated_at": manifest.get("updated_at"),
            "baseline_updated": bool(args.update_baseline and updated_any),
            "repos": results,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if args.update_baseline:
            print(f"Baseline updated in {manifest_path}")
            for res in results:
                if res.get("error"):
                    print(f"  ERROR {res['repo']}: {res['error']}")
                else:
                    cur = res.get("current") or {}
                    counts = cur.get("collection_counts") or {
                        k: len(v) for k, v in (cur.get("collections") or {}).items()
                    }
                    print(f"  {res['repo']}: accepted commit {str(cur.get('commit'))[:10]} "
                          f"version={cur.get('version')} collections={counts}")
        else:
            print_human(results, manifest_path)

    if any(r.get("error") for r in results):
        return 1
    if args.strict and not args.update_baseline and any(
        (r.get("diff") or {}).get("has_changes") for r in results
    ):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

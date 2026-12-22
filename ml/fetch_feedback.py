#!/usr/bin/env python3
"""Fetch encrypted ADeona feedback envelopes from the KV export API.

The script only moves JSON envelope objects; it never decrypts feedback or
logs notification text.  Two-phase use from GitHub Actions:

  python ml/fetch_feedback.py --no-ack --keys-out ml/artifacts/fetched_keys.json \
    --consumed-keys-out ml/artifacts/fetched_consumed_keys.json --limit 100
  python ml/fetch_feedback.py --ack-only --keys-file ml/artifacts/fetched_consumed_keys.json  # already-processed retries
  python ml/fetch_feedback.py --ack-only --keys-file ml/artifacts/fetched_keys.json           # after release push

The workflow deliberately acks new keys only after a successful release commit
has been pushed.  Keys whose ids already exist under feedback/processed or
feedback/quarantine are written to the separate --consumed-keys-out file and
may be acked immediately after fetch: they belong to a previous push and are
kept in KV only because that run's ack was lost.  This prevents old,
already-processed keys from starving newer keys behind the export limit.  On
consume exit 10, retrain/gate failure, or push failure, the new keys file is
not acked and the KV entries remain for the next run.

Protocol:
  export: GET  <base>/v1/export?limit=N   Authorization: Bearer <token>
          -> {"items":[{"key":"inbox:<yyyyMMdd-HHmmss-xxxxxx>","envelope":{...}}]}
  ack:    POST <base>/v1/ack             {"keys":["inbox:..."]}  (max 500 per request)

FEEDBACK_EXPORT_URL may be the base URL or end with /v1/export.
FEEDBACK_EXPORT_TOKEN is a separate secret from GitHub's GITHUB_TOKEN.
FEEDBACK_AES_KEY is not needed here; consume_feedback.py owns decryption.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ML_DIR = Path(__file__).resolve().parent
REPO_ROOT = ML_DIR.parent
DEFAULT_INBOX_DIR = REPO_ROOT / "feedback" / "inbox"
DEFAULT_PROCESSED_DIR = REPO_ROOT / "feedback" / "processed"
DEFAULT_QUARANTINE_DIR = REPO_ROOT / "feedback" / "quarantine"

DEFAULT_LIMIT = 100
MAX_LIMIT = 500
MAX_ACK_BATCH = 500
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
HTTP_TIMEOUT_SECONDS = 60
USER_AGENT = "ADeona-feedback-fetch/1.0"
KEY_RE = re.compile(r"^inbox:(\d{8}-\d{6}-[0-9a-f]{6})$")


class ConfigError(ValueError):
    """Missing or malformed endpoint/token configuration."""


class FetchError(RuntimeError):
    """Network, server, or staging failure.  Never ack on this path."""


def resolve_urls(raw: str) -> tuple[str, str]:
    """Return (export_url, ack_url) from a base URL or a .../v1/export URL."""
    if not isinstance(raw, str) or not raw.strip():
        raise ConfigError("FEEDBACK_EXPORT_URL is required (base URL or .../v1/export)")
    parsed = urllib.parse.urlparse(raw.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ConfigError("FEEDBACK_EXPORT_URL must be an http(s) URL with a host")
    if parsed.username or parsed.password:
        raise ConfigError("FEEDBACK_EXPORT_URL must not contain credentials")
    if parsed.query or parsed.fragment:
        raise ConfigError("FEEDBACK_EXPORT_URL must not contain a query or fragment")
    path = parsed.path.rstrip("/")
    if path.endswith("/v1/export"):
        base_path = path[: -len("/v1/export")]
    elif path == "":
        base_path = ""
    else:
        raise ConfigError("FEEDBACK_EXPORT_URL must be a base URL or end with /v1/export")
    base = urllib.parse.urlunparse((parsed.scheme, parsed.netloc, base_path, "", "", ""))
    return base + "/v1/export", base + "/v1/ack"


def resolve_token(raw: str | None, env_name: str) -> str:
    value = raw if raw is not None else os.environ.get(env_name, "")
    value = value.strip()
    if not value:
        raise ConfigError(f"{env_name} is required")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ConfigError(f"{env_name} must not contain control characters")
    return value


def normalize_key(value: object) -> tuple[str, str]:
    if not isinstance(value, str):
        raise ConfigError("ack keys must be strings")
    match = KEY_RE.fullmatch(value)
    if match is None:
        raise ConfigError("invalid feedback key; expected inbox:<yyyyMMdd-HHmmss-xxxxxx>")
    return value, match.group(1)


def normalize_ack_keys(keys: object) -> list[str]:
    if not isinstance(keys, list):
        raise ConfigError("ack keys must be a JSON array")
    result: list[str] = []
    seen: set[str] = set()
    for key in keys:
        value, _ = normalize_key(key)
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def normalize_export_items(payload: object) -> list[tuple[str, str, dict[str, Any]]]:
    """Validate the export envelope list before touching the filesystem."""
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise FetchError("export response must be an object with an items array")
    result: list[tuple[str, str, dict[str, Any]]] = []
    by_key: dict[str, dict[str, Any]] = {}
    for item in payload["items"]:
        if not isinstance(item, dict):
            raise FetchError("export item must be an object")
        key = item.get("key")
        try:
            key, feedback_id = normalize_key(key)
        except ConfigError as exc:
            raise FetchError(f"export returned an invalid key: {key!r}") from exc
        envelope = item.get("envelope")
        if not isinstance(envelope, dict):
            raise FetchError(f"export item {key} has a non-object envelope")
        if key in by_key:
            if by_key[key] != envelope:
                raise FetchError(f"export returned conflicting duplicates for {key}")
            continue
        by_key[key] = envelope
        result.append((key, feedback_id, envelope))
    return result


def _http_json(
    url: str,
    token: str,
    *,
    method: str = "GET",
    body: object | None = None,
) -> object:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    path_only = urllib.parse.urlsplit(url).path
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            status = getattr(response, "status", response.getcode())
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise FetchError(f"{method} {path_only} failed with HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise FetchError(f"{method} {path_only} failed: {type(reason).__name__}") from exc
    if status != 200:
        raise FetchError(f"{method} {path_only} failed with HTTP {status}")
    if len(raw) > MAX_RESPONSE_BYTES:
        raise FetchError(f"{method} {path_only} response exceeds {MAX_RESPONSE_BYTES} bytes")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FetchError(f"{method} {path_only} returned invalid JSON") from exc


def _atomic_write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".fetch-", suffix=".tmp", dir=str(path.parent))
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass


def _read_json(path: Path, *, label: str) -> object:
    try:
        if path.stat().st_size > MAX_RESPONSE_BYTES:
            raise FetchError(f"{label} exceeds {MAX_RESPONSE_BYTES} bytes")
        return json.loads(path.read_text(encoding="utf-8"))
    except FetchError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FetchError(f"{label} is not readable JSON") from exc


def _history_ids(root: Path) -> set[str]:
    ids: set[str] = set()
    if not root.is_dir():
        return ids
    for path in root.rglob("*.json"):
        if path.is_file() and KEY_RE.fullmatch(f"inbox:{path.stem}"):
            ids.add(path.stem)
    return ids


def read_keys_file(path: Path) -> list[str]:
    raw = _read_json(path, label="keys file")
    return normalize_ack_keys(raw)


def ack_keys(ack_url: str, token: str, keys: list[str]) -> tuple[int, int]:
    """Ack keys in chunks, returning (requested_count, server_deleted_count)."""
    normalized = normalize_ack_keys(keys)
    deleted = 0
    for offset in range(0, len(normalized), MAX_ACK_BATCH):
        chunk = normalized[offset : offset + MAX_ACK_BATCH]
        response = _http_json(ack_url, token, method="POST", body={"keys": chunk})
        if not isinstance(response, dict) or response.get("ok") is not True:
            raise FetchError("ack response did not report ok=true")
        count = response.get("deleted", 0)
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise FetchError("ack response has an invalid deleted count")
        deleted += count
    return len(normalized), deleted


def fetch(
    *,
    inbox_dir: Path,
    processed_dir: Path,
    quarantine_dir: Path,
    export_url: str,
    ack_url: str,
    token: str,
    limit: int,
    no_ack: bool,
    keys_out: Path | None,
    consumed_keys_out: Path | None = None,
) -> dict[str, int | str]:
    """Fetch one export batch, stage envelopes, and optionally ack them.

    keys_out receives keys that still need a successful consume/push before
    ack.  History-only keys go to consumed_keys_out when provided, so callers
    can ack them safely before consuming new inbox files.  Without
    consumed_keys_out, the legacy behavior includes history keys in keys_out.
    """
    response = _http_json(f"{export_url}?limit={limit}", token)
    items = normalize_export_items(response)
    history = _history_ids(processed_dir) | _history_ids(quarantine_dir)

    pending_keys: list[str] = []
    consumed_keys: list[str] = []
    written = unchanged = already_consumed = 0
    for key, feedback_id, envelope in items:
        target = inbox_dir / feedback_id[:4] / f"{feedback_id}.json"
        if feedback_id in history:
            # A previous round already moved/quarantined this envelope and
            # pushed it, but the ack was lost.  Do not write it back to inbox.
            already_consumed += 1
            consumed_keys.append(key)
        elif target.exists():
            existing = _read_json(target, label=f"existing inbox file {feedback_id}.json")
            if existing != envelope:
                raise FetchError(
                    f"inbox conflict for {feedback_id}: existing envelope differs; "
                    "refusing to overwrite or ack"
                )
            unchanged += 1
            pending_keys.append(key)
        else:
            _atomic_write_json(target, envelope)
            written += 1
            pending_keys.append(key)

    all_keys = pending_keys + consumed_keys
    if keys_out is not None:
        # With an explicit consumed_keys_out, keys_out contains only keys that
        # still need a successful round.  Keep the old combined shape otherwise.
        _atomic_write_json(keys_out, pending_keys if consumed_keys_out is not None else all_keys)
    if consumed_keys_out is not None:
        _atomic_write_json(consumed_keys_out, consumed_keys)

    acked = 0
    if not no_ack:
        requested, deleted = ack_keys(ack_url, token, all_keys)
        acked = requested
        if all_keys:
            print(f"ack: requested={requested} deleted={deleted}")

    summary: dict[str, int | str] = {
        "items": len(items),
        "written": written,
        "unchanged": unchanged,
        "already_consumed": already_consumed,
        "acked": acked,
    }
    if keys_out is not None:
        summary["keysOut"] = str(keys_out)
    if consumed_keys_out is not None:
        summary["consumedKeysOut"] = str(consumed_keys_out)
    print(
        "fetch: item_count={items} written={written} unchanged={unchanged} "
        "already_consumed={already_consumed} acked={acked}".format(**summary)
    )
    return summary


def _run_ack_only(args: argparse.Namespace) -> int:
    export_url, ack_url = resolve_urls(
        args.url if args.url is not None else os.environ.get(args.url_env, "")
    )
    del export_url
    token = resolve_token(args.token, args.token_env)
    keys = read_keys_file(Path(args.keys_file))
    if not keys:
        print("ack: requested=0 deleted=0")
        return 0
    requested, deleted = ack_keys(ack_url, token, keys)
    print(f"ack: requested={requested} deleted={deleted}")
    return 0


def _run_fetch(args: argparse.Namespace) -> int:
    export_url, ack_url = resolve_urls(
        args.url if args.url is not None else os.environ.get(args.url_env, "")
    )
    token = resolve_token(args.token, args.token_env)
    fetch(
        inbox_dir=Path(args.inbox_dir),
        processed_dir=Path(args.processed_dir),
        quarantine_dir=Path(args.quarantine_dir),
        export_url=export_url,
        ack_url=ack_url,
        token=token,
        limit=args.limit,
        no_ack=args.no_ack,
        keys_out=Path(args.keys_out) if args.keys_out else None,
        consumed_keys_out=Path(args.consumed_keys_out) if args.consumed_keys_out else None,
    )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--inbox-dir", default=str(DEFAULT_INBOX_DIR))
    parser.add_argument("--processed-dir", default=str(DEFAULT_PROCESSED_DIR))
    parser.add_argument("--quarantine-dir", default=str(DEFAULT_QUARANTINE_DIR))
    parser.add_argument(
        "--url",
        default=None,
        help="export base URL or .../v1/export (overrides --url-env; contains no token)",
    )
    parser.add_argument("--url-env", default="FEEDBACK_EXPORT_URL")
    parser.add_argument("--token", default=None, help="Bearer token (tests only; prefer environment)")
    parser.add_argument("--token-env", default="FEEDBACK_EXPORT_TOKEN")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="1..500 (default 100)")
    parser.add_argument("--no-ack", action="store_true", help="stage only; requires --keys-out")
    parser.add_argument("--keys-out", default="", help="write keys that still need a successful round as a JSON array")
    parser.add_argument(
        "--consumed-keys-out",
        default="",
        help="write keys already found in processed/quarantine (safe to ack before consume) as a JSON array",
    )
    parser.add_argument("--ack-only", action="store_true", help="ack keys from --keys-file without fetching")
    parser.add_argument("--keys-file", default="", help="JSON array produced by --keys-out")
    parser.add_argument("--self-test", action="store_true", help="run synthetic local HTTP tests and exit")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    try:
        if args.limit < 1 or args.limit > MAX_LIMIT:
            raise ConfigError(f"--limit must be between 1 and {MAX_LIMIT}")
        if args.ack_only:
            if args.no_ack or args.keys_out or args.consumed_keys_out or not args.keys_file:
                raise ConfigError(
                    "--ack-only requires --keys-file and cannot be combined with fetch output flags"
                )
            return _run_ack_only(args)
        if args.keys_file:
            raise ConfigError("--keys-file is only valid with --ack-only")
        if args.no_ack and not args.keys_out:
            raise ConfigError("--no-ack requires --keys-out")
        return _run_fetch(args)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except FetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


# ---------------------------------------------------------------------------
# Self-test (stdlib only; local 127.0.0.1 mock of the Worker export/ack API)
# ---------------------------------------------------------------------------


def _dummy_envelope(feedback_id: str, tag: str = "a") -> dict[str, str | int]:
    return {
        "v": 1,
        "id": feedback_id,
        "alg": "A256GCM",
        "iv": base64.b64encode(b"i" * 12).decode("ascii"),
        "data": base64.b64encode((tag * 32).encode("ascii")).decode("ascii"),
    }


class _MockState:
    def __init__(self, token: str) -> None:
        self.token = token
        self.items: dict[str, dict[str, Any]] = {}
        self.requests: list[tuple[str, str, str | None]] = []
        self.ack_batches: list[list[str]] = []
        self.lock = threading.Lock()


def _make_handler():
    from http.server import BaseHTTPRequestHandler

    class Handler(BaseHTTPRequestHandler):
        server_version = "ADeonaFetchSelfTest/1.0"

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def _send(self, status: int, value: object) -> None:
            raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _authorized(self) -> bool:
            return self.headers.get("Authorization") == f"Bearer {self.server.state.token}"  # type: ignore[attr-defined]

        def do_GET(self) -> None:  # noqa: N802
            state: _MockState = self.server.state  # type: ignore[attr-defined]
            parsed = urllib.parse.urlsplit(self.path)
            with state.lock:
                state.requests.append(("GET", self.path, self.headers.get("Authorization")))
            if parsed.path != "/v1/export":
                self._send(404, {"ok": False, "error": "not_found"})
                return
            if not self._authorized():
                self._send(401, {"ok": False, "error": "unauthorized"})
                return
            limit_raw = urllib.parse.parse_qs(parsed.query).get("limit", [str(DEFAULT_LIMIT)])[0]
            try:
                limit = int(limit_raw)
            except ValueError:
                limit = -1
            if limit < 1 or limit > MAX_LIMIT:
                self._send(400, {"ok": False, "error": "invalid_limit"})
                return
            with state.lock:
                items = [
                    {"key": key, "envelope": state.items[key]}
                    for key in sorted(state.items)[:limit]
                ]
            self._send(200, {"items": items})

        def do_POST(self) -> None:  # noqa: N802
            state: _MockState = self.server.state  # type: ignore[attr-defined]
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path != "/v1/ack":
                self._send(404, {"ok": False, "error": "not_found"})
                return
            if not self._authorized():
                self._send(401, {"ok": False, "error": "unauthorized"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 2 or length > 1024 * 1024:
                    raise ValueError
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict) or set(body) != {"keys"} or not isinstance(body["keys"], list):
                    raise ValueError
                keys = normalize_ack_keys(body["keys"])
            except (ValueError, ConfigError, UnicodeDecodeError):
                self._send(400, {"ok": False, "error": "invalid_ack_body"})
                return
            deleted = 0
            with state.lock:
                state.requests.append(("POST", self.path, self.headers.get("Authorization")))
                state.ack_batches.append(keys)
                for key in keys:
                    if key in state.items:
                        del state.items[key]
                        deleted += 1
            self._send(200, {"ok": True, "deleted": deleted})

    return Handler


def _run_cli(args: list[str], *, url: str | None, token: str | None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    for name in ("FEEDBACK_EXPORT_URL", "FEEDBACK_EXPORT_TOKEN", "FEEDBACK_AES_KEY", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        env.pop(name, None)
    env["NO_PROXY"] = "127.0.0.1,localhost"
    if url is not None:
        env["FEEDBACK_EXPORT_URL"] = url
    if token is not None:
        env["FEEDBACK_EXPORT_TOKEN"] = token
    return subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=90,
    )


def self_test() -> int:
    from http.server import ThreadingHTTPServer

    checks: dict[str, bool] = {}
    tmp = Path(tempfile.mkdtemp(prefix="adeona-fetch-selftest-"))
    server = None
    try:
        # Pure URL/parser checks.
        export_url, ack_url = resolve_urls("https://example.test")
        checks["url_base_export"] = export_url == "https://example.test/v1/export"
        checks["url_base_ack"] = ack_url == "https://example.test/v1/ack"
        export_url2, ack_url2 = resolve_urls("https://example.test/prefix/v1/export/")
        checks["url_full_export"] = export_url2 == "https://example.test/prefix/v1/export"
        checks["url_full_ack"] = ack_url2 == "https://example.test/prefix/v1/ack"
        try:
            resolve_urls("https://example.test/v1/ack")
            checks["url_rejects_unknown_path"] = False
        except ConfigError:
            checks["url_rejects_unknown_path"] = True
        try:
            resolve_urls("https://example.test/?x=1")
            checks["url_rejects_query"] = False
        except ConfigError:
            checks["url_rejects_query"] = True
        checks["ack_keys_dedupe"] = normalize_ack_keys(
            ["inbox:20261222-110000-aaaaaa", "inbox:20261222-110000-aaaaaa",
             "inbox:20261222-110001-bbbbbb"]
        ) == ["inbox:20261222-110000-aaaaaa", "inbox:20261222-110001-bbbbbb"]
        try:
            normalize_ack_keys(["inbox:bad"])
            checks["ack_keys_reject_bad"] = False
        except ConfigError:
            checks["ack_keys_reject_bad"] = True
        try:
            normalize_ack_keys({"keys": []})
            checks["ack_keys_reject_non_array"] = False
        except ConfigError:
            checks["ack_keys_reject_non_array"] = True

        token = "selftest-export-token-0123456789abcdef0123456789"
        state = _MockState(token)
        ids = [
            "20261222-110000-aaaaaa",
            "20261222-110001-bbbbbb",
            "20261222-110002-cccccc",
        ]
        state.items = {f"inbox:{feedback_id}": _dummy_envelope(feedback_id, chr(97 + i)) for i, feedback_id in enumerate(ids)}
        server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler())
        server.state = state  # type: ignore[attr-defined]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"

        inbox = tmp / "feedback" / "inbox"
        processed = tmp / "feedback" / "processed"
        quarantine = tmp / "feedback" / "quarantine"
        common = ["--inbox-dir", str(inbox), "--processed-dir", str(processed), "--quarantine-dir", str(quarantine)]

        # 1) Fetch without ack, limit=2.  Exactly two files, keys recorded, no ack call.
        keys1 = tmp / "keys1.json"
        p1 = _run_cli(common + ["--limit", "2", "--no-ack", "--keys-out", str(keys1)], url=base, token=token)
        checks["fetch_no_ack_exit0"] = p1.returncode == 0
        checks["fetch_writes_two"] = (inbox / "2026" / f"{ids[0]}.json").is_file() and (inbox / "2026" / f"{ids[1]}.json").is_file()
        checks["fetch_does_not_write_unpulled"] = not (inbox / "2026" / f"{ids[2]}.json").exists()
        keys1_data = json.loads(keys1.read_text(encoding="utf-8")) if keys1.exists() else None
        checks["fetch_keys_out"] = keys1_data == [f"inbox:{ids[0]}", f"inbox:{ids[1]}"]
        checks["fetch_no_ack_not_deleted"] = len(state.items) == 3 and not state.ack_batches
        loaded = json.loads((inbox / "2026" / f"{ids[0]}.json").read_text(encoding="utf-8")) if (inbox / "2026" / f"{ids[0]}.json").exists() else None
        checks["fetch_envelope_roundtrip"] = loaded == state.items[f"inbox:{ids[0]}"]
        checks["fetch_bearer_header"] = any(method == "GET" and auth == f"Bearer {token}" for method, _, auth in state.requests)

        # 2) Same id in processed -> not written back to inbox, but it is ackable.
        already_path = processed / "2026" / f"{ids[2]}.json"
        already_path.parent.mkdir(parents=True, exist_ok=True)
        already_path.write_text(json.dumps(state.items[f"inbox:{ids[2]}"], ensure_ascii=False), encoding="utf-8")
        mtimes = {feedback_id: (inbox / "2026" / f"{feedback_id}.json").stat().st_mtime_ns for feedback_id in ids[:2]}
        keys2 = tmp / "keys2.json"
        consumed2 = tmp / "consumed2.json"
        p2 = _run_cli(
            common + [
                "--limit", "5", "--no-ack", "--keys-out", str(keys2),
                "--consumed-keys-out", str(consumed2),
            ],
            url=base,
            token=token,
        )
        checks["fetch_processed_exit0"] = p2.returncode == 0
        checks["fetch_processed_not_rewritten"] = not (inbox / "2026" / f"{ids[2]}.json").exists()
        checks["fetch_existing_inbox_untouched"] = all(
            (inbox / "2026" / f"{feedback_id}.json").stat().st_mtime_ns == mtimes[feedback_id] for feedback_id in ids[:2]
        )
        keys2_data = json.loads(keys2.read_text(encoding="utf-8")) if keys2.exists() else None
        consumed2_data = json.loads(consumed2.read_text(encoding="utf-8")) if consumed2.exists() else None
        checks["fetch_pending_excludes_history"] = keys2_data == [f"inbox:{feedback_id}" for feedback_id in ids[:2]]
        checks["fetch_processed_is_ackable"] = consumed2_data == [f"inbox:{ids[2]}"]
        checks["fetch_processed_no_ack"] = len(state.items) == 3 and not state.ack_batches
        legacy2 = tmp / "keys_legacy.json"
        p_legacy = _run_cli(common + ["--limit", "5", "--no-ack", "--keys-out", str(legacy2)], url=base, token=token)
        legacy2_data = json.loads(legacy2.read_text(encoding="utf-8")) if legacy2.exists() else None
        checks["fetch_legacy_combined_keys"] = p_legacy.returncode == 0 and legacy2_data == [f"inbox:{feedback_id}" for feedback_id in ids]

        # 3) Ack history keys first (safe before consume), then pending keys.
        p3a = _run_cli(["--ack-only", "--keys-file", str(consumed2)], url=base, token=token)
        checks["ack_consumed_exit0"] = p3a.returncode == 0
        checks["ack_consumed_only_history"] = state.ack_batches == [[f"inbox:{ids[2]}"]]
        checks["ack_consumed_leaves_pending"] = len(state.items) == 2
        p3 = _run_cli(["--ack-only", "--keys-file", str(keys2)], url=base, token=token)
        checks["ack_only_exit0"] = p3.returncode == 0
        checks["ack_only_deletes_remaining"] = len(state.items) == 0 and len(state.ack_batches) == 2
        checks["ack_only_body_order"] = state.ack_batches[1] == [f"inbox:{feedback_id}" for feedback_id in ids[:2]]
        p4 = _run_cli(["--ack-only", "--keys-file", str(keys2)], url=base, token=token)
        checks["ack_idempotent_exit0"] = p4.returncode == 0
        checks["ack_idempotent_second_call"] = len(state.ack_batches) == 3 and len(state.items) == 0

        # 4) Full export URL (not base) and default fetch acks after staging.
        new_id = "20261222-120000-dddddd"
        state.items[f"inbox:{new_id}"] = _dummy_envelope(new_id, "d")
        p5 = _run_cli(common + ["--limit", "10"], url=base + "/v1/export", token=token)
        checks["fetch_auto_ack_exit0"] = p5.returncode == 0
        checks["fetch_auto_ack_deleted"] = len(state.items) == 0 and len(state.ack_batches) == 4
        checks["fetch_auto_ack_written"] = (inbox / "2026" / f"{new_id}.json").is_file()

        # 5) Conflicting existing inbox file: nonzero exit, no overwrite, no ack.
        conflict_id = "20261222-130000-eeeeee"
        state.items[f"inbox:{conflict_id}"] = _dummy_envelope(conflict_id, "e")
        inbox_conflict = inbox / "2026" / f"{conflict_id}.json"
        inbox_conflict.parent.mkdir(parents=True, exist_ok=True)
        inbox_conflict.write_text(json.dumps(_dummy_envelope(conflict_id, "x"), ensure_ascii=False), encoding="utf-8")
        before = inbox_conflict.read_text(encoding="utf-8")
        keys_conflict = tmp / "keys_conflict.json"
        p6 = _run_cli(common + ["--limit", "10", "--no-ack", "--keys-out", str(keys_conflict)], url=base, token=token)
        checks["conflict_nonzero"] = p6.returncode == 1
        checks["conflict_not_overwritten"] = inbox_conflict.read_text(encoding="utf-8") == before
        checks["conflict_not_acked"] = len(state.items) == 1 and len(state.ack_batches) == 4
        checks["conflict_no_keys_file"] = not keys_conflict.exists()

        # 6) Wrong token / missing URL are configuration or fetch failures and ack nothing.
        wrong_id = "20261222-140000-ffffff"
        state.items[f"inbox:{wrong_id}"] = _dummy_envelope(wrong_id, "f")
        p7 = _run_cli(common + ["--limit", "10", "--no-ack", "--keys-out", str(tmp / "keys_bad.json")], url=base, token="wrong-token")
        checks["wrong_token_exit1"] = p7.returncode == 1
        checks["wrong_token_no_write"] = not (inbox / "2026" / f"{wrong_id}.json").exists()
        p8 = _run_cli(common + ["--limit", "10", "--no-ack", "--keys-out", str(tmp / "keys_missing.json")], url=None, token=token)
        checks["missing_url_exit2"] = p8.returncode == 2

        failed = [name for name, ok in checks.items() if not ok]
        print(f"self-test: {len(checks)} checks, {len(checks) - len(failed)} passed, {len(failed)} failed")
        if failed:
            print("failed checks: " + ", ".join(failed))
            return 1
        return 0
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

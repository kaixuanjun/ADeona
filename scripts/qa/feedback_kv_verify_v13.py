#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only QA verifier for v1.3.0 feedback KV envelopes (three classes).

Never prints tokens, AES keys, ciphertexts, or decrypted user text.
Writes metadata only: counts, source/label combinations, validity, uploader,
versions, and match booleans against expected test rows.

Usage (system Python with cryptography):
  python -X utf8 scripts/qa/feedback_kv_verify_v13.py --out baseline.json
  python -X utf8 scripts/qa/feedback_kv_verify_v13.py --out after.json \
      --before baseline.json --decrypt --expect-jsonl <pending_or_export.jsonl>
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.request
from collections import Counter
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BASE = os.environ.get("ADEONA_FEEDBACK_BASE", "https://adeona-feedback.pages.dev")
ROOT = Path(__file__).resolve().parents[2]
SECRETS = ROOT / ".secrets"
REQUIRED = (
    "text", "label", "source", "app", "package", "score",
    "timestamp", "model_version", "notification_id",
)


def load_export() -> tuple[int, list[dict]]:
    token = (SECRETS / "feedback_export_token.txt").read_text(encoding="utf-8").strip()
    req = urllib.request.Request(
        BASE + "/v1/export?limit=100",
        headers={"Authorization": "Bearer " + token, "User-Agent": "adeona-qa-v13-probe"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        return resp.status, body.get("items", [])


def decrypt_envelope(env: dict) -> dict:
    key = base64.b64decode((SECRETS / "feedback_aes_key.b64").read_text(encoding="utf-8").strip())
    iv = base64.b64decode(env["iv"])
    ct = base64.b64decode(env["data"])
    plain = AESGCM(key).decrypt(iv, ct, b"adeona-feedback-v1")
    return json.loads(plain.decode("utf-8"))


def row_problem(row: object) -> str | None:
    if not isinstance(row, dict):
        return "not_object"
    if any(k not in row for k in REQUIRED):
        return "missing_keys"
    source, label = row.get("source"), row.get("label")
    if source == "missed_ad":
        if type(label) is not int or label != 1:
            return "bad_missed_ad_label"
    elif source == "feedback":
        if type(label) is not int or label not in (0, 1):
            return "bad_feedback_label"
    else:
        return "bad_source"
    if not isinstance(row.get("text"), str) or not row.get("text"):
        return "bad_text"
    if not isinstance(row.get("app"), str) or not row.get("app"):
        return "bad_app"
    if not isinstance(row.get("package"), str) or not row.get("package"):
        return "bad_package"
    score = row.get("score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not (0 <= score <= 1):
        return "bad_score"
    ts = row.get("timestamp")
    if isinstance(ts, bool) or not isinstance(ts, int) or ts <= 0:
        return "bad_timestamp"
    if not isinstance(row.get("model_version"), str) or not row.get("model_version"):
        return "bad_model_version"
    nid = row.get("notification_id")
    if isinstance(nid, bool) or not isinstance(nid, int):
        return "bad_notification_id"
    return None


def row_signature(row: dict) -> tuple:
    return (
        row.get("source"), row.get("label"), row.get("notification_id"),
        row.get("text"), row.get("app"), row.get("package"),
        float(row.get("score")), int(row.get("timestamp")), row.get("model_version"),
    )


def load_expected(path: Path) -> list[tuple]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(row_signature(json.loads(line)))
    return rows


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--before", default="")
    ap.add_argument("--decrypt", action="store_true")
    ap.add_argument("--expect-jsonl", default="")
    ap.add_argument("--expect-uploader", default="")
    ap.add_argument("--expect-client-version", default="1.3.0")
    ap.add_argument("--expect-model-version", default="5.1.0")
    args = ap.parse_args()

    status, items = load_export()
    keys = sorted(str(it.get("key", "")) for it in items)
    summary: dict = {
        "endpoint": BASE + "/v1/export?limit=100",
        "http_status": status,
        "envelope_count": len(items),
        "keys": keys,
        "envelope_ids": sorted(str((it.get("envelope") or {}).get("id", "")) for it in items),
    }
    before_keys: set[str] = set()
    if args.before:
        before = json.loads(Path(args.before).read_text(encoding="utf-8"))
        before_keys = set(before.get("keys", []))
        summary["before_count"] = before.get("envelope_count")
        summary["new_keys"] = sorted(set(keys) - before_keys)
        summary["removed_keys"] = sorted(before_keys - set(keys))
        summary["new_key_count"] = len(summary["new_keys"])
        summary["count_delta"] = len(items) - int(before.get("envelope_count") or 0)

    if args.decrypt:
        expected_rows = load_expected(Path(args.expect_jsonl)) if args.expect_jsonl else None
        expected_counter = Counter(expected_rows) if expected_rows is not None else None
        envelopes = []
        for it in items:
            env = it.get("envelope") or {}
            entry: dict = {"key": it.get("key"), "id": env.get("id"), "alg": env.get("alg")}
            try:
                doc = decrypt_envelope(env)
                lines = doc.get("lines") or []
                problems = [p for p in (row_problem(ln) for ln in lines) if p]
                combos = Counter(f"{ln.get('source')}:{ln.get('label')}" for ln in lines if isinstance(ln, dict))
                entry.update({
                    "decrypt_ok": True,
                    "uploader": doc.get("uploader"),
                    "clientVersion": doc.get("clientVersion"),
                    "modelVersion": doc.get("modelVersion"),
                    "line_count": len(lines),
                    "by_source_label": dict(sorted(combos.items())),
                    "all_rows_valid": not problems and len(lines) > 0,
                    "row_problems": problems[:5],
                })
                if expected_counter is not None:
                    got = Counter(row_signature(ln) for ln in lines if isinstance(ln, dict))
                    missing = expected_counter - got
                    extra = got - expected_counter
                    entry["matches_expected_rows"] = not missing and not extra
                    entry["missing_expected_count"] = sum(missing.values())
                    entry["extra_row_count"] = sum(extra.values())
                    entry["matched_notification_ids"] = sorted(
                        ln.get("notification_id") for ln in lines
                        if isinstance(ln, dict)
                        and row_signature(ln) in expected_counter
                    )
                checks = {
                    "rows_valid": entry["all_rows_valid"],
                    "uploader_ok": (not args.expect_uploader) or doc.get("uploader") == args.expect_uploader,
                    "client_version_ok": doc.get("clientVersion") == args.expect_client_version,
                    "model_version_ok": doc.get("modelVersion") == args.expect_model_version,
                }
                if expected_counter is not None:
                    checks["expected_rows_ok"] = entry["matches_expected_rows"]
                entry["checks"] = checks
                entry["all_checks_pass"] = all(checks.values())
                entry["is_new_key"] = entry["key"] in set(summary.get("new_keys", []))
            except Exception as exc:  # do not print ciphertext/plaintext
                entry.update({"decrypt_ok": False, "error_type": type(exc).__name__, "all_checks_pass": False})
            envelopes.append(entry)
        summary["envelopes"] = envelopes
        summary["all_checks_pass"] = any(e.get("all_checks_pass") and e.get("is_new_key") for e in envelopes) if args.before else any(e.get("all_checks_pass") for e in envelopes)
        summary["new_matching_keys"] = [e["key"] for e in envelopes if e.get("all_checks_pass") and e.get("is_new_key")]
        summary["matching_keys"] = [e["key"] for e in envelopes if e.get("all_checks_pass")]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "keys"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

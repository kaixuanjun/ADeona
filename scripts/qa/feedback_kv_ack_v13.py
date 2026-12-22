#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Acknowledge exactly the supplied feedback KV keys (v1.3.0 QA).

Safety rails: keys must be present in the current export; if --before is given,
none of the keys may exist in the baseline. Never prints tokens or ciphertext.

Usage (system Python with cryptography is not required):
  python -X utf8 scripts/qa/feedback_kv_ack_v13.py \
      --key inbox:<id> [--key ...] --before baseline.json --out ack_result.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = os.environ.get("ADEONA_FEEDBACK_BASE", "https://adeona-feedback.pages.dev")
ROOT = Path(__file__).resolve().parents[2]
SECRETS = ROOT / ".secrets"


def token() -> str:
    return (SECRETS / "feedback_export_token.txt").read_text(encoding="utf-8").strip()


def export_keys() -> tuple[int, list[dict], list[str]]:
    req = urllib.request.Request(
        BASE + "/v1/export?limit=100",
        headers={"Authorization": "Bearer " + token(), "User-Agent": "adeona-qa-v13-ack"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        items = body.get("items", [])
        return resp.status, items, sorted(str(it.get("key", "")) for it in items)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", action="append", default=[])
    ap.add_argument("--before", default="")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    keys = sorted(set(k for k in args.key if k))
    if not keys:
        print("no keys supplied", file=sys.stderr)
        return 2
    status0, items, current_keys = export_keys()
    summary: dict = {"endpoint": BASE + "/v1/ack", "requested_keys": keys, "before_export_status": status0, "before_export_count": len(items)}
    before_keys: set[str] = set()
    if args.before:
        before = json.loads(Path(args.before).read_text(encoding="utf-8"))
        before_keys = set(before.get("keys", []))
    missing = [k for k in keys if k not in set(current_keys)]
    in_baseline = [k for k in keys if k in before_keys]
    summary["keys_in_current_export"] = [k for k in keys if k in set(current_keys)]
    summary["keys_not_in_export"] = missing
    summary["keys_in_baseline"] = in_baseline
    if missing or in_baseline:
        summary["ok"] = False
        summary["error"] = "safety check failed: missing from export or present in baseline"
        Path(args.out).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 1

    payload = json.dumps({"keys": keys}).encode("utf-8")
    req = urllib.request.Request(
        BASE + "/v1/ack",
        data=payload,
        headers={"Authorization": "Bearer " + token(), "Content-Type": "application/json", "User-Agent": "adeona-qa-v13-ack"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            ack_status = resp.status
            ack_body = resp.read().decode("utf-8", errors="replace")[:2000]
    except urllib.error.HTTPError as exc:
        ack_status = exc.code
        ack_body = exc.read().decode("utf-8", errors="replace")[:2000]
    summary["ack_http_status"] = ack_status
    summary["ack_response"] = ack_body
    status1, items1, keys1 = export_keys()
    summary["after_export_status"] = status1
    summary["after_export_count"] = len(items1)
    summary["remaining_keys"] = keys1
    summary["requested_keys_still_present"] = [k for k in keys if k in set(keys1)]
    summary["baseline_keys_preserved"] = sorted(before_keys - set(keys1)) == []
    summary["keys_removed"] = [k for k in keys if k not in set(keys1)]
    summary["ok"] = (200 <= ack_status < 300) and not summary["requested_keys_still_present"]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

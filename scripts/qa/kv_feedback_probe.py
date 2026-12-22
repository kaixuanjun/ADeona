#!/usr/bin/env python3
"""Read-only QA probe for the ADeona feedback KV export endpoint.

Never prints tokens, AES keys, ciphertexts, or decrypted user text. Writes only
metadata, envelope ids/keys, and (optionally) match booleans to JSON.
Does NOT call /v1/ack.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BASE = "https://adeona-feedback.pages.dev"
ROOT = Path(__file__).resolve().parents[2]
SECRETS = ROOT / ".secrets"


def load_export_items() -> tuple[int, list[dict]]:
    token = (SECRETS / "feedback_export_token.txt").read_text(encoding="utf-8").strip()
    req = urllib.request.Request(
        BASE + "/v1/export?limit=100",
        headers={"Authorization": "Bearer " + token, "User-Agent": "adeona-qa-probe"},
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--before", default="")
    ap.add_argument("--decrypt", action="store_true")
    ap.add_argument("--expect-text", default="")
    args = ap.parse_args()

    status, items = load_export_items()
    keys = sorted(str(it.get("key", "")) for it in items)
    ids = sorted(str((it.get("envelope") or {}).get("id", "")) for it in items)
    summary: dict = {
        "endpoint": BASE + "/v1/export?limit=100",
        "http_status": status,
        "envelope_count": len(items),
        "keys": keys,
        "envelope_ids": ids,
    }
    if args.before:
        before = json.loads(Path(args.before).read_text(encoding="utf-8"))
        new_keys = sorted(set(keys) - set(before.get("keys", [])))
        summary["before_count"] = before.get("envelope_count")
        summary["new_keys"] = new_keys
        summary["new_key_count"] = len(new_keys)
        summary["count_delta"] = len(items) - int(before.get("envelope_count") or 0)

    if args.decrypt:
        envelopes = []
        for it in items:
            env = it.get("envelope") or {}
            entry: dict = {"key": it.get("key"), "id": env.get("id"), "alg": env.get("alg")}
            try:
                doc = decrypt_envelope(env)
                lines = doc.get("lines") or []
                entry.update(
                    {
                        "decrypt_ok": True,
                        "uploader": doc.get("uploader"),
                        "clientVersion": doc.get("clientVersion"),
                        "modelVersion": doc.get("modelVersion"),
                        "line_count": len(lines),
                        "all_label1_missed_ad": all(
                            isinstance(ln, dict) and ln.get("label") == 1 and ln.get("source") == "missed_ad"
                            for ln in lines
                        ),
                    }
                )
                if args.expect_text:
                    entry["expected_text_match"] = any(
                        isinstance(ln, dict) and ln.get("text") == args.expect_text for ln in lines
                    )
                    matched = [
                        ln
                        for ln in lines
                        if isinstance(ln, dict) and ln.get("text") == args.expect_text
                    ]
                    if matched:
                        entry["matched_line_meta"] = {
                            k: matched[0].get(k)
                            for k in ("label", "source", "app", "model_version", "notification_id")
                        }
                if args.before and entry.get("expected_text_match"):
                    entry["is_new_key"] = entry["key"] in summary.get("new_keys", [])
            except Exception as exc:  # do not print ciphertext/plaintext
                entry.update({"decrypt_ok": False, "error_type": type(exc).__name__})
            envelopes.append(entry)
        summary["envelopes"] = envelopes
        if args.expect_text:
            summary["expected_text"] = args.expect_text
            summary["expected_text_matches"] = sum(1 for e in envelopes if e.get("expected_text_match"))
            summary["new_key_matches"] = sum(
                1 for e in envelopes if e.get("expected_text_match") and e.get("is_new_key")
            )

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "keys"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate missed-ad JSONL evidence (QA).

Usage: python scripts/qa/validate_missed_jsonl.py <file.jsonl> [--expect-count N]
Exit 0 if every non-empty line is a valid missed_ad record and count matches.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REQUIRED = (
    "text", "label", "source", "app", "package", "score",
    "timestamp", "model_version", "notification_id",
)


def validate(path: Path) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    rows: list[dict] = []
    raw = path.read_bytes()
    if not raw:
        return rows, errors
    if b"\r" in raw:
        errors.append("file contains CR bytes")
    text = raw.decode("utf-8")
    if not text.endswith("\n"):
        errors.append("non-empty document does not end with newline")
    lines = [ln for ln in text.split("\n") if ln]
    if text.count("\n") != len(lines):
        errors.append("document contains blank lines")
    seen: set[int] = set()
    for i, line in enumerate(lines, 1):
        try:
            obj = json.loads(line)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"line {i}: invalid JSON: {exc}")
            continue
        if not isinstance(obj, dict):
            errors.append(f"line {i}: not a JSON object")
            continue
        missing = [k for k in REQUIRED if k not in obj]
        if missing:
            errors.append(f"line {i}: missing keys {missing}")
        if obj.get("label") != 1:
            errors.append(f"line {i}: label != 1")
        if obj.get("source") != "missed_ad":
            errors.append(f"line {i}: source != missed_ad")
        for k in ("text", "app", "package", "model_version"):
            if not isinstance(obj.get(k), str) or not obj.get(k, "").strip():
                errors.append(f"line {i}: {k} must be non-empty string")
        score = obj.get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not (0.0 <= score <= 1.0):
            errors.append(f"line {i}: score must be number in [0,1]")
        if isinstance(obj.get("timestamp"), bool) or not isinstance(obj.get("timestamp"), int) or obj["timestamp"] <= 0:
            errors.append(f"line {i}: timestamp must be positive int")
        nid = obj.get("notification_id")
        if isinstance(nid, bool) or not isinstance(nid, int):
            errors.append(f"line {i}: notification_id must be int")
        elif nid in seen:
            errors.append(f"line {i}: duplicate notification_id {nid}")
        else:
            seen.add(nid)
        rows.append(obj)
    return rows, errors


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--expect-count", type=int, default=None)
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--label", default="")
    args = ap.parse_args()
    path = Path(args.file)
    rows, errors = validate(path)
    if args.expect_count is not None and len(rows) != args.expect_count:
        errors.append(f"line count {len(rows)} != expected {args.expect_count}")
    out = {
        "file": str(path),
        "label": args.label,
        "bytes": path.stat().st_size if path.exists() else 0,
        "count": len(rows),
        "notification_ids": [r.get("notification_id") for r in rows],
        "ok": not errors,
        "errors": errors,
        "rows": rows,
    }
    text = json.dumps(out, ensure_ascii=False, indent=2)
    if args.json_out:
        Path(args.json_out).write_text(text, encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("file", "label", "bytes", "count", "notification_ids", "ok", "errors")}, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

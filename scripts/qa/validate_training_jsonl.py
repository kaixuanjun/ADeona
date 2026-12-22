#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate ADeona unified training-record JSONL (v1.3.0).

Accepted rows:
  - source=missed_ad, label=1  (AI passed, user marked missed ad)
  - source=feedback,  label=1  (blocked ad, user marked correct)
  - source=feedback,  label=0  (blocked normal message, user marked false positive)

Usage:
  python scripts/qa/validate_training_jsonl.py <file.jsonl>
      [--expect-count N]
      [--expect-keys "missed_ad:1=1,feedback:1=1,feedback:0=1"]
      [--json-out out.json] [--label note]
Exit 0 if every non-empty line is valid and expectations match.
An empty (0-byte) document is valid with count 0.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

REQUIRED = (
    "text", "label", "source", "app", "package", "score",
    "timestamp", "model_version", "notification_id",
)


def parse_expected(spec: str) -> Counter:
    expected: Counter = Counter()
    for part in [p.strip() for p in spec.split(",") if p.strip()]:
        key, sep, val = part.rpartition("=")
        if not sep or not key:
            raise ValueError(f"bad expectation {part!r}; want source:label=count")
        expected[key.strip()] = int(val)
    return expected


def validate(path: Path) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    rows: list[dict] = []
    raw = path.read_bytes()
    if not raw:
        return rows, errors
    if b"\r" in raw:
        errors.append("file contains CR bytes")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return rows, [f"not valid UTF-8: {exc}"]
    if not text.endswith("\n"):
        errors.append("non-empty document does not end with newline")
    lines = [ln for ln in text.split("\n") if ln]
    if text.count("\n") != len(lines):
        errors.append("document contains blank lines")
    seen: set[tuple[str, int]] = set()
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
        source = obj.get("source")
        label = obj.get("label")
        if source == "missed_ad":
            if type(label) is not int or label != 1:
                errors.append(f"line {i}: missed_ad must have integer label 1")
        elif source == "feedback":
            if type(label) is not int or label not in (0, 1):
                errors.append(f"line {i}: feedback must have integer label 0 or 1")
        else:
            errors.append(f"line {i}: source must be missed_ad or feedback")
        for k in ("text", "app", "package", "model_version"):
            if not isinstance(obj.get(k), str) or not obj.get(k, "").strip():
                errors.append(f"line {i}: {k} must be non-empty string")
        score = obj.get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not (0.0 <= score <= 1.0):
            errors.append(f"line {i}: score must be number in [0,1]")
        ts = obj.get("timestamp")
        if isinstance(ts, bool) or not isinstance(ts, int) or ts <= 0:
            errors.append(f"line {i}: timestamp must be positive int")
        nid = obj.get("notification_id")
        if isinstance(nid, bool) or not isinstance(nid, int):
            errors.append(f"line {i}: notification_id must be int")
        elif source in ("missed_ad", "feedback"):
            key = (source, nid)
            if key in seen:
                errors.append(f"line {i}: duplicate (source, notification_id) {key}")
            else:
                seen.add(key)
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
    ap.add_argument("--expect-keys", default="")
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--label", default="")
    args = ap.parse_args()
    path = Path(args.file)
    if not path.is_file():
        print(json.dumps({"file": str(path), "ok": False, "errors": ["file not found"]}, ensure_ascii=False))
        return 2
    rows, errors = validate(path)
    key_counts = Counter(f"{r.get('source')}:{r.get('label')}" for r in rows if isinstance(r, dict))
    if args.expect_count is not None and len(rows) != args.expect_count:
        errors.append(f"line count {len(rows)} != expected {args.expect_count}")
    expected_keys: Counter | None = None
    if args.expect_keys:
        try:
            expected_keys = parse_expected(args.expect_keys)
            for key, want in expected_keys.items():
                got = key_counts.get(key, 0)
                if got != want:
                    errors.append(f"{key} count {got} != expected {want}")
            for key in sorted(set(key_counts) - set(expected_keys)):
                if key_counts[key]:
                    errors.append(f"unexpected {key} rows: {key_counts[key]}")
        except ValueError as exc:
            errors.append(str(exc))
    out = {
        "file": str(path),
        "label": args.label,
        "bytes": path.stat().st_size,
        "count": len(rows),
        "by_source_label": dict(sorted(key_counts.items())),
        "source_ids": {
            "missed_ad": [r.get("notification_id") for r in rows if r.get("source") == "missed_ad"],
            "feedback": [r.get("notification_id") for r in rows if r.get("source") == "feedback"],
        },
        "ok": not errors,
        "errors": errors,
        "rows": rows,
    }
    if args.json_out:
        Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("file", "label", "bytes", "count", "by_source_label", "source_ids", "ok", "errors")}, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

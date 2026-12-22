#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dump an Android SQLite database pulled from the device as JSON (QA evidence).

Usage:
  python scripts/qa/inspect_db.py <db_path> [--json-out <path>] [--max-rows 500]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any


def jsonable(v: Any) -> Any:
    if isinstance(v, (bytes, bytearray, memoryview)):
        return {"__blob_hex__": bytes(v).hex()[:2048]}
    return v


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--max-rows", type=int, default=500)
    args = ap.parse_args()

    db_path = Path(args.db)
    out: dict[str, Any] = {"path": str(db_path), "ok": False, "tables": {}}
    if not db_path.is_file():
        out["error"] = f"file not found: {db_path}"
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 2
    head = db_path.read_bytes()[:16]
    if not head.startswith(b"SQLite format 3"):
        out["error"] = f"not a SQLite database (header={head[:16]!r})"
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 2
    try:
        con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        tables = [r[0] for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )]
        for t in tables:
            cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{t}")')]
            count = cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            rows = []
            for r in cur.execute(f'SELECT * FROM "{t}" LIMIT ?', (args.max_rows,)):
                rows.append({c: jsonable(r[c]) for c in cols})
            out["tables"][t] = {"columns": cols, "count": count, "rows": rows}
        con.close()
        out["ok"] = True
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {e}"
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 1

    text = json.dumps(out, ensure_ascii=False, indent=2)
    if args.json_out:
        Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_out).write_text(text, encoding="utf-8")
    print(text[:20000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

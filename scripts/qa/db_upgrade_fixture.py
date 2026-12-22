#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create / verify a legacy v1 ADeona database for upgrade QA.

Usage:
  python scripts/qa/db_upgrade_fixture.py make <out.db>
  python scripts/qa/db_upgrade_fixture.py verify <pulled.db> [--json-out <path>]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

LEGACY_TITLE = "旧版保留通知"
LEGACY_TEXT = "升级前已拦截的历史记录（QA v1 fixture）"
LEGACY_DAY = "2026-12-20"


def make(path: Path) -> int:
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            package_name TEXT NOT NULL,
            app_label TEXT NOT NULL,
            title TEXT NOT NULL,
            text TEXT NOT NULL,
            ad_probability REAL NOT NULL,
            action TEXT NOT NULL,
            reason TEXT NOT NULL,
            timestamp INTEGER NOT NULL,
            feedback TEXT NOT NULL DEFAULT 'NONE',
            model_version TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX idx_history_timestamp ON history (timestamp DESC);
        CREATE TABLE daily_stats (
            day TEXT PRIMARY KEY,
            scanned INTEGER NOT NULL DEFAULT 0,
            blocked INTEGER NOT NULL DEFAULT 0
        );
        """
    )
    ts = int(datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)
    cur.execute(
        "INSERT INTO history (package_name, app_label, title, text, ad_probability, action, reason, timestamp, feedback, model_version) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        ("com.qa.legacy", "QA 旧版", LEGACY_TITLE, LEGACY_TEXT, 0.95, "BLOCKED", "QA v1 fixture", ts, "NONE", "0.9.0"),
    )
    cur.execute("INSERT INTO daily_stats (day, scanned, blocked) VALUES (?,?,?)", (LEGACY_DAY, 7, 2))
    cur.execute("PRAGMA user_version=1")
    con.commit()
    con.close()
    print(json.dumps({"made": str(path), "bytes": path.stat().st_size}, ensure_ascii=False))
    return 0


def verify(path: Path) -> dict:
    out: dict = {"file": str(path), "ok": False, "errors": []}
    if not path.is_file():
        out["errors"].append("db file missing")
        return out
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    ver = cur.execute("PRAGMA user_version").fetchone()[0]
    tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    out.update({"user_version": ver, "tables": tables})
    errs: list[str] = out["errors"]
    if ver != 2:
        errs.append(f"user_version {ver} != 2")
    if "allowed_recent" not in tables:
        errs.append("allowed_recent table missing")
    if "history" not in tables:
        errs.append("history table missing")
    if "daily_stats" not in tables:
        errs.append("daily_stats table missing")
    if "history" in tables:
        rows = [dict(r) for r in cur.execute("SELECT * FROM history ORDER BY id")]
        out["history_rows"] = rows
        match = [r for r in rows if r.get("title") == LEGACY_TITLE and r.get("text") == LEGACY_TEXT]
        if len(rows) != 1 or len(match) != 1 or match[0].get("action") != "BLOCKED" or match[0].get("model_version") != "0.9.0":
            errs.append("legacy history row not preserved exactly")
    if "daily_stats" in tables:
        rows = [dict(r) for r in cur.execute("SELECT * FROM daily_stats ORDER BY day")]
        out["daily_stats_rows"] = rows
        if not any(r.get("day") == LEGACY_DAY and r.get("scanned") == 7 and r.get("blocked") == 2 for r in rows):
            errs.append("legacy daily_stats row not preserved")
    if "allowed_recent" in tables:
        cnt = cur.execute("SELECT COUNT(*) FROM allowed_recent").fetchone()[0]
        out["allowed_recent_count"] = cnt
        if cnt != 0:
            errs.append(f"allowed_recent not empty after upgrade: {cnt}")
    con.close()
    out["ok"] = not errs
    return out


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    pm = sub.add_parser("make")
    pm.add_argument("db")
    pv = sub.add_parser("verify")
    pv.add_argument("db")
    pv.add_argument("--json-out", default=None)
    args = ap.parse_args()
    if args.cmd == "make":
        return make(Path(args.db))
    result = verify(Path(args.db))
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json_out:
        Path(args.json_out).write_text(text, encoding="utf-8")
    print(text)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

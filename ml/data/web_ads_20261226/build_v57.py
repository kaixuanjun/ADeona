# -*- coding: utf-8 -*-
"""Build v5.7 hard cases from the late 2026-12-26 feedback envelope.

Adds newly written QQ-style developer chat variants (label 0) around API
plugins, Claude/model misunderstanding, subscription cost and debugging, so
the classifier generalizes beyond the single uploaded sentence.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ML = Path(__file__).resolve().parents[2]
OUT = ML / "data" / "hard_cases_v57_20261226.jsonl"
MANIFEST = ML / "data" / "hard_cases_v57_20261226.manifest.json"
GROUP = "v57_qq_dev_chat_20261226"
SOURCE = "feedback_derived_20261226_late"

NEGATIVE: list[tuple[str, str]] = [
    ("玄源 这几个插件改完，接口响应快多了", "qq_chat_normal"),
    ("玄源 我用API写了个小工具，花了几十块", "qq_chat_normal"),
    ("玄源 这个月订阅和调用费加起来六百多", "qq_chat_normal"),
    ("玄源 Claude有时候理解偏了，改提示词就好", "qq_chat_normal"),
    ("玄源 插件加载顺序不对，我调一下配置", "qq_chat_normal"),
    ("玄源 昨天调接口调到半夜，终于通了", "qq_chat_normal"),
    ("玄源 这段代码逻辑有点绕，我重构一下", "qq_chat_normal"),
    ("玄源 调用额度用完了，明天再测吧", "qq_chat_normal"),
    ("玄源 这个模型回答还行，就是偶尔跑偏", "qq_chat_normal"),
    ("玄源 部署脚本我改好了，晚点发你", "qq_chat_normal"),
    ("玄源 本地环境缺个依赖，装完再跑", "qq_chat_normal"),
    ("玄源 日志里报的是超时，不是代码问题", "qq_chat_normal"),
]


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[\s\W_]+", "", text, flags=re.UNICODE)


def existing_texts() -> set[str]:
    seen: set[str] = set()
    files = [
        ML / "data" / "train.jsonl",
        ML / "data" / "val.jsonl",
        ML / "data" / "test.jsonl",
        *(p for p in sorted((ML / "data").glob("hard_cases_*.jsonl")) if p.resolve() != OUT.resolve()),
        ML / "test_cases.json",
        ML / "locked_eval" / "locked_cases.json",
        ML / "public_corpora" / "processed" / "public_holdout.jsonl",
        ML / "artifacts" / "user_feedback_20261226" / "decoded" / "feedback_round.jsonl",
        ML / "artifacts" / "user_feedback_20261226_b" / "decoded" / "feedback_round.jsonl",
        ML / "artifacts" / "user_feedback_20261226_b" / "decoded" / "feedback_round_combined.jsonl",
        ML / "artifacts" / "user_feedback_20261226_b" / "verify_decoded" / "feedback_round.jsonl",
    ]
    for path in files:
        if not path.exists():
            continue
        if path.suffix == ".json":
            rows = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(rows, dict):
                rows = rows.get("rows") or rows.get("cases") or []
        else:
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        for row in rows:
            text = row.get("text") if isinstance(row, dict) else None
            if isinstance(text, str):
                seen.add(norm(text))
    return seen


def main() -> int:
    seen = existing_texts()
    local_seen: set[str] = set()
    collisions: list[str] = []
    rows = []
    for text, cat in NEGATIVE:
        key = norm(text)
        if key in seen:
            collisions.append(text)
        if key in local_seen:
            raise SystemExit(f"duplicate within v57: {text}")
        local_seen.add(key)
        rows.append({
            "text": text,
            "label": 0,
            "source": SOURCE,
            "category": cat,
            "group": GROUP,
            "split": "train",
            "style": "feedback_blueprint_synthetic",
        })
    if collisions:
        raise SystemExit("normalized collisions with existing data: " + "; ".join(collisions))
    rows.sort(key=lambda r: (r["category"], r["text"]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    sha = hashlib.sha256(OUT.read_bytes()).hexdigest()
    manifest = {
        "version": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "script": "ml/data/web_ads_20261226/build_v57.py",
        "dataset": "ml/data/hard_cases_v57_20261226.jsonl",
        "datasetSha256": sha,
        "total": len(rows),
        "positive": 0,
        "negative": len(rows),
        "byCategory": {cat: sum(r["category"] == cat for r in rows) for cat in sorted({r["category"] for r in rows})},
        "sources": [
            "late 2026-12-26 user feedback envelope (3 valid lines; 1 duplicate of the earlier batch, 2 new false positives: QQ chat about API/plugins/Claude cost)",
        ],
        "notes": [
            "All texts are newly written derivatives; exact user feedback rows remain only in the local feedback pipeline.",
            "Training-only; never included in locked/curated/public holdout evaluation sets.",
        ],
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# -*- coding: utf-8 -*-
"""Build v5.8 hard cases from the newest 2026-12-26 feedback envelope.

Adds newly written McDonald's-style combo/coupon promo variants (label 1)
around fried-chicken buckets, 5-piece platters, Angus burgers and member
delivery offers, so the classifier generalizes beyond the three uploaded rows.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ML = Path(__file__).resolve().parents[2]
OUT = ML / "data" / "hard_cases_v58_20261226.jsonl"
MANIFEST = ML / "data" / "hard_cases_v58_20261226.manifest.json"
GROUP = "v58_mcd_combos_20261226"
SOURCE = "feedback_derived_20261226_new2"

POSITIVE: list[str] = [
    "周末炸鸡拼盘限时开拼！麦辣鸡翅、麦乐鸡、脆汁鸡任你选，四宫格39.8元起，快和朋友一起分享>>",
    "麦麦炸鸡5拼今日上线！五款人气小食一次尝遍，39.9元起，加3元换购蘸酱，麦金卡会员免配送费！",
    "安格斯牛肉套餐年末惊喜价29.9元起！100%安格斯纯牛肉现煎，搭配浓郁芝士，双层满足，点击下单>>",
    "周末吃点好的！麦辣鸡翅+脆汁鸡+麦乐鸡四宫格限时39.8元起，追剧分享都合适，快抢>>",
    "麦金卡专属：炸鸡5拼39.9元起，5款小食一盒集齐，加3元换蘸酱，会员免配送到家>>",
    "2026周末收官福利！四宫格39.8元起，双人分享刚刚好，现在就点>>",
    "年末狂欢！安格斯芝士两件套仅29.9元，纯牛肉现煎搭配高达芝士，限时供应>>",
    "炸鸡爱好者看过来！麦麦炸鸡5拼39.9元起，一次集齐5款小食，加3元换蘸酱>>",
    "圣诞周末去哪吃？麦辣鸡翅四宫格39.8元起，配麦乐鸡、脆汁鸡小食自由搭配，和好友一起享>>",
    "麦金卡会员专享：安格斯两件套29.9元起，纯牛肉现煎，芝士浓郁，年末福利别错过>>",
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
        ML / "artifacts" / "user_feedback_20261226_b" / "decoded" / "feedback_round_combined13.jsonl",
        ML / "artifacts" / "user_feedback_20261226_b" / "decoded" / "feedback_round_combined16.jsonl",
        ML / "artifacts" / "user_feedback_20261226_b" / "late_decoded" / "feedback_round.jsonl",
        ML / "artifacts" / "user_feedback_20261226_b" / "new2_decoded" / "feedback_round.jsonl",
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
    for text in POSITIVE:
        key = norm(text)
        if key in seen:
            collisions.append(text)
        if key in local_seen:
            raise SystemExit(f"duplicate within v58: {text}")
        local_seen.add(key)
        rows.append({
            "text": text,
            "label": 1,
            "source": SOURCE,
            "category": "food_combo_ad",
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
        "script": "ml/data/web_ads_20261226/build_v58.py",
        "dataset": "ml/data/hard_cases_v58_20261226.jsonl",
        "datasetSha256": sha,
        "total": len(rows),
        "positive": len(rows),
        "negative": 0,
        "byCategory": {"food_combo_ad": len(rows)},
        "sources": [
            "newest 2026-12-26 feedback envelope (3 valid label-1 lines, all McDonald's promo notifications uploaded after the earlier fetch)",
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

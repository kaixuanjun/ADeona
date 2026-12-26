# -*- coding: utf-8 -*-
"""Build v5.6 hard cases from the 2026-12-26 user false-positive blueprints.

The real uploaded rows stay in the local encrypted feedback pipeline and are
passed to retrain_from_feedback.py via --feedback.  This file adds newly
written game-progress notices and QQ-style chat variants so the classifier
learns the *category* instead of only the three exact rows.

Policy: label 0 = non-ad game system notices / personal chat.
All texts are training-only derivatives and never enter locked/curated/public
holdout evaluation sets.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ML = Path(__file__).resolve().parents[2]
OUT = ML / "data" / "hard_cases_v56_20261226.jsonl"
MANIFEST = ML / "data" / "hard_cases_v56_20261226.manifest.json"
GROUP = "v56_qq_game_fp_20261226"
SOURCE = "feedback_derived_20261226"

NEGATIVE: list[tuple[str, str]] = [
    # --- game crafting / task completion notices (blueprint: 特勤处制造完成) ---
    ("特勤处制造完成，物品已全部入库", "game_system_notice"),
    ("制造队列已完成，所需物品已备齐", "game_system_notice"),
    ("制造任务完成，请前往仓库查看", "game_system_notice"),
    ("装备打造完成，已放入背包", "game_system_notice"),
    ("特勤处升级完成，新设施已解锁", "game_system_notice"),
    ("研究项目已完成，可前往实验室查看", "game_system_notice"),
    ("行动结束，撤离成功，战利品已结算", "game_system_notice"),
    ("制造完成：战术头盔已入库", "game_system_notice"),
    ("任务进度已更新，请查看作战简报", "game_system_notice"),
    ("训练场维护完成，已恢复开放", "game_system_notice"),
    ("探索任务已完成，奖励已发放至邮箱", "game_system_notice"),
    ("日常任务已完成，可到任务面板查看", "game_system_notice"),

    # --- QQ-style personal chat (blueprint: sender-prefixed casual messages) ---
    ("玄源 可以啊，这还原度真高", "qq_chat_normal"),
    ("玄源 哈哈，这波操作我服了", "qq_chat_normal"),
    ("玄源 先把思路理清楚，再一点点改", "qq_chat_normal"),
    ("玄源 别急，慢慢来，细节最重要", "qq_chat_normal"),
    ("玄源 这版比上一版顺眼多了", "qq_chat_normal"),
    ("玄源 我这边试了一下，挺稳定的", "qq_chat_normal"),
    ("玄源 问题不大，明天再继续调", "qq_chat_normal"),
    ("玄源 你这个想法不错，可以试试", "qq_chat_normal"),
    ("玄源 做出来了？发我看看", "qq_chat_normal"),
    ("玄源 代码跑通了，先休息会儿", "qq_chat_normal"),
    ("玄源 今天先到这，明天接着弄", "qq_chat_normal"),
    ("玄源 画面还原得挺像的", "qq_chat_normal"),
    ("玄源 手感还行，节奏再快点更好", "qq_chat_normal"),
    ("玄源 我先去吃饭，回来再说", "qq_chat_normal"),
    ("玄源 文档我晚点补上", "qq_chat_normal"),
    ("玄源 这个bug找到了，是缓存没清", "qq_chat_normal"),
    ("玄源 慢慢打磨，成品肯定不差", "qq_chat_normal"),
    ("玄源 别熬太晚，注意休息", "qq_chat_normal"),
    ("小王 这版效果不错，继续加油", "qq_chat_normal"),
    ("阿哲 我刚看完，整体挺满意的", "qq_chat_normal"),
    ("小林 晚点我把修改意见发你", "qq_chat_normal"),
    ("小周 先按这个方案试试看", "qq_chat_normal"),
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
            raise SystemExit(f"duplicate within v56: {text}")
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
        "script": "ml/data/web_ads_20261226/build_v56.py",
        "dataset": "ml/data/hard_cases_v56_20261226.jsonl",
        "datasetSha256": sha,
        "total": len(rows),
        "positive": sum(r["label"] == 1 for r in rows),
        "negative": sum(r["label"] == 0 for r in rows),
        "byCategory": {cat: sum(r["category"] == cat for r in rows) for cat in sorted({r["category"] for r in rows})},
        "sources": [
            "2026-12-26 local user feedback blueprints (3 new false positives: game crafting notice + 2 QQ chat messages)",
        ],
        "notes": [
            "All texts are newly written derivatives; the exact user feedback rows remain only in the local feedback pipeline.",
            "Training-only; never included in locked/curated/public holdout evaluation sets.",
        ],
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

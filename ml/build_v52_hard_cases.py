#!/usr/bin/env python3
"""Build v5.2 hard cases: "刘金宗—九想：卧槽牛逼" false-positive regression set,
general WeChat "nickname—remark: message" hard negatives, and structured-ad
hard positives.

Outputs (deterministic, reproducible, no network):
  * ml/locked_eval/reported_fp_20261223.jsonl
      Regression set for the task-23 false positive ("刘金宗—九想：卧槽牛逼"),
      the three WeChat feedback lines and the weather feedback line reported by
      the user on 2026-12-23, plus independent evaluation-only variants
      (punctuation / separator / WeChat title / name / general chat body).
      ``in_train: true`` rows are user-reported phrases allowed into training as
      hard negatives; ``in_train: false`` rows are evaluation-only and are kept
      out of training (reported_fp_guard_texts / train.py).
  * ml/data/hard_cases_20261223.jsonl
      Training rows: the 2026-12-23 user feedback (4 normal + 1 ad), the
      reported false-positive original, generated general chat-format hard
      negatives and structured promotional hard positives.  Every generated row
      is screened against evaluation guards (val/test/curated/locked/holdout
      and reported-FP variants, exact + 4-gram Jaccard >= 0.55) and against
      exact train/old-hard-case duplicates.
  * ml/data/hard_cases_20261223_manifest.json
      Counts, screening rejects and output SHA256 values.

Usage:
  ml/.venv/Scripts/python.exe ml/build_v52_hard_cases.py
  ml/.venv/Scripts/python.exe ml/build_v52_hard_cases.py --self-test
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from common import ML_DIR, load_json, read_jsonl, save_json, write_jsonl
from generate_dataset import SIM_THRESHOLD, build_index, compact, max_similarity
from import_user_docs import sha256_file, truncate_units

REPORTED_FP_PATH = ML_DIR / "locked_eval" / "reported_fp_20261223.jsonl"
HARD_CASES_PATH = ML_DIR / "data" / "hard_cases_20261223.jsonl"
MANIFEST_PATH = ML_DIR / "data" / "hard_cases_20261223_manifest.json"
ORIGIN = "user_report_20261223"
GEN_ORIGIN = "v52_hard_cases_20261223"
TARGET_TEXT = "刘金宗—九想：卧槽牛逼"

# ---------------------------------------------------------------------------
# 2026-12-23 user feedback (verbatim rows from the user's message; training
# provenance only — uploader identity never recorded here).
# ---------------------------------------------------------------------------
USER_FEEDBACK = [
    {"text": "你已被邀请 得物er恭喜你：罗技 Logitech补贴来了，罗技 Logitech 鼠标 G Pro KDA 英雄联盟女团定制版 有线机械键盘 键鼠套装现仅需378元起！",
     "label": 1, "source": "feedback", "app": "一条通知", "score": 0.869327, "timestamp": 1797925705087},
    {"text": "天气晚报 · 海港区 晚上好，今天夜间晴☀，低温-10℃；明天白天晴☀，高温4℃，东北风2级，明天空气较差，户外应少去，待空气好转再撒欢！点击查看更多>>",
     "label": 0, "source": "feedback", "app": "天气", "score": 0.865122, "timestamp": 1797935008205},
    {"text": "刘金宗—九想 是你独立使用dpsk制作的吗",
     "label": 0, "source": "feedback", "app": "微信", "score": 0.771517, "timestamp": 1797940251546},
    {"text": "刘金宗—九想 我靠牛逼",
     "label": 0, "source": "feedback", "app": "微信", "score": 0.766676, "timestamp": 1797940251553},
    {"text": "刘金宗—九想 [2条]刘金宗—九想: 小巧思",
     "label": 0, "source": "feedback", "app": "微信", "score": 0.777263, "timestamp": 1797940425694},
]

# ---------------------------------------------------------------------------
# Reported false positives: originals (trainable) + variants (eval only)
# ---------------------------------------------------------------------------
ORIGINALS = [
    ("FP2-ORIG-01", "v52_original", TARGET_TEXT, None),
    ("FP2-ORIG-02", "v52_user_feedback", "刘金宗—九想 是你独立使用dpsk制作的吗", "微信"),
    ("FP2-ORIG-03", "v52_user_feedback", "刘金宗—九想 我靠牛逼", "微信"),
    ("FP2-ORIG-04", "v52_user_feedback", "刘金宗—九想 [2条]刘金宗—九想: 小巧思", "微信"),
    ("FP2-ORIG-05", "v52_weather", "天气晚报 · 海港区 晚上好，今天夜间晴☀，低温-10℃；明天白天晴☀，高温4℃，东北风2级，明天空气较差，户外应少去，待空气好转再撒欢！点击查看更多>>", "天气"),
]

VARIANTS: dict[str, list[str]] = {
    "v52_punct": [
        "刘金宗—九想：卧槽牛逼！", "刘金宗—九想：卧槽牛逼!!", "刘金宗—九想：卧槽牛逼？？",
        "刘金宗—九想：卧槽牛逼！！！", "刘金宗—九想：卧槽牛逼～", "刘金宗—九想：卧槽牛逼。",
        "刘金宗—九想：卧槽牛逼…", "刘金宗—九想：卧槽，牛逼", "刘金宗—九想：卧槽 牛逼",
        "刘金宗—九想：卧槽 牛 逼", "刘金宗—九想：卧槽牛逼 真的假的", "刘金宗—九想：卧槽牛逼啊",
        "刘金宗—九想 是你独立使用dpsk制作的吗？", "刘金宗—九想 是你独立使用dpsk制作的吗!",
        "刘金宗—九想 我靠牛逼！", "刘金宗—九想 [2条]刘金宗—九想: 小巧思！",
        "刘金宗—九想 [2条]刘金宗—九想: 小巧思～",
    ],
    "v52_separator": [
        "刘金宗-九想：卧槽牛逼", "刘金宗—九想:卧槽牛逼", "刘金宗 - 九想：卧槽牛逼",
        "刘金宗——九想：卧槽牛逼", "刘金宗–九想：卧槽牛逼", "刘金宗－九想：卧槽牛逼",
        "刘金宗 — 九想：卧槽牛逼", "刘金宗—九想 ： 卧槽牛逼", "刘金宗—九想 卧槽牛逼",
        "刘金宗一九想：卧槽牛逼", "刘金宗_九想：卧槽牛逼", "刘金宗/九想：卧槽牛逼",
        "刘金宗—九想 卧槽 牛逼",
    ],
    "v52_wechat_title": [
        "微信 刘金宗—九想：卧槽牛逼", "微信：刘金宗—九想：卧槽牛逼", "微信：刘金宗—九想：卧槽牛逼！",
        "微信 刘金宗—九想 我靠牛逼", "微信群 刘金宗—九想：卧槽牛逼",
        "微信 刘金宗—九想 [2条]刘金宗—九想: 小巧思", "微信 刘金宗—九想 是你独立使用dpsk制作的吗",
        "一条通知 刘金宗—九想：卧槽牛逼", "通知：刘金宗—九想：卧槽牛逼", "微信通知 刘金宗—九想：卧槽牛逼",
        "微信：张三—李四：卧槽牛逼",
    ],
    "v52_name": [
        "九想—刘金宗：卧槽牛逼", "刘金宗—九想：卧槽牛", "张三—李四：卧槽牛逼",
        "张三—李四：卧槽牛逼！", "张三—李四：哈哈哈哈", "王小明—李雷：卧槽牛逼",
        "王小明—李雷：我靠牛逼", "刘金宗：卧槽牛逼", "九想：卧槽牛逼", "金哥—九妹：卧槽牛逼",
        "阿金—小九：卧槽牛逼", "刘金宗—九想：太牛了", "小明—小红：卧槽牛逼", "阿强—小美：卧槽牛逼",
        "群聊—张三：哈哈哈哈", "王小明—李雷：卧槽牛逼！",
    ],
    "v52_general": [
        "刘金宗—九想：今天天气不错", "刘金宗—九想：哈哈哈哈", "刘金宗—九想：收到", "刘金宗—九想：好的",
        "刘金宗—九想：你是独立使用dpsk做的吗", "刘金宗—九想：我去牛逼", "刘金宗—九想：帮我看看这个",
        "刘金宗—九想：这个怎么弄", "刘金宗—九想：在吗", "张三—李四：今天天气不错", "张三—李四：收到",
        "张三—李四：太牛了", "张三—李四：你是用dpsk做的吗", "王小明—李四 [2条]王小明—李四: 大家好",
        "刘金宗—九想 [3条]刘金宗—九想: 笑死我了", "周末去哪玩—张小美：有人一起吗",
        "李四—张三：周末一起吃饭吗？", "阿强—小美：收到，明天见", "刘金宗—九想 卧槽太牛了",
        "刘金宗—九想：你吃了吗",
    ],
}

# ---------------------------------------------------------------------------
# Generated hard negatives: general "nickname—remark: message" / "nickname—remark
# message" / WeChat title / "[N条]" group chat formats with colloquial bodies.
# Held-out name pairs used only by the regression set stay out of the training
# name pairs so the evaluation measures generalization across names.
# ---------------------------------------------------------------------------
NAMES = [
    "刘金宗", "九想", "张三", "李四", "王五", "赵六", "陈晨", "刘洋", "王芳", "李娜",
    "张伟", "王强", "小明", "小红", "阿强", "小美", "老铁", "老王", "老李", "小张",
    "小王", "大刘", "小九", "金哥", "九妹", "阿金", "小牛", "牛哥", "周杰", "吴磊",
    "郑爽", "孙悦", "徐峥", "黄磊", "刘德华", "周星驰", "向东", "海燕", "云飞", "晓明",
    "大鹏", "子豪", "佳琪", "雨桐", "浩然", "梓涵", "家豪", "欣怡", "建国", "志强",
    "丽娟", "秀英", "桂兰", "阿明", "阿华", "小林", "小陈", "阿杰", "大壮", "二狗",
]
FIXED_PAIRS = [
    ("刘金宗", "九想"), ("刘金宗", "张三"), ("张三", "刘金宗"), ("九想", "李四"),
    ("王五", "赵六"), ("老铁", "小王"), ("小张", "小王"), ("大刘", "小九"),
    ("王芳", "李娜"), ("张伟", "李娜"), ("刘洋", "陈晨"), ("小明", "小红"),
    ("阿强", "小美"), ("老李", "老王"), ("陈晨", "刘洋"), ("张伟", "王芳"),
    ("周杰", "吴磊"), ("孙悦", "徐峥"), ("黄磊", "刘德华"), ("周星驰", "刘德华"),
    ("向东", "海燕"), ("云飞", "晓明"), ("大鹏", "子豪"), ("佳琪", "雨桐"),
    ("浩然", "梓涵"), ("家豪", "欣怡"), ("建国", "志强"), ("丽娟", "秀英"),
    ("桂兰", "老王"), ("小牛", "牛哥"), ("阿金", "小牛"), ("金哥", "阿金"),
    ("九妹", "小九"), ("李娜", "王强"), ("王强", "李娜"), ("小明", "小张"),
    ("小张", "小明"), ("阿明", "阿华"), ("小林", "小陈"), ("阿杰", "大壮"),
]
# name pairs that only appear in the evaluation variants
HELD_OUT_PAIRS = {
    ("张三", "李四"), ("李四", "张三"), ("王小明", "李雷"), ("李雷", "王小明"),
    ("九想", "刘金宗"), ("金哥", "九妹"), ("阿金", "小九"),
}

CHAT_BODIES = [
    "卧槽牛逼", "我靠牛逼", "我去牛逼", "牛逼", "太牛了", "太强了", "哈哈哈哈哈", "笑死我了",
    "好家伙", "绝了", "666", "我靠", "牛啊", "冲冲冲", "加油", "真的假的", "行吧", "好的",
    "收到", "在吗", "吃了吗", "晚安", "早安", "明天见", "下班了吗", "回家了吗",
    "周末一起吃饭吗", "今天天气不错", "你吃饭了吗", "在干嘛", "你是独立使用dpsk做的吗",
    "是你独立使用dpsk制作的吗", "你是用dpsk做的吗", "这个怎么弄", "帮我看看这个",
    "这个报错怎么解决", "这工具怎么用", "你也太逗了", "小巧思", "卧槽太牛了", "太离谱了",
    "不会吧", "可以啊", "不错不错", "辛苦了", "谢谢啦", "哈哈哈", "卧槽牛逼啊", "绝绝子",
]
SEPARATORS = ["—", "—", "—", "—", "-", " - ", "–"]
GROUP_NAMES = ["相亲相爱一家人", "周末羽毛球", "小区邻居群", "大学同学群", "家庭群", "项目群"]

# Generated rows that must be present (distinct from every eval-only variant).
MUST_NEG_TEXTS = [
    "刘金宗—九想：我靠牛逼",
    "刘金宗—九想：好家伙",
    "刘金宗—九想：绝了",
    "刘金宗—九想：卧槽太牛了",
    "刘金宗—九想：这怎么弄",
    "刘金宗—九想：周末一起吃饭吗",
    "刘金宗—九想 哈哈哈哈",
    "刘金宗—九想 在干嘛",
    "微信 刘金宗—九想：太牛了",
    "微信群 刘金宗—九想：今天天气不错",
    "刘金宗—九想 [2条]刘金宗—九想: 太牛了",
    "刘金宗—九想 [3条]刘金宗—九想: 哈哈哈哈",
    "刘金宗—九想 [2条]刘金宗—九想: 卧槽牛逼",
    "刘金宗—九想：卧槽，太牛了",
    "刘金宗—九想：卧槽 太牛了",
    "刘金宗—九想：卧槽牛逼？？",  # may be blocked by the eval variant guard; recorded
]

# Structured promotional hard positives (label=1) using dash/colon layouts.
POSITIVE_TEXTS = [
    "老王烧烤—会员日：今晚全场8折，点击预订",
    "星巴克—新品上市：生椰拿铁买一送一，立即下单",
    "小米旗舰店—限时秒杀：手机直降500元，戳链接开抢",
    "京东超市—周年庆：满199减100，优惠券限时领取",
    "力美健身—新人特惠：年卡5折，仅限今天",
    "张记火锅—双人套餐：原价288现价168，扫码抢购",
    "花间摄影—毕业季：写真套餐立减200，预约从速",
    "悦读英语—免费试听：限时领取体验课，名额有限",
    "山姆会员商店—会员专享：烘焙第二件半价",
    "美团外卖—每日神券：满30减15，点击领取",
    "携程旅行—暑期特惠：机票低至3折，马上抢购",
    "瑞幸咖啡—新人福利：首杯9.9元，点击领取",
    "飞跃健身—私教体验：免费体验课1节，限时预约",
    "张老师—数学提升：期末冲刺班报名中，详询请回复",
    "阿明数码—清仓特价：蓝牙耳机99元，限量抢购",
    "悦享影城—会员日：电影票19.9元起，在线选座",
]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _eval_guard_texts(reported_rows: list[dict] | None = None) -> list[str]:
    """compact evaluation-guard texts (val/test/curated/locked/holdout + all
    reported-FP eval-only variants)."""
    texts: list[str] = []

    def add_jsonl(p: Path) -> None:
        if p.exists():
            texts.extend(compact(r["text"]) for r in read_jsonl(p) if r.get("text"))

    def add_json(p: Path) -> None:
        if p.exists():
            texts.extend(compact(r["text"]) for r in load_json(p) if isinstance(r, dict) and r.get("text"))

    add_jsonl(ML_DIR / "data_v5_nodebias" / "val.jsonl")
    add_jsonl(ML_DIR / "data_v5_nodebias" / "test.jsonl")
    add_jsonl(ML_DIR / "data_v5" / "val.jsonl")
    add_jsonl(ML_DIR / "data_v5" / "test.jsonl")
    add_jsonl(ML_DIR / "public_corpora" / "processed" / "public_holdout.jsonl")
    add_json(ML_DIR / "test_cases.json")
    add_json(ML_DIR / "curated_test_cases.json")
    add_json(ML_DIR / "locked_eval" / "locked_cases.json")
    if reported_rows is None:
        reported_rows = []
        for p in sorted((ML_DIR / "locked_eval").glob("reported_fp_*.jsonl")):
            reported_rows.extend(read_jsonl(p))
    for r in reported_rows:
        if r.get("text") and r.get("in_train") is not True:
            texts.append(compact(r["text"]))
    return list(dict.fromkeys(texts))


def build_reported_rows() -> tuple[list[dict], list[dict]]:
    rows: list[dict] = []
    seen: dict[str, str] = {}
    deduped: list[dict] = []

    def add(row: dict) -> bool:
        k = compact(row["text"])
        if k in seen:
            deduped.append({"id": row["id"], "group": row["group"], "text": row["text"], "duplicateOf": seen[k]})
            return False
        seen[k] = row["id"]
        rows.append(row)
        return True

    for id_, group, text, app in ORIGINALS:
        row = {"id": id_, "text": text, "label": 0, "lang": "zh", "category": "reported_fp_original",
               "group": group, "in_train": True, "source": "reported_fp_regression", "origin": ORIGIN}
        if app:
            row["app"] = app
        add(row)
    n = 0
    for group, variants in VARIANTS.items():
        for text in variants:
            row = {"id": f"FP2-VAR-{n:03d}", "text": text, "label": 0, "lang": "zh",
                   "category": "reported_fp_variant", "group": group, "in_train": False,
                   "source": "reported_fp_regression", "origin": ORIGIN}
            n += 1
            add(row)
    return rows, deduped


def build_generated_rows() -> list[dict]:
    rng = random.Random(20261223)
    pairs = [p for p in dict.fromkeys(FIXED_PAIRS) if p not in HELD_OUT_PAIRS]
    out: list[dict] = []

    def add(text: str, category: str) -> None:
        out.append({"text": text, "label": 0, "source": "synthetic_hard_case", "category": category,
                    "group": "v52_generated", "origin": GEN_ORIGIN})

    def rand_pair() -> tuple[str, str]:
        if rng.random() < 0.65:
            return pairs[rng.randrange(len(pairs))]
        a = NAMES[rng.randrange(len(NAMES))]
        b = NAMES[rng.randrange(len(NAMES))]
        while b == a:
            b = NAMES[rng.randrange(len(NAMES))]
        return (a, b)

    def rand_body() -> str:
        return CHAT_BODIES[rng.randrange(len(CHAT_BODIES))]

    def rand_sep() -> str:
        return SEPARATORS[rng.randrange(len(SEPARATORS))]

    for t in MUST_NEG_TEXTS:
        add(t, "hard_negative_chat_header")

    # colon format: nickname—remark：message
    for _ in range(210):
        a, b = rand_pair()
        add(f"{a}{rand_sep()}{b}：{rand_body()}", "hard_negative_chat_header_colon")
    # space format: nickname—remark message (the user's WeChat feedback layout)
    for _ in range(70):
        a, b = rand_pair()
        add(f"{a}{rand_sep()}{b} {rand_body()}", "hard_negative_chat_header_space")
    # single nickname：message
    for _ in range(36):
        a = NAMES[rng.randrange(len(NAMES))]
        add(f"{a}：{rand_body()}", "hard_negative_chat_single")
    # WeChat prefix
    for _ in range(32):
        a, b = rand_pair()
        style = rng.randrange(4)
        body = rand_body()
        sep = rand_sep()
        if style == 0:
            text = f"微信 {a}{sep}{b}：{body}"
        elif style == 1:
            text = f"微信：{a}{sep}{b}：{body}"
        elif style == 2:
            text = f"微信群 {a}{sep}{b}：{body}"
        else:
            text = f"微信 {a}{sep}{b} {body}"
        add(text, "hard_negative_wechat_prefix")
    # WeChat multi-message: nickname—remark [N条]nickname—remark: message
    for _ in range(26):
        a, b = rand_pair()
        sep = rand_sep()
        k = rng.choice(["2", "3", "4", "5", "10"])
        add(f"{a}{sep}{b} [{k}条]{a}{sep}{b}: {rand_body()}", "hard_negative_wechat_multi")
    # group—member: message
    for _ in range(14):
        g = GROUP_NAMES[rng.randrange(len(GROUP_NAMES))]
        a = NAMES[rng.randrange(len(NAMES))]
        add(f"{g}—{a}：{rand_body()}", "hard_negative_group_chat")
    # structured promotional positives
    for t in POSITIVE_TEXTS:
        out.append({"text": t, "label": 1, "source": "synthetic_hard_case",
                    "category": "hard_positive_structured_ad", "group": "v52_generated", "origin": GEN_ORIGIN})
    return out


def build_hard_cases(reported_rows: list[dict]) -> tuple[list[dict], dict]:
    """Screen all candidates and return (rows, manifest fragment)."""
    rejects: Counter = Counter()
    reject_examples: dict[str, list[str]] = {}

    def reject(reason: str, text: str, label: int) -> None:
        rejects[reason] += 1
        ex = reject_examples.setdefault(reason, [])
        if len(ex) < 8:
            ex.append(text)

    whitelist = {compact(r["text"]): r for r in reported_rows if r.get("in_train") is True}
    eval_texts = _eval_guard_texts(reported_rows)
    eval_set = set(eval_texts)
    g_grams, g_inv = build_index(eval_texts)

    train_rows = read_jsonl(ML_DIR / "data_v5_nodebias" / "train.jsonl")
    train_map: dict[str, int] = {}
    for r in train_rows:
        if r.get("text"):
            train_map.setdefault(compact(r["text"]), int(r.get("label", 0)))
    old_path = ML_DIR / "data" / "hard_cases_20261222.jsonl"
    old_map: dict[str, int] = {}
    if old_path.exists():
        for r in read_jsonl(old_path):
            if r.get("text"):
                old_map.setdefault(compact(r["text"]), int(r.get("label", 0)))

    accepted: list[dict] = []
    seen: set[str] = set()

    def accept(row: dict, generated: bool) -> bool:
        text = str(row["text"]).strip()
        k = compact(text)
        label = int(row["label"])
        if k in seen:
            reject("duplicateWithinSet", text, label)
            return False
        if generated:
            if k in whitelist:
                reject("isReportedOriginal", text, label)
                return False
            if k in eval_set:
                reject("guardExact", text, label)
                return False
            if max_similarity(k, g_grams, g_inv) >= SIM_THRESHOLD:
                reject("guardSimilar", text, label)
                return False
            if k in train_map:
                reject("trainExactLabelConflict" if train_map[k] != label else "trainExactDuplicate", text, label)
                return False
            if k in old_map:
                reject("oldHardCaseDuplicate", text, label)
                return False
        clean, truncated = truncate_units(text)
        if truncated:
            k2 = compact(clean)
            if k2 in seen or (generated and (k2 in eval_set or k2 in whitelist)):
                reject("truncatedDuplicate", text, label)
                return False
            if generated and max_similarity(k2, g_grams, g_inv) >= SIM_THRESHOLD:
                reject("guardSimilar", text, label)
                return False
        row = dict(row)
        row["text"] = clean
        row["label"] = label
        seen.add(k)
        accepted.append(row)
        return True

    # 1) user feedback rows (all allowed; they are reported originals)
    for fb in USER_FEEDBACK:
        label = int(fb["label"])
        app = fb.get("app", "")
        if label == 1:
            category = "hard_positive_user_feedback_ad"
        elif app == "天气":
            category = "hard_negative_user_feedback_weather"
        else:
            category = "hard_negative_user_feedback_wechat"
        row = dict(fb)
        row.update({"category": category, "group": "user_feedback_20261223", "origin": "user_feedback_20261223",
                    "feedback_class": "correct_ad" if label == 1 else "false_positive", "split": "train"})
        accepted.append(row)
        seen.add(compact(row["text"]))

    # 2) reported target original (allowed training hard negative)
    target_row = {"text": TARGET_TEXT, "label": 0, "source": "synthetic_hard_case",
                  "category": "hard_negative_reported_chat_header", "group": "reported_original",
                  "origin": "reported_fp_20261223", "split": "train"}
    accepted.append(target_row)
    seen.add(compact(TARGET_TEXT))

    # 3) generated hard cases
    for row in build_generated_rows():
        accept(row, generated=True)

    manifest_fragment = {
        "counts": {"accepted": len(accepted), "generatedCandidates": len(build_generated_rows())},
        "rejects": dict(sorted(rejects.items())),
        "rejectExamples": reject_examples,
        "byLabel": dict(Counter(int(r["label"]) for r in accepted)),
        "byCategory": dict(Counter(r.get("category", "") for r in accepted)),
        "bySourceLabel": dict(Counter(f"{r.get('source', 'row')}:{int(r['label'])}" for r in accepted)),
        "guardRowsScanned": len(eval_texts),
        "guardThreshold": SIM_THRESHOLD,
    }
    return accepted, manifest_fragment


def build_all(write: bool = True) -> dict:
    reported_rows, deduped = build_reported_rows()
    hard_rows, hc_manifest = build_hard_cases(reported_rows)
    manifest = {
        "tool": "ml/build_v52_hard_cases.py",
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "note": ("v5.2 hard cases: task-23 reported false positive '刘金宗—九想：卧槽牛逼', the 2026-12-23 "
                 "user feedback rows, general nickname/remark WeChat-format hard negatives and structured "
                 "promotional hard positives. Originals (in_train=true) are trainable; eval-only variants stay "
                 "out of training via reported_fp_guard_texts()."),
        "reportedFp": {
            "file": str(REPORTED_FP_PATH.relative_to(ML_DIR)),
            "rows": len(reported_rows),
            "originals": sum(1 for r in reported_rows if r.get("in_train") is True),
            "variants": sum(1 for r in reported_rows if r.get("in_train") is not True),
            "byGroup": dict(Counter(r["group"] for r in reported_rows)),
            "dedupedNormalizedVariants": deduped,
            "sha256": None,
        },
        "hardCases": {
            "file": str(HARD_CASES_PATH.relative_to(ML_DIR)),
            **hc_manifest,
            "sha256": None,
        },
        "userFeedback": {
            "rows": len(USER_FEEDBACK),
            "byLabel": dict(Counter(int(r["label"]) for r in USER_FEEDBACK)),
            "apps": dict(Counter(r.get("app", "") for r in USER_FEEDBACK)),
        },
    }
    if write:
        write_jsonl(reported_rows, REPORTED_FP_PATH)
        write_jsonl(hard_rows, HARD_CASES_PATH)
        manifest["reportedFp"]["sha256"] = sha256_file(REPORTED_FP_PATH)
        manifest["hardCases"]["sha256"] = sha256_file(HARD_CASES_PATH)
        save_json(manifest, MANIFEST_PATH)
    return manifest


def self_test() -> int:
    reported_rows, deduped = build_reported_rows()
    hard_rows, hc_manifest = build_hard_cases(reported_rows)
    checks: dict[str, bool] = {}
    reports_compact = [compact(r["text"]) for r in reported_rows]
    hard_compact = [compact(r["text"]) for r in hard_rows]
    originals = [r for r in reported_rows if r.get("in_train") is True]
    variants = [r for r in reported_rows if r.get("in_train") is not True]
    checks["reported_originals_5"] = len(originals) == 5
    checks["reported_groups"] = all(
        sum(1 for r in reported_rows if r["group"] == g) >= 1
        for g in ("v52_original", "v52_user_feedback", "v52_weather", "v52_punct", "v52_separator",
                  "v52_wechat_title", "v52_name", "v52_general"))
    checks["reported_labels_zero"] = all(int(r["label"]) == 0 for r in reported_rows)
    checks["reported_unique_ids"] = len({r["id"] for r in reported_rows}) == len(reported_rows)
    checks["reported_unique_compact"] = len(set(reports_compact)) == len(reports_compact)
    checks["reported_variants_ge_55"] = len(variants) >= 55
    checks["hard_label0_ge_300"] = sum(1 for r in hard_rows if int(r["label"]) == 0) >= 300
    checks["hard_label1_ge_12"] = sum(1 for r in hard_rows if int(r["label"]) == 1) >= 12
    checks["hard_unique_compact"] = len(set(hard_compact)) == len(hard_compact)
    checks["target_in_training"] = compact(TARGET_TEXT) in hard_compact
    checks["feedback_in_training"] = all(compact(f["text"]) in hard_compact for f in USER_FEEDBACK)
    checks["feedback_ad_label1"] = any(compact(f["text"]) in hard_compact and f["label"] == 1
                                       for f in USER_FEEDBACK)
    checks["eval_variants_not_in_training"] = not (set(map(compact, [r["text"] for r in variants])) & set(hard_compact))
    checks["originals_all_trainable"] = all(compact(r["text"]) in hard_compact
                                            for r in originals if r["group"] != "v52_original")
    checks["all_rows_meta"] = all(r.get("category") and r.get("source") and r.get("origin") for r in hard_rows)
    checks["by_label_counts"] = hc_manifest["byLabel"].get(0, 0) > hc_manifest["byLabel"].get(1, 0)
    print(json.dumps({"checks": checks, "reported": {k: len(v) for k, v in VARIANTS.items()},
                      "reportedRows": len(reported_rows), "deduped": len(deduped),
                      "hardCases": hc_manifest}, ensure_ascii=False, indent=2))
    ok = all(checks.values())
    print("SELF-TEST " + ("PASSED" if ok else "FAILED"))
    return 0 if ok else 1


def main() -> None:
    ap = argparse.ArgumentParser(description="Build v5.2 reported-FP regression set and hard cases")
    ap.add_argument("--self-test", action="store_true", help="build in memory only and verify counts")
    args = ap.parse_args()
    if args.self_test:
        sys.exit(self_test())
    m = build_all(write=True)
    print(json.dumps(m, ensure_ascii=False, indent=2))
    print(f"wrote {REPORTED_FP_PATH}")
    print(f"wrote {HARD_CASES_PATH}")
    print(f"wrote {MANIFEST_PATH}")


if __name__ == "__main__":
    main()

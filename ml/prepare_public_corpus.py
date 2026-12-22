r"""Clean and split the public corpora for ADeona v5.

Pipeline (deterministic, seed=20241221):
  raw files (fetch_public_corpora.py)
    -> text cleanup (HTML unescape, whitespace collapse, NFKC only for matching)
    -> language / style filters (UCI: English SMS; FredZhang7: short, common-char
       Simplified Chinese notification-like rows; ambiguous rows dropped)
    -> exact dedup on normalized text (UCI wins on collisions)
    -> near-duplicate groups keyed by (source, label, leading tokens/chars)
    -> group-level stratified 80/10/10 split per (source, label)
    -> leakage guards (4-gram Jaccard on lower-cased, whitespace-free NFKC text):
         * train/val rows must stay < 0.55 vs curated test (275) and locked eval
         * holdout rows must stay < 0.55 vs public train+val, curated and locked
  -> public_corpora/processed/{public_train,public_val,public_holdout}.jsonl
     + manifest.json (counts, hashes, drops, license references)

The 4-gram similarity helpers are shared with generate_dataset.py so every
script in the pipeline uses the same definition.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import random
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from common import DATA_DIR, ML_DIR, SEED, load_json, normalize_text, save_json, write_jsonl
from generate_dataset import SIM_THRESHOLD, build_index, char_ngrams, compact, max_similarity

CORPORA_DIR = ML_DIR / "public_corpora"
RAW_DIR = CORPORA_DIR / "raw"
OUT_DIR = CORPORA_DIR / "processed"
LOCKED_PATH = ML_DIR / "locked_eval" / "locked_cases.json"
CURATED_PATH = ML_DIR / "test_cases.json"

LICENSES = {
    "uci_sms_spam": {"license": "CC BY 4.0", "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
                     "datasetUrl": "https://archive.ics.uci.edu/dataset/228/sms+spam+collection",
                     "doi": "10.24432/C5CC84", "authors": "Almeida, T. & Hidalgo, J. (2011)"},
    "fredzhang7_all_scam_spam": {"license": "Apache-2.0", "licenseUrl": "https://www.apache.org/licenses/LICENSE-2.0",
                                 "datasetUrl": "https://huggingface.co/datasets/FredZhang7/all-scam-spam"},
}

SPLIT_FRACTIONS = {"train": 0.80, "val": 0.10, "holdout": 0.10}

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
KANA_HANGUL_RE = re.compile(r"[\u3040-\u30ff\uac00-\ud7af]")
LATIN_RE = re.compile(r"[A-Za-z]")
WS_RE = re.compile(r"\s+")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

# FredZhang7 label-1 stratification (precedence order).
KIND_RULES: list[tuple[str, re.Pattern]] = [
    ("scam_phishing", re.compile(
        r"银行|账户|帐户|信用卡|密码|黑客|中病毒|安全软件|被盗|异常交易|登录|个人信息|限制|冻结|安全|"
        r"点击链接|确认收货|立即下载|扫码|添加微信|验证码|身份")),
    ("prize_or_lottery", re.compile(r"中奖|大奖|兑奖|彩票|幸运用户|抽奖|奖品|礼品|赠品|获奖|得主|领取门票|免费旅行套餐")),
    ("finance_or_income", re.compile(r"投资|回报|收益|赚钱|收入|股票|利润|高额|理财|贷款|兼职|财富|资金")),
    ("solicitation", re.compile(r"招聘|职位|高薪|工作机会|合作伙伴|业务拓展|寻找合作|加入我们的团队|加盟|面试|联系")),
    ("product_or_service_promo", re.compile(
        r"优惠|折扣|折|特价|免费|限时|抢购|会员|福利|选购|购物|购买|产品|商品|商店|旅游|套餐|狂欢|秒杀|立减|赠|体验|"
        r"新品|发布|样品|包邮|清仓|特惠|低价|活动|试用|促销")),
]
LURE_RE = re.compile(r"点击|链接|登录|验证|领取|优惠|折|免费|中奖|退订|回复|抽奖|礼品|下载|添加|咨询|扫码|立减")
TXN_RE = re.compile(r"到期|账单|余额|已到达|已到站|派件|快递|缴费|续费|电费|水费|支付|上限|通信畅通")
FRED_HAM_PROMO_RE = re.compile(
    r"优惠|折扣|特价|特惠|免费|中奖|赚钱|低价|抢购|限时|领取|抽奖|赠|红包|促销|最后机会|福利|投资|贷款|办卡|立减|试用|包邮")


def clean_raw_text(raw: str) -> str:
    t = html.unescape(str(raw))
    t = t.replace("\u00a0", " ").replace("\ufeff", "")
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", t)
    t = WS_RE.sub(" ", t).strip()
    return t


def load_common_cjk_chars() -> set[str]:
    """Chinese characters frequently seen in our synthetic notification corpus.

    Rows dominated by rare/obscure characters (mojibake-like gibberish in the
    FredZhang7 Chinese column) are dropped by the caller.
    """
    freq = Counter()
    for name in ("train.jsonl", "val.jsonl", "test.jsonl"):
        p = DATA_DIR / name
        if not p.exists():
            continue
        with open(p, encoding="utf-8") as f:
            import json
            for line in f:
                row = json.loads(line)
                freq.update(CJK_RE.findall(row["text"]))
    return {ch for ch, n in freq.items() if n >= 5}


def clean_uci(path: Path, max_chars: int) -> tuple[list[dict], Counter]:
    rows: list[dict] = []
    drops: Counter = Counter()
    seen: set[str] = set()
    text = path.read_text(encoding="utf-8", errors="replace")
    for line_no, line in enumerate(text.splitlines(), 1):
        if "\t" not in line:
            drops["malformed"] += 1
            continue
        label_raw, msg = line.split("\t", 1)
        label_raw = label_raw.strip().lower()
        if label_raw not in ("ham", "spam"):
            drops["bad_label"] += 1
            continue
        t = clean_raw_text(msg)
        if len(t) < 4:
            drops["too_short"] += 1
            continue
        if len(t) > max_chars:
            drops["too_long"] += 1
            continue
        if CJK_RE.search(t) or KANA_HANGUL_RE.search(t):
            drops["not_english"] += 1
            continue
        if EMAIL_RE.search(t):
            drops["has_email"] += 1
            continue
        if re.search(r"^\s*(subject|re|fwd)\s*:", t, re.IGNORECASE):
            drops["email_header"] += 1
            continue
        latin = len(LATIN_RE.findall(t))
        if latin < max(3, int(0.5 * len(t))):
            drops["not_english"] += 1
            continue
        key = compact(t)
        if not key or key in seen:
            drops["duplicate"] += 1
            continue
        seen.add(key)
        label = 0 if label_raw == "ham" else 1
        kind = classify_uci_spam(t) if label == 1 else "normal"
        rows.append({
            "text": t,
            "label": label,
            "category": "public_uci_sms",
            "family": f"public__uci_sms__{kind}",
            "template_id": f"uci:{line_no}",
            "source": "uci_sms_spam",
            "kind": kind,
        })
    return rows, drops


def classify_uci_spam(t: str) -> str:
    s = t.lower()
    if re.search(r"\b(?:sex|sexy|xxx|nude|escort|horny|dating|adult|girls|sluts?|fuck|porn|babes?|milf)\b", s):
        return "adult"
    if re.search(r"\b(?:loan|loans|credit|debt|mortgage|finance|insurance|investment|stock|pension|consolidat\w*|cash|prize|prizes|winner|won|win|award|claim|reward|voucher|guaranteed)\b|£|\bgbp\b", s):
        return "prize_or_finance"
    if re.search(r"\b(?:offer|discount|free|trial|sale|order|ringtone|ringtones|mobile|phone|txt|text|call|chat|club|subscription|membership|delivery|booking|service)\b", s):
        return "product_or_service_promo"
    return "other_spam"


def clean_fredzhang(path: Path, max_chars: int, common_chars: set[str]) -> tuple[list[dict], Counter]:
    rows: list[dict] = []
    drops: Counter = Counter()
    seen: set[str] = set()
    csv.field_size_limit(10 ** 7)
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        if [h.strip() for h in header[:2]] != ["text", "is_spam"]:
            raise SystemExit(f"unexpected CSV header: {header[:3]}")
        for idx, row in enumerate(reader, 1):
            if len(row) < 2:
                drops["malformed"] += 1
                continue
            raw_label = row[1].strip()
            if raw_label not in ("0", "1"):
                drops["bad_label"] += 1
                continue
            label = int(raw_label)
            t = clean_raw_text(row[0])
            if len(t) < 2:
                drops["too_short"] += 1
                continue
            if len(t) > max_chars:
                drops["too_long"] += 1
                continue
            if KANA_HANGUL_RE.search(t):
                drops["kana_or_hangul"] += 1
                continue
            cjk = CJK_RE.findall(t)
            if len(cjk) < 2:
                drops["not_chinese"] += 1
                continue
            latin = len(LATIN_RE.findall(t))
            if len(cjk) < 0.5 * latin:
                drops["not_chinese"] += 1
                continue
            if not common_chars:
                pass  # synthetic corpus not built yet -> skip the gibberish filter
            elif sum(1 for c in cjk if c in common_chars) / len(cjk) < 0.8:
                drops["rare_char_gibberish"] += 1
                continue
            if EMAIL_RE.search(t) or re.search(r"https?://|www\.", t, re.IGNORECASE):
                drops["has_link_or_email"] += 1
                continue
            if label == 0 and FRED_HAM_PROMO_RE.search(t):
                drops["label0_with_promo_cue"] += 1
                continue
            if label == 1:
                if TXN_RE.search(t) and not LURE_RE.search(t):
                    drops["ambiguous_transactional"] += 1
                    continue
                kind = "uncertain_spam"
                for name, rx in KIND_RULES:
                    if rx.search(t):
                        kind = name
                        break
                if kind == "uncertain_spam":
                    drops["uncertain_spam"] += 1
                    continue
            else:
                kind = "normal"
            key = compact(t)
            if not key or key in seen:
                drops["duplicate"] += 1
                continue
            seen.add(key)
            rows.append({
                "text": t,
                "label": label,
                "category": "public_fredzhang_zh",
                "family": f"public__fredzhang_zh__{kind}",
                "template_id": f"fredzhang:{idx}",
                "source": "fredzhang7_all_scam_spam",
                "kind": kind,
            })
    return rows, drops


def group_key(row: dict) -> str:
    norm = normalize_text(row["text"])
    if row["source"] == "uci_sms_spam":
        words = re.findall(r"[a-z0-9]+", norm)
        return " ".join(words[:4]) if words else norm[:16]
    return "".join(norm.split())[:10]


def stratified_group_split(rows: list[dict], seed: int) -> dict[str, list[dict]]:
    """Group-level 80/10/10 split, stratified by (source, label)."""
    strata: dict[tuple[str, int], dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        strata[(r["source"], int(r["label"]))][group_key(r)].append(r)
    out: dict[str, list[dict]] = {"train": [], "val": [], "holdout": []}
    for (source, label), groups in sorted(strata.items()):
        gids = sorted(groups.keys())
        rng = random.Random(seed + (sum(ord(c) for c in f"{source}:{label}") * 7919))
        rng.shuffle(gids)
        total = sum(len(groups[g]) for g in gids)
        want_h = round(total * SPLIT_FRACTIONS["holdout"])
        want_v = round(total * SPLIT_FRACTIONS["val"])
        # Tiny strata: keep at least one group for holdout/val when enough groups exist.
        if total >= 12 and len(gids) >= 3:
            want_h = max(1, want_h)
            want_v = max(1, want_v)
        assigned = {"holdout": 0, "val": 0}
        for g in gids:
            members = groups[g]
            if assigned["holdout"] < want_h and total - assigned["holdout"] - len(members) >= 1:
                split = "holdout"
            elif assigned["val"] < want_v and total - assigned["holdout"] - assigned["val"] - len(members) >= 1:
                split = "val"
            else:
                split = "train"
            if split in assigned:
                assigned[split] += len(members)
            for m in members:
                out[split].append(m)
    for split in out:
        out[split].sort(key=lambda r: (r["source"], r["template_id"]))
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def split_summary(rows: list[dict]) -> dict:
    return {
        "total": len(rows),
        "byLabel": dict(sorted(Counter("ad" if r["label"] == 1 else "normal" for r in rows).items())),
        "byKind": dict(sorted(Counter(r["kind"] for r in rows).items())),
        "bySource": dict(sorted(Counter(r["source"] for r in rows).items())),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--max-chars", type=int, default=160)
    ap.add_argument("--sim-threshold", type=float, default=SIM_THRESHOLD)
    args = ap.parse_args()
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    uci_path = RAW_DIR / "uci_sms" / "SMSSpamCollection"
    fred_path = RAW_DIR / "fredzhang7_all_scam_spam" / "junkmail_dataset.csv"
    for p in (uci_path, fred_path):
        if not p.exists():
            raise SystemExit(f"missing raw corpus file {p}; run fetch_public_corpora.py first")

    common_chars = load_common_cjk_chars()
    uci_rows, uci_drops = clean_uci(uci_path, args.max_chars)
    fred_rows, fred_drops = clean_fredzhang(fred_path, args.max_chars, common_chars)

    # exact dedup across sources (UCI first, deterministic order)
    seen: set[str] = set()
    merged: list[dict] = []
    cross_dropped = 0
    for r in uci_rows + fred_rows:
        key = compact(r["text"])
        if key in seen:
            cross_dropped += 1
            continue
        seen.add(key)
        merged.append(r)

    splits = stratified_group_split(merged, args.seed)

    # ---------------- guards ----------------
    curated = load_json(CURATED_PATH) if CURATED_PATH.exists() else []
    locked = load_json(LOCKED_PATH) if LOCKED_PATH.exists() else []
    curated_keys = {compact(r["text"]) for r in curated}
    locked_keys = {compact(r["text"]) for r in locked}
    g_curated = build_index([compact(r["text"]) for r in curated])
    g_locked = build_index([compact(r["text"]) for r in locked])

    def near(keys, index):
        return max_similarity(keys, index[0], index[1])

    guard_stats = Counter()
    # 1) train/val rows must not be near-duplicates of curated or locked eval sets
    for split in ("train", "val"):
        kept = []
        for r in splits[split]:
            k = compact(r["text"])
            if k in curated_keys:
                guard_stats[f"{split}_drop_exact_curated"] += 1
                continue
            if k in locked_keys:
                guard_stats[f"{split}_drop_exact_locked"] += 1
                continue
            if curated and near(k, g_curated) >= args.sim_threshold:
                guard_stats[f"{split}_drop_similar_curated"] += 1
                continue
            if locked and near(k, g_locked) >= args.sim_threshold:
                guard_stats[f"{split}_drop_similar_locked"] += 1
                continue
            kept.append(r)
        splits[split] = kept

    # 2) holdout rows must not be near-duplicates of public train+val, curated, locked
    g_pub = build_index([compact(r["text"]) for r in splits["train"] + splits["val"]])
    kept_h = []
    for r in splits["holdout"]:
        k = compact(r["text"])
        if k in curated_keys:
            guard_stats["holdout_drop_exact_curated"] += 1
            continue
        if k in locked_keys:
            guard_stats["holdout_drop_exact_locked"] += 1
            continue
        if g_pub[0] and near(k, g_pub) >= args.sim_threshold:
            guard_stats["holdout_drop_similar_public_trainval"] += 1
            continue
        if curated and near(k, g_curated) >= args.sim_threshold:
            guard_stats["holdout_drop_similar_curated"] += 1
            continue
        if locked and near(k, g_locked) >= args.sim_threshold:
            guard_stats["holdout_drop_similar_locked"] += 1
            continue
        kept_h.append(r)
    splits["holdout"] = kept_h

    # ---------------- write files ----------------
    files_meta = {}
    for split in ("train", "val", "holdout"):
        for r in splits[split]:
            r["split"] = split
        p = OUT_DIR / f"public_{split}.jsonl"
        write_jsonl(splits[split], p)
        files_meta[p.name] = {"rows": len(splits[split]), "sha256": sha256_file(p), "bytes": p.stat().st_size}

    per_source = {}
    for src in ("uci_sms_spam", "fredzhang7_all_scam_spam"):
        per_source[src] = {
            **LICENSES[src],
            "cleaned": len([r for r in merged if r["source"] == src]),
            "groups": len({group_key(r) for r in merged if r["source"] == src}),
            "split": {s: split_summary([r for r in splits[s] if r["source"] == src]) for s in ("train", "val", "holdout")},
        }

    manifest = {
        "schema": "adeona.public_corpora.manifest.v1",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": {
            "seed": args.seed,
            "maxChars": args.max_chars,
            "splitFractions": SPLIT_FRACTIONS,
            "splitUnit": "near-duplicate group: UCI = first 4 normalized word tokens; FredZhang7 = first 10 normalized non-space chars; stratified by (source,label)",
            "nearDupMetric": "char 4-gram Jaccard on NFKC-lowercased whitespace-free text",
            "nearDupThreshold": args.sim_threshold,
        },
        "raw": {
            "uci_sms_spam": {
                "file": "uci_sms/SMSSpamCollection",
                "sha256": sha256_file(uci_path),
                "rowsRaw": sum(1 for _ in open(uci_path, encoding="utf-8", errors="replace")),
                "drops": dict(sorted(uci_drops.items())),
            },
            "fredzhang7_all_scam_spam": {
                "file": "fredzhang7_all_scam_spam/junkmail_dataset.csv",
                "drops": dict(sorted(fred_drops.items())),
                "commonCjkCharSetSize": len(common_chars),
            },
        },
        "crossSourceExactDuplicatesDropped": cross_dropped,
        "sources": per_source,
        "guard": {
            "curatedTestCount": len(curated),
            "lockedEvalCount": len(locked) if locked else None,
            "lockedEvalPath": str(LOCKED_PATH.relative_to(ML_DIR)) if locked else None,
            "drops": dict(sorted(guard_stats.items())),
        },
        "splits": {s: split_summary(splits[s]) for s in ("train", "val", "holdout")},
        "files": files_meta,
        "notes": [
            "Text stored in jsonl is the cleaned raw message; the model tokenizer applies the contract normalization at train/eval time.",
            "Public corpus rows carry source/kind so evaluation reports can be stratified per source and per spam kind.",
            "The holdout split is locked: it is only used for evaluation and is never mixed into training data.",
        ],
    }
    save_json(manifest, OUT_DIR / "manifest.json")
    print(f"public corpus: merged={len(merged)}  splits=" +
          " ".join(f"{s}={len(splits[s])}" for s in ("train", "val", "holdout")))
    for src in per_source:
        print(f"  {src}: cleaned={per_source[src]['cleaned']}  drops={manifest['raw'][src]['drops']}")
    print(f"  guard drops={manifest['guard']['drops']}  lockedEvalCount={manifest['guard']['lockedEvalCount']}")
    print(f"  train kinds={manifest['splits']['train']['byKind']}  ad/normal={manifest['splits']['train']['byLabel']}")
    print(f"  holdout kinds={manifest['splits']['holdout']['byKind']}  ad/normal={manifest['splits']['holdout']['byLabel']}")
    print(f"done in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()

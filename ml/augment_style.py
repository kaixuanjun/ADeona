#!/usr/bin/env python3
"""Style-debiasing augmentation for the v5 training corpus (training rows only).

The synthetic ad families almost always carry a `【brand】` prefix, a `回T退订`
footer and/or a trailing CTA, while real notification ads are often plain
promotional statements.  A model trained only on the marked style can key on
those surface markers and under-detect plain phrasings.

This script appends **de-styled copies** of synthetic ad training rows:

  - drop the leading `【brand】` / `Brand:` prefix (probabilistic)
  - drop the trailing `回T退订`-style footer (probabilistic)
  - drop a trailing URL and/or trailing CTA clause (probabilistic)
  - reject the result unless a promotional cue still remains (label stays 1)

Only train rows are augmented.  val/test/curated/locked/public_holdout are
never modified, and every augmented row is screened with the same exact +
4-gram Jaccard (< SIM_THRESHOLD) rule against all held-out sets before it is
accepted.
"""
from __future__ import annotations

import argparse
import random
import re
from collections import Counter
from pathlib import Path

from common import ML_DIR, SEED, load_json, read_jsonl, write_jsonl
from generate_dataset import SIM_THRESHOLD, build_index, compact, max_similarity

BENCHMARK_DIR = ML_DIR / "data_v5"
CURATED_PATH = ML_DIR / "curated_test_cases.json"
LOCKED_PATH = ML_DIR / "locked_eval" / "locked_cases.json"
PUBLIC_DIR = ML_DIR / "public_corpora" / "processed"

BRACKET_RE = re.compile(r"^\s*【[^】]{1,16}】\s*")
EN_BRAND_RE = re.compile(r"^\s*[A-Za-z][A-Za-z0-9&'.\- ]{1,24}[:：]\s*")
CJK_COLON_RE = re.compile(r"^\s*[\u4e00-\u9fffA-Za-z0-9·]{1,10}[:：]\s*")


def _brand_prefixes() -> list[str]:
    try:
        from template_bank import VERTICALS
    except Exception:  # pragma: no cover - optional
        return []
    names: set[str] = set()
    for v in VERTICALS.values():
        for b in v.get("brands", []) or []:
            names.add(b)
        for b in v.get("brands_en", []) or []:
            names.add(b)
    return sorted(names, key=len, reverse=True)


_BRAND_PREFIXES = _brand_prefixes()


def _strip_brand_lead(t: str) -> str | None:
    for b in _BRAND_PREFIXES:
        if t.startswith(b):
            rest = t[len(b):]
            if rest[:1] in (" ", "：", ":", "，", ","):
                out = rest.lstrip(" ：:，,").strip()
                if len(out) >= 8:
                    return out
    return None
SIGNOFF_RE = re.compile(
    r"[\s，,。.!！;；]*"
    r"(?:回\s*[TtNnRr]\s*[Dd]?\s*退订|退订\s*回\s*[TtNnRr]\s*[Dd]?|回复?\s*[TtNnRr]\s*[Dd]?\s*退订|"
    r"拒收请回复\s*[RrNnTt]?|回复?\s*[TtRr]\s*退订|回\s*[Nn]\s*退订|回复?\s*[TtRr]\s*[Dd]?|退订)"
    r"[。.!！\s]*$",
    re.IGNORECASE,
)
URL_TAIL_RE = re.compile(r"[，,。.!！;；\s]*(?:https?://\S+|www\.\S+|<url>)[。.!！\s]*$")
SEG_SPLIT_RE = re.compile(r"([，,。.!！;；\n])")
CTA_RE = re.compile(
    r"(点击|戳|回复|立即|马上|抢|下单|领取|预约|报名|去看看|去逛逛|进店|点此|参与|前往|查看|查收|逛逛|打开|"
    r"领券|领红包|抽奖|下单立减|"
    r"\b(?:buy|shop|order|book|claim|get|join|sign up|upgrade|redeem|watch|learn more|apply|subscribe|download|"
    r"start|try|grab|use code|check out|call|visit|reply|tap|shop now|view|see why|discover|explore|save|enjoy|"
    r"don't miss|don’t miss|hurry|register|reserve)\b)",
    re.IGNORECASE,
)
PROMO_RE = re.compile(
    r"(折|减|券|降|送|免费|特价|直降|立减|低至|限时|截止|元|价|福利|会员|积分|秒杀|抢|购|体验|课|名额|直播|"
    r"到账|领|预约|折扣|优惠|礼|新品|上新|包邮|返|赠|补|省|划算|半价|买一送一|活动|专场|特卖|大促|"
    r"尝鲜|周年|开业|新品|现金|红包|返现|换新|试听|"
    r"\boff\b|\bsale\b|\bfree\b|\bdiscount|\bdeal\b|%|\bsave\b|\bpoints?\b|\btrial\b|\bmembers?\b|\bgift\b|"
    r"\boffer\b|\$\s?\d|\bonly\b|\btoday\b|\bweekend\b|\bexpires?\b|\breward|\bprize|\bwin\b|\bcoupon\b|"
    r"\bsubscription\b|\bpremium\b|\bplan\b|\bupgrade\b|\bexclusive\b|\bnew\b|\breward\b)",
    re.IGNORECASE,
)


def _split_segments(text: str) -> list[str]:
    """Split into alternating [seg, delim, seg, ...] pieces (delims kept)."""
    return SEG_SPLIT_RE.split(text)


def _join_segments(parts: list[str]) -> str:
    return "".join(parts).strip()


def _strip_trailing_cta(text: str, rng: random.Random, max_drop: int = 2) -> tuple[str, bool]:
    """Drop up to max_drop trailing clause(s) that look like a CTA."""
    parts = _split_segments(text)
    changed = False
    drops = 0
    while drops < max_drop:
        # find last non-empty segment (ignore trailing delimiters)
        idx = len(parts) - 1
        while idx >= 0 and parts[idx].strip() == "" or (idx >= 0 and parts[idx] in "，,。.!！;；\n"):
            idx -= 1
        if idx < 1:
            break
        seg = parts[idx].strip()
        # keep at least one remaining content segment before this one
        earlier = [p for p in parts[:idx] if p.strip() and p not in "，,。.!！;；\n"]
        if not earlier:
            break
        if CTA_RE.search(seg) and len(seg) <= 40:
            # cut from the delimiter before idx (parts[idx-1] is a delimiter normally)
            cut = idx - 1 if idx - 1 >= 0 else idx
            # if the piece before is not a delimiter, cut at idx itself
            if parts[cut] not in "，,。.!！;；\n":
                cut = idx
            parts = parts[:cut]
            changed = True
            drops += 1
        else:
            break
    out = _join_segments(parts)
    out = re.sub(r"[，,;；]+$", "", out).strip()
    return out, changed


def debias_ad(text: str, rng: random.Random) -> tuple[str | None, dict]:
    """Return a de-styled copy of an ad text, or None if nothing valid remains."""
    orig = text
    t = text.strip()
    flags = []
    m = BRACKET_RE.match(t)
    if m and rng.random() < 0.65:
        t = t[m.end():].lstrip()
        flags.append("bracket")
    if rng.random() < 0.6:
        t2 = _strip_brand_lead(t)
        if t2:
            t = t2
            flags.append("brand_lead")
    m = EN_BRAND_RE.match(t)
    if m and rng.random() < 0.65:
        t = t[m.end():].lstrip()
        flags.append("en_brand")
    m = CJK_COLON_RE.match(t)
    if m and len(t[m.end():].strip()) >= 8 and rng.random() < 0.55:
        t = t[m.end():].lstrip()
        flags.append("cjk_colon")
    if SIGNOFF_RE.search(t) and rng.random() < 0.75:
        t2 = SIGNOFF_RE.sub("", t).strip()
        if t2:
            t = t2
            flags.append("signoff")
    if URL_TAIL_RE.search(t) and rng.random() < 0.55:
        t2 = URL_TAIL_RE.sub("", t).strip()
        if t2:
            t = t2
            flags.append("url")
    if rng.random() < 0.6:
        t2, ch = _strip_trailing_cta(t, rng)
        if ch and len(t2) >= 8:
            t = t2
            flags.append("cta")
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^[，,。.!！;；\s]+", "", t)
    if t == orig.strip() or len(t) < 8 or len(t) > 150:
        return None, {"flags": flags, "reason": "unchanged_or_len"}
    if not PROMO_RE.search(t):
        return None, {"flags": flags, "reason": "no_promo_cue"}
    return t, {"flags": flags}


def style_stats(rows: list[dict]) -> dict:
    ads = [r for r in rows if r["label"] == 1]
    n = max(1, len(ads))

    def frac(pats: list[str]) -> float:
        return round(sum(any(re.search(p, r["text"]) for p in pats) for r in ads) / n, 4)

    return {
        "ads": len(ads),
        "bracket": frac([r"【"]),
        "footer": frac([r"(退订|回T|回TD|回N)"]),
        "clickCTA": frac([r"(点击|戳|点此)"]),
        "ctaAny": frac([r"(立即|马上|抢|下单|领取|去看看|预约|报名|查看|戳|点击|回复)"]),
        "discountWord": frac([r"(折|减|券|降|送|免费|特价|直降|立减|低至|元|off|sale|free|discount|deal|%)"]),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", type=str, default=str(BENCHMARK_DIR))
    ap.add_argument("--out-dir", type=str, default=str(ML_DIR / "data_v5e"))
    ap.add_argument("--seed", type=int, default=SEED + 7)
    ap.add_argument("--max-copies-per-row", type=int, default=1)
    args = ap.parse_args()

    src = Path(args.src_dir)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    train = read_jsonl(src / "train.jsonl")
    val = read_jsonl(src / "val.jsonl")
    test = read_jsonl(src / "test.jsonl")

    curated = load_json(CURATED_PATH)
    locked = load_json(LOCKED_PATH)
    public_holdout = read_jsonl(PUBLIC_DIR / "public_holdout.jsonl")
    heldout_texts = (
        [compact(r["text"]) for r in val]
        + [compact(r["text"]) for r in test]
        + [compact(r["text"]) for r in curated]
        + [compact(r["text"]) for r in locked]
        + [compact(r["text"]) for r in public_holdout]
    )
    grams, inv = build_index(heldout_texts)
    heldout_set = set(heldout_texts)
    train_keys = {compact(r["text"]) for r in train}

    augmented: list[dict] = []
    stats = Counter()
    for r in train:
        if r.get("label") != 1 or r.get("origin") == "public":
            continue
        for _ in range(args.max_copies_per_row):
            t, info = debias_ad(r["text"], rng)
            if t is None:
                stats["rejected_" + info["reason"]] += 1
                continue
            k = compact(t)
            if k in train_keys or k in heldout_set:
                stats["rejected_duplicate"] += 1
                continue
            if max_similarity(k, grams, inv) >= SIM_THRESHOLD:
                stats["rejected_heldout_similar"] += 1
                continue
            nr = dict(r)
            nr["text"] = t
            nr["origin"] = "synthetic_debiased"
            nr["source"] = "synthetic_templates_debiased"
            nr["template_id"] = str(r.get("template_id", "")) + ":debias"
            for f in info["flags"]:
                stats["flag_" + f] += 1
            augmented.append(nr)
            train_keys.add(k)
            train.append(nr)

    rng.shuffle(augmented)  # no-op for order of appended block; keep deterministic
    write_jsonl(train, out / "train.jsonl")
    write_jsonl(val, out / "val.jsonl")
    write_jsonl(test, out / "test.jsonl")

    # leakage re-check of the augmented rows against all held-out sets
    aug_compact = [compact(r["text"]) for r in augmented]
    aug_grams, aug_inv = build_index(aug_compact)
    held_max = 0.0
    for t in heldout_texts:
        held_max = max(held_max, max_similarity(t, aug_grams, aug_inv))
    report = {
        "seed": args.seed,
        "source": str(src),
        "out": str(out),
        "trainBefore": len(train) - len(augmented),
        "augmented": len(augmented),
        "trainAfter": len(train),
        "byLabel": dict(Counter("ad" if r["label"] == 1 else "normal" for r in train)),
        "byOrigin": dict(Counter(r.get("origin", "synthetic") for r in train)),
        "stats": dict(stats),
        "augMaxJaccardVsHeldout": round(held_max, 4),
        "simThreshold": SIM_THRESHOLD,
        "styleBefore": style_stats([r for r in train if r.get("origin") != "synthetic_debiased"]),
        "styleAfter": style_stats(train),
        "examples": [
            {"orig": r["text"], "debias": ""} for r in []
        ],
        "samplePairs": [],
    }
    # sample pairs for the report
    orig_by_key = {}
    for r in train:
        if r.get("origin") == "synthetic":
            orig_by_key[(r.get("template_id"), r.get("family"))] = r["text"]
    for r in augmented[:12]:
        report["samplePairs"].append({"debias": r["text"], "template": r["template_id"].rsplit(":", 1)[0]})
    from common import save_json
    save_json(report, out / "debias_report.json")
    print("== style debias ==")
    print(f"  train rows: {report['trainBefore']} -> {report['trainAfter']} (+{report['augmented']} debiased ads)")
    print("  stats:", dict(stats))
    print("  styleBefore:", report["styleBefore"])
    print("  styleAfter :", report["styleAfter"])
    print(f"  aug max Jaccard vs held-out: {report['augMaxJaccardVsHeldout']}")
    for s in report["samplePairs"][:6]:
        print("   ->", s["debias"][:90])


if __name__ == "__main__":
    main()

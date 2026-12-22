r"""Synthetic notification dataset generator v2 (offline, reproducible).

What changed vs. v1
-------------------
* Templates are split *inside* each semantic family (60/20/20): val/test use
  the same intents and slot vocabulary as train but never a literal training
  template, so the classifier is evaluated on held-out phrasings instead of
  memorised surfaces.
* Every generated message is filtered against the hand-written curated test
  set (`ml/test_cases.json`): lower-cased, whitespace-free 4-gram Jaccard must
  stay below SIM_THRESHOLD (0.55), so test rephrasings cannot leak into train.
* Additional style augmentation (spacing around ASCII/digits, punctuation,
  light emoji) and an expanded template bank (promo / transactional / chat /
  hard positives / hard negatives / English).

Outputs (all under ml/):
  data/train.jsonl, data/val.jsonl, data/test.jsonl
  data/dataset_stats.json, data/leakage_report.json, test_cases.json
"""
from __future__ import annotations

import argparse
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from common import DATA_DIR, ML_DIR, SEED, load_json, normalize_text, save_json, write_jsonl
from template_bank import make_context, render
from template_families import FAMILIES

SPLIT_TARGETS = {"train": 42000, "val": 4000, "test": 4000}
SIM_THRESHOLD = 0.55
MAX_CHARS = 150

CJK = r"\u4e00-\u9fff"
_SPACE_LEFT = re.compile(rf"(?<=[{CJK}])(?=[A-Za-z0-9])")
_SPACE_RIGHT = re.compile(rf"(?<=[A-Za-z0-9])(?=[{CJK}])")
_UNSPACE = re.compile(rf"(?<=[{CJK}])\s+(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])\s+(?=[{CJK}])")
_WS = re.compile(r"\s+")
LIGHT_EMOJI = ["😊", "👍", "🙏", "🌹", "✅", "🔥", "✨", "😄", "❤️", "🎉"]


# --------------------------------------------------------------------------- #
# text similarity helpers
# --------------------------------------------------------------------------- #
def compact(text: str) -> str:
    return _WS.sub("", normalize_text(text))


def char_ngrams(text: str, n: int = 4) -> set[str]:
    if len(text) < n:
        return {text} if text else set()
    return {text[i:i + n] for i in range(len(text) - n + 1)}


def build_index(texts: list[str]):
    grams = []
    inverted: dict[str, set[int]] = defaultdict(set)
    for i, t in enumerate(texts):
        g = char_ngrams(t)
        grams.append(g)
        for x in g:
            inverted[x].add(i)
    return grams, inverted


def max_similarity(text: str, grams: list[set[str]], inverted: dict[str, set[int]]) -> float:
    g = char_ngrams(text)
    if not g:
        return 0.0
    cand: set[int] = set()
    for x in g:
        s = inverted.get(x)
        if s:
            cand |= s
    best = 0.0
    for i in cand:
        cg = grams[i]
        inter = len(g & cg)
        union = len(g) + len(cg) - inter
        j = inter / union if union else 0.0
        if j > best:
            best = j
    return best


# --------------------------------------------------------------------------- #
# style augmentation (train only)
# --------------------------------------------------------------------------- #
def diversify(text: str, rng: random.Random, label: int, category: str) -> str:
    r = rng.random()
    if r < 0.38:
        t = _SPACE_LEFT.sub(" ", text)
        t = _SPACE_RIGHT.sub(" ", t)
        text = t
    elif r < 0.44:
        text = _UNSPACE.sub("", text)
    if rng.random() < 0.08:
        text = text.replace("，", ",", 1)
    if rng.random() < 0.05:
        if text.endswith("。"):
            text = text[:-1]
        elif text.endswith("！"):
            text = text[:-1] + "!"
    if label == 1 or category in ("normal_chat", "hard_negative", "english_normal", "english_ad"):
        e = rng.random()
        if e < 0.05:
            text = rng.choice(LIGHT_EMOJI) + " " + text
        elif e < 0.10:
            text = text + " " + rng.choice(LIGHT_EMOJI)
    return text


# --------------------------------------------------------------------------- #
# splitting + allocation
# --------------------------------------------------------------------------- #
def split_templates(fam: dict, rng: random.Random) -> dict[str, list[str]]:
    tpls = list(fam["templates"])
    rng.shuffle(tpls)
    n = len(tpls)
    if n >= 4:
        n_val = max(1, round(n * 0.2))
        n_test = max(1, round(n * 0.2))
        while n_val + n_test >= n:
            n_val = max(1, n_val - 1)
            n_test = max(1, n_test - 1)
            if n_val + n_test + 1 >= n:
                break
        if n_val + n_test >= n:
            n_val, n_test = 1, 1
        return {"train": tpls[:n - n_val - n_test], "val": tpls[n - n_val - n_test:n - n_test], "test": tpls[n - n_test:]}
    if n == 3:
        return {"train": tpls[:1], "val": tpls[1:2], "test": tpls[2:]}
    return {"train": tpls, "val": [], "test": []}


def allocate(weights: dict[str, float], total: int) -> dict[str, int]:
    s = sum(weights.values())
    if s <= 0 or total <= 0:
        return {}
    keys = list(weights)
    raw = {k: total * weights[k] / s for k in keys}
    base = {k: int(raw[k]) for k in keys}
    rem = total - sum(base.values())
    order = sorted(keys, key=lambda k: (-(raw[k] - base[k]), keys.index(k)))
    for k in order[:rem]:
        base[k] += 1
    return base


# --------------------------------------------------------------------------- #
# generation
# --------------------------------------------------------------------------- #
def generate_split(fams: list[dict], tpl_splits: dict[str, dict[str, list[str]]], split: str, target: int,
                   rng: random.Random, seen: set[str], index, stats: dict) -> list[dict]:
    weights: dict[str, float] = {}
    for f in fams:
        k = len(tpl_splits[f["family"]][split])
        if k:
            weights[f["family"]] = f["weight"] * k
    counts = allocate(weights, target)
    grams, inverted = index
    rows: list[dict] = []

    def one_attempt(f: dict, tpls: list[str]) -> bool:
        tpl = rng.choice(tpls)
        ctx = make_context(rng, f["verticals"])
        text = render(tpl, rng, ctx)
        # v3: real notifications often use "title<space>body" (the curated style)
        # instead of a colon.  Applied in every split so val/test reflect it too.
        if f["category"] in ("normal_chat", "hard_negative") and "：" in text and rng.random() < 0.75:
            text = text.replace("：", " ", 1)
            stats["colonToSpace"] += 1
        if split == "train":
            text = diversify(text, rng, f["label"], f["category"])
        text = text.strip()
        if len(text) > MAX_CHARS:
            stats["rejectedTooLong"] += 1
            return False
        key = compact(text)
        if not key or key in seen:
            stats["rejectedDuplicate"] += 1
            return False
        sim = max_similarity(key, grams, inverted)
        if sim >= SIM_THRESHOLD:
            stats["rejectedCuratedSimilar"] += 1
            stats["maxRejectedSimilarity"] = max(stats["maxRejectedSimilarity"], sim)
            return False
        seen.add(key)
        if sim > stats["maxKeptCuratedSimilarity"]:
            stats["maxKeptCuratedSimilarity"] = sim
        rows.append({
            "text": text,
            "label": f["label"],
            "category": f["category"],
            "family": f["family"],
            "template_id": tpl,
            "split": split,
        })
        return True

    for f in fams:
        want = counts.get(f["family"], 0)
        if not want:
            continue
        tpls = tpl_splits[f["family"]][split]
        made = 0
        attempts = 0
        max_attempts = want * 80 + 200
        while made < want and attempts < max_attempts:
            attempts += 1
            if one_attempt(f, tpls):
                made += 1
        if made < want:
            stats["familiesShortBeforeRedistribution"] += 1
    # Families with a small slot space run out of unique renderings; spread the
    # remainder over families that still have capacity so every split reaches
    # its target.
    if len(rows) < target:
        donors = [(f, tpl_splits[f["family"]][split]) for f in fams if tpl_splits[f["family"]][split]]
        rounds = 0
        while len(rows) < target and rounds < 400:
            rounds += 1
            rng.shuffle(donors)
            progress = False
            for f, tpls in donors:
                if len(rows) >= target:
                    break
                for _ in range(3):
                    if one_attempt(f, tpls):
                        progress = True
                        break
            if not progress:
                break
        stats["redistributionRounds"] = stats.get("redistributionRounds", 0) + rounds
    return rows


def build(seed: int = SEED, test_cases_path: str | Path | None = None,
          extra_guard_texts: list[str] | None = None, out_dir: str | Path | None = None) -> dict:
    t0 = time.time()
    ml_dir = Path(ML_DIR)
    out_dir = Path(out_dir) if out_dir else Path(DATA_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    curated_path = Path(test_cases_path) if test_cases_path else ml_dir / "curated_test_cases.json"
    curated = load_json(curated_path)
    curated_texts = [compact(r["text"]) for r in curated]
    guard_texts = list(curated_texts)
    extra_guards = [compact(t) for t in (extra_guard_texts or []) if compact(t)]
    guard_texts.extend(extra_guards)
    curated_grams, curated_inverted = build_index(curated_texts)
    curated_keys = set(curated_texts)
    # Generation guards: curated test cases + any extra held-out texts (locked eval,
    # public holdout).  Kept separate from curated_grams so the leakage report keeps
    # reporting "train vs curated" honestly.
    guard_grams, guard_inverted = build_index(guard_texts)
    guard_keys = set(guard_texts)

    rng_split = random.Random(seed)
    fams = [f for f in FAMILIES if f["templates"]]
    tpl_splits: dict[str, dict[str, list[str]]] = {}
    for f in fams:
        tpl_splits[f["family"]] = split_templates(f, rng_split)

    seen: set[str] = set(guard_keys)
    rows_by_split: dict[str, list[dict]] = {}
    stats = {"rejectedTooLong": 0, "rejectedDuplicate": 0, "rejectedCuratedSimilar": 0,
             "maxRejectedSimilarity": 0.0, "maxKeptCuratedSimilarity": 0.0,
             "familiesShortBeforeRedistribution": 0, "colonToSpace": 0, "extraGuardTexts": len(extra_guards)}
    for idx, split in enumerate(("train", "val", "test")):
        rng = random.Random(seed + 101 * (idx + 1))
        rows_by_split[split] = generate_split(fams, tpl_splits, split, SPLIT_TARGETS[split], rng, seen,
                                              (guard_grams, guard_inverted), stats)

    # ---- write split jsonl ----
    for split in ("train", "val", "test"):
        write_jsonl(rows_by_split[split], out_dir / f"{split}.jsonl")
    curated_copy = ml_dir / "test_cases.json"
    if curated_path.resolve() != curated_copy.resolve():
        curated_copy.write_text(curated_path.read_text(encoding="utf-8"), encoding="utf-8")
    elif not curated_copy.exists():
        curated_copy.write_text(curated_path.read_text(encoding="utf-8"), encoding="utf-8")

    # ---- stats ----
    generated: dict[str, dict] = {}
    for split in ("train", "val", "test"):
        rows = rows_by_split[split]
        by_label = Counter("ad" if r["label"] == 1 else "normal" for r in rows)
        by_cat = Counter(r["category"] for r in rows)
        by_fam = Counter(r["family"] for r in rows)
        generated[split] = {
            "total": len(rows),
            "byLabel": dict(sorted(by_label.items())),
            "byCategory": dict(sorted(by_cat.items())),
            "families": len(by_fam),
            "avgChars": round(sum(len(r["text"]) for r in rows) / max(1, len(rows)), 2),
            "minFamilyCount": min(by_fam.values()) if by_fam else 0,
        }
    template_split_sets = {
        split: {t for f in tpl_splits.values() for t in f[split]} for split in ("train", "val", "test")
    }
    overlap_train_val = sorted(template_split_sets["train"] & template_split_sets["val"])
    overlap_train_test = sorted(template_split_sets["train"] & template_split_sets["test"])
    overlap_val_test = sorted(template_split_sets["val"] & template_split_sets["test"])

    dataset_stats = {
        "generator": "generate_dataset.py v2 (per-template split, curated-similarity filtered)",
        "seed": seed,
        "splitTargets": SPLIT_TARGETS,
        "generated": generated,
        "templateCounts": {split: len(template_split_sets[split]) for split in ("train", "val", "test")},
        "families": len(fams),
        "curated": {
            "total": len(curated),
            "byLabel": dict(sorted(Counter("ad" if int(r["label"]) == 1 else "normal" for r in curated).items())),
            "byCategory": dict(sorted(Counter(r.get("category", "unknown") for r in curated).items())),
        },
        "filter": stats,
        "styleAugmentation": "train only: probe-style CJK/ASCII spacing, comma/exclamation variants, light emoji",
        "elapsedSeconds": round(time.time() - t0, 1),
    }
    save_json(dataset_stats, out_dir / "dataset_stats.json")

    # ---- leakage report ----
    train_keys = {compact(r["text"]) for r in rows_by_split["train"]}
    val_keys = {compact(r["text"]) for r in rows_by_split["val"]}
    test_keys = {compact(r["text"]) for r in rows_by_split["test"]}
    curated_in_train = sorted(curated_keys & train_keys)
    max_j = 0.0
    top10 = []
    for r in rows_by_split["train"]:
        sim = max_similarity(compact(r["text"]), curated_grams, curated_inverted)
        if sim > max_j:
            max_j = sim
        top10.append((sim, r["text"], r["category"]))
    top10.sort(key=lambda x: -x[0])
    leakage = {
        "seed": seed,
        "curatedCount": len(curated),
        "curatedExactNormalizedInTrain": len(curated_in_train),
        "curatedExactNormalizedInVal": len(curated_keys & val_keys),
        "curatedExactNormalizedInTest": len(curated_keys & test_keys),
        "generatedValTestInTrain": len((val_keys | test_keys) & train_keys),
        "generatedTestInVal": len(test_keys & val_keys),
        "curatedMaxJaccard4Train": round(max_j, 4),
        "filterThreshold": SIM_THRESHOLD,
        "curatedHeavyOverlapCount_ge_0_8": sum(1 for x in top10 if x[0] >= 0.8),
        "curatedMaxJaccard4OnCuratedTest": max(
            (max_similarity(t, curated_grams, curated_inverted) for t in []), default=None),
        "top10MostSimilar": [{"jaccard4": round(s, 4), "text": t, "category": c} for s, t, c in top10[:10]],
        "templateOverlap": {
            "train_val": len(overlap_train_val),
            "train_test": len(overlap_train_test),
            "val_test": len(overlap_val_test),
            "examples": (overlap_train_val + overlap_train_test + overlap_val_test)[:5],
        },
        "templateSplitCounts": {split: len(template_split_sets[split]) for split in ("train", "val", "test")},
        "guard": {
            "curated": len(curated_texts),
            "extra": len(extra_guards),
            "total": len(guard_texts),
            "extraGuardMaxJaccard4Train": round(max(
                (max_similarity(compact(r["text"]), guard_grams, guard_inverted) for r in rows_by_split["train"]
                 if extra_guards), default=0.0), 4),
        },
        "note": "Generated rows never equal a curated/guarded test row; train rows stay below the 4-gram Jaccard filter against curated + extra guard texts.",
    }
    save_json(leakage, out_dir / "leakage_report.json")

    print(f"seed={seed}  families={len(fams)}  templates train/val/test="
          f"{len(template_split_sets['train'])}/{len(template_split_sets['val'])}/{len(template_split_sets['test'])}")
    for split in ("train", "val", "test"):
        g = generated[split]
        print(f"  {split:5s} n={g['total']:6d}  labels={g['byLabel']}  families={g['families']}  "
              f"avgChars={g['avgChars']}")
    print(f"filter: {stats}")
    print(f"leakage: curated in train={len(curated_in_train)} val={len(curated_keys & val_keys)} "
          f"test={len(curated_keys & test_keys)}  generated dup={leakage['generatedValTestInTrain']}  "
          f"template overlap={leakage['templateOverlap']['train_val']}/{leakage['templateOverlap']['train_test']}")
    print(f"max curated 4-gram Jaccard (train vs curated): {max_j:.4f}  (filter {SIM_THRESHOLD})")
    print(f"done in {time.time()-t0:.1f}s")
    return dataset_stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--test-cases", type=str, default=None)
    ap.add_argument("--extra-guard", type=str, action="append", default=[],
                    help="JSONL of held-out texts that generated rows must not resemble (repeatable)")
    ap.add_argument("--out-dir", type=str, default=None)
    args = ap.parse_args()
    extra: list[str] = []
    for p in args.extra_guard:
        extra.extend(compact(r["text"]) for r in read_jsonl(p))
    build(seed=args.seed, test_cases_path=args.test_cases, extra_guard_texts=extra, out_dir=args.out_dir)


if __name__ == "__main__":
    main()

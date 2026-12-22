#!/usr/bin/env python3
"""Assemble the leak-free v5 training corpus.

Pipeline
--------
1. Regenerate synthetic splits with generate_dataset.build(), guarding against
   the curated 275, the locked 600 and the public holdout (exact + 4-gram
   Jaccard < SIM_THRESHOLD).
2. Clean public train/val rows (exact + similarity guards against synthetic
   val/test and the frozen evaluation sets).
3. Cross-split leak control, uniform for synthetic and public rows:
      test stays as generated (the "generated 4000" gate);
      every val row is dropped if exact or Jaccard>=SIM_THRESHOLD to any test row;
      every train row is dropped if exact or Jaccard>=SIM_THRESHOLD to any test
      or kept val row.
   Then val is reduced/top-up to 4000 and train to 42000 (seeded); top-up rows
   come from extra seeded synthetic builds and pass the same filters.
4. Optional style-debiasing augmentation (training-only, synthetic ads): adds
   de-branded / de-footered / de-CTAed copies of ad rows so the model cannot
   rely on surface markers. Copies pass the same exact + Jaccard guard against
   the frozen evaluation sets and the final val/test splits.
5. Optional --extra-train user_data/imported.jsonl appended after exact/sim
   screening against every held-out set.
6. Final report: pairwise exact + Jaccard(pairs>=threshold) + max for
   train-val / train-test / val-test and every frozen set. Target: 0 pairs.

Locked 600, curated 275 and public holdout 478 are frozen: they are never
written into train/val/test and never modified.
"""
from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter
from pathlib import Path

from common import ML_DIR, SEED, load_json, read_jsonl, write_jsonl
from augment_style import debias_ad, style_stats
from generate_dataset import SIM_THRESHOLD, build_index, char_ngrams, compact, max_similarity
import generate_dataset as gd

PUBLIC_DIR = ML_DIR / "public_corpora" / "processed"
LOCKED_PATH = ML_DIR / "locked_eval" / "locked_cases.json"
CURATED_PATH = ML_DIR / "curated_test_cases.json"
DATA_V5_DIR = ML_DIR / "data_v5"
TARGETS = {"train": 42000, "val": 4000, "test": 4000}


# --------------------------------------------------------------------------- #
# similarity helpers
# --------------------------------------------------------------------------- #
class Guard:
    """Exact + Jaccard(4-gram) index over a set of normalized guard texts."""

    def __init__(self, texts: list[str]):
        self.texts = list(texts)
        self.keys = set(self.texts)
        self.grams, self.inv = build_index(self.texts)

    def max_sim(self, key: str) -> float:
        if not self.texts:
            return 0.0
        return max_similarity(key, self.grams, self.inv)

    def near_keys(self, key: str, threshold: float = SIM_THRESHOLD) -> int:
        """Number of guard texts with Jaccard >= threshold to key."""
        if not self.texts or not key:
            return 0
        bg = char_ngrams(key)
        if not bg:
            return 0
        cand: set[int] = set()
        for g in bg:
            idx = self.inv.get(g)
            if idx:
                cand.update(idx)
        n = 0
        for i in cand:
            ag = self.grams[i]
            inter = len(ag & bg)
            union = len(ag) + len(bg) - inter
            if union and inter / union >= threshold:
                n += 1
        return n


def filter_rows(rows: list[dict], guard: Guard, label: str, examples: int = 6) -> tuple[list[dict], dict]:
    kept: list[dict] = []
    dropped_exact = 0
    dropped_sim = 0
    max_j = 0.0
    ex: list[dict] = []
    for r in rows:
        k = compact(r["text"])
        if k in guard.keys:
            dropped_exact += 1
            continue
        s = guard.max_sim(k)
        if s > max_j:
            max_j = s
        if s >= SIM_THRESHOLD:
            dropped_sim += 1
            if len(ex) < examples:
                ex.append({"jaccard4": round(s, 4), "category": r.get("category"),
                           "origin": r.get("origin"), "text": r["text"][:80]})
            continue
        kept.append(r)
    return kept, {"against": label, "input": len(rows), "kept": len(kept),
                  "droppedExact": dropped_exact, "droppedSimilar": dropped_sim,
                  "maxJaccard4": round(max_j, 4), "examples": ex}


def exact_dedupe(rows: list[dict], seen: set[str]) -> tuple[list[dict], int]:
    kept = []
    dropped = 0
    for r in rows:
        k = compact(r["text"])
        if k in seen:
            dropped += 1
            continue
        seen.add(k)
        kept.append(r)
    return kept, dropped


def pair_stats(a: list[dict], a_name: str, b_texts: list[str], b_name: str) -> dict:
    """Cross-split leak statistics: exact pairs, pairs with Jaccard>=threshold, max."""
    a_texts = [compact(r["text"]) for r in a]
    grams_a, inv_a = build_index(a_texts)
    by_key: dict[str, list[int]] = {}
    for i, k in enumerate(a_texts):
        by_key.setdefault(k, []).append(i)
    exact_pairs = 0
    near_pairs = 0           # Jaccard >= threshold (includes exact)
    b_with_near = 0
    b_with_exact = 0
    max_j = 0.0
    for t in b_texts:
        k = compact(t)
        if k in by_key:
            n = len(by_key[k])
            exact_pairs += n
            b_with_exact += 1
            near_pairs += n
            b_with_near += 1
            max_j = 1.0
            continue
        bg = char_ngrams(k)
        cand: set[int] = set()
        for g in bg:
            idx = inv_a.get(g)
            if idx:
                cand.update(idx)
        best = 0.0
        n_near = 0
        for i in cand:
            ag = grams_a[i]
            inter = len(ag & bg)
            union = len(ag) + len(bg) - inter
            if not union:
                continue
            j = inter / union
            if j > best:
                best = j
            if j >= SIM_THRESHOLD:
                n_near += 1
        if best > max_j:
            max_j = best
        if n_near:
            near_pairs += n_near
            b_with_near += 1
    return {"a": a_name, "b": b_name, "aRows": len(a), "bRows": len(b_texts),
            "exactPairs": exact_pairs, "similarPairs_geThreshold": near_pairs,
            "bRowsWithAnyExact": b_with_exact, "bRowsWithAnySimilar": b_with_near,
            "maxJaccard4": round(max_j, 4)}


def stats_of(rows: list[dict]) -> dict:
    return {
        "total": len(rows),
        "byLabel": dict(sorted(Counter("ad" if r["label"] == 1 else "normal" for r in rows).items())),
        "byCategory": dict(sorted(Counter(r.get("category", "unknown") for r in rows).items())),
        "byOrigin": dict(sorted(Counter(r.get("origin", "synthetic") for r in rows).items())),
        "avgChars": round(sum(len(r["text"]) for r in rows) / max(1, len(rows)), 2),
    }


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out-dir", type=str, default=str(DATA_V5_DIR))
    ap.add_argument("--extra-train", type=str, action="append", default=[],
                    help="extra JSONL (e.g. ml/user_data/imported.jsonl) appended to train")
    ap.add_argument("--debias", type=float, default=1.0,
                    help="probability that a synthetic ad train row also gets a de-styled copy (0 disables)")
    ap.add_argument("--debias-seed", type=int, default=SEED + 7)
    args = ap.parse_args()
    t0 = time.time()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    curated = load_json(CURATED_PATH)
    locked = load_json(LOCKED_PATH)
    public_holdout = read_jsonl(PUBLIC_DIR / "public_holdout.jsonl")
    public_train = read_jsonl(PUBLIC_DIR / "public_train.jsonl")
    public_val = read_jsonl(PUBLIC_DIR / "public_val.jsonl")

    curated_texts = [compact(r["text"]) for r in curated]
    locked_texts = [compact(r["text"]) for r in locked]
    holdout_texts = [compact(r["text"]) for r in public_holdout]
    frozen_guard = Guard(curated_texts + locked_texts + holdout_texts)

    # ------------------------------------------------------------------ #
    # 1. synthetic splits (already guarded vs curated/locked/holdout)
    # ------------------------------------------------------------------ #
    extra_guard = locked_texts + holdout_texts
    print(f"generating synthetic splits (frozen guards={len(frozen_guard.texts)}) ...")
    gd.build(seed=args.seed, test_cases_path=CURATED_PATH,
             extra_guard_texts=extra_guard, out_dir=out_dir)
    synth_train = read_jsonl(out_dir / "train.jsonl")
    synth_val = read_jsonl(out_dir / "val.jsonl")
    synth_test = read_jsonl(out_dir / "test.jsonl")
    for r in synth_train + synth_val + synth_test:
        r["origin"] = "synthetic"
        r["source"] = "synthetic_templates"

    for r in public_train + public_val:
        r["origin"] = "public"
    public_train_guarded, tr_filter = filter_rows(
        public_train, Guard(curated_texts + locked_texts + holdout_texts
                            + [compact(r["text"]) for r in synth_val + synth_test]),
        "synth_val+synth_test+curated+locked+holdout")
    public_val_guarded, va_filter = filter_rows(
        public_val, Guard(curated_texts + locked_texts + holdout_texts
                          + [compact(r["text"]) for r in synth_test]),
        "synth_test+curated+locked+holdout")

    # global exact dedupe: synthetic train first, then public train; val/test too
    seen_all: set[str] = set()
    synth_train, _ = exact_dedupe(synth_train, seen_all)
    public_train_guarded, dedup_pub = exact_dedupe(public_train_guarded, seen_all)
    synth_val, _ = exact_dedupe(synth_val, seen_all)
    public_val_guarded, _ = exact_dedupe(public_val_guarded, seen_all)
    synth_test, _ = exact_dedupe(synth_test, seen_all)

    # ------------------------------------------------------------------ #
    # 2. cross-split leak control (uniform for synthetic and public rows)
    # ------------------------------------------------------------------ #
    # test is frozen as generated; val must be clean vs test; train clean vs test+val
    test_guard = Guard([compact(r["text"]) for r in synth_test])
    val_all = synth_val + public_val_guarded
    val_kept, val_filt = filter_rows(val_all, test_guard, "test")
    # top-up val if it fell below target
    topup_val: list[dict] = []
    topup_meta: list[dict] = []
    extra_seed = args.seed
    if len(val_kept) < TARGETS["val"]:
        while len(val_kept) < TARGETS["val"]:
            extra_seed += 1
            scratch = ML_DIR / ".cache" / f"v5_topup_seed{extra_seed}"
            scratch.mkdir(parents=True, exist_ok=True)
            gd.build(seed=extra_seed, test_cases_path=CURATED_PATH,
                     extra_guard_texts=extra_guard, out_dir=scratch)
            extra_rows = read_jsonl(scratch / "val.jsonl")
            for r in extra_rows:
                r["origin"] = "synthetic"
                r["source"] = "synthetic_templates"
                r["seed"] = extra_seed
            g = Guard(curated_texts + locked_texts + holdout_texts
                      + [compact(r["text"]) for r in synth_test + val_kept])
            got, info = filter_rows(extra_rows, g, f"test+val(seed={extra_seed})")
            need = TARGETS["val"] - len(val_kept)
            val_kept.extend(got[:need])
            topup_val.extend(got[:need])
            topup_meta.append({"split": "val", "seed": extra_seed, **{k: v for k, v in info.items() if k != "examples"},
                               "used": len(got[:need])})
            if len(got) == 0:
                break
    rng = random.Random(args.seed + 9001)
    if len(val_kept) > TARGETS["val"]:
        rng.shuffle(val_kept)
        val_final = val_kept[:TARGETS["val"]]
    else:
        val_final = val_kept
    val_subsample_dropped = len(val_kept) - len(val_final)

    val_guard_all = Guard([compact(r["text"]) for r in synth_test + val_final])
    train_all = synth_train + public_train_guarded
    train_kept, train_filt = filter_rows(train_all, val_guard_all, "test+val")
    while len(train_kept) < TARGETS["train"]:
        extra_seed += 1
        scratch = ML_DIR / ".cache" / f"v5_topup_seed{extra_seed}"
        scratch.mkdir(parents=True, exist_ok=True)
        gd.build(seed=extra_seed, test_cases_path=CURATED_PATH,
                 extra_guard_texts=extra_guard, out_dir=scratch)
        extra_rows = read_jsonl(scratch / "train.jsonl")
        for r in extra_rows:
            r["origin"] = "synthetic"
            r["source"] = "synthetic_templates"
            r["seed"] = extra_seed
        g = Guard(curated_texts + locked_texts + holdout_texts
                  + [compact(r["text"]) for r in synth_test + val_final]
                  + [compact(r["text"]) for r in train_kept])
        got, info = filter_rows(extra_rows, g, f"test+val+train(seed={extra_seed})")
        need = TARGETS["train"] - len(train_kept)
        train_kept.extend(got[:need])
        topup_meta.append({"split": "train", "seed": extra_seed,
                           **{k: v for k, v in info.items() if k != "examples"}, "used": len(got[:need])})
        if len(got) == 0:
            break
    rng = random.Random(args.seed + 9002)
    if len(train_kept) > TARGETS["train"]:
        rng.shuffle(train_kept)
        train_final = train_kept[:TARGETS["train"]]
    else:
        train_final = train_kept
    train_subsample_dropped = len(train_kept) - len(train_final)

    # ------------------------------------------------------------------ #
    # 3. style-debiasing augmentation (training only)
    # ------------------------------------------------------------------ #
    debias_report: dict = {"enabled": args.debias > 0, "probability": args.debias, "added": 0}
    debiased: list[dict] = []
    if args.debias > 0:
        drng = random.Random(args.debias_seed)
        held_guard = Guard(curated_texts + locked_texts + holdout_texts
                           + [compact(r["text"]) for r in val_final + synth_test])
        train_keys = {compact(r["text"]) for r in train_final}
        stats = Counter()
        for r in train_final:
            if r.get("label") != 1 or r.get("origin") != "synthetic":
                continue
            if drng.random() > args.debias:
                stats["skipped_prob"] += 1
                continue
            t, info = debias_ad(r["text"], drng)
            if t is None:
                stats["rejected_" + info["reason"]] += 1
                continue
            k = compact(t)
            if k in train_keys or k in held_guard.keys:
                stats["rejected_duplicate"] += 1
                continue
            if held_guard.max_sim(k) >= SIM_THRESHOLD:
                stats["rejected_heldout_similar"] += 1
                continue
            nr = dict(r)
            nr["text"] = t
            nr["origin"] = "synthetic_debiased"
            nr["source"] = "synthetic_templates_debiased"
            nr["template_id"] = str(r.get("template_id", "")) + ":debias"
            for f in info["flags"]:
                stats["flag_" + f] += 1
            debiased.append(nr)
            train_keys.add(k)
        style_before = style_stats(train_final)
        debias_report.update({"added": len(debiased), "stats": dict(stats),
                              "styleBefore": style_before,
                              "styleAfter": style_stats(train_final + debiased),
                              "examples": [r["text"] for r in debiased[:10]]})
        train_final = train_final + debiased

    # ------------------------------------------------------------------ #
    # 4. optional user imports (--extra-train)
    # ------------------------------------------------------------------ #
    extra_rows: list[dict] = []
    extra_report = {"files": [], "added": 0, "droppedExact": 0, "droppedSimilar": 0, "examples": []}
    if args.extra_train:
        guards = (curated_texts + locked_texts + holdout_texts
                  + [compact(r["text"]) for r in val_final + synth_test])
        g = Guard(guards)
        train_keys = {compact(r["text"]) for r in train_final}
        for p in args.extra_train:
            rows = read_jsonl(Path(p))
            extra_report["files"].append({"path": str(p), "rows": len(rows)})
            for r in rows:
                text = str(r.get("text", "")).strip()
                if r.get("label") not in (0, 1) or not text:
                    continue
                k = compact(text)
                if k in g.keys or k in train_keys:
                    extra_report["droppedExact"] += 1
                    continue
                sim = g.max_sim(k)
                if sim >= SIM_THRESHOLD:
                    extra_report["droppedSimilar"] += 1
                    if len(extra_report["examples"]) < 8:
                        extra_report["examples"].append({"jaccard4": round(sim, 4), "text": text[:80]})
                    continue
                row = {"text": text, "label": int(r["label"]),
                       "category": r.get("category") or r.get("source") or "user_imported",
                       "family": "user__" + str(r.get("source", "import")), "template_id": "user",
                       "split": "train", "origin": "user", "source": r.get("source", "user")}
                extra_rows.append(row)
                train_final.append(row)
                train_keys.add(k)
                extra_report["added"] += 1

    val_final = val_kept[:TARGETS["val"]]
    test_final = synth_test

    write_jsonl(train_final, out_dir / "train.jsonl")
    write_jsonl(val_final, out_dir / "val.jsonl")
    write_jsonl(test_final, out_dir / "test.jsonl")

    # ------------------------------------------------------------------ #
    # 5. final leak verification (pairwise, all splits + frozen sets)
    # ------------------------------------------------------------------ #
    train_texts = [compact(r["text"]) for r in train_final]
    val_texts = [compact(r["text"]) for r in val_final]
    test_texts = [compact(r["text"]) for r in test_final]
    pairs = {
        "train_vs_val": pair_stats(train_final, "train", val_texts, "val"),
        "train_vs_test": pair_stats(train_final, "train", test_texts, "test"),
        "val_vs_test": pair_stats(val_final, "val", test_texts, "test"),
        "train_vs_curated": pair_stats(train_final, "train", curated_texts, "curated275"),
        "train_vs_locked": pair_stats(train_final, "train", locked_texts, "locked600"),
        "train_vs_publicHoldout": pair_stats(train_final, "train", holdout_texts, "publicHoldout"),
        "val_vs_curated": pair_stats(val_final, "val", curated_texts, "curated275"),
        "val_vs_locked": pair_stats(val_final, "val", locked_texts, "locked600"),
        "val_vs_publicHoldout": pair_stats(val_final, "val", holdout_texts, "publicHoldout"),
        "test_vs_curated": pair_stats(test_final, "test", curated_texts, "curated275"),
        "test_vs_locked": pair_stats(test_final, "test", locked_texts, "locked600"),
        "test_vs_publicHoldout": pair_stats(test_final, "test", holdout_texts, "publicHoldout"),
    }
    cross_ok = all(
        pairs[k]["exactPairs"] == 0 and pairs[k]["similarPairs_geThreshold"] == 0
        for k in ("train_vs_val", "train_vs_test", "val_vs_test",
                  "train_vs_curated", "train_vs_locked", "train_vs_publicHoldout",
                  "val_vs_locked", "val_vs_publicHoldout", "test_vs_locked", "test_vs_publicHoldout")
    )
    report = {
        "seed": args.seed,
        "simThreshold": SIM_THRESHOLD,
        "targets": TARGETS,
        "guardTexts": {"curated": len(curated_texts), "locked": len(locked_texts),
                       "publicHoldout": len(holdout_texts)},
        "generatedWithGuards": {"train": len(synth_train), "val": len(synth_val), "test": len(synth_test)},
        "publicFilter": {"train": tr_filter, "val": va_filter,
                         "publicTrainExactDroppedVsSynthTrain": dedup_pub},
        "crossSplitFilter": {
            "testRowsFixed": len(synth_test),
            "valVsTest": {k: v for k, v in val_filt.items()},
            "trainVsTestAndVal": train_filt,
            "valAfterFilter": len(val_kept), "valSubsampleDropped": val_subsample_dropped,
            "trainAfterFilter": len(train_kept), "trainSubsampleDropped": train_subsample_dropped,
            "topUp": topup_meta,
        },
        "styleDebias": debias_report,
        "extraTrain": extra_report,
        "splits": {"train": stats_of(train_final), "val": stats_of(val_final), "test": stats_of(test_final)},
        "leakage": pairs,
        "crossSplitLeakFree": cross_ok,
        "elapsedSeconds": round(time.time() - t0, 1),
    }
    from common import save_json
    save_json(report, out_dir / "assemble_report.json")
    print("== combined ==")
    for name, rows in (("train", train_final), ("val", val_final), ("test", test_final)):
        s = stats_of(rows)
        print(f"  {name:5s} n={s['total']} labels={s['byLabel']} origin={s['byOrigin']}")
    print("  public filter:", {k: {kk: vv for kk, vv in v.items() if kk not in ('examples',)}
                               for k, v in report['publicFilter'].items() if k != 'publicTrainExactDroppedVsSynthTrain'})
    cs = report["crossSplitFilter"]
    print(f"  cross-split: val filter vs test exact={cs['valVsTest']['droppedExact']} sim={cs['valVsTest']['droppedSimilar']} "
          f"max={cs['valVsTest']['maxJaccard4']} ; train filter vs test+val exact={cs['trainVsTestAndVal']['droppedExact']} "
          f"sim={cs['trainVsTestAndVal']['droppedSimilar']} max={cs['trainVsTestAndVal']['maxJaccard4']}")
    print(f"  style debias: added={debias_report.get('added', 0)} stats={debias_report.get('stats')}")
    print(f"  style before={debias_report.get('styleBefore')}")
    print(f"  style after ={debias_report.get('styleAfter')}")
    for k, v in pairs.items():
        print(f"  {k}: exactPairs={v['exactPairs']} similarPairs={v['similarPairs_geThreshold']} maxJ={v['maxJaccard4']}")
    print(f"  crossSplitLeakFree={cross_ok}")
    print(f"done in {report['elapsedSeconds']}s -> {out_dir}")


if __name__ == "__main__":
    main()

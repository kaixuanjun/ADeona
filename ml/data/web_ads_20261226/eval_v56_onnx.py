# -*- coding: utf-8 -*-
"""Score a v5.x ONNX candidate on gates, hard cases and both feedback batches.

Usage:
  python -X utf8 ml/data/web_ads_20261226/eval_v56_onnx.py <candidate_dir> [threshold]

Writes a standalone v56_eval_report.json into the candidate directory. Does not
overwrite retrain metrics.json / model_meta.json; gitignored local feedback files
are scored only when present.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common import load_json, read_jsonl
from evaluate_v5 import Scorer, summarize, compact_metrics, sha256_file, is_english

ML = Path(__file__).resolve().parents[2]


def find_feedback_rows() -> list[dict]:
    base = ML / "artifacts"
    rows: list[dict] = []
    seen: set[str] = set()
    for path in [
        base / "user_feedback_20261226" / "decoded" / "feedback_round.jsonl",
        base / "user_feedback_20261226_b" / "decoded" / "feedback_round.jsonl",
        base / "user_feedback_20261226_b" / "late_decoded" / "feedback_round.jsonl",
        base / "user_feedback_20261226_b" / "new2_decoded" / "feedback_round.jsonl",
        base / "user_feedback_20261226_c" / "decoded" / "feedback_round.jsonl",
        base / "user_feedback_20261227" / "decoded" / "feedback_round.jsonl",
    ]:
        if not path.exists():
            continue
        for row in read_jsonl(path):
            if row["text"] not in seen:
                seen.add(row["text"])
                rows.append(row)
    return rows


def main() -> None:
    cand = Path(sys.argv[1]).resolve()
    threshold = float(sys.argv[2]) if len(sys.argv) > 2 else 0.75
    onnx = cand / "ad_classifier.onnx"
    vocab = load_json(cand / "vocab.json")
    scorer = Scorer(onnx, vocab)
    curated = load_json(ML / "test_cases.json")
    holdout = read_jsonl(ML / "public_corpora" / "processed" / "public_holdout.jsonl")
    sets = {
        "curated275": curated,
        "old269": curated[:269],
        "locked600": load_json(ML / "locked_eval" / "locked_cases.json"),
        "publicHoldoutEnglish": [r for r in holdout if is_english(r["text"])],
        "generatedTest": read_jsonl(ML / "data_v5_nodebias" / "test.jsonl"),
        "val": read_jsonl(ML / "data_v5_nodebias" / "val.jsonl"),
        "v54": read_jsonl(ML / "data" / "hard_cases_v54_20261224.jsonl"),
        "v55": read_jsonl(ML / "data" / "hard_cases_v55_20261226.jsonl"),
        "v56": read_jsonl(ML / "data" / "hard_cases_v56_20261226.jsonl"),
        "v57": read_jsonl(ML / "data" / "hard_cases_v57_20261226.jsonl"),
        "v58": read_jsonl(ML / "data" / "hard_cases_v58_20261226.jsonl"),
        "v59": read_jsonl(ML / "data" / "hard_cases_v59_20261227.jsonl") if (ML / "data" / "hard_cases_v59_20261227.jsonl").exists() else [],
        "v60": read_jsonl(ML / "data" / "hard_cases_v60_20261229.jsonl") if (ML / "data" / "hard_cases_v60_20261229.jsonl").exists() else [],
        "v61": read_jsonl(ML / "data" / "hard_cases_v61_20261230.jsonl") if (ML / "data" / "hard_cases_v61_20261230.jsonl").exists() else [],
    }
    prev_path = ML / "artifacts" / "user_feedback_20261226" / "decoded" / "feedback_round.jsonl"
    new_path = ML / "artifacts" / "user_feedback_20261226_b" / "decoded" / "feedback_round.jsonl"
    late_path = ML / "artifacts" / "user_feedback_20261226_b" / "late_decoded" / "feedback_round.jsonl"
    new2_path = ML / "artifacts" / "user_feedback_20261226_b" / "new2_decoded" / "feedback_round.jsonl"
    repeat_path = ML / "artifacts" / "user_feedback_20261226_c" / "decoded" / "feedback_round.jsonl"
    new3_path = ML / "artifacts" / "user_feedback_20261227" / "decoded" / "feedback_round.jsonl"
    new4_path = ML / "artifacts" / "user_feedback_20261229" / "decoded" / "feedback_round.jsonl"
    combined16_path = ML / "artifacts" / "user_feedback_20261226_b" / "decoded" / "feedback_round_combined16.jsonl"
    combined34_path = ML / "artifacts" / "user_feedback_20261229" / "decoded" / "feedback_round_combined34.jsonl"
    new5_path = ML / "artifacts" / "user_feedback_20261230b" / "decoded" / "feedback_round.jsonl"
    combined40_path = ML / "artifacts" / "user_feedback_20261230b" / "decoded" / "feedback_round_combined40.jsonl"
    if prev_path.exists():
        sets["feedback_prev"] = read_jsonl(prev_path)
    if new_path.exists():
        sets["feedback_new"] = read_jsonl(new_path)
    if late_path.exists():
        sets["feedback_late"] = read_jsonl(late_path)
    if new2_path.exists():
        sets["feedback_new2"] = read_jsonl(new2_path)
    if repeat_path.exists():
        sets["feedback_repeat"] = read_jsonl(repeat_path)
    if new3_path.exists():
        sets["feedback_new3"] = read_jsonl(new3_path)
    if combined16_path.exists():
        sets["feedback_combined16"] = read_jsonl(combined16_path)
    if new4_path.exists():
        sets["feedback_new4"] = read_jsonl(new4_path)
    if combined34_path.exists():
        sets["feedback_combined34"] = read_jsonl(combined34_path)
    if new5_path.exists():
        sets["feedback_new5"] = read_jsonl(new5_path)
    if combined40_path.exists():
        sets["feedback_combined40"] = read_jsonl(combined40_path)
    combined = find_feedback_rows()
    if combined:
        sets["feedback_all29"] = combined
    metrics = {}
    details = {}
    for name, rows in sets.items():
        probs = scorer.score_rows(rows)
        m = summarize(rows, probs, threshold)
        cm = compact_metrics(m)
        metrics[name] = {
            **cm,
            "accuracy": round(m["accuracy"], 6),
            "precision": round(m["precision"], 6),
            "recall": round(m["recall"], 6),
            "f1": round(m["f1"], 6),
            "threshold": threshold,
        }
        print(
            f"{name:22s} n={len(rows):4d} R={m['recall']:.4f} FPR={m['fpr']:.4f} "
            f"AUC={m['auc']:.6f} TP{m['tp']} FP{m['fp']} TN{m['tn']} FN{m['fn']}"
        )
        if name in {"v55", "v56", "v57", "v58", "v59", "v60", "v61", "feedback_prev", "feedback_new", "feedback_late", "feedback_new2", "feedback_repeat", "feedback_new3", "feedback_combined16", "feedback_all29", "feedback_new4", "feedback_combined34", "feedback_new5", "feedback_combined40"}:
            details[name] = []
            for row, prob in zip(rows, probs):
                hit = int(prob >= threshold) == int(row["label"])
                details[name].append(
                    {
                        "label": int(row["label"]),
                        "p_ad": round(float(prob), 6),
                        "pred": int(prob >= threshold),
                        "hit": hit,
                        "category": row.get("category"),
                        "app": row.get("app"),
                        "text": row["text"],
                    }
                )
                if not hit:
                    print(f"  MISS p={prob:.4f} label={row['label']} text={row['text']}")
    sha = sha256_file(onnx)
    report = {
        "candidate": str(cand),
        "onnxSha256": sha,
        "sizeBytes": onnx.stat().st_size,
        "threshold": threshold,
        "sets": metrics,
        "details": details,
    }
    out = cand / "v56_eval_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"saved {out}; sha={sha}")


if __name__ == "__main__":
    main()

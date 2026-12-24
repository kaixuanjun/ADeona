"""Score an exported v5.4 ONNX candidate on all v5.4 gate/public sets (batch=1)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
import numpy as np

ML = Path(sys.argv[0]).resolve().parents[2]
sys.path.insert(0, str(ML))

from common import load_json, read_jsonl
from evaluate_v5 import Scorer, summarize, compact_metrics, group_metrics, sha256_file, is_english


def main() -> None:
    cand = Path(sys.argv[1])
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
        "generatedTest": read_jsonl(ML / "data" / "test.jsonl"),
        "val": read_jsonl(ML / "data" / "val.jsonl"),
        "v54": read_jsonl(ML / "data" / "hard_cases_v54_20261224.jsonl"),
    }
    metrics = {}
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
        print(f"{name:22s} n={len(rows)} R={m['recall']:.4f} FPR={m['fpr']:.4f} AUC={m['auc']:.6f}"
              f" TP{m['tp']} FP{m['fp']} TN{m['tn']} FN{m['fn']}")

    sha = sha256_file(onnx)
    meta = load_json(ML / "artifacts" / "v5.4_candidate_B" / "model_meta.json")
    cur = metrics["curated275"]
    meta["version"] = "5.4.0"
    meta["modelSha256"] = sha
    meta["sizeBytes"] = onnx.stat().st_size
    meta["threshold"] = threshold
    meta["metrics"] = {
        "accuracy": round(cur["accuracy"], 6),
        "precision": round(cur["precision"], 6),
        "recall": round(cur["recall"], 6),
        "f1": round(cur["f1"], 6),
        "macroF1": round(cur["macroF1"], 6),
        "falsePositiveRate": round(cur["falsePositiveRate"], 6),
        "falseNegativeRate": round(cur["falseNegativeRate"], 6),
        "auc": round(cur["auc"], 6),
        "threshold": threshold,
        "testSamples": cur["samples"],
    }
    report = {
        "candidate": str(cand),
        "onnxSha256": sha,
        "sizeBytes": onnx.stat().st_size,
        "threshold": threshold,
        "sets": metrics,
        "provenance": {
            "baseCandidates": {"A": "5.4.0", "B": "5.4.1", "C": "5.4.2"},
            "soup": "A=0.30, B=0.70 (AB7); only A/B average; C not included",
            "dataset": "ml/data/hard_cases_v54_20261224.jsonl",
            "datasetSha256": "43d7dddfc242d9eb0768e3e8b00ba514a436476240c8b7e80727c12d1135fbb9",
        },
    }
    with open(cand / "metrics.json", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    with open(cand / "model_meta.json", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
    print(f"saved {cand / 'metrics.json'} and model_meta.json; sha={sha}")


if __name__ == "__main__":
    main()

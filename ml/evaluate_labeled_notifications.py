#!/usr/bin/env python3
"""Evaluate an ADeona ONNX model on the held-out ml/labeled_notifications/val.jsonl."""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from common import read_jsonl
from evaluate_v5 import Scorer, compact_metrics, summarize
from metrics_utils import compute_metrics


def group_metrics(rows: list[dict], probs: list[float], threshold: float, key: str) -> dict:
    groups: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        groups[str(r.get(key, "unknown"))].append(i)
    out = {}
    for name, idxs in sorted(groups.items()):
        m = summarize([rows[i] for i in idxs], [probs[i] for i in idxs], threshold)
        out[name] = compact_metrics(m)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--onnx", type=Path, required=True)
    ap.add_argument("--vocab", type=Path, required=True)
    ap.add_argument("--data", type=Path, default=Path(__file__).resolve().parent / "labeled_notifications" / "val.jsonl")
    ap.add_argument("--threshold", type=float, default=0.75)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--show-errors", type=int, default=8)
    args = ap.parse_args()

    rows = read_jsonl(args.data)
    vocab = json.loads(args.vocab.read_text(encoding="utf-8"))
    scorer = Scorer(args.onnx, vocab)
    probs = scorer.score_rows(rows)
    m = summarize(rows, probs, args.threshold)
    errors = []
    for r, p in zip(rows, probs):
        y = int(r["label"])
        pred = 1 if p >= args.threshold else 0
        if pred != y:
            errors.append({
                "id": r.get("id"), "label": y, "category": r.get("category"),
                "p_ad": round(p, 6), "text": r["text"][:160],
            })
    report = {
        "onnx": str(args.onnx),
        "data": str(args.data),
        "threshold": args.threshold,
        "metrics": compact_metrics(m),
        "byLabel": group_metrics(rows, probs, args.threshold, "label"),
        "byCategory": group_metrics(rows, probs, args.threshold, "category"),
        "errors": sorted(errors, key=lambda e: e["p_ad"], reverse=True),
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    for e in report["errors"][:args.show_errors]:
        print(f"ERR label={e['label']} p={e['p_ad']:.4f} {e['category']}: {e['text']}")


if __name__ == "__main__":
    main()

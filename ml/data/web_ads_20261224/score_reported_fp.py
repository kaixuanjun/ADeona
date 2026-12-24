"""Score the v5 reported-FP regression set for an exported ONNX candidate."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ML = Path(sys.argv[0]).resolve().parents[2]
sys.path.insert(0, str(ML))

from common import load_json, read_jsonl
from evaluate_v5 import Scorer, summarize, compact_metrics


def main() -> None:
    cand = Path(sys.argv[1])
    threshold = float(sys.argv[2]) if len(sys.argv) > 2 else 0.75
    rows = []
    seen = set()
    for p in sorted((ML / "locked_eval").glob("reported_fp_*.jsonl")):
        for r in read_jsonl(p):
            rid = str(r.get("id", ""))
            if rid and rid in seen:
                continue
            if rid:
                seen.add(rid)
            rows.append(r)
    scorer = Scorer(cand / "ad_classifier.onnx", load_json(cand / "vocab.json"))
    probs = scorer.score_rows(rows)
    m = summarize(rows, probs, threshold)
    blocked = [(float(p), r.get("text", "")) for p, r in zip(probs, rows) if p >= threshold]
    print(f"reportedFp n={len(rows)} blocked={len(blocked)} auc={m['auc']}")
    for p, text in blocked:
        print(f"{p:.4f} {text[:80]}")
    with open(cand / "reported_fp_eval.json", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps({"n": len(rows), "threshold": threshold, "blocked": len(blocked),
                             "metrics": m, "blockedSamples": blocked}, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()

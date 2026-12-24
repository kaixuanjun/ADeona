# -*- coding: utf-8 -*-
"""Score a candidate ONNX on the new public-source v5.4 training/eval rows."""
import json
import sys
from pathlib import Path

from common import load_json, read_jsonl
from evaluate_v5 import Scorer, summarize

rows = read_jsonl(Path("ml/data/hard_cases_v54_20261224.jsonl"))
cand = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("ml/artifacts/v5.3_candidate_K")
th = float(sys.argv[2]) if len(sys.argv) > 2 else 0.75
vocab = load_json(cand / "vocab.json")
sc = Scorer(cand / "ad_classifier.onnx", vocab)
probs = sc.score_rows(rows)
m = summarize(rows, probs, th)
print(json.dumps({
    "candidate": str(cand),
    "threshold": th,
    "n": m.get("samples"),
    "recall": m.get("recall"),
    "fpr": m.get("fpr"),
    "precision": m.get("precision"),
    "auc": m.get("auc"),
    "tp": m.get("tp"), "fp": m.get("fp"), "tn": m.get("tn"), "fn": m.get("fn"),
}, ensure_ascii=False))
by_cat = {}
for r, p in zip(rows, probs):
    cat = r.get("category", "?")
    if cat not in by_cat:
        by_cat[cat] = [0, 0, 0]
    d = by_cat[cat]
    d[0] += 1
    d[1] += int(p >= th)
    d[2] += 1 if int(p >= th) == int(r["label"]) else 0
print(json.dumps(by_cat, ensure_ascii=False, sort_keys=True))
errs = []
for r, p in zip(rows, probs):
    if int(p >= th) != int(r["label"]):
        errs.append({"p": round(float(p), 4), "label": r["label"], "category": r.get("category"), "text": r["text"]})
with open("ml/artifacts/v5.4_v54_errors.json", "w", encoding="utf-8", newline="\n") as f:
    f.write(json.dumps(errs, ensure_ascii=False))
print("errors:", len(errs), "saved ml/artifacts/v5.4_v54_errors.json")

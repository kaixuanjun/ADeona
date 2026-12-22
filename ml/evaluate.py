r"""Evaluate the exported ONNX assets and write metrics + model_meta.

Primary evaluation set: ml/test_cases.json (hand-written, held out from training;
the generator drops any normalized collision with these from all generated splits).
Secondary: the generated held-out test split ml/data/test.jsonl.

Writes:
  ml/artifacts/metrics.json
  ml/artifacts/test_predictions.json
  ml/artifacts/threshold_scan.json
  app/src/main/assets/ai/model_meta.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

from common import (
    ARTIFACTS_DIR, ASSETS_AI_DIR, DATA_DIR, DEFAULT_THRESHOLD, LABELS, MAX_LENGTH, ML_DIR, NUM_ID, PAD_ID, UNK_ID,
    URL_ID, load_json, normalize_text, save_json, softmax2, tokenize,
)
from metrics_utils import compute_metrics, roc_auc, threshold_scan

META_METRIC_KEYS = ("accuracy", "precision", "recall", "f1", "macroF1", "falsePositiveRate",
                    "falseNegativeRate", "auc", "threshold", "testSamples")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class OnnxClassifier:
    def __init__(self, model_path: Path, vocab: dict, max_length: int = MAX_LENGTH):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
        self.vocab = {tok: i for i, tok in enumerate(vocab["tokens"])}
        self.max_length = max_length
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name
        self.ort_version = ort.__version__

    def probabilities(self, texts: list[str], batch_size: int = 64) -> np.ndarray:
        # The exported graph has a fixed batch dimension of 1 (input [1,160] per
        # contract), so every sample is run through ORT on its own.
        probs = []
        for text in texts:
            ids = np.zeros((1, self.max_length), dtype=np.int64)
            ids[0] = tokenize(text, self.vocab, self.max_length)
            logits = self.session.run([self.output_name], {self.input_name: ids})[0]
            probs.append(softmax2(np.asarray(logits, dtype=np.float64))[0, 1])
        return np.asarray(probs, dtype=np.float64)


def summarize(labels: list[int], probs: np.ndarray, threshold: float) -> dict:
    probs_list = [float(p) for p in probs]
    m = compute_metrics(labels, probs_list, threshold)
    m["auc"] = roc_auc(labels, probs_list)
    m["falsePositiveRate"] = m["fpr"]
    m["falseNegativeRate"] = m["fnr"]
    m["testSamples"] = m["samples"]
    return m


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", type=str, default=str(ASSETS_AI_DIR / "ad_classifier.onnx"))
    ap.add_argument("--vocab", type=str, default=str(ASSETS_AI_DIR / "vocab.json"))
    ap.add_argument("--test-cases", type=str, default=str(ML_DIR / "test_cases.json"))
    ap.add_argument("--generated-test", type=str, default=str(DATA_DIR / "test.jsonl"))
    ap.add_argument("--metrics-out", type=str, default=str(ARTIFACTS_DIR / "metrics.json"))
    ap.add_argument("--meta-out", type=str, default=str(ASSETS_AI_DIR / "model_meta.json"))
    ap.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    args = ap.parse_args()

    t0 = time.time()
    model_path = Path(args.model)
    vocab_path = Path(args.vocab)
    vocab = load_json(vocab_path)
    clf = OnnxClassifier(model_path, vocab)
    inp = clf.session.get_inputs()[0]
    out = clf.session.get_outputs()[0]
    if clf.input_name != "input_ids" or inp.type != "tensor(int64)" or list(inp.shape) != [1, int(vocab.get("maxLength", MAX_LENGTH))]:
        raise SystemExit(f"unexpected input: {clf.input_name} {inp.type} {inp.shape}")
    if clf.output_name != "logits" or out.type != "tensor(float)" or list(out.shape) != [1, 2]:
        raise SystemExit(f"unexpected output: {clf.output_name} {out.type} {out.shape}")

    import onnx

    mo = onnx.load(str(model_path))
    opset_imports = [(o.domain or "ai.onnx", o.version) for o in mo.opset_import]
    op_counts: Counter[str] = Counter(node.op_type for node in mo.graph.node)
    onnx.checker.check_model(mo)

    # ---------------- primary: curated test cases ---------------- #
    test_path = Path(args.test_cases)
    rows = load_json(test_path)
    texts = [r["text"] for r in rows]
    labels = [int(r["label"]) for r in rows]
    categories = [r.get("category", "unknown") for r in rows]
    probs = clf.probabilities(texts)
    threshold = float(args.threshold)
    metrics = summarize(labels, probs, threshold)

    by_category: dict[str, dict] = {}
    for cat in sorted(set(categories)):
        idx = [i for i, c in enumerate(categories) if c == cat]
        cm = compute_metrics([labels[i] for i in idx], [float(probs[i]) for i in idx], threshold)
        by_category[cat] = {
            "n": len(idx),
            "labelAd": sum(1 for i in idx if labels[i] == 1),
            "predAd": sum(1 for i in idx if probs[i] >= threshold),
            "accuracy": round(cm["accuracy"], 6),
            "precision": round(cm["precision"], 6),
            "recall": round(cm["recall"], 6),
            "fpr": round(cm["fpr"], 6),
            "meanProbabilityAd": round(float(np.mean(probs[idx])) if idx else 0.0, 6),
            "tp": cm["tp"], "fp": cm["fp"], "tn": cm["tn"], "fn": cm["fn"],
        }

    errors = []
    predictions = []
    for i, row in enumerate(rows):
        pred = int(probs[i] >= threshold)
        predictions.append({
            "category": categories[i], "label": labels[i], "pred": pred,
            "probAd": round(float(probs[i]), 6), "text": texts[i],
        })
        if pred != labels[i]:
            errors.append({
                "category": categories[i], "label": labels[i], "pred": pred,
                "probAd": round(float(probs[i]), 6), "text": texts[i],
            })
    errors.sort(key=lambda e: -abs(e["probAd"] - threshold))

    scan_thresholds = sorted(set(
        [round(0.05 + 0.05 * i, 2) for i in range(19)]
        + [round(0.60 + 0.01 * i, 2) for i in range(31)]
        + [0.79]
    ))
    scan = threshold_scan(labels, [float(p) for p in probs], scan_thresholds)

    # ---------------- secondary: generated held-out test split ---------------- #
    gen_metrics = None
    gen_rows = []
    if Path(args.generated_test).exists():
        gen_rows = [json.loads(line) for line in open(args.generated_test, encoding="utf-8") if line.strip()]
        g_texts = [r["text"] for r in gen_rows]
        g_labels = [int(r["label"]) for r in gen_rows]
        g_probs = clf.probabilities(g_texts)
        gen_metrics = summarize(g_labels, g_probs, threshold)
        gen_metrics["byCategory"] = {}
        for cat in sorted(set(r["category"] for r in gen_rows)):
            idx = [i for i, r in enumerate(gen_rows) if r["category"] == cat]
            gm = compute_metrics([g_labels[i] for i in idx], [float(g_probs[i]) for i in idx], threshold)
            gen_metrics["byCategory"][cat] = {
                "n": len(idx), "precision": round(gm["precision"], 6), "recall": round(gm["recall"], 6),
                "fpr": round(gm["fpr"], 6), "accuracy": round(gm["accuracy"], 6),
            }
        gen_scan = threshold_scan(g_labels, [float(p) for p in g_probs], [0.5, 0.6, 0.7, 0.75, 0.78, 0.79, 0.8, 0.85, 0.9])

    # ---------------- environment + files ---------------- #
    import onnxruntime as ort
    import onnx as onnx_mod
    import numpy as np_mod

    try:
        import torch as torch_mod
        torch_version = torch_mod.__version__
    except Exception as exc:  # pragma: no cover
        torch_version = f"unavailable ({exc})"

    dyn_ops = sorted(op for op in op_counts if op in ("MatMulInteger", "ConvInteger", "DynamicQuantizeLinear", "DequantizeLinear"))
    quantization = "int8-dynamic" if any(op in op_counts for op in ("MatMulInteger", "ConvInteger", "DynamicQuantizeLinear")) else "fp32"

    sha = sha256_file(model_path)
    size_bytes = model_path.stat().st_size
    meta = {
        "name": "AdeonaTinyCNN",
        "version": "1.0.0",
        "maxLength": int(vocab.get("maxLength", MAX_LENGTH)),
        "vocabSize": len(vocab["tokens"]),
        "embeddingDim": 64,
        "architecture": "CharTextCNN(kernels=2,3,4,5,channels=96)",
        "quantization": quantization,
        "threshold": threshold,
        "inputName": "input_ids",
        "outputName": "logits",
        "labels": list(LABELS),
        "modelSha256": sha,
        "sizeBytes": size_bytes,
        "metrics": {
            "accuracy": round(metrics["accuracy"], 6),
            "precision": round(metrics["precision"], 6),
            "recall": round(metrics["recall"], 6),
            "f1": round(metrics["f1"], 6),
            "macroF1": round(metrics["macroF1"], 6),
            "falsePositiveRate": round(metrics["falsePositiveRate"], 6),
            "falseNegativeRate": round(metrics["falseNegativeRate"], 6),
            "auc": round(metrics["auc"], 6),
            "threshold": threshold,
            "testSamples": len(rows),
        },
    }
    save_json(meta, Path(args.meta_out))

    full = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "model": {
            "path": str(model_path),
            "sha256": sha,
            "sizeBytes": size_bytes,
            "opsetImports": opset_imports,
            "ops": dict(sorted(op_counts.items())),
            "vacuouslyQuantized": bool(dyn_ops),
            "dynamicQuantizedOps": dyn_ops,
            "input": {"name": inp.name, "type": inp.type, "shape": list(inp.shape)},
            "output": {"name": out.name, "type": out.type, "shape": list(out.shape)},
            "providers": clf.session.get_providers(),
        },
        "threshold": threshold,
        "testCases": {
            "path": str(test_path),
            "sha256": sha256_file(test_path),
            "samples": len(rows),
            "labelCounts": {("ad" if k == 1 else "normal"): v for k, v in sorted(Counter(labels).items())},
            "metrics": metrics,
            "byCategory": by_category,
            "errors": errors,
        },
        "thresholdScan": scan,
        "generatedTest": gen_metrics,
        "generatedTestThresholdScan": gen_scan if gen_metrics else None,
        "vocab": {"path": str(vocab_path), "sha256": sha256_file(vocab_path), "sizeBytes": vocab_path.stat().st_size,
                  "vocabSize": len(vocab["tokens"])},
        "environment": {
            "python": platform.python_version(),
            "numpy": np_mod.__version__,
            "onnxruntime": ort.__version__,
            "onnx": onnx_mod.__version__,
            "torch": torch_version,
        },
        "elapsedSeconds": round(time.time() - t0, 2),
    }
    save_json(full, Path(args.metrics_out))
    save_json(predictions, ARTIFACTS_DIR / "test_predictions.json")
    save_json(scan, ARTIFACTS_DIR / "threshold_scan.json")
    if gen_metrics is not None:
        save_json({"threshold": threshold, "rows": gen_metrics}, ARTIFACTS_DIR / "generated_test_metrics.json")

    print("=== curated test_cases @ threshold", threshold, "===")
    print(f"n={len(rows)}  acc={metrics['accuracy']:.4f}  P={metrics['precision']:.4f}  R={metrics['recall']:.4f}  "
          f"F1={metrics['f1']:.4f}  macroF1={metrics['macroF1']:.4f}  FPR={metrics['falsePositiveRate']:.4f}  "
          f"FNR={metrics['falseNegativeRate']:.4f}  AUC={metrics['auc']:.4f}")
    print(f"confusion: TN={metrics['tn']} FP={metrics['fp']} FN={metrics['fn']} TP={metrics['tp']}")
    for cat, cm in by_category.items():
        print(f"  {cat:16s} n={cm['n']:3d} predAd={cm['predAd']:3d} acc={cm['accuracy']:.3f} P={cm['precision']:.3f} "
              f"R={cm['recall']:.3f} FPR={cm['fpr']:.3f} meanP={cm['meanProbabilityAd']:.3f}")
    if errors:
        print(f"--- {len(errors)} errors ---")
        for e in errors:
            print(f"  [{e['category']}] label={e['label']} pred={e['pred']} p={e['probAd']:.3f} :: {e['text'][:90]}")
    if gen_metrics is not None:
        print(f"=== generated test split ({len(gen_rows)}) @ {threshold}: acc={gen_metrics['accuracy']:.4f} "
              f"P={gen_metrics['precision']:.4f} R={gen_metrics['recall']:.4f} F1={gen_metrics['f1']:.4f} "
              f"FPR={gen_metrics['falsePositiveRate']:.4f} FNR={gen_metrics['falseNegativeRate']:.4f} AUC={gen_metrics['auc']:.4f}")
    print("best scan rows near target:")
    ok = [s for s in scan if s["fpr"] <= 0.05 and s["recall"] >= 0.85]
    print("  thresholds meeting FPR<=5% & recall>=85%:", [s["threshold"] for s in ok][:5], "...", [s["threshold"] for s in ok][-5:] if ok else [])
    for s in scan:
        if s["threshold"] in (0.7, 0.75, 0.78, 0.79, 0.8, 0.85):
            print(f"  t={s['threshold']:.2f} P={s['precision']:.4f} R={s['recall']:.4f} F1={s['f1']:.4f} FPR={s['fpr']:.4f} FNR={s['fnr']:.4f} TP={s['tp']} FP={s['fp']} FN={s['fn']}")
    print(f"wrote {args.metrics_out} and {args.meta_out} in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()

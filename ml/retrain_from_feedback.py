#!/usr/bin/env python3
"""Fine-tune the released ADeona model with one round of accepted user feedback.

Baseline: app/src/main/assets/ai/{ad_classifier.onnx, vocab.json, model_meta.json}
  * frozen vocabulary (same 1319 tokens; the ONNX interface must stay identical)
  * warm-start weights loaded from the baseline FP32 ONNX graph (no new architecture)
  * the current released baseline was itself trained on data_v5_nodebias (42k synthetic
    + public corpus train, val 4k, test 4k).  Feedback rows are mixed into the train
    split via train.py --extra-train (which re-checks them against val, curated275,
    locked600 and public holdout) and repeated with --extra-train-repeat so a handful
    of rows actually influence the updates.

Pipeline (all writes go to --out-dir / --work-dir, never to app assets):
  1. train.py  (frozen vocab + warm-start ONNX + extra feedback rows)
  2. export_onnx.py --asset-format fp32  -> FP32 ONNX only (no ConvInteger/MatMulInteger;
     Android onnxruntime 1.18 cannot run the quantized graph)
  3. evaluate the exported candidate ONNX batch=1 (ORT CPU, softmax(logits)[1]) at the
     unchanged threshold from the baseline meta (0.75), produce model_meta.json
     (version = baseline patch+1), metrics.json and gate_report.json.
  4. Gates (must ALL pass, else exit code 3 and nothing may be published):
       old275  (original 269 rows AND curated275): recall >= 0.90, FPR <= 0.02, AUC >= 0.99
       locked600:                                   recall >= 0.85, FPR <= 0.03, AUC >= 0.99
       publicHoldoutEnglish (469 rows):             recall >= 0.85, FPR <= 0.03, AUC >= 0.99
       generatedTest (data-dir/test.jsonl, 4000):   recall >= 0.90, FPR <= 0.03, AUC >= 0.99
       interface: input_ids int64 [1,160] -> logits float [1,2], opset <= 17, FP32 only,
                  assets total <= 4 MB.
Exit codes: 0 pass (or --allow-gate-failure smoke), 2 config error, 3 gate failure.

This script never touches app/src/main/assets/ai; prepare_release.py does the copy
only after the gate report says pass.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import onnxruntime as ort

from common import (
    ARTIFACTS_DIR, ASSETS_AI_DIR, LABELS, MAX_LENGTH, ML_DIR,
    load_json, read_jsonl, save_json,
)
from evaluate_v5 import (
    LOCKED_PATH, PUBLIC_DIR, Scorer, compact_metrics, errors_of, group_metrics,
    infer_arch_from_onnx, is_english, sha256_file, summarize,
)

MODEL_FILE = "ad_classifier.onnx"
VOCAB_FILE = "vocab.json"
META_FILE = "model_meta.json"
MAX_ASSET_BYTES = 4 * 1024 * 1024
QUANT_OPS = {"DynamicQuantizeLinear", "MatMulInteger", "ConvInteger", "QLinearMatMul", "QLinearConv",
             "QGemm", "QLinearAdd", "DequantizeLinear"}
EXIT_GATE_FAILED = 3
EXIT_CONFIG = 2

GATES = {
    "old275": {"recallMin": 0.90, "fprMax": 0.02, "aucMin": 0.99,
               "datasets": ["old269", "curated275"]},
    "locked600": {"recallMin": 0.85, "fprMax": 0.03, "aucMin": 0.99, "datasets": ["locked600"]},
    "publicHoldoutEnglish": {"recallMin": 0.85, "fprMax": 0.03, "aucMin": 0.99,
                             "datasets": ["publicHoldoutEnglish"]},
    "generatedTest": {"recallMin": 0.90, "fprMax": 0.03, "aucMin": 0.99, "datasets": ["generatedTest"]},
}


def parse_version(v: str) -> tuple[int, int, int]:
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", str(v).strip())
    if not m:
        raise ValueError(f"invalid semantic version: {v!r}")
    return tuple(int(x) for x in m.groups())


def bump_patch(v: str) -> str:
    a, b, c = parse_version(v)
    return f"{a}.{b}.{c + 1}"


def limit_rows(rows: list[dict], limit: int) -> list[dict]:
    """Deterministic stratified subset for smoke runs (limit<=0 keeps everything)."""
    if limit <= 0 or len(rows) <= limit:
        return rows
    pos = [r for r in rows if int(r["label"]) == 1]
    neg = [r for r in rows if int(r["label"]) == 0]
    n_pos = min(len(pos), max(1, limit // 2))
    n_neg = min(len(neg), limit - n_pos)
    return pos[:n_pos] + neg[:n_neg]


def check_interface(onnx_path: Path, vocab_path: Path) -> dict:
    import onnx
    m = onnx.load(str(onnx_path))
    opsets = [int(o.version) for o in m.opset_import if (o.domain or "ai.onnx") in ("", "ai.onnx")]
    max_opset = max(opsets) if opsets else None
    ops = sorted({n.op_type for n in m.graph.node})
    quant_ops = sorted(set(ops) & QUANT_OPS)
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0]
    out = sess.get_outputs()[0]
    checks = {
        "inputName": inp.name == "input_ids",
        "inputTypeInt64": "int64" in str(inp.type),
        "inputShape_1_160": list(inp.shape) == [1, MAX_LENGTH],
        "outputName": out.name == "logits",
        "outputTypeFloat": "float" in str(out.type),
        "outputShape_1_2": list(out.shape) == [1, 2],
        "opsetAtMost17": max_opset is not None and max_opset <= 17,
        "fp32OnlyNoQuantOps": len(quant_ops) == 0,
    }
    return {
        "opset": max_opset,
        "irVersion": int(m.ir_version),
        "input": {"name": inp.name, "type": inp.type, "shape": list(inp.shape)},
        "output": {"name": out.name, "type": out.type, "shape": list(out.shape)},
        "ops": ops,
        "quantOpsFound": quant_ops,
        "ortVersion": ort.__version__,
        "checks": checks,
        "pass": all(checks.values()),
    }


def run_step(cmd: list[str]) -> int:
    print("$", " ".join(str(c) for c in cmd), flush=True)
    proc = subprocess.run(cmd, cwd=str(ML_DIR))
    return proc.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Retrain candidate from accepted feedback and run release gates")
    ap.add_argument("--baseline-dir", type=str, default=str(ASSETS_AI_DIR))
    ap.add_argument("--feedback", type=str, default=str(ML_DIR / "data" / "feedback_round.jsonl"))
    ap.add_argument("--data-dir", type=str, default=str(ML_DIR / "data_v5_nodebias"))
    ap.add_argument("--out-dir", type=str, default=str(ARTIFACTS_DIR / "release_candidate"))
    ap.add_argument("--work-dir", type=str, default=str(ARTIFACTS_DIR / "release_work"))
    ap.add_argument("--version", type=str, default="", help="new model version (default: baseline patch+1)")
    ap.add_argument("--threshold", type=float, default=None,
                    help="decision threshold (default: unchanged baseline meta threshold, 0.75)")
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--batch-size", type=int, default=256)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--weight-decay", type=float, default=1e-4)
    ap.add_argument("--dropout", type=float, default=0.35)
    ap.add_argument("--label-smoothing", type=float, default=0.05)
    ap.add_argument("--token-dropout", type=float, default=0.25)
    ap.add_argument("--patience", type=int, default=2)
    ap.add_argument("--extra-train-repeat", type=int, default=10)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--seed", type=int, default=20241221)
    ap.add_argument("--from-scratch", action="store_true",
                    help="do not warm-start from the baseline ONNX (train from random init)")
    ap.add_argument("--rebuild-vocab", action="store_true",
                    help="with --from-scratch: rebuild vocab from train instead of using the baseline vocab")
    ap.add_argument("--eval-limit", type=int, default=0,
                    help="smoke only: evaluate a stratified subset of N rows per dataset (0 = all)")
    ap.add_argument("--allow-gate-failure", action="store_true",
                    help="smoke only: exit 0 even if gates fail (report still records allGatesPass=false)")
    args = ap.parse_args()
    t0 = time.time()

    baseline_dir = Path(args.baseline_dir)
    out_dir = Path(args.out_dir)
    work_dir = Path(args.work_dir)
    data_dir = Path(args.data_dir)
    feedback_path = Path(args.feedback)
    for req in (baseline_dir / MODEL_FILE, baseline_dir / VOCAB_FILE, baseline_dir / META_FILE):
        if not req.exists():
            print(f"[retrain] missing baseline file: {req}", file=sys.stderr)
            return EXIT_CONFIG
    for req in (data_dir / "train.jsonl", data_dir / "val.jsonl", data_dir / "test.jsonl"):
        if not req.exists():
            print(f"[retrain] missing dataset file: {req}", file=sys.stderr)
            return EXIT_CONFIG
    if not feedback_path.exists():
        print(f"[retrain] missing feedback file: {feedback_path}", file=sys.stderr)
        return EXIT_CONFIG

    baseline_meta = load_json(baseline_dir / META_FILE)
    baseline_vocab = load_json(baseline_dir / VOCAB_FILE)
    baseline_version = str(baseline_meta.get("version", ""))
    try:
        base_tuple = parse_version(baseline_version)
    except ValueError as exc:
        print(f"[retrain] baseline meta version invalid: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    version = args.version.strip() or bump_patch(baseline_version)
    try:
        new_tuple = parse_version(version)
    except ValueError as exc:
        print(f"[retrain] --version invalid: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    if new_tuple <= base_tuple:
        print(f"[retrain] new version {version} must be greater than baseline {baseline_version}", file=sys.stderr)
        return EXIT_CONFIG
    threshold = float(args.threshold if args.threshold is not None else baseline_meta.get("threshold", 0.75))
    if not (0.0 < threshold < 1.0):
        print(f"[retrain] threshold out of range: {threshold}", file=sys.stderr)
        return EXIT_CONFIG

    baseline_arch = infer_arch_from_onnx(baseline_dir / MODEL_FILE)
    embed_dim = int(baseline_meta.get("embeddingDim") or baseline_arch.get("embeddingDim") or 128)
    channels = int(baseline_arch.get("channels") or 160)
    kernels = baseline_arch.get("kernels") or [2, 3, 4, 5]
    kernels_str = ",".join(str(k) for k in kernels)
    print(f"[retrain] baseline {baseline_version} ({baseline_dir}) -> new version {version}; "
          f"arch embed={embed_dim} channels={channels} kernels={kernels_str}; threshold={threshold}")

    feedback_rows = read_jsonl(feedback_path)
    feedback_valid = 0
    for r in feedback_rows:
        if isinstance(r, dict) and int(r.get("label", -1)) == 1 and str(r.get("text", "")).strip():
            feedback_valid += 1
    if feedback_valid == 0:
        print(f"[retrain] feedback file has no usable label=1 rows: {feedback_path}", file=sys.stderr)
        return EXIT_CONFIG
    print(f"[retrain] feedback rows={len(feedback_rows)} usable={feedback_valid}")

    # clean previous candidate artifacts in out/work dirs (they are scratch dirs, not app assets)
    for d in (out_dir, work_dir):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)

    # ---- 1) fine-tune -------------------------------------------------------------
    vocab_arg = str(work_dir / "vocab.json")
    train_cmd = [
        sys.executable, str(ML_DIR / "train.py"),
        "--data-dir", str(data_dir), "--out-dir", str(work_dir),
        "--epochs", str(args.epochs), "--batch-size", str(args.batch_size), "--lr", str(args.lr),
        "--weight-decay", str(args.weight_decay), "--label-smoothing", str(args.label_smoothing),
        "--dropout", str(args.dropout), "--token-dropout", str(args.token_dropout),
        "--threshold", str(threshold), "--threads", str(args.threads), "--seed", str(args.seed),
        "--embed-dim", str(embed_dim), "--channels", str(channels), "--kernels", kernels_str,
        "--patience", str(args.patience),
        "--extra-train", str(feedback_path), "--extra-train-repeat", str(args.extra_train_repeat),
    ]
    if args.rebuild_vocab:
        train_cmd += ["--max-vocab", str(len(baseline_vocab.get("tokens", [])))]
    else:
        train_cmd += ["--vocab", str(baseline_dir / VOCAB_FILE)]
    if not args.from_scratch:
        train_cmd += ["--init-from-onnx", str(baseline_dir / MODEL_FILE)]
    code = run_step(train_cmd)
    if code != 0:
        print(f"[retrain] train.py failed with exit {code}", file=sys.stderr)
        return 1

    # ---- 2) export FP32 ONNX into the candidate dir --------------------------------
    export_cmd = [
        sys.executable, str(ML_DIR / "export_onnx.py"),
        "--checkpoint", str(work_dir / "best_model.pt"), "--vocab", str(work_dir / "vocab.json"),
        "--out-dir", str(out_dir), "--assets-dir", str(out_dir),
        "--asset-format", "fp32", "--opset", "17",
    ]
    code = run_step(export_cmd)
    if code != 0:
        print(f"[retrain] export_onnx.py failed with exit {code}", file=sys.stderr)
        return 1
    # the int8 experiment is never shipped; keep the candidate dir focused
    int8_path = out_dir / "ad_classifier_int8.onnx"
    if int8_path.exists():
        int8_path.unlink()
    # export_onnx writes the fp32 graph as ad_classifier_fp32.onnx and copies it to
    # ad_classifier.onnx (assets-dir = out-dir); remove the duplicate name.
    fp32_dup = out_dir / "ad_classifier_fp32.onnx"
    if fp32_dup.exists() and (out_dir / MODEL_FILE).exists():
        if sha256_file(fp32_dup) == sha256_file(out_dir / MODEL_FILE):
            fp32_dup.unlink()
        else:
            print("[retrain] fp32 copy mismatch; keeping both files", file=sys.stderr)

    onnx_path = out_dir / MODEL_FILE
    vocab_path = out_dir / VOCAB_FILE
    vocab = load_json(vocab_path)
    interface = check_interface(onnx_path, vocab_path)
    print(f"[retrain] interface check: pass={interface['pass']} input={interface['input']} "
          f"output={interface['output']} opset={interface['opset']} quantOps={interface['quantOpsFound']}")

    # ---- 3) evaluate the exported candidate ONNX batch=1 ---------------------------
    scorer = Scorer(onnx_path, vocab)
    curated = limit_rows(load_json(ML_DIR / "test_cases.json"), args.eval_limit)
    old269 = limit_rows(load_json(ML_DIR / "test_cases.json")[:269], args.eval_limit)
    locked = limit_rows(load_json(LOCKED_PATH), args.eval_limit)
    holdout_all = read_jsonl(PUBLIC_DIR / "public_holdout.jsonl")
    holdout_en = limit_rows([r for r in holdout_all if is_english(r["text"])], args.eval_limit)
    gen_test = limit_rows(read_jsonl(data_dir / "test.jsonl"), args.eval_limit)
    val_rows = limit_rows(read_jsonl(data_dir / "val.jsonl"), args.eval_limit)

    sets = {
        "curated275": curated, "old269": old269, "locked600": locked,
        "publicHoldoutEnglish": holdout_en, "generatedTest": gen_test, "val": val_rows,
    }
    print(f"[retrain] scoring {', '.join(f'{k}={len(v)}' for k, v in sets.items())} (batch=1, ORT CPU) ...", flush=True)
    probs = {name: scorer.score_rows(rows) for name, rows in sets.items()}
    metrics = {name: summarize(rows, probs[name], threshold) for name, rows in sets.items()}

    # ---- 4) gates -----------------------------------------------------------------
    gate_report: dict = {"threshold": threshold, "gates": {}, "smokeSubset": args.eval_limit > 0}
    for gate_name, spec in GATES.items():
        per_ds = {}
        for ds in spec["datasets"]:
            m = metrics[ds]
            per_ds[ds] = {
                "samples": m["samples"],
                "recall": round(m["recall"], 6), "fpr": round(m["fpr"], 6), "auc": round(m["auc"], 6),
                "recallPass": m["recall"] >= spec["recallMin"],
                "fprPass": m["fpr"] <= spec["fprMax"],
                "aucPass": m["auc"] >= spec["aucMin"],
                "pass": (m["recall"] >= spec["recallMin"] and m["fpr"] <= spec["fprMax"]
                         and m["auc"] >= spec["aucMin"]),
            }
        gate_report["gates"][gate_name] = {
            "recallMin": spec["recallMin"], "fprMax": spec["fprMax"], "aucMin": spec["aucMin"],
            "datasets": per_ds, "pass": all(v["pass"] for v in per_ds.values()),
        }

    # candidate meta (for the size budget and the asset SHA256)
    cur_m = metrics["curated275"]
    architecture = f"CharTextCNN(kernels={kernels_str},channels={channels})"
    meta = {
        "name": baseline_meta.get("name", "AdeonaTinyCNN"),
        "version": version,
        "maxLength": int(vocab.get("maxLength", MAX_LENGTH)),
        "vocabSize": len(vocab["tokens"]),
        "embeddingDim": embed_dim,
        "architecture": architecture,
        "quantization": "fp32",
        "threshold": threshold,
        "inputName": interface["input"]["name"],
        "outputName": interface["output"]["name"],
        "labels": list(LABELS),
        "modelSha256": sha256_file(onnx_path),
        "sizeBytes": onnx_path.stat().st_size,
        "metrics": {
            "accuracy": round(cur_m["accuracy"], 6),
            "precision": round(cur_m["precision"], 6),
            "recall": round(cur_m["recall"], 6),
            "f1": round(cur_m["f1"], 6),
            "macroF1": round(cur_m["macroF1"], 6),
            "falsePositiveRate": round(cur_m["fpr"], 6),
            "falseNegativeRate": round(cur_m["fnr"], 6),
            "auc": round(cur_m["auc"], 6),
            "threshold": threshold,
            "testSamples": cur_m["samples"],
        },
    }
    save_json(meta, out_dir / META_FILE)
    total_assets = onnx_path.stat().st_size + vocab_path.stat().st_size + (out_dir / META_FILE).stat().st_size
    gate_report["interface"] = interface
    gate_report["assets"] = {
        "onnx": {"file": MODEL_FILE, "sha256": sha256_file(onnx_path), "sizeBytes": onnx_path.stat().st_size},
        "vocab": {"file": VOCAB_FILE, "sha256": sha256_file(vocab_path), "sizeBytes": vocab_path.stat().st_size},
        "meta": {"file": META_FILE, "sha256": sha256_file(out_dir / META_FILE),
                 "sizeBytes": (out_dir / META_FILE).stat().st_size},
        "totalBytes": total_assets, "budgetBytes": MAX_ASSET_BYTES, "pass": total_assets <= MAX_ASSET_BYTES,
    }
    gate_report["allPass"] = (all(g["pass"] for g in gate_report["gates"].values())
                              and interface["pass"] and gate_report["assets"]["pass"])
    gate_report["failed"] = [k for k, g in gate_report["gates"].items() if not g["pass"]]
    if not interface["pass"]:
        gate_report["failed"].append("interface")
    if not gate_report["assets"]["pass"]:
        gate_report["failed"].append("assets")
    save_json(gate_report, out_dir / "gate_report.json")

    # ---- metrics.json ---------------------------------------------------------------
    hist_path = work_dir / "train_history.json"
    train_hist = load_json(hist_path) if hist_path.exists() else {}
    cur_errors = errors_of(sets["curated275"], probs["curated275"], threshold)
    locked_errors = errors_of(sets["locked600"], probs["locked600"], threshold, "id")
    holdout_errors = errors_of(sets["publicHoldoutEnglish"], probs["publicHoldoutEnglish"], threshold, "template_id")
    gen_errors = errors_of(sets["generatedTest"], probs["generatedTest"], threshold)[:40]
    metrics_json = {
        "version": version,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "threshold": threshold,
        "protocol": ("Retrain candidate scored batch=1 with onnxruntime CPU softmax(logits)[1] on the exported "
                     "ONNX in this directory. Feedback rows were taken only from ml/data/feedback_round.jsonl "
                     "produced by consume_feedback.py (label=1, source=missed_ad, overlap-quarantined); locked600, "
                     "public holdout and curated275 were never used for training, vocabulary, checkpoint selection "
                     "or threshold fitting. Threshold stays at the baseline meta value (0.75). "
                     + ("SMOKE RUN: datasets were stratified subsets (--eval-limit); numbers are not release evidence."
                        if args.eval_limit > 0 else "")),
        "baseline": {
            "version": baseline_version,
            "onnxSha256": baseline_meta.get("modelSha256"),
            "sizeBytes": baseline_meta.get("sizeBytes"),
        },
        "feedback": {"file": str(feedback_path), "rows": len(feedback_rows), "usableLabel1Rows": feedback_valid,
                     "extraTrainRepeat": args.extra_train_repeat},
        "training": {
            "dataDir": str(data_dir), "epochs": args.epochs, "lr": args.lr, "batchSize": args.batch_size,
            "seed": args.seed, "warmStartFromBaselineOnnx": not args.from_scratch,
            "freezeVocab": not args.rebuild_vocab,
            "bestEpoch": train_hist.get("bestEpoch"), "epochsTrained": train_hist.get("epochsTrained"),
            "totalSeconds": train_hist.get("totalSeconds"), "params": train_hist.get("params"),
            "vocabSize": train_hist.get("vocabSize"), "extraTrain": train_hist.get("extraTrain"),
            "history": train_hist.get("history"),
        },
        "assets": gate_report["assets"],
        "datasets": {},
        "gates": gate_report["gates"],
        "interface": interface,
        "allGatesPass": gate_report["allPass"],
        "failedGates": gate_report["failed"],
    }
    for name in ("curated275", "old269", "locked600", "publicHoldoutEnglish", "generatedTest", "val"):
        entry = {"metrics": compact_metrics(metrics[name])}
        if name in ("curated275", "locked600", "publicHoldoutEnglish", "generatedTest"):
            rows = sets[name]
            entry["byCategory"] = group_metrics(rows, probs[name], threshold, "category")
        metrics_json["datasets"][name] = entry
    metrics_json["datasets"]["curated275"]["errors"] = cur_errors
    metrics_json["datasets"]["locked600"]["errors"] = locked_errors
    metrics_json["datasets"]["publicHoldoutEnglish"]["errors"] = holdout_errors
    metrics_json["datasets"]["generatedTest"]["topErrors"] = gen_errors
    metrics_json["elapsedSeconds"] = round(time.time() - t0, 2)
    save_json(metrics_json, out_dir / "metrics.json")

    print("\n===== retrain candidate (batch=1, threshold %.2f) =====" % threshold)
    print(f"version {baseline_version} -> {version}; onnx={onnx_path} size={onnx_path.stat().st_size:,} B "
          f"sha256={meta['modelSha256']}")
    for name in ("curated275", "old269", "locked600", "publicHoldoutEnglish", "generatedTest", "val"):
        mm = metrics[name]
        print(f"{name:22s} n={mm['samples']:5d} acc={mm['accuracy']:.4f} P={mm['precision']:.4f} "
              f"R={mm['recall']:.4f} F1={mm['f1']:.4f} FPR={mm['fpr']:.4f} AUC={mm['auc']:.4f} "
              f"[TP{mm['tp']} FP{mm['fp']} TN{mm['tn']} FN{mm['fn']}]")
    for gate_name, g in gate_report["gates"].items():
        print(f"gate {gate_name}: {'PASS' if g['pass'] else 'FAIL'} -> "
              + ", ".join(f"{ds}={'PASS' if v['pass'] else 'FAIL'}(R {v['recall']:.4f} FPR {v['fpr']:.4f} AUC {v['auc']:.4f})"
                          for ds, v in g["datasets"].items()))
    print(f"gate interface: {'PASS' if interface['pass'] else 'FAIL'}; assets: "
          f"{'PASS' if gate_report['assets']['pass'] else 'FAIL'} ({total_assets:,} B) -> "
          f"ALL={'PASS' if gate_report['allPass'] else 'FAIL'} failed={gate_report['failed']}")
    print(f"candidate dir: {out_dir}")

    if gate_report["allPass"]:
        return 0
    if args.allow_gate_failure:
        print("[retrain] --allow-gate-failure (smoke): gates failed but exiting 0; DO NOT PUBLISH")
        return 0
    print("[retrain] GATES FAILED -> candidate must not be published (exit 3)", file=sys.stderr)
    return EXIT_GATE_FAILED


if __name__ == "__main__":
    sys.exit(main())

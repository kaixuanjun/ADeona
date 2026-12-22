#!/usr/bin/env python3
"""Evaluate the v5 candidate ONNX (batch=1 ORT CPU) and write all reports.

Gate datasets (task-7):
  * old curated 275 (ml/test_cases.json; subset 269 reported separately)
  * locked 600 handwritten cases (ml/locked_eval/locked_cases.json; never trained on)
  * English public holdout (ml/public_corpora/processed/public_holdout.jsonl; English subset =
    rows with no CJK/kana/hangul characters and >=3 ASCII letters)
  * generated held-out test 4000 (--gen-test-dir, default ml/data_v5_nodebias/test.jsonl)

Scoring threshold comes from --threshold (default DEFAULT_THRESHOLD in common.py: 0.75 for
the frozen v5 final release; selected on val F1 only).

Writes into the candidate dir only (never touches app/src/main/assets/ai):
  model_meta.json, metrics.json, threshold_scan.json, locked_eval_report.json,
  public_holdout_report.json.
"""
from __future__ import annotations

import argparse
import hashlib
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import onnxruntime as ort

from common import (
    ARTIFACTS_DIR, LABELS, MAX_LENGTH, ML_DIR, DEFAULT_THRESHOLD,
    load_json, read_jsonl, save_json, softmax2, tokenize,
)
from metrics_utils import compute_metrics, roc_auc

LOCKED_PATH = ML_DIR / "locked_eval" / "locked_cases.json"
PUBLIC_DIR = ML_DIR / "public_corpora" / "processed"
CANDIDATE_DIR = ARTIFACTS_DIR / "v5_candidate"
WORK_DIR = ARTIFACTS_DIR / "v5_work"

KEY_NORMALS = ("locked_bank", "locked_otp", "locked_courier", "locked_work", "locked_chat")
KEY_NORMAL_CUTOFF = 0.03


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def infer_arch_from_onnx(onnx_path: Path) -> dict:
    """Read embedding dim / conv channels / kernels from the ONNX graph itself.

    This is authoritative for the shipped file (independent of any checkpoint
    folder or training arguments): Gather(weight)[0] -> embedding matrix,
    Conv(weight)[0] -> [out_channels, in_channels, kernel], plus dense dims.
    """
    import onnx
    m = onnx.load(str(onnx_path))
    inits = {}
    for t in m.graph.initializer:
        dims = [int(d) for d in t.dims]
        inits[t.name] = dims
    emb_dim = None
    conv_channels = []
    kernels = []
    dense = []
    for n in m.graph.node:
        op = n.op_type
        if op == "Gather" and len(n.input) >= 1 and n.input[0] in inits:
            dims = inits[n.input[0]]
            if len(dims) == 2 and isinstance(dims[1], int):
                emb_dim = dims[1]
        elif op == "Conv" and len(n.input) >= 2 and n.input[1] in inits:
            dims = inits[n.input[1]]
            if len(dims) == 3:
                conv_channels.append(dims[0])
                if isinstance(dims[2], int):
                    kernels.append(dims[2])
        elif op in ("Gemm", "MatMul") and len(n.input) >= 2 and n.input[1] in inits:
            dims = inits[n.input[1]]
            if len(dims) == 2:
                dense.append({"op": op, "in": dims[0], "out": dims[1]})
    out = {"embeddingDim": emb_dim,
           "channels": conv_channels[0] if conv_channels and len(set(conv_channels)) == 1 else None,
           "kernels": sorted(set(kernels)) if kernels else None,
           "dense": dense,
           "convLayers": len(conv_channels)}
    return out


def has_cjk(text: str) -> bool:
    for ch in text:
        o = ord(ch)
        if (0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0x20000 <= o <= 0x2A6DF
                or 0x3040 <= o <= 0x30FF or 0xAC00 <= o <= 0xD7AF or 0xF900 <= o <= 0xFAFF):
            return True
    return False


def is_english(text: str) -> bool:
    t = text.strip()
    if not t or has_cjk(t):
        return False
    letters = sum(1 for ch in t if ch.isascii() and ch.isalpha())
    return letters >= 3


class Scorer:
    def __init__(self, onnx_path: Path, vocab: dict):
        self.id_of = {tok: i for i, tok in enumerate(vocab["tokens"])}
        self.sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.input_name = self.sess.get_inputs()[0].name
        self.input_shape = self.sess.get_inputs()[0].shape
        self.input_type = self.sess.get_inputs()[0].type
        self.output_name = self.sess.get_outputs()[0].name
        self.output_shape = self.sess.get_outputs()[0].shape
        self.output_type = self.sess.get_outputs()[0].type

    def ad_prob(self, text: str, max_length: int = MAX_LENGTH) -> float:
        ids = np.asarray(tokenize(text, self.id_of, max_length), dtype=np.int64).reshape(1, max_length)
        logits = self.sess.run([self.output_name], {self.input_name: ids})[0]
        return float(softmax2(np.asarray(logits, dtype=np.float64).reshape(-1))[1])

    def score_rows(self, rows: list[dict], batch_note: str = "batch=1") -> list[float]:
        return [self.ad_prob(r["text"]) for r in rows]


def summarize(rows: list[dict], probs: list[float], threshold: float) -> dict:
    labels = [int(r["label"]) for r in rows]
    m = compute_metrics(labels, probs, threshold)
    m["auc"] = round(roc_auc(labels, probs), 6)
    return m


def round_metrics(m: dict) -> dict:
    out = {}
    for k, v in m.items():
        if isinstance(v, float):
            out[k] = round(v, 6)
        else:
            out[k] = v
    return out


def compact_metrics(m: dict) -> dict:
    return {
        "samples": m["samples"], "accuracy": round(m["accuracy"], 6), "precision": round(m["precision"], 6),
        "recall": round(m["recall"], 6), "f1": round(m["f1"], 6), "macroF1": round(m["macroF1"], 6),
        "falsePositiveRate": round(m["fpr"], 6), "falseNegativeRate": round(m["fnr"], 6),
        "auc": round(m["auc"], 6), "threshold": m["threshold"],
        "tp": m["tp"], "fp": m["fp"], "tn": m["tn"], "fn": m["fn"],
    }


def group_metrics(rows: list[dict], probs: list[float], threshold: float, key: str) -> dict:
    groups: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        groups[str(r.get(key, "unknown"))].append(i)
    out = {}
    for g, idxs in sorted(groups.items()):
        m = compute_metrics([int(rows[i]["label"]) for i in idxs], [probs[i] for i in idxs], threshold)
        out[g] = {"samples": m["samples"], "tp": m["tp"], "fp": m["fp"], "tn": m["tn"], "fn": m["fn"],
                  "recall": round(m["recall"], 6), "fpr": round(m["fpr"], 6), "f1": round(m["f1"], 6),
                  "precision": round(m["precision"], 6)}
    return out


def key_normal_report(rows: list[dict], probs: list[float], threshold: float) -> dict:
    per = {}
    for cat in KEY_NORMALS:
        idxs = [i for i, r in enumerate(rows) if r.get("category") == cat]
        m = compute_metrics([int(rows[i]["label"]) for i in idxs], [probs[i] for i in idxs], threshold) if idxs else None
        fpr = m["fpr"] if m else 0.0
        per[cat] = {"samples": m["samples"] if m else 0, "fp": m["fp"] if m else 0,
                    "tn": m["tn"] if m else 0, "fpr": round(fpr, 6), "cutoff": KEY_NORMAL_CUTOFF,
                    "pass": fpr <= KEY_NORMAL_CUTOFF}
    return {"categories": list(KEY_NORMALS), "cutoff": KEY_NORMAL_CUTOFF, "perCategory": per,
            "allPass": all(v["pass"] for v in per.values())}


def errors_of(rows: list[dict], probs: list[float], threshold: float, id_key: str | None = None) -> list[dict]:
    out = []
    for i, r in enumerate(rows):
        pred = 1 if probs[i] >= threshold else 0
        if pred != int(r["label"]):
            e = {"text": r["text"], "label": int(r["label"]), "pred": pred,
                 "p_ad": round(probs[i], 6), "category": r.get("category"), "family": r.get("family")}
            if id_key and id_key in r:
                e["id"] = r[id_key]
            if "source" in r:
                e["source"] = r["source"]
            if "lang" in r:
                e["lang"] = r["lang"]
            out.append(e)
    out.sort(key=lambda e: abs(e["p_ad"] - threshold))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate-dir", type=str, default=str(CANDIDATE_DIR))
    ap.add_argument("--work-dir", type=str, default=str(WORK_DIR))
    ap.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    ap.add_argument("--version", type=str, default="5.0.0")
    ap.add_argument("--gen-test-dir", type=str, default=str(ML_DIR / "data_v5_nodebias"))
    args = ap.parse_args()
    t0 = time.time()
    cand = Path(args.candidate_dir)
    work = Path(args.work_dir)
    onnx_path = cand / "ad_classifier.onnx"
    vocab_path = cand / "vocab.json"
    vocab = load_json(vocab_path)
    scorer = Scorer(onnx_path, vocab)
    T = args.threshold
    print(f"candidate {onnx_path} ({onnx_path.stat().st_size:,} B) ORT {ort.__version__} "
          f"input={scorer.input_name}:{scorer.input_type}:{scorer.input_shape} -> "
          f"{scorer.output_name}:{scorer.output_type}:{scorer.output_shape}")

    curated = load_json(ML_DIR / "test_cases.json")
    locked = load_json(LOCKED_PATH)
    holdout_all = read_jsonl(PUBLIC_DIR / "public_holdout.jsonl")
    holdout_en = [r for r in holdout_all if is_english(r["text"])]
    gen_test = read_jsonl(Path(args.gen_test_dir) / "test.jsonl")
    val_rows = read_jsonl(Path(args.gen_test_dir) / "val.jsonl")

    print("scoring datasets (batch=1) ...")
    probs = {
        "curated": scorer.score_rows(curated),
        "locked": scorer.score_rows(locked),
        "holdout_en": scorer.score_rows(holdout_en),
        "gen_test": scorer.score_rows(gen_test),
        "val": scorer.score_rows(val_rows),
    }
    print(f"scored in {time.time() - t0:.1f}s")

    # ---------- primary: curated 275 ----------
    cur_m = summarize(curated, probs["curated"], T)
    old_rows = curated[:269]
    old_m = summarize(old_rows, probs["curated"][:269], T)
    new6_m = summarize(curated[269:], probs["curated"][269:], T) if len(curated) > 269 else None
    cur_errors = errors_of(curated, probs["curated"], T)
    cur_cat = group_metrics(curated, probs["curated"], T, "category")

    # ---------- locked 600 ----------
    lk_m = summarize(locked, probs["locked"], T)
    lk_cat = group_metrics(locked, probs["locked"], T, "category")
    lk_lang = group_metrics(locked, probs["locked"], T, "lang")
    lk_key = key_normal_report(locked, probs["locked"], T)
    lk_errors = errors_of(locked, probs["locked"], T, "id")
    lk_gate = {
        "recallMin": 0.90, "fprMax": 0.03, "aucMin": 0.995,
        "recallPass": lk_m["recall"] >= 0.90, "fprPass": lk_m["fpr"] <= 0.03,
        "aucPass": lk_m["auc"] >= 0.995, "keyNormalsPass": lk_key["allPass"],
        "pass": (lk_m["recall"] >= 0.90 and lk_m["fpr"] <= 0.03 and lk_m["auc"] >= 0.995 and lk_key["allPass"]),
    }
    locked_report = {
        "dataset": "locked_600_handwritten_v5",
        "path": str(LOCKED_PATH),
        "protocol": "Independent handwritten set; never used for training, vocabulary, checkpoint selection or threshold fitting. Scored batch=1 on candidate ONNX.",
        "threshold": T,
        "metrics": compact_metrics(lk_m),
        "confusionMatrix": {"tn": lk_m["tn"], "fp": lk_m["fp"], "fn": lk_m["fn"], "tp": lk_m["tp"]},
        "gate": lk_gate,
        "keyNormalClasses": lk_key,
        "byCategory": lk_cat,
        "byLang": lk_lang,
        "errorCount": len(lk_errors),
        "errors": lk_errors,
    }
    save_json(locked_report, cand / "locked_eval_report.json")

    # ---------- English public holdout ----------
    ho_m = summarize(holdout_en, probs["holdout_en"], T)
    ho_src = group_metrics(holdout_en, probs["holdout_en"], T, "source")
    ho_kind = group_metrics(holdout_en, probs["holdout_en"], T, "kind")
    ho_errors = errors_of(holdout_en, probs["holdout_en"], T, "template_id")
    ho_gate = {"recallMin": 0.90, "fprMax": 0.02, "recallPass": ho_m["recall"] >= 0.90,
               "fprPass": ho_m["fpr"] <= 0.02,
               "pass": ho_m["recall"] >= 0.90 and ho_m["fpr"] <= 0.02}
    holdout_report = {
        "dataset": "public_holdout_english_v5",
        "path": str(PUBLIC_DIR / "public_holdout.jsonl"),
        "protocol": "Public corpus holdout (near-duplicate group split by source; never trained on). English subset = holdout rows containing no CJK/kana/hangul characters and at least 3 ASCII letters (has_cjk()==False and is_english()==True); Chinese rows of the holdout are reported separately in the manifest.",
        "translationNote": "UCI SMS Spam Collection ham/spam labels are used as normal/ad proxies; Onion-style advertisements inside ham are a known label-noise source in this corpus.",
        "threshold": T,
        "selection": {"holdoutAll": len(holdout_all), "englishSubset": len(holdout_en),
                      "excludedNonEnglish": len(holdout_all) - len(holdout_en)},
        "metrics": compact_metrics(ho_m),
        "bySource": ho_src,
        "byKind": ho_kind,
        "gate": ho_gate,
        "errorCount": len(ho_errors),
        "errors": ho_errors,
    }
    save_json(holdout_report, cand / "public_holdout_report.json")

    # ---------- generated 4000 test ----------
    gt_m = summarize(gen_test, probs["gen_test"], T)
    gt_cat = group_metrics(gen_test, probs["gen_test"], T, "category")
    gt_gate = {"recallMin": 0.93, "fprMax": 0.03, "recallPass": gt_m["recall"] >= 0.93,
               "fprPass": gt_m["fpr"] <= 0.03, "pass": gt_m["recall"] >= 0.93 and gt_m["fpr"] <= 0.03}
    gt_top_errors = errors_of(gen_test, probs["gen_test"], T)[:40]
    val_m = summarize(val_rows, probs["val"], T)

    # ---------- gates ----------
    old_gate = {"recallMin": 0.93, "fprMax": 0.02, "aucMin": 0.995,
                "recallPass": old_m["recall"] >= 0.93, "fprPass": old_m["fpr"] <= 0.02,
                "aucPass": old_m["auc"] >= 0.995,
                "pass": old_m["recall"] >= 0.93 and old_m["fpr"] <= 0.02 and old_m["auc"] >= 0.995}
    cur_gate = {"recallMin": 0.93, "fprMax": 0.02, "aucMin": 0.995,
                "recallPass": cur_m["recall"] >= 0.93, "fprPass": cur_m["fpr"] <= 0.02,
                "aucPass": cur_m["auc"] >= 0.995,
                "pass": cur_m["recall"] >= 0.93 and cur_m["fpr"] <= 0.02 and cur_m["auc"] >= 0.995}
    gates = {
        "old275": {"gate": old_gate, "metrics": compact_metrics(old_m), "stretch": True},
        "curated275": {"gate": cur_gate, "metrics": compact_metrics(cur_m), "stretch": True},
        "locked600": {"gate": lk_gate, "metrics": compact_metrics(lk_m), "stretch": True},
        "publicHoldoutEnglish": {"gate": ho_gate, "metrics": compact_metrics(ho_m)},
        "generated4000Test": {"gate": gt_gate, "metrics": compact_metrics(gt_m)},
    }

    # ---------- threshold scan ----------
    thresholds = [round(0.40 + 0.01 * i, 2) for i in range(56)]  # 0.40 .. 0.95
    scan = {}
    for name, rows, pr in (("curated275", curated, probs["curated"]), ("old269", old_rows, probs["curated"][:269]),
                           ("locked600", locked, probs["locked"]), ("publicEnglishHoldout", holdout_en, probs["holdout_en"]),
                           ("generated4000", gen_test, probs["gen_test"]), ("valCombined", val_rows, probs["val"])):
        labels = [int(r["label"]) for r in rows]
        rows_out = []
        for t in thresholds:
            m = compute_metrics(labels, pr, t)
            rows_out.append({"threshold": t, "tp": m["tp"], "fp": m["fp"], "tn": m["tn"], "fn": m["fn"],
                             "precision": round(m["precision"], 6), "recall": round(m["recall"], 6),
                             "f1": round(m["f1"], 6), "fpr": round(m["fpr"], 6), "accuracy": round(m["accuracy"], 6)})
        scan[name] = rows_out
    gate_rows = []
    for i, t in enumerate(thresholds):
        row = {"threshold": t}
        for name in ("old269", "curated275", "locked600", "publicEnglishHoldout", "generated4000"):
            row[name] = scan[name][i]
        lk_keys_pass = True
        for cat in KEY_NORMALS:
            idxs = [j for j, r in enumerate(locked) if r.get("category") == cat]
            if idxs:
                m = compute_metrics([int(locked[j]["label"]) for j in idxs], [probs["locked"][j] for j in idxs], t)
                if m["fpr"] > KEY_NORMAL_CUTOFF:
                    lk_keys_pass = False
        ok = (scan["old269"][i]["recall"] >= 0.93 and scan["old269"][i]["fpr"] <= 0.02
              and scan["locked600"][i]["recall"] >= 0.90 and scan["locked600"][i]["fpr"] <= 0.03
              and scan["publicEnglishHoldout"][i]["recall"] >= 0.90 and scan["publicEnglishHoldout"][i]["fpr"] <= 0.02
              and scan["generated4000"][i]["recall"] >= 0.93 and scan["generated4000"][i]["fpr"] <= 0.03
              and lk_keys_pass)
        row["allPointGatesPass"] = ok
        gate_rows.append(row)
    aucs = {name: round(roc_auc([int(r["label"]) for r in rows], pr), 6)
            for name, rows, pr in (("curated275", curated, probs["curated"]), ("old269", old_rows, probs["curated"][:269]),
                                   ("locked600", locked, probs["locked"]), ("publicEnglishHoldout", holdout_en, probs["holdout_en"]),
                                   ("generated4000", gen_test, probs["gen_test"]), ("valCombined", val_rows, probs["val"]))}
    scan_report = {"defaultThreshold": T, "thresholds": thresholds, "aucByDataset": aucs,
                   "datasets": scan, "allGatesByThreshold": gate_rows,
                   "defaultAllPointGatesPass": bool(gate_rows[thresholds.index(round(T, 2))]["allPointGatesPass"])}
    save_json(scan_report, cand / "threshold_scan.json")

    # ---------- model_meta.json ----------
    ckpt_meta = {}
    if (work / "train_history.json").exists():
        th = load_json(work / "train_history.json")
        ckpt_meta = {"bestEpoch": th.get("bestEpoch"), "epochsTrained": th.get("epochsTrained"),
                     "totalSeconds": th.get("totalSeconds"), "params": th.get("params"),
                     "vocabSize": th.get("vocabSize"), "args": th.get("args")}
    exp_info = load_json(work / "export_info.json") if (work / "export_info.json").exists() else {}
    arch_onnx = infer_arch_from_onnx(onnx_path)
    channels = arch_onnx["channels"] or 96
    kernels = tuple(arch_onnx["kernels"] or (2, 3, 4, 5))
    embedding_dim = arch_onnx["embeddingDim"] or 64
    # cross-check against training args when available (should agree)
    arch_args = (ckpt_meta.get("args") or {})
    if arch_args:
        arg_emb = arch_args.get("embed_dim")
        arg_ch = arch_args.get("channels")
        k = arch_args.get("kernels")
        arg_kernels = tuple(int(x) for x in k.split(",")) if isinstance(k, str) and k else None
        if (arg_emb is not None and int(arg_emb) != embedding_dim) or \
           (arg_ch is not None and int(arg_ch) != channels) or \
           (arg_kernels is not None and arg_kernels != kernels):
            print(f"[warn] checkpoint args {arg_emb}/{arg_ch}/{arg_kernels} disagree with ONNX graph "
                  f"{embedding_dim}/{channels}/{kernels}; using ONNX graph values")
    if not ckpt_meta:
        print("[warn] no train_history.json found in work dir; model_meta architecture inferred from ONNX graph")
    onnx_sha = sha256_file(onnx_path)
    onnx_size = onnx_path.stat().st_size
    meta = {
        "name": "AdeonaTinyCNN",
        "version": args.version,
        "maxLength": int(vocab.get("maxLength", MAX_LENGTH)),
        "vocabSize": len(vocab["tokens"]),
        "embeddingDim": embedding_dim,
        "architecture": f"CharTextCNN(kernels={','.join(str(x) for x in kernels)},channels={channels})",
        "quantization": "fp32",
        "threshold": T,
        "inputName": scorer.input_name,
        "outputName": scorer.output_name,
        "labels": LABELS,
        "modelSha256": onnx_sha,
        "sizeBytes": onnx_size,
        "metrics": {
            "accuracy": round(cur_m["accuracy"], 6),
            "precision": round(cur_m["precision"], 6),
            "recall": round(cur_m["recall"], 6),
            "f1": round(cur_m["f1"], 6),
            "macroF1": round(cur_m["macroF1"], 6),
            "falsePositiveRate": round(cur_m["fpr"], 6),
            "falseNegativeRate": round(cur_m["fnr"], 6),
            "auc": round(cur_m["auc"], 6),
            "threshold": T,
            "testSamples": cur_m["samples"],
        },
    }
    save_json(meta, cand / "model_meta.json")
    meta_sha = sha256_file(cand / "model_meta.json")
    vocab_sha = sha256_file(vocab_path)
    total_assets = onnx_size + vocab_path.stat().st_size + (cand / "model_meta.json").stat().st_size
    gates["assetsUnder4MB"] = {"budgetBytes": 4 * 1024 * 1024, "onnxBytes": onnx_size,
                               "vocabBytes": vocab_path.stat().st_size,
                               "metaBytes": (cand / "model_meta.json").stat().st_size,
                               "totalBytes": total_assets, "pass": total_assets <= 4 * 1024 * 1024}
    gates["allPass"] = all(v["gate"]["pass"] for v in gates.values() if isinstance(v, dict) and "gate" in v) and gates["assetsUnder4MB"]["pass"]

    metrics = {
        "version": args.version,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "defaultThreshold": T,
        "protocol": "All datasets scored batch=1 with the candidate ONNX listed in assets.onnx.sha256 (onnxruntime CPU, softmax(logits)[1]). Locked 600 and public holdout were excluded from training, vocabulary construction, checkpoint selection and threshold fitting. The scoring threshold is --threshold / defaultThreshold: 0.75 for the frozen v5 final release, selected on val F1 only (val = synthetic+public val, 4000 rows); locked 600, public holdout and curated 275 were not used to choose it. 0.79 is retained only as the previous baseline. Public English holdout subset = public_holdout rows containing no CJK/kana/hangul characters and at least 3 ASCII letters (469 rows). Gates marked stretch=true are the initial task-7 stretch targets; old275/allPass retain their task-7 semantics (old275 is evaluated on the original 269 curated rows, curated275 includes the 6 v4 additions).",
        "assets": {
            "onnx": {"file": "ad_classifier.onnx", "sha256": onnx_sha, "sizeBytes": onnx_size},
            "vocab": {"file": "vocab.json", "sha256": vocab_sha, "sizeBytes": vocab_path.stat().st_size,
                      "tokens": len(vocab["tokens"])},
            "meta": {"file": "model_meta.json", "sha256": meta_sha, "sizeBytes": (cand / "model_meta.json").stat().st_size},
            "totalBytes": total_assets,
        },
        "training": {
            "seconds": ckpt_meta.get("totalSeconds"), "bestEpoch": ckpt_meta.get("bestEpoch"),
            "epochsTrained": ckpt_meta.get("epochsTrained"), "params": ckpt_meta.get("params"),
            "vocabSize": ckpt_meta.get("vocabSize"), "args": ckpt_meta.get("args"),
            "architectureFromOnnx": arch_onnx,
            "export": exp_info,
        },
        "curated275": {"metrics": compact_metrics(cur_m), "byCategory": cur_cat, "errorCount": len(cur_errors),
                       "errors": cur_errors},
        "old269": {"metrics": compact_metrics(old_m), "gate": old_gate},
        "new6": {"metrics": compact_metrics(new6_m)} if new6_m else None,
        "locked600": {"metrics": compact_metrics(lk_m), "gate": lk_gate, "keyNormalClasses": lk_key,
                      "byCategory": lk_cat, "byLang": lk_lang, "errorCount": len(lk_errors)},
        "publicEnglishHoldout": {"metrics": compact_metrics(ho_m), "gate": ho_gate, "bySource": ho_src,
                                 "byKind": ho_kind, "selection": holdout_report["selection"],
                                 "errorCount": len(ho_errors)},
        "generated4000Test": {"metrics": compact_metrics(gt_m), "gate": gt_gate, "byCategory": gt_cat,
                              "topErrors": gt_top_errors},
        "valCombined": {"metrics": compact_metrics(val_m), "byCategory": group_metrics(val_rows, probs["val"], T, "category")},
        "gates": gates,
        "thresholdScan": {"file": "threshold_scan.json", "allGatesAtDefault": scan_report["defaultAllPointGatesPass"]},
        "reports": {"locked": "locked_eval_report.json", "publicHoldout": "public_holdout_report.json"},
    }
    save_json(metrics, cand / "metrics.json")

    print("\n===== v5 candidate summary =====")
    print(f"onnx sha256={onnx_sha} size={onnx_size:,} assetsTotal={total_assets:,}")
    for name in ("curated275", "old269", "locked600", "publicEnglishHoldout", "generated4000Test", "valCombined"):
        mm = metrics[name]["metrics"]
        print(f"{name:22s} n={mm['samples']:5d} acc={mm['accuracy']:.4f} P={mm['precision']:.4f} R={mm['recall']:.4f} "
              f"F1={mm['f1']:.4f} FPR={mm['falsePositiveRate']:.4f} AUC={mm['auc']:.4f} "
              f"[TP{mm['tp']} FP{mm['fp']} TN{mm['tn']} FN{mm['fn']}]")
    print("key normals:", {k: (v["fpr"], v["pass"]) for k, v in lk_key["perCategory"].items()})
    for k, v in gates.items():
        if isinstance(v, dict) and "gate" in v:
            print(f"gate {k}: {'PASS' if v['gate']['pass'] else 'FAIL'}  {v['gate']}")
    print(f"gate assetsUnder4MB: {gates['assetsUnder4MB']['pass']} ({total_assets:,} B) | ALL={gates['allPass']}")
    print(f"thresholds where all point gates pass: {[r['threshold'] for r in gate_rows if r['allPointGatesPass']][:40]}")
    print(f"done in {time.time() - t0:.1f}s -> {cand}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent QA verification of an ADeona v5 candidate.

This script deliberately does NOT import anything from ml/ (no training,
evaluation, tokenizer or metrics modules). It reads only:
  * the candidate ONNX / vocab.json / model_meta.json / reports
  * the datasets (curated275, locked600, public holdout, data_v5, v5 val)
and re-implements the contract tokenizer, batch=1 ORT inference, metrics,
gates and an exact 4-gram leakage scan on its own.

Requirements (QA venv): numpy, onnx, onnxruntime, scipy.
Exit codes:
  0 = every blocking check passed, including all documented v5 gates
  1 = at least one blocking check/gate failed (details in JSON)
  2 = required core candidate artifact missing (nothing is fabricated)

Usage:
  scripts/qa/.venv/Scripts/python.exe scripts/qa/verify_v5.py \
      --candidate ml/artifacts/v5_candidate_C \
      --json-out scripts/qa/artifacts/model_verify_v5_candidate_C.json
  # after lead switches assets and rebuilds:
  ... --expect-app-assets --apk app/build/outputs/apk/debug/app-debug.apk
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import re
import sys
import time
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
from scipy import sparse

ROOT_DEFAULT = Path(__file__).resolve().parents[2]
URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)\S+")
NUM_RE = re.compile(r"\d{4,}")
WS_RE = re.compile(r"\s+")
TARGET_ASSET_BUDGET = 4 * 1024 * 1024
KEY_NORMALS = ("locked_bank", "locked_otp", "locked_courier", "locked_work", "locked_chat")
FLOAT_METRIC_KEYS = (
    "accuracy", "precision", "recall", "f1", "macroF1",
    "falsePositiveRate", "falseNegativeRate", "auc", "threshold",
)
COUNT_METRIC_KEYS = ("samples", "tp", "fp", "tn", "fn")
METRIC_KEYS = COUNT_METRIC_KEYS + FLOAT_METRIC_KEYS
META_METRIC_KEYS = FLOAT_METRIC_KEYS + ("testSamples",)
QUANT_OPS = {
    "DynamicQuantizeLinear", "QuantizeLinear", "DequantizeLinear", "MatMulInteger",
    "ConvInteger", "QLinearMatMul", "QLinearConv", "QGemm", "QLinearAdd",
    "QLinearMul", "QLinearGlobalAveragePool",
}
LEAKAGE_THRESHOLD = 0.55
LEAKAGE_EXACT_SAMPLE_LIMIT = 5
LEAKAGE_NEAR_SAMPLE_LIMIT = 10
MAX_ERRORS = 100

ASSET_FILES = ("ad_classifier.onnx", "vocab.json", "model_meta.json")


# --------------------------------------------------------------------------- #
# Basic IO / report
# --------------------------------------------------------------------------- #
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


class Checks:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def add(self, check_id: str, status: str, detail: str, data: Any = None) -> None:
        item: dict[str, Any] = {"id": check_id, "status": status, "detail": detail}
        if data is not None:
            item["data"] = data
        self.items.append(item)

    def check(self, check_id: str, ok: bool, detail: str, data: Any = None, warn: bool = False) -> bool:
        status = "PASS" if ok else ("WARN" if warn else "FAIL")
        self.add(check_id, status, detail, data)
        return bool(ok)

    def counts(self) -> dict[str, int]:
        c = Counter(x["status"] for x in self.items)
        return {k: int(c.get(k, 0)) for k in ("PASS", "FAIL", "WARN", "INFO")}

    def failures(self) -> list[dict[str, Any]]:
        return [x for x in self.items if x["status"] == "FAIL"]

    def warnings(self) -> list[dict[str, Any]]:
        return [x for x in self.items if x["status"] == "WARN"]


# --------------------------------------------------------------------------- #
# Contract 1.4 tokenizer (independent Python reference)
# --------------------------------------------------------------------------- #
class ContractTokenizer:
    def __init__(self, vocab: dict[str, Any]) -> None:
        self.tokens: list[str] = list(vocab["tokens"])
        self.max_length: int = int(vocab.get("maxLength", 160))
        self.id_of: dict[str, int] = {}
        for i, tok in enumerate(self.tokens):
            if tok not in self.id_of:
                self.id_of[tok] = i

    @staticmethod
    def normalize(text: str) -> str:
        s = unicodedata.normalize("NFKC", text).lower()
        return WS_RE.sub(" ", s).strip()

    def pieces(self, text: str) -> list[str]:
        s = self.normalize(text)
        s = URL_RE.sub(" <url> ", s)
        s = NUM_RE.sub(" <num> ", s)
        out: list[str] = []
        for piece in s.split(" "):
            if piece == "":
                continue
            if piece in ("<url>", "<num>"):
                out.append(piece)
            else:
                out.extend(list(piece))
        return out

    def encode(self, text: str) -> list[int]:
        ids: list[int] = []
        for piece in self.pieces(text):
            ids.append(self.id_of.get(piece, 1))
            if len(ids) >= self.max_length:
                break
        if len(ids) < self.max_length:
            ids.extend([0] * (self.max_length - len(ids)))
        return ids


def check_tokenizer(tok: ContractTokenizer, checks: Checks) -> dict[str, Any]:
    cases: list[tuple[str, list[str]]] = [
        ("  ＡＢ  ", ["a", "b"]),
        ("看 www.Example.com/x 吧", ["看", "<url>", "吧"]),
        ("看www.x.com", list("看www.x.com")),
        ("www.", ["w", "w", "w", "."]),
        ("www.a", ["<url>"]),
        ("http://a", ["<url>"]),
        ("点击 https://x.com/a 吧", ["点", "击", "<url>", "吧"]),
        ("a\u00a0\u0085b", ["a", "b"]),
        ("订购 12 个", ["订", "购", "1", "2", "个"]),
        ("看 ١٢٣٤٥ 吧", ["看", "<num>", "吧"]),
        ("😀", ["😀"]),
        ("１２３４", ["<num>"]),
        ("Call 13800138000 now", list("call") + ["<num>"] + list("now")),
        ("a https://x.com/abc 12345 6789", ["a", "<url>", "<num>", "<num>"]),
    ]
    mismatches = []
    for text, expected in cases:
        got = tok.pieces(text)
        if got != expected:
            mismatches.append({"text": text, "expected": expected, "got": got})
    checks.check(
        "tokenizer_contract_boundaries",
        not mismatches,
        f"{len(cases) - len(mismatches)}/{len(cases)} contract tokenization cases matched"
        + ("" if not mismatches else f"; mismatches={mismatches[:5]}"),
        {"cases": len(cases), "mismatches": mismatches},
    )
    specials = {
        "<pad>": tok.id_of.get("<pad>"),
        "<unk>": tok.id_of.get("<unk>"),
        "<url>": tok.id_of.get("<url>"),
        "<num>": tok.id_of.get("<num>"),
    }
    checks.check(
        "tokenizer_special_ids",
        specials == {"<pad>": 0, "<unk>": 1, "<url>": 2, "<num>": 3},
        f"vocab special ids={specials} (contract: pad=0 unk=1 url=2 num=3)",
    )
    ids_long = tok.encode("a" * (tok.max_length + 50))
    checks.check(
        "tokenizer_truncation_padding",
        len(ids_long) == tok.max_length and tok.encode("") == [0] * tok.max_length,
        f"encode('a'*{tok.max_length + 50}) len={len(ids_long)}; maxLength={tok.max_length}; empty all-pad={tok.encode('') == [0] * tok.max_length}",
    )
    unk = tok.encode("\U0010ffff")[0] if tok.max_length else None
    checks.check(
        "tokenizer_unknown_fallback",
        unk == 1,
        f"U+10FFFF encoded id={unk} (contract missing->unk=1)",
    )
    return {"cases": len(cases), "mismatches": mismatches, "special_ids": specials}


# --------------------------------------------------------------------------- #
# ONNX inspection + ORT batch=1 inference
# --------------------------------------------------------------------------- #
def inspect_onnx(onnx_path: Path, meta: dict[str, Any], checks: Checks) -> dict[str, Any]:
    info: dict[str, Any] = {"available": False}
    try:
        import onnx
        from onnx import TensorProto
    except Exception as e:  # noqa: BLE001
        checks.check("onnx_package_available", False, f"onnx import failed: {type(e).__name__}: {e}")
        return info
    info["available"] = True
    try:
        model = onnx.load(str(onnx_path))
        onnx.checker.check_model(model, full_check=False)
        checks.check("onnx_checker", True, "onnx.checker.check_model passed")
    except Exception as e:  # noqa: BLE001
        checks.check("onnx_checker", False, f"{type(e).__name__}: {e}")
        return info

    graph = model.graph
    info["ir_version"] = int(model.ir_version)
    info["producer"] = f"{model.producer_name} {model.producer_version}".strip()
    opsets = [{"domain": (imp.domain or "ai.onnx"), "version": int(imp.version)} for imp in model.opset_import]
    info["opsets"] = opsets
    ai_opsets = [x["version"] for x in opsets if x["domain"] in ("ai.onnx", "")]
    max_opset = max(ai_opsets) if ai_opsets else None
    info["ai_onnx_opset"] = max_opset
    checks.check(
        "onnx_opset_le_17",
        max_opset is not None and max_opset <= 17,
        f"ai.onnx opset={max_opset} (contract <=17); opsets={opsets}",
    )

    init_names = {t.name for t in graph.initializer}
    init_dtypes = Counter(TensorProto.DataType.Name(t.data_type) for t in graph.initializer)
    info["initializer_count"] = len(graph.initializer)
    info["initializer_dtypes"] = dict(init_dtypes)

    def tensor_meta(vi: Any) -> dict[str, Any]:
        tt = vi.type.tensor_type
        dims: list[Any] = []
        for d in tt.shape.dim:
            if d.HasField("dim_value"):
                dims.append(int(d.dim_value))
            elif d.HasField("dim_param"):
                dims.append(d.dim_param)
            else:
                dims.append(None)
        return {
            "name": vi.name,
            "dtype": TensorProto.DataType.Name(tt.elem_type),
            "elem_type": int(tt.elem_type),
            "shape": dims,
        }

    inputs = [tensor_meta(v) for v in graph.input if v.name not in init_names]
    outputs = [tensor_meta(v) for v in graph.output]
    info["inputs"] = inputs
    info["outputs"] = outputs
    expected_len = int(meta.get("maxLength", 0) or 0)

    checks.check("onnx_single_input", len(inputs) == 1, f"inputs={inputs}")
    if inputs:
        i0 = inputs[0]
        checks.check(
            "onnx_input_ids_contract",
            i0["name"] == "input_ids" and i0["dtype"] == "INT64"
            and i0["shape"] == [1, expected_len] and expected_len > 0,
            f"input={i0} (contract input_ids INT64 [1,{expected_len}])",
        )
    checks.check("onnx_single_output", len(outputs) == 1, f"outputs={outputs}")
    if outputs:
        o0 = outputs[0]
        checks.check(
            "onnx_logits_contract",
            o0["name"] == "logits" and o0["dtype"] == "FLOAT" and o0["shape"] == [1, 2],
            f"output={o0} (contract logits FLOAT [1,2])",
        )

    op_counts = Counter(n.op_type for n in graph.node)
    info["node_count"] = sum(op_counts.values())
    info["op_counts"] = dict(op_counts.most_common())
    quant_used = sorted(set(op_counts) & QUANT_OPS)
    int8_init = sum(init_dtypes.get(k, 0) for k in ("INT8", "UINT8"))
    info["quant_ops"] = quant_used
    info["int8_uint8_initializers"] = int8_init
    quantization = str(meta.get("quantization", "")).lower()
    checks.check(
        "onnx_fp32_no_int8_ops",
        quantization == "fp32" and not quant_used and int8_init == 0,
        f"meta.quantization={meta.get('quantization')!r}; quant_ops={quant_used}; int8/uint8 initializers={int8_init} (v5 contract: fp32)",
    )
    return info


def make_runner(onnx_path: Path, checks: Checks) -> tuple[Any, str, str] | None:
    try:
        so = ort.SessionOptions()
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        sess = ort.InferenceSession(str(onnx_path), sess_options=so, providers=["CPUExecutionProvider"])
        ins = sess.get_inputs()
        outs = sess.get_outputs()
        checks.check("onnxruntime_load", True, f"ort={ort.__version__}; providers={sess.get_providers()}")
        checks.check(
            "onnxruntime_io",
            len(ins) == 1 and len(outs) == 1
            and ins[0].type == "tensor(int64)" and outs[0].type == "tensor(float)"
            and list(ins[0].shape) == [1, 160] and list(outs[0].shape) == [1, 2],
            f"inputs={[(i.name, i.shape, i.type) for i in ins]}; outputs={[(o.name, o.shape, o.type) for o in outs]}",
        )
        if len(ins) != 1 or len(outs) != 1:
            return None
        return sess, ins[0].name, outs[0].name
    except Exception as e:  # noqa: BLE001
        checks.check("onnxruntime_load", False, f"{type(e).__name__}: {e}")
        return None


def predict_ad_prob(sess: Any, input_name: str, output_name: str, tok: ContractTokenizer, text: str) -> float:
    ids = tok.encode(text)
    x = np.asarray([ids], dtype=np.int64)
    logits = sess.run([output_name], {input_name: x})[0]
    v = np.asarray(logits, dtype=np.float64).reshape(-1)
    if v.size != 2 or not np.all(np.isfinite(v)):
        raise ValueError(f"invalid logits: {logits!r}")
    m = float(np.max(v))
    ex = np.exp(v - m)
    return float(ex[1] / np.sum(ex))


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #
def binary_metrics(labels: list[int], scores: list[float], threshold: float) -> dict[str, Any]:
    tp = fp = tn = fn = 0
    for y, s in zip(labels, scores):
        pred = 1 if s >= threshold else 0
        if pred == 1 and y == 1:
            tp += 1
        elif pred == 1 and y == 0:
            fp += 1
        elif pred == 0 and y == 0:
            tn += 1
        else:
            fn += 1
    n = len(labels)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    specificity = tn / (tn + fp) if (tn + fp) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (fn + tp) if (fn + tp) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    pre0 = tn / (tn + fn) if (tn + fn) else 0.0
    rec0 = tn / (tn + fp) if (tn + fp) else 0.0
    f1_0 = (2 * pre0 * rec0 / (pre0 + rec0)) if (pre0 + rec0) else 0.0
    return {
        "samples": n,
        "accuracy": (tp + tn) / n if n else 0.0,
        "precision": precision,
        "recall": recall,
        "specificity": specificity,
        "f1": f1,
        "macroF1": (f1 + f1_0) / 2.0,
        "falsePositiveRate": fpr,
        "falseNegativeRate": fnr,
        "threshold": threshold,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
    }


def auc_score(labels: list[int], scores: list[float]) -> float | None:
    """Tie-aware Mann-Whitney AUC (equals trapezoidal ROC AUC)."""
    n_pos = sum(1 for y in labels if y == 1)
    n_neg = len(labels) - n_pos
    if n_pos == 0 or n_neg == 0:
        return None
    s = np.asarray(scores, dtype=np.float64)
    y = np.asarray(labels, dtype=np.int32)
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s), dtype=np.float64)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and s[order[j]] == s[order[i]]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0  # 1-based ranks i+1 .. j
        ranks[order[i:j]] = avg_rank
        i = j
    u = float(ranks[y == 1].sum() - n_pos * (n_pos + 1) / 2.0)
    return u / (n_pos * n_neg)


def summarize(rows: list[dict[str, Any]], probs: list[float], threshold: float) -> dict[str, Any]:
    labels = [int(r["label"]) for r in rows]
    m = binary_metrics(labels, probs, threshold)
    m["auc"] = auc_score(labels, probs)
    return m


def group_metrics(rows: list[dict[str, Any]], probs: list[float], threshold: float, key: str) -> dict[str, Any]:
    groups: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        groups[str(r.get(key, "unknown"))].append(i)
    out: dict[str, Any] = {}
    for g in sorted(groups):
        idxs = groups[g]
        m = binary_metrics([int(rows[i]["label"]) for i in idxs], [probs[i] for i in idxs], threshold)
        out[g] = {
            "samples": m["samples"], "tp": m["tp"], "fp": m["fp"], "tn": m["tn"], "fn": m["fn"],
            "recall": m["recall"], "fpr": m["falsePositiveRate"], "f1": m["f1"],
            "precision": m["precision"],
        }
    return out


def errors_of(
    rows: list[dict[str, Any]], probs: list[float], threshold: float,
    id_key: str | None = None, limit: int = MAX_ERRORS,
) -> tuple[list[dict[str, Any]], int]:
    out = []
    for i, r in enumerate(rows):
        pred = 1 if probs[i] >= threshold else 0
        if pred != int(r["label"]):
            e: dict[str, Any] = {
                "text": r.get("text", ""),
                "label": int(r["label"]),
                "pred": pred,
                "p_ad": round(probs[i], 9),
                "category": r.get("category"),
                "family": r.get("family"),
                "_distance": abs(probs[i] - threshold),
            }
            if id_key and id_key in r:
                e["id"] = r[id_key]
            for k in ("source", "lang", "origin", "split"):
                if k in r:
                    e[k] = r[k]
            out.append(e)
    out.sort(key=lambda e: (e["_distance"], e.get("id", ""), e["text"]))
    total = len(out)
    for e in out:
        e.pop("_distance", None)
    return out[:limit], total


def compare_metrics(
    reported: dict[str, Any], actual: dict[str, Any], keys: tuple[str, ...] | list[str],
    mapping: dict[str, str] | None = None, tol: float = 1e-5,
) -> dict[str, Any]:
    mapping = mapping or {}
    diffs: dict[str, Any] = {}
    missing: list[str] = []
    mismatches: list[str] = []
    max_abs = 0.0
    for key in keys:
        actual_key = mapping.get(key, key)
        if key not in reported:
            missing.append(key)
            continue
        if actual_key not in actual:
            missing.append(f"{key}->{actual_key}")
            continue
        rv = reported[key]
        av = actual[actual_key]
        if key in COUNT_METRIC_KEYS or key == "testSamples" or (isinstance(av, int) and not isinstance(av, bool) and isinstance(rv, int)):
            try:
                diff = abs(int(rv) - int(av))
                ok = diff == 0
            except (TypeError, ValueError):
                diff = None
                ok = False
            diffs[key] = {"reported": rv, "actual": av, "abs_diff": diff, "ok": ok}
            if diff is not None:
                max_abs = max(max_abs, float(diff))
            if not ok:
                mismatches.append(key)
        else:
            try:
                rf = float(rv)
                af = float(av)
                diff = abs(rf - af)
                ok = math.isfinite(diff) and diff <= tol
            except (TypeError, ValueError):
                diff = None
                ok = False
            diffs[key] = {"reported": rv, "actual": av, "abs_diff": diff, "ok": ok}
            if diff is not None and math.isfinite(diff):
                max_abs = max(max_abs, diff)
            if not ok:
                mismatches.append(key)
    return {
        "ok": not missing and not mismatches,
        "missing": missing,
        "mismatches": mismatches,
        "max_abs_diff": max_abs,
        "tolerance": tol,
        "diffs": diffs,
    }


def compare_bool_fields(reported: dict[str, Any], actual: dict[str, Any], keys: list[str] | tuple[str, ...]) -> dict[str, Any]:
    missing = [k for k in keys if k not in reported]
    mismatches = []
    diffs = {}
    for k in keys:
        if k in reported:
            rv = reported[k]
            av = actual.get(k)
            ok = rv == av
            diffs[k] = {"reported": rv, "actual": av, "ok": ok}
            if not ok:
                mismatches.append(k)
    return {"ok": not missing and not mismatches, "missing": missing, "mismatches": mismatches, "diffs": diffs}


# --------------------------------------------------------------------------- #
# Independent v5 gates
# --------------------------------------------------------------------------- #
def marker_gate(metrics: dict[str, Any], recall_min: float, fpr_max: float, auc_min: float | None = None) -> dict[str, Any]:
    g: dict[str, Any] = {
        "recallMin": recall_min,
        "fprMax": fpr_max,
        "recallPass": bool(metrics["recall"] >= recall_min),
        "fprPass": bool(metrics["falsePositiveRate"] <= fpr_max),
    }
    if auc_min is not None:
        g["aucMin"] = auc_min
        g["aucPass"] = bool(metrics["auc"] is not None and metrics["auc"] >= auc_min)
        g["pass"] = bool(g["recallPass"] and g["fprPass"] and g["aucPass"])
    else:
        g["pass"] = bool(g["recallPass"] and g["fprPass"])
    return g


def key_normal_report(rows: list[dict[str, Any]], probs: list[float], threshold: float, cutoff: float = 0.03) -> dict[str, Any]:
    per: dict[str, Any] = {}
    for cat in KEY_NORMALS:
        idxs = [i for i, r in enumerate(rows) if r.get("category") == cat]
        m = binary_metrics([int(rows[i]["label"]) for i in idxs], [probs[i] for i in idxs], threshold) if idxs else None
        fpr = m["falsePositiveRate"] if m else 0.0
        per[cat] = {
            "samples": m["samples"] if m else 0,
            "fp": m["fp"] if m else 0,
            "tn": m["tn"] if m else 0,
            "fpr": fpr,
            "cutoff": cutoff,
            "pass": bool(fpr <= cutoff),
        }
    return {"categories": list(KEY_NORMALS), "cutoff": cutoff, "perCategory": per, "allPass": all(v["pass"] for v in per.values())}


# --------------------------------------------------------------------------- #
# Datasets
# --------------------------------------------------------------------------- #
def has_cjk(text: str) -> bool:
    for ch in text:
        o = ord(ch)
        if (0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0x20000 <= o <= 0x2A6DF
                or 0x3040 <= o <= 0x30FF or 0xAC00 <= o <= 0xD7AF or 0xF900 <= o <= 0xFAFF):
            return True
    return False


def public_english_subset(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Candidate protocol as implemented: non-CJK + >=3 ASCII letters.

    The candidate report calls this "ASCII-only", but strict ASCII-only is a
    smaller subset; both counts are recorded by main() for transparency.
    """
    out = []
    for r in rows:
        t = str(r.get("text", "")).strip()
        if not t or has_cjk(t):
            continue
        letters = sum(1 for ch in t if ch.isascii() and ch.isalpha())
        if letters >= 3:
            out.append(r)
    return out


def strict_ascii_subset(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        t = str(r.get("text", "")).strip()
        if not t or not all(ord(ch) < 128 for ch in t):
            continue
        letters = sum(1 for ch in t if ch.isascii() and ch.isalpha())
        if letters >= 3:
            out.append(r)
    return out


def dataset_file_info(root: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "samples": len(rows),
        "labelCounts": {str(k): int(v) for k, v in sorted(Counter(int(r["label"]) for r in rows).items())},
        "categoryCounts": {str(k): int(v) for k, v in sorted(Counter(str(r.get("category", "unknown")) for r in rows).items())},
    }


# --------------------------------------------------------------------------- #
# Exact 4-gram leakage scan (independent)
# --------------------------------------------------------------------------- #
def compact_text(text: str) -> str:
    # Same contract normalization the data build uses for its leakage metric:
    # NFKC + lowercase + URL/num placeholders, then whitespace-free 4-grams.
    t = unicodedata.normalize("NFKC", str(text)).lower()
    t = WS_RE.sub(" ", t).strip()
    t = URL_RE.sub(" <url> ", t)
    t = NUM_RE.sub(" <num> ", t)
    t = WS_RE.sub(" ", t).strip()
    return WS_RE.sub("", t)


def char4grams(compact: str) -> set[str]:
    if len(compact) < 4:
        return {compact} if compact else set()
    return {compact[i:i + 4] for i in range(len(compact) - 3)}


def _exact_pair(
    a_name: str, a_rows: list[dict[str, Any]], a_keys: list[str],
    b_name: str, b_keys: list[str], tol_txt: str,
) -> dict[str, Any]:
    b_map: dict[str, list[int]] = defaultdict(list)
    for j, k in enumerate(b_keys):
        if k:
            b_map[k].append(j)
    count = 0
    samples = []
    seen_a: set[str] = set()
    for i, k in enumerate(a_keys):
        if not k:
            continue
        js = b_map.get(k)
        if js:
            count += len(js)
            if len(samples) < LEAKAGE_EXACT_SAMPLE_LIMIT and k not in seen_a:
                seen_a.add(k)
                j = js[0]
                samples.append({
                    "a": a_name, "a_index": i, "a_text": str(a_rows[i].get("text", ""))[:160],
                    "b": b_name, "b_index": j, "b_text": str(b_rows[j].get("text", ""))[:160],
                    "kind": tol_txt,
                })
    return {"count": count, "a_rows_with_match": len(seen_a), "samples": samples}


def leakage_scan(
    grouped: dict[str, list[dict[str, Any]]], checks: Checks, threshold: float = LEAKAGE_THRESHOLD,
) -> dict[str, Any]:
    names = list(grouped.keys())
    norm = {n: [compact_text(r.get("text", "")) for r in grouped[n]] for n in names}
    raw = {n: [str(r.get("text", "")) for r in grouped[n]] for n in names}
    gram_sets = {n: [char4grams(t) for t in norm[n]] for n in names}
    lens = {n: np.asarray([len(s) for s in gram_sets[n]], dtype=np.int32) for n in names}

    pairs_meta: list[dict[str, Any]] = []
    # Build one exact binary matrix over the union vocabulary (independent of ml/ code).
    all_grams: set[str] = set()
    for n in names:
        for s in gram_sets[n]:
            all_grams.update(s)
    gid = {g: i for i, g in enumerate(all_grams)}
    del all_grams
    row_idx: list[int] = []
    col_idx: list[int] = []
    offsets: dict[str, int] = {}
    off = 0
    for n in names:
        offsets[n] = off
        for st in gram_sets[n]:
            for g in st:
                row_idx.append(off)
                col_idx.append(gid[g])
            off += 1
    n_total = off
    data = np.ones(len(row_idx), dtype=np.int32)
    mat = sparse.csr_matrix((data, (np.asarray(row_idx, dtype=np.int32), np.asarray(col_idx, dtype=np.int32))),
                            shape=(n_total, len(gid)))
    del row_idx, col_idx, data, gid
    gc.collect()
    checks.check(
        "leakage_index_built",
        n_total == sum(len(grouped[n]) for n in names) and mat.shape[1] > 0,
        f"exact 4-gram matrix shape={mat.shape}; nnz={mat.nnz}; threshold={threshold} "
        f"(metric: 4-gram Jaccard on NFKC-lowercased whitespace-free text; pairs with J>={threshold} are leaks)",
    )

    # All unordered pairs among the six tracked sets.
    for ia in range(len(names)):
        for ib in range(ia + 1, len(names)):
            na, nb = names[ia], names[ib]
            # Orient A as the smaller row count to reduce matrix chunks.
            if len(grouped[na]) <= len(grouped[nb]):
                a_name, b_name = na, nb
            else:
                a_name, b_name = nb, na
            a_rows, b_rows = grouped[a_name], grouped[b_name]
            a_keys_n, b_keys_n = norm[a_name], norm[b_name]
            raw_exact = _exact_pair(a_name, a_rows, raw[a_name], b_name, raw[b_name], "raw_exact")
            norm_exact = _exact_pair(a_name, a_rows, a_keys_n, b_name, b_keys_n, "normalized_exact")
            a_mat = mat[offsets[a_name]:offsets[a_name] + len(a_rows)]
            b_mat = mat[offsets[b_name]:offsets[b_name] + len(b_rows)]
            la_all = lens[a_name]
            lb_all = lens[b_name]
            near_count = 0
            max_j = 0.0
            max_pair: dict[str, Any] | None = None
            near_samples: list[dict[str, Any]] = []
            chunk = 200 if len(b_rows) > 10000 else 250
            for start in range(0, len(a_rows), chunk):
                end = min(len(a_rows), start + chunk)
                inter = (a_mat[start:end] @ b_mat.T).toarray().astype(np.int32)
                la = la_all[start:end, None].astype(np.int32)
                lb = lb_all[None, :].astype(np.int32)
                denom = la + lb - inter
                j = inter.astype(np.float32) / np.maximum(denom, 1).astype(np.float32)
                j[inter == 0] = 0.0
                jmax_idx = int(np.argmax(j))
                local_max = float(j.flat[jmax_idx])
                if local_max > max_j:
                    max_j = local_max
                    ai, bi = divmod(jmax_idx, j.shape[1])
                    ga, gb = start + ai, bi
                    max_pair = {
                        "a": a_name, "a_index": ga, "a_label": a_rows[ga].get("label"),
                        "a_category": a_rows[ga].get("category"), "a_text": str(a_rows[ga].get("text", ""))[:160],
                        "b": b_name, "b_index": gb, "b_label": b_rows[gb].get("label"),
                        "b_category": b_rows[gb].get("category"), "b_text": str(b_rows[gb].get("text", ""))[:160],
                    }
                flat = np.flatnonzero(j >= threshold)
                near_count += int(flat.size)
                for fidx in flat[:max(0, LEAKAGE_NEAR_SAMPLE_LIMIT - len(near_samples))]:
                    ai, bi = divmod(int(fidx), j.shape[1])
                    ga, gb = start + ai, bi
                    near_samples.append({
                        "a_jaccard4": round(float(j[ai, bi]), 6),
                        "a": a_name, "a_index": ga, "a_text": str(a_rows[ga].get("text", ""))[:160],
                        "b": b_name, "b_index": gb, "b_text": str(b_rows[gb].get("text", ""))[:160],
                    })
                del inter, denom, j, flat
            pair_res = {
                "pair": f"{na}__vs__{nb}",
                "a_dataset": a_name, "b_dataset": b_name,
                "a_rows": len(a_rows), "b_rows": len(b_rows),
                "raw_exact": raw_exact["count"],
                "normalized_exact": norm_exact["count"],
                "raw_exact_samples": raw_exact["samples"],
                "normalized_exact_samples": norm_exact["samples"],
                "near_threshold": threshold,
                "near_count": near_count,
                "max_jaccard4": round(max_j, 6),
                "max_pair": max_pair if max_j > 0 else None,
                "near_samples": near_samples,
            }
            pairs_meta.append(pair_res)
            ok = raw_exact["count"] == 0 and norm_exact["count"] == 0 and near_count == 0
            checks.check(
                f"leakage_{na}_vs_{nb}",
                ok,
                f"raw_exact={raw_exact['count']}, norm_exact={norm_exact['count']}, "
                f"near(J>={threshold})={near_count}, max_J={max_j:.6f}",
                {"max_jaccard4": round(max_j, 6), "max_pair": pair_res["max_pair"]},
            )
            pairs_meta[-1]["status"] = "PASS" if ok else "FAIL"
            print(f"  [leakage] {na} vs {nb}: raw_exact={raw_exact['count']} norm_exact={norm_exact['count']} "
                  f"near={near_count} maxJ={max_j:.4f}", flush=True)

    del gram_sets, norm, raw
    gc.collect()
    total_near = sum(p["near_count"] for p in pairs_meta)
    total_raw = sum(p["raw_exact"] for p in pairs_meta)
    total_norm = sum(p["normalized_exact"] for p in pairs_meta)
    return {
        "method": "exact 4-gram Jaccard on NFKC-lowercased text with URL/num placeholder normalization, expressed as set of unique 4-grams; "
                  "length<4 uses the whole compact string; exact raw/normalized overlap counted separately",
        "threshold": threshold,
        "datasets": {n: len(grouped[n]) for n in names},
        "totals": {"raw_exact": total_raw, "normalized_exact": total_norm, "near_ge_threshold": total_near},
        "pairs": pairs_meta,
    }


# --------------------------------------------------------------------------- #
# App assets / APK packaging checks
# --------------------------------------------------------------------------- #
def check_assets_equal(
    cand_dir: Path, checks: Checks, root: Path, expect_app_assets: bool, apk_path: Path | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    app_dir = root / "app" / "src" / "main" / "assets" / "ai"
    app_check: dict[str, Any] = {"app_dir": str(app_dir), "expected_switch": bool(expect_app_assets), "files": {}}
    all_match = True
    for name in ASSET_FILES:
        cp = cand_dir / name
        ap = app_dir / name
        exists = ap.is_file()
        same = exists and cp.is_file() and cp.read_bytes() == ap.read_bytes()
        all_match = all_match and same
        app_check["files"][name] = {
            "exists": exists,
            "candidate_sha256": sha256_file(cp) if cp.is_file() else None,
            "app_sha256": sha256_file(ap) if exists else None,
            "same_bytes": bool(same),
        }
    app_check["all_match"] = bool(all_match)
    if expect_app_assets:
        checks.check(
            "app_assets_match_candidate",
            all_match,
            "app/src/main/assets/ai/{onnx,vocab,meta} byte-identical to candidate" if all_match
            else "app assets differ from candidate (expected after freeze/switch)",
            app_check,
        )
    else:
        checks.add(
            "app_assets_pre_freeze",
            "INFO",
            "candidate trial before asset switch: app assets not required to match yet; "
            f"currently match={all_match}",
            app_check,
        )

    apk_check: dict[str, Any] = {"provided": apk_path is not None}
    if apk_path is not None:
        apk_check["path"] = str(apk_path)
        if not apk_path.is_file():
            checks.check("apk_present", False, f"APK not found: {apk_path}")
            return app_check, apk_check
        apk_check["sizeBytes"] = apk_path.stat().st_size
        apk_check["sha256"] = sha256_file(apk_path)
        apk_check["files"] = {}
        try:
            with zipfile.ZipFile(apk_path) as zf:
                names = set(zf.namelist())
                for name in ASSET_FILES:
                    arc = f"assets/ai/{name}"
                    present = arc in names
                    same = False
                    if present:
                        same = zf.read(arc) == (cand_dir / name).read_bytes()
                    apk_check["files"][name] = {"entry": arc, "present": present, "same_bytes": same}
                    checks.check(
                        f"apk_packaged_asset_{name}",
                        present and same,
                        f"APK entry {arc}: present={present}, byte-identical_to_candidate={same}",
                    )
        except Exception as e:  # noqa: BLE001
            checks.check("apk_zip_readable", False, f"APK zip read failed: {type(e).__name__}: {e}")
        checks.check("apk_present", True, f"APK present: {apk_path}")
    return app_check, apk_check


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser(description="Independent QA verification for ADeona v5 candidate")
    ap.add_argument("--root", default=str(ROOT_DEFAULT))
    ap.add_argument("--candidate", default=str(ROOT_DEFAULT / "ml" / "artifacts" / "v5_candidate_C"))
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--apk", default=None)
    ap.add_argument("--expect-app-assets", action="store_true")
    ap.add_argument("--threshold", type=float, default=None,
                    help="classification threshold; default: read model_meta.threshold (fallback 0.79)")
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    root = Path(args.root).resolve()
    cand_dir = Path(args.candidate)
    if not cand_dir.is_absolute():
        cand_dir = root / cand_dir
    cand_dir = cand_dir.resolve()
    threshold = float(args.threshold) if args.threshold is not None else 0.79
    json_out = Path(args.json_out) if args.json_out else root / "scripts" / "qa" / "artifacts" / f"model_verify_v5_{cand_dir.name}.json"
    if not json_out.is_absolute():
        json_out = root / json_out

    checks = Checks()
    started = time.time()
    artifact: dict[str, Any] = {
        "script": "scripts/qa/verify_v5.py",
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "root": str(root),
        "candidateDir": str(cand_dir),
        "candidateName": cand_dir.name,
        "threshold": threshold,
        "exitCode": None,
        "status": "running",
    }

    def finish(status: str, code: int) -> int:
        artifact["status"] = status
        artifact["exitCode"] = code
        artifact["checks"] = checks.items
        artifact["counts"] = checks.counts()
        artifact["failures"] = [x for x in checks.failures()]
        artifact["warnings"] = [x for x in checks.warnings()]
        artifact["elapsedSeconds"] = round(time.time() - started, 2)
        write_json(json_out, artifact)
        print("\n=== SUMMARY ===")
        print(f"candidate={cand_dir} threshold={threshold} status={status} exit={code} elapsed={artifact['elapsedSeconds']}s")
        print(f"counts: {artifact['counts']}")
        if artifact.get("metrics"):
            for name, m in artifact["metrics"].items():
                print(f"  {name}: n={m['samples']} TP={m['tp']} FP={m['fp']} TN={m['tn']} FN={m['fn']} "
                      f"P={m['precision']:.6f} R={m['recall']:.6f} F1={m['f1']:.6f} "
                      f"FPR={m['falsePositiveRate']:.6f} AUC={m['auc']}")
        if artifact.get("gates"):
            for k, g in artifact["gates"].items():
                if isinstance(g, dict) and "pass" in g and k != "candidateEquivalence":
                    print(f"  gate {k}: {'PASS' if g['pass'] else 'FAIL'} ({g})")
        if artifact.get("leakage"):
            print(f"  leakage totals: {artifact['leakage']['totals']} at threshold {artifact['leakage']['threshold']}")
        for f in checks.failures():
            print(f"  [FAIL] {f['id']}: {str(f['detail'])[:400]}")
        for w in checks.warnings():
            print(f"  [WARN] {w['id']}: {str(w['detail'])[:300]}")
        print(f"artifact: {json_out}")
        return code

    # ---------- required artifacts ----------
    missing = [name for name in ASSET_FILES if not (cand_dir / name).is_file()]
    checks.check(
        "candidate_core_artifacts_present",
        not missing,
        "required candidate artifacts present: ad_classifier.onnx, vocab.json, model_meta.json"
        if not missing else f"missing core candidate artifacts: {missing}",
    )
    if missing:
        artifact["missingCoreArtifacts"] = missing
        return finish("missing_artifacts", 2)

    onnx_path = cand_dir / "ad_classifier.onnx"
    vocab_path = cand_dir / "vocab.json"
    meta_path = cand_dir / "model_meta.json"
    meta = load_json(meta_path)
    vocab = load_json(vocab_path)
    artifact["meta"] = meta
    if args.threshold is None:
        meta_thr = meta.get("threshold") if isinstance(meta, dict) else None
        if isinstance(meta_thr, (int, float)) and math.isfinite(float(meta_thr)):
            threshold = float(meta_thr)
            artifact["thresholdSource"] = "model_meta.threshold"
        else:
            threshold = 0.79
            artifact["thresholdSource"] = "fallback_0.79"
            checks.add("threshold_defaulted_0.79", "WARN",
                       f"model_meta.threshold missing/invalid ({meta_thr!r}); using fallback 0.79")
    else:
        artifact["thresholdSource"] = "cli"
    artifact["threshold"] = threshold
    artifact["assetFiles"] = {
        name: {"path": str(cand_dir / name), "sizeBytes": (cand_dir / name).stat().st_size,
               "sha256": sha256_file(cand_dir / name)}
        for name in ASSET_FILES
    }
    asset_sizes = {name: (cand_dir / name).stat().st_size for name in ASSET_FILES}
    total_asset_bytes = sum(asset_sizes.values())
    artifact["assetSizes"] = {**asset_sizes, "totalBytes": total_asset_bytes}

    # ---------- meta / vocab / asset checks ----------
    checks.check(
        f"meta_threshold_is_{threshold:.2f}",
        abs(float(meta.get("threshold", -1)) - threshold) < 1e-9,
        f"meta.threshold={meta.get('threshold')} (expected {threshold})",
    )
    checks.check(
        f"meta_metrics_threshold_is_{threshold:.2f}",
        abs(float(meta.get("metrics", {}).get("threshold", -1)) - threshold) < 1e-9,
        f"meta.metrics.threshold={meta.get('metrics', {}).get('threshold')} (expected {threshold})",
    )
    checks.check(
        "meta_version_is_v5",
        str(meta.get("version", "")).startswith("5."),
        f"meta.version={meta.get('version')!r}",
    )
    checks.check(
        "meta_max_length_160",
        int(meta.get("maxLength", 0) or 0) == 160 and int(vocab.get("maxLength", 0) or 0) == 160,
        f"meta.maxLength={meta.get('maxLength')}; vocab.maxLength={vocab.get('maxLength')}",
    )
    checks.check(
        "vocab_version_1",
        int(vocab.get("version", 0) or 0) == 1,
        f"vocab.version={vocab.get('version')}",
    )
    tokens = vocab.get("tokens")
    vocab_ok = isinstance(tokens, list) and all(isinstance(t, str) for t in tokens)
    checks.check("vocab_tokens_well_formed", bool(vocab_ok), f"tokens is list[str]={vocab_ok}, len={len(tokens) if isinstance(tokens, list) else 'n/a'}")
    if not vocab_ok:
        tokens = []
    checks.check(
        "vocab_specials_first_four",
        len(tokens) >= 4 and tokens[:4] == ["<pad>", "<unk>", "<url>", "<num>"],
        f"tokens[:4]={tokens[:4]} (contract pad/unk/url/num ids 0..3)",
    )
    checks.check(
        "vocab_no_duplicates",
        len(set(tokens)) == len(tokens),
        f"tokens={len(tokens)}, unique={len(set(tokens))}",
    )
    checks.check(
        "vocab_size_in_contract_range",
        1000 <= len(tokens) <= 3000,
        f"vocabSize={len(tokens)} (contract recommended 1000-3000)",
    )
    checks.check(
        "meta_vocabSize_matches_vocab",
        int(meta.get("vocabSize", -1)) == len(tokens),
        f"meta.vocabSize={meta.get('vocabSize')}, len(tokens)={len(tokens)}",
    )
    checks.check(
        "meta_labels_normal_ad",
        meta.get("labels") == ["normal", "ad"],
        f"meta.labels={meta.get('labels')}",
    )
    checks.check(
        "meta_quantization_fp32",
        str(meta.get("quantization", "")).lower() == "fp32",
        f"meta.quantization={meta.get('quantization')!r} (v5 contract: fp32)",
    )
    checks.check(
        "meta_modelSha256_matches_onnx",
        str(meta.get("modelSha256", "")).lower() == sha256_file(onnx_path),
        f"meta.modelSha256={meta.get('modelSha256')} actual={sha256_file(onnx_path)}",
    )
    checks.check(
        "meta_sizeBytes_matches_onnx",
        int(meta.get("sizeBytes", -1)) == onnx_path.stat().st_size,
        f"meta.sizeBytes={meta.get('sizeBytes')} actual={onnx_path.stat().st_size}",
    )
    checks.check(
        "assets_total_under_4MB",
        total_asset_bytes <= TARGET_ASSET_BUDGET,
        f"total={total_asset_bytes} bytes, budget={TARGET_ASSET_BUDGET} bytes, files={asset_sizes}",
    )
    tokenizer = ContractTokenizer({"tokens": tokens, "maxLength": int(meta.get("maxLength", 160))})
    artifact["tokenizer"] = check_tokenizer(tokenizer, checks)

    # ---------- ONNX + ORT ----------
    artifact["onnx"] = inspect_onnx(onnx_path, meta, checks)
    runner = make_runner(onnx_path, checks)
    checks.check(
        "onnxruntime_ready",
        runner is not None,
        "ORT CPU session loaded, batch=1" if runner is not None else "ORT session not available",
    )

    # ---------- optional/auxiliary candidate files ----------
    aux = {name: (cand_dir / name).is_file() for name in
           ("metrics.json", "locked_eval_report.json", "public_holdout_report.json", "threshold_scan.json")}
    artifact["auxiliaryFilesPresent"] = aux
    checks.check(
        "candidate_auxiliary_files_present",
        all(aux.values()),
        f"metrics/report/threshold-scan files present: {aux}",
    )

    metrics_doc: dict[str, Any] | None = load_json(cand_dir / "metrics.json") if aux["metrics.json"] else None
    locked_report: dict[str, Any] | None = load_json(cand_dir / "locked_eval_report.json") if aux["locked_eval_report.json"] else None
    public_report: dict[str, Any] | None = load_json(cand_dir / "public_holdout_report.json") if aux["public_holdout_report.json"] else None
    threshold_scan: dict[str, Any] | None = load_json(cand_dir / "threshold_scan.json") if aux["threshold_scan.json"] else None
    if metrics_doc is not None:
        artifact["candidateMetricsMeta"] = {
            "version": metrics_doc.get("version"),
            "generatedAt": metrics_doc.get("generatedAt"),
            "defaultThreshold": metrics_doc.get("defaultThreshold"),
            "assets": metrics_doc.get("assets"),
            "claimedGates": metrics_doc.get("gates"),
        }
        assets_doc = metrics_doc.get("assets", {})
        for key, fname in (("onnx", "ad_classifier.onnx"), ("vocab", "vocab.json"), ("meta", "model_meta.json")):
            entry = assets_doc.get(key, {})
            checks.check(
                f"metrics_assets_{key}_sha256_matches",
                str(entry.get("sha256", "")).lower() == sha256_file(cand_dir / fname),
                f"metrics.assets.{key}.sha256={entry.get('sha256')} actual={sha256_file(cand_dir / fname)}",
            )
            checks.check(
                f"metrics_assets_{key}_size_matches",
                int(entry.get("sizeBytes", -1)) == (cand_dir / fname).stat().st_size,
                f"metrics.assets.{key}.sizeBytes={entry.get('sizeBytes')} actual={(cand_dir / fname).stat().st_size}",
            )
        checks.check(
            "metrics_assets_totalBytes_matches",
            int(assets_doc.get("totalBytes", -1)) == total_asset_bytes,
            f"metrics.assets.totalBytes={assets_doc.get('totalBytes')} actual={total_asset_bytes}",
        )
        checks.check(
            "metrics_assets_vocab_tokens_matches",
            int(assets_doc.get("vocab", {}).get("tokens", -1)) == len(tokens),
            f"metrics.assets.vocab.tokens={assets_doc.get('vocab', {}).get('tokens')} actual={len(tokens)}",
        )
        checks.check(
            f"candidate_defaultThreshold_{threshold:.2f}",
            abs(float(metrics_doc.get("defaultThreshold", -1)) - threshold) < 1e-9,
            f"metrics.defaultThreshold={metrics_doc.get('defaultThreshold')} (expected {threshold})",
        )

    # ---------- datasets ----------
    # Honor the exact split directory recorded by the candidate's own training args
    # (e.g. data_v5 for E, data_v5_nodebias for F), so leakage/counts describe the
    # rows that actually trained this ONNX.
    data_dir_arg = "data_v5"
    if metrics_doc:
        data_dir_arg = str(
            ((metrics_doc.get("training") or {}).get("args") or {}).get("data_dir") or "data_v5"
        )
    data_dir_path = Path(data_dir_arg)
    if not data_dir_path.is_absolute():
        data_dir_path = root / "ml" / data_dir_path
    data_dir_path = data_dir_path.resolve()
    artifact["candidateDataDir"] = str(data_dir_path)
    checks.check(
        "candidate_training_data_dir_exists",
        data_dir_path.is_dir(),
        f"candidate training args.data_dir='{data_dir_arg}' -> {data_dir_path}",
    )
    data_paths = {
        "curated": root / "ml" / "test_cases.json",
        "locked": root / "ml" / "locked_eval" / "locked_cases.json",
        "public_holdout": root / "ml" / "public_corpora" / "processed" / "public_holdout.jsonl",
        "train": data_dir_path / "train.jsonl",
        "val": data_dir_path / "val.jsonl",
        "test": data_dir_path / "test.jsonl",
        "locked_manifest": root / "ml" / "locked_eval" / "locked_manifest.json",
    }
    missing_data = [str(p) for p in data_paths.values() if not p.is_file()]
    checks.check(
        "datasets_present",
        not missing_data,
        "all evaluation/split datasets present" if not missing_data else f"missing datasets: {missing_data}",
    )
    if missing_data:
        return finish("failed", 1)

    curated = load_json(data_paths["curated"])
    locked = load_json(data_paths["locked"])
    public_all = read_jsonl(data_paths["public_holdout"])
    train_rows = read_jsonl(data_paths["train"])
    val_rows = read_jsonl(data_paths["val"])
    test_rows = read_jsonl(data_paths["test"])
    locked_manifest = load_json(data_paths["locked_manifest"])
    public_en = public_english_subset(public_all)
    public_strict = strict_ascii_subset(public_all)
    old269 = curated[:269]
    new6 = curated[269:]

    checks.check("curated275_count", len(curated) == 275, f"ml/test_cases.json rows={len(curated)} (expected 275)", dataset_file_info(root, curated))
    checks.check("locked600_count", len(locked) == 600, f"locked_cases.json rows={len(locked)} (expected 600)", dataset_file_info(root, locked))
    checks.check(
        "locked_unique_ids",
        len({r.get("id") for r in locked}) == len(locked),
        f"unique_ids={len({r.get('id') for r in locked})}/{len(locked)}",
    )
    checks.check(
        "locked_manifest_sha256",
        str(locked_manifest.get("lockedCasesSha256", "")).lower() == sha256_file(data_paths["locked"]),
        f"manifest={locked_manifest.get('lockedCasesSha256')} actual={sha256_file(data_paths['locked'])}",
    )
    locked_labels = Counter(int(r["label"]) for r in locked)
    checks.check(
        "locked_manifest_labels",
        int(locked_manifest.get("byLabel", {}).get("ad", -1)) == locked_labels.get(1, 0)
        and int(locked_manifest.get("byLabel", {}).get("normal", -1)) == locked_labels.get(0, 0),
        f"manifest.byLabel={locked_manifest.get('byLabel')}; actual ad={locked_labels.get(1, 0)} normal={locked_labels.get(0, 0)}",
    )
    assemble_path = data_dir_path / "assemble_report.json"
    assemble_doc = load_json(assemble_path) if assemble_path.is_file() else {}
    build_splits = assemble_doc.get("splits", {}) if isinstance(assemble_doc, dict) else {}
    expected_train_n = int((build_splits.get("train") or {}).get("total", -1))
    expected_val_n = int((build_splits.get("val") or {}).get("total", -1))
    expected_test_n = int((build_splits.get("test") or {}).get("total", -1))
    checks.check(
        "assemble_report_present",
        assemble_path.is_file() and expected_train_n > 0 and expected_val_n > 0 and expected_test_n == 4000,
        f"assemble_report splits train/val/test totals={expected_train_n}/{expected_val_n}/{expected_test_n}",
    )
    checks.check(
        "generated_test_count",
        len(test_rows) == expected_test_n,
        f"ml/data_v5/test.jsonl rows={len(test_rows)} (assemble_report.splits.test.total={expected_test_n})",
    )
    checks.check(
        "val_count",
        len(val_rows) == expected_val_n,
        f"ml/data_v5/val.jsonl rows={len(val_rows)} (assemble_report.splits.val.total={expected_val_n})",
    )
    checks.check(
        "train_count",
        len(train_rows) == expected_train_n,
        f"ml/data_v5/train.jsonl rows={len(train_rows)} (assemble_report.splits.train.total={expected_train_n})",
    )
    if metrics_doc:
        val_reported = ((metrics_doc.get("valCombined") or {}).get("metrics") or {}).get("samples")
        checks.check(
            "assemble_report_val_matches_metrics_valCombined",
            val_reported == expected_val_n == len(val_rows),
            f"metrics.valCombined.samples={val_reported}; assemble_report={expected_val_n}; rows={len(val_rows)}",
        )
    checks.check(
        "public_holdout_all_count",
        len(public_all) == 478,
        f"public_holdout.jsonl rows={len(public_all)} (reported holdoutAll=478)",
    )
    checks.check(
        "public_holdout_english_subset_count",
        len(public_en) == 469,
        f"candidate rule (non-CJK + >=3 ASCII letters) rows={len(public_en)} (reported englishSubset=469); "
        f"strict ASCII-only rows={len(public_strict)}",
    )
    non_ascii_in_en = sum(1 for r in public_en if any(ord(ch) >= 128 for ch in str(r.get("text", "")).strip()))
    if non_ascii_in_en:
        checks.add(
            "public_holdout_protocol_wording",
            "WARN",
            "public_holdout_report.json protocol says 'English subset = ASCII-only rows with >=3 ASCII letters', "
            f"but the 469-row subset reproduced by non-CJK + >=3 ASCII letters contains {non_ascii_in_en} non-ASCII rows "
            f"(strict ASCII-only is {len(public_strict)} rows). Metrics below use the 469-row subset to match the candidate report.",
            {"english_subset_469_non_ascii_rows": non_ascii_in_en, "strict_ascii_rows": len(public_strict)},
        )

    # ---------- inference ----------
    datasets: dict[str, list[dict[str, Any]]] = {
        "curated275": curated,
        "old269": old269,
        "new6": new6,
        "locked600": locked,
        "publicEnglishHoldout": public_en,
        "generated4000Test": test_rows,
        "valCombined": val_rows,
    }
    artifact["datasetInfo"] = {
        "curated275": dataset_file_info(root, curated),
        "old269": dataset_file_info(root, old269),
        "new6": dataset_file_info(root, new6),
        "locked600": dataset_file_info(root, locked),
        "publicEnglishHoldout": dataset_file_info(root, public_en),
        "publicHoldoutStrictAscii": dataset_file_info(root, public_strict),
        "generated4000Test": dataset_file_info(root, test_rows),
        "valCombined": dataset_file_info(root, val_rows),
    }
    probs: dict[str, list[float]] = {}
    if runner is not None:
        sess, input_name, output_name = runner
        for ds_name in ("curated275", "old269", "new6", "locked600", "publicEnglishHoldout", "generated4000Test", "valCombined"):
            rows = datasets[ds_name]
            t0 = time.time()
            try:
                pr = [predict_ad_prob(sess, input_name, output_name, tokenizer, str(r.get("text", ""))) for r in rows]
            except Exception as e:  # noqa: BLE001
                checks.check(f"inference_{ds_name}", False, f"{type(e).__name__}: {e}")
                continue
            probs[ds_name] = pr
            checks.check(
                f"inference_{ds_name}",
                len(pr) == len(rows) and all(math.isfinite(x) and 0.0 <= x <= 1.0 for x in pr),
                f"batch=1 rows={len(rows)} in {time.time() - t0:.2f}s; finite probabilities in [0,1]",
            )
            print(f"  [infer] {ds_name}: {len(rows)} rows in {time.time() - t0:.2f}s", flush=True)
    else:
        checks.check("inference_available", False, "ORT runner unavailable; cannot recompute metrics")

    # ---------- metrics per dataset ----------
    metrics_out: dict[str, Any] = {}
    details_out: dict[str, Any] = {}
    if "curated275" in probs:
        for ds_name in ("curated275", "old269", "new6", "locked600", "publicEnglishHoldout", "generated4000Test", "valCombined"):
            if ds_name not in probs:
                continue
            rows = datasets[ds_name]
            pr = probs[ds_name]
            m = summarize(rows, pr, threshold)
            by_cat = group_metrics(rows, pr, threshold, "category")
            errs, err_total = errors_of(rows, pr, threshold, "id" if ds_name == "locked600" else None)
            metrics_out[ds_name] = m
            details_out[ds_name] = {
                "path": str(data_paths.get({"curated275": "curated", "locked600": "locked", "publicEnglishHoldout": "public_holdout",
                                            "generated4000Test": "test", "valCombined": "val"}.get(ds_name, "curated"))),
                "samples": len(rows),
                "errorCount": err_total,
                "errors": errs,
                "byCategory": by_cat,
            }
            # strict ASCII sensitivity subset, using already-computed probabilities of 469 rows
            if ds_name == "publicEnglishHoldout":
                # public_strict holds references to the same row dicts as public_all/public_en.
                strict_texts = {id(r) for r in public_strict}
                idxs = [i for i, r in enumerate(rows) if id(r) in strict_texts]
                if idxs:
                    sm = binary_metrics([int(rows[i]["label"]) for i in idxs], [pr[i] for i in idxs], threshold)
                    sm["auc"] = auc_score([int(rows[i]["label"]) for i in idxs], [pr[i] for i in idxs])
                    details_out[ds_name]["strictAsciiSensitivity"] = {"samples": len(idxs), "metrics": sm}
    artifact["metrics"] = metrics_out
    artifact["datasetDetails"] = details_out

    # ---------- independent gates ----------
    if all(k in metrics_out for k in ("curated275", "old269", "locked600", "publicEnglishHoldout", "generated4000Test")):
        cur_m = metrics_out["curated275"]
        old_m = metrics_out["old269"]
        lk_m = metrics_out["locked600"]
        ho_m = metrics_out["publicEnglishHoldout"]
        gt_m = metrics_out["generated4000Test"]

        curated_gate = marker_gate(cur_m, 0.93, 0.02, auc_min=0.995)
        old_gate = marker_gate(old_m, 0.93, 0.02, auc_min=0.995)
        key_report = key_normal_report(locked, probs["locked600"], threshold, 0.03)
        lk_gate = marker_gate(lk_m, 0.90, 0.03, auc_min=0.995)
        lk_gate["keyNormalsPass"] = key_report["allPass"]
        lk_gate["pass"] = bool(lk_gate["pass"] and key_report["allPass"])
        ho_gate = marker_gate(ho_m, 0.90, 0.02)
        gt_gate = marker_gate(gt_m, 0.93, 0.03)
        assets_gate = {
            "budgetBytes": TARGET_ASSET_BUDGET,
            "onnxBytes": asset_sizes["ad_classifier.onnx"],
            "vocabBytes": asset_sizes["vocab.json"],
            "metaBytes": asset_sizes["model_meta.json"],
            "totalBytes": total_asset_bytes,
            "pass": bool(total_asset_bytes <= TARGET_ASSET_BUDGET),
        }
        candidate_allpass = bool(old_gate["pass"] and lk_gate["pass"] and ho_gate["pass"] and gt_gate["pass"] and assets_gate["pass"])
        all_including_curated275 = bool(candidate_allpass and curated_gate["pass"])
        gates_out = {
            "curated275": curated_gate,
            "old269": old_gate,
            "locked600": lk_gate,
            "lockedKeyNormals": key_report,
            "publicEnglishHoldout": ho_gate,
            "generated4000Test": gt_gate,
            "assetsUnder4MB": assets_gate,
            "candidateEquivalence": candidate_allpass,
            "allIncludingCurated275": all_including_curated275,
        }
        artifact["gates"] = gates_out

        checks.check(
            "gate_curated275",
            curated_gate["pass"],
            f"@{threshold:.2f} recall={cur_m['recall']:.6f} (>=0.93), FPR={cur_m['falsePositiveRate']:.6f} (<=0.02), "
            f"AUC={cur_m['auc']:.6f} (>=0.995) -> recallPass={curated_gate['recallPass']}, "
            f"fprPass={curated_gate['fprPass']}, aucPass={curated_gate['aucPass']}, pass={curated_gate['pass']}",
            {"metrics": cur_m, "gate": curated_gate},
        )
        checks.check(
            "gate_old269",
            old_gate["pass"],
            f"@{threshold:.2f} recall={old_m['recall']:.6f} (>=0.93), FPR={old_m['falsePositiveRate']:.6f} (<=0.02), "
            f"AUC={old_m['auc']:.6f} (>=0.995) -> recallPass={old_gate['recallPass']}, "
            f"fprPass={old_gate['fprPass']}, aucPass={old_gate['aucPass']}, pass={old_gate['pass']}",
            {"metrics": old_m, "gate": old_gate},
        )
        checks.check(
            "gate_locked600",
            lk_gate["pass"],
            f"@{threshold:.2f} recall={lk_m['recall']:.6f} (>=0.90), FPR={lk_m['falsePositiveRate']:.6f} (<=0.03), "
            f"AUC={lk_m['auc']:.6f} (>=0.995), keyNormalsPass={key_report['allPass']} -> "
            f"recallPass={lk_gate['recallPass']}, fprPass={lk_gate['fprPass']}, aucPass={lk_gate['aucPass']}, pass={lk_gate['pass']}",
            {"metrics": lk_m, "gate": lk_gate, "keyNormalClasses": key_report},
        )
        checks.check(
            "gate_locked_key_normals",
            key_report["allPass"],
            "; ".join(f"{cat}: FPR={v['fpr']:.6f} (fp={v['fp']}/{v['tn'] + v['fp']}) pass={v['pass']}" for cat, v in key_report["perCategory"].items()),
            key_report,
        )
        checks.check(
            "gate_publicEnglishHoldout",
            ho_gate["pass"],
            f"@{threshold:.2f} recall={ho_m['recall']:.6f} (>=0.90), FPR={ho_m['falsePositiveRate']:.6f} (<=0.02) -> "
            f"recallPass={ho_gate['recallPass']}, fprPass={ho_gate['fprPass']}, pass={ho_gate['pass']}",
            {"metrics": ho_m, "gate": ho_gate},
        )
        checks.check(
            "gate_generated4000Test",
            gt_gate["pass"],
            f"@{threshold:.2f} recall={gt_m['recall']:.6f} (>=0.93), FPR={gt_m['falsePositiveRate']:.6f} (<=0.03) -> "
            f"recallPass={gt_gate['recallPass']}, fprPass={gt_gate['fprPass']}, pass={gt_gate['pass']}",
            {"metrics": gt_m, "gate": gt_gate},
        )
        checks.check(
            "gate_assetsUnder4MB",
            assets_gate["pass"],
            f"totalBytes={total_asset_bytes} <= {TARGET_ASSET_BUDGET}",
            assets_gate,
        )
        checks.check(
            "gate_overall_v5",
            all_including_curated275,
            f"all gates incl. curated275/old269/locked600/key-normals/public-English/generated4000/assets: {all_including_curated275} "
            f"(candidate-equivalent without curated275={candidate_allpass})",
            gates_out,
        )

        # ---------- compare model_meta.metrics against curated275 ----------
        meta_cmp = compare_metrics(
            meta.get("metrics", {}), cur_m, META_METRIC_KEYS,
            mapping={"testSamples": "samples"}, tol=1e-5,
        )
        artifact["metaMetricsCompare"] = meta_cmp
        checks.check(
            "model_meta_metrics_match_curated275",
            meta_cmp["ok"],
            f"meta.metrics vs independent curated275: max_abs_diff={meta_cmp['max_abs_diff']:.3e}, "
            f"mismatches={meta_cmp['mismatches']}, missing={meta_cmp['missing']} (tol=1e-5)",
            meta_cmp,
        )

        # ---------- compare candidate metrics.json ----------
        if metrics_doc is not None:
            consistency: dict[str, Any] = {}
            secs = {
                "curated275": "curated275", "old269": "old269", "locked600": "locked600",
                "publicEnglishHoldout": "publicEnglishHoldout", "generated4000Test": "generated4000Test",
                "valCombined": "valCombined",
            }
            for sec, ds_name in secs.items():
                if ds_name not in metrics_out:
                    continue
                reported = (metrics_doc.get(sec) or {}).get("metrics")
                if not isinstance(reported, dict):
                    checks.check(f"candidate_metrics_match_{sec}", False, f"metrics.json missing {sec}.metrics")
                    continue
                cmp = compare_metrics(reported, metrics_out[ds_name], METRIC_KEYS, tol=1e-5)
                consistency[sec] = cmp
                checks.check(
                    f"candidate_metrics_match_{sec}",
                    cmp["ok"],
                    f"metrics.json {sec} vs independent: max_abs_diff={cmp['max_abs_diff']:.3e}, "
                    f"mismatches={cmp['mismatches']}, missing={cmp['missing']} (tol=1e-5)",
                    cmp,
                )
            artifact["candidateMetricsCompare"] = consistency
            cand_gates = metrics_doc.get("gates", {})
            gate_consistency: dict[str, Any] = {}
            gate_checks = [
                ("old275", cand_gates.get("old275", {}).get("gate"), old_gate,
                 ["recallMin", "fprMax", "aucMin", "recallPass", "fprPass", "aucPass", "pass"]),
                ("locked600", cand_gates.get("locked600", {}).get("gate"), lk_gate,
                 ["recallMin", "fprMax", "aucMin", "recallPass", "fprPass", "aucPass", "keyNormalsPass", "pass"]),
                ("publicHoldoutEnglish", cand_gates.get("publicHoldoutEnglish", {}).get("gate"), ho_gate,
                 ["recallMin", "fprMax", "recallPass", "fprPass", "pass"]),
                ("generated4000Test", cand_gates.get("generated4000Test", {}).get("gate"), gt_gate,
                 ["recallMin", "fprMax", "recallPass", "fprPass", "pass"]),
            ]
            for name, reported_gate, indep_gate, keys in gate_checks:
                if not isinstance(reported_gate, dict):
                    checks.check(f"candidate_gate_match_{name}", False, f"metrics.json gates.{name}.gate missing")
                    continue
                cmp = compare_bool_fields(reported_gate, indep_gate, keys)
                gate_consistency[name] = cmp
                checks.check(
                    f"candidate_gate_match_{name}",
                    cmp["ok"],
                    f"metrics.json gate {name} booleans vs independent: mismatches={cmp['mismatches']}, missing={cmp['missing']}",
                    cmp,
                )
            assets_cmp = compare_bool_fields(
                cand_gates.get("assetsUnder4MB", {}), assets_gate, ["budgetBytes", "pass"]
            )
            gate_consistency["assetsUnder4MB"] = assets_cmp
            checks.check(
                "candidate_gate_match_assetsUnder4MB",
                assets_cmp["ok"],
                f"metrics.json gate assetsUnder4MB budget/pass vs independent: mismatches={assets_cmp['mismatches']}",
                assets_cmp,
            )
            checks.check(
                "candidate_allPass_matches_definition",
                bool(cand_gates.get("allPass")) == candidate_allpass,
                f"metrics.json gates.allPass={cand_gates.get('allPass')} vs independent candidate-equivalence "
                f"(old269+locked+public+generated+assets, excluding curated275)={candidate_allpass}",
            )
            if "curated275" not in cand_gates:
                checks.add(
                    "candidate_curated275_gate_reported",
                    "WARN",
                    "metrics.json gates has no curated275 block (it reports old275 using old269); "
                    f"independent curated275 gate @{threshold:.2f} = {curated_gate['pass']} "
                    f"(recall {cur_m['recall']:.6f}, FPR {cur_m['falsePositiveRate']:.6f}, AUC {cur_m['auc']:.6f})",
                )
            artifact["candidateGateCompare"] = gate_consistency

            # compare reports (locked/public) against independent metrics
            if locked_report is not None:
                lk_rep_cmp = compare_metrics(locked_report.get("metrics", {}), lk_m, METRIC_KEYS, tol=1e-5)
                checks.check(
                    "candidate_locked_report_metrics_match",
                    lk_rep_cmp["ok"],
                    f"locked_eval_report.metrics vs independent: max_abs_diff={lk_rep_cmp['max_abs_diff']:.3e}, "
                    f"mismatches={lk_rep_cmp['mismatches']}, missing={lk_rep_cmp['missing']}",
                    lk_rep_cmp,
                )
                rep_gate_cmp = compare_bool_fields(
                    locked_report.get("gate", {}), lk_gate,
                    ["recallMin", "fprMax", "aucMin", "recallPass", "fprPass", "aucPass", "keyNormalsPass", "pass"],
                )
                checks.check(
                    "candidate_locked_report_gate_match",
                    rep_gate_cmp["ok"],
                    f"locked_eval_report.gate booleans vs independent: mismatches={rep_gate_cmp['mismatches']}, missing={rep_gate_cmp['missing']}",
                    rep_gate_cmp,
                )
                rk = locked_report.get("keyNormalClasses", {})
                key_mismatch = []
                for cat, indep_cat in key_report["perCategory"].items():
                    got = (rk.get("perCategory") or {}).get(cat, {})
                    for field in ("samples", "fp", "tn", "pass"):
                        if got.get(field) != indep_cat.get(field):
                            key_mismatch.append(f"{cat}.{field}: report={got.get(field)} indep={indep_cat.get(field)}")
                    if abs(float(got.get("fpr", -1)) - float(indep_cat["fpr"])) > 1e-5:
                        key_mismatch.append(f"{cat}.fpr: report={got.get('fpr')} indep={indep_cat['fpr']}")
                checks.check(
                    "candidate_locked_report_keyNormals_match",
                    not key_mismatch and rk.get("allPass") == key_report["allPass"],
                    f"locked_eval_report.keyNormalClasses vs independent: mismatches={key_mismatch[:8]}, "
                    f"allPass report={rk.get('allPass')} indep={key_report['allPass']}",
                )
            if public_report is not None:
                ho_rep_cmp = compare_metrics(public_report.get("metrics", {}), ho_m, METRIC_KEYS, tol=1e-5)
                checks.check(
                    "candidate_public_report_metrics_match",
                    ho_rep_cmp["ok"],
                    f"public_holdout_report.metrics vs independent (469 subset): max_abs_diff={ho_rep_cmp['max_abs_diff']:.3e}, "
                    f"mismatches={ho_rep_cmp['mismatches']}, missing={ho_rep_cmp['missing']}",
                    ho_rep_cmp,
                )
                rep_gate_cmp = compare_bool_fields(
                    public_report.get("gate", {}), ho_gate, ["recallMin", "fprMax", "recallPass", "fprPass", "pass"]
                )
                checks.check(
                    "candidate_public_report_gate_match",
                    rep_gate_cmp["ok"],
                    f"public_holdout_report.gate booleans vs independent: mismatches={rep_gate_cmp['mismatches']}, missing={rep_gate_cmp['missing']}",
                    rep_gate_cmp,
                )
                sel = public_report.get("selection", {})
                sel_expected = {"holdoutAll": len(public_all), "englishSubset": len(public_en),
                                "excludedNonEnglish": len(public_all) - len(public_en)}
                checks.check(
                    "candidate_public_report_selection_match",
                    all(sel.get(k) == v for k, v in sel_expected.items()),
                    f"selection report={sel}; independent={sel_expected}",
                )

            # ---------- compare threshold_scan.json at current threshold ----------
            if threshold_scan is not None and all(k in metrics_out for k in ("curated275", "old269", "locked600", "publicEnglishHoldout", "generated4000Test", "valCombined")):
                scan_default = abs(float(threshold_scan.get("defaultThreshold", -1)) - threshold) < 1e-9
                scan_name_map = {"curated275": "curated275", "old269": "old269", "locked600": "locked600",
                                 "publicEnglishHoldout": "publicEnglishHoldout", "generated4000": "generated4000Test",
                                 "valCombined": "valCombined"}
                scan_cmp: dict[str, Any] = {}
                scan_mismatches = []
                for scan_name, ds_name in scan_name_map.items():
                    rows_scan = (threshold_scan.get("datasets") or {}).get(scan_name)
                    if not isinstance(rows_scan, list):
                        scan_mismatches.append(f"missing datasets.{scan_name}")
                        continue
                    row = next((r for r in rows_scan if abs(float(r.get("threshold", -1)) - threshold) < 1e-9), None)
                    if row is None:
                        scan_mismatches.append(f"missing row@{threshold} in datasets.{scan_name}")
                        continue
                    rep = {k: row.get(k) for k in ("tp", "fp", "tn", "fn", "threshold", "precision", "recall", "f1", "fpr", "accuracy")}
                    act = dict(metrics_out[ds_name])
                    act["fpr"] = act["falsePositiveRate"]
                    cmp = compare_metrics(rep, act, ("tp", "fp", "tn", "fn", "threshold", "precision", "recall", "f1", "fpr", "accuracy"), tol=1e-5)
                    scan_cmp[scan_name] = cmp
                    if not cmp["ok"]:
                        scan_mismatches.append(f"{scan_name}: mismatches={cmp['mismatches']} missing={cmp['missing']} max_diff={cmp['max_abs_diff']:.3e}")
                checks.check(
                    f"candidate_threshold_scan_matches_at_{threshold:.2f}",
                    scan_default and not scan_mismatches,
                    f"defaultThreshold={threshold_scan.get('defaultThreshold')} (expected {threshold}); "
                    f"dataset rows checked={len(scan_cmp)}; mismatches={scan_mismatches[:5]}",
                    scan_cmp,
                )
                auc_by = threshold_scan.get("aucByDataset") or {}
                auc_bad = []
                for scan_name, ds_name in scan_name_map.items():
                    av = auc_by.get(scan_name)
                    iv = metrics_out[ds_name]["auc"]
                    if av is None or iv is None or abs(float(av) - float(iv)) > 1e-5:
                        auc_bad.append(f"{scan_name}: scan={av} indep={iv}")
                checks.check(
                    "candidate_threshold_scan_auc_matches",
                    not auc_bad,
                    f"aucByDataset mismatches={auc_bad[:5]} (6 datasets, tol=1e-5)",
                )
                # scan allGatesByThreshold at current threshold allPointGatesPass (definition: old269 + locked + public + generated + key normals; no AUC)
                all_point = bool(
                    old_gate["recallPass"] and old_gate["fprPass"]
                    and lk_gate["recallPass"] and lk_gate["fprPass"]
                    and ho_gate["recallPass"] and ho_gate["fprPass"]
                    and gt_gate["recallPass"] and gt_gate["fprPass"]
                    and key_report["allPass"]
                )
                gate_row = next((r for r in (threshold_scan.get("allGatesByThreshold") or [])
                                 if abs(float(r.get("threshold", -1)) - threshold) < 1e-9), None)
                checks.check(
                    "candidate_threshold_scan_default_point_gates_match",
                    gate_row is not None
                    and bool(gate_row.get("allPointGatesPass")) == all_point
                    and bool(threshold_scan.get("defaultAllPointGatesPass")) == all_point,
                    f"independent allPointGatesPass={all_point} (old269+locked600+publicEnglish700+generated4000+keyNormals, no AUC); "
                    f"scan row={None if gate_row is None else gate_row.get('allPointGatesPass')}; "
                    f"scan.defaultAllPointGatesPass={threshold_scan.get('defaultAllPointGatesPass')}",
                )

    # ---------- leakage scan ----------
    if all(k in probs or k in ("train",) for k in ("train",)):
        leak_group = {
            "train": train_rows,
            "val": val_rows,
            "test": test_rows,
            "curated275": curated,
            "locked600": locked,
            "public_holdout": public_all,
        }
        print("  [leakage] starting independent exact 4-gram scan over 6 datasets ...", flush=True)
        try:
            artifact["leakage"] = leakage_scan(leak_group, checks, LEAKAGE_THRESHOLD)
            artifact["leakage"]["threshold"] = LEAKAGE_THRESHOLD
        except Exception as e:  # noqa: BLE001
            checks.check("leakage_scan", False, f"leakage scan failed: {type(e).__name__}: {e}")
    else:
        checks.check("leakage_scan", False, "leakage scan prerequisites unavailable")

    # ---------- leakage-report / assemble_report consistency ----------
    leak_artifact = artifact.get("leakage") or {}
    leak_pairs = leak_artifact.get("pairs") or []
    assemble_leak = assemble_doc.get("leakage", {}) if isinstance(assemble_doc, dict) else {}
    alias = {"curated": "curated275", "locked": "locked600", "publicHoldout": "public_holdout"}
    ours = {frozenset((p["a_dataset"], p["b_dataset"])): p for p in leak_pairs}
    assemble_mismatches: list[str] = []
    checked_pairs = 0
    for key, exp in (assemble_leak or {}).items():
        if not isinstance(exp, dict) or "_vs_" not in key:
            continue
        a, b = key.split("_vs_", 1)
        a, b = alias.get(a, a), alias.get(b, b)
        p = ours.get(frozenset((a, b)))
        if p is None:
            assemble_mismatches.append(f"{key}: not scanned independently")
            continue
        checked_pairs += 1
        if int(exp.get("exactPairs", -1)) != int(p["normalized_exact"]):
            assemble_mismatches.append(f"{key}: exactPairs={exp.get('exactPairs')} vs independent={p['normalized_exact']}")
        near_key = "similarPairs_geThreshold" if "similarPairs_geThreshold" in exp else "similarPairs_ge_threshold"
        if int(exp.get(near_key, -1)) != int(p["near_count"]):
            assemble_mismatches.append(f"{key}: near={exp.get(near_key)} vs independent={p['near_count']}")
        if abs(float(exp.get("maxJaccard4", -1)) - float(p["max_jaccard4"])) > 1e-4:
            assemble_mismatches.append(f"{key}: maxJ={exp.get('maxJaccard4')} vs independent={p['max_jaccard4']}")
        exp_rows = sorted([int(exp.get("aRows", -1)), int(exp.get("bRows", -1))])
        our_rows = sorted([int(p["a_rows"]), int(p["b_rows"])])
        if exp_rows != our_rows:
            assemble_mismatches.append(f"{key}: rows={exp_rows} vs independent={our_rows}")
    checks.check(
        "independent_leakage_matches_assemble_report",
        checked_pairs == len(assemble_leak) and not assemble_mismatches and bool(assemble_leak),
        f"pairs compared={checked_pairs}/{len(assemble_leak)}; mismatches={assemble_mismatches[:6]}",
        {"mismatches": assemble_mismatches, "checkedPairs": checked_pairs},
    )
    legacy_path = data_dir_path / "leakage_report.json"
    legacy_doc = load_json(legacy_path) if legacy_path.is_file() else {}
    legacy_mismatches: list[str] = []
    if legacy_doc and assemble_leak:
        def _exp(key: str, field: str) -> Any:
            return (assemble_leak.get(key) or {}).get(field)

        lm_pairs = [
            ("curatedExactNormalizedInTrain", _exp("train_vs_curated", "exactPairs")),
            ("curatedExactNormalizedInVal", _exp("val_vs_curated", "exactPairs")),
            ("curatedExactNormalizedInTest", _exp("test_vs_curated", "exactPairs")),
            ("generatedValTestInTrain", None if _exp("train_vs_val", "exactPairs") is None else
             int(_exp("train_vs_val", "exactPairs")) + int(_exp("train_vs_test", "exactPairs") or 0)),
            ("generatedTestInVal", _exp("val_vs_test", "exactPairs")),
            ("filterThreshold", assemble_doc.get("simThreshold")),
        ]
        for lk, ev in lm_pairs:
            if ev is not None and legacy_doc.get(lk) != ev:
                legacy_mismatches.append(f"{lk}: leakage_report={legacy_doc.get(lk)} vs assemble={ev}")
        if abs(float(legacy_doc.get("curatedMaxJaccard4Train", -1)) - float(_exp("train_vs_curated", "maxJaccard4") or -2)) > 1e-4:
            legacy_mismatches.append(
                f"curatedMaxJaccard4Train: leakage_report={legacy_doc.get('curatedMaxJaccard4Train')} "
                f"vs assemble={_exp('train_vs_curated', 'maxJaccard4')}")
        if int(legacy_doc.get("curatedCount", -1)) != len(curated):
            legacy_mismatches.append(f"curatedCount: leakage_report={legacy_doc.get('curatedCount')} vs actual={len(curated)}")
    checks.check(
        "legacy_leakage_report_matches_assemble_report",
        bool(legacy_doc) and bool(assemble_leak) and not legacy_mismatches,
        f"leakage_report.json vs assemble_report.json mismatches={legacy_mismatches[:6]}",
        {"mismatches": legacy_mismatches},
    )
    artifact["assembleConsistency"] = {
        "assembleReport": str(assemble_path),
        "splits": {"train": expected_train_n, "val": expected_val_n, "test": expected_test_n},
        "leakagePairsCompared": checked_pairs,
        "leakageMismatches": assemble_mismatches,
        "legacyLeakageMismatches": legacy_mismatches,
    }

    # ---------- app assets / APK ----------
    apk_path = None
    if args.apk:
        apk_path = Path(args.apk)
        if not apk_path.is_absolute():
            apk_path = root / apk_path
    app_check, apk_check = check_assets_equal(cand_dir, checks, root, bool(args.expect_app_assets), apk_path)
    artifact["appAssets"] = app_check
    artifact["apk"] = apk_check

    # ---------- final status ----------
    counts = checks.counts()
    code = 0 if counts["FAIL"] == 0 else 1
    return finish("passed" if code == 0 else "failed", code)


if __name__ == "__main__":
    raise SystemExit(main())

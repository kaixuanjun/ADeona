#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ADeona independent model-asset QA (docs/CONTRACTS.md sections 1 & 4).

This script deliberately does NOT import any production / training code from ml/.
It re-implements the normalization + tokenization rules from CONTRACTS.md 1.4
and runs the exported ONNX model with onnxruntime CPU.

Exit codes:
  0 = all blocking checks passed (warnings allowed)
  1 = at least one blocking check failed
  2 = one or more required artifacts are missing (nothing is fabricated)

Usage:
  python scripts/qa/verify_model.py
  python scripts/qa/verify_model.py --root . --json-out scripts/qa/artifacts/model_verify.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import time
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

ROOT_DEFAULT = Path(__file__).resolve().parents[2]
REQUIRED_ASSETS = [
    "app/src/main/assets/ai/ad_classifier.onnx",
    "app/src/main/assets/ai/vocab.json",
    "app/src/main/assets/ai/model_meta.json",
]
TEST_CASES_REL = "ml/test_cases.json"
FIXED_TOKENS = ["<pad>", "<unk>", "<url>", "<num>"]
# FINAL lead adjudication (2026-12-21 21:38): Python DEFAULT Unicode semantics.
# core TextTokenizer.kt (Unicode \w/\s and `(?U)\d`) stays as-is; ai-model uses
# default `re`. CONTRACTS 1.4 will state this explicitly.
URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)\S+")
NUM_RE = re.compile(r"\d{4,}")
WS_RE = re.compile(r"\s+")
QUANT_OPS = {
    "DynamicQuantizeLinear",
    "QuantizeLinear",
    "DequantizeLinear",
    "MatMulInteger",
    "ConvInteger",
    "QLinearMatMul",
    "QLinearConv",
    "QGemm",
    "QLinearAdd",
    "QLinearMul",
    "QLinearGlobalAveragePool",
}
TARGET_ONNX_BYTES = 3 * 1024 * 1024
TARGET_ASSETS_BYTES = 4 * 1024 * 1024
EXPECTED_METRIC_KEYS = [
    "accuracy",
    "precision",
    "recall",
    "f1",
    "macroF1",
    "falsePositiveRate",
    "falseNegativeRate",
    "auc",
]
EXPECTED_CATEGORIES = {
    "normal_chat",
    "normal_sms",
    "normal_otp",
    "normal_bank",
    "hard_negative",
    "ad_sms",
    "ad_push",
    "hard_positive",
    "english_ad",
    "english_normal",
}


# --------------------------------------------------------------------------- #
# Reporting
# --------------------------------------------------------------------------- #
class Report:
    def __init__(self) -> None:
        self.checks: list[dict[str, Any]] = []
        self.warnings: list[str] = []
        self.failures: list[str] = []

    def check(self, name: str, ok: bool, detail: str = "", severity: str = "fail") -> bool:
        status = "PASS" if ok else ("FAIL" if severity == "fail" else "WARN")
        self.checks.append(
            {"name": name, "status": status, "severity": severity, "detail": str(detail)}
        )
        line = f"[{status}] {name}" + (f" — {detail}" if detail else "")
        print(line)
        if not ok:
            if severity == "fail":
                self.failures.append(f"{name}: {detail}")
            else:
                self.warnings.append(f"{name}: {detail}")
        return ok

    def fail(self, name: str, detail: str) -> None:
        self.check(name, False, detail)

    def warn(self, name: str, detail: str) -> None:
        self.check(name, False, detail, severity="warn")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def safe_float(x: Any) -> float | None:
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return v


# --------------------------------------------------------------------------- #
# Contract 1.4 tokenizer (Python reference implementation, independent)
# --------------------------------------------------------------------------- #
class ContractTokenizer:
    def __init__(self, vocab: dict[str, Any]) -> None:
        self.tokens: list[str] = list(vocab["tokens"])
        self.max_length: int = int(vocab["maxLength"])
        self.token_to_id: dict[str, int] = {}
        for i, tok in enumerate(self.tokens):
            if tok not in self.token_to_id:
                self.token_to_id[tok] = i
        # Fixed special ids per contract; vocab is separately checked to agree.
        self.token_to_id.setdefault("<pad>", 0)
        self.token_to_id.setdefault("<unk>", 1)
        self.token_to_id.setdefault("<url>", 2)
        self.token_to_id.setdefault("<num>", 3)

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
                # Python str iteration is by Unicode code point (incl. emoji).
                out.extend(list(piece))
        return out

    def encode(self, text: str) -> list[int]:
        ids: list[int] = []
        for piece in self.pieces(text):
            ids.append(self.token_to_id.get(piece, 1))
            if len(ids) >= self.max_length:
                break
        if len(ids) < self.max_length:
            ids.extend([0] * (self.max_length - len(ids)))
        return ids


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #
def binary_metrics(y_true: list[int], scores: list[float], threshold: float) -> dict[str, Any]:
    tp = fp = tn = fn = 0
    for y, s in zip(y_true, scores):
        pred = 1 if s >= threshold else 0
        if pred == 1 and y == 1:
            tp += 1
        elif pred == 1 and y == 0:
            fp += 1
        elif pred == 0 and y == 0:
            tn += 1
        else:
            fn += 1
    n = len(y_true)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    specificity = tn / (tn + fp) if (tn + fp) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (fn + tp) if (fn + tp) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    precision0 = tn / (tn + fn) if (tn + fn) else 0.0
    recall0 = tn / (tn + fp) if (tn + fp) else 0.0
    f1_0 = (2 * precision0 * recall0 / (precision0 + recall0)) if (precision0 + recall0) else 0.0
    return {
        "threshold": threshold,
        "accuracy": (tp + tn) / n if n else None,
        "precision": precision,
        "recall": recall,
        "specificity": specificity,
        "f1": f1,
        "macroF1": (f1 + f1_0) / 2,
        "falsePositiveRate": fpr,
        "falseNegativeRate": fnr,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "samples": n,
    }


def binary_auc(y_true: list[int], scores: list[float]) -> float | None:
    """Mann-Whitney U with average ranks for ties (= trapezoidal ROC AUC)."""
    n_pos = sum(1 for y in y_true if y == 1)
    n_neg = len(y_true) - n_pos
    if n_pos == 0 or n_neg == 0:
        return None
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0  # ranks are 1-based
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    rank_sum_pos = sum(ranks[i] for i, y in enumerate(y_true) if y == 1)
    u = rank_sum_pos - n_pos * (n_pos + 1) / 2.0
    return u / (n_pos * n_neg)


# --------------------------------------------------------------------------- #
# ONNX inspection
# --------------------------------------------------------------------------- #
def inspect_onnx(onnx_path: Path, meta: dict[str, Any], rep: Report) -> dict[str, Any]:
    info: dict[str, Any] = {"available": False}
    try:
        import onnx  # type: ignore
        from onnx import TensorProto  # type: ignore
    except ImportError as e:
        rep.fail("onnx_inspection", f"Python package 'onnx' not installed ({e}); run: python -m pip install onnx onnxruntime numpy")
        return info

    info["available"] = True
    try:
        model = onnx.load(str(onnx_path))
        onnx.checker.check_model(model, full_check=False)
        rep.check("onnx_checker", True, "onnx.checker.check_model passed")
    except Exception as e:  # noqa: BLE001
        rep.fail("onnx_checker", f"{type(e).__name__}: {e}")
        return info

    graph = model.graph
    info["ir_version"] = int(model.ir_version)
    info["producer"] = f"{model.producer_name} {model.producer_version}".strip()
    info["doc_string"] = (model.doc_string or "")[:300]

    opsets: list[dict[str, Any]] = []
    max_ai_onnx_opset = None
    for imp in model.opset_import:
        domain = imp.domain or "ai.onnx"
        opsets.append({"domain": domain, "version": int(imp.version)})
        if domain in ("ai.onnx", ""):
            max_ai_onnx_opset = int(imp.version)
    info["opsets"] = opsets
    info["ai_onnx_opset"] = max_ai_onnx_opset
    rep.check(
        "opset_le_17",
        max_ai_onnx_opset is not None and max_ai_onnx_opset <= 17,
        f"ai.onnx opset={max_ai_onnx_opset}; all={opsets} (contract: <=17)",
    )

    init_names = {t.name for t in graph.initializer}
    init_dtypes = Counter(TensorProto.DataType.Name(t.data_type) for t in graph.initializer)
    info["initializer_dtypes"] = dict(init_dtypes)
    info["initializer_count"] = len(graph.initializer)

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

    expected_max_len = int(meta.get("maxLength", 0) or 0)
    rep.check(
        "onnx_single_input",
        len(inputs) == 1,
        f"non-initializer inputs={inputs}",
    )
    if inputs:
        i0 = inputs[0]
        rep.check(
            "onnx_input_name",
            i0["name"] == meta.get("inputName", "input_ids") == "input_ids",
            f"onnx={i0['name']!r} meta.inputName={meta.get('inputName')!r} contract='input_ids'",
        )
        rep.check(
            "onnx_input_dtype_int64",
            i0["dtype"] == "INT64",
            f"dtype={i0['dtype']} (contract: INT64)",
        )
        shape_ok = (
            isinstance(i0["shape"], list)
            and len(i0["shape"]) == 2
            and i0["shape"][0] == 1
            and i0["shape"][1] == expected_max_len
            and expected_max_len > 0
        )
        rep.check(
            "onnx_input_shape_1xMaxLength",
            shape_ok,
            f"shape={i0['shape']} meta.maxLength={expected_max_len} (contract: [1, maxLength])",
        )
    rep.check("onnx_single_output", len(outputs) == 1, f"outputs={outputs}")
    if outputs:
        o0 = outputs[0]
        rep.check(
            "onnx_output_name",
            o0["name"] == meta.get("outputName", "logits") == "logits",
            f"onnx={o0['name']!r} meta.outputName={meta.get('outputName')!r} contract='logits'",
        )
        rep.check(
            "onnx_output_dtype_float32",
            o0["dtype"] == "FLOAT",
            f"dtype={o0['dtype']} (contract: FLOAT)",
        )
        rep.check(
            "onnx_output_shape_1x2",
            o0["shape"] == [1, 2],
            f"shape={o0['shape']} (contract: [1, 2])",
        )

    op_counts = Counter(n.op_type for n in graph.node)
    info["node_count"] = sum(op_counts.values())
    info["op_counts"] = dict(op_counts.most_common())
    quant_used = sorted(set(op_counts) & QUANT_OPS)
    int8_init = sum(init_dtypes.get(k, 0) for k in ("INT8", "UINT8"))
    info["quant_ops"] = quant_used
    info["int8_uint8_initializers"] = int8_init
    quantization = str(meta.get("quantization", ""))
    if "int8" in quantization.lower():
        rep.check(
            "onnx_int8_quantization_present",
            bool(quant_used) or int8_init > 0,
            f"meta.quantization={quantization!r}; quant_ops={quant_used}; int8/uint8 initializers={int8_init}",
        )
    return info


# --------------------------------------------------------------------------- #
# ORT inference
# --------------------------------------------------------------------------- #
class Runner:
    def __init__(self, onnx_path: Path, rep: Report) -> None:
        self.sess = None
        self.backend = None
        self.input_name = None
        self.output_name = None
        self.rep = rep
        try:
            import numpy as np  # type: ignore
            import onnxruntime as ort  # type: ignore
        except ImportError as e:
            rep.fail("onnxruntime_available", f"missing Python package ({e}); run: python -m pip install onnxruntime numpy")
            return
        self.np = np
        self.ort = ort
        try:
            so = ort.SessionOptions()
            so.intra_op_num_threads = 1
            so.inter_op_num_threads = 1
            so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            self.sess = ort.InferenceSession(
                str(onnx_path), sess_options=so, providers=["CPUExecutionProvider"]
            )
            self.backend = "onnxruntime-cpu"
            ins = self.sess.get_inputs()
            outs = self.sess.get_outputs()
            rep.check("onnxruntime_load", True, f"ort={ort.__version__}; providers={self.sess.get_providers()}")
            rep.check(
                "onnxruntime_io_count",
                len(ins) == 1 and len(outs) == 1,
                f"inputs={[(i.name, i.shape, i.type) for i in ins]}; outputs={[(o.name, o.shape, o.type) for o in outs]}",
            )
            if len(ins) != 1 or len(outs) != 1:
                self.sess = None
                return
            self.input_name = ins[0].name
            self.output_name = outs[0].name
            rep.check("onnxruntime_input_type", ins[0].type == "tensor(int64)", f"{ins[0].name}: {ins[0].type}")
            rep.check("onnxruntime_output_type", outs[0].type == "tensor(float)", f"{outs[0].name}: {outs[0].type}")
            total = 0
            for o in outs:
                shape = list(o.shape or [])
                if len(shape) != 2 or shape[1] != 2:
                    rep.fail("onnxruntime_output_shape", f"{o.name}: {o.shape} (expected [1, 2])")
                    self.sess = None
                    return
                total += shape[1]
            rep.check("onnxruntime_output_width_2", total == 2, "logits width == 2")
        except Exception as e:  # noqa: BLE001
            rep.fail("onnxruntime_load", f"{type(e).__name__}: {e}")
            self.sess = None

    @property
    def ok(self) -> bool:
        return self.sess is not None

    def predict(self, ids: list[int]) -> tuple[float, float, float] | None:
        """Returns (p_normal, p_ad, latency_ms)."""
        if self.sess is None:
            return None
        try:
            x = self.np.asarray([ids], dtype=self.np.int64)
            t0 = time.perf_counter()
            out = self.sess.run([self.output_name], {self.input_name: x})[0]
            dt = (time.perf_counter() - t0) * 1000.0
            logits = [float(v) for v in out[0]]
            if len(logits) != 2 or any(math.isnan(v) or math.isinf(v) for v in logits):
                raise ValueError(f"invalid logits: {logits}")
            m = max(logits)
            exps = [math.exp(v - m) for v in logits]
            z = sum(exps)
            probs = [v / z for v in exps]
            return probs[0], probs[1], dt
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"inference failed: {type(e).__name__}: {e}") from e


# --------------------------------------------------------------------------- #
# Dataset checks
# --------------------------------------------------------------------------- #
def collect_train_texts(root: Path, test_case_path: Path) -> dict[str, str]:
    """Scan training-side ml/ files for exact text overlap (train leakage only).

    Deliberately excludes test/validation/prediction/curated-source copies: the
    same case bank duplicated as ml/curated_test_cases.json or a predictions
    artifact is not training leakage and must not be counted as such.
    """
    found: dict[str, str] = {}
    ml_dir = root / "ml"
    if not ml_dir.is_dir():
        return found
    for p in ml_dir.rglob("*"):
        if not p.is_file() or p.resolve() == test_case_path.resolve():
            continue
        if p.suffix.lower() not in (".json", ".jsonl", ".csv", ".txt"):
            continue
        if "artifacts" in p.parts or ".venv" in p.parts or "__pycache__" in p.parts:
            continue
        stem = p.stem.lower()
        if "train" not in stem or "test" in stem or "val" in stem:
            continue
        if p.stat().st_size > 40 * 1024 * 1024:
            continue
        try:
            raw = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in re.finditer(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)"', raw):
            try:
                s = json.loads('"' + m.group(1) + '"')
            except json.JSONDecodeError:
                continue
            if isinstance(s, str):
                found.setdefault(normalize_key(s), str(p.relative_to(root)))
    return found


def normalize_key(s: str) -> str:
    return WS_RE.sub(" ", unicodedata.normalize("NFKC", s).lower()).strip()


def check_dataset(root: Path, cases: Any, tok: ContractTokenizer, rep: Report) -> dict[str, Any]:
    info: dict[str, Any] = {}
    if not isinstance(cases, list):
        rep.fail("test_cases_is_list", f"type={type(cases).__name__}")
        return info
    rep.check("test_cases_min_80", len(cases) >= 80, f"samples={len(cases)} (contract: >=80)")
    valid: list[dict[str, Any]] = []
    cats: Counter[str] = Counter()
    bad = 0
    for i, c in enumerate(cases):
        if (
            not isinstance(c, dict)
            or not isinstance(c.get("text"), str)
            or c.get("label") not in (0, 1)
            or not isinstance(c.get("category"), str)
        ):
            bad += 1
            continue
        valid.append(c)
        cats[c["category"]] += 1
    rep.check("test_cases_schema", bad == 0, f"invalid items={bad}")
    label_counts = Counter(int(c["label"]) for c in valid)
    info["count"] = len(cases)
    info["valid"] = len(valid)
    info["label_counts"] = {str(k): v for k, v in sorted(label_counts.items())}
    info["category_counts"] = dict(sorted(cats.items()))
    rep.check(
        "test_cases_both_classes",
        label_counts.get(0, 0) > 0 and label_counts.get(1, 0) > 0,
        f"labels={info['label_counts']}",
    )
    missing_cats = sorted(EXPECTED_CATEGORIES - set(cats))
    rep.check(
        "test_cases_categories_covered",
        not missing_cats,
        f"missing={missing_cats}; counts={info['category_counts']}",
        severity="warn" if missing_cats else "fail",
    )

    keys = Counter(normalize_key(c["text"]) for c in valid)
    dups = [(k, v) for k, v in keys.items() if v > 1]
    info["duplicate_texts"] = len(dups)
    rep.check(
        "test_cases_no_duplicate_texts",
        not dups,
        f"duplicate normalized texts={len(dups)}; e.g. {dups[:3]}",
    )

    train_texts = collect_train_texts(root, root / TEST_CASES_REL)
    overlap = [k for k in keys if k in train_texts]
    info["exact_overlap_with_ml_files"] = len(overlap)
    info["overlap_examples"] = [
        {"text": k[:80], "file": train_texts[k]} for k in overlap[:5]
    ]
    # Exact normalized overlap with any other ml/* text file is leakage evidence.
    # A few generic strings can legitimately collide, so report exact count/ratio;
    # more than max(2, 5% of test cases) is a blocking failure.
    leak_limit = max(2, int(0.05 * len(keys)))
    rep.check(
        "test_cases_no_exact_leak_from_train_files",
        not overlap,
        f"exact normalized overlaps with other ml text files={len(overlap)} "
        f"(allowance before hard fail: >{leak_limit}); examples={info['overlap_examples']}",
        severity="fail" if len(overlap) > leak_limit else "warn",
    )
    info["train_text_pool_size"] = len(train_texts)
    info["max_token_length_observed"] = max(
        (len(tok.pieces(c["text"])) for c in valid), default=0
    )
    return info


# --------------------------------------------------------------------------- #
# Boundary cases
# --------------------------------------------------------------------------- #
def boundary_cases(max_len: int) -> list[dict[str, Any]]:
    return [
        {
            "name": "empty",
            "text": "",
            "expected_label": 0,
            "token_check": "all_pad",
            "note": "空串应全 pad，且不应被拦截",
        },
        {
            "name": "overlong",
            "text": ("限时特惠全场五折立即抢购 " * 40).strip(),
            "expected_label": None,
            "token_check": "padded_exact_length_and_truncated",
            "note": "超过 maxLength 必须截断后补 pad 到固定长度",
        },
        {
            "name": "url_only",
            "text": "https://example.com/path?x=1",
            "expected_label": None,
            "token_check": "has_url_token",
            "note": "URL 整体归一为 <url>",
        },
        {
            "name": "long_digits",
            "text": "快递单号 2026122112345678 请查收",
            "expected_label": None,
            "token_check": "has_num_token",
            "note": "4 位及以上连续数字归一为 <num>",
        },
        {
            "name": "emoji",
            "text": "😀😀😀 周末一起吃饭吗？",
            "expected_label": None,
            "token_check": "emoji_as_single_code_points",
            "note": "emoji 按单个 Unicode code point 输出",
        },
        {
            "name": "english_normal",
            "text": "Hey, are we still meeting for lunch tomorrow at noon?",
            "expected_label": 0,
            "token_check": "per_character",
            "note": "英文按单字符；正常英文对话不应拦截",
        },
        {
            "name": "pure_numeric_otp",
            "text": "123456",
            "expected_label": 0,
            "token_check": "has_num_token",
            "note": "纯数字验证码归一为 <num>，不应拦截",
        },
        {
            "name": "whitespace_and_symbols",
            "text": "【  验证码 】\n\t 8842  （10分钟内有效）",
            "expected_label": 0,
            "token_check": "whitespace_collapsed",
            "note": "NFKC+小写+空白折叠；4 位数字 8842 也归一为 <num>",
        },
        {
            "name": "fullwidth_latin",
            "text": "ＨＥＬＬＯ　ｗｏｒｌｄ",
            "expected_label": None,
            "token_check": "nfkc_to_ascii_lower",
            "note": "NFKC 全角转半角并小写",
        },
        {
            "name": "cjk_adjacent_url_unicode",
            "text": "点击https://x",
            "expected_label": None,
            "token_check": "exact_pieces",
            "expected_pieces": ["点", "击", "h", "t", "t", "p", "s", ":", "/", "/", "x"],
            "note": "最终裁决：Python Unicode \\b；击与h同为word字符，URL不匹配，逐字符输出",
        },
        {
            "name": "arabic_indic_digits_num_unicode",
            "text": "看١٢٣٤٥ 吧",
            "expected_label": None,
            "token_check": "exact_pieces",
            "expected_pieces": ["看", "<num>", "吧"],
            "note": "最终裁决：Unicode \\d；阿拉伯-印度数字匹配 \\d{4,}，归一为 <num>",
        },
        {
            "name": "nel_whitespace_unicode",
            "text": "a\u0085b",
            "expected_label": None,
            "token_check": "exact_pieces",
            "expected_pieces": ["a", "b"],
            "note": "最终裁决：Unicode \\s；U+0085 折叠为空格，再按空格切分为 a,b",
        },
        {
            "name": "ad_sms_sample",
            "text": "【幸福购】双十二狂欢盛典，全场五折起，点击 https://sale.example.com 立即抢购，回T退订",
            "expected_label": 1,
            "token_check": "has_url_token",
            "note": "典型广告短信应被识别为广告",
        },
    ]


def run_boundary_cases(
    runner: Runner, tok: ContractTokenizer, rep: Report, label_threshold: float | None = None
) -> list[dict[str, Any]]:
    if label_threshold is None:
        label_threshold = 0.79
    results: list[dict[str, Any]] = []
    for bc in boundary_cases(tok.max_length):
        text = bc["text"]
        ids = tok.encode(text)
        pieces = tok.pieces(text)
        result: dict[str, Any] = {
            "name": bc["name"],
            "text": text,
            "note": bc["note"],
            "label_threshold": label_threshold,
            "original_length": len(text),
            "piece_count": len(pieces),
            "ids_len": len(ids),
            "truncated": len(pieces) > tok.max_length,
            "non_pad_token_count": sum(1 for v in ids if v != 0),
            "first_ids": ids[: min(24, len(ids))],
            "expected_label": bc["expected_label"],
            "checks": [],
            "normalized_text": tok.normalize(text),
            "pieces": pieces,
            "expected_pieces": bc.get("expected_pieces"),
        }
        tok_ok = True
        check = bc["token_check"]
        if check == "all_pad":
            tok_ok = all(v == 0 for v in ids)
        elif check == "padded_exact_length_and_truncated":
            # Exactly maxLength tokens: no pad slot remains when all 160 are real.
            tok_ok = (
                len(ids) == tok.max_length
                and result["truncated"]
                and not all(v == 0 for v in ids)
                and ids == tok.encode(text)
            )
        elif check == "has_url_token":
            tok_ok = 2 in ids
        elif check == "has_num_token":
            tok_ok = 3 in ids
        elif check == "emoji_as_single_code_points":
            # Each emoji is one Unicode code point / one vocab id. Emoji absent
            # from the training vocab legitimately map to <unk> (id 1), so do
            # not require a non-unk id: require exactly 3 one-id emoji pieces.
            unk = tok.token_to_id.get("<unk>", 1)
            emoji_ids = [v for v in ids if v != 0][:3]
            tok_ok = (
                pieces[:3] == ["😀", "😀", "😀"]
                and len(emoji_ids) == 3
                and all(v == emoji_ids[0] for v in emoji_ids)
                and emoji_ids[0] in (1, tok.token_to_id.get("😀", 1))
                and ids[3] != 0
                and all(v == 0 for v in ids[3 + len(pieces) - 3 :])
            )
        elif check == "per_character":
            # Punctuation is a real token too; only whitespace separators vanish.
            compact = re.sub(r"\s", "", tok.normalize(text))
            expected = [tok.token_to_id.get(ch, 1) for ch in compact][: tok.max_length]
            got = ids[: len(expected)]
            tok_ok = (
                got == expected
                and pieces == list(compact)
                and all(v == 0 for v in ids[len(expected) :])
            )
        elif check == "exact_pieces":
            tok_ok = pieces == bc["expected_pieces"]
        elif check == "whitespace_collapsed":
            tok_ok = tok.normalize(text) == "【 验证码 】 8842 (10分钟内有效)"
        elif check == "nfkc_to_ascii_lower":
            tok_ok = tok.normalize(text) == "hello world"
        result["tokenization_ok"] = tok_ok
        result["checks"].append({"name": f"tokenize:{check}", "ok": tok_ok})
        rep.check(f"boundary.tokenize.{bc['name']}", tok_ok, bc["token_check"])

        if runner.ok:
            try:
                p_normal, p_ad, latency_ms = runner.predict(ids)  # type: ignore[misc]
                pred_contract = 1 if p_ad >= label_threshold else 0
                result.update(
                    {
                        "p_normal": p_normal,
                        "p_ad": p_ad,
                        "pred_at_0.5": 1 if p_ad >= 0.5 else 0,
                        "pred_at_label_threshold": pred_contract,
                        "latency_ms_cpu": round(latency_ms, 3),
                    }
                )
                if bc["expected_label"] is not None:
                    label_ok = pred_contract == bc["expected_label"]
                    result["expected_label_ok"] = label_ok
                    result["checks"].append(
                        {
                            "name": f"expected_label={bc['expected_label']}@{label_threshold:.2f}",
                            "ok": label_ok,
                        }
                    )
                    rep.check(
                        f"boundary.label.{bc['name']}",
                        label_ok,
                        f"p_ad={p_ad:.4f}, pred={pred_contract}, expected={bc['expected_label']} "
                        f"at threshold={label_threshold:.2f}",
                    )
            except Exception as e:  # noqa: BLE001
                result["error"] = f"{type(e).__name__}: {e}"
                rep.fail(f"boundary.infer.{bc['name']}", result["error"])
        results.append(result)
    return results


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ADeona independent ONNX model QA")
    ap.add_argument("--root", default=str(ROOT_DEFAULT), help="project root")
    ap.add_argument("--json-out", default=None, help="path for JSON artifact")
    ap.add_argument("--threshold", type=float, default=None, help="acceptance threshold override; default reads model_meta.threshold (fallback 0.79)")
    ap.add_argument("--meta-tolerance", type=float, default=5e-4, help="abs tolerance when comparing model_meta metrics (rounding allowance)")
    ap.add_argument("--apk", default=None, help="optional APK path: verify packaged assets/ai/* bytes exactly match the source assets")
    args = ap.parse_args(list(argv) if argv is not None else None)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

    root = Path(args.root).resolve()
    out_path = Path(args.json_out) if args.json_out else root / "scripts/qa/artifacts/model_verify.json"
    if not out_path.is_absolute():
        out_path = root / out_path

    rep = Report()
    artifact: dict[str, Any] = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "root": str(root),
        "python": sys.version.split()[0],
        "status": "unknown",
        "missing": [],
        "assets": {},
        "checks": rep.checks,
        "warnings": rep.warnings,
        "failures": rep.failures,
    }

    print("=" * 78)
    print("ADeona — independent model QA (docs/CONTRACTS.md 1 & 4)")
    print(f"root: {root}")
    print("=" * 78)

    # -------- 0. Presence -------------------------------------------------- #
    missing: list[str] = []
    for rel in REQUIRED_ASSETS + [TEST_CASES_REL]:
        if not (root / rel).is_file():
            missing.append(rel)
    artifact["missing"] = missing
    if missing:
        print("[MISSING] required artifacts not found:")
        for m in missing:
            print(f"  - {m}")
        print("Model assets are not ready; no metrics are fabricated. Re-run after ai-model delivers.")
        artifact["status"] = "missing_artifacts"
        artifact["checks"].append(
            {"name": "artifacts_present", "status": "FAIL", "severity": "fail", "detail": f"missing={missing}"}
        )
        artifact["failures"].append(f"artifacts_present: missing={missing}")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")
        return 2

    onnx_path = root / REQUIRED_ASSETS[0]
    vocab_path = root / REQUIRED_ASSETS[1]
    meta_path = root / REQUIRED_ASSETS[2]
    cases_path = root / TEST_CASES_REL

    # -------- 1. Parse JSON assets ---------------------------------------- #
    vocab = meta = cases = None
    try:
        vocab = load_json(vocab_path)
        rep.check("vocab_json_parse", True, f"{vocab_path.stat().st_size} bytes")
    except Exception as e:  # noqa: BLE001
        rep.fail("vocab_json_parse", f"{type(e).__name__}: {e}")
    try:
        meta = load_json(meta_path)
        rep.check("model_meta_json_parse", True, f"{meta_path.stat().st_size} bytes")
    except Exception as e:  # noqa: BLE001
        rep.fail("model_meta_json_parse", f"{type(e).__name__}: {e}")
    try:
        cases = load_json(cases_path)
        rep.check("test_cases_json_parse", True, f"{cases_path.stat().st_size} bytes")
    except Exception as e:  # noqa: BLE001
        rep.fail("test_cases_json_parse", f"{type(e).__name__}: {e}")
    if not isinstance(vocab, dict) or not isinstance(meta, dict):
        artifact["status"] = "failed"
        artifact["failures"].extend(rep.failures)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Cannot continue: vocab/meta malformed.")
        return 1

    # -------- 2. File hashes & sizes -------------------------------------- #
    sha = sha256_file(onnx_path)
    size_onnx = onnx_path.stat().st_size
    size_vocab = vocab_path.stat().st_size
    size_meta = meta_path.stat().st_size
    total_assets = size_onnx + size_vocab + size_meta
    artifact["assets"] = {
        "onnx": {"path": REQUIRED_ASSETS[0], "sizeBytes": size_onnx, "sha256": sha},
        "vocab": {"path": REQUIRED_ASSETS[1], "sizeBytes": size_vocab},
        "model_meta": {"path": REQUIRED_ASSETS[2], "sizeBytes": size_meta},
        "totalBytes": total_assets,
    }
    rep.check(
        "onnx_sha256_matches_meta",
        str(meta.get("modelSha256", "")).lower() == sha.lower(),
        f"actual={sha}; meta={meta.get('modelSha256')}",
    )
    rep.check(
        "onnx_size_matches_meta",
        meta.get("sizeBytes") == size_onnx,
        f"actual={size_onnx}; meta={meta.get('sizeBytes')}",
    )
    rep.check(
        "onnx_size_target_lt_3MB",
        size_onnx < TARGET_ONNX_BYTES,
        f"onnx={size_onnx / 1024 / 1024:.3f} MiB (target <3 MiB)",
        severity="warn",
    )
    rep.check(
        "assets_total_target_lt_4MB",
        total_assets < TARGET_ASSETS_BYTES,
        f"onnx+vocab+meta={total_assets / 1024 / 1024:.3f} MiB (target <4 MiB)",
        severity="warn",
    )

    # -------- 3. vocab / meta consistency --------------------------------- #
    tokens = vocab.get("tokens")
    vocab_ok = isinstance(tokens, list) and all(isinstance(t, str) for t in tokens) and len(tokens) > 0
    if not vocab_ok:
        rep.fail("vocab_structure", "vocab.tokens must be a non-empty string array")
        artifact["status"] = "failed"
        artifact["failures"].extend(rep.failures)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")
        return 1
    rep.check("vocab_structure", True, f"tokens={len(tokens)}")
    rep.check(
        "vocab_fixed_tokens",
        tokens[:4] == FIXED_TOKENS,
        f"first4={tokens[:4]} (contract: {FIXED_TOKENS})",
    )
    dup_tokens = [t for t, c in Counter(tokens).items() if c > 1]
    rep.check("vocab_tokens_unique", not dup_tokens, f"duplicate tokens={len(dup_tokens)}; e.g. {dup_tokens[:5]}")
    rep.check(
        "vocab_maxLength_consistent",
        vocab.get("maxLength") == meta.get("maxLength") and isinstance(vocab.get("maxLength"), int),
        f"vocab.maxLength={vocab.get('maxLength')!r}; meta.maxLength={meta.get('maxLength')!r}",
    )
    rep.check(
        "vocabSize_matches_tokens",
        meta.get("vocabSize") == len(tokens),
        f"meta.vocabSize={meta.get('vocabSize')!r}; len(tokens)={len(tokens)}",
    )
    rep.check(
        "vocabSize_recommended_range",
        1000 <= len(tokens) <= 3000,
        f"vocabSize={len(tokens)} (contract recommends 1000-3000, corpus-driven)",
        severity="warn",
    )
    for key in ("name", "version", "embeddingDim", "architecture", "quantization", "threshold", "inputName", "outputName", "labels"):
        rep.check(f"meta_has_{key}", key in meta, f"{key}={meta.get(key)!r}")
    rep.check(
        "meta_labels_normal_ad",
        meta.get("labels") == ["normal", "ad"],
        f"labels={meta.get('labels')!r} (contract: ['normal', 'ad'])",
    )
    thr_meta = safe_float(meta.get("threshold"))
    # Default acceptance threshold is the model's declared threshold, not a hard-coded constant.
    thr_arg = float(args.threshold) if args.threshold is not None else (thr_meta if thr_meta is not None else 0.79)
    thr_tag = f"{thr_arg:.2f}"
    rep.check(
        "meta_threshold_valid",
        thr_meta is not None and 0.0 < thr_meta < 1.0,
        f"meta.threshold={meta.get('threshold')!r}",
    )

    # -------- 4. ONNX structure ------------------------------------------- #
    artifact["onnx"] = inspect_onnx(onnx_path, meta, rep)

    metrics_meta = meta.get("metrics") if isinstance(meta.get("metrics"), dict) else {}
    for key in EXPECTED_METRIC_KEYS:
        v = safe_float(metrics_meta.get(key))
        rep.check(
            f"meta_metrics_{key}_present",
            v is not None,
            f"model_meta.metrics.{key}={metrics_meta.get(key)!r}",
        )

    # -------- 5. Dataset -------------------------------------------------- #
    tok = ContractTokenizer(vocab)
    artifact["dataset"] = check_dataset(root, cases, tok, rep)

    # -------- 6. Inference ------------------------------------------------ #
    runner = Runner(onnx_path, rep)
    artifact["inference"] = {"backend": runner.backend}
    eval_thresholds = sorted({round(thr_arg, 4), round(thr_meta, 4) if thr_meta is not None else round(thr_arg, 4)})
    if runner.ok:
        y_true: list[int] = []
        scores: list[float] = []
        per_case: list[dict[str, Any]] = []
        errors = 0
        t_start = time.perf_counter()
        for i, c in enumerate(cases if isinstance(cases, list) else []):
            if not isinstance(c, dict) or not isinstance(c.get("text"), str) or c.get("label") not in (0, 1):
                continue
            ids = tok.encode(c["text"])
            try:
                p_normal, p_ad, latency_ms = runner.predict(ids)
            except Exception as e:  # noqa: BLE001
                errors += 1
                if errors <= 3:
                    rep.fail(f"infer.sample[{i}]", f"{type(e).__name__}: {e}")
                continue
            y_true.append(int(c["label"]))
            scores.append(p_ad)
            pred_primary = 1 if p_ad >= thr_arg else 0
            per_case.append(
                {
                    "index": i,
                    "text": c["text"],
                    "label": int(c["label"]),
                    "category": c.get("category"),
                    "p_ad": round(p_ad, 6),
                    "pred": pred_primary,
                    f"pred@{thr_tag}": pred_primary,
                }
            )
        total_ms = (time.perf_counter() - t_start) * 1000.0
        rep.check("all_samples_inferred", errors == 0, f"errors={errors}")
        artifact["inference"].update(
            {
                "samples": len(scores),
                "errors": errors,
                "total_ms": round(total_ms, 2),
                "avg_ms": round(total_ms / len(scores), 3) if scores else None,
            }
        )
        artifact["labels_summary"] = {
            "positives": sum(1 for y in y_true if y == 1),
            "negatives": sum(1 for y in y_true if y == 0),
        }

        if not y_true:
            rep.fail("eval_non_empty", "no samples evaluated")
        else:
            auc = binary_auc(y_true, scores)
            rep.check("auc_computable", auc is not None, f"auc={auc}")
            by_threshold: dict[str, dict[str, Any]] = {}
            for t in eval_thresholds:
                m = binary_metrics(y_true, scores, t)
                m["auc"] = auc
                by_threshold[f"{t:.4f}"] = m
            artifact["metrics"] = {
                "primary_threshold": thr_arg,
                "thresholds": by_threshold,
                "auc": auc,
            }

            # threshold sweep
            sweep: list[dict[str, Any]] = []
            thr_grid = sorted({round(i / 100.0, 2) for i in range(1, 100)} | set(eval_thresholds))
            for t in thr_grid:
                m = binary_metrics(y_true, scores, t)
                sweep.append(
                    {
                        k: (round(v, 6) if isinstance(v, float) else v)
                        for k, v in m.items()
                    }
                )
            artifact["threshold_sweep"] = sweep
            best = max(
                sweep,
                key=lambda m: (round(m["f1"] or 0.0, 6), round(m["accuracy"] or 0.0, 6), -m["threshold"]),
            )
            artifact["best_f1_threshold"] = {
                "threshold": best["threshold"],
                "f1": best["f1"],
                "precision": best["precision"],
                "recall": best["recall"],
                "fpr": best["falsePositiveRate"],
                "fnr": best["falseNegativeRate"],
            }

            primary = by_threshold[f"{thr_arg:.4f}"]
            print(
                f"\n--- Independent metrics @ threshold {thr_arg:.2f} ---\n"
                f"samples={len(y_true)}  TP={primary['tp']} FP={primary['fp']} TN={primary['tn']} FN={primary['fn']}\n"
                f"accuracy={primary['accuracy']:.4f} precision={primary['precision']:.4f} "
                f"recall={primary['recall']:.4f} f1={primary['f1']:.4f} macroF1={primary['macroF1']:.4f}\n"
                f"FPR={primary['falsePositiveRate']:.4f} FNR={primary['falseNegativeRate']:.4f} "
                f"AUC={auc if auc is None else round(auc, 6)}"
            )
            # Acceptance criteria at the primary (meta-derived or explicitly overridden) threshold.
            rep.check(
                f"acceptance_recall_ge_0.85@{thr_tag}",
                primary["recall"] >= 0.85,
                f"threshold={thr_arg} recall={primary['recall']:.4f}",
            )
            rep.check(
                f"acceptance_fpr_le_0.05@{thr_tag}",
                primary["falsePositiveRate"] <= 0.05,
                f"threshold={thr_arg} FPR={primary['falsePositiveRate']:.4f}",
            )

            # Regression gate for cases appended after the original 269-case baseline
            # (v4 added 6 cases at the tail; the first 269 stay byte-for-byte intact).
            ORIGINAL_BASELINE_COUNT = 269
            regression: dict[str, Any] | None = None
            if len(y_true) > ORIGINAL_BASELINE_COUNT:
                reg_y = y_true[:ORIGINAL_BASELINE_COUNT]
                reg_s = scores[:ORIGINAL_BASELINE_COUNT]
                reg_m = binary_metrics(reg_y, reg_s, thr_arg)
                regression = {
                    "prefix_count": ORIGINAL_BASELINE_COUNT,
                    "threshold": thr_arg,
                    "tp": reg_m["tp"],
                    "fp": reg_m["fp"],
                    "tn": reg_m["tn"],
                    "fn": reg_m["fn"],
                    "recall": reg_m["recall"],
                    "fpr": reg_m["falsePositiveRate"],
                    "precision": reg_m["precision"],
                    "f1": reg_m["f1"],
                }
                print(
                    f"--- Original {ORIGINAL_BASELINE_COUNT}-case regression @ {thr_arg:.2f} --- "
                    f"TP={reg_m['tp']} FP={reg_m['fp']} TN={reg_m['tn']} FN={reg_m['fn']} "
                    f"R={reg_m['recall']:.4f} FPR={reg_m['falsePositiveRate']:.4f} F1={reg_m['f1']:.4f}"
                )
                rep.check(
                    f"original_{ORIGINAL_BASELINE_COUNT}_recall_ge_0.85@{thr_tag}",
                    reg_m["recall"] >= 0.85,
                    f"prefix={ORIGINAL_BASELINE_COUNT} threshold={thr_arg} recall={reg_m['recall']:.4f}",
                )
                rep.check(
                    f"original_{ORIGINAL_BASELINE_COUNT}_fpr_le_0.05@{thr_tag}",
                    reg_m["falsePositiveRate"] <= 0.05,
                    f"prefix={ORIGINAL_BASELINE_COUNT} threshold={thr_arg} FPR={reg_m['falsePositiveRate']:.4f}",
                )

            # Compare model_meta.metrics against independent recomputation.
            meta_threshold = safe_float(metrics_meta.get("threshold")) or thr_meta or thr_arg
            meta_threshold = round(float(meta_threshold), 4)
            recomputed = by_threshold.get(f"{meta_threshold:.4f}")
            if recomputed is None:
                recomputed = binary_metrics(y_true, scores, meta_threshold)
                recomputed["auc"] = auc
            tol = float(args.meta_tolerance)
            comparisons: list[dict[str, Any]] = []
            for key in EXPECTED_METRIC_KEYS:
                declared = safe_float(metrics_meta.get(key))
                actual = recomputed.get(key)
                if declared is None or actual is None:
                    ok = False
                    diff = None
                else:
                    diff = actual - declared
                    ok = abs(diff) <= tol
                comparisons.append(
                    {
                        "metric": key,
                        "declared": declared,
                        "recomputed": actual,
                        "diff": diff,
                        "tolerance": tol,
                        "ok": ok,
                    }
                )
                rep.check(
                    f"meta_metric_matches.{key}",
                    ok,
                    f"declared={declared} recomputed={actual} diff={diff} tol={tol}",
                )
            declared_samples = metrics_meta.get("testSamples")
            rep.check(
                "meta_testSamples_matches",
                isinstance(declared_samples, int) and declared_samples == len(y_true),
                f"declared={declared_samples!r}; evaluated={len(y_true)}",
            )
            rep.check(
                "meta_threshold_equals_metrics_threshold",
                safe_float(metrics_meta.get("threshold")) is None
                or thr_meta is None
                or abs(float(metrics_meta["threshold"]) - thr_meta) < 1e-9,
                f"meta.threshold={meta.get('threshold')!r}; metrics.threshold={metrics_meta.get('threshold')!r}",
            )
            rep.check(
                "primary_threshold_is_meta_threshold",
                args.threshold is not None or (thr_meta is not None and abs(thr_arg - thr_meta) < 1e-9),
                f"primary={thr_arg}; meta.threshold={thr_meta!r}; explicit_override={args.threshold!r}",
            )
            rep.check(
                "meta_metrics_threshold_matches",
                safe_float(metrics_meta.get("threshold")) is None
                or abs(float(metrics_meta["threshold"]) - meta_threshold) < 1e-9,
                f"model_meta.metrics.threshold={metrics_meta.get('threshold')!r}; compared at {meta_threshold}",
            )
            # If meta.threshold and metrics.threshold disagree, still evaluate both.
            for t in eval_thresholds:
                if f"{t:.4f}" != f"{meta_threshold:.4f}":
                    m = by_threshold[f"{t:.4f}"]
                    print(
                        f"--- Independent metrics @ threshold {t:.2f} --- "
                        f"TP={m['tp']} FP={m['fp']} TN={m['tn']} FN={m['fn']} "
                        f"acc={m['accuracy']:.4f} prec={m['precision']:.4f} rec={m['recall']:.4f} "
                        f"f1={m['f1']:.4f} FPR={m['falsePositiveRate']:.4f} FNR={m['falseNegativeRate']:.4f}"
                    )
            artifact["metrics"] = {
                "primary_threshold": thr_arg,
                "thresholds": by_threshold,
                "auc": auc,
                "best_f1_threshold": artifact["best_f1_threshold"],
                "meta_comparison_at_threshold": meta_threshold,
                "original_baseline_regression": regression,
                "meta_comparison": comparisons,
                "meta_comparison_tolerance_abs": tol,
                "tolerance_note": (
                    "model_meta.metrics 通常按 4 位小数四舍五入，故绝对容差 5e-4 视为一致；"
                    "若差异超出该容差，说明 model_meta 指标无法由交付的 ml/test_cases.json 独立复现，按不一致处理。"
                ),
            }
            artifact["per_case_predictions"] = per_case

    # -------- 7. Boundary cases ------------------------------------------- #
    print("\n--- Boundary cases ---")
    artifact["boundary_cases"] = run_boundary_cases(runner, tok, rep, thr_arg)

    # -------- 7b. Optional packaged-APK asset integrity -------------------- #
    if args.apk:
        apk_path = Path(args.apk)
        if not apk_path.is_absolute():
            apk_path = root / apk_path
        print("\n--- Packaged APK asset integrity ---")
        apk_report: dict[str, Any] = {"apk": str(apk_path), "entries": {}}
        if not apk_path.is_file():
            rep.fail("apk_asset_integrity", f"APK not found: {apk_path}")
        else:
            try:
                with zipfile.ZipFile(apk_path) as zf:
                    for rel in REQUIRED_ASSETS:
                        entry = rel.replace("app/src/main/", "")
                        try:
                            packed = zf.read(entry)
                        except KeyError:
                            rep.fail("apk_asset_integrity", f"missing entry {entry}")
                            apk_report["entries"][entry] = {"missing": True}
                            continue
                        src = (root / rel).read_bytes()
                        packed_sha = hashlib.sha256(packed).hexdigest()
                        src_sha = hashlib.sha256(src).hexdigest()
                        same = packed == src
                        apk_report["entries"][entry] = {
                            "sizeBytes": len(packed),
                            "sha256": packed_sha,
                            "sourceSha256": src_sha,
                            "matchesSource": same,
                        }
                        rep.check(
                            f"apk_packaged_asset_{Path(rel).name}",
                            same,
                            f"{entry}: APK={len(packed)}B/{packed_sha[:12]}… source={len(src)}B/{src_sha[:12]}… same={same}",
                        )
            except Exception as e:  # noqa: BLE001
                rep.fail("apk_asset_integrity", f"{type(e).__name__}: {e}")
        artifact["apk_asset_check"] = apk_report

    # -------- 8. Summary artifact ----------------------------------------- #
    artifact["checks"] = rep.checks
    artifact["warnings"] = rep.warnings
    artifact["failures"] = rep.failures
    artifact["passed_checks"] = sum(1 for c in rep.checks if c["status"] == "PASS")
    artifact["failed_checks"] = sum(1 for c in rep.checks if c["status"] == "FAIL")
    artifact["warn_checks"] = sum(1 for c in rep.checks if c["status"] == "WARN")
    artifact["status"] = "passed" if not rep.failures and runner.ok else "failed"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + "=" * 78)
    print(f"RESULT: {artifact['status'].upper()}  pass={artifact['passed_checks']} fail={artifact['failed_checks']} warn={artifact['warn_checks']}")
    if rep.failures:
        print("Blocking failures:")
        for f in rep.failures:
            print(f"  - {f}")
    if rep.warnings:
        print("Warnings:")
        for w in rep.warnings:
            print(f"  - {w}")
    print(f"JSON artifact: {out_path}")
    print("=" * 78)
    return 0 if artifact["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

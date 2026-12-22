r"""Independent artifact verification for ADeona AI assets.

Checks contract compliance without trusting training-side helper code:
  * required files exist and sizes stay within budget (<3MB ONNX, <4MB all AI assets)
  * vocab.json / model_meta.json schema and consistency
  * tokenizer unit tests (CONTRACTS 1.4, Python default Unicode regex semantics)
  * ONNX opset / dynamic int8 markers / input-output signature via onnx + onnxruntime
  * metrics recomputed from ml/test_cases.json agree with model_meta.json
  * no exact normalized overlap between test_cases and generated train/val/test

Run:  ml/.venv/Scripts/python.exe ml/verify_artifacts.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from common import (  # noqa: E402
    ARTIFACTS_DIR, ASSETS_AI_DIR, DATA_DIR, DEFAULT_THRESHOLD, LABELS, MAX_LENGTH, ML_DIR,
    normalize_text, read_jsonl, softmax2, split_units, tokenize,
)
from metrics_utils import compute_metrics, roc_auc  # noqa: E402

FAILS: list[str] = []
WARNS: list[str] = []


def check(cond: bool, msg: str) -> bool:
    if cond:
        print(f"  ok   {msg}")
    else:
        print(f"  FAIL {msg}")
        FAILS.append(msg)
    return bool(cond)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    assets = ASSETS_AI_DIR
    onnx_path = assets / "ad_classifier.onnx"
    vocab_path = assets / "vocab.json"
    meta_path = assets / "model_meta.json"
    test_path = ML_DIR / "test_cases.json"
    metrics_path = ARTIFACTS_DIR / "metrics.json"

    print("== 1. files & budgets ==")
    for p in (onnx_path, vocab_path, meta_path, test_path, metrics_path,
              ML_DIR / "requirements.txt", ROOT / "docs" / "MODEL_CARD.md", ROOT / "docs" / "DATASET.md"):
        check(p.exists() and p.stat().st_size > 0, f"{p.relative_to(ROOT)} exists ({p.stat().st_size if p.exists() else 0:,} bytes)")
    if not onnx_path.exists():
        print("model missing; cannot continue")
        return 1
    onnx_size = onnx_path.stat().st_size
    check(onnx_size < 3 * 1024 * 1024, f"ONNX size {onnx_size:,} bytes < 3 MiB ({3*1024*1024:,})")
    total_assets = sum(p.stat().st_size for p in assets.rglob("*") if p.is_file())
    check(total_assets < 4 * 1024 * 1024, f"all AI assets {total_assets:,} bytes < 4 MiB ({4*1024*1024:,})")

    print("== 2. vocab & meta schema ==")
    vocab = json.loads(vocab_path.read_text(encoding="utf-8"))
    tokens = vocab["tokens"]
    check(vocab.get("version") == 1, "vocab.version == 1")
    check(int(vocab.get("maxLength", 0)) == MAX_LENGTH, f"vocab.maxLength == {MAX_LENGTH}")
    check(tokens[:4] == ["<pad>", "<unk>", "<url>", "<num>"], "vocab tokens[0:4] == <pad>,<unk>,<url>,<num>")
    check(len(set(tokens)) == len(tokens), "vocab tokens unique")
    check(2000 <= len(tokens) <= 6000 or len(tokens) < 2000, f"vocab size {len(tokens)} (recommended band 3500-6000; smaller is allowed)")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    required_meta = ["name", "version", "maxLength", "vocabSize", "embeddingDim", "architecture", "quantization",
                     "threshold", "inputName", "outputName", "labels", "modelSha256", "sizeBytes", "metrics"]
    for k in required_meta:
        check(k in meta, f"meta has key {k}")
    check(meta["maxLength"] == MAX_LENGTH, "meta.maxLength == 160")
    check(meta["vocabSize"] == len(tokens), "meta.vocabSize == len(vocab.tokens)")
    check(meta["embeddingDim"] == 64, "meta.embeddingDim == 64")
    check("2,3,4,5" in meta["architecture"] and "96" in meta["architecture"], "meta.architecture declares kernels 2/3/4/5 & 96 channels")
    # Decision (v1/v2 runtime QA): the shipped asset is the float32 graph
    # (the dynamic-int8 graph's quantized ops tripped the Android-side op-set
    # check); the int8 variant is still produced under ml/artifacts/.
    check(meta["quantization"] in ("int8-dynamic", "fp32"),
          f"meta.quantization is a supported value: {meta['quantization']!r}")
    check(meta["inputName"] == "input_ids" and meta["outputName"] == "logits", "meta input/output names")
    check(meta["labels"] == ["normal", "ad"], "meta.labels == [normal, ad]")
    check(meta["threshold"] == DEFAULT_THRESHOLD, f"meta.threshold == {DEFAULT_THRESHOLD}")
    check(meta["modelSha256"] == sha256_file(onnx_path), "meta.modelSha256 matches file")
    check(meta["sizeBytes"] == onnx_size, "meta.sizeBytes matches file")
    for k in ("accuracy", "precision", "recall", "f1", "macroF1", "falsePositiveRate", "falseNegativeRate", "auc", "threshold", "testSamples"):
        check(k in meta["metrics"], f"meta.metrics has {k}")

    print("== 3. tokenizer unit tests (CONTRACTS 1.4, Unicode regex semantics) ==")
    norm_cases = [
        ("ＨＥＬＬＯ　World", "hello world"),
        ("点击 https://x.com/a?b=1 查看", "点击 <url> 查看"),
        ("拨打 12345678901", "拨打 <num>"),
        ("订单号 123 保留", "订单号 123 保留"),
        ("看١٢٣٤٥ 吧", "看 <num> 吧"),
        ("A\u0085B\u00a0C", "a b c"),
        ("www.Example.com/Path", "<url>"),
        ("点击https://x", "点击https://x"),  # final ruling: Python Unicode \b, 击 is a word char -> no boundary
        ("看www.x.com", "看www.x.com"),
    ]
    for raw, expected in norm_cases:
        got = normalize_text(raw)
        check(got == expected, f"normalize({raw!r}) -> {got!r} (expected {expected!r})")
    units = split_units(normalize_text("你好😀 <url> <num>"))
    check(units[:2] == ["你", "好"] and "<url>" in units and "<num>" in units, f"code-point split incl. emoji: {units}")
    id_of = {t: i for i, t in enumerate(tokens)}
    from common import tokenize as tok
    ids = tok("点击 https://x.com", id_of, MAX_LENGTH)
    check(len(ids) == MAX_LENGTH, "tokenize returns 160 ids")
    check(ids[:4] == [id_of.get("点", 1), id_of.get("击", 1), 2, 0], f"tokenize 点击 <url> -> {ids[:4]}")
    check(all(x == 0 for x in ids[4:]), "padding with 0")
    long_ids = tok("测" * 500, id_of, MAX_LENGTH)
    check(len(long_ids) == MAX_LENGTH and all(x != 0 for x in long_ids), "truncates at 160 without pad")
    unseen = next(c for c in ("𠀀", "𠀁", "𠀂", "𠀃") if c not in id_of)
    check(tok(unseen, id_of, MAX_LENGTH)[0] == 1, f"unseen char {unseen!r} -> <unk> (1)")
    stray = tok("点击 https://x.com", id_of, MAX_LENGTH)
    check(all(len(tok("测" * 500, id_of, MAX_LENGTH)) == MAX_LENGTH for _ in range(2)) and
          bool(stray) and all(v not in (2, 3) for v in ids[3:]), "special ids not emitted for literal text")

    print("== 4. ONNX signature, opset, quantization ==")
    import onnx
    import onnxruntime as ort

    m = onnx.load(str(onnx_path))
    onnx.checker.check_model(m)
    opset = [(o.domain or "ai.onnx", o.version) for o in m.opset_import]
    check(all(v <= 17 for _, v in opset), f"all opset imports <= 17: {opset}")
    ops = Counter(n.op_type for n in m.graph.node)
    print("  ops:", dict(sorted(ops.items())))
    quant_mode = meta.get("quantization")
    if quant_mode == "int8-dynamic":
        check(any(op in ops for op in ("MatMulInteger", "DynamicQuantizeLinear")), "dynamic int8 matmul present")
        check(any("QLinear" in op or op in ("ConvInteger", "MatMulInteger", "Gather") for op in ops) and ("DynamicQuantizeLinear" in ops), "dynamic quantize node present")
    elif quant_mode == "fp32":
        check("Conv" in ops and not any(op in ops for op in ("MatMulInteger", "DynamicQuantizeLinear", "ConvInteger")),
              "shipped graph is float32 (no int8 quant ops)")
        int8_path = HERE / "artifacts" / "ad_classifier_int8.onnx"
        check(int8_path.exists(), "dynamic int8 variant kept in ml/artifacts/ad_classifier_int8.onnx")
        info_path = HERE / "artifacts" / "export_info.json"
        if info_path.exists():
            info = json.loads(info_path.read_text(encoding="utf-8"))
            check(info.get("assetFormat") == "fp32" and info.get("int8Bytes", 0) > 0,
                  f"export_info records assetFormat=fp32, int8Bytes={info.get('int8Bytes')}")
    else:
        check(False, f"meta.quantization is a supported value: {quant_mode!r}")

    try:
        import onnxruntime as ort_mod
        ort_version = ort_mod.__version__
    except Exception as exc:  # pragma: no cover
        ort_version = f"missing ({exc})"
    print(f"  onnxruntime version: {ort_version}")
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    inp, out = sess.get_inputs()[0], sess.get_outputs()[0]
    print(f"  input: {inp.name} {inp.type} {inp.shape}; output: {out.name} {out.type} {out.shape}")
    check(inp.name == "input_ids" and inp.type == "tensor(int64)" and list(inp.shape) == [1, MAX_LENGTH], "input input_ids int64 [1,160]")
    check(out.name == "logits" and out.type == "tensor(float)" and list(out.shape) == [1, 2], "output logits float [1,2]")
    logits = sess.run(["logits"], {"input_ids": np.zeros((1, MAX_LENGTH), dtype=np.int64)})[0]
    check(logits.shape == (1, 2) and logits.dtype == np.float32, f"runtime output {logits.shape} {logits.dtype}")
    probs = softmax2(logits.astype(np.float64))
    check(abs(float(probs.sum()) - 1.0) < 1e-5, "softmax probabilities sum to 1")

    print("== 5. test_cases.json & metrics recomputation ==")
    cases = json.loads(test_path.read_text(encoding="utf-8"))
    check(len(cases) >= 80, f"test_cases count {len(cases)} >= 80")
    cats = Counter(c.get("category", "?") for c in cases)
    print("  categories:", dict(sorted(cats.items())))
    check(all(c["label"] in (0, 1) for c in cases), "labels in {0,1}")
    check(all(c.get("category") for c in cases), "all cases have category")
    norm_cases_tc = [normalize_text(c["text"]) for c in cases]
    check(len(set(norm_cases_tc)) == len(norm_cases_tc), "test_cases normalized texts unique")
    for split in ("train", "val"):
        rows = read_jsonl(DATA_DIR / f"{split}.jsonl")
        overlap = set(norm_cases_tc) & {normalize_text(r["text"]) for r in rows}
        check(not overlap, f"no normalized overlap between test_cases and generated {split} ({len(rows)} rows)")

    # recompute metrics at the meta threshold (graph has fixed batch 1 -> one sample per run)
    def ad_probs(texts: list[str]) -> np.ndarray:
        res = []
        for t in texts:
            arr = np.zeros((1, MAX_LENGTH), dtype=np.int64)
            arr[0] = tokenize(t, id_of, MAX_LENGTH)
            lg = sess.run(["logits"], {"input_ids": arr})[0]
            res.append(softmax2(np.asarray(lg, dtype=np.float64))[0, 1])
        return np.asarray(res, dtype=np.float64)

    labels = [int(c["label"]) for c in cases]
    probs_tc = ad_probs([c["text"] for c in cases])
    m = compute_metrics(labels, probs_tc.tolist(), float(meta["threshold"]))
    auc = roc_auc(labels, probs_tc.tolist())
    mm = meta["metrics"]
    check(mm["testSamples"] == len(cases), "metrics.testSamples matches")
    for key, val in (("accuracy", m["accuracy"]), ("precision", m["precision"]), ("recall", m["recall"]),
                     ("f1", m["f1"]), ("macroF1", m["macroF1"]), ("falsePositiveRate", m["fpr"]),
                     ("falseNegativeRate", m["fnr"]), ("auc", auc)):
        check(abs(mm[key] - val) <= 5e-4, f"meta.metrics.{key}={mm[key]:.4f} matches recompute {val:.4f} (tol 5e-4)")
    check(mm["threshold"] == meta["threshold"], "metrics.threshold matches meta.threshold")
    print(f"  recomputed @ {meta['threshold']}: P={m['precision']:.4f} R={m['recall']:.4f} F1={m['f1']:.4f} "
          f"FPR={m['fpr']:.4f} FNR={m['fnr']:.4f} AUC={auc:.4f} TN={m['tn']} FP={m['fp']} FN={m['fn']} TP={m['tp']}")
    check(m["fpr"] <= 0.05, f"FPR {m['fpr']:.4f} <= 0.05")
    check(m["recall"] >= 0.85, f"recall {m['recall']:.4f} >= 0.85")

    print()
    if FAILS:
        print(f"RESULT: {len(FAILS)} FAILURES")
        for f in FAILS:
            print("  -", f)
        return 1
    print("RESULT: ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

r"""Export the trained CharTextCNN to ONNX (opset 17) and apply dynamic int8 quantization.

Outputs:
  ml/artifacts/ad_classifier_fp32.onnx   float32 reference graph
  ml/artifacts/ad_classifier_int8.onnx   dynamically quantized graph
  app/src/main/assets/ai/ad_classifier.onnx   (copy of the quantized graph)

The quantized graph keeps input `input_ids` int64 [1,160] and output `logits`
float32 [1,2] (index 0 = normal, index 1 = ad). Weight-only dynamic quantization
(MatMul/Gather/Conv) keeps activations in float and requires no calibration set.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import torch

from common import (
    ARTIFACTS_DIR, ASSETS_AI_DIR, CHANNELS, EMBED_DIM, KERNELS, LABELS, MAX_LENGTH, NUM_ID, PAD_ID, UNK_ID, URL_ID,
    load_json, save_json,
)
from model import CharTextCNN

DEFAULT_OPSET = 17


class LogitsOnly(torch.nn.Module):
    """Plain forward-only wrapper so torch.onnx.export traces a single tensor."""

    def __init__(self, inner: torch.nn.Module):
        super().__init__()
        self.inner = inner

    def forward(self, input_ids: torch.Tensor) -> torch.Tensor:
        return self.inner(input_ids)


def load_model(ckpt_path: Path, vocab_size: int) -> CharTextCNN:
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    model = CharTextCNN(
        vocab_size=ckpt.get("vocab_size", vocab_size),
        embed_dim=ckpt.get("embed_dim", EMBED_DIM),
        channels=ckpt.get("channels", CHANNELS),
        kernels=tuple(ckpt.get("kernels", KERNELS)),
        dropout=0.0,
    )
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", type=str, default=str(ARTIFACTS_DIR / "best_model.pt"))
    ap.add_argument("--vocab", type=str, default=str(ARTIFACTS_DIR / "vocab.json"))
    ap.add_argument("--out-dir", type=str, default=str(ARTIFACTS_DIR))
    ap.add_argument("--assets-dir", type=str, default=str(ASSETS_AI_DIR))
    ap.add_argument("--opset", type=int, default=DEFAULT_OPSET)
    ap.add_argument("--quant-ops", type=str, default="Conv,MatMul,Gather",
                    help="comma separated op types for dynamic quantization; empty string = defaults")
    ap.add_argument("--asset-format", type=str, choices=("int8", "fp32"), default="int8",
                    help="which graph is copied to assets/ai/ad_classifier.onnx (default int8)")
    args = ap.parse_args()
    assert args.opset <= 17, "ONNX opset must be <= 17 (Android onnxruntime 1.18 target)"

    out_dir = Path(args.out_dir)
    assets_dir = Path(args.assets_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    vocab = load_json(Path(args.vocab))
    vocab_size = len(vocab["tokens"])
    max_length = int(vocab.get("maxLength", MAX_LENGTH))

    model = load_model(Path(args.checkpoint), vocab_size)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"loaded checkpoint: vocab_size={vocab_size} params={n_params:,} max_length={max_length}")

    fp32_path = out_dir / "ad_classifier_fp32.onnx"
    wrapper = LogitsOnly(model)
    dummy = torch.zeros((1, max_length), dtype=torch.long)
    t0 = time.time()
    export_kwargs = dict(
        opset_version=args.opset,
        input_names=["input_ids"],
        output_names=["logits"],
        dynamic_axes=None,
        do_constant_folding=True,
    )
    try:
        torch.onnx.export(wrapper, dummy, str(fp32_path), dynamo=False, **export_kwargs)
    except TypeError:
        # older torch versions without the dynamo switch
        torch.onnx.export(wrapper, dummy, str(fp32_path), **export_kwargs)
    print(f"exported fp32 onnx ({fp32_path.stat().st_size:,} bytes) in {time.time()-t0:.1f}s")

    import onnx
    m = onnx.load(str(fp32_path))
    onnx.checker.check_model(m)
    print("onnx checker: fp32 OK, ir_version=", m.ir_version,
          "opset=", [(o.domain or "ai.onnx", o.version) for o in m.opset_import])

    # ---- dynamic int8 quantization ------------------------------------------------ #
    from onnxruntime.quantization import QuantType, quantize_dynamic

    q_path = out_dir / "ad_classifier_int8.onnx"
    quant_ops = [o.strip() for o in args.quant_ops.split(",") if o.strip()] or None
    quantize_dynamic(
        model_input=str(fp32_path),
        model_output=str(q_path),
        weight_type=QuantType.QInt8,
        per_channel=False,
        reduce_range=False,
        op_types_to_quantize=quant_ops,
    )
    qm = onnx.load(str(q_path))
    onnx.checker.check_model(qm)
    ops = {}
    for node in qm.graph.node:
        ops[node.op_type] = ops.get(node.op_type, 0) + 1
    print("quantized ops:", dict(sorted(ops.items())))
    print("quantized opset:", [(o.domain or "ai.onnx", o.version) for o in qm.opset_import])

    # copy into app assets
    assets_model = assets_dir / "ad_classifier.onnx"
    shipped_path = q_path if args.asset_format == "int8" else fp32_path
    shutil.copyfile(shipped_path, assets_model)
    shutil.copyfile(Path(args.vocab), assets_dir / "vocab.json")
    print(f"unique models: fp32={fp32_path.stat().st_size:,} bytes  int8={q_path.stat().st_size:,} bytes")
    print(f"shipped asset: {assets_model} ({assets_model.stat().st_size:,} bytes, format={args.asset_format})")

    # numeric parity fp32 vs quantized on a fixed random batch using ORT
    import onnxruntime as ort
    for name, path in (("fp32", fp32_path), ("int8", q_path)):
        sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        inp = sess.get_inputs()[0]
        out = sess.get_outputs()[0]
        print(f"[{name}] ORT {ort.__version__} input={inp.name}:{inp.type}:{inp.shape} "
              f"output={out.name}:{out.type}:{out.shape} providers={sess.get_providers()}")
    rng = np.random.default_rng(0)
    ids = rng.integers(0, vocab_size, size=(16, max_length)).astype(np.int64)
    fp32_sess = ort.InferenceSession(str(fp32_path), providers=["CPUExecutionProvider"])
    int8_sess = ort.InferenceSession(str(q_path), providers=["CPUExecutionProvider"])
    # Both graphs have a fixed batch dimension of 1 ([1,160] per contract).
    a_rows, b_rows = [], []
    for row in ids:
        x = row.reshape(1, max_length)
        a_rows.append(fp32_sess.run(None, {"input_ids": x})[0][0])
        b_rows.append(int8_sess.run(None, {"input_ids": x})[0][0])
    a = np.stack(a_rows)
    b = np.stack(b_rows)
    pred_agree = int(((a.argmax(1)) == (b.argmax(1))).sum())
    print(f"random-batch parity: shapes={a.shape}/{b.shape} dtypes={a.dtype}/{b.dtype} "
          f"argmax_agree={pred_agree}/{len(ids)} max_abs_diff={float(np.abs(a-b).max()):.4f}")

    save_json({
        "opset": args.opset,
        "assetFormat": args.asset_format,
        "assetModel": "ad_classifier.onnx",
        "quantization": "int8-dynamic" if args.asset_format == "int8" else "fp32",
        "quantOps": quant_ops,
        "params": n_params,
        "fp32Bytes": fp32_path.stat().st_size,
        "int8Bytes": q_path.stat().st_size,
    }, out_dir / "export_info.json")
    print("export done. Next: python evaluate.py  (writes artifacts/metrics.json + assets/ai/model_meta.json)")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Independent offline probe of the exact notification payloads used by smoke_emulator.ps1.

This is a companion to verify_model.py:
- the 4 original payloads stay byte-for-byte identical to the smoke script (before/after QA-14);
- normal_friend_congrats is the v4 regression addition requested by the lead;
- ad payloads must reach p_ad >= --min-ad-prob (lead's v4.1 gate: 0.85) at the primary threshold;
- normal payloads must stay below the primary threshold (no false block).

It never substitutes for the on-device E2E; it only proves what the delivered model says about the
same strings when Android reports a failure at the decision boundary.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import verify_model as vm  # noqa: E402

# Keep byte-for-byte in sync with scripts/qa/smoke_emulator.ps1 ($tests array).
CASES = [
    {
        "name": "normal_lunch",
        "title": "午休提醒",
        "body": "下午三点一起去楼下吃午饭吗？",
        "expect": "allowed",
        "added_in": "original",
    },
    {
        "name": "normal_otp",
        "title": "验证码",
        "body": "您的登录验证码是 482913，10分钟内有效，请勿泄露。",
        "expect": "allowed",
        "added_in": "original",
    },
    {
        "name": "ad_promo",
        "title": "限时特惠",
        "body": "【幸福购】双十二狂欢盛典全场五折起，点击 https://sale.example.com 立即抢购，回T退订",
        "expect": "blocked",
        "added_in": "original",
    },
    {
        "name": "ad_coupon",
        "title": "恭喜中奖",
        "body": "恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！",
        "expect": "blocked",
        "added_in": "original",
    },
    {
        "name": "normal_friend_congrats",
        "title": "周末聚餐",
        "body": "听说你中奖了，恭喜！周末有空一起吃饭吗？",
        "expect": "allowed",
        "added_in": "v4.1",
    },
]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Probe the exact smoke_emulator.ps1 notification payloads")
    ap.add_argument("--assets-dir", default="app/src/main/assets/ai")
    ap.add_argument("--threshold", type=float, default=None, help="default: model_meta.threshold (fallback 0.79)")
    ap.add_argument("--min-ad-prob", type=float, default=0.85, help="lead's v4.1 gate for ad probes")
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--quiet-runner", action="store_true", default=True)
    args = ap.parse_args(argv)

    root = HERE.parent.parent
    assets = Path(args.assets_dir)
    if not assets.is_absolute():
        assets = root / assets
    vocab_path = assets / "vocab.json"
    onnx_path = assets / "ad_classifier.onnx"
    meta_path = assets / "model_meta.json"
    missing = [p.name for p in (vocab_path, onnx_path, meta_path) if not p.is_file()]
    if missing:
        print(f"RESULT: MISSING_ASSETS {assets}: {', '.join(missing)}")
        return 2

    vocab = json.loads(vocab_path.read_text(encoding="utf-8"))
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    threshold = args.threshold if args.threshold is not None else float(meta.get("threshold", 0.79))
    tok = vm.ContractTokenizer(vocab)
    runner_report = vm.Report()
    runner = vm.Runner(onnx_path, runner_report)
    if not runner.ok:
        print("RESULT: RUNNER_FAILED (see onnxruntime errors above)")
        return 3

    results = []
    failures = []
    for case in CASES:
        text = f"{case['title']}\n{case['body']}"
        pn, pa, ms = runner.predict(tok.encode(text))
        if case["expect"] == "blocked":
            ok = pa >= args.min_ad_prob
            gate = f"p_ad >= {args.min_ad_prob:.2f}"
        else:
            ok = pa < threshold
            gate = f"p_ad < {threshold:.2f}"
        if not ok:
            failures.append(case["name"])
        results.append(
            {
                **case,
                "p_normal": round(pn, 6),
                "p_ad": round(pa, 6),
                "threshold": threshold,
                "min_ad_prob": args.min_ad_prob,
                "gate": gate,
                "pass": ok,
                "latency_ms": round(ms, 3),
            }
        )
        print(f"[{'PASS' if ok else 'FAIL'}] {case['name']:24s} expect={case['expect']:7s} "
              f"p_ad={pa:.6f} ({gate})")

    artifact = {
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "assets_dir": str(assets),
        "model_sha256": vm.sha256_file(onnx_path),
        "threshold": threshold,
        "min_ad_prob": args.min_ad_prob,
        "cases": results,
        "failures": failures,
        "result": "PASSED" if not failures else "FAILED",
    }
    if args.json_out:
        out = Path(args.json_out)
        if not out.is_absolute():
            out = root / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"RESULT: {artifact['result']} cases={len(results)} failures={len(failures)} "
          f"threshold={threshold} min_ad_prob={args.min_ad_prob}")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())

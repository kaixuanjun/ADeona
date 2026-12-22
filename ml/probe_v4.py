r"""Offline probe for the v4 prize/coupon generalization (QA-14).

Reads the *shipped* ONNX asset + vocab + model_meta, then reports:
  * metrics on the first 269 curated cases (v3.1 set, unchanged) vs the 6 new cases
  * p(ad) for the QA-14 E2E sentence (title+body / body only / branded variants) —
    these probe texts are intentionally NOT part of curated/test_cases.json or train
  * p(ad) for friend-congratulation probes (should stay < 0.3)
  * p(ad) for QA's extra normal/ad probes

Usage:  python probe_v4.py
Writes: ml/artifacts/probe_v4.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort

from common import ARTIFACTS_DIR, ASSETS_AI_DIR, DEFAULT_THRESHOLD, MAX_LENGTH, ML_DIR, load_json, save_json, softmax2, tokenize

AD_PROBES = [
    ("e2e_title_body", "恭喜中奖 恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！"),
    ("e2e_body_only", "恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！"),
    ("e2e_brand_title_body", "【幸福购】恭喜中奖 恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！"),
    ("e2e_brand_body", "【幸福购】恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！"),
    ("e2e_body_footer", "恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！回T退订"),
    ("e2e_body_url", "恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！ https://sale.example.com"),
    ("qa_old_customer", "老客户回馈活动开始啦，全场商品低至三折，回复1参与。"),
    ("qa_new_user_coupon", "新用户专享 50 元无门槛优惠券，今天下单立减，回复1领取。"),
]
NORMAL_PROBES = [
    ("friend_congrats_short", "恭喜恭喜！你中大奖啦，改天请客！"),
    ("friend_congrats_weekend", "周末聚餐 | 听说你中奖了，恭喜！周末有空一起吃饭吗？"),
    ("courier_pickup_code", "您的快递已到菜鸟驿站，请凭取件码 8821 及时领取。"),
    ("points_posted", "您的会员积分已到账，点击查看详情。"),
]


def main() -> None:
    model_path = ASSETS_AI_DIR / "ad_classifier.onnx"
    vocab = load_json(ASSETS_AI_DIR / "vocab.json")
    meta = load_json(ASSETS_AI_DIR / "model_meta.json")
    id_of = {tok: i for i, tok in enumerate(vocab["tokens"])}
    session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    threshold = float(meta.get("threshold", DEFAULT_THRESHOLD))

    def prob(text: str) -> float:
        ids = np.zeros((1, MAX_LENGTH), dtype=np.int64)
        ids[0] = tokenize(text, id_of, MAX_LENGTH)
        logits = session.run([session.get_outputs()[0].name], {session.get_inputs()[0].name: ids})[0]
        return float(softmax2(np.asarray(logits, dtype=np.float64))[0, 1])

    cases = load_json(ML_DIR / "test_cases.json")
    probs = [prob(c["text"]) for c in cases]

    def subset(rows, ps):
        tp = sum(1 for r, p in zip(rows, ps) if r["label"] == 1 and p >= threshold)
        fp = sum(1 for r, p in zip(rows, ps) if r["label"] == 0 and p >= threshold)
        tn = sum(1 for r, p in zip(rows, ps) if r["label"] == 0 and p < threshold)
        fn = sum(1 for r, p in zip(rows, ps) if r["label"] == 1 and p < threshold)
        return {
            "n": len(rows), "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "recall": round(tp / max(1, tp + fn), 6), "fpr": round(fp / max(1, fp + tn), 6),
        }

    ad_probe_rows = [{"name": n, "text": t, "probAd": round(prob(t), 6), "pred": int(prob(t) >= threshold)} for n, t in AD_PROBES]
    normal_probe_rows = [{"name": n, "text": t, "probAd": round(prob(t), 6), "pred": int(prob(t) >= threshold)} for n, t in NORMAL_PROBES]
    new_cases = [{"text": c["text"], "label": c["label"], "category": c["category"], "probAd": round(p, 6), "pred": int(p >= threshold)}
                 for c, p in zip(cases[269:], probs[269:])]

    out = {
        "model": {"path": str(model_path), "threshold": threshold, "sizeBytes": model_path.stat().st_size,
                  "modelSha256": meta.get("modelSha256")},
        "all": subset(cases, probs),
        "old269": subset(cases[:269], probs[:269]),
        "new6": subset(cases[269:], probs[269:]),
        "new6Rows": new_cases,
        "adProbes": ad_probe_rows,
        "normalProbes": normal_probe_rows,
    }
    save_json(out, ARTIFACTS_DIR / "probe_v4.json")

    print(json.dumps({k: out[k] for k in ("model", "all", "old269", "new6")}, ensure_ascii=False, indent=2))
    print("--- ad probes (expect p_ad >= 0.85 for the E2E sentence) ---")
    for r in ad_probe_rows:
        print(f"  {r['name']:24s} p_ad={r['probAd']:.4f} pred={r['pred']}")
    print("--- normal probes (expect p_ad < 0.3 for friend congratulations) ---")
    for r in normal_probe_rows:
        print(f"  {r['name']:24s} p_ad={r['probAd']:.4f} pred={r['pred']}")
    print("--- new curated 6 ---")
    for r in new_cases:
        print(f"  label={r['label']} p_ad={r['probAd']:.4f} pred={r['pred']} :: {r['text'][:60]}")


if __name__ == "__main__":
    main()

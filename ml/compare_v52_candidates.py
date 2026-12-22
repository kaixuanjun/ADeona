#!/usr/bin/env python3
"""Compare v5.2 retrain candidates side by side (read-only over candidate dirs).

Reads each candidate dir's metrics.json / gate_report.json / reported_fp_report.json
and writes ml/artifacts/v5.2_comparison.{json,md}.
Usage: python compare_v52_candidates.py [candidate_dir ...]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = ML_DIR / "artifacts"
DATASETS = ["curated275", "old269", "locked600", "publicHoldoutEnglish", "generatedTest", "val"]
SHORT = {"curated275": "curated275", "old269": "old269", "locked600": "locked600",
         "publicHoldoutEnglish": "publicEn", "generatedTest": "generated4000", "val": "val"}


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    dirs = [Path(a) for a in sys.argv[1:]]
    if not dirs:
        dirs = sorted([d for d in ARTIFACTS_DIR.glob("v5.2_candidate*") if (d / "metrics.json").exists()])
    cands = []
    for d in dirs:
        m = load(d / "metrics.json")
        g = load(d / "gate_report.json") if (d / "gate_report.json").exists() else {}
        rf = load(d / "reported_fp_report.json") if (d / "reported_fp_report.json").exists() else {}
        cands.append({"dir": str(d), "name": d.name, "metrics": m, "gate": g, "reported": rf})
    if not cands:
        print("no candidates found", file=sys.stderr)
        return 1
    baseline = cands[0]["metrics"]["baseline"]["datasets"]

    def row(ds: dict) -> dict:
        return {k: ds[k] for k in ("samples", "accuracy", "precision", "recall", "f1",
                                   "falsePositiveRate", "falseNegativeRate", "auc", "tp", "fp", "tn", "fn")}

    def grp_summary(per_row: list[dict], pred) -> dict:
        items = [x for x in per_row if pred(x)]
        n = len(items)
        b0 = sum(1 for x in items if x["baselineBlocked"])
        b1 = sum(1 for x in items if x["candidateBlocked"])
        return {"samples": n, "baselineBlocked": b0, "candidateBlocked": b1,
                "fixed": sum(1 for x in items if x["fixed"]), "regressed": sum(1 for x in items if x["regressed"])}

    out = {"baselineVersion": cands[0]["metrics"]["baseline"].get("version"),
           "threshold": cands[0]["metrics"]["threshold"], "candidates": []}
    for c in cands:
        m = c["metrics"]
        per_row = (c["reported"] or {}).get("perRow", [])
        entry = {
            "name": c["name"], "dir": c["dir"], "version": m.get("version"),
            "onnxSha256": m["assets"]["onnx"]["sha256"],
            "onnxSizeBytes": m["assets"]["onnx"]["sizeBytes"],
            "totalAssetBytes": m["assets"]["totalBytes"],
            "training": {k: m["training"].get(k) for k in ("epochs", "lr", "bestEpoch", "epochsTrained",
                                                          "totalSeconds", "params")},
            "extraTrain": {k: (m["training"].get("extraTrain") or {}).get(k) for k in
                           ("added", "repeat", "repeatPos", "repeatNeg", "droppedGuardExact",
                            "droppedGuardSimilar", "droppedTrainDuplicate", "droppedTrainLabelConflict")},
            "feedback": {k: m["feedback"].get(k) for k in ("usableRows", "usableLabel1Rows", "usableLabel0Rows",
                                                          "byClass", "extraTrainRepeat", "extraTrainRepeatPos",
                                                          "extraTrainRepeatNeg")},
            "datasets": {name: row(m["datasets"][name]["metrics"]) for name in DATASETS},
            "gates": {g: {"pass": v.get("pass")} for g, v in m.get("gates", {}).items()},
            "allGatesPass": m.get("allGatesPass"),
            "failedGates": m.get("failedGates"),
            "val": row(m["datasets"]["val"]["metrics"]),
            "reportedAll": grp_summary(per_row, lambda x: True),
            "reportedNew": grp_summary(per_row, lambda x: str(x.get("id", "")).startswith("FP2-")),
            "reportedOld": grp_summary(per_row, lambda x: str(x.get("id", "")).startswith("FP-")),
            "reportedPerRow": per_row,
        }
        out["candidates"].append(entry)
    (ARTIFACTS_DIR / "v5.2_comparison.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# v5.2 候选对照（阈值 %.2f，batch=1）" % out["threshold"], ""]
    lines += ["| 数据集 | 基线 %s | " % out["baselineVersion"] + " | ".join(c["name"] for c in cands) + " |",
              "|---|" + "---|" * (1 + len(cands))]

    def fmt(d):
        return "R %.4f / FPR %.4f / AUC %.4f" % (d["recall"], d["falsePositiveRate"], d["auc"])

    for name in DATASETS:
        lines.append("| %s | %s |" % (SHORT[name], " | ".join([fmt(baseline[name])] + [fmt(c["datasets"][name]) for c in out["candidates"]])))
    if any(c["metrics"].get("reportedFp") for c in cands):
        cands_out = out["candidates"]
        first = cands_out[0]
        base_blocked = sum(1 for x in first["reportedPerRow"] if x.get("baselineBlocked"))
        base_n = len(first["reportedPerRow"])
        cells = ["%d/%d 拦" % (base_blocked, base_n)]
        for c in cands_out:
            ro = c["reportedAll"]
            cells.append("%d/%d 拦 (fix %d reg %d)" % (ro["candidateBlocked"], ro["samples"], ro["fixed"], ro["regressed"]))
        lines.append("| reportedFp(合并) | %s |" % " | ".join(cells))
    lines.append("")
    lines += ["| 候选 | 版本 | ONNX SHA256 | 大小 | 训练耗时(s) | bestEpoch/epochs | 严格门禁 | 失败门禁 |",
              "|---|---|---|---|---|---|---|---|"]
    for c in out["candidates"]:
        lines.append("| %s | %s | `%s` | %d | %s | %s/%s | %s | %s |" % (
            c["name"], c["version"], c["onnxSha256"], c["onnxSizeBytes"], c["training"]["totalSeconds"],
            c["training"]["bestEpoch"], c["training"]["epochsTrained"],
            "PASS" if c["allGatesPass"] else "FAIL", ",".join(c["failedGates"] or [])))
    lines.append("")
    lines += ["| 候选 | lr | epochs(best/used) | extra added | repeat(pos/neg) | 训练耗时(s) |",
              "|---|---|---|---|---|---|"]
    for c in out["candidates"]:
        ex = c["extraTrain"]; tr = c["training"]
        rp = ex.get("repeatPos") or ex.get("repeat"); rn = ex.get("repeatNeg") or ex.get("repeat")
        lines.append("| %s | %s | %s/%s | %s | %s/%s | %s |" % (c["name"], tr["lr"], tr["bestEpoch"],
                     tr["epochsTrained"], ex.get("added"), rp, rn, tr["totalSeconds"]))
    lines.append("")
    lines += ["| 候选 | reportedFP 新集(基线→候选拦) | fixed/regressed | 旧集(基线→候选拦) | fixed/regressed |",
              "|---|---|---|---|---|"]
    for c in out["candidates"]:
        rn, ro = c["reportedNew"], c["reportedOld"]
        lines.append("| %s | %s→%s | %s/%s | %s→%s | %s/%s |" % (
            c["name"], rn["baselineBlocked"], rn["candidateBlocked"], rn["fixed"], rn["regressed"],
            ro["baselineBlocked"], ro["candidateBlocked"], ro["fixed"], ro["regressed"]))
    lines.append("")
    # key reported rows (new originals + target variants)
    keys = ["刘金宗—九想：卧槽牛逼", "刘金宗—九想 是你独立使用dpsk制作的吗", "刘金宗—九想 我靠牛逼",
            "刘金宗—九想 [2条]刘金宗—九想: 小巧思", "天气晚报 · 海港区 晚上好，今天夜间晴☀，低温-10℃；明天白天晴☀，高温4℃，东北风2级，明天空气较差，户外应少去，待空气好转再撒欢！点击查看更多>>"]
    lines += ["| 文本 | 基线概率 | " + " | ".join(c["name"] for c in out["candidates"]) + " |", "|---|" + "---|" * (1 + len(out["candidates"]))]
    per_first = out["candidates"][0]["reportedPerRow"]
    for x in per_first:
        if x.get("text") in keys and (x.get("inTrain") is True or str(x.get("id", "")).startswith("FP2-")):
            cells = []
            for c in out["candidates"]:
                match = [y for y in c["reportedPerRow"] if y.get("id") == x.get("id")]
                cells.append("%.4f%s" % (match[0]["candidateProb"], " (拦)" if match[0]["candidateBlocked"] else "") if match else "?")
            lines.append("| %s | %.4f | %s |" % (x["text"], x["baselineProb"], " | ".join(cells)))
    md = "\n".join(lines) + "\n"
    (ARTIFACTS_DIR / "v5.2_comparison.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())

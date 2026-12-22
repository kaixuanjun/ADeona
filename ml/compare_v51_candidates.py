#!/usr/bin/env python3
"""Compare v5.1 retrain candidates (v5.0.0 baseline + candidates) side by side.

Reads each candidate dir's metrics.json / gate_report.json / reported_fp_report.json.
Never writes into the candidates; writes ml/artifacts/v5.1_comparison.{json,md}.
Usage: python compare_v51_candidates.py [candidate_dir ...]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = ML_DIR / "artifacts"
DATASETS = ["curated275", "old269", "locked600", "publicHoldoutEnglish", "generatedTest"]
SHORT = {"curated275": "curated275", "old269": "old269", "locked600": "locked600",
         "publicHoldoutEnglish": "publicEn", "generatedTest": "generated4000"}


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    dirs = [Path(a) for a in sys.argv[1:]]
    if not dirs:
        dirs = sorted([d for d in ARTIFACTS_DIR.glob("v5.1_candidate*") if (d / "metrics.json").exists()])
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

    def row(name: str, ds: dict) -> dict:
        return {k: ds[k] for k in ("samples", "accuracy", "precision", "recall", "f1",
                                   "falsePositiveRate", "falseNegativeRate", "auc", "tp", "fp", "tn", "fn")}

    out = {"baselineVersion": cands[0]["metrics"]["baseline"].get("version"),
           "threshold": cands[0]["metrics"]["threshold"],
           "candidates": []}
    for c in cands:
        m = c["metrics"]
        entry = {
            "name": c["name"], "dir": c["dir"],
            "version": m.get("version"),
            "onnxSha256": m["assets"]["onnx"]["sha256"],
            "onnxSizeBytes": m["assets"]["onnx"]["sizeBytes"],
            "totalAssetBytes": m["assets"]["totalBytes"],
            "training": {k: m["training"].get(k) for k in ("epochs", "lr", "bestEpoch", "epochsTrained",
                                                          "totalSeconds", "params")},
            "extraTrain": {k: (m["training"].get("extraTrain") or {}).get(k) for k in
                           ("added", "repeat", "repeatPos", "repeatNeg")},
            "feedback": {k: m["feedback"].get(k) for k in ("usableRows", "usableLabel1Rows", "usableLabel0Rows",
                                                          "byClass", "extraTrainRepeat", "extraTrainRepeatPos",
                                                          "extraTrainRepeatNeg")},
            "datasets": {name: row(name, m["datasets"][name]["metrics"]) for name in DATASETS},
            "val": row("val", m["datasets"]["val"]["metrics"]),
            "gates": {g: {"pass": v.get("pass"), "datasets": {ds: {"recall": vv["recall"], "fpr": vv["fpr"],
                                                                   "auc": vv["auc"], "pass": vv["pass"]}
                                                              for ds, vv in v["datasets"].items()}}
                      for g, v in m.get("gates", {}).items()},
            "allGatesPass": m.get("allGatesPass"),
            "failedGates": m.get("failedGates"),
            "reportedFp": (m.get("reportedFp", {}).get("overall") if m.get("reportedFp") else None),
            "reportedFpOriginals": [(x.get("text"), x.get("baselineProb"), x.get("candidateProb"))
                                    for x in (m.get("reportedFp", {}).get("originals") or [])],
            "reportedFpVariants": (m.get("reportedFp", {}).get("variants") if m.get("reportedFp") else None),
            "reportedFpByGroup": (m.get("reportedFp", {}).get("byGroup") if m.get("reportedFp") else None),
        }
        out["candidates"].append(entry)
    (ARTIFACTS_DIR / "v5.1_comparison.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# v5.1 候选对照（阈值 %.2f，batch=1）" % out["threshold"], ""]
    hdr = "| 数据集 | 基线 %s | " % out["baselineVersion"] + " | ".join(c["name"] for c in cands) + " |"
    lines += [hdr, "|---|" + "---|" * (1 + len(cands))]

    def fmt(d):
        return "R %.4f / FPR %.4f / AUC %.4f" % (d["recall"], d["falsePositiveRate"], d["auc"])

    for name in DATASETS:
        cells = [fmt(baseline[name])] + [fmt(c["datasets"][name]) for c in out["candidates"]]
        lines.append("| %s | %s |" % (SHORT[name], " | ".join(cells)))
    lines.append("")
    lines.append("| 候选 | 版本 | ONNX SHA256 | 大小 | 训练耗时(s) | bestEpoch/epochs | 严格门禁 | 失败门禁 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for c in out["candidates"]:
        lines.append("| %s | %s | `%s` | %d | %s | %s/%s | %s | %s |" % (
            c["name"], c["version"], c["onnxSha256"], c["onnxSizeBytes"], c["training"]["totalSeconds"],
            c["training"]["bestEpoch"], c["training"]["epochsTrained"],
            "PASS" if c["allGatesPass"] else "FAIL", ",".join(c["failedGates"] or [])))
    lines.append("")
    lines.append("| 候选 | lr | epochs(best/used) | extra added | repeat(pos/neg) | 训练耗时(s) |")
    lines.append("|---|---|---|---|---|---|")
    for c in out["candidates"]:
        ex = c["extraTrain"]
        rp = ex.get("repeatPos") or ex.get("repeat")
        rn = ex.get("repeatNeg") or ex.get("repeat")
        lines.append("| %s | %s | %s/%s | %s | %s/%s | %s |" % (
            c["name"], c["training"]["lr"], c["training"]["bestEpoch"], c["training"]["epochsTrained"],
            ex.get("added"), rp, rn, c["training"]["totalSeconds"]))
    lines.append("")
    lines.append("| 候选 | reportedFP 被拦(基线→候选) | fixed | regressed | 原句概率(基线→候选) |")
    lines.append("|---|---|---|---|---|")
    for c in out["candidates"]:
        rf = c["reportedFp"] or {}
        lines.append("| %s | %s→%s | %s | %s | %s |" % (
            c["name"], rf.get("baselineBlocked"), rf.get("candidateBlocked"), rf.get("fixed"), rf.get("regressed"),
            "; ".join("%s %.4f→%.4f" % (t, a or 0, b or 0) for t, a, b in c["reportedFpOriginals"])))
    md = "\n".join(lines) + "\n"
    (ARTIFACTS_DIR / "v5.1_comparison.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())

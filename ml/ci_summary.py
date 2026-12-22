#!/usr/bin/env python3
"""Render retrain candidate reports as Markdown for Actions job summaries and gate-failure issues.

Reads ml/artifacts/release_candidate/metrics.json + gate_report.json (never prints raw user feedback text).
Exit code 0 always (reporting helper); missing files produce a clear message and exit 2.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def fmt_gate_rule(g: dict) -> str:
    return f"R≥{g.get('recallMin', 0):.2f} / FPR≤{g.get('fprMax', 0):.2f} / AUC≥{g.get('aucMin', 0):.2f}"


def build_markdown(candidate_dir: Path, issue: bool = False) -> str:
    mj = read_json(candidate_dir / "metrics.json")
    gr = read_json(candidate_dir / "gate_report.json")
    ver = mj.get("version", "?")
    passed = bool(mj.get("allGatesPass"))
    failed = mj.get("failedGates") or []
    lines: list[str] = []
    if issue:
        lines.append(f"## 自动重训门禁未通过：`model-v{ver}`")
        lines.append("")
        lines.append("本次反馈重训已在中止发布前停下：应用资产、`update/model.json`、THANKS.md 与 release 都没有被更新。"
                     "以下是指标与门禁结果（数据为 batch=1、ONNX Runtime CPU、阈值沿用基线 meta）。")
        lines.append("")
    else:
        lines.append(f"## 反馈重训候选 `model-v{ver}` — {'门禁全部通过' if passed else '门禁未通过'}")
        lines.append("")
    th = mj.get("threshold")
    lines.append(f"- 基线版本：`{mj.get('baseline', {}).get('version', '?')}` → 候选：`{ver}`；阈值 `{th}` 未重新拟合")
    fb = mj.get("feedback") or {}
    tr = mj.get("training") or {}
    lines.append(f"- 反馈数据：`{fb.get('usableLabel1Rows', fb.get('rows', '?'))}` 条可用 label=1 漏拦行"
                 f"（输入文件共 `{fb.get('rows', '?')}` 行；过采样 ×{fb.get('extraTrainRepeat', '?')}）")
    lines.append(f"- 训练：{tr.get('epochsTrained', '?')} epochs（warm-start ONNX={tr.get('warmStartFromBaselineOnnx')}，"
                 f"冻结基线词表={tr.get('freezeVocab')}），最佳 epoch {tr.get('bestEpoch', '?')}，耗时 {tr.get('totalSeconds', '?')} s，"
                 f"参数 {tr.get('params', '?')}，词表 {tr.get('vocabSize', '?')}")
    assets = (mj.get("assets") or {}).get("onnx") or {}
    lines.append(f"- ONNX：`{assets.get('file', 'ad_classifier.onnx')}`，{int(assets.get('sizeBytes', 0)):,} B，"
                 f"`sha256 {assets.get('sha256', '?')}`；量化 fp32，无量化算子")
    iface = mj.get("interface") or {}
    lines.append(f"- 接口：`{iface.get('input', {}).get('name', '?')}` {iface.get('input', {}).get('type', '?')} "
                 f"{iface.get('input', {}).get('shape', '?')} → `{iface.get('output', {}).get('name', '?')}` "
                 f"{iface.get('output', {}).get('type', '?')} {iface.get('output', {}).get('shape', '?')}，opset {iface.get('opset', '?')}")
    a = mj.get("assets") or {}
    lines.append(f"- 资产：总计 {int(a.get('totalBytes', 0)):,} B / 上限 {int(a.get('budgetBytes', 0)):,} B（{'PASS' if a.get('pass') else 'FAIL'}）")
    lines.append("")
    lines.append("### 门禁结果")
    lines.append("")
    lines.append("| 门禁 | 数据集 | n | Recall | FPR | AUC | 门槛 | 结果 |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | --- | --- |")
    gates = gr.get("gates") or {}
    for gate_name, g in gates.items():
        for ds, v in (g.get("datasets") or {}).items():
            lines.append(f"| {gate_name} | {ds} | {v.get('samples', '?')} | {v.get('recall', float('nan')):.4f} | "
                         f"{v.get('fpr', float('nan')):.4f} | {v.get('auc', float('nan')):.4f} | {fmt_gate_rule(g)} | "
                         f"{'PASS' if v.get('pass') else 'FAIL'} |")
    lines.append("")
    if failed:
        lines.append(f"- 失败项：{', '.join(f'`{f}`' for f in failed)}")
    else:
        lines.append("- 失败项：无")
    if gr.get("smokeSubset"):
        lines.append("- 注意：本次为 smoke 子集评测（`--eval-limit`），数字不能作为发布依据。")
    lines.append("")
    lines.append("### 参考：全部评测集（阈值统一）")
    lines.append("")
    lines.append("| 数据集 | n | Recall | FPR | F1 | AUC | TP/FP/TN/FN |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | --- |")
    for name, entry in (mj.get("datasets") or {}).items():
        mm = entry.get("metrics") or {}
        lines.append(f"| {name} | {mm.get('samples', '?')} | {mm.get('recall', float('nan')):.4f} | "
                     f"{mm.get('falsePositiveRate', mm.get('fpr', float('nan'))):.4f} | {mm.get('f1', float('nan')):.4f} | "
                     f"{mm.get('auc', float('nan')):.4f} | {mm.get('tp', '?')}/{mm.get('fp', '?')}/{mm.get('tn', '?')}/{mm.get('fn', '?')} |")
    lines.append("")
    if issue:
        lines.append("### 下一步")
        lines.append("")
        lines.append("- 候选报告与错误样例（不含原始反馈文本以外的私有数据）：`ml/artifacts/release_candidate/metrics.json`、"
                     "`gate_report.json`，以及本次 Actions 上传的 `retrain-<run_id>` artifact。")
        lines.append("- 本轮未做发布：待修复训练/数据或复核门禁后再触发 `workflow_dispatch`；"
                     "此 issue 在后续门禁通过时不会被自动关闭，请人工确认。")
        lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate-dir", type=str, default=str(Path(__file__).resolve().parent / "artifacts" / "release_candidate"))
    ap.add_argument("--summary-out", type=str, default="")
    ap.add_argument("--issue-body-out", type=str, default="")
    ap.add_argument("--version-out", type=str, default="")
    ap.add_argument("--append", action="store_true", help="append to summary-out instead of overwrite")
    args = ap.parse_args()
    cand = Path(args.candidate_dir)
    for f in ("metrics.json", "gate_report.json"):
        if not (cand / f).exists():
            print(f"[ci_summary] missing {cand / f}", file=sys.stderr)
            return 2
    mj = read_json(cand / "metrics.json")
    summary = build_markdown(cand, issue=False)
    print(summary)
    if args.summary_out:
        Path(args.summary_out).parent.mkdir(parents=True, exist_ok=True)
        with open(args.summary_out, "a" if args.append else "w", encoding="utf-8") as fh:
            fh.write(summary + "\n")
    if args.issue_body_out:
        body = build_markdown(cand, issue=True)
        Path(args.issue_body_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.issue_body_out).write_text(body, encoding="utf-8")
    if args.version_out:
        Path(args.version_out).write_text(str(mj.get("version", "")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

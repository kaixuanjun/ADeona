#!/usr/bin/env python3
"""Publish a gate-passing retrain candidate: app assets, update/model.json, THANKS.md, notes.

This is the ONLY script that writes app/src/main/assets/ai/ and update/model.json.
It refuses (exit 3) unless the candidate's gate_report.json says allPass=true, so the
GitHub workflow can run it only after retrain_from_feedback.py returned 0.

Outputs:
  * <assets-dir>/ad_classifier.onnx, vocab.json, model_meta.json   (copied from candidate)
  * update/model.json  {version, publishedAt, files:{name:{url,sha256,sizeBytes}}}
  * THANKS.md           cumulative contributor thank-you list
  * <candidate>/release_notes.md  (also used as GitHub Release body)
  * <candidate>/release_plan.json (tag, upload files, paths)

Usage:
  python ml/prepare_release.py --candidate-dir ml/artifacts/release_candidate \
      --repo kaixuanjun/ADeona --tag model-v5.0.1 --stats ml/artifacts/feedback_round_stats.json
  python ml/prepare_release.py --verify-only --candidate-dir ... --assets-dir ...
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

from common import ARTIFACTS_DIR, ASSETS_AI_DIR, ML_DIR, load_json, save_json

ROOT = ML_DIR.parent
MODEL_FILE = "ad_classifier.onnx"
VOCAB_FILE = "vocab.json"
META_FILE = "model_meta.json"
FILES = (MODEL_FILE, VOCAB_FILE, META_FILE)
EXIT_GATE_NOT_PASSED = 3

THANKS_HEADER = """# ADeona 模型训练感谢名单

这些朋友通过 ADeona App 的“一键反馈”提交了被误放行（漏拦）的通知，让模型可以继续改进。感谢每一位贡献者！

- 本文件由 `ml/prepare_release.py` 自动累积追加，请勿手工改写历史区块。
- ×N 表示该贡献者本轮提交并通过格式校验的漏拦样本文本行数（去重/隔离前）；实际进入训练的条数以 `ml/artifacts/feedback_round_stats.json` 为准。
- 匿名上传只显示匿名汇总条数，不区分个人。
"""


def sha256_file(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def md_escape(name: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~])", r"\\\1", str(name))


def contributor_line(stats: dict | None) -> str:
    parts: list[str] = []
    if stats:
        for u in stats.get("uploaders", []):
            if int(u.get("uploadedLines", 0)) > 0:
                parts.append(f"{md_escape(u['uploader'])} ×{int(u['uploadedLines'])}")
        anon = stats.get("anonymous") or {}
        if int(anon.get("uploadedLines", 0)) > 0:
            parts.append(f"匿名 ×{int(anon['uploadedLines'])}")
    if not parts:
        return "感谢本轮数据贡献者：（本轮无贡献者记录）"
    return "感谢本轮数据贡献者：" + "、".join(parts)


def thanks_block(version: str, stats: dict | None, date_str: str) -> str:
    lines = [f"## model-v{version} — {date_str}", "", contributor_line(stats), ""]
    if stats:
        for u in stats.get("uploaders", []):
            if int(u.get("uploadedLines", 0)) > 0:
                lines.append(f"- {md_escape(u['uploader'])} ×{int(u['uploadedLines'])}"
                             f"（采纳 {int(u.get('keptLines', 0))} 条）")
        anon = stats.get("anonymous") or {}
        if int(anon.get("uploadedLines", 0)) > 0:
            lines.append(f"- 匿名 ×{int(anon['uploadedLines'])}（采纳 {int(anon.get('keptLines', 0))} 条）")
    lines.append("")
    return "\n".join(lines)


def build_model_manifest(version: str, repo: str, tag: str, candidate_dir: Path, published_at: str) -> dict:
    files = {}
    for name in FILES:
        p = candidate_dir / name
        github_url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
        pages_url = f"https://adeona-feedback.pages.dev/update/assets/{tag}/{name}"
        files[name] = {
            # Prefer the Cloudflare Pages proxy; mirrors are tried in order by the app.
            "url": pages_url,
            "mirrors": [
                f"https://gh-proxy.com/{github_url}",
                f"https://ghproxy.net/{github_url}",
                github_url,
            ],
            "sha256": sha256_file(p),
            "sizeBytes": p.stat().st_size,
        }
    return {"version": version, "publishedAt": published_at, "files": files}


def build_release_notes(meta: dict, metrics: dict, gate_report: dict, stats: dict | None,
                        version: str, tag: str) -> str:
    ds = metrics.get("datasets", {})
    gates = gate_report.get("gates", {})
    lines: list[str] = [
        f"# ADeona 模型 {tag}",
        "",
        "## 版本变更",
        "",
        f"- 基线版本：`{metrics.get('baseline', {}).get('version')}` → 本版：`{version}`（patch 递增）",
        f"- 模型文件：`{MODEL_FILE}`，{meta['sizeBytes']:,} B，`sha256 {meta['modelSha256']}`",
        f"- 阈值：`{meta['threshold']}`（沿用基线，未重新拟合）；量化：`{meta['quantization']}`；接口：`input_ids` int64 [1,160] → `logits` float [1,2]",
        f"- 结构：{meta['architecture']}，embeddingDim {meta['embeddingDim']}，vocabSize {meta['vocabSize']}",
        "",
        "## 数据与训练摘要",
        "",
    ]
    fb = metrics.get("feedback", {})
    tr = metrics.get("training", {})
    raw_data_dir = str(tr.get("dataDir") or "")
    try:
        data_dir_label = str(Path(raw_data_dir).resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except (ValueError, OSError):
        data_dir_label = Path(raw_data_dir).name or "(训练数据)"
    by_class = fb.get("byClass") or {}
    fb_lines = int(fb.get("usableRows") or 0)
    if by_class:
        fb_summary = (
            f"`{fb_lines}` 条有效反馈（确认广告 {int(by_class.get('correct_ad') or 0)}、"
            f"误拦正常通知 {int(by_class.get('false_positive') or 0)}、漏拦广告 {int(by_class.get('missed_ad') or 0)}；"
            f"其中 label=1 为 {int(fb.get('usableLabel1Rows') or 0)} 条）"
        )
    else:
        fb_summary = f"`{fb_lines or int(fb.get('usableLabel1Rows') or 0)}` 条有效反馈"
    extra = tr.get("extraTrain") or {}
    repeat_pos = extra.get("repeatPos", fb.get("extraTrainRepeatPos", fb.get("extraTrainRepeat")))
    repeat_neg = extra.get("repeatNeg", fb.get("extraTrainRepeatNeg", fb.get("extraTrainRepeat")))
    lines += [
        f"- 用户反馈：本轮采纳 {fb_summary}；经 `consume_feedback.py` 去重 + 4-gram 防泄漏隔离后加入训练，未进入任何测试集",
        f"- 训练：基线词汇表冻结，权重从基线 ONNX warm-start；在 `{data_dir_label}` 上微调 {tr.get('epochs')} epochs"
        f"（lr {tr.get('lr')}，batch {tr.get('batchSize')}，额外样本 正样本 ×{repeat_pos} / 负样本 ×{repeat_neg} 过采样），"
        f"最佳 epoch {tr.get('bestEpoch')}，耗时 {tr.get('totalSeconds')} s",
        "- 训练历史：`train_history.json` 保存在本次训练 work 目录，并随 Actions artifact 上传",
        "",
        "## 门禁结果（batch=1，ORT CPU，阈值 " + str(meta["threshold"]) + "）",
        "",
        "| 门禁 | 数据集 | n | Recall | FPR | AUC | 门槛 | 结果 |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for gate_name, g in gates.items():
        thr = f"R≥{g['recallMin']}, FPR≤{g['fprMax']}, AUC≥{g['aucMin']}"
        for ds_name, v in g["datasets"].items():
            lines.append(f"| {gate_name} | {ds_name} | {v['samples']} | {v['recall']:.4f} | {v['fpr']:.4f} | "
                         f"{v['auc']:.4f} | {thr} | {'PASS' if v['pass'] else 'FAIL'} |")
    lines += [
        "",
        f"**全部通过：{'是' if gate_report.get('allPass') else '否'}**（接口检查 {'PASS' if gate_report.get('interface', {}).get('pass') else 'FAIL'}，"
        f"资源 {gate_report.get('assets', {}).get('totalBytes', 0):,} B / 4 MB 预算）",
        "",
        "补充参考（不参与门禁）：",
        "",
        "| 数据集 | n | Accuracy | Precision | Recall | F1 | FPR | AUC |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name in ("curated275", "old269", "locked600", "publicHoldoutEnglish", "generatedTest", "val"):
        m = ds.get(name, {}).get("metrics")
        if m:
            lines.append(f"| {name} | {m['samples']} | {m['accuracy']:.4f} | {m['precision']:.4f} | {m['recall']:.4f} | "
                         f"{m['f1']:.4f} | {m['falsePositiveRate']:.4f} | {m['auc']:.4f} |")
    lines += [
        "",
        "## 本轮数据贡献者",
        "",
        contributor_line(stats),
        "",
        "## 资源清单（GitHub Release 上传文件）",
        "",
        "| 文件 | 字节 | SHA256 |",
        "| --- | ---: | --- |",
    ]
    for name in FILES:
        p_url = f"https://github.com/{metrics.get('repo', '')}"
        f = gate_report.get("assets", {}).get({"ad_classifier.onnx": "onnx", "vocab.json": "vocab",
                                               "model_meta.json": "meta"}[name], {})
        lines.append(f"| `{name}` | {f.get('sizeBytes', 0):,} | `{f.get('sha256', '')}` |")
    lines += [
        "",
        "完整指标、混淆矩阵、分类细目与错误样例见候选目录的 `metrics.json` 与 `gate_report.json`；",
        "客户端通过 `update/model.json` 获取本版本（只需 `ad_classifier.onnx`、`vocab.json`、`model_meta.json`）。",
        "",
    ]
    return "\n".join(lines)


def update_thanks(thanks_path: Path, block: str, version: str) -> bool:
    """Append the thank-you block once per version. Returns True if written."""
    existing = thanks_path.read_text(encoding="utf-8") if thanks_path.exists() else ""
    if re.search(rf"^## model-v{re.escape(version)}\b", existing, flags=re.M):
        print(f"[release] THANKS.md already has a block for model-v{version}; not duplicating")
        return False
    if not existing.strip():
        existing = THANKS_HEADER.rstrip() + "\n"
    elif not existing.endswith("\n"):
        existing += "\n"
    thanks_path.parent.mkdir(parents=True, exist_ok=True)
    thanks_path.write_text(existing + "\n" + block, encoding="utf-8")
    return True


def verify_release(candidate_dir: Path, assets_dir: Path, update_path: Path) -> list[str]:
    problems: list[str] = []
    meta = load_json(candidate_dir / META_FILE)
    for name in FILES:
        c = candidate_dir / name
        a = assets_dir / name
        if not c.exists() or not a.exists():
            problems.append(f"missing file candidate={c.exists()} assets={a.exists()}: {name}")
            continue
        if sha256_file(c) != sha256_file(a):
            problems.append(f"asset copy differs from candidate: {name}")
    if meta.get("modelSha256") != sha256_file(assets_dir / MODEL_FILE):
        problems.append("meta.modelSha256 does not match assets ad_classifier.onnx")
    if meta.get("sizeBytes") != (assets_dir / MODEL_FILE).stat().st_size:
        problems.append("meta.sizeBytes does not match assets ad_classifier.onnx")
    if update_path.exists():
        upd = load_json(update_path)
        if upd.get("version") != meta.get("version"):
            problems.append("update/model.json version differs from meta.version")
        for name in FILES:
            f = (upd.get("files") or {}).get(name) or {}
            if f.get("sha256") != sha256_file(assets_dir / name):
                problems.append(f"update/model.json sha256 mismatch for {name}")
            if int(f.get("sizeBytes", -1)) != (assets_dir / name).stat().st_size:
                problems.append(f"update/model.json sizeBytes mismatch for {name}")
    else:
        problems.append(f"missing update manifest: {update_path}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description="Publish gate-passing retrain candidate")
    ap.add_argument("--candidate-dir", type=str, default=str(ARTIFACTS_DIR / "release_candidate"))
    ap.add_argument("--repo", type=str, default="kaixuanjun/ADeona")
    ap.add_argument("--tag", type=str, default="")
    ap.add_argument("--assets-dir", type=str, default=str(ASSETS_AI_DIR))
    ap.add_argument("--update", type=str, default=str(ML_DIR.parent / "update" / "model.json"))
    ap.add_argument("--thanks", type=str, default=str(ML_DIR.parent / "THANKS.md"))
    ap.add_argument("--stats", type=str, default=str(ARTIFACTS_DIR / "feedback_round_stats.json"))
    ap.add_argument("--notes-out", type=str, default="")
    ap.add_argument("--allow-failed-gates", action="store_true",
                    help="SMOKE ONLY: write outputs even if gate_report.allPass is false")
    ap.add_argument("--verify-only", action="store_true")
    args = ap.parse_args()

    candidate_dir = Path(args.candidate_dir)
    assets_dir = Path(args.assets_dir)
    update_path = Path(args.update)
    thanks_path = Path(args.thanks)
    stats_path = Path(args.stats)

    if args.verify_only:
        problems = verify_release(candidate_dir, assets_dir, update_path)
        if problems:
            for p in problems:
                print(f"[verify] FAIL: {p}")
            return 1
        print(f"[verify] OK: assets {assets_dir} match candidate {candidate_dir} and update manifest")
        return 0

    meta = load_json(candidate_dir / META_FILE)
    gate_report = load_json(candidate_dir / "gate_report.json")
    metrics = load_json(candidate_dir / "metrics.json")
    stats = load_json(stats_path) if stats_path.exists() else None
    version = str(meta["version"])
    tag = args.tag.strip() or f"model-v{version}"

    if not gate_report.get("allPass") and not args.allow_failed_gates:
        print(f"[release] gate_report.allPass is false (failed={gate_report.get('failed')}); refusing to publish "
              f"(exit {EXIT_GATE_NOT_PASSED})", file=sys.stderr)
        return EXIT_GATE_NOT_PASSED
    for name in FILES:
        if not (candidate_dir / name).exists():
            print(f"[release] missing candidate file: {candidate_dir / name}", file=sys.stderr)
            return 2
    if gate_report.get("assets", {}).get("onnx", {}).get("sha256") != sha256_file(candidate_dir / MODEL_FILE):
        print("[release] candidate onnx changed after gate evaluation (sha256 mismatch); refusing", file=sys.stderr)
        return 2

    now = time.gmtime()
    published_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", now)
    date_str = time.strftime("%Y-%m-%d", now)

    # 1) app assets
    assets_dir.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copyfile(candidate_dir / name, assets_dir / name)
    print(f"[release] copied {', '.join(FILES)} -> {assets_dir}")

    # 2) update/model.json
    manifest = build_model_manifest(version, args.repo, tag, candidate_dir, published_at)
    update_path.parent.mkdir(parents=True, exist_ok=True)
    save_json(manifest, update_path)
    print(f"[release] wrote {update_path}")

    # 3) THANKS.md
    written = update_thanks(thanks_path, thanks_block(version, stats, date_str), version)
    print(f"[release] THANKS.md {'appended' if written else 'unchanged'} -> {thanks_path}")

    # 4) release notes + plan
    notes = build_release_notes(meta, metrics, gate_report, stats, version, tag)
    notes_out = Path(args.notes_out) if args.notes_out else candidate_dir / "release_notes.md"
    notes_out.write_text(notes, encoding="utf-8")
    upload_files = [str((candidate_dir / name).resolve()) for name in FILES]
    plan = {
        "tag": tag,
        "title": f"ADeona 模型 {tag}",
        "version": version,
        "publishedAt": published_at,
        "uploadFiles": upload_files,
        "notesFile": str(notes_out.resolve()),
        "repo": args.repo,
        "modelJsonUrl": manifest["files"][META_FILE]["url"],
        "smokeAllowFailedGates": bool(args.allow_failed_gates and not gate_report.get("allPass")),
    }
    save_json(plan, candidate_dir / "release_plan.json")
    print(f"[release] notes -> {notes_out}")
    print(f"[release] tag={tag} upload={upload_files}")
    print(f"[release] next: create GitHub Release {tag} with these 3 files, commit assets + update/model.json + THANKS.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())

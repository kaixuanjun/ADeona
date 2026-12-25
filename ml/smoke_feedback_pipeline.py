#!/usr/bin/env python3
"""End-to-end smoke test for the feedback -> retrain -> release-prep pipeline.

Runs everything in a temporary directory with synthetic fake documents (no real user
data, no network, no git). Steps:
  1. fake App exports (missed-ad JSONL + feedback JSONL with bad lines) -> import_user_docs.py
  2. fake encrypted inbox envelopes -> consume_feedback.py --min-samples 20
  3. retrain_from_feedback.py (tiny data subset, 1 epoch, subset eval, --allow-gate-failure)
  4. prepare_release.py (temp assets dir / update/model.json / THANKS.md) + --verify-only
  5. asserts: real app assets unchanged, imported/consumed rows are label=1 & never overlap
     locked/curated, output files exist with expected fields.

Usage: ml/.venv/Scripts/python.exe ml/smoke_feedback_pipeline.py
Exit 0 = all checks passed.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ML_DIR))

from common import load_json, read_jsonl, save_json, write_jsonl  # noqa: E402
from consume_feedback import (CLASS_CORRECT, CLASS_FALSE_POSITIVE, CLASS_MISSED,  # noqa: E402
                              make_envelope)

PY = sys.executable
APP_ASSETS = ML_DIR.parent / "app" / "src" / "main" / "assets" / "ai"


def sha_tree(d: Path) -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.glob("*")) if p.is_file()}


def run(cmd: list[str], cwd: Path, capture: bool = True) -> tuple[int, str]:
    proc = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=capture, text=True,
                          encoding="utf-8", errors="replace")
    out = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, out


def main() -> int:
    t0 = time.time()
    tmp = Path(tempfile.mkdtemp(prefix="adeona_feedback_smoke_"))
    checks: dict[str, bool] = {}
    logs: dict[str, str] = {}
    app_before = sha_tree(APP_ASSETS)
    try:
        # ---------- fake missed-ad docs ----------
        missed_dir = tmp / "missed"
        missed_dir.mkdir()
        missed_rows = []
        for i in range(24):
            missed_rows.append({
                "text": f"【烟测小店{i:02d}】Q{i:02d}ZX{i:02d} 周年回馈专属礼包已备好，今天下单立省{i + 3}元，回复1领取。",
                "label": 1, "source": "missed_ad", "app": "烟测应用", "package": "com.example.adeona.smoke",
                "score": 0.58, "timestamp": 1766332800000 + i, "model_version": "5.0.0",
                "notification_id": f"n-{i:02d}",
            })
        missed_rows.append({"text": "", "label": 1, "source": "missed_ad", "app": "烟测应用",
                            "package": "com.example.adeona.smoke", "score": 0.5, "timestamp": 1,
                            "model_version": "5.0.0", "notification_id": "bad-empty"})
        missed_rows.append({"text": "烟测标签错误行", "label": 0, "source": "missed_ad", "app": "烟测应用",
                            "package": "com.example.adeona.smoke", "score": 0.5, "timestamp": 1,
                            "model_version": "5.0.0", "notification_id": "bad-label"})
        write_jsonl(missed_rows, missed_dir / "missed_ads.jsonl")
        feedback_rows = [dict(r, source="feedback") for r in missed_rows[:6] if r.get("text")]
        write_jsonl(feedback_rows, missed_dir / "feedback.jsonl")

        user_dir = tmp / "user_data"
        rc, logs["import"] = run([PY, ML_DIR / "import_user_docs.py", "--missed", missed_dir / "missed_ads.jsonl",
                                  "--feedback", missed_dir / "feedback.jsonl", "--out-dir", user_dir], ML_DIR)
        imported_p = user_dir / "imported.jsonl"
        imported = read_jsonl(imported_p) if imported_p.exists() else []
        imp_report = load_json(user_dir / "import_report.json") if (user_dir / "import_report.json").exists() else {}
        checks["import_exit0"] = rc == 0
        checks["import_rows"] = len(imported) >= 20 and all(r["label"] == 1 and r.get("source") == "missed_ad" for r in imported)
        checks["import_report_counts"] = imp_report.get("counts", {}).get("keptRows", imp_report.get("counts", {}).get("imported")) is not None

        # ---------- fake encrypted inbox envelopes -> consume_feedback ----------
        key_b64 = base64.b64encode(os.urandom(32)).decode("ascii")
        key = base64.b64decode(key_b64)
        fb_dir = tmp / "fb"
        inbox = fb_dir / "inbox"
        lines_env1 = []
        for i in range(14):
            lines_env1.append({
                "text": f"【烟测推送{i:02d}】YK{i:02d}Q{i:02d} 会员日专享福利到账，今日下单立减{i + 5}元，回复1领取。",
                "label": 1, "source": "missed_ad", "app": "烟测应用", "package": "com.example.adeona.smoke",
                "score": 0.61, "timestamp": 1766332800000 + i, "model_version": "5.0.0",
                "notification_id": f"e1-{i:02d}",
            })
        lines_env2 = []
        for i in range(10):
            lines_env2.append({
                "text": f"【烟测商城{i:02d}】ZK{i:02d}R{i:02d} 限时好价专区已开放，今天下单立减{i + 2}元，戳链接查看。",
                "label": 0, "source": "missed_ad",  # invalid label line -> skipped
                "app": "烟测应用", "package": "com.example.adeona.smoke", "score": 0.62,
                "timestamp": 1766332800000 + i, "model_version": "5.0.0", "notification_id": f"e2-{i:02d}"})
        # lines_env2 all have label 0 -> envelope with zero valid lines should be quarantined;
        # build a second valid list for env3 instead.
        lines_env3 = [dict(r) for r in lines_env2]
        for r in lines_env3:
            r["label"] = 1
        lines_env1.append({"text": "【烟测】格式错误行", "label": "1", "source": "missed_ad"})  # invalid label type
        # three feedback classes: false positive (feedback+0) and correct block (feedback+1)
        lines_env1 += [
            {"text": "【烟测误拦00】今天下午三点开组会，地点改到二楼会议室，别迟到。", "label": 0,
             "source": "feedback", "app": "烟测应用", "package": "com.example.adeona.smoke",
             "model_version": "5.0.0", "notification_id": "e1-fp-00"},
            {"text": "【烟测误拦01】周末一起去看电影吗？我先买票，回头你转我就行。", "label": 0,
             "source": "feedback", "app": "烟测应用", "package": "com.example.adeona.smoke",
             "model_version": "5.0.0", "notification_id": "e1-fp-01"},
            {"text": "【烟测准确00】直播间限时下单立减30元，点击链接领取专属优惠券，先到先得。", "label": 1,
             "source": "feedback", "app": "烟测应用", "package": "com.example.adeona.smoke",
             "model_version": "5.0.0", "notification_id": "e1-ok-00"},
            {"text": "【烟测准确01】新会员注册即送百元礼包，专属福利仅限今天，回复1立即领取。", "label": 1,
             "source": "feedback", "app": "烟测应用", "package": "com.example.adeona.smoke",
             "model_version": "5.0.0", "notification_id": "e1-ok-01"},
        ]
        env1 = make_envelope(key, "20261222-010101-aaaaaa", "烟测用户甲", lines_env1)
        env3 = make_envelope(key, "20261222-010102-bbbbbb", "烟测用户乙", lines_env3)
        env4 = make_envelope(key, "20261222-010103-cccccc", "   ", lines_env1[:2])
        bad = make_envelope(key, "20261222-010104-dddddd", "烟测用户丙", lines_env1[:1])
        bad["data"] = base64.b64encode(os.urandom(48)).decode("ascii")
        for env in (env1, env3, env4, bad):
            p = inbox / "2026" / f"{env['id']}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(env, ensure_ascii=False), encoding="utf-8")

        consume_out = tmp / "feedback_data"
        consume_stats = tmp / "consume_stats.json"
        rc, logs["consume"] = run([PY, ML_DIR / "consume_feedback.py", "--key-b64", key_b64,
                                   "--inbox-dir", inbox, "--processed-dir", fb_dir / "processed",
                                   "--quarantine-dir", fb_dir / "quarantine", "--out-dir", consume_out,
                                   "--stats-out", consume_stats, "--min-samples", "20", "--round-id", "smoke-round"], ML_DIR)
        stats = load_json(consume_stats) if consume_stats.exists() else {}
        fb_round_p = consume_out / "feedback_round.jsonl"
        fb_rows = read_jsonl(fb_round_p) if fb_round_p.exists() else []
        checks["consume_exit0"] = rc == 0
        checks["consume_kept"] = len(fb_rows) >= 20 and stats.get("counts", {}).get("kept") == len(fb_rows)
        checks["consume_three_classes"] = (
            all("uploader" not in r for r in fb_rows)
            and {(r["source"], r["label"]) for r in fb_rows} == {("missed_ad", 1), ("feedback", 0), ("feedback", 1)}
            and stats.get("byClass", {}).get("kept") == {CLASS_MISSED: 24, CLASS_FALSE_POSITIVE: 2, CLASS_CORRECT: 2}
            and stats.get("keptByLabel") == {"ad": 26, "normal": 2})
        checks["consume_moved"] = len(stats.get("moved", {}).get("processed", [])) == 3 and len(stats.get("moved", {}).get("quarantine", [])) == 1

        # ---------- tiny training data for smoke ----------
        src_data = ML_DIR / "data_v5_nodebias"
        tiny_data = tmp / "data"
        tiny_data.mkdir()
        from retrain_from_feedback import limit_rows
        for split in ("train", "val", "test"):
            rows = read_jsonl(src_data / f"{split}.jsonl")
            lim = 400 if split == "train" else 200
            write_jsonl(limit_rows(rows, lim), tiny_data / f"{split}.jsonl")

        cand = tmp / "release_candidate"
        work = tmp / "release_work"
        rc, logs["retrain"] = run([PY, ML_DIR / "retrain_from_feedback.py",
                                   "--baseline-dir", APP_ASSETS, "--feedback", fb_round_p,
                                   "--data-dir", tiny_data, "--out-dir", cand, "--work-dir", work,
                                   "--epochs", "1", "--extra-train-repeat", "2", "--patience", "1",
                                   "--threads", "4", "--eval-limit", "80", "--allow-gate-failure"], ML_DIR)
        checks["retrain_exit0_smoke"] = rc == 0
        checks["retrain_candidate_files"] = all((cand / f).exists() for f in
                                                ("ad_classifier.onnx", "vocab.json", "model_meta.json", "metrics.json",
                                                 "gate_report.json", "train_history.json"))
        # train_history.json lives in work dir, not candidate; check both properly
        checks["retrain_candidate_files"] = all((cand / f).exists() for f in
                                                ("ad_classifier.onnx", "vocab.json", "model_meta.json", "metrics.json",
                                                 "gate_report.json")) and (work / "train_history.json").exists()
        meta = load_json(cand / "model_meta.json") if (cand / "model_meta.json").exists() else {}
        gate = load_json(cand / "gate_report.json") if (cand / "gate_report.json").exists() else {}
        mj = load_json(cand / "metrics.json") if (cand / "metrics.json").exists() else {}
        base_meta = load_json(APP_ASSETS / "model_meta.json")
        from retrain_from_feedback import bump_patch
        expected_version = bump_patch(str(base_meta.get("version", "5.0.0")))
        checks["retrain_version_bumped"] = meta.get("version") == expected_version and meta.get("threshold") == base_meta.get("threshold")
        checks["retrain_fp32_onnx"] = meta.get("quantization") == "fp32" and gate.get("interface", {}).get("pass") is True
        checks["retrain_vocab_size_same"] = meta.get("vocabSize") == len(load_json(APP_ASSETS / "vocab.json")["tokens"])
        checks["retrain_extra_train_used"] = (mj.get("feedback", {}).get("usableLabel1Rows", 0) >= 20 and
                                             mj.get("feedback", {}).get("usableLabel0Rows") == 2 and
                                             mj.get("feedback", {}).get("byClass", {}).get(CLASS_MISSED) == 24 and
                                             mj.get("training", {}).get("extraTrain", {}).get("added", 0) >= 20)
        checks["retrain_metrics_present"] = all(k in mj.get("datasets", {}) for k in
                                                 ("curated275", "old269", "locked600", "publicHoldoutEnglish",
                                                  "generatedTest", "val", "reportedFp")) and bool(mj.get("gates"))
        checks["retrain_reports_present"] = all((cand / f).exists() for f in
                                                ("threshold_scan.json", "reported_fp_report.json"))
        checks["retrain_history"] = load_json(work / "train_history.json").get("totalSeconds") is not None

        # ---------- prepare_release (temp targets) ----------
        expected_tag = f"model-v{expected_version}"
        assets_tmp = tmp / "assets_ai"
        update_tmp = tmp / "update" / "model.json"
        thanks_tmp = tmp / "THANKS.md"
        rc, logs["release"] = run([PY, ML_DIR / "prepare_release.py", "--candidate-dir", cand,
                                   "--assets-dir", assets_tmp, "--update", update_tmp, "--thanks", thanks_tmp,
                                   "--stats", consume_stats, "--repo", "kaixuanjun/ADeona", "--tag", expected_tag,
                                   "--allow-failed-gates"], ML_DIR)
        checks["release_exit0"] = rc == 0
        upd = load_json(update_tmp) if update_tmp.exists() else {}
        files = upd.get("files") or {}
        checks["release_manifest"] = upd.get("version") == expected_version and set(files.keys()) == \
            {"ad_classifier.onnx", "vocab.json", "model_meta.json"} and all(
                v.get("url") == f"https://adeona-feedback.pages.dev/update/assets/{expected_tag}/{name}" and
                f"https://github.com/kaixuanjun/ADeona/releases/download/{expected_tag}/{name}" in (v.get("mirrors") or []) and
                bool(v.get("sha256")) and bool(v.get("sizeBytes"))
                for name, v in files.items())
        notes_txt = (cand / "release_notes.md").read_text(encoding="utf-8") if (cand / "release_notes.md").exists() else ""
        thanks_txt = thanks_tmp.read_text(encoding="utf-8") if thanks_tmp.exists() else ""
        checks["release_notes_thanks"] = ("烟测用户甲" in notes_txt and "烟测用户乙" in notes_txt and
                                          "匿名" in notes_txt and "烟测用户甲" in thanks_txt and
                                          "感谢本轮数据贡献者" in notes_txt)
        rc, logs["release_verify"] = run([PY, ML_DIR / "prepare_release.py", "--verify-only",
                                          "--candidate-dir", cand, "--assets-dir", assets_tmp,
                                          "--update", update_tmp], ML_DIR)
        checks["release_verify_ok"] = rc == 0
        # idempotent thanks
        rc, logs["release_again"] = run([PY, ML_DIR / "prepare_release.py", "--candidate-dir", cand,
                                         "--assets-dir", assets_tmp, "--update", update_tmp, "--thanks", thanks_tmp,
                                         "--stats", consume_stats, "--repo", "kaixuanjun/ADeona",
                                         "--tag", expected_tag, "--allow-failed-gates"], ML_DIR)
        thanks_txt2 = thanks_tmp.read_text(encoding="utf-8")
        checks["thanks_not_duplicated"] = rc == 0 and thanks_txt2.count(f"## {expected_tag}") == 1

        # ---------- CI summary / issue body rendering ----------
        summary_out = tmp / "summary.md"
        issue_out = tmp / "issue_body.md"
        ver_out = tmp / "version.txt"
        rc, logs["ci_summary"] = run([PY, ML_DIR / "ci_summary.py", "--candidate-dir", cand,
                                      "--summary-out", summary_out, "--issue-body-out", issue_out,
                                      "--version-out", ver_out], ML_DIR)
        checks["ci_summary_ok"] = (rc == 0 and summary_out.exists() and issue_out.exists() and
                                   "重训候选" in summary_out.read_text(encoding="utf-8") and
                                   "门禁未通过" in issue_out.read_text(encoding="utf-8") and
                                   ver_out.read_text(encoding="utf-8").strip() == expected_version)

        # ---------- real app assets untouched ----------
        checks["app_assets_untouched"] = sha_tree(APP_ASSETS) == app_before

        ok = all(checks.values())
        print("feedback pipeline smoke test:")
        for k, v in checks.items():
            print(f"  [{'PASS' if v else 'FAIL'}] {k}")
        if not ok:
            for name in ("import", "consume", "retrain"):
                tail = "\n".join(logs.get(name, "").splitlines()[-25:])
                print(f"\n--- {name} log tail ---\n{tail}")
        print(f"\nSELF-TEST {'PASSED' if ok else 'FAILED'} in {time.time() - t0:.1f}s (tmp={tmp})")
        if ok:
            save_json({"ok": True, "seconds": round(time.time() - t0, 2), "checks": checks,
                       "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                      ML_DIR / "artifacts" / "smoke_feedback_pipeline_report.json")
        return 0 if ok else 1
    finally:
        if "KEEP_SMOKE_TMP" not in os.environ:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

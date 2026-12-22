#!/usr/bin/env python3
"""Import App-exported missed-ad documents / user feedback for the next training round.

Inputs (JSONL, one object per line):
  * missed-ad export (see README "导出漏拦文档"): required keys
      text, label(=1), source("missed_ad"), app, package, score, timestamp,
      model_version, notification_id
  * feedback export (optional): required keys text, label(0|1), source("feedback")

The tool is defensive by design: malformed lines are counted and skipped, never fatal.
Pipeline:
  parse/validate -> trim & truncate to <=160 tokenizer units -> merge duplicates by
  normalized text (conflicting labels dropped & reported) -> leak scan (exact + 4-gram
  Jaccard >= SIM_THRESHOLD) against train/val/test (data_v5 + legacy data), curated
  test_cases, locked eval and public holdout -> quarantine anything overlapping a
  test/holdout set -> write ml/user_data/imported.jsonl + import_report.json.

The imported file is NOT fed to the model by itself.  Mix it into the next round with:
  python train.py --data-dir data_v5 --out-dir artifacts/v5_next \
      --extra-train user_data/imported.jsonl --epochs 10 --threads 8 \
      --patience 3 --label-smoothing 0.02 --weighted-sampler
(train.py re-checks every extra row against val/curated/locked/holdout before use)
or equivalently through assemble_v5.py --extra-train user_data/imported.jsonl.
Locked eval, public holdout and the dataset split stay untouched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

from common import ML_DIR, load_json, read_jsonl, save_json, write_jsonl
from generate_dataset import SIM_THRESHOLD, build_index, compact, max_similarity

USER_DIR = ML_DIR / "user_data"
MAX_UNITS = 160

MISSED_REQUIRED = ("text", "label", "source", "app", "package", "score", "timestamp",
                   "model_version", "notification_id")
FEEDBACK_REQUIRED = ("text", "label", "source")
KNOWN_FIELDS = {
    "missed_ad": set(MISSED_REQUIRED),
    "feedback": set(FEEDBACK_REQUIRED) | {"app", "package", "score", "timestamp", "model_version",
                                          "notification_id", "category", "note", "device"},
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _units(text: str) -> list[str]:
    from common import normalize_text, split_units
    return split_units(normalize_text(text))


FEEDBACK_CLASS_NAMES = ("missed_ad", "false_positive", "correct_ad")


def feedback_class_of(source: str, label: int) -> str:
    """Three feedback classes: missed ad (label 1), false positive (0), correct block (1)."""
    if source == "missed_ad":
        return "missed_ad"
    return "correct_ad" if int(label) == 1 else "false_positive"


def truncate_units(text: str, max_units: int = MAX_UNITS) -> tuple[str, bool]:
    """Trim and truncate to <=160 tokenizer units (special tokens count as one unit)."""
    t = text.strip()
    units = _units(t)
    if len(units) <= max_units:
        return t, False
    # Truncated rows are stored in normalized unit form so re-tokenization is identical.
    return " ".join(units[:max_units]), True


def validate_line(obj: object, source_hint: str | None = None) -> tuple[dict | None, str]:
    if not isinstance(obj, dict):
        return None, "not_object"
    src = obj.get("source", source_hint)
    if src not in ("missed_ad", "feedback"):
        return None, "unknown_source"
    required = MISSED_REQUIRED if src == "missed_ad" else FEEDBACK_REQUIRED
    for key in required:
        if key not in obj:
            return None, f"missing_field:{key}"
    extra = set(obj) - KNOWN_FIELDS[src]
    if extra:
        return None, "unknown_field:" + ",".join(sorted(extra)[:3])
    text = obj.get("text")
    if not isinstance(text, str):
        return None, "text_not_string"
    if not text.strip():
        return None, "empty_text"
    label = obj.get("label")
    if isinstance(label, bool) or not isinstance(label, int) or label not in (0, 1):
        return None, "invalid_label"
    if src == "missed_ad" and label != 1:
        return None, "missed_ad_label_must_be_1"
    for key in ("app", "package", "model_version", "notification_id"):
        if key in obj and obj[key] is not None and not isinstance(obj[key], (str, int, float)):
            return None, f"invalid_type:{key}"
    if "score" in obj and (isinstance(obj["score"], bool) or not isinstance(obj["score"], (int, float, str))):
        return None, "invalid_type:score"
    out = {}
    text_clean, truncated = truncate_units(text)
    out["text"] = text_clean
    out["label"] = label
    out["source"] = src
    out["category"] = "user_missed_ad" if src == "missed_ad" else "user_feedback"
    out["origin"] = "user"
    out["feedback_class"] = feedback_class_of(src, label)
    for key in ("app", "package", "score", "timestamp", "model_version", "notification_id"):
        if key in obj and obj[key] is not None:
            out[key] = obj[key]
    out["_truncated"] = truncated
    return out, "ok"


def reported_fp_guard_texts(rows: list[dict] | None = None,
                            pattern: str = "reported_fp_*.jsonl") -> list[str]:
    """Guard texts from reported-FP regression files (``in_train: false`` rows).

    Variants that are near-duplicates (4-gram Jaccard >= SIM_THRESHOLD) of a trainable
    original (``in_train: true``) are NOT added to the guard: the two user-reported
    originals are explicitly allowed into training, and a guard built from their own
    punctuation variants would reject them. Those variants stay in the regression set
    for reporting only. Everything else remains a hard leakage guard.
    """
    if rows is None:
        rows = []
        for p in sorted((ML_DIR / "locked_eval").glob(pattern)):
            for r in read_jsonl(p):
                if isinstance(r, dict) and r.get("text"):
                    rows.append(r)
    originals = [compact(r["text"]) for r in rows
                 if r.get("text") and r.get("in_train") is True]
    variants = [compact(r["text"]) for r in rows
                if r.get("text") and r.get("in_train") is not True]
    if not originals:
        return list(dict.fromkeys(variants))
    grams, inv = build_index(originals)
    keep = []
    for v in dict.fromkeys(variants):
        if v in originals:
            continue
        if max_similarity(v, grams, inv) < SIM_THRESHOLD:
            keep.append(v)
    return keep


def reported_fp_original_texts(pattern: str = "reported_fp_*.jsonl") -> list[str]:
    """``in_train: true`` original sentences from reported-FP regression files."""
    out: list[str] = []
    for p in sorted((ML_DIR / "locked_eval").glob(pattern)):
        for r in read_jsonl(p):
            if isinstance(r, dict) and r.get("text") and r.get("in_train") is True:
                out.append(compact(r["text"]))
    return list(dict.fromkeys(out))


def guard_sets(extra_guard_dirs: list[Path] | None = None) -> list[tuple[str, list[str]]]:
    """All existing train/val/test + locked + public holdout text sources."""
    sources: list[tuple[str, Path, str]] = []
    for d in extra_guard_dirs or [ML_DIR / "data_v5", ML_DIR / "data"]:
        for split in ("train", "val", "test"):
            p = d / f"{split}.jsonl"
            if p.exists():
                sources.append((f"{d.name}/{split}", p, "jsonl"))
    sources += [
        ("curated275", ML_DIR / "test_cases.json", "json"),
        ("curated275_src", ML_DIR / "curated_test_cases.json", "json"),
        ("locked600", ML_DIR / "locked_eval" / "locked_cases.json", "json"),
        ("public_holdout", ML_DIR / "public_corpora" / "processed" / "public_holdout.jsonl", "jsonl"),
        ("public_train", ML_DIR / "public_corpora" / "processed" / "public_train.jsonl", "jsonl"),
        ("public_val", ML_DIR / "public_corpora" / "processed" / "public_val.jsonl", "jsonl"),
    ]
    out = []
    seen_names = set()
    for name, path, kind in sources:
        if name in seen_names or not path.exists():
            continue
        seen_names.add(name)
        rows = load_json(path) if kind == "json" else read_jsonl(path)
        texts = [compact(r["text"]) for r in rows if isinstance(r, dict) and r.get("text")]
        out.append((name, texts))
    rp = reported_fp_guard_texts()
    if rp:
        out.append(("reported_fp_variants", rp))
    return out


def import_documents(missed_paths: list[Path], feedback_paths: list[Path], out_dir: Path,
                     sim_threshold: float = SIM_THRESHOLD, quiet: bool = False) -> dict:
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "tool": "ml/import_user_docs.py",
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "simThreshold": sim_threshold,
        "inputs": [],
        "counts": {},
        "skippedByReason": {},
        "skipExamples": [],
        "dedup": {},
        "quarantine": {"exact": 0, "similar": 0, "byDataset": {}, "rows": []},
        "imported": {"total": 0, "bySource": {}, "byLabel": {}},
    }
    inputs = [(p, "missed_ad") for p in missed_paths] + [(p, "feedback") for p in feedback_paths]
    valid: list[dict] = []
    total_lines = 0
    malformed = 0
    skipped: Counter[str] = Counter()
    examples: list[dict] = []
    for path, hint in inputs:
        path = Path(path)
        if not path.exists():
            report["inputs"].append({"path": str(path), "exists": False, "kind": hint})
            skipped["missing_file"] += 1
            continue
        lines = 0
        valid_here = 0
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            for lineno, raw in enumerate(f, 1):
                if not raw.strip():
                    continue
                lines += 1
                total_lines += 1
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError:
                    malformed += 1
                    skipped["malformed_json"] += 1
                    if len(examples) < 15:
                        examples.append({"file": path.name, "line": lineno, "reason": "malformed_json",
                                         "raw": raw[:120]})
                    continue
                row, reason = validate_line(obj, hint)
                if row is None:
                    skipped[reason] += 1
                    if len(examples) < 15:
                        examples.append({"file": path.name, "line": lineno, "reason": reason})
                    continue
                valid.append(row)
                valid_here += 1
        report["inputs"].append({"path": str(path), "exists": True, "kind": hint, "lines": lines,
                                 "valid": valid_here, "bytes": path.stat().st_size,
                                 "sha256": sha256_file(path)})
    truncated_count = sum(1 for r in valid if r.get("_truncated"))

    # ---- dedup by normalized text, resolve label conflicts ----
    by_key: dict[str, list[dict]] = defaultdict(list)
    for r in valid:
        by_key[compact(r["text"])].append(r)
    merged: list[dict] = []
    conflicts = 0
    dup_merged = 0
    quarantine_rows: list[dict] = []
    for key, group in by_key.items():
        labels = {int(r["label"]) for r in group}
        if len(labels) > 1:
            conflicts += 1
            quarantine_rows.append({
                **{kk: vv for kk, vv in group[0].items() if kk != "_truncated"},
                "reason": "label_conflict", "labels": sorted(labels), "count": len(group)})
            continue
        dup_merged += len(group) - 1
        first = dict(group[0])
        merged.append(first)
    merged.sort(key=lambda r: (compact(r["text"])))

    # ---- leak scan ----
    guards = guard_sets()
    all_guard_texts: list[str] = []
    dataset_stats = []
    for name, texts in guards:
        all_guard_texts.extend(texts)
        dataset_stats.append({"dataset": name, "rows": len(texts)})
    ggrams, ginv = build_index(all_guard_texts)
    gset = set(all_guard_texts)
    dataset_indexes = {name: build_index(texts) for name, texts in guards}
    exact_match: dict[str, str] = {}
    for name, texts in guards:
        for t in texts:
            exact_match.setdefault(t, name)
    imported: list[dict] = []
    q_exact = q_sim = 0
    by_ds: Counter[str] = Counter()
    for r in merged:
        k = compact(r["text"])
        if k in gset:
            q_exact += 1
            ds = exact_match.get(k, "unknown")
            by_ds[ds + ":exact"] += 1
            quarantine_rows.append({**{kk: vv for kk, vv in r.items() if kk != "_truncated"},
                                    "reason": "exact_overlap", "dataset": ds, "jaccard4": 1.0})
            continue
        sim = max_similarity(k, ggrams, ginv)
        if sim >= sim_threshold:
            q_sim += 1
            # find best-matching guard dataset for the report
            best_ds = "unknown"
            best_sim = -1.0
            for name, (gg, gi) in dataset_indexes.items():
                s = max_similarity(k, gg, gi)
                if s > best_sim:
                    best_sim = s
                    best_ds = name
            by_ds[best_ds + ":similar"] += 1
            quarantine_rows.append({**{kk: vv for kk, vv in r.items() if kk != "_truncated"},
                                    "reason": "similar_to_guard", "dataset": best_ds, "jaccard4": round(sim, 4)})
            continue
        row = {kk: vv for kk, vv in r.items() if kk != "_truncated"}
        row["split"] = "train"
        imported.append(row)
    report["quarantine"].update({
        "exact": q_exact, "similar": q_sim,
        "byDataset": dict(sorted(by_ds.items())),
        "simThreshold": sim_threshold,
        "rows": quarantine_rows,
    })

    # ---- write outputs ----
    imported_path = out_dir / "imported.jsonl"
    quarantine_path = out_dir / "quarantine.jsonl"
    write_jsonl(imported, imported_path)
    write_jsonl(quarantine_rows, quarantine_path)

    report["counts"] = {
        "totalLines": total_lines,
        "valid": len(valid),
        "malformedJson": malformed,
        "skipped": sum(skipped.values()),
        "truncatedTo160Units": truncated_count,
        "uniqueNormalized": len(by_key),
        "duplicateRowsMerged": dup_merged,
        "labelConflictGroupsDropped": conflicts,
        "afterDedup": len(merged),
        "quarantined": q_exact + q_sim,
        "imported": len(imported),
    }
    report["skippedByReason"] = dict(sorted(skipped.items()))
    report["skipExamples"] = examples
    report["dedup"] = {"duplicateRowsMerged": dup_merged, "labelConflictGroupsDropped": conflicts}
    report["guardsScanned"] = dataset_stats
    report["guardRowsTotal"] = sum(s["rows"] for s in dataset_stats)
    report["imported"] = {
        "total": len(imported),
        "bySource": dict(sorted(Counter(r["source"] for r in imported).items())),
        "byLabel": dict(sorted(Counter("ad" if r["label"] == 1 else "normal" for r in imported).items())),
        "byClass": dict(sorted(Counter(r.get("feedback_class", "unknown") for r in imported).items())),
    }
    report["outputs"] = {
        "imported": {"path": str(imported_path), "rows": len(imported),
                     "sha256": sha256_file(imported_path) if imported_path.exists() else None,
                     "bytes": imported_path.stat().st_size},
        "quarantine": {"path": str(quarantine_path), "rows": len(quarantine_rows),
                       "sha256": sha256_file(quarantine_path) if quarantine_path.exists() else None,
                       "bytes": quarantine_path.stat().st_size},
    }
    report["nextCommand"] = ("python train.py --data-dir data_v5 --out-dir artifacts/v5_next "
                             "--extra-train user_data/imported.jsonl --epochs 10 --threads 8 "
                             "--patience 3 --label-smoothing 0.02 --weighted-sampler")
    report["elapsedSeconds"] = round(time.time() - t0, 2)
    report_path = out_dir / "import_report.json"
    save_json(report, report_path)
    report["outputs"]["report"] = {"path": str(report_path), "sha256": sha256_file(report_path)}
    if not quiet:
        c = report["counts"]
        print(f"inputs={len(inputs)} lines={c['totalLines']} valid={c['valid']} skipped={c['skipped']} "
              f"(malformed={c['malformedJson']}, {report['skippedByReason']})")
        print(f"truncated={c['truncatedTo160Units']} dupMerged={c['duplicateRowsMerged']} "
              f"labelConflicts={c['labelConflictGroupsDropped']} quarantined={c['quarantined']} "
              f"(exact={q_exact}, similar={q_sim}) imported={c['imported']}")
        print(f"imported -> {imported_path}  quarantine -> {quarantine_path}  report -> {report_path}")
    return report


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def self_test() -> int:
    """Build temporary fake exports and check every documented behaviour."""
    tmp = Path(tempfile.mkdtemp(prefix="adeona_import_selftest_"))
    try:
        # take an existing held-out text to force quarantine overlaps
        guarded = load_json(ML_DIR / "locked_eval" / "locked_cases.json")
        held_text = guarded[0]["text"]
        missing = {
            "text": "【测试】您的专属权益已到账，点击查看详情。", "label": 1, "source": "missed_ad",
            "app": "测试应用", "package": "com.example.test", "score": 0.61,
            "timestamp": 1766332800000, "model_version": "5.0.0-candidate", "notification_id": "n-0001",
        }
        dup = dict(missing)
        dup["notification_id"] = "n-0001-dup"
        conflict = dict(missing, text="【测试】请确认预约时间。", label=1)
        conflict2 = dict(conflict, label=0, source="feedback")
        long_text = "长文本" * 120
        long_row = dict(missing, text=long_text, notification_id="n-long")
        missed_lines = [missing, dup, held_text and dict(missing, text=held_text), conflict, conflict2, long_row]
        missed_file = tmp / "missed_ad.jsonl"
        with open(missed_file, "w", encoding="utf-8") as f:
            for obj in missed_lines:
                f.write(json.dumps(obj, ensure_ascii=False) + "\n")
            f.write("{not json\n")
            f.write(json.dumps({k: v for k, v in missing.items() if k != "package"}, ensure_ascii=False) + "\n")
            f.write(json.dumps(dict(missing, label=0), ensure_ascii=False) + "\n")
            f.write(json.dumps(dict(missing, text="   "), ensure_ascii=False) + "\n")
            f.write(json.dumps(dict(missing, label=2), ensure_ascii=False) + "\n")
            f.write(json.dumps([1, 2, 3]) + "\n")
        feedback = [
            {"text": "  【反馈】周末和朋友约了打羽毛球，时间改到下午。 ", "label": 0, "source": "feedback"},
            {"text": "【反馈】全场课程限时五折，仅限今晚，点击链接领取优惠券。", "label": 1, "source": "feedback"},
        ]
        fb_file = tmp / "feedback.jsonl"
        _write_jsonl(fb_file, feedback)
        out_dir = tmp / "out"
        rep = import_documents([missed_file], [fb_file], out_dir, quiet=True)
        imported = read_jsonl(out_dir / "imported.jsonl")
        quarantine = read_jsonl(out_dir / "quarantine.jsonl")
        c = rep["counts"]
        checks = {
            "malformed_skipped": c["malformedJson"] == 1,
            "missing_field_skipped": rep["skippedByReason"].get("missing_field:package") == 1,
            "missed_label0_skipped": rep["skippedByReason"].get("missed_ad_label_must_be_1") == 1,
            "empty_skipped": rep["skippedByReason"].get("empty_text") == 1,
            "invalid_label_skipped": rep["skippedByReason"].get("invalid_label") == 1,
            "not_object_skipped": rep["skippedByReason"].get("not_object") == 1,
            "truncated": c["truncatedTo160Units"] == 1,
            "dup_merged": c["duplicateRowsMerged"] == 1,
            "conflict_dropped": c["labelConflictGroupsDropped"] == 1,
            "locked_overlap_quarantined": any(q.get("dataset") == "locked600" for q in quarantine),
            "imported_has_missed": any(r["source"] == "missed_ad" for r in imported),
            "imported_has_feedback": any(r["source"] == "feedback" for r in imported),
            "imported_labels_ok": all(r["label"] in (0, 1) for r in imported),
            "imported_three_classes": {r["feedback_class"] for r in imported}
            == {"missed_ad", "false_positive", "correct_ad"},
            "report_by_class": rep["imported"]["byClass"].get("correct_ad") == 1
            and rep["imported"]["byClass"].get("false_positive") == 1
            and rep["imported"]["byClass"].get("missed_ad", 0) >= 1,
            "imported_text_nonempty": all(r["text"].strip() for r in imported),
            "imported_len_ok": all(len(_units(r["text"])) <= MAX_UNITS for r in imported),
            "trimmed_feedback": any(r["text"].startswith("【反馈】周末") for r in imported),
            "report_written": (out_dir / "import_report.json").exists(),
            "imported_no_guard_overlap": all(compact(r["text"]) not in {compact(t) for t in guarded} for r in imported),
            "quarantine_file_has_rows": len(quarantine) >= 2 and any(q.get("reason") == "label_conflict" for q in quarantine),
        }
        ok = all(checks.values())
        print("self-test results:")
        for k, v in checks.items():
            print(f"  [{'PASS' if v else 'FAIL'}] {k}")
        print(f"counts={c}")
        print(f"skipped={rep['skippedByReason']}")
        print("SELF-TEST " + ("PASSED" if ok else "FAILED"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Import App-exported missed-ad docs / feedback for training")
    ap.add_argument("--missed", type=str, action="append", default=[], help="missed-ad JSONL export (repeatable)")
    ap.add_argument("--feedback", type=str, action="append", default=[], help="feedback JSONL export (repeatable)")
    ap.add_argument("--out-dir", type=str, default=str(USER_DIR))
    ap.add_argument("--sim-threshold", type=float, default=SIM_THRESHOLD)
    ap.add_argument("--self-test", action="store_true", help="run with temporary fake docs and exit")
    args = ap.parse_args()
    if args.self_test:
        sys.exit(self_test())
    if not args.missed and not args.feedback:
        ap.error("provide at least one --missed or --feedback file (or --self-test)")
    import_documents([Path(p) for p in args.missed], [Path(p) for p in args.feedback],
                     Path(args.out_dir), sim_threshold=args.sim_threshold)


if __name__ == "__main__":
    main()

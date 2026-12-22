#!/usr/bin/env python3
"""Consume one round of AES-256-GCM encrypted ADeona feedback envelopes.

Protocol (aligned with backend-ops worker, 2026-12-22):
  inbox file:     feedback/inbox/<yyyy>/<id>.json
  envelope JSON:  {"v": 1, "id": "<yyyyMMdd-HHmmss-xxxxxx>", "alg": "A256GCM",
                   "iv": "<base64 12 bytes>", "data": "<base64 ciphertext||16B tag>"}
  key:            FEEDBACK_AES_KEY = standard base64 of exactly 32 bytes (secret)
  AAD:            ASCII "adeona-feedback-v1"
  plaintext JSON: {"schema": "adeona-feedback-v1", "uploader": "...",
                   "clientVersion": ..., "modelVersion": ..., "receivedAt": "...",
                   "lines": [{"text": "...", "label": 1, "source": "missed_ad",
                              "app": ..., "package": ..., "score": ...,
                              "timestamp": ..., "model_version": ...,
                              "notification_id": ...}, ...]}

What this script does (never logs or stores raw feedback text in the report):
  1. Envelope-level validation (exact keys {v,id,alg,iv,data}, base64, AESGCM decrypt,
     plaintext schema, uploader normalization: strip/control chars, blank -> "匿名",
     <=32 code points, lines list 1..2000).
  2. Line-level validation: text non-empty str <=4000 code points, label == 1 (int),
     source == "missed_ad"; optional fields type-checked; unknown fields dropped;
     text is trimmed and truncated to <=160 tokenizer units (same helper as
     import_user_docs.py, identical to production tokenizer).
  3. Dedup by normalized text (compact form: normalize_text + whitespace removed).
  4. Leak scan: exact + 4-gram Jaccard >= SIM_THRESHOLD (0.55) against every existing
     train/val/test file, curated275, locked600, public holdout/train/val and all
     feedback texts already consumed in previous rounds (decrypted on the fly from
     feedback/processed/**). Overlapping rows are quarantined and never trained on.
  5. Quorum: fewer than --min-samples (default 20) accepted NEW rows -> exit code 10,
     nothing is written to ml/data and inbox files stay in place for the next round.
  6. Otherwise writes ml/data/feedback_round.jsonl (text,label,source,...,round,split;
     uploader metadata only in stats), ml/data/feedback_round_quarantine.jsonl (local,
     never committed) and ml/artifacts/feedback_round_stats.json, moves valid envelope
     files to feedback/processed/<round>/ and undecryptable/schema-invalid ones to
     feedback/quarantine/<round>/ (relative paths preserved).

Exit codes: 0 consumed, 10 below threshold / empty inbox, 2 configuration error (key).

Usage:
  FEEDBACK_AES_KEY=... python ml/consume_feedback.py
  python ml/consume_feedback.py --key-file key.b64 --inbox-dir ... --self-test
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

from common import ML_DIR, read_jsonl, save_json, write_jsonl
from generate_dataset import SIM_THRESHOLD, build_index, compact, max_similarity
from import_user_docs import MAX_UNITS, guard_sets, sha256_file, truncate_units

AAD = b"adeona-feedback-v1"
ENVELOPE_KEYS = {"v", "id", "alg", "iv", "data"}
PLAINTEXT_SCHEMA = "adeona-feedback-v1"
MAX_TEXT_CHARS = 4000
MAX_LINES = 2000
MAX_UPLOADER_CHARS = 32
ANON = "匿名"
EXIT_OK = 0
EXIT_BELOW_THRESHOLD = 10
EXIT_CONFIG = 2

FEEDBACK_ROW_CATEGORY = "feedback_round"
FEEDBACK_DEFAULTS = {
    "inbox_dir": ML_DIR.parent / "feedback" / "inbox",
    "processed_dir": ML_DIR.parent / "feedback" / "processed",
    "quarantine_dir": ML_DIR.parent / "feedback" / "quarantine",
    "out_dir": ML_DIR / "data",
    "stats_out": ML_DIR / "artifacts" / "feedback_round_stats.json",
}


class ConfigError(Exception):
    """Missing/invalid configuration (exit code 2)."""


def sha256_bytes(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def resolve_key(args) -> tuple[bytes, str]:
    raw = None
    source = ""
    if getattr(args, "key_b64", None):
        raw, source = args.key_b64, "--key-b64"
    elif getattr(args, "key_file", None):
        try:
            raw = Path(args.key_file).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise ConfigError(f"cannot read --key-file {args.key_file}: {exc}")
        source = str(args.key_file)
    else:
        env_name = getattr(args, "key_env", "FEEDBACK_AES_KEY")
        raw = os.environ.get(env_name, "")
        source = f"env:{env_name}"
    if raw is None or not str(raw).strip():
        raise ConfigError(f"missing feedback AES key ({source})")
    try:
        key = base64.b64decode(str(raw).strip(), validate=True)
    except Exception as exc:
        raise ConfigError(f"feedback key is not valid standard base64: {exc}")
    if len(key) != 32:
        raise ConfigError(f"feedback key must decode to exactly 32 bytes, got {len(key)}")
    return key, source


def normalize_uploader(value: object) -> tuple[str | None, str]:
    if not isinstance(value, str):
        return None, "uploader_not_string"
    cleaned = "".join(ch for ch in value if ch.isprintable() and ch not in "\r\n\t").strip()
    if not cleaned:
        cleaned = ANON
    if len(cleaned) > MAX_UPLOADER_CHARS:
        return None, "uploader_too_long"
    return cleaned, "ok"


def decrypt_envelope_file(path: Path, key: bytes) -> tuple[dict | None, str]:
    """Return (parsed packet, 'ok') or (None, reason). Never raises on bad input."""
    try:
        if path.stat().st_size > 8 * 1024 * 1024:
            return None, "file_too_large"
        env = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None, "not_json"
    return decrypt_envelope_obj(env, key)


def decrypt_envelope_obj(env: object, key: bytes) -> tuple[dict | None, str]:
    """Validate and decrypt an envelope object (same rules as decrypt_envelope_file)."""
    if not isinstance(env, dict):
        return None, "envelope_not_object"
    if set(env.keys()) != ENVELOPE_KEYS:
        return None, "envelope_keys_mismatch"
    v = env.get("v")
    if isinstance(v, bool) or v != 1:
        return None, "envelope_v_not_1"
    if env.get("alg") != "A256GCM":
        return None, "envelope_alg_not_A256GCM"
    if not isinstance(env.get("id"), str) or not env["id"].strip():
        return None, "envelope_id_invalid"
    iv_s, data_s = env.get("iv"), env.get("data")
    if not isinstance(iv_s, str) or not isinstance(data_s, str):
        return None, "envelope_base64_fields_not_string"
    try:
        iv = base64.b64decode(iv_s, validate=True)
        data = base64.b64decode(data_s, validate=True)
    except Exception:
        return None, "envelope_base64_invalid"
    if len(iv) != 12:
        return None, "envelope_iv_not_12_bytes"
    if len(data) < 16:
        return None, "envelope_data_too_short"
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        plaintext = AESGCM(key).decrypt(iv, data, AAD)
    except Exception:
        return None, "decrypt_failed"
    try:
        doc = json.loads(plaintext.decode("utf-8"))
    except Exception:
        return None, "plaintext_not_json"
    if not isinstance(doc, dict):
        return None, "plaintext_not_object"
    if doc.get("schema") != PLAINTEXT_SCHEMA:
        return None, "plaintext_schema_mismatch"
    if doc.get("consent") is not None and doc.get("consent") is not True:
        return None, "consent_not_true"
    uploader, why = normalize_uploader(doc.get("uploader"))
    if uploader is None:
        return None, why
    lines = doc.get("lines")
    if not isinstance(lines, list):
        return None, "lines_not_list"
    if len(lines) < 1:
        return None, "lines_empty"
    if len(lines) > MAX_LINES:
        return None, "lines_too_many"
    return {"envelope": env, "doc": doc, "uploader": uploader, "lines": lines}, "ok"


CLASS_MISSED = "missed_ad"
CLASS_FALSE_POSITIVE = "false_positive"
CLASS_CORRECT = "correct_ad"
CLASS_NAMES = (CLASS_MISSED, CLASS_FALSE_POSITIVE, CLASS_CORRECT)


def classify_row(source: str, label: int) -> str:
    if source == "missed_ad":
        return CLASS_MISSED
    return CLASS_CORRECT if label == 1 else CLASS_FALSE_POSITIVE


def validate_feedback_line(obj: object) -> tuple[dict | None, str]:
    """Validate one plaintext line.

    Three accepted classes (task-18):
      * source="missed_ad", label=1  -> 漏拦 (model missed an ad)
      * source="feedback", label=0   -> 误拦 (model blocked a normal message)
      * source="feedback", label=1   -> 准确拦截 (user confirmed the block was right)
    missed_ad with label=0 is inconsistent (the missed-ad list only contains ads the
    model did not block) and is rejected.
    """
    if not isinstance(obj, dict):
        return None, "not_object"
    text = obj.get("text")
    if not isinstance(text, str):
        return None, "text_not_string"
    t = text.strip()
    if not t:
        return None, "empty_text"
    if len(t) > MAX_TEXT_CHARS:
        return None, "text_too_long"
    src = obj.get("source")
    if src not in ("missed_ad", "feedback"):
        return None, "source_invalid"
    label = obj.get("label")
    if isinstance(label, bool) or not isinstance(label, int) or label not in (0, 1):
        return None, "invalid_label"
    if src == "missed_ad" and label != 1:
        return None, "missed_ad_label_must_be_1"
    for key in ("app", "package", "model_version", "notification_id"):
        if key in obj and obj[key] is not None and not isinstance(obj[key], (str, int, float)):
            return None, f"invalid_type:{key}"
    for key in ("score", "timestamp"):
        if key in obj and obj[key] is not None and (
                isinstance(obj[key], bool) or not isinstance(obj[key], (int, float, str))):
            return None, f"invalid_type:{key}"
    clean, truncated = truncate_units(t, MAX_UNITS)
    row = {"text": clean, "label": label, "source": src,
           "feedback_class": classify_row(src, label), "_truncated": truncated}
    for key in ("app", "package", "score", "timestamp", "model_version", "notification_id"):
        if key in obj and obj[key] is not None:
            row[key] = obj[key]
    return row, "ok"


def processed_feedback_texts(key: bytes, processed_dir: Path) -> tuple[list[str], dict]:
    """Collect normalized texts from previously processed (audit) envelopes."""
    texts: list[str] = []
    files = failed = 0
    if processed_dir.exists():
        for p in sorted(processed_dir.rglob("*.json")):
            if p.name.startswith("."):
                continue
            files += 1
            got, _reason = decrypt_envelope_file(p, key)
            if got is None:
                failed += 1
                continue
            for obj in got["lines"]:
                if isinstance(obj, dict) and isinstance(obj.get("text"), str) and obj["text"].strip():
                    texts.append(compact(obj["text"].strip()))
    return texts, {"files": files, "undecryptable": failed, "texts": len(texts)}


def _move_file(src: Path, dest_root: Path, rel: Path) -> tuple[bool, str]:
    dest = dest_root / rel
    if dest.exists():
        dest = dest.with_name(dest.stem + "-dup" + dest.suffix)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
        return True, str(dest)
    except Exception as exc:  # pragma: no cover - filesystem failure
        return False, f"{type(exc).__name__}: {exc}"


def _write_stats(path: Path, stats: dict) -> None:
    save_json(stats, path)


def _empty_stats(round_id: str, args) -> dict:
    return {
        "tool": "ml/consume_feedback.py",
        "protocol": "AES-256-GCM envelope {v:1,id,alg:'A256GCM',iv,data}; AAD 'adeona-feedback-v1'; "
                    "plaintext schema 'adeona-feedback-v1' with uploader + lines[{text,label,source}] "
                    "(missed_ad+1=漏拦, feedback+0=误拦, feedback+1=准确拦截)",
        "roundId": round_id,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "minSamples": args.min_samples,
        "simThreshold": args.sim_threshold,
        "inboxDir": str(Path(args.inbox_dir)),
        "eligible": False,
        "exitCode": EXIT_BELOW_THRESHOLD,
        "counts": {
            "envelopesTotal": 0, "envelopesOk": 0, "envelopesInvalid": 0,
            "linesTotal": 0, "linesValid": 0, "linesInvalid": 0,
            "uniqueNormalized": 0, "duplicateRowsMerged": 0,
            "quarantinedExact": 0, "quarantinedSimilar": 0, "quarantinedTotal": 0,
            "kept": 0, "labelConflictGroupsDropped": 0,
        },
        "byClass": {"valid": {n: 0 for n in CLASS_NAMES}, "kept": {n: 0 for n in CLASS_NAMES}},
        "keptByLabel": {"ad": 0, "normal": 0},
        "envelopes": [],
        "invalidLineReasons": {},
        "quarantine": {"exact": 0, "similar": 0, "byDataset": {}},
        "uploaders": [],
        "anonymous": {"envelopes": 0, "uploadedLines": 0, "keptLines": 0},
        "guardsScanned": [],
        "processedHistory": {},
        "notes": [],
    }


def run(args) -> int:
    t0 = time.time()
    round_id = args.round_id or time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    try:
        key, key_source = resolve_key(args)
    except ConfigError as exc:
        print(f"[consume] CONFIG ERROR: {exc}", file=sys.stderr)
        return EXIT_CONFIG

    inbox = Path(args.inbox_dir)
    processed_dir = Path(args.processed_dir)
    quarantine_dir = Path(args.quarantine_dir)
    out_dir = Path(args.out_dir)
    stats_out = Path(args.stats_out)
    stats = _empty_stats(round_id, args)
    stats["keySource"] = key_source
    out_dir.mkdir(parents=True, exist_ok=True)
    stats_out.parent.mkdir(parents=True, exist_ok=True)

    files = sorted(p for p in inbox.rglob("*.json") if p.is_file() and not p.name.startswith(".")) \
        if inbox.exists() else []
    stats["counts"]["envelopesTotal"] = len(files)
    if not files:
        stats["notes"].append("inbox empty or missing")
        stats["elapsedSeconds"] = round(time.time() - t0, 2)
        _write_stats(stats_out, stats)
        print(f"[consume] round={round_id} no envelope files in {inbox} -> below threshold (exit 10)")
        return EXIT_BELOW_THRESHOLD

    valid: list[dict] = []
    envelopes_stats: list[dict] = []
    ok_files: list[tuple[Path, Path]] = []
    bad_files: list[tuple[Path, Path, str]] = []
    line_reasons: Counter[str] = Counter()
    uploaded_by_uploader: Counter[str] = Counter()
    envelopes_by_uploader: Counter[str] = Counter()

    for p in files:
        rel = p.relative_to(inbox)
        got, reason = decrypt_envelope_file(p, key)
        if got is None:
            envelopes_stats.append({"file": rel.as_posix(), "status": "invalid", "reason": reason})
            bad_files.append((p, rel, reason))
            continue
        uploader = got["uploader"]
        env_id = got["envelope"]["id"]
        valid_here = 0
        invalid_here = 0
        for obj in got["lines"]:
            row, why = validate_feedback_line(obj)
            if row is None:
                invalid_here += 1
                line_reasons[why] += 1
                continue
            row["_uploader"] = uploader
            row["_env_id"] = env_id
            valid.append(row)
            valid_here += 1
        envelopes_stats.append({
            "file": rel.as_posix(), "status": "ok" if valid_here else "no_valid_lines",
            "id": env_id, "uploader": uploader, "lines": len(got["lines"]),
            "validLines": valid_here, "invalidLines": invalid_here,
            "declaredSchema": got["doc"].get("schema"),
            "clientVersion": got["doc"].get("clientVersion"),
            "modelVersion": got["doc"].get("modelVersion"),
            "receivedAt": got["doc"].get("receivedAt"),
        })
        if valid_here:
            ok_files.append((p, rel))
            uploaded_by_uploader[uploader] += valid_here
            envelopes_by_uploader[uploader] += 1
        else:
            bad_files.append((p, rel, "no_valid_lines"))

    stats["envelopes"] = envelopes_stats
    stats["counts"]["envelopesOk"] = sum(1 for e in envelopes_stats if e["status"] == "ok")
    stats["counts"]["envelopesInvalid"] = len(envelopes_stats) - stats["counts"]["envelopesOk"]
    stats["counts"]["linesTotal"] = sum(e["lines"] for e in envelopes_stats if "lines" in e)
    stats["counts"]["linesValid"] = len(valid)
    stats["counts"]["linesInvalid"] = sum(line_reasons.values())
    stats["invalidLineReasons"] = dict(sorted(line_reasons.items()))

    # ---- dedup by normalized (compact) text; conflicting labels are dropped ----
    by_key: dict[str, list[dict]] = defaultdict(list)
    for r in valid:
        by_key[compact(r["text"])].append(r)
    merged: list[dict] = []
    dup_merged = 0
    conflict_groups = 0
    conflict_rows: list[dict] = []
    valid_by_class = Counter(r["feedback_class"] for r in valid)
    for k in sorted(by_key):
        group = by_key[k]
        labels = {int(r["label"]) for r in group}
        if len(labels) > 1:
            conflict_groups += 1
            conflict_rows.append({
                "text": group[0]["text"],
                "uploaders": sorted({r["_uploader"] for r in group}),
                "labels": sorted(labels),
                "sources": sorted({r["source"] for r in group}),
                "count": len(group),
                "reason": "label_conflict",
            })
            continue
        base = {kk: vv for kk, vv in group[0].items() if not kk.startswith("_")}
        base["_uploaders"] = sorted({r["_uploader"] for r in group})
        base["_key"] = k
        dup_merged += len(group) - 1
        merged.append(base)
    conflict_rows.sort(key=lambda r: compact(r["text"]))
    stats["byClass"]["valid"] = {n: valid_by_class.get(n, 0) for n in CLASS_NAMES}
    stats["counts"]["uniqueNormalized"] = len(by_key)
    stats["counts"]["duplicateRowsMerged"] = dup_merged
    stats["counts"]["labelConflictGroupsDropped"] = conflict_groups

    # ---- leak scan: existing data + tests + holdout + previously processed rounds ----
    guards = guard_sets()
    seen_texts, seen_info = processed_feedback_texts(key, processed_dir)
    stats["processedHistory"] = seen_info
    if seen_texts:
        guards.append(("feedback_processed", seen_texts))
    all_guard_texts: list[str] = []
    for name, texts in guards:
        all_guard_texts.extend(texts)
    gset = set(all_guard_texts)
    ggrams, ginv = build_index(all_guard_texts)
    dataset_stats = [{"dataset": name, "rows": len(texts)} for name, texts in guards]
    stats["guardsScanned"] = dataset_stats
    stats["guardRowsTotal"] = len(all_guard_texts)

    dataset_indexes: dict[str, tuple] | None = None
    exact_owner: dict[str, str] = {}
    for name, texts in guards:
        for t in texts:
            exact_owner.setdefault(t, name)

    kept: list[dict] = []
    quarantine_rows: list[dict] = []
    by_ds: Counter[str] = Counter()
    q_exact = q_sim = 0
    for r in merged:
        k = r["_key"]
        base = {kk: vv for kk, vv in r.items() if not kk.startswith("_") or kk == "_uploaders"}
        if k in gset:
            q_exact += 1
            ds = exact_owner.get(k, "unknown")
            by_ds[ds + ":exact"] += 1
            quarantine_rows.append({"text": r["text"], "uploaders": r["_uploaders"],
                                    "reason": "exact_overlap", "dataset": ds, "jaccard4": 1.0})
            continue
        sim = max_similarity(k, ggrams, ginv)
        if sim >= args.sim_threshold:
            q_sim += 1
            if dataset_indexes is None:
                dataset_indexes = {name: build_index(texts) for name, texts in guards}
            best_ds, best_sim = "unknown", -1.0
            for name, (gg, gi) in dataset_indexes.items():
                s = max_similarity(k, gg, gi)
                if s > best_sim:
                    best_sim, best_ds = s, name
            by_ds[best_ds + ":similar"] += 1
            quarantine_rows.append({"text": r["text"], "uploaders": r["_uploaders"],
                                    "reason": "similar_to_guard", "dataset": best_ds,
                                    "jaccard4": round(sim, 4)})
            continue
        row = dict(base)
        row.update({
            "category": FEEDBACK_ROW_CATEGORY,
            "origin": "user_feedback",
            "round": round_id,
            "split": "train",
            "template_id": f"feedback:{round_id}",
        })
        row.pop("_truncated", None)
        kept.append(row)

    kept_uploaders: Counter[str] = Counter()
    for r in kept:
        for up in r.get("_uploaders", []):
            kept_uploaders[up] += 1
    # uploader metadata never enters the training rows
    for r in kept:
        r.pop("_uploaders", None)

    kept_by_class = Counter(r.get("feedback_class", "") for r in kept)
    stats["byClass"]["kept"] = {n: kept_by_class.get(n, 0) for n in CLASS_NAMES}
    stats["keptByLabel"] = {
        "ad": sum(1 for r in kept if int(r["label"]) == 1),
        "normal": sum(1 for r in kept if int(r["label"]) == 0),
    }
    quarantine_rows = conflict_rows + quarantine_rows
    stats["counts"].update({
        "quarantinedExact": q_exact, "quarantinedSimilar": q_sim,
        "quarantinedTotal": q_exact + q_sim, "labelConflictGroupsDropped": conflict_groups,
        "quarantineRowsTotal": len(quarantine_rows), "kept": len(kept),
    })
    stats["quarantine"] = {"exact": q_exact, "similar": q_sim,
                           "labelConflictGroups": conflict_groups,
                           "byDataset": dict(sorted(by_ds.items()))}

    # ---- uploader accounting (no text in report) ----
    named: list[dict] = []
    anon = {"envelopes": 0, "uploadedLines": 0, "keptLines": 0}
    for up in sorted(set(uploaded_by_uploader) | set(kept_uploaders)):
        entry = {"uploader": up, "envelopes": envelopes_by_uploader.get(up, 0),
                 "uploadedLines": uploaded_by_uploader.get(up, 0),
                 "keptLines": kept_uploaders.get(up, 0)}
        if up == ANON:
            anon = {"envelopes": entry["envelopes"], "uploadedLines": entry["uploadedLines"],
                    "keptLines": entry["keptLines"]}
        else:
            named.append(entry)
    named.sort(key=lambda e: (-e["keptLines"], -e["uploadedLines"], e["uploader"]))
    stats["uploaders"] = named
    stats["anonymous"] = anon
    stats["counts"]["namedUploaders"] = len(named)
    stats["counts"]["anonymousUploadLines"] = anon["uploadedLines"]

    eligible = len(kept) >= args.min_samples
    stats["eligible"] = eligible
    stats["exitCode"] = EXIT_OK if eligible else EXIT_BELOW_THRESHOLD
    stats["privacy"] = ("uploader nicknames are kept only in this stats report; feedback_round.jsonl rows "
                        "contain no uploader field; no raw feedback text is written to the report")
    stats["elapsedSeconds"] = round(time.time() - t0, 2)

    if not eligible:
        stats["notes"].append(f"kept {len(kept)} < minSamples {args.min_samples}; inbox left untouched, "
                              "no training file written")
        _write_stats(stats_out, stats)
        print(f"[consume] round={round_id} kept={len(kept)} < min_samples={args.min_samples} -> skip (exit 10); "
              f"inbox left untouched ({len(files)} envelopes)")
        return EXIT_BELOW_THRESHOLD

    # ---- outputs (only when quorum reached) ----
    feedback_path = out_dir / "feedback_round.jsonl"
    quarantine_path = out_dir / "feedback_round_quarantine.jsonl"
    write_jsonl(kept, feedback_path)
    write_jsonl(quarantine_rows, quarantine_path)
    stats["outputs"] = {
        "feedbackRound": {"path": str(feedback_path), "rows": len(kept), "sha256": sha256_file(feedback_path),
                          "bytes": feedback_path.stat().st_size},
        "quarantineRows": {"path": str(quarantine_path), "rows": len(quarantine_rows),
                           "sha256": sha256_file(quarantine_path), "bytes": quarantine_path.stat().st_size},
    }
    moved_processed: list[str] = []
    moved_quarantine: list[str] = []
    move_errors: list[dict] = []
    if not args.dry_run:
        for src, rel in ok_files:
            ok, info = _move_file(src, processed_dir / round_id, rel)
            if ok:
                moved_processed.append(Path(info).relative_to(Path(args.processed_dir)).as_posix())
            else:
                move_errors.append({"file": rel.as_posix(), "target": "processed", "error": info})
        for src, rel, _reason in bad_files:
            ok, info = _move_file(src, quarantine_dir / round_id, rel)
            if ok:
                moved_quarantine.append(Path(info).relative_to(Path(args.quarantine_dir)).as_posix())
            else:
                move_errors.append({"file": rel.as_posix(), "target": "quarantine", "error": info})
    stats["moved"] = {"processed": moved_processed, "quarantine": moved_quarantine, "errors": move_errors,
                      "dryRun": bool(args.dry_run)}
    stats["notes"].append("next: ml/retrain_from_feedback.py --feedback ml/data/feedback_round.jsonl "
                          "(or train.py --extra-train ml/data/feedback_round.jsonl ...)")
    stats["elapsedSeconds"] = round(time.time() - t0, 2)
    _write_stats(stats_out, stats)
    print(f"[consume] round={round_id} envelopes={len(files)} ok={stats['counts']['envelopesOk']} "
          f"invalid={stats['counts']['envelopesInvalid']} validLines={len(valid)} dupMerged={dup_merged} "
          f"quarantined={q_exact + q_sim} (exact={q_exact}, similar={q_sim}) kept={len(kept)}")
    print(f"[consume] moved processed={len(moved_processed)} quarantine={len(moved_quarantine)} "
          f"errors={len(move_errors)} -> {feedback_path}")
    return EXIT_OK


def make_envelope(key: bytes, key_id: str, uploader, lines, *, client="1.2.0", model="5.0.0",
                  received_at="2026-12-22T00:00:00Z", schema=PLAINTEXT_SCHEMA, **overrides) -> dict:
    """Build a protocol-conformant envelope (used by self-test / smoke tests)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    doc = {"schema": schema, "uploader": uploader, "clientVersion": client,
           "modelVersion": model, "receivedAt": received_at, "lines": lines}
    doc.update(overrides)
    iv = os.urandom(12)
    data = AESGCM(key).encrypt(iv, json.dumps(doc, ensure_ascii=False).encode("utf-8"), AAD)
    return {"v": 1, "id": key_id, "alg": "A256GCM",
            "iv": base64.b64encode(iv).decode("ascii"),
            "data": base64.b64encode(data).decode("ascii")}


def _write_envelope(path: Path, env: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(env, ensure_ascii=False), encoding="utf-8")


def self_test() -> int:
    """End-to-end CLI test of consume_feedback with temporary fake envelopes."""
    tmp = Path(tempfile.mkdtemp(prefix="adeona_consume_selftest_"))
    key_b64 = base64.b64encode(os.urandom(32)).decode("ascii")
    key = base64.b64decode(key_b64)
    checks: dict[str, bool] = {}
    try:
        def run_cli(inbox: Path, processed: Path, quarantine: Path, out_dir: Path, stats: Path,
                    min_samples: int = 20) -> tuple[int, str]:
            cmd = [sys.executable, str(Path(__file__).with_name("consume_feedback.py")),
                   "--key-b64", key_b64, "--inbox-dir", str(inbox),
                   "--processed-dir", str(processed), "--quarantine-dir", str(quarantine),
                   "--out-dir", str(out_dir), "--stats-out", str(stats),
                   "--min-samples", str(min_samples), "--round-id", "selftest-round"]
            proc = subprocess.run(cmd, cwd=str(Path(__file__).resolve().parent),
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
            return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

        # ---------- scenario A: below threshold -> exit 10, nothing moved ----------
        base_a = tmp / "a"
        inbox_a, proc_a, quar_a, out_a = base_a / "inbox", base_a / "processed", base_a / "quarantine", base_a / "out"
        stats_a = base_a / "stats.json"
        lines_a = [{"text": f"【测试甲{i:02d}】AX{i}专属权益券已到账，点击领取。", "label": 1, "source": "missed_ad",
                    "app": "测试应用", "package": "com.example.adeona", "score": 0.55, "timestamp": 1766332800000,
                    "model_version": "5.0.0", "notification_id": f"a-{i:02d}"} for i in range(2)]
        _write_envelope(inbox_a / "2026" / "20261222-000000-aaaaaa.json",
                        make_envelope(key, "20261222-000000-aaaaaa", "测试员A", lines_a))
        rc, log_a = run_cli(inbox_a, proc_a, quar_a, out_a, stats_a)
        sa = json.loads(stats_a.read_text(encoding="utf-8"))
        checks["A_below_threshold_exit10"] = rc == 10
        checks["A_no_training_file"] = not (out_a / "feedback_round.jsonl").exists()
        checks["A_inbox_untouched"] = (inbox_a / "2026" / "20261222-000000-aaaaaa.json").exists()
        checks["A_not_eligible"] = sa.get("eligible") is False and sa.get("exitCode") == 10

        # ---------- scenario B: >=20 kept, dedup, quarantine, invalid lines/envelopes ----------
        base_b = tmp / "b"
        inbox_b, proc_b, quar_b, out_b = base_b / "inbox", base_b / "processed", base_b / "quarantine", base_b / "out"
        stats_b = base_b / "stats.json"
        lines_b: list[dict] = []
        for i in range(22):
            lines_b.append({"text": f"【测试乙{i:02d}】BY{i:02d}周年庆专属满{i}减{i}券，今日下单立减，回复1领取。",
                            "label": 1, "source": "missed_ad", "app": "测试应用", "package": "com.example.adeona",
                            "score": 0.61, "timestamp": 1766332800000, "model_version": "5.0.0",
                            "notification_id": f"b-{i:02d}"})
        # three feedback classes: missed_ad+1 (漏拦), feedback+0 (误拦), feedback+1 (准确拦截)
        for t in ("【测试乙·误拦】今天下午三点组会，地点改到二楼会议室。",
                  "【测试乙·误拦】快递放到门口鞋柜上了，回来记得拿。",
                  "【测试乙·误拦】周末要不要一起去看电影？"):
            lines_b.append({"text": t, "label": 0, "source": "feedback"})
        for t in ("【测试乙·准确】直播间现在下单立减20，点链接领取优惠券。",
                  "【测试乙·准确】新会员注册即送专属福利，数量有限先到先得。"):
            lines_b.append({"text": t, "label": 1, "source": "feedback"})
        lines_b.append(dict(lines_b[0], notification_id="b-dup"))  # duplicate of line 0
        lines_b.append({"text": "", "label": 1, "source": "missed_ad"})          # invalid: empty
        lines_b.append({"text": "【测试乙】标签错了的句子", "label": 0, "source": "missed_ad"})  # invalid label
        lines_b.append({"text": "【测试乙】标签类型错误", "label": 2, "source": "feedback"})  # invalid label
        conflict_text = "【测试乙·冲突】同一句既报漏拦又报误拦，看看怎么处理。"
        lines_b.append({"text": conflict_text, "label": 1, "source": "missed_ad"})
        lines_b.append({"text": conflict_text, "label": 0, "source": "feedback"})
        locked = json.loads((ML_DIR / "locked_eval" / "locked_cases.json").read_text(encoding="utf-8"))
        held = locked[0]
        lines_b.append({"text": held["text"], "label": 1, "source": "missed_ad"})  # exact overlap -> quarantine
        lines_b.append({"text": held["text"] + "！", "label": 1, "source": "missed_ad"})  # near overlap -> quarantine
        _write_envelope(inbox_b / "2026" / "20261222-000001-bbbbbb.json",
                        make_envelope(key, "20261222-000001-bbbbbb", "测试员B", lines_b))
        _write_envelope(inbox_b / "2026" / "20261222-000002-cccccc.json",
                        make_envelope(key, "20261222-000002-cccccc", "   ", lines_b[:1],
                                      client="1.2.0", model="5.0.0"))
        bad_env = make_envelope(key, "20261222-000003-dddddd", "测试员C", lines_b[:1])
        bad_env["data"] = base64.b64encode(os.urandom(64)).decode("ascii")  # tampered tag
        _write_envelope(inbox_b / "2026" / "20261222-000003-dddddd.json", bad_env)
        _write_envelope(inbox_b / "2026" / "20261222-000004-eeeeee.json",
                        make_envelope(key, "20261222-000004-eeeeee", "测试员D", lines_b[:1], schema="other-schema"))
        (inbox_b / "2026" / "20261222-000005-ffffff.json").write_text("{not json", encoding="utf-8")
        rc, log_b = run_cli(inbox_b, proc_b, quar_b, out_b, stats_b)
        sb = json.loads(stats_b.read_text(encoding="utf-8"))
        fb = [json.loads(l) for l in (out_b / "feedback_round.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] \
            if (out_b / "feedback_round.jsonl").exists() else []
        qrows = [json.loads(l) for l in (out_b / "feedback_round_quarantine.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] \
            if (out_b / "feedback_round_quarantine.jsonl").exists() else []
        kept_b = sb["counts"]["kept"]
        checks["B_exit0"] = rc == 0
        checks["B_kept_ge_20"] = kept_b >= 20 and len(fb) == kept_b
        checks["B_dedup_merged"] = sb["counts"]["duplicateRowsMerged"] == 2  # line0 dup + anonymous envelope repeat
        checks["B_invalid_lines_skipped"] = sb["invalidLineReasons"].get("empty_text") == 1 and \
            sb["invalidLineReasons"].get("missed_ad_label_must_be_1") == 1 and \
            sb["invalidLineReasons"].get("invalid_label") == 1
        checks["B_conflict_dropped"] = sb["counts"]["labelConflictGroupsDropped"] == 1 and \
            any(q.get("reason") == "label_conflict" for q in qrows)
        checks["B_quarantine_exact_and_similar"] = sb["counts"]["quarantinedExact"] >= 1 and \
            sb["counts"]["quarantinedSimilar"] >= 1 and len(qrows) == sb["counts"]["quarantinedTotal"] + 1
        checks["B_bad_envelopes_counted"] = sb["counts"]["envelopesInvalid"] == 3  # tampered + schema + not json
        checks["B_uploader_metadata_not_in_training"] = all("uploader" not in r for r in fb) and \
            all("_uploaders" not in r for r in fb)
        checks["B_anonymous_stats"] = sb["anonymous"]["uploadedLines"] == 1 and sb["anonymous"]["envelopes"] == 1
        checks["B_named_uploader_stats"] = any(u["uploader"] == "测试员B" and u["uploadedLines"] == 32
                                               for u in sb["uploaders"])
        checks["B_rows_three_classes"] = (
            all(r.get("source") in ("missed_ad", "feedback") for r in fb)
            and all(r.get("feedback_class") in (CLASS_MISSED, CLASS_FALSE_POSITIVE, CLASS_CORRECT) for r in fb)
            and all(r["category"] == FEEDBACK_ROW_CATEGORY and r["split"] == "train"
                    and r["round"] == "selftest-round" for r in fb)
            and {(r["source"], r["label"]) for r in fb}
            == {("missed_ad", 1), ("feedback", 0), ("feedback", 1)})
        checks["B_byclass_kept"] = (
            sb["byClass"]["kept"] == {CLASS_MISSED: 22, CLASS_FALSE_POSITIVE: 3, CLASS_CORRECT: 2}
            and sb["keptByLabel"] == {"ad": 24, "normal": 3})
        checks["B_len_le_160_units"] = all(len(r["text"]) <= 160 for r in fb)
        checks["B_moved_processed"] = (proc_b / "selftest-round" / "2026" / "20261222-000001-bbbbbb.json").exists() \
            and len(sb["moved"]["processed"]) == 2
        checks["B_moved_quarantine"] = (quar_b / "selftest-round" / "2026" / "20261222-000003-dddddd.json").exists() \
            and len(sb["moved"]["quarantine"]) == 3
        checks["B_inbox_emptied"] = not any((inbox_b / "2026").glob("*.json"))
        checks["B_no_text_in_stats"] = "测试员B" in stats_b.read_text(encoding="utf-8") and \
            "BY00" not in stats_b.read_text(encoding="utf-8") and "测试员B" not in \
            json.dumps(fb, ensure_ascii=False)

        # ---------- scenario C: previously processed texts are guarded across rounds ----------
        base_c = tmp / "c"
        inbox_c, proc_c, quar_c, out_c = base_c / "inbox", base_c / "processed", base_c / "quarantine", base_c / "out"
        stats_c = base_c / "stats.json"
        # reuse the processed audit envelopes from round B via copytree (decryptable with the same key)
        shutil.copytree(proc_b, proc_c)
        _write_envelope(inbox_c / "2026" / "20261222-000006-gggggg.json",
                        make_envelope(key, "20261222-000006-gggggg", "测试员E", lines_b[:27]))
        rc_c, log_c = run_cli(inbox_c, proc_c, quar_c, out_c, stats_c)
        sc = json.loads(stats_c.read_text(encoding="utf-8"))
        checks["C_cross_round_all_quarantined"] = rc_c == 10 and sc["counts"]["kept"] == 0 and \
            sc["counts"]["quarantinedTotal"] >= 27 and \
            sc["counts"]["quarantinedExact"] + sc["counts"]["quarantinedSimilar"] == sc["counts"]["uniqueNormalized"]
        checks["C_cross_round_inbox_untouched"] = (inbox_c / "2026" / "20261222-000006-gggggg.json").exists()

        # ---------- scenario D: missing key -> exit 2 ----------
        env = dict(os.environ)
        env.pop("FEEDBACK_AES_KEY", None)
        proc_d = subprocess.run([sys.executable, str(Path(__file__).with_name("consume_feedback.py")),
                                 "--inbox-dir", str(inbox_c), "--processed-dir", str(proc_c),
                                 "--quarantine-dir", str(quar_c), "--out-dir", str(out_c),
                                 "--stats-out", str(tmp / "d_stats.json")],
                                cwd=str(Path(__file__).resolve().parent), env=env,
                                capture_output=True, text=True, encoding="utf-8", errors="replace")
        checks["D_missing_key_exit2"] = proc_d.returncode == EXIT_CONFIG

        checks["C_guard_reports_processed_history"] = sc.get("processedHistory", {}).get("files", 0) >= 1

        ok = all(checks.values())
        print("consume_feedback self-test:")
        for k, v in checks.items():
            print(f"  [{'PASS' if v else 'FAIL'}] {k}")
        print("log A:", log_a.strip().replace("\n", " | "))
        print("log B:", log_b.strip().replace("\n", " | "))
        print("log C:", log_c.strip().replace("\n", " | "))
        print("stats B counts:", json.dumps(sb["counts"], ensure_ascii=False))
        print("stats C counts:", json.dumps(sc["counts"], ensure_ascii=False))
        print("SELF-TEST " + ("PASSED" if ok else "FAILED"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Consume AES-256-GCM encrypted ADeona feedback inbox envelopes")
    ap.add_argument("--inbox-dir", type=str, default=str(FEEDBACK_DEFAULTS["inbox_dir"]))
    ap.add_argument("--processed-dir", type=str, default=str(FEEDBACK_DEFAULTS["processed_dir"]))
    ap.add_argument("--quarantine-dir", type=str, default=str(FEEDBACK_DEFAULTS["quarantine_dir"]))
    ap.add_argument("--out-dir", type=str, default=str(FEEDBACK_DEFAULTS["out_dir"]))
    ap.add_argument("--stats-out", type=str, default=str(FEEDBACK_DEFAULTS["stats_out"]))
    ap.add_argument("--min-samples", type=int, default=20, help="minimum kept NEW rows to proceed (exit 10 if fewer)")
    ap.add_argument("--sim-threshold", type=float, default=SIM_THRESHOLD,
                    help="4-gram Jaccard threshold for near-duplicate quarantine (default 0.55)")
    ap.add_argument("--round-id", type=str, default="")
    ap.add_argument("--key-env", type=str, default="FEEDBACK_AES_KEY")
    ap.add_argument("--key-b64", type=str, default="", help="base64 key directly (tests only)")
    ap.add_argument("--key-file", type=str, default="", help="file containing the base64 key")
    ap.add_argument("--dry-run", action="store_true", help="do not move inbox files (everything else is written)")
    ap.add_argument("--self-test", action="store_true", help="run synthetic end-to-end tests and exit")
    args = ap.parse_args()
    if args.self_test:
        sys.exit(self_test())
    if args.min_samples < 1:
        ap.error("--min-samples must be >= 1")
    sys.exit(run(args))


if __name__ == "__main__":
    main()

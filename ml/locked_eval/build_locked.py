r"""Build the locked v5 evaluation set from TSV parts.

Reads ml/locked_eval/part_*.tsv (columns: category <TAB> label <TAB> lang <TAB> text),
assigns stable ids (L0001..), validates the rows, checks exact + 4-gram near-duplicate
collisions against the legacy curated test set (ml/test_cases.json), and writes:
  ml/locked_eval/locked_cases.json      (list of {id,text,label,category,lang,source})
  ml/locked_eval/locked_manifest.json   (sha256, counts, gate groups)

Rules:
  * label must be 0 (normal) or 1 (ad).
  * A TSV row with category starting "locked_ad" must be label 1; other "locked_*"
    categories must be label 0.
  * Normalized texts must be unique (duplicate => hard error).
  * 4-gram Jaccard >= 0.55 against the legacy curated set is reported as a collision
    to fix before locking (build exits non-zero in --strict mode).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import ML_DIR, load_json, normalize_text, save_json
from generate_dataset import SIM_THRESHOLD, build_index, compact, max_similarity

LOCKED_DIR = ML_DIR / "locked_eval"
LEGACY_PATH = ML_DIR / "test_cases.json"

KEY_NORMAL_CATEGORIES = ["locked_bank", "locked_otp", "locked_courier", "locked_work", "locked_chat"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_parts(parts: list[Path]) -> list[dict]:
    rows: list[dict] = []
    errors: list[str] = []
    for part in parts:
        for line_no, raw in enumerate(part.read_text(encoding="utf-8").splitlines(), 1):
            line = raw.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cols = line.split("\t")
            if len(cols) != 4:
                errors.append(f"{part.name}:{line_no}: expected 4 tab-separated columns, got {len(cols)}")
                continue
            category, label_s, lang, text = (c.strip() for c in cols)
            if label_s not in ("0", "1"):
                errors.append(f"{part.name}:{line_no}: bad label {label_s!r}")
                continue
            label = int(label_s)
            if not text:
                errors.append(f"{part.name}:{line_no}: empty text")
                continue
            if len(text) > 160:
                errors.append(f"{part.name}:{line_no}: text longer than 160 chars ({len(text)})")
            if category.startswith("locked_ad") and label != 1:
                errors.append(f"{part.name}:{line_no}: ad category with label {label}")
            if category.startswith("locked_") and not category.startswith("locked_ad") and label != 0:
                errors.append(f"{part.name}:{line_no}: normal category with label {label}")
            rows.append({"category": category, "label": label, "lang": lang, "text": text.strip(),
                         "from": f"{part.name}:{line_no}"})
    if errors:
        raise SystemExit("locked TSV validation failed:\n  " + "\n  ".join(errors[:40]))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="exit non-zero when leak collisions are found")
    ap.add_argument("--min-rows", type=int, default=400)
    args = ap.parse_args()

    parts = sorted(LOCKED_DIR.glob("part_*.tsv"))
    if not parts:
        raise SystemExit("no part_*.tsv files found")
    rows = parse_parts(parts)

    # unique normalized texts
    seen: dict[str, int] = {}
    dups = []
    for i, r in enumerate(rows):
        k = compact(r["text"])
        if k in seen:
            dups.append((seen[k], i, r["text"]))
        else:
            seen[k] = i
    if dups:
        raise SystemExit(f"duplicate normalized texts inside locked set: {dups[:5]}")

    cases = []
    for i, r in enumerate(rows):
        cases.append({
            "id": f"L{i + 1:04d}",
            "text": r["text"],
            "label": r["label"],
            "category": r["category"],
            "lang": r["lang"],
            "source": "locked_v5_handwritten",
        })
    save_json(cases, LOCKED_DIR / "locked_cases.json")

    # collisions against legacy curated set
    legacy = load_json(LEGACY_PATH) if LEGACY_PATH.exists() else []
    legacy_texts = [compact(x["text"]) for x in legacy]
    grams, inverted = build_index(legacy_texts)
    legacy_keys = set(legacy_texts)
    collisions = []
    max_sim = 0.0
    for c in cases:
        k = compact(c["text"])
        exact = k in legacy_keys
        sim = max_similarity(k, grams, inverted) if legacy_texts else 0.0
        max_sim = max(max_sim, sim)
        if exact or sim >= SIM_THRESHOLD:
            collisions.append({"id": c["id"], "exact": exact, "jaccard4": round(sim, 4),
                               "category": c["category"], "text": c["text"]})

    cats = Counter(c["category"] for c in cases)
    manifest = {
        "schema": "adeona.locked_eval.manifest.v1",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "lockedCasesSha256": sha256_file(LOCKED_DIR / "locked_cases.json"),
        "parts": {p.name: sha256_file(p) for p in parts},
        "total": len(cases),
        "byLabel": dict(sorted(Counter("ad" if c["label"] == 1 else "normal" for c in cases).items())),
        "byLang": dict(sorted(Counter(c["lang"] for c in cases).items())),
        "byCategory": dict(sorted(cats.items())),
        "legacyTestCount": len(legacy),
        "legacyMaxJaccard4": round(max_sim, 4),
        "legacyCollisionsAtThreshold": collisions,
        "nearDupThreshold": SIM_THRESHOLD,
        "gateGroups": {
            "ads": [c["category"] for c in cases if c["label"] == 1][:0] + sorted({c["category"] for c in cases if c["label"] == 1}),
            "keyNormals": KEY_NORMAL_CATEGORIES,
            "keyNormalCategoriesPresent": [x for x in KEY_NORMAL_CATEGORIES if x in cats],
        },
        "protocol": "Locked before v5 training; only used for final evaluation (never for training, validation, threshold fitting, or feature design).",
    }
    save_json(manifest, LOCKED_DIR / "locked_manifest.json")

    print(f"locked cases: {len(cases)}  labels={manifest['byLabel']}  langs={manifest['byLang']}")
    print(f"categories: {dict(sorted(cats.items()))}")
    print(f"legacy collisions >= {SIM_THRESHOLD}: {len(collisions)}  max_jaccard4={max_sim:.4f}")
    for c in collisions[:30]:
        print(f"  [{c['id']}] exact={c['exact']} j={c['jaccard4']} {c['category']}: {c['text'][:70]}")
    if len(cases) < args.min_rows:
        raise SystemExit(f"only {len(cases)} locked rows (< {args.min_rows})")
    if collisions and args.strict:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

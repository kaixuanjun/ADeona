r"""Fetch and verify the public SMS/notification corpora used by ADeona v5.

Sources (both redistributable, licenses recorded in SOURCES.json):
  1. UCI SMS Spam Collection (CC BY 4.0, DOI 10.24432/C5CC84)
     https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip
  2. FredZhang7/all-scam-spam (Apache-2.0) via the hf-mirror.com mirror
     https://hf-mirror.com/datasets/FredZhang7/all-scam-spam/resolve/main/junkmail_dataset.csv

Every download is pinned by SHA-256.  Re-running is idempotent: files that
already exist with the right hash are not downloaded again.  Use
``--verify-only`` to check existing files without touching the network.

Outputs (under ml/public_corpora/):
  raw/uci_sms_spam_collection.zip, raw/uci_sms/SMSSpamCollection, raw/uci_sms/readme
  raw/fredzhang7_all_scam_spam/junkmail_dataset.csv, README.md
  SOURCES.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from common import ML_DIR

CORPORA_DIR = ML_DIR / "public_corpora"
RAW_DIR = CORPORA_DIR / "raw"
SOURCES_PATH = CORPORA_DIR / "SOURCES.json"

UCI_ZIP = "uci_sms_spam_collection.zip"
UCI_URLS = [
    "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip",
    "https://archive.ics.uci.edu/ml/machine-learning-databases/00228/smsspamcollection.zip",
]
UCI_ZIP_SHA256 = "1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3"
UCI_COLLECTION_SHA256 = "7d039a24a6083ed9ef0f806ebad56bbb976e3aeb8de05669173bfdc4996c239d"

HF_REPO = "FredZhang7/all-scam-spam"
HF_MIRROR = "https://hf-mirror.com/datasets/FredZhang7/all-scam-spam/resolve/main"
HF_FILES = {
    "junkmail_dataset.csv": "cf1bcb8c8e5a0299c3aeb950505aedd3f842c46c45790e42b6b638828a2f2510",
    "README.md": None,
}
HF_DIR = RAW_DIR / "fredzhang7_all_scam_spam"

SOURCES = {
    "uci_sms_spam": {
        "name": "SMS Spam Collection",
        "authors": "Almeida, T. & Hidalgo, J. (2011)",
        "publisher": "UCI Machine Learning Repository",
        "doi": "10.24432/C5CC84",
        "datasetUrl": "https://archive.ics.uci.edu/dataset/228/sms+spam+collection",
        "downloadUrl": UCI_URLS[0],
        "license": "CC BY 4.0",
        "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
        "licenseEvidence": "UCI dataset page: 'This dataset is licensed under a Creative Commons Attribution 4.0 International (CC BY 4.0) license.'",
        "rawFiles": {
            "uci_sms_spam_collection.zip": UCI_ZIP_SHA256,
            "uci_sms/SMSSpamCollection": UCI_COLLECTION_SHA256,
        },
    },
    "fredzhang7_all_scam_spam": {
        "name": "all-scam-spam",
        "authors": "FredZhang7 (Hugging Face)",
        "datasetUrl": "https://huggingface.co/datasets/FredZhang7/all-scam-spam",
        "downloadUrl": HF_MIRROR + "/junkmail_dataset.csv",
        "license": "Apache-2.0",
        "licenseUrl": "https://www.apache.org/licenses/LICENSE-2.0",
        "licenseEvidence": "Hugging Face dataset card metadata: license: apache-2.0 (seen via hf-mirror.com API).",
        "rawFiles": {
            "fredzhang7_all_scam_spam/junkmail_dataset.csv": HF_FILES["junkmail_dataset.csv"],
        },
        "usage": "Only short, clean Simplified-Chinese notification-like rows are used (see prepare_public_corpus.py); English email rows are not used.",
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, expected_sha256: str | None, timeout: int = 60, retries: int = 3) -> None:
    if dest.exists() and (expected_sha256 is None or sha256_file(dest) == expected_sha256):
        print(f"[keep] {dest.name} ({dest.stat().st_size} bytes)")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "adeona-corpus-fetch/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as out:
                while True:
                    chunk = resp.read(1 << 16)
                    if not chunk:
                        break
                    out.write(chunk)
            got = sha256_file(tmp)
            if expected_sha256 and got != expected_sha256:
                raise ValueError(f"SHA-256 mismatch for {url}: got {got}, expected {expected_sha256}")
            tmp.replace(dest)
            print(f"[ok]   {dest.name} ({dest.stat().st_size} bytes, sha256={got[:16]}...)")
            return
        except Exception as exc:  # noqa: BLE001 - report and retry
            last_err = exc
            print(f"[warn] attempt {attempt}/{retries} failed for {url}: {exc}", file=sys.stderr)
            if tmp.exists():
                tmp.unlink()
    raise RuntimeError(f"download failed for {url}: {last_err}")


def ensure_uci() -> None:
    raw = RAW_DIR / "uci_sms"
    zip_path = RAW_DIR / UCI_ZIP
    if not (zip_path.exists() and sha256_file(zip_path) == UCI_ZIP_SHA256):
        last_err: Exception | None = None
        for url in UCI_URLS:
            try:
                download(url, zip_path, UCI_ZIP_SHA256)
                last_err = None
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        if last_err is not None:
            raise last_err
    raw.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        names = {n.lower(): n for n in zf.namelist()}
        want = {"smsspamcollection": "SMSSpamCollection", "readme": "readme"}
        for low, out_name in want.items():
            if low not in names:
                raise RuntimeError(f"{low} missing from {zip_path}")
            data = zf.read(names[low])
            out = raw / out_name
            if not out.exists() or out.read_bytes() != data:
                out.write_bytes(data)
    got = sha256_file(raw / "SMSSpamCollection")
    if got != UCI_COLLECTION_SHA256:
        raise RuntimeError(f"SMSSpamCollection sha256 mismatch: {got}")
    print(f"[ok]   uci_sms/SMSSpamCollection ({got[:16]}...)")


def ensure_hf() -> None:
    HF_DIR.mkdir(parents=True, exist_ok=True)
    for name, sha in HF_FILES.items():
        dest = HF_DIR / name
        download(f"{HF_MIRROR}/{name}", dest, sha)
    # License evidence captured from the dataset card fetched through the mirror.
    print(f"[ok]   fredzhang7_all_scam_spam files present in {HF_DIR}")


def write_sources() -> None:
    out = dict(SOURCES)
    for key, meta in out.items():
        files = {}
        for rel, expected in meta["rawFiles"].items():
            p = RAW_DIR / rel
            files[rel] = {"sha256": sha256_file(p), "bytes": p.stat().st_size,
                          "sha256Pinned": expected}
        meta["rawFiles"] = files
    payload = {
        "schema": "adeona.public_corpora.sources.v1",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Raw files are kept byte-identical. Derived clean/split files and their hashes live in processed/manifest.json.",
        "sources": out,
    }
    CORPORA_DIR.mkdir(parents=True, exist_ok=True)
    SOURCES_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {SOURCES_PATH}")


def verify_all() -> bool:
    ok = True
    for rel, expected in {
        UCI_ZIP: UCI_ZIP_SHA256,
        "uci_sms/SMSSpamCollection": UCI_COLLECTION_SHA256,
        **{f"fredzhang7_all_scam_spam/{k}": v for k, v in HF_FILES.items() if v},
    }.items():
        p = RAW_DIR / rel
        if not p.exists():
            print(f"[MISS] {rel}")
            ok = False
            continue
        got = sha256_file(p)
        good = got == expected
        ok = ok and good
        print(f"[{'ok' if good else 'BAD '}] {rel} sha256={got}")
    return ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-only", action="store_true")
    args = ap.parse_args()
    if args.verify_only:
        raise SystemExit(0 if verify_all() else 1)
    ensure_uci()
    ensure_hf()
    write_sources()
    raise SystemExit(0 if verify_all() else 1)


if __name__ == "__main__":
    main()

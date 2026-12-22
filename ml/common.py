r"""Shared constants, tokenizer, JSON helpers for ADeona ML pipeline.

Tokenizer semantics follow docs/CONTRACTS.md section 1.4.

Tokenizer semantics follow docs/CONTRACTS.md section 1.4, using **Python default
Unicode semantics** (``\b`` / ``\d`` / ``\s`` are Unicode-aware), which is also
what the Kotlin runtime ``TextTokenizer`` implements by hand.  The unified team
decision (lead + QA + android-core) is Unicode semantics; do not switch to
``re.ASCII``.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path
from typing import Iterable, Sequence

ROOT = Path(__file__).resolve().parent.parent
ML_DIR = ROOT / "ml"
DATA_DIR = ML_DIR / "data"
ARTIFACTS_DIR = ML_DIR / "artifacts"
ASSETS_AI_DIR = ROOT / "app" / "src" / "main" / "assets" / "ai"

MAX_LENGTH = 160
EMBED_DIM = 64
CHANNELS = 96
KERNELS = (2, 3, 4, 5)
SEED = 20241221
DEFAULT_THRESHOLD = 0.75  # v5 final release threshold (selected on val F1 only; see docs/MODEL_CARD.md)

PAD_ID = 0
UNK_ID = 1
URL_ID = 2
NUM_ID = 3
SPECIAL_TOKENS = ["<pad>", "<unk>", "<url>", "<num>"]
LABELS = ["normal", "ad"]

URL_RE = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
NUM_RE = re.compile(r"\d{4,}")
WS_RE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """Step 1-3 of contracts 1.4: NFKC, lowercase, whitespace collapse, URL/num."""
    text = unicodedata.normalize("NFKC", str(text)).lower()
    text = WS_RE.sub(" ", text).strip()
    text = URL_RE.sub(" <url> ", text)
    text = NUM_RE.sub(" <num> ", text)
    text = WS_RE.sub(" ", text).strip()
    return text


def split_units(normalized: str) -> list[str]:
    """Step 4: split on spaces, keep <url>/<num>, else per Unicode code point."""
    units: list[str] = []
    if not normalized:
        return units
    for fragment in normalized.split(" "):
        if not fragment:
            continue
        if fragment == "<url>":
            units.append("<url>")
        elif fragment == "<num>":
            units.append("<num>")
        else:
            units.extend(list(fragment))  # Python str iteration = code points
    return units


def tokenize(text: str, vocab: dict[str, int], max_length: int = MAX_LENGTH) -> list[int]:
    """Return padded list[int] of length max_length."""
    ids: list[int] = []
    for unit in split_units(normalize_text(text)):
        ids.append(vocab.get(unit, UNK_ID))
        if len(ids) >= max_length:
            break
    if len(ids) < max_length:
        ids.extend([PAD_ID] * (max_length - len(ids)))
    return ids


def encode_text(text: str, vocab: dict[str, int], max_length: int = MAX_LENGTH) -> list[int]:
    """Alias of :func:`tokenize` (``vocab`` maps unit -> id)."""
    return tokenize(text, vocab, max_length)


def encode_texts(texts: Iterable[str], vocab: dict[str, int], max_length: int = MAX_LENGTH) -> list[list[int]]:
    return [tokenize(t, vocab, max_length) for t in texts]


def load_json(path: os.PathLike | str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(obj, path: os.PathLike | str, indent: int = 2) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)
        f.write("\n")


def read_jsonl(path: os.PathLike | str) -> list[dict]:
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(rows: Iterable[dict], path: os.PathLike | str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def softmax2(logits) -> list[float]:
    """Row-wise softmax over the last axis. Accepts a 1-D or 2-D array / nested list."""
    import numpy as np

    x = np.asarray(logits, dtype=np.float64)
    x = x - x.max(axis=-1, keepdims=True)
    e = np.exp(x)
    return e / e.sum(axis=-1, keepdims=True)

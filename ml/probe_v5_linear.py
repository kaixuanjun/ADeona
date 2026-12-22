#!/usr/bin/env python3
"""Diagnostic probe: can a simple char n-gram linear model separate the locked set?

Not part of the shipped pipeline.  If this probe also fails the locked gate, the
problem is data coverage/labels rather than the CNN training run.
"""
from __future__ import annotations

import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

from common import ML_DIR, load_json, read_jsonl, softmax2
from metrics_utils import compute_metrics, roc_auc


def features(text: str, n: int = 2, hashed: int = 8192) -> np.ndarray:
    t = text.lower()
    vec = np.zeros(hashed, dtype=np.float32)
    for k in (1, 2, 3, 4):
        for i in range(0, max(0, len(t) - k + 1)):
            h = hash((k, t[i:i + k])) % hashed
            vec[h] += 1.0
    norm = np.sqrt((vec * vec).sum()) + 1e-6
    return vec / norm


def build(rows):
    return np.stack([features(r["text"]) for r in rows]), np.array([int(r["label"]) for r in rows], dtype=np.int64)


def main() -> None:
    seed = 20241221
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    train = read_jsonl(ML_DIR / "data_v5" / "train.jsonl")
    val = read_jsonl(ML_DIR / "data_v5" / "val.jsonl")
    locked = load_json(ML_DIR / "locked_eval" / "locked_cases.json")
    parsed = [r for r in locked if r.get("lang") in (None, "zh", "en") or True]
    Xtr, ytr = build(train)
    Xva, yva = build(val)
    Xlk, ylk = build(parsed)
    print(f"probe rows train={len(ytr)} val={len(yva)} locked={len(ylk)}")
    model = nn.Sequential(nn.Dropout(0.2), nn.Linear(Xtr.shape[1], 1))
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    crit = nn.BCEWithLogitsLoss()
    Xtr_t = torch.from_numpy(Xtr)
    ytr_t = torch.from_numpy(ytr.astype(np.float32))
    Xva_t = torch.from_numpy(Xva)
    Xlk_t = torch.from_numpy(Xlk)
    best = (-1, None)
    for epoch in range(1, 9):
        model.train()
        perm = torch.randperm(len(ytr_t))
        for s in range(0, len(ytr_t), 256):
            idx = perm[s:s + 256]
            opt.zero_grad()
            loss = crit(model(Xtr_t[idx]).squeeze(1), ytr_t[idx])
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            pv = torch.sigmoid(model(Xva_t).squeeze(1)).numpy()
            pl = torch.sigmoid(model(Xlk_t).squeeze(1)).numpy()
        mv = compute_metrics(yva.tolist(), pv.tolist(), 0.79)
        ml = compute_metrics(ylk.tolist(), pl.tolist(), 0.79)
        print(f"epoch {epoch}: val R={mv['recall']:.3f} FPR={mv['fpr']:.3f} F1={mv['f1']:.3f} | "
              f"locked R={ml['recall']:.3f} FPR={ml['fpr']:.3f} AUC={roc_auc(ylk.tolist(), pl.tolist()):.4f}")
        if mv["f1"] > best[0]:
            best = (mv["f1"], {k: v.detach().clone() for k, v in model.state_dict().items()}, epoch)
    model.load_state_dict(best[1])
    with torch.no_grad():
        pl = torch.sigmoid(model(Xlk_t).squeeze(1)).numpy()
    print(f"best epoch {best[2]} locked AUC={roc_auc(ylk.tolist(), pl.tolist()):.4f}")
    for t in (0.3, 0.4, 0.5, 0.6, 0.79):
        m = compute_metrics(ylk.tolist(), pl.tolist(), t)
        print(f"  t={t} R={m['recall']:.3f} FPR={m['fpr']:.3f} P={m['precision']:.3f}")


if __name__ == "__main__":
    main()

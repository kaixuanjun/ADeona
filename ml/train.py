r"""Train the char-level TextCNN ad classifier (PyTorch, CPU).

Pipeline:
  1. Read ml/data/train.jsonl / val.jsonl (produced by generate_dataset.py).
  2. Build the character vocabulary from the TRAIN split only and write
     ml/artifacts/vocab.json (tokens[0:4] = <pad>, <unk>, <url>, <num>).
  3. Train the CharTextCNN from model.py with AdamW + label smoothing.
  4. Track validation metrics at the production threshold (default 0.79),
     keep the best checkpoint (val F1, then val loss) in ml/artifacts/best_model.pt.

Only the train split is used for vocabulary and gradient updates; val is used
for checkpoint selection; test_cases.json and the generated test split stay
untouched until evaluate.py runs.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from common import (
    ARTIFACTS_DIR, CHANNELS, DATA_DIR, DEFAULT_THRESHOLD, EMBED_DIM, KERNELS, LABELS,
    MAX_LENGTH, ML_DIR, NUM_ID, PAD_ID, SEED, UNK_ID, URL_ID,
    load_json, normalize_text, read_jsonl, save_json, softmax2, split_units, tokenize,
)
from metrics_utils import compute_metrics
from model import CharTextCNN

SPECIAL = ("<pad>", "<unk>", "<url>", "<num>")


def build_vocab(train_rows: list[dict], max_vocab: int = 6000, min_freq: int = 3) -> dict:
    counter: Counter[str] = Counter()
    for row in train_rows:
        normalized = normalize_text(row["text"])
        for unit in split_units(normalized):
            if unit in ("<url>", "<num>"):
                continue
            for ch in unit:
                counter[ch] += 1
    # keep the most frequent characters first; deterministic tie-break by codepoint
    ranked = sorted(counter.items(), key=lambda kv: (-kv[1], ord(kv[0])))
    chars = [ch for ch, freq in ranked if freq >= min_freq and ch not in SPECIAL]
    chars = chars[: max(0, max_vocab - len(SPECIAL))]
    tokens = list(SPECIAL) + chars
    return {"version": 1, "maxLength": MAX_LENGTH, "tokens": tokens}


def encode_rows(rows: list[dict], vocab: dict, max_length: int) -> tuple[np.ndarray, np.ndarray]:
    id_of = {tok: i for i, tok in enumerate(vocab["tokens"])}
    ids = np.zeros((len(rows), max_length), dtype=np.int64)
    labels = np.zeros((len(rows),), dtype=np.int64)
    for i, row in enumerate(rows):
        ids[i] = tokenize(row["text"], id_of, max_length)
        labels[i] = int(row["label"])
    return ids, labels


def evaluate_model(model: nn.Module, ids: np.ndarray, labels: np.ndarray, threshold: float, batch_size: int = 512) -> tuple[dict, np.ndarray]:
    model.eval()
    probs = []
    losses = []
    criterion = nn.CrossEntropyLoss()
    with torch.no_grad():
        for start in range(0, len(ids), batch_size):
            xb = torch.from_numpy(ids[start:start + batch_size])
            yb = torch.from_numpy(labels[start:start + batch_size])
            logits = model(xb)
            losses.append(float(criterion(logits, yb).item()) * len(xb))
            probs.append(softmax2(logits.numpy()).astype(np.float64))
    probs_arr = np.concatenate(probs, axis=0) if probs else np.zeros((0, 2))
    ad_probs = probs_arr[:, 1]
    metrics = compute_metrics(labels.tolist(), ad_probs.tolist(), threshold)
    metrics["bce_free_loss"] = sum(losses) / max(1, len(ids))
    metrics["avgLoss"] = metrics.pop("bce_free_loss")
    return metrics, ad_probs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=str, default=str(DATA_DIR))
    ap.add_argument("--out-dir", type=str, default=str(ARTIFACTS_DIR))
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch-size", type=int, default=256)
    ap.add_argument("--lr", type=float, default=1.2e-3)
    ap.add_argument("--weight-decay", type=float, default=1e-4)
    ap.add_argument("--label-smoothing", type=float, default=0.05)
    ap.add_argument("--dropout", type=float, default=0.3)
    ap.add_argument("--max-length", type=int, default=MAX_LENGTH)
    ap.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--max-vocab", type=int, default=6000)
    ap.add_argument("--min-freq", type=int, default=3)
    ap.add_argument("--patience", type=int, default=3)
    ap.add_argument("--token-dropout", type=float, default=0.0,
                    help="training-only: replace this fraction of non-pad tokens with <unk> "
                         "(forces the CNN to use many cues instead of memorising whole templates)")
    ap.add_argument("--embed-dim", type=int, default=EMBED_DIM)
    ap.add_argument("--channels", type=int, default=CHANNELS)
    ap.add_argument("--kernels", type=str, default=",".join(str(k) for k in KERNELS),
                    help="comma separated kernel sizes, e.g. 2,3,4,5")
    ap.add_argument("--weighted-sampler", action="store_true",
                    help="sample rows with per-category weights (hard cases up, public normal phrases down)")
    ap.add_argument("--extra-train", type=str, action="append", default=[],
                    help="extra JSONL rows (e.g. ml/user_data/imported.jsonl) mixed into the train split")
    ap.add_argument("--extra-train-repeat", type=int, default=1,
                    help="repeat each accepted extra-train row this many times (feedback up-sampling)")
    ap.add_argument("--extra-train-repeat-pos", type=int, default=0,
                    help="repeat accepted extra-train label=1 rows this many times (0 = use --extra-train-repeat)")
    ap.add_argument("--extra-train-repeat-neg", type=int, default=0,
                    help="repeat accepted extra-train label=0 rows this many times (0 = use --extra-train-repeat)")
    ap.add_argument("--vocab", type=str, default="",
                    help="reuse a frozen vocab.json (e.g. baseline assets vocab) instead of rebuilding from train")
    ap.add_argument("--init-from-onnx", type=str, default="",
                    help="warm-start model weights from an existing exported ONNX graph (e.g. released baseline)")
    args = ap.parse_args()
    if args.extra_train_repeat < 1:
        raise SystemExit("--extra-train-repeat must be >= 1")
    if args.extra_train_repeat_pos < 0 or args.extra_train_repeat_neg < 0:
        raise SystemExit("--extra-train-repeat-pos/neg must be >= 0")
    repeat_pos = args.extra_train_repeat_pos if args.extra_train_repeat_pos > 0 else args.extra_train_repeat
    repeat_neg = args.extra_train_repeat_neg if args.extra_train_repeat_neg > 0 else args.extra_train_repeat
    kernels = tuple(int(k) for k in args.kernels.split(",") if k.strip())

    data_dir = Path(args.data_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(args.threads)

    train_rows = read_jsonl(data_dir / "train.jsonl")
    val_rows = read_jsonl(data_dir / "val.jsonl")
    extra_report = {"files": [], "added": 0, "repeat": max(1, int(args.extra_train_repeat)),
                    "repeatPos": repeat_pos, "repeatNeg": repeat_neg,
                    "droppedGuardExact": 0, "droppedGuardSimilar": 0,
                    "droppedTrainDuplicate": 0, "droppedTrainLabelConflict": 0,
                    "invalidRows": 0, "bySourceLabel": {}}
    if args.extra_train:
        from collections import Counter
        from generate_dataset import SIM_THRESHOLD, build_index, compact, max_similarity
        from import_user_docs import reported_fp_guard_texts
        guard_texts = [compact(r["text"]) for r in val_rows]
        test_path = data_dir / "test.jsonl"
        if test_path.exists():
            guard_texts.extend(compact(r["text"]) for r in read_jsonl(test_path))
        for extra_path in (ML_DIR / "curated_test_cases.json", ML_DIR / "test_cases.json",
                           ML_DIR / "locked_eval" / "locked_cases.json"):
            if extra_path.exists():
                guard_texts.extend(compact(r["text"]) for r in load_json(extra_path))
        holdout = ML_DIR / "public_corpora" / "processed" / "public_holdout.jsonl"
        if holdout.exists():
            guard_texts.extend(compact(r["text"]) for r in read_jsonl(holdout))
        guard_texts.extend(reported_fp_guard_texts())
        guard_texts = list(dict.fromkeys(guard_texts))
        grams, inv = build_index(guard_texts)
        guard_keys = set(guard_texts)
        train_labels: dict[str, int] = {}
        for r in train_rows:
            k0 = compact(str(r.get("text", "")))
            if k0 and k0 not in train_labels:
                train_labels[k0] = int(r.get("label", 0))
        total_by_sl: Counter = Counter()
        for p in args.extra_train:
            rows = read_jsonl(Path(p))
            added = 0
            by_sl: Counter = Counter()
            for r in rows:
                if r.get("label") not in (0, 1) or not str(r.get("text", "")).strip():
                    extra_report["invalidRows"] += 1
                    continue
                k = compact(str(r["text"]))
                if k in guard_keys:
                    extra_report["droppedGuardExact"] += 1
                    continue
                if k in train_labels:
                    if train_labels[k] != int(r["label"]):
                        extra_report["droppedTrainLabelConflict"] += 1
                    else:
                        extra_report["droppedTrainDuplicate"] += 1
                    continue
                if max_similarity(k, grams, inv) >= SIM_THRESHOLD:
                    extra_report["droppedGuardSimilar"] += 1
                    continue
                row = dict(r)
                row["text"] = str(r["text"]).strip()
                row["label"] = int(r["label"])
                row.setdefault("category", r.get("source") or "user_imported")
                row.setdefault("origin", "user")
                row["template_id"] = "user"
                row["split"] = "train"
                train_rows.append(row)
                # feedback / user rows may be rare compared with 42k synthetic rows:
                # optionally repeat them so each epoch actually sees them several times.
                # Repeat counts can be stratified by label (weight hard negatives or hard
                # positives differently) via --extra-train-repeat-pos / -neg.
                row_repeat = repeat_pos if row["label"] == 1 else repeat_neg
                for _ in range(row_repeat - 1):
                    train_rows.append(dict(row))
                train_labels[k] = row["label"]
                added += 1
                sl = f"{row.get('source', 'row')}:{row['label']}"
                by_sl[sl] += 1
                total_by_sl[sl] += 1
            extra_report["files"].append({"path": str(p), "rows": len(rows), "added": added,
                                          "bySourceLabel": dict(sorted(by_sl.items()))})
            extra_report["added"] += added
        extra_report["bySourceLabel"] = dict(sorted(total_by_sl.items()))
        print(f"extra-train: {extra_report}")
    print(f"train={len(train_rows)} val={len(val_rows)}")

    if args.vocab:
        vocab = load_json(Path(args.vocab))
        if not isinstance(vocab, dict) or not isinstance(vocab.get("tokens"), list) or not vocab["tokens"]:
            raise SystemExit(f"invalid --vocab file: {args.vocab}")
        frozen_max = int(vocab.get("maxLength", args.max_length))
        if frozen_max != args.max_length:
            print(f"using frozen vocab maxLength={frozen_max} (was {args.max_length})")
            args.max_length = frozen_max
        if args.max_length > MAX_LENGTH:
            raise SystemExit(f"vocab maxLength {args.max_length} exceeds contract limit {MAX_LENGTH}")
        print(f"vocab: reusing frozen {args.vocab}")
    else:
        vocab = build_vocab(train_rows, max_vocab=args.max_vocab, min_freq=args.min_freq)
    vocab_path = out_dir / "vocab.json"
    save_json(vocab, vocab_path)
    vocab_size = len(vocab["tokens"])
    print(f"vocab_size={vocab_size} (saved {vocab_path})")

    train_ids, train_labels = encode_rows(train_rows, vocab, args.max_length)
    val_ids, val_labels = encode_rows(val_rows, vocab, args.max_length)

    def row_weight(r: dict) -> float:
        cat = r.get("category", "")
        origin = r.get("origin", "synthetic")
        if origin == "public":
            return 1.6 if int(r["label"]) == 1 else 0.55
        if origin in ("user", "user_feedback"):
            return 1.6
        for prefix, w in (("hard_positive", 1.6), ("hard_negative", 1.6),
                          ("english_ad", 1.25), ("normal_chat", 1.1), ("normal_work", 1.15)):
            if cat.startswith(prefix):
                return w
        table = {"ad_sms": 1.0, "ad_push": 1.0, "english_normal": 1.0}
        return table.get(cat, 1.0)

    class RowDataset(torch.utils.data.Dataset):
        def __init__(self, ids: np.ndarray, labels: np.ndarray, weights: np.ndarray):
            self.ids = torch.from_numpy(ids)
            self.labels = torch.from_numpy(labels)
            self.weights = torch.from_numpy(weights)

        def __len__(self) -> int:
            return len(self.labels)

        def __getitem__(self, i: int):
            return self.ids[i], self.labels[i], self.weights[i]

    weights = np.array([row_weight(r) for r in train_rows], dtype=np.float32)
    train_ds = RowDataset(train_ids, train_labels, weights)
    val_ds = TensorDataset(torch.from_numpy(val_ids), torch.from_numpy(val_labels))
    gen = torch.Generator()
    gen.manual_seed(args.seed)
    if args.weighted_sampler:
        sampler = torch.utils.data.WeightedRandomSampler(
            torch.from_numpy(weights), num_samples=len(train_rows), replacement=True, generator=gen)
        train_loader = DataLoader(train_ds, batch_size=args.batch_size, sampler=sampler, drop_last=False)
        print(f"weighted sampler: effective class weights ad={weights[train_labels == 1].sum() / max(1, (train_labels == 1).sum()):.2f} "
              f"normal={weights[train_labels == 0].sum() / max(1, (train_labels == 0).sum()):.2f}")
    else:
        train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, generator=gen, drop_last=False)
    val_loader = DataLoader(val_ds, batch_size=512, shuffle=False)

    model = CharTextCNN(vocab_size=vocab_size, embed_dim=args.embed_dim, channels=args.channels, kernels=kernels, dropout=args.dropout)
    if args.init_from_onnx:
        import onnx
        from onnx import numpy_helper
        m = onnx.load(args.init_from_onnx)
        inits = {t.name: numpy_helper.to_array(t) for t in m.graph.initializer}
        sd = model.state_dict()
        new_sd = {}
        missing = []
        for name, tensor in sd.items():
            key = "inner." + name if ("inner." + name) in inits else (name if name in inits else None)
            if key is None:
                missing.append(name)
                continue
            arr = inits[key]
            if tuple(arr.shape) != tuple(tensor.shape):
                raise SystemExit(f"--init-from-onnx shape mismatch for {name}: onnx {tuple(arr.shape)} vs model {tuple(tensor.shape)}")
            new_sd[name] = torch.from_numpy(np.ascontiguousarray(arr).copy())
        if missing:
            raise SystemExit(f"--init-from-onnx: {len(missing)} tensors missing in graph, e.g. {missing[:5]}")
        model.load_state_dict(new_sd)
        print(f"warm-start: loaded {len(new_sd)} tensors from {args.init_from_onnx}")
    n_params = sum(p.numel() for p in model.parameters())
    print(f"model params={n_params:,}")

    criterion = nn.CrossEntropyLoss(label_smoothing=args.label_smoothing)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs, eta_min=args.lr * 0.05)

    history = []
    best_score = (-1.0, float("inf"))
    best_state = None
    best_epoch = -1
    best_val_metrics = None
    bad_epochs = 0
    t_start = time.time()

    for epoch in range(1, args.epochs + 1):
        model.train()
        epoch_t0 = time.time()
        total_loss = 0.0
        seen = 0
        for xb, yb, _wb in train_loader:
            if args.token_dropout > 0:
                xb = xb.clone()
                drop_mask = torch.rand(xb.shape) < args.token_dropout
                drop_mask &= xb != 0
                xb[drop_mask] = UNK_ID
            optimizer.zero_grad(set_to_none=True)
            logits = model(xb)
            loss = criterion(logits, yb)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            optimizer.step()
            total_loss += float(loss.item()) * len(xb)
            seen += len(xb)
        scheduler.step()
        train_loss = total_loss / max(1, seen)

        # validation (CPU, batched)
        model.eval()
        val_loss = 0.0
        val_probs = []
        val_true = []
        with torch.no_grad():
            for xb, yb in val_loader:
                logits = model(xb)
                val_loss += float(criterion(logits, yb).item()) * len(xb)
                val_probs.append(softmax2(logits.numpy()).astype(np.float64))
                val_true.append(yb.numpy())
        val_loss /= max(1, len(val_ids))
        probs = np.concatenate(val_probs, axis=0)[:, 1]
        labels_np = np.concatenate(val_true, axis=0)
        val_metrics = compute_metrics(labels_np.tolist(), probs.tolist(), args.threshold)
        score = (round(val_metrics["f1"], 6), -round(val_loss, 6))
        improved = score > best_score
        if improved:
            best_score = score
            best_state = copy.deepcopy(model.state_dict())
            best_epoch = epoch
            best_val_metrics = {k: v for k, v in val_metrics.items()}
            bad_epochs = 0
        else:
            bad_epochs += 1
        row = {
            "epoch": epoch,
            "trainLoss": round(train_loss, 6),
            "valLoss": round(val_loss, 6),
            "valAccuracy": round(val_metrics["accuracy"], 6),
            "valPrecision": round(val_metrics["precision"], 6),
            "valRecall": round(val_metrics["recall"], 6),
            "valF1": round(val_metrics["f1"], 6),
            "valFPR": round(val_metrics["fpr"], 6),
            "valFNR": round(val_metrics["fnr"], 6),
            "lr": round(scheduler.get_last_lr()[0], 8),
            "seconds": round(time.time() - epoch_t0, 2),
            "best": improved,
        }
        history.append(row)
        print(
            f"epoch {epoch}/{args.epochs} train_loss={train_loss:.4f} val_loss={val_loss:.4f} "
            f"acc={val_metrics['accuracy']:.4f} P={val_metrics['precision']:.4f} "
            f"R={val_metrics['recall']:.4f} F1={val_metrics['f1']:.4f} "
            f"FPR={val_metrics['fpr']:.4f} FNR={val_metrics['fnr']:.4f} "
            f"best={improved} sec={row['seconds']}"
        )
        if args.patience > 0 and bad_epochs >= args.patience and epoch >= 4:
            print(f"early stop: no val F1 improvement for {bad_epochs} epochs")
            break

    assert best_state is not None
    model.load_state_dict(best_state)
    ckpt = {
        "state_dict": model.state_dict(),
        "vocab_size": vocab_size,
        "embed_dim": args.embed_dim,
        "channels": args.channels,
        "kernels": list(kernels),
        "dropout": args.dropout,
        "max_length": args.max_length,
        "threshold": args.threshold,
        "labels": LABELS,
        "best_epoch": best_epoch,
        "best_val_metrics": best_val_metrics,
        "seed": args.seed,
        "epochs_trained": len(history),
    }
    torch.save(ckpt, out_dir / "best_model.pt")
    save_json({
        "seed": args.seed,
        "args": vars(args),
        "params": n_params,
        "vocabSize": vocab_size,
        "bestEpoch": best_epoch,
        "bestValMetrics": best_val_metrics,
        "epochsTrained": len(history),
        "extraTrain": extra_report,
        "totalSeconds": round(time.time() - t_start, 2),
        "history": history,
    }, out_dir / "train_history.json")
    print(f"best_epoch={best_epoch} val_metrics={json.dumps(best_val_metrics, ensure_ascii=False)}")
    print(f"total_seconds={time.time() - t_start:.1f} checkpoint={out_dir / 'best_model.pt'}")


if __name__ == "__main__":
    main()

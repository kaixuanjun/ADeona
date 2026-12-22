r"""Binary classification metrics shared by training, export and evaluation."""
from __future__ import annotations


def compute_metrics(labels, probs, threshold: float) -> dict:
    """Compute metrics for P(label=1 = ad) >= threshold.

    labels: iterable of 0/1; probs: iterable of floats (probability of ad).
    Returns a JSON-serialisable dict.
    """
    labels = [int(x) for x in labels]
    probs = [float(x) for x in probs]
    n = len(labels)
    tp = fp = tn = fn = 0
    for y, p in zip(labels, probs):
        pred = 1 if p >= threshold else 0
        if y == 1 and pred == 1:
            tp += 1
        elif y == 1 and pred == 0:
            fn += 1
        elif y == 0 and pred == 1:
            fp += 1
        else:
            tn += 1
    accuracy = (tp + tn) / n if n else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (fn + tp) if (fn + tp) else 0.0
    tnr = tn / (tn + fp) if (tn + fp) else 0.0
    specificity = tnr
    # macro F1 with the normal class as the second class
    p0 = tn / (tn + fn) if (tn + fn) else 0.0
    r0 = tn / (tn + fp) if (tn + fp) else 0.0
    f0 = 2 * p0 * r0 / (p0 + r0) if (p0 + r0) else 0.0
    macro_f1 = 0.5 * (f1 + f0)
    support = {"normal": tn + fp, "ad": tp + fn}
    return {
        "threshold": threshold,
        "samples": n,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "macroF1": macro_f1,
        "fpr": fpr,
        "fnr": fnr,
        "tnr": tnr,
        "specificity": specificity,
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "confusionMatrix": {
            "rows": ["actual_normal", "actual_ad"],
            "cols": ["pred_normal", "pred_ad"],
            "matrix": [[tn, fp], [fn, tp]],
        },
        "support": support,
    }


def roc_auc(labels, probs) -> float:
    """Rank-based macro-average ROC AUC (handles ties with average ranks)."""
    pairs = sorted(zip(probs, labels), key=lambda t: t[0])
    n = len(pairs)
    n1 = sum(1 for _, y in pairs if y == 1)
    n0 = n - n1
    if n1 == 0 or n0 == 0:
        return 0.0
    # assign average ranks to ties
    rank_sum_pos = 0.0
    i = 0
    while i < n:
        j = i
        while j + 1 < n and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j + 1) / 2.0
        for k in range(i, j + 1):
            if pairs[k][1] == 1:
                rank_sum_pos += avg_rank
        i = j + 1
    return (rank_sum_pos - n1 * (n1 + 1) / 2.0) / (n1 * n0)


def threshold_scan(labels, probs, thresholds=None) -> list[dict]:
    if thresholds is None:
        thresholds = [round(0.05 + 0.05 * i, 2) for i in range(19)]  # 0.05..0.95
    rows = []
    for t in thresholds:
        m = compute_metrics(labels, probs, t)
        rows.append({
            "threshold": round(float(t), 2),
            "precision": round(m["precision"], 6),
            "recall": round(m["recall"], 6),
            "f1": round(m["f1"], 6),
            "fpr": round(m["fpr"], 6),
            "fnr": round(m["fnr"], 6),
            "accuracy": round(m["accuracy"], 6),
            "tp": m["tp"], "fp": m["fp"], "tn": m["tn"], "fn": m["fn"],
        })
    return rows

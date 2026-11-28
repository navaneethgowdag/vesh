"""
Recommendation Model Evaluation Service (User/Session-Grouped Ranking & Regression).

Provides grounded evaluation metrics for real user feedback & candidate ranking:
- Group-level (per-user / per-session) NDCG@5, NDCG@10, Precision@K, Recall@K.
- Regression error metrics (MAE, RMSE) where numerical labels exist.
- Explicit event separation: `shown` impressions are NOT treated as positive
  training labels, and absent feedback is NOT treated as negative feedback.
- Pure offline evaluation helpers: never triggers automatic retraining on feedback.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
import numpy as np


# Grounded event relevance hierarchy (no response / unviewed stays None)
FEEDBACK_RELEVANCE: Dict[str, Optional[float]] = {
    "worn": 1.0,
    "edited_saved": 0.9,
    "saved": 0.85,
    "liked": 0.8,
    "shown": None,       # impression alone is NOT a positive training label
    "no_response": None, # absence of feedback is NOT negative feedback
    "skipped": 0.15,
    "rejected": 0.0,
}


def ndcg_at_k(y_true: Sequence[float], y_pred: Sequence[float], k: int = 10) -> float:
    """Compute NDCG@K for a single ranked candidate group."""
    if not y_true or len(y_true) != len(y_pred) or k <= 0:
        return 0.0
    truth = np.asarray(y_true, dtype=float)
    pred = np.asarray(y_pred, dtype=float)
    top_k = min(k, len(truth))
    order = np.argsort(pred)[::-1][:top_k]
    ideal = np.argsort(truth)[::-1][:top_k]
    discounts = np.log2(np.arange(2, top_k + 2))
    dcg = float(np.sum((2.0 ** truth[order] - 1.0) / discounts))
    idcg = float(np.sum((2.0 ** truth[ideal] - 1.0) / discounts))
    return round(dcg / idcg, 6) if idcg > 0 else 0.0


def precision_recall_at_k(
    y_true: Sequence[float],
    y_pred: Sequence[float],
    k: int = 5,
    positive_threshold: float = 0.5,
) -> Tuple[float, float]:
    """Compute Precision@K and Recall@K for a single ranked group."""
    if not y_true or len(y_true) != len(y_pred) or k <= 0:
        return 0.0, 0.0
    truth = np.asarray(y_true, dtype=float)
    pred = np.asarray(y_pred, dtype=float)
    top_k = min(k, len(truth))
    order = np.argsort(pred)[::-1][:top_k]
    total_positives = int(np.sum(truth >= positive_threshold))
    hits = int(np.sum(truth[order] >= positive_threshold))
    precision = round(hits / top_k, 6) if top_k > 0 else 0.0
    recall = round(hits / total_positives, 6) if total_positives > 0 else 0.0
    return precision, recall


def evaluate_grouped_ranking(records: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Evaluate candidate predictions grouped by `session_id` or `user_id` rather
    than reporting global NDCG across unrelated sessions.

    Expected record keys: `group_id` (or `session_id` / `user_id`), `y_pred`,
    and either `y_true` (float) or `event` (`worn`, `saved`, `liked`, `rejected`, etc.).
    Unlabeled (`shown` / `no_response`) records are excluded from supervised loss/ranking.
    """
    groups: Dict[str, List[Tuple[float, float]]] = {}
    all_true: List[float] = []
    all_pred: List[float] = []

    for rec in records:
        y_true = rec.get("y_true")
        if y_true is None and rec.get("event") is not None:
            y_true = FEEDBACK_RELEVANCE.get(str(rec["event"]).lower())
        if y_true is None:
            continue
        y_pred = rec.get("y_pred")
        if y_pred is None:
            continue
        gid = str(rec.get("group_id") or rec.get("session_id") or rec.get("user_id") or "default")
        yt, yp = float(y_true), float(y_pred)
        groups.setdefault(gid, []).append((yt, yp))
        all_true.append(yt)
        all_pred.append(yp)

    if not groups:
        return {
            "group_count": 0,
            "labeled_count": 0,
            "ndcg_at_5": 0.0,
            "ndcg_at_10": 0.0,
            "precision_at_5": 0.0,
            "recall_at_5": 0.0,
            "mae": 0.0,
            "rmse": 0.0,
        }

    ndcg5_list: List[float] = []
    ndcg10_list: List[float] = []
    p5_list: List[float] = []
    r5_list: List[float] = []

    for pairs in groups.values():
        gt = [p[0] for p in pairs]
        pr = [p[1] for p in pairs]
        ndcg5_list.append(ndcg_at_k(gt, pr, k=5))
        ndcg10_list.append(ndcg_at_k(gt, pr, k=10))
        p5, r5 = precision_recall_at_k(gt, pr, k=5)
        p5_list.append(p5)
        r5_list.append(r5)

    diffs = np.asarray(all_true) - np.asarray(all_pred)
    mae = float(np.mean(np.abs(diffs)))
    rmse = float(math.sqrt(np.mean(diffs ** 2)))

    return {
        "group_count": len(groups),
        "labeled_count": len(all_true),
        "ndcg_at_5": round(float(np.mean(ndcg5_list)), 6),
        "ndcg_at_10": round(float(np.mean(ndcg10_list)), 6),
        "precision_at_5": round(float(np.mean(p5_list)), 6),
        "recall_at_5": round(float(np.mean(r5_list)), 6),
        "mae": round(mae, 6),
        "rmse": round(rmse, 6),
    }


def split_train_val_test_by_group(
    records: Sequence[Dict[str, Any]],
    group_key: str = "user_id",
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> Dict[str, List[Dict[str, Any]]]:
    """Deterministic group-level split ensuring zero leakage of a user/session across splits."""
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    for r in records:
        gid = str(r.get(group_key) or "default")
        buckets.setdefault(gid, []).append(r)

    ordered_groups = sorted(buckets.keys())
    n = len(ordered_groups)
    t_end = int(n * train_ratio)
    v_end = t_end + int(n * val_ratio)

    train_groups = set(ordered_groups[:t_end])
    val_groups = set(ordered_groups[t_end:v_end])

    splits: Dict[str, List[Dict[str, Any]]] = {"train": [], "val": [], "test": []}
    for gid in ordered_groups:
        target = "train" if gid in train_groups else ("val" if gid in val_groups else "test")
        splits[target].extend(buckets[gid])
    return splits

"""Retrieval and calibration metrics. `recall_*`/`ndcg_any` replicate LongMemEval's eval_utils."""

from __future__ import annotations

import random
from collections.abc import Sequence

import numpy as np

KS = (1, 3, 5, 10, 30, 50)


def _dcg(rels: Sequence[float], k: int) -> float:
    r = np.asarray(rels, dtype=float)[:k]
    if not r.size:
        return 0.0
    return float(r[0] + np.sum(r[1:] / np.log2(np.arange(2, r.size + 1))))


def retrieval(ranked_ids: Sequence[str], all_ids: Sequence[str], k: int) -> dict[str, float]:
    gold = {i for i in all_ids if "answer" in i}
    top = set(ranked_ids[:k])
    rels = [1.0 if i in gold else 0.0 for i in ranked_ids]
    ideal = _dcg(sorted((1.0 if i in gold else 0.0 for i in all_ids), reverse=True), k)
    return {
        f"recall_any@{k}": float(any(g in top for g in gold)),
        f"recall_all@{k}": float(all(g in top for g in gold)),
        f"ndcg_any@{k}": _dcg(rels, k) / ideal if ideal else 0.0,
    }


def _strip_turn(i: str) -> str:
    return "_".join(i.split("_")[:-1])


def turn_to_session(ranked_ids: Sequence[str], all_ids: Sequence[str], k: int) -> dict[str, float]:
    """LongMemEval's evaluate_retrieval_turn2session: extend k until k distinct sessions appear."""
    sess_ranked = [_strip_turn(i) for i in ranked_ids]
    sess_all = [_strip_turn(i) for i in all_ids]
    eff = k
    while eff <= len(sess_ranked) and len(set(sess_ranked[:eff])) < k:
        eff += 1
    gold = {i for i in sess_all if "answer" in i}
    top = set(sess_ranked[:eff])
    rels = [1.0 if i in gold else 0.0 for i in sess_ranked]
    ideal = _dcg(sorted((1.0 if i in gold else 0.0 for i in sess_all), reverse=True), eff)
    return {
        f"recall_any@{k}": float(any(g in top for g in gold)),
        f"recall_all@{k}": float(all(g in top for g in gold)),
        f"ndcg_any@{k}": _dcg(rels, eff) / ideal if ideal else 0.0,
    }


def all_metrics(ranked_ids: Sequence[str], all_ids: Sequence[str], turn_level: bool) -> dict:
    out: dict[str, dict[str, float]] = {"turn": {}, "session": {}}
    for k in KS:
        if turn_level:
            out["turn"].update(retrieval(ranked_ids, all_ids, k))
            out["session"].update(turn_to_session(ranked_ids, all_ids, k))
        else:
            out["session"].update(retrieval(ranked_ids, all_ids, k))
    return out


def auroc(scores: Sequence[float], labels: Sequence[bool]) -> float:
    s = np.asarray(scores, dtype=float)
    y = np.asarray(labels, dtype=bool)
    pos, neg = s[y], s[~y]
    if not len(pos) or not len(neg):
        return float("nan")
    order = np.argsort(np.concatenate([pos, neg]), kind="mergesort")
    ranks = np.empty(len(order))
    ranks[order] = np.arange(1, len(order) + 1)
    allv = np.concatenate([pos, neg])
    for v in np.unique(allv):  # average ranks over ties
        m = allv == v
        ranks[m] = ranks[m].mean()
    return float((ranks[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def ece(probs: Sequence[float], labels: Sequence[bool], bins: int = 10) -> float:
    p = np.asarray(probs, dtype=float)
    y = np.asarray(labels, dtype=float)
    idx = np.minimum((p * bins).astype(int), bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            total += m.sum() * abs(p[m].mean() - y[m].mean())
    return float(total / len(p))


def brier(probs: Sequence[float], labels: Sequence[bool]) -> float:
    p = np.asarray(probs, dtype=float)
    return float(np.mean((p - np.asarray(labels, dtype=float)) ** 2))


def bootstrap_ci(values: Sequence[float], n: int = 2000, seed: int = 0) -> tuple[float, float]:
    rng = random.Random(seed)
    v = list(values)
    means = sorted(sum(rng.choices(v, k=len(v))) / len(v) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def paired_diff_ci(a: Sequence[float], b: Sequence[float], n: int = 2000, seed: int = 0):
    """Mean of a-b with a 95% paired bootstrap CI."""
    d = [x - y for x, y in zip(a, b, strict=True)]
    lo, hi = bootstrap_ci(d, n, seed)
    return sum(d) / len(d), lo, hi


def fit_isotonic(probs: Sequence[float], labels: Sequence[bool]):
    """Pool-adjacent-violators fit; returns a monotone map p -> calibrated p."""
    order = np.argsort(probs)
    x = np.asarray(probs, dtype=float)[order]
    y = np.asarray(labels, dtype=float)[order]
    blocks = [[y[i], 1.0, x[i], x[i]] for i in range(len(x))]  # mean, weight, xmin, xmax
    merged: list[list[float]] = []
    for b in blocks:
        merged.append(b)
        while len(merged) > 1 and merged[-2][0] > merged[-1][0]:
            m2, w2, lo2, hi2 = merged.pop()
            m1, w1, lo1, _ = merged.pop()
            merged.append([(m1 * w1 + m2 * w2) / (w1 + w2), w1 + w2, lo1, hi2])
    xs = np.array([(b[2] + b[3]) / 2 for b in merged])
    ys = np.array([b[0] for b in merged])

    def apply(p: Sequence[float]) -> np.ndarray:
        return np.interp(np.asarray(p, dtype=float), xs, ys)

    return apply

"""Trained need: re-rank the filter's top candidates with a model fit on hindsight evidence labels.

Features are ones any store has at read time (no question type, no benchmark-specific signal):
the filter's P and rank, how crowded the candidate's block and session are, lexical overlap and
BM25 rank, message length and position. Fit on BEAM dev, applied anywhere.

    uv run python -m memtech.dmm.rerank fit
    uv run python -m memtech.dmm.rerank apply results/dmm/locomo-turn-jev.jsonl --variant locomo
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from memtech.dmm import data, metrics
from memtech.dmm.run import RESULTS, blocks, load_rows

TOP = 100  # candidates re-ranked; the rest keep the filter's order below them
FEATURES = (
    "P",
    "gap_to_top",
    "rank_frac",
    "log_n_items",
    "msg_words",
    "pos_frac",
    "same_session_top1",
    "crowd_block",
    "crowd_session",
    "jaccard_q",
    "bm25_rank_frac",
)
MODEL = RESULTS / "reranker.json"
DEV = (("beam-100k", lambda qid: True), ("beam-1m:15", lambda qid: int(qid.split("-")[1]) <= 5))
_WORD = re.compile(r"\w+")


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def features(
    q: data.Question, s: dict[str, float], bm25: dict[str, float]
) -> list[tuple[str, list[float]]]:
    ranked = sorted(s, key=lambda i: -s[i])
    top_p = s[ranked[0]]
    by_id = {t.id: t for t in q.turns}
    block_of, session_members = {}, defaultdict(list)
    for _, ids in blocks(q):
        for i in ids:
            block_of[i] = ids
    for t in q.turns:
        session_members[t.session_id].append(t.id)
    bm_rank = {i: n for n, i in enumerate(sorted(bm25, key=lambda i: -bm25[i]))}
    qw, n = _words(q.question), len(ranked)
    out = []
    for r, i in enumerate(ranked[:TOP]):
        t = by_id[i]
        sess = session_members[t.session_id]
        w = _words(t.text)
        out.append(
            (
                i,
                [
                    s[i],
                    top_p - s[i],
                    r / n,
                    math.log(n),
                    math.log1p(len(t.text.split())),
                    sess.index(i) / max(1, len(sess) - 1),
                    float(t.session_id == by_id[ranked[0]].session_id),
                    sum(s[j] >= 0.5 for j in block_of[i] if j != i),
                    sum(s[j] >= 0.5 for j in sess if j != i),
                    len(qw & w) / max(1, len(qw | w)),
                    bm_rank.get(i, n) / n,
                ],
            )
        )
    return out


def _rows(variant: str, keep=lambda qid: True):
    qs = {q.qid: q for q in data.load(variant)}
    flat = {r["qid"]: r for r in load_rows(RESULTS / f"{variant}-turn-jev.jsonl")}
    bm = {r["qid"]: r["scores"] for r in load_rows(RESULTS / f"{variant}-turn-bm25-norm.jsonl")}
    for qid, r in flat.items():
        if keep(qid) and qid in bm:
            yield qs[qid], r, bm[qid]


def fit() -> Path:
    from sklearn.linear_model import LogisticRegression

    X, y = [], []
    for variant, keep in DEV:
        for q, r, bm in _rows(variant, keep):
            for i, f in features(q, r["scores"], bm):
                X.append(f)
                y.append(int(i.startswith("answer")))
    X = np.array(X)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    m = LogisticRegression(max_iter=3000).fit((X - mu) / sd, y)
    params = {
        "features": FEATURES,
        "mean": mu.tolist(),
        "std": sd.tolist(),
        "coef": m.coef_[0].tolist(),
        "intercept": float(m.intercept_[0]),
        "n_rows": len(y),
        "n_positive": int(sum(y)),
    }
    MODEL.write_text(json.dumps(params, indent=1))
    return MODEL


def apply(source: Path, variant: str) -> Path:
    p = json.loads(MODEL.read_text())
    mu, sd, w = np.array(p["mean"]), np.array(p["std"]), np.array(p["coef"])
    qs = {q.qid: q for q in data.load(variant)}
    bm = {r["qid"]: r["scores"] for r in load_rows(RESULTS / f"{variant}-turn-bm25-norm.jsonl")}
    out = source.with_name(f"{source.stem}--lr.jsonl")
    with out.open("w") as fh:
        for r in load_rows(source):
            q, s = qs[r["qid"]], r["scores"]
            feats = features(q, s, bm.get(r["qid"], {}))
            logits = ((np.array([f for _, f in feats]) - mu) / sd) @ w + p["intercept"]
            new = {i: v - 1 for i, v in s.items()}  # below every re-ranked candidate
            new.update(
                {i: 1 + 1 / (1 + math.exp(-z)) for (i, _), z in zip(feats, logits, strict=True)}
            )
            ranked = sorted(new, key=lambda i: -new[i])
            row = {**r, "scores": {i: round(v, 5) for i, v in new.items()}}
            row["metrics"] = metrics.all_metrics(ranked, list(new), True)
            fh.write(json.dumps(row) + "\n")
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fit")
    a_ = sub.add_parser("apply")
    a_.add_argument("source", type=Path)
    a_.add_argument("--variant", required=True)
    a = ap.parse_args(argv)
    print(fit() if a.cmd == "fit" else apply(a.source, a.variant))


if __name__ == "__main__":
    main()

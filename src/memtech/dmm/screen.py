"""Session screen: decide which sessions to open before walking their blocks.

Per session: the filter's score over the session's message openings (`--gran shead` runs) plus BM25
evidence (best message score and rank; an inverted index gives these without reading the store).
A logistic model fit on BEAM-1M dev combines them; no position or recency features, which on BEAM
encode where the benchmark put its evidence.

    uv run python -m memtech.dmm.screen fit
    uv run python -m memtech.dmm.screen eval --variant locomo
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Sequence

import numpy as np

from memtech.dmm import data, metrics, offline
from memtech.dmm.run import RESULTS, load_rows

MODEL = RESULTS / "screen.json"
FEATURES = ("P", "gap_to_top", "rank_frac", "bm25_max", "bm25_top3", "bm25_rank_frac", "log_len")


def features(
    q: data.Question, s: dict[str, float], bm25: dict[str, float]
) -> dict[str, list[float]]:
    by_session: dict[str, list[float]] = defaultdict(list)
    for t in q.turns:
        by_session[t.session_id].append(bm25.get(t.id, 0.0))
    top = max(max(v) for v in by_session.values()) or 1.0
    s_max, n = max(s.values()), len(s)
    s_rank = {k: i for i, k in enumerate(sorted(s, key=lambda k: -s[k]))}
    b_rank = {k: i for i, k in enumerate(sorted(by_session, key=lambda k: -max(by_session[k])))}
    out = {}
    for k in s:
        v = sorted(by_session[k], reverse=True)
        out[k] = [
            s[k],
            s_max - s[k],
            s_rank[k] / n,
            v[0] / top,
            float(np.mean(v[:3])) / top,
            b_rank[k] / n,
            float(np.log(len(v))),
        ]
    return out


def _questions(variant: str, keep=lambda qid: True, gran: str = "shead", lexical_first=0.0):
    """`gran` picks the session item run (shead = all openings, shead20 = the first 20).
    `lexical_first` > 0 keeps the filter score only for sessions whose BM25 evidence ranks in that
    top share and zeroes the rest, the BM25-first cascade."""
    qs = {q.qid: q for q in data.load(variant)}
    shead = {r["qid"]: r["scores"] for r in load_rows(RESULTS / f"{variant}-{gran}-jev.jsonl")}
    bm = {r["qid"]: r["scores"] for r in load_rows(RESULTS / f"{variant}-turn-bm25-norm.jsonl")}
    for qid, s in shead.items():
        q = qs[qid]
        if keep(qid) and q.scorable and q.qtype not in offline.AGGREGATION:
            if lexical_first:
                best: dict[str, float] = defaultdict(float)
                for t in q.turns:
                    best[t.session_id] = max(best[t.session_id], bm[qid].get(t.id, 0.0))
                ranked = sorted(best, key=lambda k: -best[k])
                keep_s = set(ranked[: max(1, round(lexical_first * len(ranked)))])
                s = {k: (v if k in keep_s else 0.0) for k, v in s.items()}
            yield q, features(q, s, bm[qid])


def fit(gran: str = "shead", lexical_first: float = 0.0, model=MODEL) -> str:
    from sklearn.linear_model import LogisticRegression

    X, y = [], []
    for q, f in _questions("beam-1m:15", lambda qid: offline.conv(qid) <= 5, gran, lexical_first):
        gold = {t.session_id for t in q.turns if t.gold}
        for k, v in f.items():
            X.append(v)
            y.append(int(k in gold))
    X = np.array(X)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    m = LogisticRegression(max_iter=3000).fit((X - mu) / sd, y)
    model.write_text(
        json.dumps(
            {
                "features": FEATURES,
                "mean": mu.tolist(),
                "std": sd.tolist(),
                "coef": m.coef_[0].tolist(),
                "intercept": float(m.intercept_[0]),
            },
            indent=1,
        )
    )
    return str(model)


def score(f: dict[str, list[float]], model=MODEL) -> dict[str, float]:
    p = json.loads(model.read_text())
    mu, sd, w = np.array(p["mean"]), np.array(p["std"]), np.array(p["coef"])
    keys = list(f)
    z = ((np.array([f[k] for k in keys]) - mu) / sd) @ w + p["intercept"]
    return dict(zip(keys, (1 / (1 + np.exp(-z))).tolist(), strict=True))


def evaluate(
    variant: str, keep=lambda qid: True, gran: str = "shead", lexical_first=0.0, model=MODEL
) -> str:
    lines = []
    for name, fn in (
        ("filter only", lambda f: {k: v[0] for k, v in f.items()}),
        ("BM25 only", lambda f: {k: v[3] for k, v in f.items()}),
        ("trained", lambda f: score(f, model)),
    ):
        ys, ps, rec = [], [], defaultdict(list)
        for q, f in _questions(variant, keep, gran, lexical_first):
            gold = {t.session_id for t in q.turns if t.gold}
            p = fn(f)
            ranked = sorted(p, key=lambda k: -p[k])
            for frac in (0.1, 0.2, 0.3):
                rec[frac].append(
                    len(gold & set(ranked[: max(1, round(frac * len(p)))])) / len(gold)
                )
            ys += [k in gold for k in p]
            ps += list(p.values())
        cells = " / ".join(f"{np.mean(rec[x]):.2f}" for x in (0.1, 0.2, 0.3))
        lines.append(
            f"{variant} {gran}{f' lexical-first {lexical_first}' if lexical_first else ''} {name}: "
            f"session AUROC {metrics.auroc(ps, ys):.3f}; recall opening 10/20/30% {cells}"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("fit", "eval"):
        sp = sub.add_parser(name)
        sp.add_argument("--variant", default="locomo")
        sp.add_argument("--gran", default="shead", help="shead | shead20")
        sp.add_argument("--lexical-first", type=float, default=0.0, help="BM25-first share")
        sp.add_argument("--heldout", action="store_true", help="BEAM-1M conversations 6-15 only")
    a = ap.parse_args(argv)
    model = (
        MODEL
        if (a.gran == "shead" and not a.lexical_first)
        else RESULTS / f"screen-{a.gran}-lf{a.lexical_first}.json"
    )
    if a.cmd == "fit":
        print(fit(a.gran, a.lexical_first, model))
    else:
        keep = (lambda qid: offline.conv(qid) > 5) if a.heldout else (lambda qid: True)
        print(evaluate(a.variant, keep, a.gran, a.lexical_first, model))


if __name__ == "__main__":
    main()

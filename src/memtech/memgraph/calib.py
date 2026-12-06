"""Per-level calibration of the filter's probabilities, and the cross-level consistency check.

Labels: a node is relevant to a question when it holds evidence (message: gold; block, session:
contains a gold message; thread: cites an evidence block; theme: a member thread does). Isotonic
fits on the dev conversations, ECE on held-out. A parent's relevance is the union of its
children's, so p(parent) should be ≥ max p(child) and near 1 − Π(1 − p(child)); the report shows
how far each level is from that.

    uv run --env-file .env python -m memtech.memgraph.calib fit --variant beam-1m:15
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import defaultdict
from collections.abc import Sequence

import numpy as np

from memtech.dmm import data, ledger, metrics, offline
from memtech.dmm.filter import SystemOne
from memtech.dmm.need import canon
from memtech.dmm.run import RESULTS

from . import build, items, walk
from .store import Graph

MODEL = RESULTS / "calibration.json"
LEVELS = ("message", "block", "session", "thread", "theme")


def labels(g: Graph, q: data.Question) -> dict[str, dict[int, bool]]:
    gold = {g.index[canon(t.id)] for t in q.turns if t.gold}
    block_of = g.parent_of()
    gold_blocks = {block_of[m] for m in gold}
    gold_sessions = {block_of[b] for b in gold_blocks}
    out: dict[str, dict[int, bool]] = {
        "message": {m: m in gold for m in g.of_kind("message")},
        "block": {b: b in gold_blocks for b in g.of_kind("block")},
        "session": {s: s in gold_sessions for s in g.of_kind("session")},
    }
    out["thread"] = {
        t: bool(set(g.children("provenance", [t])) & gold_blocks) for t in items.scored_threads(g)
    }
    out["theme"] = {
        th: any(out["thread"].get(t, False) for t in g.children("member", [th]))
        for th in g.of_kind("theme")
    }
    return out


async def collect(variant: str, client: SystemOne | None) -> dict[str, list[tuple]]:
    """(split, qid, node, p, label, parent) per level, from cached scores."""
    scorer = walk.Cached(variant)
    rows: dict[str, list[tuple]] = defaultdict(list)
    for g, qs in build.load_all(variant).values():
        parent = g.parent_of()
        for q in qs:
            if not q.scorable:
                continue
            split = "dev" if offline.conv(q.qid) <= 5 else "held-out"
            y = labels(g, q)
            gold_blocks = {parent[m] for m in g.of_kind("message") if y["message"][m]}
            for level in ("message", "block", "session", "thread"):
                try:
                    p = await scorer.score(g, q, level, list(y[level]))
                except walk.MissingScores:
                    continue
                for n, v in p.items():
                    rows[level].append((split, q.qid, n, v, y[level][n], parent.get(n)))
                    if level == "thread" and y[level][n]:
                        cited = len(set(g.children("provenance", [n])) & gold_blocks)
                        rows["thread_hits"].append((split, q.qid, n, v, True, cited))
            themes = g.of_kind("theme")
            if themes and client is not None:
                texts = {th: g.item[th] for th in themes}
                p, _ = await items.score_items(client, q, texts, ledger.RELEVANCE)
                for n, v in p.items():
                    rows["theme"].append((split, q.qid, n, v, y["theme"][n], None))
    return rows


def fit(variant: str, client: SystemOne | None) -> str:
    from sklearn.isotonic import IsotonicRegression

    rows = asyncio.run(collect(variant, client))
    head = (
        "level | n dev / held-out | ECE raw dev / held-out | ECE calibrated held-out | "
        "Brier raw / calibrated held-out | mean p / base rate held-out"
    )
    model, lines = {}, [head]
    lines.append(" | ".join("---" for _ in range(6)))
    for level in LEVELS:
        r = rows.get(level, [])
        dev = [(p, y) for s, _, _, p, y, _ in r if s == "dev"]
        held = [(p, y) for s, _, _, p, y, _ in r if s == "held-out"]
        if not dev:
            continue
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
        iso.fit([p for p, _ in dev], [float(y) for _, y in dev])
        model[level] = {"x": iso.X_thresholds_.tolist(), "y": iso.y_thresholds_.tolist()}
        ev = held or dev
        ps, ys = [p for p, _ in ev], [y for _, y in ev]
        cal = np.interp(ps, model[level]["x"], model[level]["y"]).tolist()
        ece_dev = metrics.ece([p for p, _ in dev], [y for _, y in dev])
        lines.append(
            f"{level} | {len(dev)} / {len(held)} | {ece_dev:.3f} / {metrics.ece(ps, ys):.3f} | "
            f"{metrics.ece(cal, ys):.3f} | {metrics.brier(ps, ys):.3f} / "
            f"{metrics.brier(cal, ys):.3f} | {np.mean(ps):.3f} / {np.mean(ys):.3f}"
        )
    hits = [n_blocks for s, _, _, _, y, n_blocks in rows.get("thread_hits", []) if s == "dev" and y]
    model["gate"] = {  # the calibrated value of the raw gate 0.3, per level
        level: float(np.interp(0.3, model[level]["x"], model[level]["y"])) for level in list(model)
    }
    model["thread_blocks_per_hit"] = float(np.mean(hits)) if hits else 1.0
    MODEL.write_text(json.dumps(model))
    lines.append(f"\nwritten {MODEL}")
    lines.append("\ncross-level consistency (held-out; parent p vs its children's):")
    lines.append(
        "parent level | n | mean p(parent) | mean max p(child) | mean 1 − Π(1 − p(child)) | "
        "share p(parent) < max child"
    )
    lines.append(" | ".join("---" for _ in range(6)))
    for parent_level, child_level in (("block", "message"), ("session", "block")):
        child_by_parent: dict[tuple, list[float]] = defaultdict(list)
        for s, qid, _n, p, _, par in rows[child_level]:
            if s == "held-out" and par is not None:
                child_by_parent[(qid, par)].append(p)
        pp, mx, un = [], [], []
        for s, qid, n, p, _, _ in rows[parent_level]:
            kids = child_by_parent.get((qid, n))
            if s == "held-out" and kids:
                pp.append(p)
                mx.append(max(kids))
                un.append(1 - float(np.prod([1 - k for k in kids])))
        if pp:
            below = np.mean([a < b for a, b in zip(pp, mx, strict=True)])
            lines.append(
                f"{parent_level} | {len(pp)} | {np.mean(pp):.3f} | {np.mean(mx):.3f} | "
                f"{np.mean(un):.3f} | {below:.2f}"
            )
    return "\n".join(lines)


def param(name: str, default: float) -> float:
    if not MODEL.exists():
        return default
    v = json.loads(MODEL.read_text()).get(name, default)
    return float(v) if not isinstance(v, dict) else default


def gate(level: str, raw_gate: float) -> float:
    """The calibrated value of a raw-scale gate for one level."""
    if not MODEL.exists():
        return raw_gate
    m = json.loads(MODEL.read_text()).get(level)
    return float(np.interp(raw_gate, m["x"], m["y"])) if m else raw_gate


def apply(level: str, p: dict) -> dict:
    """Map raw probabilities of one level through the fitted isotonic curve."""
    if not MODEL.exists():
        return p
    m = json.loads(MODEL.read_text()).get(level)
    if not m:
        return p
    keys = list(p)
    vals = np.interp([p[k] for k in keys], m["x"], m["y"])
    return dict(zip(keys, (float(v) for v in vals), strict=True))


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fit"])
    ap.add_argument("--variant", default="beam-1m:15")
    ap.add_argument("--no-themes", action="store_true")
    a = ap.parse_args(argv)
    client = None
    if not a.no_themes:
        client = SystemOne(
            "https://openrouter.ai/api", "typesafe/jev-1.13", "OPENROUTER_API", cache_salt="items"
        )
    print(fit(a.variant, client))


if __name__ == "__main__":
    main()

"""Structure of the thread ledger and reach of the block feeders, from existing runs (no spend).

`growth`: how thread count grows with blocks (slope 1 = linear, no hubs), hub sizes, and how
many evidence blocks any thread points at. `routes`: share of a question's evidence blocks
reached by each candidate feeder (BM25 top-k, trained session screen, block heads, flat message
P, scored threads) and how many blocks each opens.

    uv run python -m memtech.dmm.topics growth
    uv run python -m memtech.dmm.topics routes
"""

from __future__ import annotations

import argparse
import collections
from collections.abc import Sequence

import numpy as np

from memtech.dmm import data, offline, screen
from memtech.dmm.need import canon
from memtech.dmm.run import RESULTS, blocks, load_rows

VARIANT = "beam-1m:15"


def ledger_threads(variant: str, name: str = "ledger") -> dict[tuple[str, str], list[dict]]:
    out: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for r in load_rows(RESULTS / f"{name}-{variant}.jsonl"):
        out[(r["conv"], r["thread"])].append(r)
    return out


def block_map(q: data.Question) -> tuple[dict[str, str], dict[str, list[str]]]:
    """turn id -> block key; block key -> turn ids."""
    block_of, members = {}, {}
    for _, ids in blocks(q):
        key = canon(ids[0])
        members[key] = ids
        for i in ids:
            block_of[i] = key
    return block_of, members


def growth(variant: str = VARIANT, name: str = "ledger") -> str:
    th = ledger_threads(variant, name)
    qs = data.load(variant)
    conv_blocks: dict[str, dict[str, None]] = {}
    for q in qs:
        for _, ids in blocks(q):
            key = canon(ids[0])
            conv_blocks.setdefault(key.split("s")[0], {}).setdefault(key, None)
    lines = [
        "conv | blocks | threads | threads ≥3 facts | facts | "
        "threads at 25/50/75/100% of blocks | slope log T / log B"
    ]
    lines.append(" | ".join("---" for _ in range(7)))
    slopes = []
    for c in sorted(conv_blocks, key=lambda x: int(x[1:])):
        rows = [r for (cc, _), rs in th.items() if cc == c for r in rs]
        by_block = collections.defaultdict(set)
        for r in rows:
            by_block[r["block"]].add(r["thread"])
        seen: set[str] = set()
        curve = []
        for b in conv_blocks[c]:
            seen |= by_block[b]
            curve.append(len(seen))
        n = len(curve)
        slope = float(np.polyfit(np.log(np.arange(5, n + 1)), np.log(curve[4:]), 1)[0])
        slopes.append(slope)
        sizes = collections.Counter(r["thread"] for r in rows)
        marks = "/".join(str(curve[max(0, round(n * f) - 1)]) for f in (0.25, 0.5, 0.75, 1.0))
        big = sum(v >= 3 for v in sizes.values())
        lines.append(f"{c} | {n} | {len(sizes)} | {big} | {len(rows)} | {marks} | {slope:.2f}")
    sizes = np.sort(np.array([len(rs) for rs in th.values()]))
    top = sizes[-max(1, len(sizes) // 10) :].sum() / sizes.sum()
    lines.append(
        f"\nmean slope {np.mean(slopes):.2f}; facts per thread median {np.median(sizes):.0f}, "
        f"p90 {np.percentile(sizes, 90):.0f}, max {sizes.max()}; one-fact threads "
        f"{(sizes == 1).mean():.2f}; top 10% of threads hold {top:.2f} of facts"
    )
    prov_any: dict[str, set[str]] = collections.defaultdict(set)
    prov_big: dict[str, set[str]] = collections.defaultdict(set)
    for (c, _), rs in th.items():
        for r in rs:
            prov_any[c].add(r["block"])
            if len(rs) >= 3:
                prov_big[c].add(r["block"])
    cov: dict[tuple[str, str], list[float]] = collections.defaultdict(list)
    for q in qs:
        if not q.scorable:
            continue
        kind = "aggregation" if q.qtype in offline.AGGREGATION else "single-fact"
        c = canon(q.turns[0].id).split("s")[0]
        block_of, _ = block_map(q)
        gold = {block_of[t.id] for t in q.turns if t.gold}
        cov[(kind, "any thread")].append(len(gold & prov_any[c]) / len(gold))
        cov[(kind, "threads ≥3 facts")].append(len(gold & prov_big[c]) / len(gold))
    lines.append("\nevidence blocks some thread points at (upper bound for topic routing):")
    for (kind, which), v in sorted(cov.items()):
        lines.append(f"{kind}, {which}: {np.mean(v):.3f} (n={len(v)})")
    return "\n".join(lines)


def routes(variant: str = VARIANT) -> str:
    th = ledger_threads(variant)
    load = lambda name: {r["qid"]: r for r in load_rows(RESULTS / f"{variant}-{name}.jsonl")}  # noqa: E731
    ledger, bm, shead, route, flat = (
        load("ledger-jev"),
        load("turn-bm25-norm"),
        load("shead-jev"),
        load("route-h1"),
        load("turn-jev"),
    )
    res: dict[tuple[str, str], dict[str, list[float]]] = collections.defaultdict(
        lambda: collections.defaultdict(list)
    )
    for q in data.load(variant):
        if not q.scorable:
            continue
        kind = "aggregation" if q.qtype in offline.AGGREGATION else "single-fact"
        held = "held-out" if offline.conv(q.qid) > 5 else "dev"
        c = canon(q.turns[0].id).split("s")[0]
        block_of, members = block_map(q)
        gold = {block_of[t.id] for t in q.turns if t.gold}
        out = res[(kind, held)]

        def feeder(name: str, opened: set[str], gold=gold, out=out) -> None:
            out[f"{name}: coverage"].append(len(gold & opened) / len(gold))
            out[f"{name}: blocks opened"].append(len(opened))

        s = bm[q.qid]["scores"]
        ranked = sorted(s, key=lambda i: -s[i])
        for k in (20, 50):
            feeder(f"BM25 top{k} messages", {block_of[i] for i in ranked[:k]})
        p = screen.score(screen.features(q, shead[q.qid]["scores"], s))
        ranked_s = sorted(p, key=lambda k_: -p[k_])
        for frac in (0.2, 0.3):
            opened = {canon(x) for x in ranked_s[: max(1, round(frac * len(p)))]}
            feeder(f"screen {frac:.0%} sessions", {b for b in members if b.split("_")[0] in opened})
        pb = route[q.qid]["pb"]
        rb = sorted(pb, key=lambda b: -pb[b])
        for k in (8, 16):
            feeder(f"block heads top{k}", set(rb[:k]))
        sf = flat[q.qid]["scores"]
        rf = sorted(sf, key=lambda i: -sf[i])
        for k in (10, 30):
            feeder(f"flat top{k} messages", {block_of[i] for i in rf[:k]})
        if q.qid in ledger:
            st = ledger[q.qid]["scores"]
            rt = sorted(st, key=lambda t: -st[t])
            for k in (5, 10):
                opened = {r["block"] for t in rt[:k] for r in th[(c, t)]}
                feeder(f"topic top{k} threads", opened)
                feeder(f"topic top{k} ∪ BM25 top20", opened | {block_of[i] for i in ranked[:20]})
            out["threads with P ≥ 0.5"].append(sum(v >= 0.5 for v in st.values()))
        out["evidence blocks"].append(len(gold))
        out["blocks"].append(len(members))
    lines = []
    for key in sorted(res):
        lines.append(f"\n## {key[0]}, {key[1]} (n={len(res[key]['blocks'])})")
        for m, v in res[key].items():
            lines.append(f"{m}: {np.mean(v):.3f}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["growth", "routes"])
    ap.add_argument("--variant", default=VARIANT)
    ap.add_argument("--ledger", default="ledger", help="ledger file name prefix, e.g. ledger2")
    a = ap.parse_args(argv)
    print(growth(a.variant, a.ledger) if a.what == "growth" else routes(a.variant))


if __name__ == "__main__":
    main()

"""Multi-index over one ledger: the same facts indexed at several granularities at once
(merged groups, threads, hub segments), all scored in one batched request per question, and
compared at equal budget (evidence blocks reached at a fixed number of blocks opened) per level
and for the pooled index.

    uv run --env-file .env python -m memtech.memgraph.multi --ledger ledger-titles --only c1 c2
"""

from __future__ import annotations

import argparse
import asyncio
import time
from collections import defaultdict
from collections.abc import Sequence

from memtech.dmm import data, ledger, offline
from memtech.dmm.filter import SystemOne, _chunks, noul, query_block
from memtech.dmm.need import canon
from memtech.dmm.run import RESULTS, load_rows

SEGMENT = 10  # facts per hub segment
BUDGETS = (10, 20, 40)  # blocks opened


def levels(ledger_name: str, variant: str, conv: str) -> dict[str, dict[str, tuple[str, set]]]:
    """level -> item key -> (text, blocks cited)."""
    rows = [r for r in load_rows(RESULTS / f"{ledger_name}-{variant}.jsonl") if r["conv"] == conv]
    by_thread: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_thread[r["thread"]].append(r)
    out: dict[str, dict[str, tuple[str, set]]] = {"thread": {}, "segment": {}, "group": {}}
    for t, es in by_thread.items():
        if len(es) < ledger.MIN_FACTS:
            continue
        out["thread"][t] = (ledger.render(t, es, ledger.THREAD_CHARS), {e["block"] for e in es})
        for i in range(0, len(es), SEGMENT):
            seg = es[i : i + SEGMENT]
            key = f"{t} [{i // SEGMENT + 1}]"
            out["segment"][key] = (ledger.render(t, seg), {e["block"] for e in seg})
    gpath = RESULTS / f"{ledger_name}-k25-{variant}.jsonl"
    if gpath.exists():
        by_group: dict[str, list[dict]] = defaultdict(list)
        for r in load_rows(gpath):
            if r["conv"] == conv:
                by_group[r["thread"]].append(r)
        for gname, es in by_group.items():
            if len(es) >= ledger.MIN_FACTS:
                out["group"][gname] = (
                    ledger.render(gname, es, ledger.THREAD_CHARS),
                    {e["block"] for e in es},
                )
    return out


async def score_all(
    client: SystemOne, q: data.Question, texts: list[str]
) -> tuple[list[float], int, int, float]:
    out = [0.0] * len(texts)
    tokens = requests = 0
    t0 = time.perf_counter()

    async def call(chunk):
        nonlocal tokens, requests
        qs = {
            f"i{j}": {"type": "noul", "instructions": f"{texts[j]}\n\n{ledger.RELEVANCE}"}
            for j in chunk
        }
        answers, tok, _ = await client.ask(query_block(q), qs)
        tokens += tok
        requests += 1
        for j in chunk:
            out[j] = noul(answers[f"i{j}"])

    await asyncio.gather(*(call(c) for c in _chunks(texts, 300, 150_000)))
    return out, tokens, requests, time.perf_counter() - t0


def coverage_at(ranked: list[tuple[str, set]], gold: set, budget: int) -> float:
    opened: set = set()
    for _, blocks in ranked:
        if len(opened) >= budget:
            break
        opened |= blocks
    return len(opened & gold) / len(gold)


async def run(ledger_name: str, variant: str, only: Sequence[str], client: SystemOne) -> str:
    from memtech.memgraph import build

    res: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for conv, (g, qs) in build.load_all(variant, ledger_name).items():
        if only and conv not in only:
            continue
        lv = levels(ledger_name, variant, conv)
        keys = [(level, k) for level in lv for k in lv[level]]
        texts = [lv[level][k][0] for level, k in keys]
        block_of = g.parent_of()
        for q in qs:
            if not q.scorable:
                continue
            kind = "aggregation" if q.qtype in offline.AGGREGATION else "single-fact"
            gold = {
                g.ids[block_of[g.index[canon(t.id)]]].removeprefix("block:")
                for t in q.turns
                if t.gold
            }
            p, tokens, requests, secs = await score_all(client, q, texts)
            scored = [(keys[j], p[j]) for j in range(len(keys))]
            r = res[(kind, "pooled")]
            r["tokens"].append(tokens)
            r["requests"].append(requests)
            r["seconds"].append(secs)
            pooled = sorted(scored, key=lambda x: -x[1])
            blocks_of = {k: lv[k[0]][k[1]][1] for k in keys}
            for b_ in BUDGETS:
                r[f"cov@{b_}"].append(coverage_at([(k, blocks_of[k]) for k, _ in pooled], gold, b_))
            # pooled rules that weigh an item's yield: expected evidence blocks = P × blocks cited
            rules = (
                ("pooled P×blocks", lambda k, v, b=blocks_of: v * len(b[k])),
                ("pooled P×√blocks", lambda k, v, b=blocks_of: v * len(b[k]) ** 0.5),
                (
                    "pooled P≥0.5 by blocks, then P",
                    lambda k, v, b=blocks_of: (v >= 0.5) * len(b[k]) + v,
                ),
            )
            n_conf = sum(
                v >= 0.5 for _, v in scored
            )  # many confident items = an aggregation-shaped question
            alpha = min(1.0, n_conf / 10)
            rules += (
                (
                    "pooled P×blocks^α, α=min(1, confident/10)",
                    lambda k, v, b=blocks_of, a=alpha: v * len(b[k]) ** a,
                ),
            )
            # no exponent: each level gets a share of the block budget equal to its share of the
            # confidence mass, and spends it in its own probability order
            mass = {level: sum(v for (lv_, _), v in scored if lv_ == level) for level in lv}
            tot = sum(mass.values()) or 1.0
            rr = res[(kind, "pooled: level share ∝ confidence mass")]
            for b_ in BUDGETS:
                opened_all: set = set()
                for level in lv:
                    sub = [(k, v) for k, v in pooled if k[0] == level]
                    quota = b_ * mass[level] / tot
                    opened: set = set()
                    for k, _ in sub:
                        if len(opened) >= quota:
                            break
                        opened |= blocks_of[k]
                    opened_all |= opened
                rr[f"cov@{b_}"].append(len(opened_all & gold) / len(gold))
            for rule, f in rules:
                ranked = sorted(scored, key=lambda x: -f(*x))
                rr = res[(kind, rule)]
                for b_ in BUDGETS:
                    rr[f"cov@{b_}"].append(
                        coverage_at([(k, blocks_of[k]) for k, _ in ranked], gold, b_)
                    )
            for level in lv:
                sub = [(k, v) for k, v in pooled if k[0] == level]
                rl = res[(kind, level)]
                rl["items"].append(len(sub))
                rl["tokens"].append(sum(len(lv[level][k[1]][0]) // 4 + 8 for k, _ in sub))
                for b in BUDGETS:
                    rl[f"cov@{b}"].append(
                        coverage_at([(k, lv[k[0]][k[1]][1]) for k, _ in sub], gold, b)
                    )
    lines = [
        "kind | index | items / q | tokens / q | "
        + " | ".join(f"coverage @{b} blocks" for b in BUDGETS)
    ]
    lines.append(" | ".join("---" for _ in range(4 + len(BUDGETS))))
    for (kind, level), r in sorted(res.items()):
        n = len(r[f"cov@{BUDGETS[0]}"])
        items = f"{sum(r['items']) / n:.0f}" if r["items"] else "all"
        cells = " | ".join(f"{sum(r[f'cov@{b}']) / n:.3f}" for b in BUDGETS)
        extra = (
            f" ({sum(r['requests']) / n:.1f} req, {sum(r['seconds']) / n:.2f} s)"
            if r["requests"]
            else ""
        )
        tok = sum(r["tokens"]) / n / 1000
        lines.append(f"{kind} (n={n}) | {level} | {items} | {tok:.1f}k{extra} | {cells}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default="ledger-titles")
    ap.add_argument("--variant", default="beam-1m:15")
    ap.add_argument("--only", nargs="*", default=())
    ap.add_argument("--salt", default="items")
    a = ap.parse_args(argv)
    client = SystemOne(
        "https://openrouter.ai/api", "typesafe/jev-1.13", "OPENROUTER_API", cache_salt=a.salt
    )
    print(asyncio.run(run(a.ledger, a.variant, a.only, client)))


if __name__ == "__main__":
    main()

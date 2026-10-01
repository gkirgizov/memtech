"""Shape of a conversation's memory graph, measured alongside every experiment.

Size by kind; the topical degree distributions (facts per thread, blocks per thread, threads per
block, blocks no thread cites); hubs (threads with 10+ facts, share of facts held by the top tenth
of threads, Gini); connectivity of the block projection, where two blocks are adjacent when one
thread cites both (components, giant-component share, mean degree); the small-world factor
σ = (C/C_rand)/(L/L_rand) of that projection against an Erdős–Rényi reference (a projection of
cliques inflates C, so σ is read relative between ledgers, not absolutely); and the growth slope
of threads against blocks (1 = linear, no hubs form).

    uv run python -m memtech.memgraph.stats --variant beam-1m:15 --ledger ledger
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import defaultdict, deque
from collections.abc import Sequence

from memtech.dmm.run import RESULTS

from . import build
from .store import Graph, Thread

HUB = 10  # facts


def shape(g: Graph) -> dict:
    threads = g.of_kind("thread")
    blocks = g.of_kind("block")
    facts = {t: len(g.payload[t].facts) for t in threads if isinstance(g.payload[t], Thread)}
    prov = {t: set(g.children("provenance", [t])) for t in threads}
    cited: dict[int, set[int]] = defaultdict(set)
    for t, bs in prov.items():
        for b in bs:
            cited[b].add(t)
    out = {
        "messages": len(g.of_kind("message")),
        "blocks": len(blocks),
        "sessions": len(g.of_kind("session")),
        "threads": len(threads),
        "facts": sum(facts.values()),
        "threads_3plus": sum(v >= 3 for v in facts.values()),
        "hubs_10plus": sum(v >= HUB for v in facts.values()),
        "categories": None,  # no level above threads yet
        "rules_flagged": sum(p >= 0.5 for p in g.flags.get("rule", {}).values()),
    }
    sizes = sorted(facts.values())
    if sizes:
        top = sizes[-max(1, len(sizes) // 10) :]
        out["facts_top10pct_share"] = round(sum(top) / sum(sizes), 3)
        out["facts_per_thread_median"] = statistics.median(sizes)
        out["facts_per_thread_max"] = sizes[-1]
        out["one_fact_threads_share"] = round(sum(v == 1 for v in sizes) / len(sizes), 3)
        out["gini_facts"] = round(_gini(sizes), 3)
        out["blocks_per_thread_mean"] = round(statistics.mean(len(prov[t]) for t in threads), 2)
        out["blocks_per_thread_max"] = max(len(prov[t]) for t in threads)
    out["threads_per_block_mean"] = round(statistics.mean(len(cited.get(b, ())) for b in blocks), 2)
    out["orphan_blocks_share"] = round(sum(b not in cited for b in blocks) / len(blocks), 3)
    out["growth_slope"] = _growth_slope(g, blocks, prov)
    out.update(_projection(blocks, prov))
    return out


def _gini(values: Sequence[int]) -> float:
    xs = sorted(values)
    n, s = len(xs), sum(xs)
    if n == 0 or s == 0:
        return 0.0
    return sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(xs)) / (n * s)


def _growth_slope(g: Graph, blocks: list[int], prov: dict[int, set[int]]) -> float | None:
    """log(threads seen) against log(blocks seen), blocks in storage order."""
    first_block: dict[int, int] = {}
    for t, bs in prov.items():
        if bs:
            first_block[t] = min(bs)
    seen, curve = 0, []
    starts = defaultdict(int)
    for b in first_block.values():
        starts[b] += 1
    for b in sorted(blocks):
        seen += starts[b]
        curve.append(seen)
    pts = [(math.log(i + 1), math.log(c)) for i, c in enumerate(curve) if i >= 4 and c > 0]
    if len(pts) < 3:
        return None
    mx = statistics.mean(x for x, _ in pts)
    my = statistics.mean(y for _, y in pts)
    var = sum((x - mx) ** 2 for x, _ in pts)
    return round(sum((x - mx) * (y - my) for x, y in pts) / var, 2) if var else None


def _projection(blocks: list[int], prov: dict[int, set[int]]) -> dict:
    adj: dict[int, set[int]] = {b: set() for b in blocks}
    for bs in prov.values():
        for b in bs:
            adj[b] |= bs - {b}
    comps, seen = [], set()
    for b in blocks:
        if b in seen:
            continue
        comp, dq = {b}, deque([b])
        seen.add(b)
        while dq:
            x = dq.popleft()
            for y in adj[x]:
                if y not in seen:
                    seen.add(y)
                    comp.add(y)
                    dq.append(y)
        comps.append(comp)
    giant = max(comps, key=len)
    n, m = len(giant), sum(len(adj[b]) for b in giant) // 2
    out = {
        "components": len(comps),
        "giant_share": round(n / len(blocks), 3),
        "mean_degree": round(2 * m / n, 2) if n else 0.0,
    }
    if n < 3 or m == 0:
        return out
    cs = []
    for b in giant:
        nb = adj[b]
        if len(nb) < 2:
            continue
        links = sum(len(adj[x] & nb) for x in nb) // 2
        cs.append(links / (len(nb) * (len(nb) - 1) / 2))
    c = statistics.mean(cs) if cs else 0.0
    total, pairs = 0, 0
    for src in giant:
        dist = {src: 0}
        dq = deque([src])
        while dq:
            x = dq.popleft()
            for y in adj[x]:
                if y not in dist:
                    dist[y] = dist[x] + 1
                    dq.append(y)
        total += sum(dist.values())
        pairs += len(dist) - 1
    length = total / pairs if pairs else 0.0
    k = 2 * m / n
    c_rand, l_rand = k / n, (math.log(n) / math.log(k) if k > 1 else None)
    out.update({"clustering": round(c, 3), "path_length": round(length, 2)})
    if l_rand and c_rand and length:
        out["small_world_sigma"] = round((c / c_rand) / (length / l_rand), 2)
    return out


COLUMNS = (
    "blocks",
    "threads",
    "threads_3plus",
    "hubs_10plus",
    "one_fact_threads_share",
    "facts_top10pct_share",
    "gini_facts",
    "orphan_blocks_share",
    "growth_slope",
    "components",
    "giant_share",
    "mean_degree",
    "clustering",
    "path_length",
    "small_world_sigma",
)


def table(per_conv: dict[str, dict]) -> str:
    lines = ["conv | " + " | ".join(COLUMNS), " | ".join("---" for _ in range(len(COLUMNS) + 1))]
    for c, d in per_conv.items():
        lines.append(f"{c} | " + " | ".join(_fmt(d.get(k)) for k in COLUMNS))
    lines.append("pooled median | " + " | ".join(_fmt(_median(per_conv, k)) for k in COLUMNS))
    return "\n".join(lines)


def _median(per_conv: dict[str, dict], key: str):
    vals = [d[key] for d in per_conv.values() if d.get(key) is not None]
    return statistics.median(vals) if vals else None


def _fmt(v) -> str:
    if v is None:
        return "—"
    return f"{v:.2f}" if isinstance(v, float) else str(v)


def one_line(per_conv: dict[str, dict]) -> str:
    keys = ("threads", "hubs_10plus", "one_fact_threads_share", "growth_slope", "giant_share")
    cells = [f"{k} {_fmt(_median(per_conv, k))}" for k in keys]
    sigma = _median(per_conv, "small_world_sigma")
    cells.append(f"σ {_fmt(sigma)}")
    return "graph shape (median over conversations): " + ", ".join(cells)


def report(variant: str, ledger_name: str, only: Sequence[str] = ()) -> str:
    graphs = build.load_all(variant, ledger_name)
    per_conv = {c: shape(g) for c, (g, _) in graphs.items() if not only or c in only}
    path = RESULTS / f"graph-stats-{variant}-{ledger_name}.json"
    path.write_text(json.dumps(per_conv, indent=1))
    return table(per_conv) + f"\n\n{one_line(per_conv)}\nwritten {path}"


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="beam-1m:15")
    ap.add_argument("--ledger", default="ledger")
    ap.add_argument("--only", nargs="*", default=())
    a = ap.parse_args(argv)
    print(report(a.variant, a.ledger, a.only))


if __name__ == "__main__":
    main()

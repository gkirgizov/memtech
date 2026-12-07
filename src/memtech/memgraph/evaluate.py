"""Offline verdicts for the graph read path against the flat filter, from cached scores.

Coverage = share of a question's evidence messages in the context; "with threads" also counts
evidence whose block a shown thread's facts came from. Tokens are estimated from item lengths
with one estimator for every arm. Levels never scored for a question are reported as missing,
with what an online run would have to score; `--live` scores them with the filter and keeps
the results for later offline runs.

    uv run python -m memtech.memgraph.evaluate compare --variant beam-1m:15
    uv run python -m memtech.memgraph.evaluate compare --variant locomo --live --limit 300
    uv run python -m memtech.memgraph.evaluate qa --variant beam-1m:15 --config all --budget 16000
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from memtech.dmm import data, metrics, offline, qa
from memtech.dmm.filter import SystemOne
from memtech.dmm.need import canon
from memtech.dmm.run import RESULTS

from . import build, soft, stats, walk
from .store import Graph

CONFIGS: dict[str, walk.Config | soft.SoftConfig | None] = {
    "flat": None,
    "temporal": walk.Config(thread_k=None, lexical_k=None),
    "lexical": walk.Config(sessions=None, thread_k=None),
    "lexical50": walk.Config(sessions=None, thread_k=None, lexical_k=50),
    "temporal+lexical": walk.Config(thread_k=None),
    "threads+lexical": walk.Config(sessions=None),
    "all": walk.Config(),
    "all-themes3": walk.Config(theme_k=3),
    "all-themes5": walk.Config(theme_k=5),
    "soft": soft.SoftConfig(),
    "soft-raw": soft.SoftConfig(calibrated=False),
    "soft-raw-90k": soft.SoftConfig(calibrated=False, scan_budget=90000),  # long exchanges
    "soft-raw-blocks-by-p": soft.SoftConfig(calibrated=False, block_per_cost=False),
    "soft-raw-per-cost": soft.SoftConfig(
        calibrated=False, block_per_cost=True
    ),  # before 2026-12-07
    "soft-cal-context": soft.SoftConfig(calibrated_context=True),
    "soft-raw-openings": soft.SoftConfig(calibrated=False, session_gran="shead"),
    "soft-raw-budget": soft.SoftConfig(calibrated=False, adaptive=None),
    "soft-raw-mass0.7": soft.SoftConfig(calibrated=False, adaptive=0.7),
    "soft-60k-budget": soft.SoftConfig(calibrated=False, adaptive=None, scan_budget=60000),
    "soft-60k-adaptive": soft.SoftConfig(calibrated=False, adaptive=0.5, scan_budget=60000),
    "soft-100k-adaptive": soft.SoftConfig(calibrated=False, adaptive=0.5, scan_budget=100000),
    "soft-raw-allthreads": soft.SoftConfig(calibrated=False, thread_scan_cap=150),
    "soft-raw-allthreads-mass0.5": soft.SoftConfig(
        calibrated=False, thread_scan_cap=150, thread_mass=0.5
    ),
    "soft-raw-allthreads-share0.3": soft.SoftConfig(
        calibrated=False, thread_scan_cap=150, thread_share=0.3
    ),
    "soft-raw-allthreads-share0.5": soft.SoftConfig(
        calibrated=False, thread_scan_cap=150, thread_share=0.5
    ),
    "soft-raw-themes-only": soft.SoftConfig(calibrated=False, thread_scan_cap=0, thread_share=1.0),
    "soft-raw-floor0.15": soft.SoftConfig(calibrated=False, gate_floor=0.15),
    "soft-raw-floor0.1": soft.SoftConfig(calibrated=False, gate_floor=0.1),
    "soft-raw-lex50": soft.SoftConfig(calibrated=False, lexical_k=50),
    "soft-raw-sess0.3": soft.SoftConfig(
        calibrated=False, shares={"session": 0.45, "thread": 0.2, "block": 0.15, "message": 0.35}
    ),
    "soft-raw-first": soft.SoftConfig(calibrated=False, first_block=True),
    "soft-raw-rules2": soft.SoftConfig(calibrated=False, rules_flag="rule2"),
    "soft-60k-threads0.4": soft.SoftConfig(
        calibrated=False,
        adaptive=None,
        scan_budget=60000,
        shares={"session": 0.2, "thread": 0.4, "block": 0.1, "message": 0.3},
    ),
    "soft-20k": soft.SoftConfig(scan_budget=20000),
    "soft-no-themes": soft.SoftConfig(themes=False),
    "all-fixed-share": walk.Config(share_per_thread=None),
    "all-no-widen": walk.Config(widen=None),
}
SETS = {"dev": lambda c: c <= 5, "held-out": lambda c: c > 5}


def gold_nodes(g: Graph, q: data.Question) -> set[int]:
    return {g.index[canon(t.id)] for t in q.turns if t.gold}


async def flat(g: Graph, q: data.Question, scorer: walk.Scorer, cfg: walk.Config) -> walk.Result:
    res = walk.Result()
    msgs = g.of_kind("message")
    res.p_message = await scorer.score(g, q, "message", msgs)
    res.tokens = walk.est_tokens(g, "message", msgs)
    walk.assemble(g, q, res, cfg)
    return res


async def run_one(g, q, scorer, name: str, budget: int) -> walk.Result:
    cfg = CONFIGS[name]
    if cfg is None:
        return await flat(g, q, scorer, walk.Config(budget=budget))
    if isinstance(cfg, soft.SoftConfig):
        return await soft.recall(g, q, scorer, dataclasses.replace(cfg, budget=budget))
    return await walk.recall(g, q, scorer, dataclasses.replace(cfg, budget=budget))


def covered(g: Graph, q: data.Question, res: walk.Result) -> tuple[float, float]:
    gold = gold_nodes(g, q)
    shown = set(res.messages_shown) | set(res.rules_shown)
    by_thread = set(g.children("provenance", res.threads_shown))
    block_of = g.parent_of()
    with_threads = {m for m in gold if m in shown or block_of[m] in by_thread}
    return len(gold & shown) / len(gold), len(with_threads) / len(gold)


def fidelity(g: Graph, q: data.Question, res: walk.Result) -> float | None:
    """Share of the answer's key facts (numbers, names) present in the context text."""
    keys = offline.answer_keys(q)
    if not keys:
        return None
    text = walk.context_text(g, q, res).lower()
    return sum(k in text for k in keys) / len(keys)


def make_scorer(
    variant: str, live: bool, ledger_name: str = "ledger", session_gran: str = "shead"
) -> walk.Scorer:
    if not live:
        return walk.Cached(variant, ledger_name, session_gran)
    client = SystemOne("https://openrouter.ai/api", "typesafe/jev-1.13", "OPENROUTER_API")
    return walk.Hybrid(variant, client, ledger_name, session_gran)


async def compare(
    variant: str,
    configs: Sequence[str],
    budgets=(16000, 32000),
    live: bool = False,
    ledger_name: str = "ledger",
    limit: int | None = None,
    only: Sequence[str] = (),
    by_type: bool = False,
    session_gran: str = "stopics",
) -> str:
    scorer = make_scorer(variant, live, ledger_name, session_gran)
    graphs = build.load_all(variant, ledger_name)
    if only:
        graphs = {c: v for c, v in graphs.items() if c in only}
    rows: dict[tuple, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    missing: dict[str, int] = defaultdict(int)
    seen = 0
    for g, qs in graphs.values():
        for q in qs:
            if not q.scorable or (limit is not None and seen >= limit):
                continue
            seen += 1
            group = "aggregation" if q.qtype in offline.AGGREGATION else "single-fact"
            if by_type:
                group = q.qtype
            split = "dev" if SETS["dev"](offline.conv(q.qid)) else "held-out"
            per_cfg: dict[str, dict] = {}
            for name in configs:
                try:
                    out = {b: await run_one(g, q, scorer, name, b) for b in budgets}
                except walk.MissingScores as e:
                    missing[f"{name}: {e.level}"] += 1
                    continue
                per_cfg[name] = out
            if "flat" not in per_cfg:
                continue
            for name, out in per_cfg.items():
                r = rows[(split, group, name)]
                for b, res in out.items():
                    c, ct = covered(g, q, res)
                    r[f"cov{b // 1000}k"].append(c)
                    r[f"cov{b // 1000}k+threads"].append(ct)
                res = out[budgets[0]]
                r["fidelity"].append(fidelity(g, q, res))
                r["blocks"].append(len(res.blocks_opened))
                r["scored"].append(len(res.p_message))
                r["threads_scored"].append(len(res.p_thread))
                r["tokens"].append(res.tokens)
                r["empty"].append(float(res.empty))
                r["widened"].append(float(res.widened))
                r["qid"].append(q.qid)
    lines = [stats.one_line({c: stats.shape(g) for c, (g, _) in graphs.items()})]
    cols = [f"cov{b // 1000}k" for b in budgets] + [f"cov{budgets[0] // 1000}k+threads", "fidelity"]
    groups = sorted({k[1] for k in rows}) if by_type else ["single-fact", "aggregation"]
    for split in ("dev", "held-out"):
        for group in groups:
            ref = rows.get((split, group, "flat"))
            if not ref:
                continue
            lines.append(f"\n## {variant} {split}, {group}")
            tail = " | blocks | msgs scored | threads scored | tokens (×flat) | empty | widened"
            lines.append("config | n | " + " | ".join(cols) + tail)
            lines.append(" | ".join("---" for _ in range(len(cols) + 8)))
            ref_idx = {qid: i for i, qid in enumerate(ref["qid"])}
            for name in configs:
                r = rows.get((split, group, name))
                if not r:
                    continue
                shared = [i for i, qid in enumerate(r["qid"]) if qid in ref_idx]
                n = len(shared)
                cells = []
                for c in cols:
                    pairs = [(r[c][i], ref[c][ref_idx[r["qid"][i]]]) for i in shared]
                    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
                    if not pairs:
                        cells.append("—")
                        continue
                    v, rv = [a for a, _ in pairs], [b for _, b in pairs]
                    mean = sum(v) / len(v)
                    if name == "flat":
                        cells.append(f"{mean:.3f}")
                    else:
                        d, lo, hi = metrics.paired_diff_ci(v, rv)
                        cells.append(f"{mean:.3f} ({d:+.3f} [{lo:+.3f},{hi:+.3f}])")
                tok = sum(r["tokens"]) / len(r["tokens"])
                ftok = sum(ref["tokens"]) / len(ref["tokens"])
                cells += [
                    f"{sum(r['blocks']) / n:.1f}",
                    f"{sum(r['scored']) / n:.0f}",
                    f"{sum(r['threads_scored']) / n:.0f}",
                    f"{tok / 1000:.0f}k ({tok / ftok:.2f}×)",
                    f"{sum(r['empty']) / n:.2f}",
                    f"{sum(r['widened']) / n:.2f}",
                ]
                lines.append(f"{name} | {n} | " + " | ".join(cells))
    if missing:
        need = ", ".join(f"{k} {v}" for k, v in missing.items())
        lines.append(f"\nmissing scores (questions): {need}")
    if isinstance(scorer, walk.Hybrid):
        lines.append(f"\nlive filter: {scorer.live.tokens} tokens, {scorer.live.requests} requests")
    return "\n".join(lines)


async def qa_rows(
    variant: str,
    name: str,
    budget: int,
    live: bool = False,
    ledger_name: str = "ledger",
    qtypes: Sequence[str] = (),
    session_gran: str = "stopics",
    dates_hint: bool = False,
) -> Path:
    scorer = make_scorer(variant, live, ledger_name, session_gran)
    tag = f"--{'+'.join(sorted(qtypes))}" if qtypes else ""
    tag += "--dates" if dates_hint else ""
    out = RESULTS / "qa" / f"{variant}-graph-{name}{tag}--b{budget}.jsonl"
    assign = data.split(data.load(variant))
    n = 0
    with out.open("w") as fh:
        for g, qs in build.load_all(variant, ledger_name).values():
            for q in qs:
                if qtypes and q.qtype not in qtypes:
                    continue
                try:
                    res = await run_one(g, q, scorer, name, budget)
                except walk.MissingScores:
                    continue
                gold = gold_nodes(g, q)
                shown = set(res.messages_shown) | set(res.rules_shown)
                row = {
                    "qid": q.qid,
                    "qtype": q.qtype,
                    "abstention": q.abstention,
                    "split": assign[q.qid],
                    "question": q.question,
                    "answer": q.answer,
                    "n_evidence": len(gold),
                    "evidence_turns_in_context": len(gold & shown) / len(gold) if gold else None,
                    "walk": walk.summary(res),
                }
                if variant.startswith("locomo"):  # Jev-Mem's prompts, clean protocol (no category)
                    ctx = _locomo_context(g, q, res)
                    row.update(
                        prompt=_locomo_formatter().build_qa_prompt(ctx, q.question, category=None),
                        context_chars=len(ctx),
                        category=_locomo_category(q),
                        protocol="clean",
                    )
                else:
                    ctx = walk.context_text(g, q, res)
                    prompt = qa.PROMPT.format(ctx or "(none)", q.date, q.question)
                    if dates_hint:
                        prompt = prompt.replace(
                            "Answer (step by step):",
                            qa.DATES_HINT.strip() + "\nAnswer (step by step):",
                        )
                    row.update(
                        prompt=prompt,
                        context_chars=len(ctx),
                        rubric=list(q.rubric),
                    )
                fh.write(json.dumps(row) + "\n")
                n += 1
    print(f"{n} rows", file=sys.stderr)
    return out


def _locomo_context(g: Graph, q: data.Question, res: walk.Result) -> str:
    """Threads in full, then the shown turns in LoCoMo's own `Speaker: text` layout."""
    if res.empty:
        return ""
    qid_of = {canon(t.id): t.id for t in q.turns}
    parts = []
    if res.threads_shown:
        shown = "\n\n".join(walk.thread_text(g, t) for t in res.threads_shown)
        parts.append(f"### Topic threads (dated notes)\n{shown}")
    turns, _ = qa.locomo_context(q, [qid_of[g.ids[n]] for n in res.messages_shown], 10**9)
    parts.append(turns)
    return "\n\n".join(parts)


def _locomo_formatter():
    import sys

    sys.path.insert(0, str(qa.JEVMEM))
    from memory.answer_formatter import AnswerFormatter

    return AnswerFormatter()


def _locomo_category(q: data.Question) -> int:
    from memtech.dmm.locomo import CATEGORY

    return {v: k for k, v in CATEGORY.items()}[q.qtype]


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["compare", "qa"])
    ap.add_argument("--variant", default="beam-1m:15")
    ap.add_argument("--configs", nargs="+", default=list(CONFIGS))
    ap.add_argument("--config", default="all")
    ap.add_argument("--budget", type=int, default=16000)
    ap.add_argument("--live", action="store_true", help="score missing levels with the filter")
    ap.add_argument("--ledger", default="ledger", help="ledger file prefix, e.g. ledger2")
    ap.add_argument("--limit", type=int, help="first n scorable questions, for cost control")
    ap.add_argument("--only", nargs="*", default=(), help="conversation keys, e.g. c1 c6")
    ap.add_argument("--by-type", action="store_true", help="group by question type")
    ap.add_argument("--session-gran", default="stopics", help="session item rows: stopics | shead")
    ap.add_argument("--qtypes", nargs="*", default=(), help="qa: only these question types")
    ap.add_argument("--dates-hint", action="store_true", help="qa: ask for unambiguous dates")
    a = ap.parse_args(argv)
    if a.what == "compare":
        out = compare(
            a.variant,
            a.configs,
            live=a.live,
            ledger_name=a.ledger,
            limit=a.limit,
            only=a.only,
            by_type=a.by_type,
            session_gran=a.session_gran,
        )
    else:
        out = qa_rows(
            a.variant, a.config, a.budget, a.live, a.ledger, a.qtypes, a.session_gran, a.dates_hint
        )
    print(asyncio.run(out))


if __name__ == "__main__":
    main()

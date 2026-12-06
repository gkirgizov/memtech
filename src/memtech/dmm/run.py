"""Retrieval runs: score every item of every question, rank, write one JSONL row per question.

uv run python -m memtech.dmm.run bm25 --gran turn
uv run python -m memtech.dmm.run summary results/dmm/s-turn-*.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import statistics
import sys
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import httpx

from memtech.dmm import baselines, data, metrics

RESULTS = Path(__file__).resolve().parents[3] / "results" / "dmm"


@dataclass
class Scored:
    scores: list[float]
    is_prob: bool = False
    tokens: int = 0
    usd: float = 0.0
    requests: int = 0
    extra: dict = field(default_factory=dict)


Scorer = Callable[[data.Question, Sequence[data.Item]], Awaitable[Scored]]


BLOCK = 10  # messages per block; BEAM-1M sessions hold ~84 user messages
HEAD = 150  # chars of each message a block shows, so a block scan reads a fraction of the log
SESSION_HEAD = 60  # chars of each message a session item shows


def blocks(q: data.Question, k: int = BLOCK) -> list[tuple[data.Item, list[str]]]:
    """Consecutive windows of k user messages within a session -> (block item, turn ids)."""
    out, cur = [], []

    def flush():
        if not cur:
            return
        gold = any(t.gold for t in cur)
        first = cur[0].id.replace("answer", "x").replace("noans", "x")
        bid = f"{'answer' if gold else 'blk'}_{first}"
        text = "\n".join(f"- {t.text[:HEAD]}" for t in cur)
        out.append((data.Item(bid, cur[0].session_id, text, cur[0].date), [t.id for t in cur]))

    for t in q.turns:
        if cur and (t.session_id != cur[0].session_id or len(cur) == k):
            flush()
            cur = []
        cur.append(t)
    flush()
    return out


REPLY_HEAD = 600  # chars of the assistant reply an exchange item shows the filter
TURN_LEVEL = ("turn", "exchange", "xnote", "xnote2")  # one item per user message, ids unchanged
NOTE_KIND = {"xnote": "notes3", "xnote2": "notes4"}


@cache
def _exchange_notes(variant: str, kind: str) -> dict[str, str]:
    path = RESULTS / f"{kind}-{variant}-gemini-2.5-flash-lite.jsonl"
    return {r["id"]: r["note"] for r in load_rows(path)}


def items_of(q: data.Question, gran: str, variant: str = "") -> tuple[data.Item, ...]:
    if gran == "turn":
        return q.turns
    if gran == "exchange":
        head = "\n\n[The assistant replied:] "
        return tuple(
            dataclasses.replace(t, text=f"{t.text}{head}{t.reply[:REPLY_HEAD]}") for t in q.turns
        )
    if gran.startswith("shead"):  # shead = every message's opening; shead20 = the first 20 only
        by_session: dict[str, list[data.Item]] = {}
        for t in q.turns:
            by_session.setdefault(t.session_id, []).append(t)
        first = int(gran[5:]) if gran[5:] else None
        return tuple(
            data.Item(
                sid, sid, "\n".join(f"- {t.text[:SESSION_HEAD]}" for t in ts[:first]), ts[0].date
            )
            for sid, ts in by_session.items()
        )
    if gran in (
        "sfacts",
        "stopics",
        "stopics2",
    ):  # session items from the titles ledger: its facts / its topics
        from collections import defaultdict

        from memtech.dmm.need import canon  # need imports this module

        rows = load_rows(RESULTS / f"ledger-titles-{variant}.jsonl")
        by_block: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            by_block[r["block"]].append(r)
        by_session: dict[str, list[data.Item]] = {}
        for t in q.turns:
            by_session.setdefault(t.session_id, []).append(t)
        out = []
        for sid, ts in by_session.items():
            keys = {
                canon(ids[0]) for _, ids in blocks(q) if canon(ids[0]).split("_")[0] == canon(sid)
            }
            facts = [r for k in sorted(keys) for r in by_block.get(k, [])]
            if gran == "sfacts":
                text = "\n".join(f"- {r['fact']}" for r in facts)[:4000]
            elif gran == "stopics2":  # by prominence: most facts in this session first, with counts
                from collections import Counter

                counts = Counter(r["thread"] for r in facts)
                text = "Topics: " + "; ".join(f"{t} ({n})" for t, n in counts.most_common())[:2000]
            else:
                text = "Topics: " + "; ".join(dict.fromkeys(r["thread"] for r in facts))[:2000]
            out.append(data.Item(sid, sid, text, ts[0].date))
        return tuple(out)
    if gran in NOTE_KIND:
        from memtech.dmm.need import canon  # need imports this module

        notes = _exchange_notes(variant, NOTE_KIND[gran])
        return tuple(dataclasses.replace(t, text=notes[canon(t.id)]) for t in q.turns)
    if gran == "block":
        return tuple(b for b, _ in blocks(q))
    return q.sessions


def _done(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["qid"] for line in path.read_text().splitlines() if line}


async def run(
    name: str,
    scorer: Scorer,
    *,
    variant: str = "s",
    gran: str = "turn",
    qids: set[str] | None = None,
    concurrency: int = 8,
    out: Path | None = None,
) -> Path:
    qs = data.load(variant)
    assign = data.split(qs)
    out = out or RESULTS / f"{variant}-{gran}-{name}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    done = _done(out)
    todo = [q for q in qs if q.qid not in done and (qids is None or q.qid in qids)]
    sem = asyncio.Semaphore(concurrency)
    lock = asyncio.Lock()
    n_done = 0

    async def one(q: data.Question) -> None:
        nonlocal n_done
        items = items_of(q, gran, variant)
        async with sem:
            t0 = time.perf_counter()
            try:
                s = await scorer(q, items)
            except httpx.HTTPStatusError as e:  # retries exhausted; a resumed run retries it
                print(f"[{name}] skipped {q.qid}: {e.response.status_code}", file=sys.stderr)
                return
            ms = (time.perf_counter() - t0) * 1000
        order = sorted(range(len(items)), key=lambda i: -s.scores[i])
        ranked = [items[i].id for i in order]
        row = {
            "qid": q.qid,
            "qtype": q.qtype,
            "split": assign[q.qid],
            "scorable": q.scorable,
            "gran": gran,
            "is_prob": s.is_prob,
            "metrics": metrics.all_metrics(ranked, [it.id for it in items], gran in TURN_LEVEL),
            "scores": {items[i].id: round(s.scores[i], 5) for i in range(len(items))},
            "n_items": len(items),
            "tokens": s.tokens,
            "usd": s.usd,
            "requests": s.requests,
            "ms": round(ms, 1),
            **s.extra,
        }
        async with lock:
            with out.open("a") as f:
                f.write(json.dumps(row) + "\n")
            n_done += 1
            if n_done % 25 == 0 or n_done == len(todo):
                print(f"[{name}] {n_done}/{len(todo)}", file=sys.stderr, flush=True)

    await asyncio.gather(*(one(q) for q in todo))
    return out


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


HEADLINE = [
    ("turn", "recall_all@5"),
    ("turn", "ndcg_any@5"),
    ("turn", "recall_all@10"),
    ("session", "recall_all@5"),
    ("session", "recall_all@10"),
]


def summarize(paths: Sequence[Path], split: str | None = "test", ref: Path | None = None) -> str:
    ref_rows = {r["qid"]: r for r in load_rows(ref)} if ref else {}
    lines = []
    head = ["run", "n"] + [f"{g[0]}.{m}" for g, m in ((h[0], h[1]) for h in HEADLINE)]
    head += ["AUROC", "ECE", "tok/q", "$/q", "ms/q"]
    lines.append(" | ".join(head))
    lines.append(" | ".join("---" for _ in head))
    for p in paths:
        rows = [r for r in load_rows(p) if r["scorable"] and (split is None or r["split"] == split)]
        if not rows:
            continue
        gran = rows[0]["gran"]
        cells = [p.stem, str(len(rows))]
        for level, m in HEADLINE:
            if gran not in TURN_LEVEL and level == "turn":
                cells.append("—")
                continue
            vals = [r["metrics"][level][m] for r in rows]
            mean = sum(vals) / len(vals)
            lo, hi = metrics.bootstrap_ci(vals)
            cell = f"{mean:.3f} [{lo:.3f},{hi:.3f}]"
            if ref_rows and all(r["qid"] in ref_rows for r in rows):
                d, dlo, dhi = metrics.paired_diff_ci(
                    vals, [ref_rows[r["qid"]]["metrics"][level][m] for r in rows]
                )
                cell += f" Δ{d:+.3f}[{dlo:+.3f},{dhi:+.3f}]"
            cells.append(cell)
        if rows[0]["is_prob"]:
            ps, ys = [], []
            for r in rows:
                for i, sc in r["scores"].items():
                    ps.append(sc)
                    ys.append("answer" in i)
            cells += [f"{metrics.auroc(ps, ys):.3f}", f"{metrics.ece(ps, ys):.3f}"]
        else:
            cells += ["—", "—"]
        cells += [
            f"{statistics.mean(r['tokens'] for r in rows):.0f}",
            f"{statistics.mean(r['usd'] for r in rows):.5f}",
            f"{statistics.mean(r['ms'] for r in rows):.0f}",
        ]
        lines.append(" | ".join(cells))
    return "\n".join(lines)


def _bm25(fn):
    async def score(q: data.Question, items: Sequence[data.Item]) -> Scored:
        return Scored(fn(q.question, [it.text for it in items]))

    return score


async def _filter(a) -> None:
    from memtech.dmm.filter import SystemOne, scorer

    qs = data.load(a.variant)
    assign = data.split(qs)
    pool = [q.qid for q in qs if a.split == "all" or assign[q.qid] == a.split]
    qids = set(pool[: a.limit] if a.limit else pool)
    client = SystemOne(
        base_url=a.base_url,
        model=a.model,
        api_key_env=a.key_env or None,
        usd_per_mtok=a.usd_per_mtok,
        cache_salt=a.name if a.salt is None else a.salt,
    )
    try:
        out = await run(
            a.name,
            scorer(client, a.packing, a.max_n, a.max_chars, a.item_chars),
            variant=a.variant,
            gran=a.gran,
            qids=qids,
            concurrency=a.concurrency,
        )
    finally:
        await client.aclose()
    print(summarize([out], split=None))


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bm25")
    b.add_argument("--variant", default="s")
    b.add_argument(
        "--gran",
        default="turn",
        choices=[
            "turn",
            "session",
            "shead",
            "shead20",
            "sfacts",
            "stopics",
            "stopics2",
            "block",
            *TURN_LEVEL[1:],
        ],
    )
    b.add_argument("--tok", default="norm", choices=["paper", "norm"])
    f = sub.add_parser("filter", help="System One filter (Jev or a clone) over every item")
    f.add_argument("name", help="run name, e.g. jev-branches")
    f.add_argument("--base-url", default="https://api.typesafe.ai")
    f.add_argument("--model", default="jev-latest")
    f.add_argument("--key-env", default="TYPESAFE_API_KEY", help="'' for keyless local servers")
    f.add_argument("--usd-per-mtok", type=float, default=0.042)
    f.add_argument("--packing", default="branches", choices=["branches", "pairs", "pointer"])
    f.add_argument("--max-n", type=int, default=256, help="questions per request")
    f.add_argument("--max-chars", type=int, default=80_000, help="item text per request")
    f.add_argument("--item-chars", type=int, default=6000, help="truncate each item (head gist)")
    f.add_argument("--variant", default="s")
    f.add_argument(
        "--gran",
        default="turn",
        choices=[
            "turn",
            "session",
            "shead",
            "shead20",
            "sfacts",
            "stopics",
            "stopics2",
            "block",
            *TURN_LEVEL[1:],
        ],
    )
    f.add_argument("--split", default="all", help="dev | test | all")
    f.add_argument("--limit", type=int, help="first N questions of the chosen split")
    f.add_argument("--concurrency", type=int, default=4, help="questions in flight")
    f.add_argument("--salt", help="cache namespace; defaults to the run name")
    s = sub.add_parser("summary")
    s.add_argument("paths", nargs="+", type=Path)
    s.add_argument("--split", default="test", help="dev | test | all")
    s.add_argument("--ref", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "bm25":
        fn = baselines.bm25_paper if a.tok == "paper" else baselines.bm25_norm
        out = asyncio.run(run(f"bm25-{a.tok}", _bm25(fn), variant=a.variant, gran=a.gran))
        print(summarize([out], split=None))
    elif a.cmd == "filter":
        asyncio.run(_filter(a))
    else:
        print(summarize(a.paths, split=None if a.split == "all" else a.split, ref=a.ref))


if __name__ == "__main__":
    main()

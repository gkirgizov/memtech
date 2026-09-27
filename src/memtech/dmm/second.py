"""C: an evidence-conditioned second pass. The facts found first go into the state, so the filter
judges the next candidates as complements to them rather than against the bare question.

    uv run python -m memtech.dmm.second results/dmm/beam-100k-turn-jev.jsonl --variant beam-100k \
        --base-url https://openrouter.ai/api --model typesafe/jev-1.13 --key-env OPENROUTER_API
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx

from memtech.dmm import data, metrics
from memtech.dmm.filter import SystemOne, _chunks, item_block, noul, query_block
from memtech.dmm.run import RESULTS, load_rows

FOUND_CHARS = 1500  # Jev degrades with a large state
SECOND = (
    "Is this earlier message also needed to answer the user's question, together with the "
    "messages already found?"
)


def state_of(q: data.Question, found: Sequence[data.Item]) -> str:
    blocks = "\n\n".join(item_block(t, FOUND_CHARS) for t in found)
    return f"{query_block(q)}\n\nMessages already found that help answer it:\n\n{blocks}"


async def rescore(
    client: SystemOne,
    source: Path,
    variant: str,
    k: int,
    depth: int,
    concurrency: int,
    limit: int | None = None,
) -> Path:
    qs = {q.qid: q for q in data.load(variant)}
    out = RESULTS / f"{source.stem}--c{k}x{depth}.jsonl"
    done = {r["qid"] for r in load_rows(out)} if out.exists() else set()
    rows = [r for r in load_rows(source) if r["qid"] not in done][:limit]
    sem = asyncio.Semaphore(concurrency)

    async def one(r: dict) -> None:
        q = qs[r["qid"]]
        by_id = {t.id: t for t in q.turns}
        ranked = sorted(r["scores"], key=lambda i: -r["scores"][i])
        found, cands = ranked[:k], ranked[k:depth]
        texts = [f"{item_block(by_id[i])}\n\n{SECOND}" for i in cands]
        state = state_of(q, [by_id[i] for i in found])
        tokens = 0
        p2: dict[str, float] = {}
        async with sem:
            try:
                for chunk in _chunks(texts, 256, 80_000):
                    qs_ = {f"m{j}": {"type": "noul", "instructions": texts[j]} for j in chunk}
                    answers, tok, _ = await client.ask(state, qs_)
                    tokens += tok
                    p2.update({cands[j]: noul(answers[f"m{j}"]) for j in chunk})
            except httpx.HTTPStatusError as e:  # retries exhausted; a resumed run retries it
                print(f"[second] skipped {q.qid}: {e.response.status_code}", file=sys.stderr)
                return
        # Found items stay on top, second-pass items next, the unread tail keeps its order.
        scores = {i: s - 1 for i, s in r["scores"].items()}
        scores.update({i: 2 + r["scores"][i] for i in found})
        scores.update({i: 1 + p for i, p in p2.items()})
        new = sorted(scores, key=lambda i: -scores[i])
        row = {
            **r,
            "metrics": metrics.all_metrics(new, list(scores), True),
            "scores": {i: round(s, 5) for i, s in scores.items()},
            "tokens": r["tokens"] + tokens,
            "usd": r["usd"] + tokens * client.usd_per_mtok / 1e6,
            "second_tokens": tokens,
        }
        with out.open("a") as fh:
            fh.write(json.dumps(row) + "\n")

    await asyncio.gather(*(one(r) for r in rows))
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path, help="flat retrieval jsonl")
    ap.add_argument("--variant", required=True)
    ap.add_argument("-k", type=int, default=5, help="found items put in the state")
    ap.add_argument("--depth", type=int, default=100, help="rank up to which to rescore")
    ap.add_argument("--base-url", default="https://api.typesafe.ai")
    ap.add_argument("--model", default="jev-latest")
    ap.add_argument("--key-env", default="TYPESAFE_API_KEY")
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    client = SystemOne(a.base_url, a.model, a.key_env, cache_salt="second")
    print(asyncio.run(rescore(client, a.source, a.variant, a.k, a.depth, a.concurrency, a.limit)))


if __name__ == "__main__":
    main()

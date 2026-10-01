"""Storage-time attachment enforced by the store.

For each new block the index proposes candidate threads (BM25 over thread text, plus the threads
the previous block continued), the filter rates each "does this stretch continue the thread?",
and the writer appends dated facts to the attached threads, opening a new thread only for a topic
no candidate covers. The writer never sees the whole thread list, so the write cost is bounded and
attachment favours existing threads.

    uv run python -m memtech.memgraph.attach estimate beam-1m:15 --only c1 c6 c13
    uv run python -m memtech.memgraph.attach build beam-1m:15 --only c1 c6 c13 \
        --base-url https://openrouter.ai/api --model typesafe/jev-1.13 --key-env OPENROUTER_API
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

import httpx

from memtech.dmm import data, ledger
from memtech.dmm.filter import SystemOne, noul
from memtech.dmm.run import HEAD, RESULTS, load_rows
from memtech.dmm.tree import labelled

from .walk import BLOCK_LABEL

CANDIDATES = 20  # threads the lexical index proposes per block
MAX_ATTACH = 5
ATTACH_TAU = 0.5
CONTINUES = "Does this stretch of the user's conversation continue the topic of this thread?"
PROMPT = (
    "You keep a ledger of the topics in a long conversation between a user and their AI "
    "assistant.\n\nThreads this stretch continues (append to these):\n{attached}\n\n"
    "Other existing threads (reuse a title only when the topic is the same):\n{others}\n\n"
    "New messages ({date}):\n{messages}\n\n"
    "For each distinct topic, task, event, decision or number the user brings up, write one "
    "line: `<thread title> || <one short dated fact>`. Use the titles above whenever the topic "
    "belongs to one of those threads; make a new short title only for a topic none of them "
    "covers. Keep names, numbers, versions and dates. Output only these lines."
)
_WORD = re.compile(r"\w+")
USD_JEV = 0.042e-6
USD_WRITER = (0.10e-6, 0.40e-6)


def path(variant: str) -> Path:
    return RESULTS / f"ledger2-{variant}.jsonl"


def _lexical_candidates(threads: dict[str, list[dict]], query: str, k: int) -> list[str]:
    from rank_bm25 import BM25Okapi

    titles = list(threads)
    if not titles:
        return []
    docs = [
        _WORD.findall((t + " " + " ".join(e["fact"] for e in threads[t])).lower()) or [""]
        for t in titles
    ]
    scores = BM25Okapi(docs).get_scores(_WORD.findall(query.lower()))
    order = sorted(range(len(titles)), key=lambda i: -scores[i])
    return [titles[i] for i in order[:k] if scores[i] > 0]


def _writer_view(msgs: list[data.Item]) -> str:
    return "\n".join(
        f"User: {t.text[:2000]}\nAssistant: {t.reply[: ledger.REPLY_HEAD]}" for t in msgs
    )


def _heads(msgs: list[data.Item]) -> str:
    return labelled(BLOCK_LABEL, msgs[0].date, "\n".join(f"- {t.text[:HEAD]}" for t in msgs))


def _listing(threads: dict[str, list[dict]], titles: Sequence[str], facts: int) -> str:
    if not titles:
        return "(none)"
    return "\n".join(
        f"- {t}: " + "; ".join(e["fact"] for e in threads[t][-facts:]) if facts else f"- {t}"
        for t in titles
    )


async def build(
    variant: str,
    only: Sequence[str],
    filter_client: SystemOne | None,
    writer: tuple[str, str, str] | None,
    estimate: bool = False,
) -> str:
    out = path(variant)
    raw = out.with_name(f"{out.stem}-raw.jsonl")
    done = {r["conv"] for r in load_rows(out)} if out.exists() else set()
    cost = {"jev_tokens": 0, "writer_in": 0, "writer_out": 0, "blocks": 0}
    http = None
    if writer and not estimate:
        model, base_url, key_env = writer
        http = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {os.environ[key_env]}"},
            timeout=180,
        )

    async def write(prompt: str) -> str:
        assert http is not None and writer is not None
        body = {
            "model": writer[0],
            "temperature": 0,
            "max_tokens": 800,
            "messages": [{"role": "user", "content": prompt}],
        }
        for attempt in range(6):
            try:
                resp = await http.post("/chat/completions", json=body)
            except httpx.TransportError:
                if attempt == 5:
                    raise
                await asyncio.sleep(2**attempt)
                continue
            if resp.status_code in (429, 500, 502, 503, 520, 529) and attempt < 5:
                await asyncio.sleep(2**attempt)
                continue
            resp.raise_for_status()
            break
        d = resp.json()
        cost["writer_in"] += d["usage"]["prompt_tokens"]
        cost["writer_out"] += d["usage"]["completion_tokens"]
        return d["choices"][0]["message"]["content"]

    async def rate(
        state: str, threads: dict[str, list[dict]], titles: list[str]
    ) -> dict[str, float]:
        texts = [
            f"{ledger.render(t, threads[t], ledger.THREAD_CHARS)}\n\n{CONTINUES}" for t in titles
        ]
        cost["jev_tokens"] += (len(state) + sum(map(len, texts))) // 4 + 8 * len(texts)
        if estimate or not titles:
            return dict.fromkeys(titles, 0.0)
        assert filter_client is not None
        qs = {f"t{i}": {"type": "noul", "instructions": x} for i, x in enumerate(texts)}
        answers, _, _ = await filter_client.ask(state, qs)
        return {t: noul(answers[f"t{i}"]) for i, t in enumerate(titles)}

    async def one(conv: str, bs: list[tuple[str, list[data.Item]]]) -> None:
        threads: dict[str, list[dict]] = defaultdict(list)
        previous: list[str] = []
        rows, seen = [], set()
        proxy = existing.get(conv, []) if estimate else []
        for key, msgs in bs:
            cost["blocks"] += 1
            view = _writer_view(msgs)
            if estimate:  # the earlier ledger's threads up to this block stand in for the pool
                threads = defaultdict(list)
                for r in proxy:
                    if seen_blocks[conv].get(r["block"], 10**9) < seen_blocks[conv][key]:
                        threads[r["thread"]].append(r)
            cands = list(dict.fromkeys(previous + _lexical_candidates(threads, view, CANDIDATES)))
            p = await rate(_heads(msgs), threads, cands)
            attached = [t for t in sorted(cands, key=lambda t: -p[t]) if p[t] >= ATTACH_TAU]
            attached = attached[:MAX_ATTACH]
            others = [t for t in cands if t not in attached]
            prompt = PROMPT.format(
                attached=_listing(threads, attached, 3),
                others=_listing(threads, others, 0),
                date=msgs[0].date,
                messages=view,
            )
            cost["writer_in"] += len(prompt) // 4
            cost["writer_out"] += 250
            if estimate:
                previous = cands[:MAX_ATTACH]
                continue
            reply = await write(prompt)
            with raw.open(
                "a"
            ) as fh:  # raw replies, so a block that yields nothing can be diagnosed
                fh.write(json.dumps({"conv": conv, "block": key, "reply": reply}) + "\n")
            previous = []
            for line in reply.splitlines():
                title, sep, fact = line.strip().strip("`").partition("||")
                title, fact = title.strip(" -*"), fact.strip()
                if not sep or not title or len(re.findall(r"[a-z]{3,}", fact)) < 3:
                    continue
                if (title, fact) in seen:
                    continue
                seen.add((title, fact))
                row = {
                    "conv": conv,
                    "thread": title,
                    "date": msgs[0].date,
                    "fact": fact,
                    "block": key,
                }
                threads[title].append(row)
                rows.append(row)
                if title not in previous:
                    previous.append(title)
        if not estimate:
            with out.open("a") as fh:
                fh.writelines(json.dumps(r) + "\n" for r in rows)
        print(f"[attach] {conv}: {len(threads)} threads, {len(rows)} facts", file=sys.stderr)

    convs = ledger.conversations(variant)
    existing: dict[str, list[dict]] = defaultdict(list)
    if estimate and ledger.path(variant).exists():
        for r in load_rows(ledger.path(variant)):
            existing[r["conv"]].append(r)
    seen_blocks = {c: {k: i for i, (k, _) in enumerate(bs)} for c, bs in convs.items()}
    todo = {c: bs for c, bs in convs.items() if c not in done and (not only or c in only)}
    await asyncio.gather(*(one(c, bs) for c, bs in todo.items()))
    if http is not None:
        await http.aclose()
    usd = cost["jev_tokens"] * USD_JEV + cost["writer_in"] * USD_WRITER[0]
    usd += cost["writer_out"] * USD_WRITER[1]
    return f"{out if not estimate else 'estimate'}: {cost}, ≈ ${usd:.2f}"


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["estimate", "build"])
    ap.add_argument("variant")
    ap.add_argument("--only", nargs="*", default=())
    ap.add_argument("--writer", default="google/gemini-2.5-flash-lite")
    ap.add_argument("--writer-url", default="https://openrouter.ai/api/v1")
    ap.add_argument("--base-url", default="https://openrouter.ai/api")
    ap.add_argument("--model", default="typesafe/jev-1.13")
    ap.add_argument("--key-env", default="OPENROUTER_API")
    a = ap.parse_args(argv)
    if a.cmd == "estimate":
        print(asyncio.run(build(a.variant, a.only, None, None, estimate=True)))
        return
    client = SystemOne(a.base_url, a.model, a.key_env, cache_salt="attach")
    writer = (a.writer, a.writer_url, a.key_env)
    print(asyncio.run(build(a.variant, a.only, client, writer)))


if __name__ == "__main__":
    main()

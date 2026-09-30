"""Thread ledger: running dated notes per topic, written at storage time, never truncated.

Blocks of a conversation are read in order; for each, an LLM appends one-line dated facts to named
threads, reusing a thread's title when its topic continues. At read time the filter scores whole
threads and the answerer sees the best threads in full, then the best raw messages. Aimed at
aggregation questions (event ordering, summarization), whose evidence spans most of a history.

    uv run python -m memtech.dmm.ledger build beam-1m:15
    uv run python -m memtech.dmm.ledger score beam-1m:15 --base-url https://openrouter.ai/api \
        --model typesafe/jev-1.13 --key-env OPENROUTER_API
    uv run python -m memtech.dmm.ledger qa beam-1m:15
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

from memtech.dmm import data, offline, qa
from memtech.dmm.filter import SystemOne, _chunks, noul, query_block
from memtech.dmm.need import canon
from memtech.dmm.run import RESULTS, blocks, load_rows

REPLY_HEAD = 300  # of each assistant reply the ledger writer sees
THREAD_CHARS = 1500  # of a thread the filter reads: its title, first entries and latest entries
MIN_FACTS = 3  # thinner threads are left to the raw messages; scoring them costs a flat pass
PROMPT = (
    "You keep a ledger of the topics in a long conversation between a user and their AI assistant. "
    "Existing threads:\n{threads}\n\nNew messages ({date}):\n{messages}\n\n"
    "For each distinct topic, task, event, decision or number the user brings up in the new "
    "messages, write one line: `<thread title> || <one short dated fact>`. Reuse an existing "
    "thread title when the topic continues; otherwise make a new short title. Keep names, numbers, "
    "versions and dates. Output only these lines."
)
RELEVANCE = (
    "Does this thread of the user's past conversations contain information needed to answer the "
    "user's question?"
)


def path(variant: str) -> Path:
    return RESULTS / f"ledger-{variant}.jsonl"


def conversations(variant: str) -> dict[str, list[tuple[str, list[data.Item]]]]:
    """conversation key -> blocks in time order as (block key, messages)."""
    out: dict[str, dict[str, list[data.Item]]] = defaultdict(dict)
    for q in data.load(variant):
        by_id = {t.id: t for t in q.turns}
        for _, ids in blocks(q):
            key = canon(ids[0])
            out[key.split("s")[0]].setdefault(key, [by_id[i] for i in ids])
    return {c: list(bs.items()) for c, bs in out.items()}


async def build(
    variant: str, model: str, base_url: str, key_env: str, only: Sequence[str] = ()
) -> str:
    out = path(variant)
    done = {r["conv"] for r in load_rows(out)} if out.exists() else set()
    headers = {"Authorization": f"Bearer {os.environ[key_env]}"}
    usage = {"in": 0, "out": 0}

    async with httpx.AsyncClient(base_url=base_url, headers=headers, timeout=180) as http:

        async def call(prompt: str) -> str:
            body = {
                "model": model,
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
            usage["in"] += d["usage"]["prompt_tokens"]
            usage["out"] += d["usage"]["completion_tokens"]
            return d["choices"][0]["message"]["content"]

        async def one(conv: str, bs: list[tuple[str, list[data.Item]]]) -> None:
            titles: list[str] = []
            rows, seen = [], set()
            for key, msgs in bs:  # sequential: each block sees the threads so far
                lines = "\n".join(
                    f"User: {t.text[:2000]}\nAssistant: {t.reply[:REPLY_HEAD]}" for t in msgs
                )
                listing = "\n".join(f"- {x}" for x in titles) or "(none yet)"
                reply = await call(
                    PROMPT.format(threads=listing, date=msgs[0].date, messages=lines)
                )
                for line in reply.splitlines():
                    title, sep, fact = line.strip().strip("`").partition("||")
                    title, fact = title.strip(" -*"), fact.strip()
                    # flash-lite sometimes loops one line, or emits a bare date as the fact
                    if not sep or not title or len(re.findall(r"[a-z]{3,}", fact)) < 3:
                        continue
                    if (title, fact) in seen:
                        continue
                    seen.add((title, fact))
                    if title not in titles:
                        titles.append(title)
                    rows.append(
                        {
                            "conv": conv,
                            "thread": title,
                            "date": msgs[0].date,
                            "fact": fact,
                            "block": key,
                        }
                    )
            with out.open("a") as fh:
                fh.writelines(json.dumps(r) + "\n" for r in rows)
            print(
                f"[ledger] {conv}: {len(titles)} threads, {len(rows)} facts",
                file=sys.stderr,
                flush=True,
            )

        convs = conversations(variant)
        todo = {c: bs for c, bs in convs.items() if c not in done and (not only or c in only)}
        await asyncio.gather(*(one(c, bs) for c, bs in todo.items()))
    return f"{out} ({usage['in']} in / {usage['out']} out tokens)"


def threads(variant: str) -> dict[str, dict[str, list[dict]]]:
    """conversation -> thread title -> entries in time order."""
    out: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in load_rows(path(variant)):
        out[r["conv"]][r["thread"]].append(r)
    return out


def render(title: str, entries: list[dict], cap: int | None = None) -> str:
    lines = [f"{e['date']}: {e['fact']}" for e in entries]
    text = f"Thread: {title}\n" + "\n".join(lines)
    if cap and len(text) > cap:  # keep the start and the latest entries
        head, tail = text[: cap // 3], text[-(2 * cap) // 3 :]
        text = f"{head}\n[…]\n{tail}"
    return text


async def score(client: SystemOne, variant: str, keep, concurrency: int) -> Path:
    th = threads(variant)
    out = RESULTS / f"{variant}-ledger-jev.jsonl"
    done = {r["qid"] for r in load_rows(out)} if out.exists() else set()
    sem = asyncio.Semaphore(concurrency)

    async def one(q: data.Question) -> None:
        conv = canon(q.turns[0].id).split("s")[0]
        titles = [t for t, entries in th[conv].items() if len(entries) >= MIN_FACTS]
        texts = [f"{render(t, th[conv][t], THREAD_CHARS)}\n\n{RELEVANCE}" for t in titles]
        p, tokens = {}, 0
        async with sem:
            for chunk in _chunks(texts, 256, 80_000):
                qs_ = {f"t{j}": {"type": "noul", "instructions": texts[j]} for j in chunk}
                answers, tok, _ = await client.ask(query_block(q), qs_)
                tokens += tok
                p.update({titles[j]: noul(answers[f"t{j}"]) for j in chunk})
        with out.open("a") as fh:
            fh.write(json.dumps({"qid": q.qid, "scores": p, "tokens": tokens}) + "\n")

    qs = [q for q in data.load(variant) if keep(q) and q.qid not in done]
    await asyncio.gather(*(one(q) for q in qs))
    return out


def build_qa(variant: str, budget: int, ledger_share: float, keep) -> Path:
    th = threads(variant)
    lp = {r["qid"]: r["scores"] for r in load_rows(RESULTS / f"{variant}-ledger-jev.jsonl")}
    flat = {r["qid"]: r["scores"] for r in load_rows(RESULTS / f"{variant}-turn-jev.jsonl")}
    out = RESULTS / "qa" / f"{variant}-turn-jev--ledger{int(ledger_share * 100)}--b{budget}.jsonl"
    with out.open("w") as fh:
        for q in data.load(variant):
            if not keep(q) or q.qid not in lp:
                continue
            conv = canon(q.turns[0].id).split("s")[0]
            chosen, size = [], 0
            for t in sorted(lp[q.qid], key=lambda t: -lp[q.qid][t]):
                text = render(t, th[conv][t])
                if size + len(text) > budget * ledger_share:
                    continue
                chosen.append(t)
                size += len(text) + 2
            s = flat[q.qid]
            raw, used = qa.context(q, sorted(s, key=lambda i: -s[i]), budget - size)
            covered = {e["block"] for t in chosen for e in th[conv][t]}
            shown = "\n\n".join(render(t, th[conv][t]) for t in chosen)
            ctx = "\n### Topic threads (dated notes)\n" + shown + "\n" + raw
            gold = {t.id for t in q.turns if t.gold}
            block_of = {i: canon(ids[0]) for _, ids in blocks(q) for i in ids}
            got = {i for i in gold if i in set(used) or block_of[i] in covered}
            fh.write(
                json.dumps(
                    {
                        "qid": q.qid,
                        "qtype": q.qtype,
                        "abstention": q.abstention,
                        "split": "all",
                        "question": q.question,
                        "answer": q.answer,
                        "prompt": qa.PROMPT.format(ctx, q.date, q.question),
                        "context_chars": len(ctx),
                        "evidence_turns_in_context": len(got) / len(gold) if gold else None,
                        "n_evidence": len(gold),
                        "rubric": list(q.rubric),
                    }
                )
                + "\n"
            )
    return out


def aggregation(q: data.Question) -> bool:
    return q.qtype in offline.AGGREGATION


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("variant")
    b.add_argument("--model", default="google/gemini-2.5-flash-lite")
    b.add_argument("--base-url", default="https://openrouter.ai/api/v1")
    b.add_argument("--key-env", default="OPENROUTER_API")
    b.add_argument("--only", nargs="*", default=(), help="conversation keys, e.g. c1")
    s = sub.add_parser("score")
    s.add_argument("variant")
    s.add_argument("--base-url", default="https://api.typesafe.ai")
    s.add_argument("--model", default="jev-latest")
    s.add_argument("--key-env", default="TYPESAFE_API_KEY")
    s.add_argument("--concurrency", type=int, default=8)
    s.add_argument("--all-types", action="store_true", help="single-fact questions too")
    q = sub.add_parser("qa")
    q.add_argument("variant")
    q.add_argument("--budget", type=int, default=16000)
    q.add_argument("--ledger-share", type=float, default=0.75)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(asyncio.run(build(a.variant, a.model, a.base_url, a.key_env, a.only)))
    elif a.cmd == "score":
        client = SystemOne(a.base_url, a.model, a.key_env, cache_salt="ledger")
        keep = (lambda q: q.scorable) if a.all_types else aggregation
        print(asyncio.run(score(client, a.variant, keep, a.concurrency)))
    else:
        print(build_qa(a.variant, a.budget, a.ledger_share, aggregation))


if __name__ == "__main__":
    main()

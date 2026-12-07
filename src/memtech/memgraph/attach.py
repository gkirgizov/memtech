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
FACT_CANDIDATES = 3  # threads a new fact is compared with when attached after extraction
CONTINUES = "Does this stretch of the user's conversation continue the topic of this thread?"
BELONGS = "Does this new fact belong in this thread?"
MODES = (
    "enforced",
    "titles",
    "blind",
    "themes",
    "free",
)  # free = the v1 ledger prompt, all titles listed
BLIND_PROMPT = (
    "You keep a ledger of the topics in a long conversation between a user and their AI "
    "assistant.{tags}\n\nNew messages ({date}):\n{messages}\n\n"
    "For each distinct topic, task, event, decision or number the user brings up, write one "
    "line: `<thread title> || <one short dated fact>`. Give each fact a short topic title of your "
    "own. Keep names, numbers, versions and dates. Output only these lines."
)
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


def path(variant: str, mode: str = "enforced") -> Path:
    name = "ledger2" if mode == "enforced" else f"ledger-{mode}"
    return RESULTS / f"{name}-{variant}.jsonl"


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
        f"User: {t.text[:2000]}\nAssistant: {t.reply[: ledger.REPLY_HEAD]}"
        if t.text
        else f"Assistant: {t.reply[:2000]}"
        for t in msgs
    )


def _heads(msgs: list[data.Item]) -> str:
    heads = "\n".join(f"- {(t.text or t.reply)[:HEAD]}" for t in msgs)
    return labelled(BLOCK_LABEL, msgs[0].date, heads)


def _listing(threads: dict[str, list[dict]], titles: Sequence[str], facts: int) -> str:
    """Listed in the output format, so a writer that imitates it still parses."""
    if not titles:
        return "(none)"
    return "\n".join(
        f"- {t} || " + "; ".join(e["fact"] for e in threads[t][-facts:]) if facts else f"- {t}"
        for t in titles
    )


def parse_line(line: str) -> tuple[str, str] | None:
    """`title || fact`, or the drifted `title: fact || date` and `title: fact` forms."""
    line = line.strip().strip("`").strip(" -*")
    title, sep, fact = line.partition("||")
    title, fact = title.strip(), fact.strip()
    if sep and len(re.findall(r"[a-z]{3,}", fact)) < 3 and ": " in title:
        head, body = title.split(": ", 1)
        title, fact = head.strip(), f"{body.strip()} ({fact})" if fact else body.strip()
    elif not sep and ": " in line:
        title, fact = (x.strip() for x in line.split(": ", 1))
    if not title or len(re.findall(r"[a-z]{3,}", fact)) < 3:
        return None
    return title, fact


async def build(
    variant: str,
    only: Sequence[str],
    filter_client: SystemOne | None,
    writer: tuple[str, str, str] | None,
    estimate: bool = False,
    mode: str = "enforced",
    batched: bool = False,
) -> str:
    """Modes: `enforced` shows the writer the attached threads with their latest facts and the
    other candidates' titles; `titles` shows titles only; `blind` shows nothing and `themes`
    shows the conversation's theme names as suggested tags, and in both the store attaches each
    extracted fact afterwards to the best of its lexical candidate threads, or opens a new one."""
    out = path(variant, mode + ("-batched" if batched else ""))
    tags_of: dict[str, str] = {}
    if mode == "themes":
        tpath = RESULTS / f"themes-{variant}.jsonl"
        for r in load_rows(tpath) if tpath.exists() else []:
            tags_of[r["conv"]] = ", ".join(r["themes"])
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
            "max_tokens": 1500,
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
        state: str, threads: dict[str, list[dict]], titles: list[str], question: str = CONTINUES
    ) -> dict:
        texts = [
            f"{ledger.render(t, threads[t], ledger.THREAD_CHARS)}\n\n{question}" for t in titles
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
            if mode == "free":  # the v1 writer: every existing title listed, no store attachment
                listing = "\n".join(f"- {x}" for x in threads) or "(none yet)"
                prompt = ledger.PROMPT.format(threads=listing, date=msgs[0].date, messages=view)
                cands, attached = [], []
            elif mode in ("blind", "themes"):
                tags = ""
                if mode == "themes" and conv in tags_of:
                    tags = f" Suggested tags: {tags_of[conv]}."
                prompt = BLIND_PROMPT.format(tags=tags, date=msgs[0].date, messages=view)
                cands, attached = [], []
            else:
                cands = list(
                    dict.fromkeys(previous + _lexical_candidates(threads, view, CANDIDATES))
                )
                p = await rate(_heads(msgs), threads, cands)
                attached = [t for t in sorted(cands, key=lambda t: -p[t]) if p[t] >= ATTACH_TAU]
                attached = attached[:MAX_ATTACH]
                others = [t for t in cands if t not in attached]
                prompt = PROMPT.format(
                    attached=_listing(threads, attached, 0 if mode == "titles" else 3),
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
            parsed_lines = [x for x in (parse_line(line) for line in reply.splitlines()) if x]
            reassigned: dict[int, str] = {}
            if mode in ("blind", "themes") and threads and parsed_lines:
                if batched:  # one request per block: every (fact, candidate) pair as a question
                    pairs = []
                    for i, (title, fact) in enumerate(parsed_lines):
                        for t in _lexical_candidates(threads, f"{title} {fact}", FACT_CANDIDATES):
                            pairs.append((i, t))
                    if pairs:
                        texts = [
                            f"New fact ({msgs[0].date}): {parsed_lines[i][1]}\n\n"
                            f"{ledger.render(t, threads[t], ledger.THREAD_CHARS)}\n\n{BELONGS}"
                            for i, t in pairs
                        ]
                        cost["jev_tokens"] += sum(map(len, texts)) // 4 + 8 * len(texts)
                        assert filter_client is not None
                        qs = {
                            f"p{j}": {"type": "noul", "instructions": x}
                            for j, x in enumerate(texts)
                        }
                        answers, _, _ = await filter_client.ask(_heads(msgs), qs)
                        best: dict[int, tuple[float, str]] = {}
                        for j, (i, t) in enumerate(pairs):
                            v = noul(answers[f"p{j}"])
                            if v >= ATTACH_TAU and v > best.get(i, (0.0, ""))[0]:
                                best[i] = (v, t)
                        reassigned = {i: t for i, (_, t) in best.items()}
                else:
                    for i, (title, fact) in enumerate(parsed_lines):
                        near = _lexical_candidates(threads, f"{title} {fact}", FACT_CANDIDATES)
                        if near:
                            state = f"New fact ({msgs[0].date}): {fact}"
                            pf = await rate(state, threads, near, BELONGS)
                            t = max(near, key=lambda t: pf[t])
                            if pf[t] >= ATTACH_TAU:
                                reassigned[i] = t
            for i, (title, fact) in enumerate(parsed_lines):
                title = reassigned.get(i, title)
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
    blind = [c for c in todo if estimate and not existing.get(c)]
    note = f"; a lower bound: {', '.join(blind)} priced against an empty store" if blind else ""
    return f"{out if not estimate else 'estimate'}: {cost}, ≈ ${usd:.2f}{note}"


async def diagnose(
    variant: str,
    conv: str,
    filter_client: SystemOne,
    writer: tuple[str, str, str],
    limit: int,
    any_block: bool = False,
) -> str:
    """Replay the blocks the saved ledger left empty, with the thread state as it was, and log the
    writer's raw reply and what the parser kept of it."""
    rows = [r for r in load_rows(path(variant)) if r["conv"] == conv]
    bs = ledger.conversations(variant)[conv]
    order = {key: i for i, (key, _) in enumerate(bs)}
    written = {r["block"] for r in rows}
    empty = [key for key, _ in bs if any_block or key not in written][:limit]
    model, base_url, key_env = writer
    headers = {"Authorization": f"Bearer {os.environ[key_env]}"}
    out = path(variant).with_name(f"{path(variant).stem}-diagnose-{conv}.jsonl")
    kinds: dict[str, int] = defaultdict(int)
    async with httpx.AsyncClient(base_url=base_url, headers=headers, timeout=180) as http:
        for key in empty:
            msgs = dict(bs)[key]
            threads: dict[str, list[dict]] = defaultdict(list)
            for r in rows:
                if order[r["block"]] < order[key]:
                    threads[r["thread"]].append(r)
            view = _writer_view(msgs)
            cands = _lexical_candidates(threads, view, CANDIDATES)
            texts = [
                f"{ledger.render(t, threads[t], ledger.THREAD_CHARS)}\n\n{CONTINUES}" for t in cands
            ]
            p: dict[str, float] = {}
            if texts:
                qs = {f"t{i}": {"type": "noul", "instructions": x} for i, x in enumerate(texts)}
                answers, _, _ = await filter_client.ask(_heads(msgs), qs)
                p = {t: noul(answers[f"t{i}"]) for i, t in enumerate(cands)}
            attached = [t for t in sorted(cands, key=lambda t: -p[t]) if p[t] >= ATTACH_TAU]
            attached = attached[:MAX_ATTACH]
            others = [t for t in cands if t not in attached]
            prompt = PROMPT.format(
                attached=_listing(threads, attached, 3),
                others=_listing(threads, others, 0),
                date=msgs[0].date,
                messages=view,
            )
            body = {
                "model": model,
                "temperature": 0,
                "max_tokens": 1500,
                "messages": [{"role": "user", "content": prompt}],
            }
            resp = await http.post("/chat/completions", json=body)
            resp.raise_for_status()
            d = resp.json()
            reply = d["choices"][0]["message"]["content"]
            finish = d["choices"][0].get("finish_reason")
            kept, dropped = [], []
            for line in reply.splitlines():
                parsed = parse_line(line)
                if parsed is None:
                    if line.strip():
                        dropped.append(("unparsed", line[:100]))
                else:
                    kept.append(parsed)
            kind = (
                "empty reply"
                if not reply.strip()
                else "nothing parsed"
                if not kept
                else f"{len(kept)} facts"
            )
            kinds[kind if not kept else "facts"] += 1
            with out.open("a") as fh:
                fh.write(
                    json.dumps(
                        {
                            "block": key,
                            "candidates": len(cands),
                            "attached": attached,
                            "finish_reason": finish,
                            "reply": reply,
                            "kept": len(kept),
                            "dropped": dropped[:5],
                            "prompt_chars": len(prompt),
                        }
                    )
                    + "\n"
                )
            saved = sum(1 for r in rows if r["block"] == key)
            print(
                f"[diagnose] {key}: {kind} (saved run kept {saved}); finish {finish}; "
                f"dropped {dropped[:2]}",
                file=sys.stderr,
            )
    return f"{out}: {dict(kinds)} over {len(empty)} replayed blocks"


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["estimate", "build", "diagnose"])
    ap.add_argument("--conv", default="c13")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--any", action="store_true", help="replay the first blocks, not only empty")
    ap.add_argument("--mode", choices=MODES, default="titles")  # best writer on c1–c5
    ap.add_argument("--batched", action="store_true", help="attach a block's facts in one request")
    ap.add_argument("variant")
    ap.add_argument("--only", nargs="*", default=())
    ap.add_argument("--writer", default="google/gemini-2.5-flash-lite")
    ap.add_argument("--writer-url", default="https://openrouter.ai/api/v1")
    ap.add_argument("--base-url", default="https://openrouter.ai/api")
    ap.add_argument("--model", default="typesafe/jev-1.13")
    ap.add_argument("--key-env", default="OPENROUTER_API")
    a = ap.parse_args(argv)
    if a.cmd == "estimate":
        print(asyncio.run(build(a.variant, a.only, None, None, estimate=True, mode=a.mode)))
        return
    client = SystemOne(a.base_url, a.model, a.key_env, cache_salt="attach")
    writer = (a.writer, a.writer_url, a.key_env)
    if a.cmd == "diagnose":
        print(asyncio.run(diagnose(a.variant, a.conv, client, writer, a.limit, a.any)))
        return
    print(asyncio.run(build(a.variant, a.only, client, writer, mode=a.mode, batched=a.batched)))


if __name__ == "__main__":
    main()

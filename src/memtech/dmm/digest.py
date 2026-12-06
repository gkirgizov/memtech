"""D: a second memory level. Each block of consecutive exchanges gets one dated digest at storage
time; at read time the filter ranks digests, and the answerer sees top raw messages for detail
plus top digests, in date order, for coverage.

    uv run python -m memtech.dmm.digest build beam-1m:5
    uv run python -m memtech.dmm.digest score beam-1m:5 --base-url https://openrouter.ai/api \
        --model typesafe/jev-1.13 --key-env OPENROUTER_API
    uv run python -m memtech.dmm.digest qa beam-1m:5 results/dmm/beam-1m:5-turn-jev.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx

from memtech.dmm import data, qa
from memtech.dmm.filter import SystemOne, _chunks, noul, query_block
from memtech.dmm.need import canon
from memtech.dmm.run import RESULTS, blocks, load_rows

REPLY_CHARS = 1000  # of each assistant reply fed to the digest writer
PROMPT = (
    "Below are consecutive exchanges between a user and their AI assistant on {date}. Write a "
    "digest of them: what the user stated, decided, reported, asked for and planned, and the "
    "assistant's concrete answers and recommendations, in the order they came up. Keep names, "
    "numbers and dates. At most 8 short sentences.\n\n{exchanges}"
)
SESSION_PROMPT = (
    "Below are digests of consecutive parts of one day's conversation between a user and their AI "
    "assistant. Merge them into a timeline of that day: one short line per distinct topic, event, "
    "decision or number the user brought up, in order. Keep names, numbers and dates. At most "
    "900 characters.\n\n{digests}"
)
DIGEST_RELEVANCE = (
    "Does this summary of earlier conversations contain information needed to answer the user's "
    "question?"
)


def unique_blocks(variant: str) -> dict[str, list[data.Item]]:
    out: dict[str, list[data.Item]] = {}
    for q in data.load(variant):
        by_id = {t.id: t for t in q.turns}
        for _, ids in blocks(q):
            out.setdefault(canon(ids[0]), [by_id[i] for i in ids])
    return out


def digests_path(variant: str) -> Path:
    return RESULTS / f"digests-{variant}.jsonl"


def load_digests(variant: str) -> dict[str, str]:
    return {r["id"]: r["digest"] for r in load_rows(digests_path(variant))}


def session_digests_path(variant: str) -> Path:
    return RESULTS / f"session-digests-{variant}.jsonl"


def session_prompts(variant: str) -> dict[str, tuple[str, str]]:
    """-> session key -> (date, prompt) built from that session's block digests."""
    dig = load_digests(variant)
    out: dict[str, tuple[str, str]] = {}
    for q in data.load(variant):
        by_session: dict[str, list[str]] = {}
        for _, ids in blocks(q):
            by_session.setdefault(canon(ids[0]).split("_")[0], []).append(dig[canon(ids[0])])
        dates = {canon(t.id).split("_")[0]: t.date for t in q.turns}
        for k, ds in by_session.items():
            out.setdefault(k, (dates[k], SESSION_PROMPT.format(digests="\n\n".join(ds))))
    return out


async def build(
    variant: str, model: str, base_url: str, key_env: str, concurrency: int, level: str
) -> str:
    if level == "session":
        prompts = session_prompts(variant)
        out = session_digests_path(variant)
    else:
        prompts = {
            k: (
                v[0].date,
                PROMPT.format(
                    date=v[0].date,
                    exchanges="\n\n".join(
                        f'User: """{t.text[:4000]}"""\nAssistant: """{t.reply[:REPLY_CHARS]}"""'
                        for t in v
                    ),
                ),
            )
            for k, v in unique_blocks(variant).items()
        }
        out = digests_path(variant)
    done = {r["id"] for r in load_rows(out)} if out.exists() else set()
    todo = {k: v for k, v in prompts.items() if k not in done}
    headers = {"Authorization": f"Bearer {os.environ[key_env]}"}
    sem = asyncio.Semaphore(concurrency)
    usage = {"in": 0, "out": 0}

    async with httpx.AsyncClient(base_url=base_url, headers=headers, timeout=180) as http:

        async def one(key: str, date: str, prompt: str) -> None:
            body = {
                "model": model,
                "temperature": 0,
                "max_tokens": 500,
                "messages": [{"role": "user", "content": prompt}],
            }
            async with sem:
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
            digest = d["choices"][0]["message"]["content"].strip()
            with out.open("a") as fh:
                fh.write(json.dumps({"id": key, "date": date, "digest": digest}) + "\n")

        await asyncio.gather(*(one(k, d, pr) for k, (d, pr) in todo.items()))
    return f"{out} (+{len(todo)} digests, {usage['in']} in / {usage['out']} out tokens)"


async def score(client: SystemOne, variant: str, concurrency: int) -> Path:
    dig = load_digests(variant)
    out = RESULTS / f"{variant}-digest-jev.jsonl"
    done = {r["qid"] for r in load_rows(out)} if out.exists() else set()
    sem = asyncio.Semaphore(concurrency)

    async def one(q: data.Question) -> None:
        dates = {canon(ids[0]): b.date for b, ids in blocks(q)}
        keys = list(dates)
        texts = [
            f'A summary of earlier conversations ({dates[k]}):\n"""{dig[k]}"""\n\n'
            f"{DIGEST_RELEVANCE}"
            for k in keys
        ]
        probs, tokens = {}, 0
        async with sem:
            try:
                for chunk in _chunks(texts, 256, 80_000):
                    qs = {f"d{j}": {"type": "noul", "instructions": texts[j]} for j in chunk}
                    answers, tok, _ = await client.ask(query_block(q), qs)
                    tokens += tok
                    probs.update({keys[j]: noul(answers[f"d{j}"]) for j in chunk})
            except httpx.HTTPStatusError as e:  # retries exhausted; a resumed run retries it
                print(f"[digest] skipped {q.qid}: {e.response.status_code}", file=sys.stderr)
                return
        with out.open("a") as fh:
            fh.write(json.dumps({"qid": q.qid, "scores": probs, "tokens": tokens}) + "\n")

    await asyncio.gather(*(one(q) for q in data.load(variant) if q.qid not in done))
    return out


def build_timeline_qa(variant: str, flat: Path, budget: int) -> Path:
    """Every session digest in date order, then top raw messages in the remaining budget."""
    sdig = {r["id"]: (r["date"], r["digest"]) for r in load_rows(session_digests_path(variant))}
    ranked = {r["qid"]: sorted(r["scores"], key=lambda i: -r["scores"][i]) for r in load_rows(flat)}
    qs = data.load(variant)
    assign = data.split(qs)
    out = RESULTS / "qa" / f"{flat.stem}--timeline--b{budget}.jsonl"
    with out.open("w") as fh:
        for q in qs:
            keys = list(dict.fromkeys(canon(t.id).split("_")[0] for t in q.turns))
            timeline = "".join(
                f"\n### Summary of the conversation on {sdig[k][0]}\n{sdig[k][1]}\n" for k in keys
            )
            raw, used = qa.context(q, ranked[q.qid], max(0, budget - len(timeline)))
            ctx = timeline + raw
            gold = {t.id for t in q.turns if t.gold}
            fh.write(
                json.dumps(
                    {
                        "qid": q.qid,
                        "qtype": q.qtype,
                        "abstention": q.abstention,
                        "split": assign[q.qid],
                        "question": q.question,
                        "answer": q.answer,
                        "prompt": qa.PROMPT.format(ctx, q.date, q.question),
                        "context_chars": len(ctx),
                        "evidence_turns_in_context": len(gold & set(used)) / len(gold)
                        if gold
                        else None,
                        "evidence_sessions_in_context": None,
                        "n_evidence": len(gold),
                        "rubric": list(q.rubric),
                    }
                )
                + "\n"
            )
    return out


def build_qa(variant: str, flat: Path, budget: int, raw_share: float) -> Path:
    """Raw top messages fill raw_share of the budget; top digests, in date order, fill the rest."""
    dig = load_digests(variant)
    dscores = {r["qid"]: r["scores"] for r in load_rows(RESULTS / f"{variant}-digest-jev.jsonl")}
    ranked = {r["qid"]: sorted(r["scores"], key=lambda i: -r["scores"][i]) for r in load_rows(flat)}
    qs = data.load(variant)
    assign = data.split(qs)
    out = RESULTS / "qa" / f"{flat.stem}--digest{int(raw_share * 100)}--b{budget}.jsonl"
    with out.open("w") as fh:
        for q in qs:
            if q.qid not in ranked or q.qid not in dscores:
                continue
            raw, used = qa.context(q, ranked[q.qid], int(budget * raw_share))
            members = {canon(ids[0]): ids for _, ids in blocks(q)}
            dates = {canon(ids[0]): b.date for b, ids in blocks(q)}
            order = list(members)
            chosen, size = [], len(raw)
            for k in sorted(dscores[q.qid], key=lambda k: -dscores[q.qid][k]):
                cost = len(dig[k]) + 60
                if size + cost > budget:
                    break
                chosen.append(k)
                size += cost
            notes = "".join(
                f"\n### Summary of conversations on {dates[k]}\n{dig[k]}\n"
                for k in sorted(chosen, key=order.index)
            )
            ctx = notes + raw
            covered = set(used) | {i for k in chosen for i in members[k]}
            gold = {t.id for t in q.turns if t.gold}
            fh.write(
                json.dumps(
                    {
                        "qid": q.qid,
                        "qtype": q.qtype,
                        "abstention": q.abstention,
                        "split": assign[q.qid],
                        "question": q.question,
                        "answer": q.answer,
                        "prompt": qa.PROMPT.format(ctx or "(none)", q.date, q.question),
                        "context_chars": len(ctx),
                        "evidence_turns_in_context": len(gold & covered) / len(gold)
                        if gold
                        else None,
                        "evidence_sessions_in_context": None,
                        "n_evidence": len(gold),
                        "rubric": list(q.rubric),
                    }
                )
                + "\n"
            )
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("variant")
    b.add_argument("--model", default="google/gemini-2.5-flash-lite")
    b.add_argument("--base-url", default="https://openrouter.ai/api/v1")
    b.add_argument("--key-env", default="OPENROUTER_API")
    b.add_argument("--concurrency", type=int, default=16)
    b.add_argument("--level", default="block", choices=["block", "session"])
    s = sub.add_parser("score")
    s.add_argument("variant")
    s.add_argument("--base-url", default="https://api.typesafe.ai")
    s.add_argument("--model", default="jev-latest")
    s.add_argument("--key-env", default="TYPESAFE_API_KEY")
    s.add_argument("--concurrency", type=int, default=8)
    q = sub.add_parser("qa")
    q.add_argument("variant")
    q.add_argument("flat", type=Path)
    q.add_argument("--budget", type=int, default=16000)
    q.add_argument("--raw-share", type=float, default=0.5)
    q.add_argument("--timeline", action="store_true", help="all session digests + raw top")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(asyncio.run(build(a.variant, a.model, a.base_url, a.key_env, a.concurrency, a.level)))
    elif a.cmd == "score":
        client = SystemOne(a.base_url, a.model, a.key_env, cache_salt="digest")
        print(asyncio.run(score(client, a.variant, a.concurrency)))
    elif a.timeline:
        print(build_timeline_qa(a.variant, a.flat, a.budget))
    else:
        print(build_qa(a.variant, a.flat, a.budget, a.raw_share))


if __name__ == "__main__":
    main()

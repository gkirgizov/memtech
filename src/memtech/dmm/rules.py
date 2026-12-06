"""Standing rules: one typed write-time question per stored message ("is this a lasting instruction
or preference?"). Flagged messages form a small slot that every answer sees, because such rules
share no words with the later questions they govern.

    uv run python -m memtech.dmm.rules score beam-100k --base-url https://openrouter.ai/api \
        --model typesafe/jev-1.13 --key-env OPENROUTER_API
    uv run python -m memtech.dmm.rules eval
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections.abc import Sequence
from pathlib import Path

from memtech.dmm import offline, qa
from memtech.dmm.filter import SystemOne, _chunks, item_block
from memtech.dmm.need import STATE, canon, unique_turns
from memtech.dmm.run import RESULTS, load_rows

RULE = (
    "Does this message set a lasting instruction or preference that the assistant should keep "
    "applying in future answers (for example: always do X, never do Y, I prefer Z)?"
)


def rules_path(variant: str) -> Path:
    return RESULTS / f"rules-{variant}.jsonl"


async def score(client: SystemOne, variant: str, concurrency: int, qtype: str = "") -> Path:
    uniq = unique_turns(variant)
    if qtype:  # only the histories behind one question type
        from memtech.dmm import data

        wanted = {canon(t.id) for q in data.load(variant) if q.qtype == qtype for t in q.turns}
        uniq = {k: v for k, v in uniq.items() if k in wanted}
    out = rules_path(variant)
    done = {r["id"] for r in load_rows(out)} if out.exists() else set()
    keys = [k for k in uniq if k not in done]
    texts = [f"{item_block(uniq[k], 2000)}\n\n{RULE}" for k in keys]
    sem = asyncio.Semaphore(concurrency)

    async def one(chunk: list[int]) -> None:
        qs = {f"r{i}": {"type": "noul", "instructions": texts[i]} for i in chunk}
        async with sem:
            answers, tokens, _ = await client.ask(STATE, qs)
        with out.open("a") as fh:
            for i in chunk:
                row = {
                    "id": keys[i],
                    "rule": answers[f"r{i}"]["noul"],
                    "tokens": tokens / len(chunk),
                }
                fh.write(json.dumps(row) + "\n")

    await asyncio.gather(*(one(c) for c in _chunks(texts, 128, 60_000)))
    return out


def slot(q, p: dict[str, float], tau: float, chars: int) -> list[str]:
    """Flagged messages of the question's conversation, most confident first, within `chars`."""
    flagged = sorted((t for t in q.turns if p[canon(t.id)] >= tau), key=lambda t: -p[canon(t.id)])
    out, used = [], 0
    for t in flagged:
        if used + len(t.text) > chars:
            break
        out.append(t.id)
        used += len(t.text)
    return out


def evaluate(sets: Sequence[str], taus: Sequence[float], chars: int) -> str:
    lines = ["set | tau | slot msgs | IF+PF evidence: slot | fill-16k | slot+fill | all coverage Δ"]
    lines.append(" | ".join("---" for _ in range(7)))
    for name in sets:
        variant = offline.SETS[name][0]
        p = {r["id"]: r["rule"] for r in load_rows(rules_path(variant))}
        pairs = offline.questions(name)
        for tau in taus:
            n_slot, s_hit, f_hit, u_hit, dcov = [], [], [], [], []
            for q, s in pairs:
                gold = {t.id for t in q.turns if t.gold}
                sl = slot(q, p, tau, chars)
                n_slot.append(len(sl))
                ranked = [i for i in sorted(s, key=lambda i: -s[i]) if i not in sl]
                filled = qa.context(
                    q, ranked, 16000 - sum(len(t.text) for t in q.turns if t.id in sl)
                )[1]
                base = qa.context(q, sorted(s, key=lambda i: -s[i]), 16000)[1]
                if gold:
                    dcov.append(
                        (len(gold & (set(sl) | set(filled))) - len(gold & set(base))) / len(gold)
                    )
                if q.qtype in ("instruction_following", "preference_following") and gold:
                    s_hit.append(len(gold & set(sl)) / len(gold))
                    f_hit.append(len(gold & set(base)) / len(gold))
                    u_hit.append(len(gold & (set(sl) | set(filled))) / len(gold))
            mean = lambda v: sum(v) / len(v)  # noqa: E731
            lines.append(
                f"{name} | {tau} | {mean(n_slot):.1f} | {mean(s_hit):.3f} | {mean(f_hit):.3f} | "
                f"{mean(u_hit):.3f} | {mean(dcov):+.3f}"
            )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score")
    s.add_argument("variant")
    s.add_argument("--base-url", default="https://api.typesafe.ai")
    s.add_argument("--model", default="jev-latest")
    s.add_argument("--key-env", default="TYPESAFE_API_KEY")
    s.add_argument("--concurrency", type=int, default=8)
    s.add_argument("--qtype", default="", help="score only the histories of this question type")
    e = sub.add_parser("eval")
    e.add_argument("--sets", nargs="+", default=list(offline.SETS))
    e.add_argument("--taus", nargs="+", type=float, default=[0.5, 0.7, 0.9])
    e.add_argument("--chars", type=int, default=2000, help="slot size")
    a = ap.parse_args(argv)
    if a.cmd == "score":
        client = SystemOne(a.base_url, a.model, a.key_env, cache_salt="rules")
        print(asyncio.run(score(client, a.variant, a.concurrency, a.qtype)))
    else:
        print(evaluate(a.sets, a.taus, a.chars))


if __name__ == "__main__":
    main()

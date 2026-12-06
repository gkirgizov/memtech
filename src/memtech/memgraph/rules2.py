"""Rules hygiene (repair 3): a stricter standing-instruction flag over the earlier flag's
candidates, and a revision check that retires a rule when a later message in the same session
revises or cancels it.

    uv run --env-file .env python -m memtech.memgraph.rules2 build beam-1m:15
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from memtech.dmm import rules
from memtech.dmm.filter import SystemOne, _chunks, item_block, noul
from memtech.dmm.need import STATE, canon, unique_turns
from memtech.dmm.run import RESULTS, load_rows

CANDIDATE_TAU = 0.3  # earlier flag score from which a message is re-judged
STRICT = (
    "Does this message give the assistant a standing instruction or a lasting preference to keep "
    "applying in future conversations, stated as a rule (always, never, from now on, in general, "
    "I prefer ... for my work)? Answer no if it is a question, a request for this conversation "
    "only, a preference about the current task, or a fact about the user's situation."
)
REVISES = (
    'The user earlier gave this standing instruction:\n"{rule}"\n\nDoes the later message above '
    "revise, replace, relax or cancel that instruction?"
)
LATER = 40  # later messages of the session checked per rule


def path(variant: str) -> Path:
    return RESULTS / f"rules2-{variant}.jsonl"


async def build(client: SystemOne, variant: str, concurrency: int = 8) -> str:
    uniq = unique_turns(variant)
    v1 = {r["id"]: r["rule"] for r in load_rows(rules.rules_path(variant))}
    cands = [k for k, p in v1.items() if p >= CANDIDATE_TAU and k in uniq]
    sem = asyncio.Semaphore(concurrency)
    strict: dict[str, float] = {}
    tokens = 0

    async def judge(chunk: list[int]) -> None:
        nonlocal tokens
        qs = {
            f"r{i}": {
                "type": "noul",
                "instructions": f"{item_block(uniq[cands[i]], 2000)}\n\n{STRICT}",
            }
            for i in chunk
        }
        async with sem:
            answers, tok, _ = await client.ask(STATE, qs)
        tokens += tok
        for i in chunk:
            strict[cands[i]] = noul(answers[f"r{i}"])

    texts = [item_block(uniq[k], 2000) for k in cands]
    await asyncio.gather(*(judge(c) for c in _chunks(texts, 128, 60_000)))

    # session order for the revision check
    by_session: dict[str, list[str]] = defaultdict(list)
    for k, t in uniq.items():
        by_session[canon(t.session_id)].append(k)
    for sess in by_session.values():
        sess.sort(key=lambda k: int(k.rsplit("_", 1)[1]))
    kept = [k for k in cands if strict[k] >= 0.5]
    revised: dict[str, str] = {}

    async def check(k: str) -> None:
        nonlocal tokens
        sess = by_session[canon(uniq[k].session_id)]
        later = sess[sess.index(k) + 1 : sess.index(k) + 1 + LATER]
        if not later:
            return
        rule_text = uniq[k].text[:600]
        qs = {
            f"m{i}": {
                "type": "noul",
                "instructions": f"{item_block(uniq[m], 1500)}\n\n{REVISES.format(rule=rule_text)}",
            }
            for i, m in enumerate(later)
        }
        async with sem:
            answers, tok, _ = await client.ask(STATE, qs)
        tokens += tok
        best = max(later, key=lambda m: noul(answers[f"m{later.index(m)}"]))
        if noul(answers[f"m{later.index(best)}"]) >= 0.5:
            revised[k] = best

    await asyncio.gather(*(check(k) for k in kept))
    out = path(variant)
    with out.open("w") as fh:
        for k in cands:
            fh.write(
                json.dumps(
                    {"id": k, "rule_v1": v1[k], "rule": strict[k], "revised_by": revised.get(k)}
                )
                + "\n"
            )
    kept_final = sum(1 for k in kept if k not in revised)
    return (
        f"{out}: {len(cands)} candidates (v1 ≥ {CANDIDATE_TAU}), {len(kept)} pass the strict flag, "
        f"{len(revised)} revised later, {kept_final} rules kept; {tokens / 1e6:.2f}M tokens "
        f"≈ ${tokens * 0.042e-6:.2f}"
    )


def flags(variant: str) -> dict[str, float]:
    """Message id -> rule probability under v2, revised rules at 0."""
    rows = load_rows(path(variant))
    return {r["id"]: (0.0 if r["revised_by"] else r["rule"]) for r in rows}


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("variant")
    ap.add_argument("--base-url", default="https://openrouter.ai/api")
    ap.add_argument("--model", default="typesafe/jev-1.13")
    ap.add_argument("--key-env", default="OPENROUTER_API")
    a = ap.parse_args(argv)
    client = SystemOne(a.base_url, a.model, a.key_env, cache_salt="rules2")
    print(asyncio.run(build(client, a.variant)))


if __name__ == "__main__":
    main()

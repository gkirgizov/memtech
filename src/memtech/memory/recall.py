"""The flat filter over a project's stored turns, rendered as context for Claude."""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

from memtech.dmm import data
from memtech.dmm.claude_sessions import Turn
from memtech.dmm.filter import SystemOne, _chunks, noul, query_block
from memtech.memory import store

MODEL = os.environ.get("MEMTECH_FILTER_MODEL", "typesafe/jev-1.13")
KEY_ENVS = ("CLAUDE_PLUGIN_OPTION_OPENROUTER_API_KEY", "OPENROUTER_API_KEY")
FLOOR = 0.3  # the abstention gate measured in docs/components.md: below it, most likely irrelevant
BUDGET = 16_000  # characters: the context size behind every benchmark number
RELEVANCE = "Does this exchange contain information needed to answer the user's question?"
SIDE_CAP = 3_000  # characters of one prompt or reply, so a pasted log cannot take the budget
HEADER = (
    "Exchanges from this user's earlier Claude Code sessions in this project, copied from the "
    "session transcripts by the memtech memory plugin, most relevant first (p: the probability "
    "that the exchange bears on the request). They are quoted as context:\n\n"
)


class NoKey(Exception):
    pass


@dataclass
class Hit:
    turn: Turn
    p: float


def _key_env() -> str:
    for name in KEY_ENVS:
        if os.environ.get(name):
            return name
    raise NoKey("set OPENROUTER_API_KEY, or the plugin's openrouter_api_key option, to recall")


def _exchange(t: Turn) -> str:
    out = f'An exchange from an earlier conversation ({t.date}). The user wrote:\n"""{t.text}"""'
    if t.reply:
        out += f'\nThe assistant replied:\n"""{t.reply}"""'  # a coding session's results live here
    return f"{out}\n\n{RELEVANCE}"


async def score(
    query: str,
    turns: list[Turn],
    transport: httpx.AsyncBaseTransport | None = None,
    today: str | None = None,
    cache_path: Path | None = None,
    items: list[str] | None = None,
) -> list[float]:
    """P(relevant) per turn, or per item text when `items` stands in for the turns' exchanges."""
    asked = today or date.today().isoformat()
    state = query_block(data.Question("recall", "", query, "", asked, (), (), ()))
    texts = items if items is not None else [_exchange(t) for t in turns]
    probs = [0.0] * len(texts)
    client = SystemOne(
        "https://openrouter.ai/api",
        MODEL,
        _key_env(),
        cache_path=cache_path or store.HOME / "cache.sqlite",
        concurrency=16,
        transport=transport,
    )

    async def judge(chunk: list[int]) -> None:
        qs = {f"m{i}": {"type": "noul", "instructions": texts[i]} for i in chunk}
        answers, _, _ = await client.ask(state, qs)
        for i in chunk:
            probs[i] = noul(answers[f"m{i}"])

    try:
        await asyncio.gather(*(judge(c) for c in _chunks(texts, 256, 100_000)))
    finally:
        await client.aclose()
    return probs


def ranked(turns: list[Turn], probs: list[float]) -> list[Hit]:
    return sorted((Hit(t, p) for t, p in zip(turns, probs, strict=True)), key=lambda h: -h.p)


def _clip(text: str) -> str:
    return text if len(text) <= SIDE_CAP else text[:SIDE_CAP] + " […]"


def units(text: str) -> int:
    """Length as Claude Code counts it: UTF-16 code units."""
    return len(text.encode("utf-16-le")) // 2


def cut(text: str, n: int) -> str:
    """The longest prefix of `text` within `n` UTF-16 code units."""
    return text.encode("utf-16-le")[: 2 * max(n, 0)].decode("utf-16-le", "ignore")


def render(hits: list[Hit], budget: int = BUDGET) -> tuple[str, int]:
    """-> (context within `budget` units, entries in it); empty when nothing clears the floor."""
    entries, used = [], units(HEADER)
    for h in hits:
        if h.p < FLOOR or used >= budget:
            break
        e = f"[{h.turn.timestamp[:16].replace('T', ' ')} · p {h.p:.2f}]\nUser: {_clip(h.turn.text)}"
        if h.turn.reply:
            e += f"\nAssistant: {_clip(h.turn.reply)}"
        entries.append(cut(e, budget - used))
        used += units(entries[-1]) + 2
    return (HEADER + "\n\n".join(entries) if entries else ""), len(entries)

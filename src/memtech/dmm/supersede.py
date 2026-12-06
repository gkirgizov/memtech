"""Judge-free supersession probe on LongMemEval's knowledge-update questions.

Every knowledge-update question has exactly two evidence sessions: a stale value and its update.
The filter sees the question and the two evidence messages and picks the one holding the current
value, once in each option order (position bias cancels). Variants: with dates, and without
dates but in chronological order, which tells whether the model reads dates at all.

    uv run python -m memtech.dmm.supersede kev08b --base-url http://127.0.0.1:8009 --key-env ''
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections.abc import Sequence

from memtech.dmm import data, metrics
from memtech.dmm.filter import SystemOne, _clip
from memtech.dmm.run import RESULTS

QUESTION = (
    "Which message gives the user's current answer to the question, taking into account that "
    "later messages can update earlier ones?"
)
CHOICE = {"type": "choice", "instructions": QUESTION, "criteria": {"A": None, "B": None}}


def _merge(turns: list[data.Item]) -> data.Item:
    t = turns[0]
    return data.Item(t.id, t.session_id, " ".join(x.text for x in turns), t.date)


def evidence_pair(q: data.Question) -> tuple[data.Item, data.Item] | None:
    """(older, newer) evidence, merged per session; sessions appear in date order."""
    order = {sid: i for i, sid in enumerate(dict.fromkeys(t.session_id for t in q.turns))}
    per_session: dict[str, list[data.Item]] = {}
    for t in q.turns:
        if t.gold:
            per_session.setdefault(t.session_id, []).append(t)
    if len(per_session) != 2:
        return None
    older, newer = sorted(per_session, key=order.__getitem__)
    return _merge(per_session[older]), _merge(per_session[newer])


def render(q: data.Question, older: data.Item, newer: data.Item, swap: bool, dated: bool):
    """-> (state, label of the newer message). Undated shows the messages in time order."""
    a, b = (newer, older) if swap else (older, newer)
    label = {id(a): "A", id(b): "B"}
    if dated:
        shown = [(label[id(x)], f" (sent {x.date})", x) for x in (a, b)]
        head = f'On {q.date} the user asks: "{q.question}"'
    else:
        shown = [(label[id(older)], " (earlier)", older), (label[id(newer)], " (later)", newer)]
        head = f'The user asks: "{q.question}"'
    body = "\n\n".join(f'Message {lab}{when}: "{_clip(x.text, 3000)}"' for lab, when, x in shown)
    return f"{head}\n\n{body}", label[id(newer)]


async def probe(client: SystemOne, name: str, variant: str = "s") -> str:
    qs = [q for q in data.load(variant) if q.qtype == "knowledge-update" and not q.abstention]
    rows = []

    async def one(q: data.Question) -> None:
        pair = evidence_pair(q)
        if pair is None:
            return
        res = {"qid": q.qid}
        for dated in (True, False):
            p_newer = []
            for swap in (False, True):
                state, newer_label = render(q, *pair, swap=swap, dated=dated)
                answers, _, _ = await client.ask(state, {"cur": CHOICE})
                p_newer.append(answers["cur"]["probabilities"][newer_label])
            res["dated" if dated else "ordered"] = sum(p_newer) / 2
        rows.append(res)

    await asyncio.gather(*(one(q) for q in qs))
    out = RESULTS / f"supersede-{name}.jsonl"
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    lines = [f"knowledge-update pairs: {len(rows)}", "variant | mean P(newer) | acc [95% CI]"]
    for v in ("dated", "ordered"):
        acc = [float(r[v] > 0.5) for r in rows]
        lo, hi = metrics.bootstrap_ci(acc)
        mean_p = sum(r[v] for r in rows) / len(rows)
        lines.append(f"{v} | {mean_p:.3f} | {sum(acc) / len(acc):.3f} [{lo:.3f},{hi:.3f}]")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--base-url", default="https://api.typesafe.ai")
    ap.add_argument("--model", default="jev-latest")
    ap.add_argument("--key-env", default="TYPESAFE_API_KEY")
    ap.add_argument("--usd-per-mtok", type=float, default=0.042)
    a = ap.parse_args(argv)
    client = SystemOne(a.base_url, a.model, a.key_env or None, a.usd_per_mtok, cache_salt=a.name)
    print(asyncio.run(probe(client, a.name)))


if __name__ == "__main__":
    main()

"""A round of session-item designs on the routing objective: each design's item for every session
of one conversation, judged by the decision model on the fixed candidates of every question.

Written items are kept with the prompt that produced them, so a design can be re-read later.
argv: results folder, scale, conversation id, output jsonl."""

import asyncio
import json
import sys
from collections import Counter

from lab import OUT, Lab, candidates, decide, jsonl, lab_client, split_of

from memtech.dmm.tree import GIST_RELEVANCE, labelled
from memtech.memory import graph

TOPICS_CHARS = 660  # the topics item's mean length on BEAM-10M: the cost a new item is held to
SUBJECTS = (
    "Below are notes on one session of a long conversation between a user and their AI assistant."
    "\n\n{notes}\n\nList what this session dealt with, so that someone searching the conversation "
    "later can tell whether this session holds what they need. Name each specific thing: a tool or "
    "library with its version, a component, a file, a person, a metric with its value, a decision, "
    "a problem, an event with its date. Short phrases separated by semicolons, the most specific "
    "first. Leave out general themes that would fit any session of this conversation. At most "
    "{n} characters. Output only the list."
)


def session_notes(lb: Lab, s: int) -> str:
    blocks = lb.g.children("child", [s])
    return "\n".join(f"- {r['thread']}: {r['fact']}" for b in blocks for r in lb.facts.get(b, []))


async def written(lb: Lab, design: str, prompt: str, cap: int) -> dict[int, str]:
    """One writer call per session, replayed from the log when the prompt is unchanged."""
    path = OUT / f"items-{design}-{lb.name}-c{lb.conv_id}.jsonl"
    done = {}
    if path.exists():
        done = {r["session"]: r for r in jsonl(path)}
    sessions = lb.g.of_kind("session")
    gate = asyncio.Semaphore(8)

    async def one(http, s: int) -> dict:
        text = prompt.format(notes=session_notes(lb, s), n=cap)
        old = done.get(lb.g.ids[s])
        if old and old["prompt"] == text:
            return old
        async with gate:
            reply = await graph._write(http, text)
        return {"session": lb.g.ids[s], "design": design, "prompt": text, "reply": reply}

    async with graph._writer_http() as http:
        rows = await asyncio.gather(*(one(http, s) for s in sessions))
    with open(path, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    return {s: " ".join(r["reply"].split())[:cap] for s, r in zip(sessions, rows, strict=True)}


async def designs(lb: Lab) -> dict[str, callable]:
    g = lb.g
    sessions = g.of_kind("session")
    titles = {s: g.item[s].removeprefix("Topics: ").split("; ") for s in sessions}
    spread = Counter(t for ts in titles.values() for t in set(ts))
    rare = {
        s: "; ".join(t for t in ts if spread[t] <= 0.1 * len(sessions)) or "—"
        for s, ts in titles.items()
    }
    one_x = await written(lb, "subjects-1x", SUBJECTS, TOPICS_CHARS)
    two_x = await written(lb, "subjects-2x", SUBJECTS, 2 * TOPICS_CHARS)

    def part(label: str, s: int, text: str) -> str:
        return f"{labelled(label, g.date[s], text)}\n\n{GIST_RELEVANCE}"

    topics = "Topics of one session of the user's past conversations"
    dealt = "What one session of the user's past conversations dealt with"
    return {
        "topics, asked as a part": lambda s: part(topics, s, "; ".join(titles[s])),
        "topics without hubs": lambda s: part(topics, s, rare[s]),
        "subjects": lambda s: part(dealt, s, one_x[s]),
        "subjects, twice the length": lambda s: part(dealt, s, two_x[s]),
    }


async def main() -> None:
    name, scale, conv_id, path = sys.argv[1:5]
    lb = Lab(name, scale, conv_id)
    by_design = await designs(lb)
    client = lab_client()
    try:
        with open(path, "w") as f:
            for ask in (a for a in lb.asks if a.groups):
                ev, positives, sample = candidates(lb, ask)["session"]
                row = {
                    "conv": lb.conv_id,
                    "split": split_of(lb.conv_id),
                    "question_idx": ask.idx,
                    "dimension": ask.dimension,
                    "score": ask.score,
                    "tokens": 0,
                    "levels": {"session": {"_nodes": len(lb.g.of_kind("session"))}},
                }
                for design, text in by_design.items():
                    texts = [text(n) for n in positives + sample]
                    p, spent = await decide(client, lb.question(ask.text), texts)
                    row["tokens"] += spent
                    by_node = dict(zip(positives, p, strict=False))
                    row["levels"]["session"][design] = {
                        "evidence": {k: [by_node[n] for n in nodes] for k, nodes in ev.items()},
                        "others": p[len(positives) :],
                        "chars": sum(map(len, texts)) // len(texts),
                    }
                f.write(json.dumps(row) + "\n")
                f.flush()
    finally:
        await client.aclose()


asyncio.run(main())

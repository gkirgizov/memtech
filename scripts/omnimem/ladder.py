"""Does the decision model recognise a question's evidence in each form an index could show it?

For every question of one conversation: its evidence exchanges, and its evidence blocks and
sessions under each item design, each against sampled non-evidence of the same level.
argv: results folder, scale, conversation id, output jsonl, [first N questions]."""

import asyncio
import json
import sys

from lab import Lab, candidates, decide, lab_client, split_of

from memtech.dmm import data
from memtech.dmm.filter import RELEVANCE, item_block
from memtech.dmm.tree import GIST_RELEVANCE, labelled
from memtech.memgraph import walk


def notes(lb: Lab, blocks: list[int]) -> str:
    return "\n".join(f"- {r['thread']}: {r['fact']}" for b in blocks for r in lb.facts.get(b, []))


def items(lb: Lab) -> dict[str, dict[str, callable]]:
    """level -> item design -> the text shown for a node, question included."""
    g = lb.g
    kids = {s: g.children("child", [s]) for s in g.of_kind("session")}

    def session_as_message(s: int, text: str) -> str:  # how the walk asks about a session today
        return f"{item_block(data.Item(g.ids[s], '', text, g.date[s]))}\n\n{RELEVANCE}"

    def part(label: str, n: int, text: str) -> str:
        return f"{labelled(label, g.date[n], text)}\n\n{GIST_RELEVANCE}"

    return {
        "block": {
            "openings": lambda b: walk.wrap(g, "block", b),
            "notes": lambda b: part(
                "Notes on consecutive messages of the user's past conversations", b, notes(lb, [b])
            ),
        },
        "session": {
            "topics": lambda s: walk.wrap(g, "session", s),
            "openings": lambda s: session_as_message(s, lb.openings[s]),
            "notes": lambda s: part(
                "Notes on one session of the user's past conversations", s, notes(lb, kids[s])
            ),
        },
    }


async def one(lb: Lab, client, designs, ask) -> dict:
    g, q = lb.g, lb.question(ask.text)
    out = {
        "conv": lb.conv_id,
        "split": split_of(lb.conv_id),
        "question_idx": ask.idx,
        "dimension": ask.dimension,
        "score": ask.score,
        "tokens": 0,
        "levels": {},
    }
    ev = lb.evidence(ask)
    leaves = [m for nodes in ev.values() for m in nodes]
    p, spent = await decide(client, q, [g.item[m] for m in leaves])
    out["tokens"] += spent
    by_node = dict(zip(leaves, p, strict=True))
    out["levels"]["exchange"] = {
        "itself": {"evidence": {name: [by_node[m] for m in nodes] for name, nodes in ev.items()}}
    }
    chosen = candidates(lb, ask)
    for level, by_design in designs.items():
        ev, positives, sample = chosen[level]
        out["levels"][level] = {"_nodes": len(g.of_kind(level))}
        for design, text in by_design.items():
            texts = [text(n) for n in positives + sample]
            p, spent = await decide(client, q, texts)
            out["tokens"] += spent
            by_node = dict(zip(positives, p, strict=False))
            out["levels"][level][design] = {
                "evidence": {name: [by_node[n] for n in nodes] for name, nodes in ev.items()},
                "others": p[len(positives) :],
                "chars": sum(map(len, texts)) // len(texts),
            }
    return out


async def main() -> None:
    name, scale, conv_id, path = sys.argv[1:5]
    lb = Lab(name, scale, conv_id)
    asks = [a for a in lb.asks if a.groups][: int(sys.argv[5]) if len(sys.argv) > 5 else None]
    designs = items(lb)
    client = lab_client()
    try:
        with open(path, "w") as f:
            for ask in asks:
                f.write(json.dumps(await one(lb, client, designs, ask)) + "\n")
                f.flush()
    finally:
        await client.aclose()


asyncio.run(main())

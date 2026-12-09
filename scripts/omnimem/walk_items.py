"""The run's walk with another session item: sessions scored on a written item and opened on the
decision model's own score, everything below unchanged. Tells whether an item that ranks evidence
sessions better also brings more evidence into the context.

argv: results folder, scale, conversation id, written-items design, output jsonl."""

import asyncio
import dataclasses
import json
import sys

import replay
from lab import OUT, Lab, jsonl, run_client

from memtech.dmm.tree import GIST_RELEVANCE, labelled
from memtech.memgraph import walk
from memtech.memory import graph

CAP = {"subjects-1x": 660, "subjects-2x": 1320}


async def main() -> None:
    name, scale, conv_id, design, out = sys.argv[1:6]
    lb = Lab(name, scale, conv_id)
    g = lb.g
    label = "What one session of the user's past conversations dealt with"
    written = {
        r["session"]: " ".join(r["reply"].split())[: CAP[design]]
        for r in jsonl(OUT / f"items-{design}-{name}-c{conv_id}.jsonl")
    }
    item = {
        s: f"{labelled(label, g.date[s], written[g.ids[s]])}\n\n{GIST_RELEVANCE}"
        for s in g.of_kind("session")
    }
    wrap = walk.wrap
    walk.wrap = lambda g, level, n: item[n] if level == "session" else wrap(g, level, n)
    walk._screen = lambda g, ps, bm, model=None: ps  # the screen was fit on the topics item
    cfg = dataclasses.replace(graph.CONFIG, session_per_cost=False)
    client = run_client()
    scorer = walk.Live(client)
    try:
        with open(out, "w") as f:
            for ask in lb.asks:
                f.write(json.dumps(await replay.one(lb, scorer, ask, cfg)) + "\n")
                f.flush()
    finally:
        await client.aclose()


asyncio.run(main())

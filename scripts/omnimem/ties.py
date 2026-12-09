"""Does the order in which concurrent scoring requests complete explain why a replay differs from
its run? For each question whose replay differs, permute that order per level and look for the
run's exact context. argv: results folder, scale, conversation id, trace jsonl, output jsonl."""

import asyncio
import itertools
import json
import re
import sys

from lab import Lab, jsonl, run_client

from memtech.dmm.filter import _chunks
from memtech.memgraph import soft, walk
from memtech.memory import graph, recall


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class Permuted(walk.Live):
    """Returns each level's scores as if its requests had completed in a chosen order."""

    perm: dict[str, int] = {}

    async def score(self, g, q, level, nodes):
        out = await super().score(g, q, level, nodes)
        chunks = _chunks([walk.wrap(g, level, n) for n in nodes], 256, 80_000)
        orders = list(itertools.permutations(range(len(chunks))))
        order = orders[self.perm.get(level, 0) % len(orders)]
        self.chunks[level] = max(self.chunks.get(level, 0), len(chunks))
        return {nodes[j]: out[nodes[j]] for i in order for j in chunks[i]}


async def main() -> None:
    name, scale, conv_id, trace, out = sys.argv[1:6]
    drifted = [
        r["question_idx"] for r in jsonl(trace) if r["conv"] == conv_id and not r["matches_run"]
    ]
    lb = Lab(name, scale, conv_id)
    client = run_client()
    scorer = Permuted(client)
    try:
        with open(out, "w") as f:
            for ask in (a for a in lb.asks if a.idx in drifted):
                run = norm(
                    lb.saved[ask.idx]["search_context"]
                    .removeprefix("Conversation memories:")
                    .strip()
                )
                q = lb.question(ask.text)
                found, tried, distinct = None, 0, set()
                for ks, kb, kt, km in itertools.product(range(2), range(2), range(6), range(24)):
                    scorer.perm, scorer.chunks = (
                        {"session": ks, "block": kb, "thread": kt, "message": km},
                        {},
                    )
                    res = await soft.recall(lb.g, q, scorer, graph.CONFIG)
                    context = norm(graph.render(lb.g, res, lb.turn_of, recall.BUDGET)[0])
                    tried += 1
                    distinct.add(context)
                    if context == run:
                        found = scorer.perm
                        break
                f.write(
                    json.dumps(
                        {
                            "conv": conv_id,
                            "question_idx": ask.idx,
                            "reproduced": found is not None,
                            "order": found,
                            "tried": tried,
                            "distinct_contexts": len(distinct),
                            "chunks": scorer.chunks,
                        }
                    )
                    + "\n"
                )
                f.flush()
    finally:
        await client.aclose()


asyncio.run(main())

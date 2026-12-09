"""The exchange level of the signal ledger: does the decision model need the reply to recognise an
exchange, and are the keyword feeder's own exchanges the evidence?

For each question of one conversation: the feeder's exchanges and the evidence exchanges, scored
as the whole exchange and as the user's message alone. argv: results folder, scale, conversation
id, output jsonl."""

import asyncio
import json
import sys

from lab import Lab, decide, lab_client, split_of, user_item

from memtech.memgraph import walk
from memtech.memory import graph


async def main() -> None:
    name, scale, conv_id, out = sys.argv[1:5]
    lb = Lab(name, scale, conv_id)
    g = lb.g
    client = lab_client()
    scorer = walk.Live(client)
    try:
        with open(out, "w") as f:
            for ask in lb.asks:
                q = lb.question(ask.text)
                bm = await scorer.lexical(g, q)
                feeder = sorted(bm, key=lambda m: -bm[m])[: graph.CONFIG.lexical_k]
                ev = lb.evidence(ask)
                nodes = list(dict.fromkeys(feeder + [m for ms in ev.values() for m in ms]))
                whole, _ = await decide(client, q, [g.item[m] for m in nodes])
                user = [user_item(lb, m) for m in nodes]
                alone, _ = await decide(client, q, user)
                f.write(
                    json.dumps(
                        {
                            "conv": conv_id,
                            "split": split_of(conv_id),
                            "question_idx": ask.idx,
                            "dimension": ask.dimension,
                            "feeder": feeder,
                            "evidence": ev,
                            "whole": dict(zip(nodes, whole, strict=True)),
                            "user": dict(zip(nodes, alone, strict=True)),
                            "chars": {
                                "whole": sum(len(g.item[m]) for m in nodes) // len(nodes),
                                "user": sum(map(len, user)) // len(user),
                            },
                        }
                    )
                    + "\n"
                )
                f.flush()
    finally:
        await client.aclose()


asyncio.run(main())

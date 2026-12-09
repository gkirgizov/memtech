"""Replay a run's walk for every question of one conversation and place each evidence message on
its path: the first decision that dropped it, and what each level spent.

The filter's answers come from the run's cache, so a replay sees what the run saw.
argv: results folder, scale, conversation id, output jsonl, [read-path settings as JSON]."""

import asyncio
import dataclasses
import json
import re
import sys

from lab import Lab, run_client, split_of

from memtech.memgraph import soft, walk
from memtech.memory import graph, recall

STAGES = (
    "session not opened",
    "block not opened",
    "exchange not read",
    "scored below the floor",
    "displaced (context budget)",
    "in context",
)


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def ranks(p: dict) -> dict:
    return {k: i for i, k in enumerate(sorted(p, key=lambda k: -p[k]))}


async def one(lb: Lab, scorer: walk.Live, ask, cfg: soft.SoftConfig) -> dict:
    g = lb.g
    q = lb.question(ask.text)
    res = await soft.recall(g, q, scorer, cfg)
    bm = await scorer.lexical(g, q)
    context, entries = graph.render(g, res, lb.turn_of, recall.BUDGET)
    run = lb.saved[ask.idx]["search_context"].removeprefix("Conversation memories:").strip()
    exchanges = entries - len(res.rules_shown) - len(res.threads_shown)
    by_p = sorted(res.p_message.items(), key=lambda kv: -kv[1])  # render's order, stable on ties
    admitted = {m for m, _ in by_p[:exchanges]}

    ss = g.of_kind("session")
    screen = walk._screen(g, res.p_session, bm, cfg.screen_path) if len(ss) > 1 else {}
    s_rank, b_rank, m_rank = ranks(screen), ranks(res.p_block), ranks(res.p_message)
    lexical = sorted(bm, key=lambda m: -bm[m])[: cfg.lexical_k]
    noted = {b for t in res.threads_shown for b in g.children("provenance", [t])}

    evidence = []
    for name, nodes in lb.evidence(ask).items():
        for m in nodes:
            b = lb.parent[m]
            s = lb.parent[b]
            if m in admitted:
                stage = "in context"
            elif m in res.p_message:
                stage = (
                    "scored below the floor"
                    if res.p_message[m] < recall.FLOOR
                    else "displaced (context budget)"
                )
            elif b in res.blocks_opened:
                stage = "exchange not read"
            elif b in res.p_block:
                stage = "block not opened"
            else:
                stage = "session not opened"
            evidence.append(
                {
                    "group": name,
                    "session": g.ids[s],
                    "block": g.ids[b],
                    "stage": stage,
                    "session_p": round(res.p_session.get(s, -1), 4),
                    "session_rank": s_rank.get(s),
                    "session_opened": s in res.sessions_opened,
                    "block_by_keywords": any(lb.parent[x] == b for x in lexical),
                    "block_p": round(res.p_block.get(b, -1), 4),
                    "block_rank": b_rank.get(b),
                    "message_p": round(res.p_message.get(m, -1), 4),
                    "message_rank": m_rank.get(m),
                    "note_shown_from_block": b in noted,
                }
            )

    unit = soft._unit(g)
    cost = {s: soft._child_cost(g, "block", s) for s in ss}
    return {
        "conv": lb.conv_id,
        "split": split_of(lb.conv_id),
        "question_idx": ask.idx,
        "dimension": ask.dimension,
        "score": ask.score,
        "question": ask.text,
        "matches_run": norm(context) == norm(run),
        "widened": res.widened,
        "empty": res.empty,
        "tokens": res.tokens,
        "tokens_by_level": {
            "session": walk.est_tokens(g, "session", ss),
            "thread": walk.est_tokens(g, "thread", list(res.p_thread)),
            "block": walk.est_tokens(g, "block", list(res.p_block)),
            "message": walk.est_tokens(g, "message", list(res.p_message)),
        },
        "scored": {
            "session": len(ss),
            "thread": len(res.p_thread),
            "block": len(res.p_block),
            "message": len(res.p_message),
        },
        "opened": {"session": len(res.sessions_opened), "block": len(res.blocks_opened)},
        "unit": round(unit, 2),
        "allowance": {
            "session": cfg.shares["session"] * cfg.scan_budget,
            "block": cfg.shares["block"] * cfg.scan_budget * unit,
            "message": cfg.shares["message"] * cfg.scan_budget * unit,
        },
        "spent_opening": {
            "session": sum(cost[s] for s in res.sessions_opened),
            "block": sum(soft._child_cost(g, "message", b) for b in res.blocks_opened),
        },
        "session_cost_median": sorted(cost.values())[len(cost) // 2],
        "session_p_max": round(max(res.p_session.values(), default=0.0), 4),
        "session_p_distinct": len(set(res.p_session.values())),
        "shown": {
            "rules": len(res.rules_shown),
            "notes": len(res.threads_shown),
            "exchanges": exchanges,
        },
        "above_floor": sum(p >= recall.FLOOR for _, p in by_p),
        "context_chars": len(context),
        "notes_chars": sum(len(walk.thread_text(g, t)) for t in res.threads_shown),
        "evidence": evidence,
    }


async def main() -> None:
    name, scale, conv_id, out = sys.argv[1:5]
    cfg = dataclasses.replace(
        graph.CONFIG, **json.loads(sys.argv[5] if len(sys.argv) > 5 else "{}")
    )
    lb = Lab(name, scale, conv_id)
    client = run_client()
    scorer = walk.Live(client)
    try:
        with open(out, "w") as f:
            for ask in lb.asks:
                f.write(json.dumps(await one(lb, scorer, ask, cfg)) + "\n")
                f.flush()
    finally:
        await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())

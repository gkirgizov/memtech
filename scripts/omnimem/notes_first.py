"""A read shaped by the account of the first BEAM-10M run.

Sessions are decided on a written item and blocks on their notes. With a `facts` allowance the
single notes of the best blocks are judged too, and with a `feeder` the exchanges the keyword
feeder proposes, on the user's message alone. The context is filled with what clears the floor,
by score: quoted exchanges, and single notes (or whole blocks' notes) in order of time.

Offline, for one conversation: each question's context, what it cost, and where each evidence
group stopped. argv: results folder, scale, conversation id, output jsonl, [settings as JSON]."""

import asyncio
import json
import sys

from lab import (
    BLOCK_NOTES,
    SESSION_SUBJECTS,
    Lab,
    block_notes,
    cost,
    decide,
    lab_client,
    part,
    split_of,
    subjects,
    user_item,
)

from memtech.memgraph import walk
from memtech.memory import graph, recall

SETTINGS = {
    "tokens": 116_000,  # the run's median filter tokens a question
    "context": recall.BUDGET,
    "floor": recall.FLOOR,
    "sessions": "subjects-1x",
    "facts": 0,  # filter tokens kept for judging single notes of the best blocks; 0: whole blocks
    "feeder": 0,  # exchanges the keyword feeder proposes, judged on the user's message alone
    "reply": 1000,  # characters of a quoted exchange's reply
}
FACT = "A note on the user's past conversations"
HEADER = (
    "Notes on stretches of this user's earlier conversations with their AI assistant, written "
    "when the exchanges were stored, in order of time (p: the probability that the stretch bears "
    "on the request):\n\n"
)


def rules_side(lb: Lab) -> str:
    """The standing instructions every context opens with, whatever the question."""
    g, cfg = lb.g, graph.CONFIG
    p = g.flags.get(cfg.rules_flag) or g.flags.get("rule", {})
    shown, used = [], 0
    for m in sorted((m for m, v in p.items() if v >= cfg.rules_tau), key=lambda m: -p[m]):
        if used + len(walk.rule_text(g, m)) > cfg.rules_chars:
            break
        shown.append(m)
        used += len(walk.rule_text(g, m))
    lines = "\n".join(f"- ({g.date[m]}) {walk.rule_text(g, m)}" for m in shown)
    return f"Standing instructions the user gave in earlier sessions:\n{lines}" if shown else ""


def quote(lb: Lab, m: int, p: float, reply: int) -> str:
    """An exchange as the plugin quotes it, the reply cut shorter."""
    t = lb.turn_of[lb.g.ids[m]]
    out = f"[{t.timestamp[:16].replace('T', ' ')} · p {p:.2f}]\nUser: {recall._clip(t.text)}"
    if t.reply:
        out += f"\nAssistant: {t.reply if len(t.reply) <= reply else t.reply[:reply] + ' […]'}"
    return out


async def one(lb: Lab, scorer: walk.Live, ask, cfg: dict, written: dict, rules: str) -> dict:
    client, g, q = scorer.client, lb.g, lb.question(ask.text)
    floor = cfg["floor"]
    spent = billed = 0

    async def judge(items: list[str]) -> list[float]:
        nonlocal spent, billed
        p, tokens = await decide(client, q, items)
        billed += tokens
        spent += sum(map(cost, items))
        return p

    sessions = g.of_kind("session")
    kids = {s: g.children("child", [s]) for s in sessions}
    p_s = await judge([part(lb, SESSION_SUBJECTS, s, written[s]) for s in sessions])

    fed: list[int] = []
    if cfg["feeder"]:
        bm = await scorer.lexical(g, q)
        fed = sorted(bm, key=lambda m: -bm[m])[: cfg["feeder"]]
    p_fed = dict(zip(fed, await judge([user_item(lb, m) for m in fed]), strict=True))

    notes = {b: part(lb, BLOCK_NOTES, b, block_notes(lb, b)) for s in sessions for b in kids[s]}
    opened, allowance = [], cfg["tokens"] - spent - cfg["facts"]
    for s, _ in sorted(zip(sessions, p_s, strict=True), key=lambda sp: -sp[1]):
        c = sum(cost(notes[b]) for b in kids[s])
        if c <= allowance:
            opened.append(s)
            allowance -= c
    blocks = [b for s in opened for b in kids[s]]
    p_of = dict(zip(blocks, await judge([notes[b] for b in blocks]), strict=True))
    by_score = sorted(blocks, key=lambda b: -p_of[b])

    read: set[int] = set()  # blocks whose single notes were judged
    units = []  # (score, kind, key, text shown, characters it takes)
    if cfg["facts"]:
        facts, allowance = [], cfg["facts"]
        for b in by_score:
            rows = lb.facts.get(b, [])
            items = [part(lb, FACT, b, f"{r['thread']}: {r['fact']}") for r in rows]
            if sum(map(cost, items)) <= allowance:
                facts += [(b, k, x) for k, x in enumerate(items)]
                read.add(b)
                allowance -= sum(map(cost, items))
        for (b, k, _), p in zip(facts, await judge([x for _, _, x in facts]), strict=True):
            r = lb.facts[b][k]
            units.append((p, "note", (b, k), f"- {r['thread']}: {r['fact']}"))
    else:
        units = [(p_of[b], "block", (b, 0), block_notes(lb, b)) for b in blocks]
    units += [(p, "exchange", (m, 0), quote(lb, m, p, cfg["reply"])) for m, p in p_fed.items()]

    room = cfg["context"] - recall.units(HEADER) - (recall.units(rules) + 2 if rules else 0)
    room -= recall.units(recall.HEADER) + 2 if fed else 0
    shown: dict[int, dict[int, str]] = {}  # block -> the notes of it in the context
    quoted: dict[int, str] = {}
    for _, kind, (n, k), text in sorted((u for u in units if u[0] >= floor), key=lambda u: -u[0]):
        heading = 0 if kind == "exchange" or n in shown else len(g.date[n]) + 12
        if recall.units(text) + heading + 2 > room:
            continue
        room -= recall.units(text) + heading + 2
        if kind == "exchange":
            quoted[n] = text
        else:
            shown.setdefault(n, {})[k] = text
    stretches = []
    for b, ks in sorted(shown.items()):  # node order is time order
        head = f"[{g.date[b]}]" if cfg["facts"] else f"[{g.date[b]} · p {p_of[b]:.2f}]"
        stretches.append(head + "\n" + "\n".join(v for _, v in sorted(ks.items())))
    exchanges = [text for _, text in sorted(quoted.items(), key=lambda kv: -p_fed[kv[0]])]
    sides = [
        rules,
        recall.HEADER + "\n\n".join(exchanges) if exchanges else "",
        HEADER + "\n\n".join(stretches) if stretches else "",
    ]
    context = "\n\n".join(x for x in sides if x) if stretches or exchanges else ""

    passed = {u[2][0] for u in units if u[1] != "exchange" and u[0] >= floor}
    by_notes, by_feeder = {}, {}
    for name, ev in lb.evidence(ask, "block").items():
        if not any(lb.parent[b] in opened for b in ev):
            by_notes[name] = "session not opened"
        elif cfg["facts"] and not read & set(ev):
            by_notes[name] = "block's notes not read"
        elif not passed & set(ev):
            by_notes[name] = "under the floor"
        elif not set(shown) & set(ev):
            by_notes[name] = "displaced (context budget)"
        else:
            by_notes[name] = "in context"
    for name, ev in lb.evidence(ask).items():
        if set(quoted) & set(ev):
            by_feeder[name] = "in context"
        elif any(p_fed.get(m, 0.0) >= floor for m in ev):
            by_feeder[name] = "displaced (context budget)"
        elif set(fed) & set(ev):
            by_feeder[name] = "under the floor"
        else:
            by_feeder[name] = "not proposed"
    reached = {
        n: "in context" if "in context" in (by_notes[n], by_feeder[n]) else by_notes[n]
        for n in by_notes
    }
    return {
        "conv": lb.conv_id,
        "split": split_of(lb.conv_id),
        "question_idx": ask.idx,
        "dimension": ask.dimension,
        "score": ask.score,
        "question": ask.text,
        "tokens": spent,
        "tokens_billed": billed,
        "sessions_opened": len(opened),
        "blocks_scored": len(blocks),
        "blocks_read": len(read),
        "blocks_passed": len(passed),
        "blocks_shown": len(shown),
        "notes_shown": sum(map(len, shown.values())),
        "exchanges_quoted": len(quoted),
        "context_chars": len(context),
        "evidence_stages": reached,
        "by_notes": by_notes,
        "by_feeder": by_feeder,
        "context": context,
    }


async def main() -> None:
    name, scale, conv_id, out = sys.argv[1:5]
    cfg = SETTINGS | json.loads(sys.argv[5] if len(sys.argv) > 5 else "{}")
    lb = Lab(name, scale, conv_id)
    written, rules = subjects(lb, cfg["sessions"]), rules_side(lb)
    client = lab_client()
    scorer = walk.Live(client)
    try:
        with open(out, "w") as f:
            for ask in lb.asks:
                f.write(json.dumps(await one(lb, scorer, ask, cfg, written, rules)) + "\n")
                f.flush()
    finally:
        await client.aclose()


asyncio.run(main())

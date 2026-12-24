"""Default graph reader for long histories from the cost-controlled BEAM run.

Index only changed sessions in the background. At read time reserve a share for
scoring individual notes, and let the remaining budget determine session depth.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from collections import defaultdict

from memtech.dmm import data
from memtech.dmm.filter import RELEVANCE, _chunks, item_block, noul, query_block
from memtech.dmm.tree import GIST_RELEVANCE, labelled
from memtech.memgraph import build, walk
from memtech.memory import graph, recall, store

FILTER = 105_000
FACTS = 25_345
CAP = 660
SESSION = "What one session of the user's past conversations dealt with"
BLOCK = "Notes on consecutive messages of the user's past conversations"
FACT = "A note on the user's past conversations"
# Keep the validation header's UTF-16 length. Even a few extra characters change packing.
EXCHANGES = recall.HEADER.replace("earlier agent sessions", "earlier AI-assisted sessions")
HEADER = (
    "Notes on stretches of this user's earlier conversations with their AI assistant, written "
    "when the exchanges were stored, in order of time (p: the probability that the stretch bears "
    "on the request):\n\n"
)
SUBJECTS = (
    "Below are notes on one session of a long conversation between a user and their AI assistant."
    "\n\n{notes}\n\nList what this session dealt with, so that someone searching the conversation "
    "later can tell whether this session holds what they need. Name each specific thing: a tool or "
    "library with its version, a component, a file, a person, a metric with its value, a decision, "
    "a problem, an event with its date. Short phrases separated by semicolons, the most specific "
    "first. Leave out general themes that would fit any session of this conversation. At most "
    "{n} characters. Output only the list."
)


def enabled():
    return (
        os.environ.get(
            "MEMTECH_GRAPH_READ", "classic" if (store.HOME / "classic").is_file() else "combined"
        )
        == "combined"
    )


def lines(rows):
    return "\n".join(f"- {r['thread']}: {r['fact']}" for r in rows)


def prompts(q, state):
    blocks = defaultdict(list)
    for row in state["rows"]:
        blocks[row["block"]].append(row)
    sessions = defaultdict(list)
    for _, ids in graph.blocks(q):
        sessions[ids[0].split("_")[0]].extend(blocks[ids[0]])
    for sid, rows in sessions.items():
        prompt = SUBJECTS.format(notes=lines(rows), n=CAP) if rows else ""
        yield sid, hashlib.sha256(prompt.encode()).hexdigest(), prompt


def supported(q, state):
    return all(len(prompt) <= 250_000 for _, _, prompt in prompts(q, state))


def ready(q, state):
    saved = state.get("subjects", {})
    return all(saved.get(sid, {}).get("digest") == stamp for sid, stamp, _ in prompts(q, state))


async def index(project, q, state, http):
    if not supported(q, state):
        return
    saved = state.setdefault("subjects", {})
    for sid, stamp, prompt in prompts(q, state):
        if saved.get(sid, {}).get("digest") == stamp:
            continue
        text = " ".join((await graph._write(http, prompt)).split())[:CAP] if prompt else ""
        if prompt and not text:
            raise ValueError("empty session index")
        saved[sid] = dict(digest=stamp, text=text)
        graph._save(project, state)


async def score(client, q, texts):
    scores = [0.0] * len(texts)

    async def call(chunk):
        qs = {f"i{i}": {"type": "noul", "instructions": texts[i]} for i in chunk}
        answers, _, _ = await client.ask(query_block(q), qs)
        for i in chunk:
            scores[i] = noul(answers[f"i{i}"])

    await asyncio.gather(*(call(c) for c in _chunks(texts, 256, 80_000)))
    return scores


def cost(text):
    return len(text) // 4 + 8


def rules_side(g):
    cfg = graph.CONFIG
    p = g.flags.get(cfg.rules_flag) or g.flags.get("rule", {})
    used = 0
    rows = []
    for m in sorted((m for m, v in p.items() if v >= cfg.rules_tau), key=lambda m: -p[m]):
        text = walk.rule_text(g, m)
        used += len(text)
        if used > cfg.rules_chars:
            break
        rows.append(f"- ({g.date[m]}) {text}")
    return (
        "Standing instructions the user gave in earlier sessions:\n" + "\n".join(rows)
        if rows
        else ""
    )


def quote(t, p):
    out = f"[{t.timestamp[:16].replace('T', ' ')} · p {p:.2f}]\nUser: {recall._clip(t.text)}"
    if t.reply:
        reply = t.reply if len(t.reply) <= 1000 else t.reply[:1000] + " […]"
        out += f"\nAssistant: {reply}"
    return out


def pack(g, units, rules, budget):
    room = budget - recall.units(HEADER) - (recall.units(rules) + 2 if rules else 0)
    room -= recall.units(EXCHANGES) + 2
    shown = {}
    exchanges = []
    for p, b, k, text in sorted(units, key=lambda u: -u[0]):
        if p < recall.FLOOR:
            break
        heading = 0 if b is None or b in shown else len(g.date[b]) + 12
        size = recall.units(text) + heading + 2
        if size > room:
            continue
        room -= size
        if b is None:
            exchanges.append(text)
        else:
            shown.setdefault(b, {})[k] = text
    stretches = [
        f"[{g.date[b]}]\n" + "\n".join(v for _, v in sorted(ks.items()))
        for b, ks in sorted(shown.items())
    ]
    if not stretches and not exchanges:
        return "", 0
    parts = [rules]
    if exchanges:
        parts.append(EXCHANGES + "\n\n".join(exchanges))
    if stretches:
        parts.append(HEADER + "\n\n".join(stretches))
    return "\n\n".join(filter(None, parts)), len(exchanges) + sum(
        map(len, shown.values())
    ) + rules.count("\n-")


async def read(g, q, turn_of, state, client, budget):
    """Return None before any filter calls if this graph cannot fit the read plan."""

    def part(label, node, text):
        return f"{labelled(label, g.date[node], text)}\n\n{GIST_RELEVANCE}"

    facts = defaultdict(list)
    for r in state["rows"]:
        b = g.index.get(build.block_id(r["block"]))
        if b is not None:
            facts[b].append(r)
    if not facts:
        return None
    sessions = g.of_kind("session")
    kids = {s: g.children("child", [s]) for s in sessions}
    subjects = [part(SESSION, s, state["subjects"][g.ids[s]]["text"]) for s in sessions]
    bm = await walk.Live(client).lexical(g, q)
    fed = sorted(bm, key=lambda m: -bm[m])[:40]
    users = [
        item_block(data.Item(g.ids[m], "", g.payload[m].text, g.date[m])) + "\n\n" + RELEVANCE
        for m in fed
    ]
    allowance = FILTER - FACTS - sum(map(cost, subjects + users))
    notes = {b: part(BLOCK, b, lines(facts[b])) for s in sessions for b in kids[s]}
    costs = {s: sum(cost(notes[b]) for b in kids[s]) for s in sessions}
    if not any(costs[s] <= allowance and any(facts[b] for b in kids[s]) for s in sessions):
        return None
    ps, pu = await asyncio.gather(score(client, q, subjects), score(client, q, users))
    blocks = []
    for s, _ in sorted(zip(sessions, ps, strict=True), key=lambda pair: -pair[1]):
        if costs[s] <= allowance:
            blocks.extend(kids[s])
            allowance -= costs[s]
    pb = await score(client, q, [notes[b] for b in blocks])
    candidates = []
    allowance = FACTS
    for b, _ in sorted(zip(blocks, pb, strict=True), key=lambda pair: -pair[1]):
        rows = [(b, k, f"- {r['thread']}: {r['fact']}") for k, r in enumerate(facts[b])]
        items = [part(FACT, b, text[2:]) for _, _, text in rows]
        size = sum(map(cost, items))
        if size <= allowance:
            candidates.extend(zip(rows, items, strict=True))
            allowance -= size
    pf = await score(client, q, [item for _, item in candidates])
    units = [(p, *row) for (row, _), p in zip(candidates, pf, strict=True)]
    units.extend((p, None, m, quote(turn_of[g.ids[m]], p)) for m, p in zip(fed, pu, strict=True))
    return pack(g, units, rules_side(g), budget)

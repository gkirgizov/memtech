"""Build one conversation's graph from a benchmark history and the storage-time artifacts we
already have: the thread ledger (topic nodes with block provenance) and the rule flags.

Item texts match the earlier flat runs exactly, so a live walk hits the filter cache for every
(question, item) pair scored before.
"""

from __future__ import annotations

from collections import defaultdict

from memtech.dmm import data, ledger, rules
from memtech.dmm.need import canon
from memtech.dmm.run import HEAD, RESULTS, SESSION_HEAD, blocks, load_rows

from .store import Graph, Message, Thread


def conv_key(q: data.Question) -> str:
    return canon(q.turns[0].id).split("s")[0]


def conversations(variant: str) -> dict[str, list[data.Question]]:
    out: dict[str, list[data.Question]] = defaultdict(list)
    for q in data.load(variant):
        out[conv_key(q)].append(q)
    return dict(out)


def thread_id(conv: str, title: str) -> str:
    return f"{conv}/{title}"


def block_id(key: str) -> str:
    """Block keys are their first message's canonical id; the node id must not collide with it."""
    return f"block:{key}"


THEME_CAP = 600  # chars of a theme item, as measured in items.py


def build(
    variant: str,
    conv: str,
    q: data.Question,
    ledger_rows=None,
    rule_rows=None,
    xp=None,
    theme_rows=None,
) -> Graph:
    g = Graph(xp) if xp is not None else Graph()
    by_session: dict[str, list[data.Item]] = defaultdict(list)
    for t in q.turns:
        by_session[canon(t.session_id)].append(t)
    for sid, ts in by_session.items():
        heads = "\n".join(f"- {(t.text or t.reply)[:SESSION_HEAD]}" for t in ts)
        s = g.add(sid, "session", heads, ts[0].date)
        for pos, t in enumerate(ts):
            m = g.add(
                canon(t.id),
                "message",
                t.framed or t.text,
                t.date,
                Message(t.text, t.reply, t.date, sid, pos, framed=bool(t.framed)),
            )
            g.flags.setdefault("_session", {})[m] = float(s)
    for item, ids in blocks(q):
        heads = "\n".join(f"- {t[:HEAD]}" for t in _texts(q, ids))
        b = g.add(block_id(canon(ids[0])), "block", heads, item.date)
        g.link("child", g.index[canon(ids[0]).split("_")[0]], b)
        for i in ids:
            g.link("child", b, g.index[canon(i)])
    if ledger_rows is None:
        path = ledger.path(variant)
        ledger_rows = [r for r in load_rows(path)] if path.exists() else []
    facts: dict[str, list[dict]] = defaultdict(list)
    for r in ledger_rows:
        if r["conv"] == conv:
            facts[r["thread"]].append(r)
    for title, entries in facts.items():
        t = g.add(
            thread_id(conv, title),
            "thread",
            ledger.render(title, entries, ledger.THREAD_CHARS),
            entries[0]["date"],
            Thread(title, entries),
        )
        for b in dict.fromkeys(e["block"] for e in entries):
            if block_id(b) in g.index:
                g.link("provenance", t, g.index[block_id(b)])
    if rule_rows is None:
        path = rules.rules_path(variant)
        rule_rows = load_rows(path) if path.exists() else []
    g.flags["rule"] = {g.index[r["id"]]: r["rule"] for r in rule_rows if r["id"] in g.index}
    v2 = RESULTS / f"rules2-{variant}.jsonl"  # repair 3: strict flag, revised rules retired
    if v2.exists():
        g.flags["rule2"] = {
            g.index[r["id"]]: (0.0 if r["revised_by"] else r["rule"])
            for r in load_rows(v2)
            if r["id"] in g.index
        }
    if theme_rows is None:
        path = RESULTS / f"themes-{variant}.jsonl"
        theme_rows = load_rows(path) if path.exists() else []
    for r in theme_rows:
        if r["conv"] != conv:
            continue
        for name, titles in r["themes"].items():
            members = [g.index[thread_id(conv, t)] for t in titles if thread_id(conv, t) in g.index]
            if not members:
                continue
            item = f"Theme: {name}\nThreads: " + "; ".join(titles)
            node = g.add(f"{conv}/theme/{name}", "theme", item[:THEME_CAP])
            for m in members:
                g.link("member", node, m)
    return g


def _texts(q: data.Question, ids: list[str]) -> list[str]:
    by_id = {t.id: t.text or t.reply for t in q.turns}
    return [by_id[i] for i in ids]


def load_all(variant: str, ledger_name: str = "ledger") -> dict[str, tuple[Graph, list]]:
    lpath = ledger.path(variant).with_name(f"{ledger_name}-{variant}.jsonl")
    lrows = load_rows(lpath) if lpath.exists() else []
    rrows = load_rows(rules.rules_path(variant)) if rules.rules_path(variant).exists() else []
    tpath = RESULTS / f"themes-{variant}.jsonl"
    trows = load_rows(tpath) if tpath.exists() else []
    out = {}
    for conv, qs in conversations(variant).items():
        out[conv] = (build(variant, conv, qs[0], lrows, rrows, None, trows), qs)
    return out

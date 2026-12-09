"""Recall as parallel walks over the index graph, merged under one budget.

Feeders run concurrently and each proposes candidate blocks: the temporal walk (session screen →
blocks of the opened sessions), the thread feeder (threads the filter rates relevant → the blocks
their facts came from) and the lexical feeder (BM25 top messages → their blocks). Block heads of
the candidates are scored, the opened blocks' messages are scored, and the context is filled by
calibrated probability: a standing-rules slot, relevant threads in full, then messages. An empty
context when nothing clears the gate.
"""

from __future__ import annotations

import asyncio
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from memtech.dmm import data, ledger, screen
from memtech.dmm.filter import RELEVANCE, SystemOne, _chunks, item_block, noul, query_block
from memtech.dmm.need import canon
from memtech.dmm.run import RESULTS, load_rows
from memtech.dmm.tree import GIST_RELEVANCE, labelled

from .store import Graph, Message, Thread

LEVELS = ("message", "block", "session", "thread", "theme")
BLOCK_LABEL = "The openings of consecutive messages the user sent"


class MissingScores(Exception):
    def __init__(self, level: str, qid: str, n: int):
        super().__init__(f"{level} scores missing for {qid} ({n} nodes)")
        self.level, self.qid, self.n = level, qid, n


class Scorer(Protocol):
    async def score(self, g: Graph, q: data.Question, level: str, nodes: Sequence[int]) -> dict:
        """node -> P(relevant to q) for index nodes of one level."""

    async def lexical(self, g: Graph, q: data.Question) -> dict[int, float]:
        """message node -> BM25 score over the conversation."""


def wrap(g: Graph, level: str, node: int) -> str:
    """The filter question for one index node, identical to the earlier runs' item texts."""
    text, date = g.item[node], g.date[node]
    m = g.payload.get(node)
    if level == "message" and isinstance(m, Message) and m.framed:
        return text
    if level == "message":
        return f"{item_block(data.Item(g.ids[node], '', text, date))}\n\n{RELEVANCE}"
    if level == "session":
        return f"{item_block(data.Item(g.ids[node], '', text, date))}\n\n{RELEVANCE}"
    if level == "block":
        return f"{labelled(BLOCK_LABEL, date, text)}\n\n{GIST_RELEVANCE}"
    return f"{text}\n\n{ledger.RELEVANCE}"  # thread and theme items


def est_tokens(g: Graph, level: str, nodes: Sequence[int]) -> int:
    return sum(len(wrap(g, level, n)) // 4 + 8 for n in nodes)


class Cached:
    """Scores from earlier run rows; raises MissingScores where a level was never scored."""

    FILES = {
        "message": "{v}-turn-jev.jsonl",
        "block": "{v}-route-h1.jsonl",
        "session": "{v}-shead-jev.jsonl",
        "thread": "{v}-ledger-jev.jsonl",
        "theme": "{v}-graph-theme.jsonl",
        "lexical": "{v}-turn-bm25-norm.jsonl",
    }

    def __init__(self, variant: str, ledger_name: str = "ledger", session_gran: str = "shead"):
        self.variant = variant
        self.rows: dict[str, dict[str, dict]] = {}
        for level, name in self.FILES.items():
            if level == "thread":
                name = f"{{v}}-{ledger_name}-jev.jsonl"
            if level == "session":
                name = f"{{v}}-{session_gran}-jev.jsonl"
            path = RESULTS / name.format(v=variant)
            rows = load_rows(path) if path.exists() else []
            key = "pb" if level == "block" else "scores"
            self.rows[level] = {r["qid"]: r[key] for r in rows if key in r}
            # scores a hybrid run added live for this level (per ledger for threads)
            tag = f"{ledger_name}-thread" if level == "thread" else level
            extra = RESULTS / f"{variant}-graph-{tag}.jsonl"
            if extra.exists():
                for r in load_rows(extra):
                    self.rows[level].setdefault(r["qid"], {}).update(r["scores"])

    def _lookup(self, g: Graph, q: data.Question, level: str, nodes: Sequence[int]) -> dict:
        s = self.rows[level].get(q.qid)
        if s is None:
            raise MissingScores(level, q.qid, len(nodes))
        conv = canon(q.turns[0].id).split("s")[0]
        if level == "thread":
            by_node = {g.index.get(f"{conv}/{t}"): p for t, p in s.items()}
        elif level == "theme":
            by_node = {g.index.get(f"{conv}/theme/{t}"): p for t, p in s.items()}
        elif level == "block":
            by_node = {g.index.get(f"block:{canon(k)}"): p for k, p in s.items()}
        else:
            by_node = {g.index.get(canon(k)): p for k, p in s.items()}
        out = {n: by_node[n] for n in nodes if n in by_node}
        if len(out) < len(nodes) and level not in ("thread", "theme"):  # thin threads unscored
            raise MissingScores(level, q.qid, len(nodes) - len(out))
        return out

    async def score(self, g, q, level, nodes):
        return self._lookup(g, q, level, nodes)

    async def lexical(self, g, q):
        return self._lookup(g, q, "lexical", g.of_kind("message"))


class Live:
    """The filter over the wire, same item texts as the cached runs (so cached pairs are free)."""

    def __init__(self, client: SystemOne):
        self.client = client
        self.tokens = 0
        self.requests = 0
        self._bm25: dict[int, object] = {}

    async def score(self, g, q, level, nodes):
        texts = [wrap(g, level, n) for n in nodes]
        out: dict[int, float] = {}

        async def call(chunk: list[int]) -> None:
            qs = {f"i{j}": {"type": "noul", "instructions": texts[j]} for j in chunk}
            answers, tok, _ = await self.client.ask(query_block(q), qs)
            self.tokens += tok
            self.requests += 1
            out.update({nodes[j]: noul(answers[f"i{j}"]) for j in chunk})

        await asyncio.gather(*(call(c) for c in _chunks(texts, 256, 80_000)))
        return {
            n: out[n] for n in nodes
        }  # asked order: ties must not rank by which request returned first

    async def lexical(self, g, q):
        import re

        from rank_bm25 import BM25Okapi

        word = re.compile(r"\w+")
        msgs = g.of_kind("message")
        if id(g) not in self._bm25:
            docs = [word.findall(g.item[m].lower()) or [""] for m in msgs]
            self._bm25[id(g)] = BM25Okapi(docs)
        scores = self._bm25[id(g)].get_scores(word.findall(q.question.lower()))
        return dict(zip(msgs, map(float, scores), strict=True))


class Hybrid:
    """Cached scores where they exist, the live filter for the rest; new scores are appended to
    `{variant}-graph-{level}.jsonl` so the next offline run finds them."""

    def __init__(
        self, variant: str, client: SystemOne, ledger_name: str = "ledger", session_gran="shead"
    ):
        self.cached = Cached(variant, ledger_name, session_gran)
        self.live = Live(client)
        self.variant = variant
        self.session_gran = session_gran
        self.ledger_name = ledger_name
        for level in LEVELS:
            path = self._path(level)
            if path.exists():
                for r in load_rows(path):
                    self.cached.rows[level].setdefault(r["qid"], {}).update(r["scores"])

    async def score(self, g, q, level, nodes):
        try:
            return await self.cached.score(g, q, level, nodes)
        except MissingScores:
            if level == "session" and self.session_gran != "shead":
                # the graph holds only the openings item; scoring it would pass for the other
                raise RuntimeError(
                    f"no {self.session_gran} session scores for {q.qid}: run `python -m "
                    f"memtech.dmm.run filter jev --variant {self.variant} "
                    f"--gran {self.session_gran}` first"
                ) from None
        have = self.cached.rows[level].get(q.qid, {})
        known = {n: have[k] for n, k in ((n, _row_key(g, level, n)) for n in nodes) if k in have}
        fresh = await self.live.score(g, q, level, [n for n in nodes if n not in known])
        with self._path(level).open("a") as fh:
            row = {"qid": q.qid, "scores": {_row_key(g, level, n): p for n, p in fresh.items()}}
            fh.write(json.dumps(row) + "\n")
        self.cached.rows[level].setdefault(q.qid, {}).update(row["scores"])
        return {**known, **fresh}

    async def lexical(self, g, q):
        try:
            return await self.cached.lexical(g, q)
        except MissingScores:
            return await self.live.lexical(g, q)

    def _path(self, level: str) -> Path:
        tag = f"{self.ledger_name}-thread" if level == "thread" else level
        return RESULTS / f"{self.variant}-graph-{tag}.jsonl"


def _row_key(g: Graph, level: str, node: int) -> str:
    """Row keys match the earlier runs: block keys without the node prefix, thread titles."""
    nid = g.ids[node]
    if level == "block":
        return nid.removeprefix("block:")
    if level == "theme":
        return nid.split("/theme/", 1)[1]
    if level == "thread":
        return nid.split("/", 1)[1]
    return nid


@dataclass
class Config:
    """Defaults chosen on BEAM-1M dev single-fact coverage (see evaluate.py's sweep)."""

    sessions: float | None = 0.2  # share of sessions the screen opens; None = no temporal walk
    thread_k: int | None = 5  # threads whose provenance blocks become candidates; None = off
    theme_k: int | None = None  # open only the threads under the top-k themes; None = scan all
    thread_tau: float = 0.5  # threads shown in full in the context
    lexical_k: int | None = 20  # BM25 messages fed as candidates; None = off
    block_tau: float = 0.5
    block_min: int = 4
    budget: int = 16000
    thread_share: float = 0.5  # of the budget threads may take
    share_per_thread: float | None = 0.1  # each relevant thread adds this much, to thread_share
    rules_chars: int = 2000
    rules_tau: float = 0.5
    gate: float = 0.3
    widen: float | None = 2.5  # before an empty context, widen every feeder by this factor once


@dataclass
class Result:
    p_message: dict[int, float] = field(default_factory=dict)
    p_block: dict[int, float] = field(default_factory=dict)
    p_session: dict[int, float] = field(default_factory=dict)
    p_thread: dict[int, float] = field(default_factory=dict)
    p_theme: dict[int, float] = field(default_factory=dict)
    themes_opened: list[int] = field(default_factory=list)
    sessions_opened: list[int] = field(default_factory=list)
    blocks_opened: list[int] = field(default_factory=list)
    threads_shown: list[int] = field(default_factory=list)
    rules_shown: list[int] = field(default_factory=list)
    messages_shown: list[int] = field(default_factory=list)
    tokens: int = 0
    empty: bool = False
    widened: bool = False
    flat: bool = False  # the history cost less to read whole than to walk

    @property
    def ranked(self) -> list[int]:
        return sorted(self.p_message, key=lambda n: -self.p_message[n])


def _screen(
    g: Graph, ps: dict[int, float], bm: dict[int, float], model=screen.MODEL
) -> dict[int, float]:
    """The trained session screen (screen.json, or the model fit for another session item)."""
    sess_of = g.flags["_session"]
    by_session: dict[int, list[float]] = {s: [] for s in ps}
    for m, s in sess_of.items():
        by_session[int(s)].append(bm.get(m, 0.0))
    top = max(max(v) for v in by_session.values()) or 1.0
    s_max, n = max(ps.values()), len(ps)
    s_rank = {k: i for i, k in enumerate(sorted(ps, key=lambda k: -ps[k]))}
    b_rank = {k: i for i, k in enumerate(sorted(by_session, key=lambda k: -max(by_session[k])))}
    f = {}
    for k in ps:
        v = sorted(by_session[k], reverse=True)
        f[k] = [
            ps[k],
            s_max - ps[k],
            s_rank[k] / n,
            v[0] / top,
            sum(v[:3]) / len(v[:3]) / top,
            b_rank[k] / n,
            math.log(len(v)),
        ]
    return screen.score(f, model)


def expand(p: dict[int, float], tau: float, k_min: int) -> list[int]:
    ranked = sorted(p, key=lambda k: -p[k])
    return [k for n, k in enumerate(ranked) if n < k_min or p[k] >= tau]


async def recall(g: Graph, q: data.Question, scorer: Scorer, cfg: Config) -> Result:
    res = Result()
    block_of = g.parent_of()
    candidates: set[int] = set()
    lexical_messages: list[int] = []

    async def temporal() -> None:
        sessions = g.of_kind("session")
        if len(sessions) <= 1:
            res.sessions_opened = sessions
        else:
            ps = await scorer.score(g, q, "session", sessions)
            res.p_session = ps
            res.tokens += est_tokens(g, "session", sessions)
            bm = await scorer.lexical(g, q)
            p = _screen(g, ps, bm)
            ranked = sorted(p, key=lambda k: -p[k])
            res.sessions_opened = ranked[: max(1, round(cfg.sessions * len(ranked)))]
        candidates.update(g.children("child", res.sessions_opened))

    async def thread() -> None:
        threads = [t for t in g.of_kind("thread") if len(g.payload[t].facts) >= ledger.MIN_FACTS]
        themes = g.of_kind("theme")
        if cfg.theme_k is not None and themes:
            pth = await scorer.score(g, q, "theme", themes)
            res.p_theme = pth
            res.tokens += est_tokens(g, "theme", list(pth))
            top = sorted(pth, key=lambda k: -pth[k])[: cfg.theme_k]
            res.themes_opened = top
            threads = sorted(set(threads) & set(g.children("member", top)))
        if not threads:
            return
        pt = await scorer.score(g, q, "thread", threads)
        res.p_thread = pt
        res.tokens += est_tokens(g, "thread", list(pt))
        top = sorted(pt, key=lambda k: -pt[k])[: cfg.thread_k]
        candidates.update(g.children("provenance", top))

    async def lexical() -> None:
        bm = await scorer.lexical(g, q)
        top = sorted(bm, key=lambda k: -bm[k])[: cfg.lexical_k]
        lexical_messages.extend(top)
        candidates.update(block_of[m] for m in top)

    feeders = []
    if cfg.sessions is not None:
        feeders.append(temporal())
    if cfg.thread_k is not None:
        feeders.append(thread())
    if cfg.lexical_k is not None:
        feeders.append(lexical())
    await asyncio.gather(*feeders)
    await _blocks_and_messages(g, q, scorer, cfg, res, candidates, lexical_messages)
    if cfg.widen and max(res.p_message.values(), default=0.0) < cfg.gate:
        wide = Config(
            sessions=min(1.0, cfg.sessions * cfg.widen) if cfg.sessions else None,
            thread_k=cfg.thread_k,
            lexical_k=round(cfg.lexical_k * cfg.widen) if cfg.lexical_k else None,
            block_min=round(cfg.block_min * cfg.widen),
            block_tau=cfg.block_tau,
        )
        res.widened = True
        if wide.sessions is not None and res.p_session:
            bm = await scorer.lexical(g, q)
            p = _screen(g, res.p_session, bm)
            ranked = sorted(p, key=lambda k: -p[k])
            res.sessions_opened = ranked[: max(1, round(wide.sessions * len(ranked)))]
            candidates.update(g.children("child", res.sessions_opened))
        if wide.lexical_k is not None:
            bm = await scorer.lexical(g, q)
            top = sorted(bm, key=lambda k: -bm[k])[: wide.lexical_k]
            lexical_messages.extend(top)
            candidates.update(block_of[m] for m in top)
        await _blocks_and_messages(g, q, scorer, wide, res, candidates, lexical_messages)
    assemble(g, q, res, cfg)
    return res


async def _blocks_and_messages(g, q, scorer, cfg, res, candidates, lexical_messages) -> None:
    cand = sorted(candidates - set(res.p_block))
    if cand:
        pb = await scorer.score(g, q, "block", cand)
        res.p_block.update(pb)
        res.tokens += est_tokens(g, "block", cand)
    res.blocks_opened = expand(res.p_block, cfg.block_tau, cfg.block_min)
    wanted = set(g.children("child", res.blocks_opened)) | set(lexical_messages)
    to_score = sorted(wanted - set(res.p_message))
    if to_score:
        res.p_message.update(await scorer.score(g, q, "message", to_score))
        res.tokens += est_tokens(g, "message", to_score)


def assemble(g: Graph, q: data.Question, res: Result, cfg: Config) -> None:
    """Fill the context: rules slot, relevant threads in full, then messages by P."""
    from memtech.dmm import qa

    top_m = max(res.p_message.values(), default=0.0)
    top_t = max(res.p_thread.values(), default=0.0)
    if top_m < cfg.gate and top_t < cfg.thread_tau:
        res.empty = True
        return
    rule_p = g.flags.get("rule", {})
    flagged = sorted((m for m, p in rule_p.items() if p >= cfg.rules_tau), key=lambda m: -rule_p[m])
    used = 0
    for m in flagged:
        if used + len(g.item[m]) > cfg.rules_chars:
            break
        res.rules_shown.append(m)
        used += len(g.item[m])
    size = 0
    relevant = [t for t in res.p_thread if res.p_thread[t] >= cfg.thread_tau]
    share = cfg.thread_share
    if cfg.share_per_thread is not None:
        share = min(cfg.thread_share, cfg.share_per_thread * len(relevant))
    for t in sorted(relevant, key=lambda k: -res.p_thread[k]):
        text = thread_text(g, t)
        if size + len(text) > cfg.budget * share:
            continue
        res.threads_shown.append(t)
        size += len(text) + 2
    qid_of = {canon(t.id): t.id for t in q.turns}
    ranked_ids = [qid_of[g.ids[n]] for n in res.ranked if n not in set(res.rules_shown)]
    _, chosen = qa.context(q, ranked_ids, cfg.budget - size - used)
    res.messages_shown = [g.index[canon(i)] for i in chosen]


def rule_text(g: Graph, m: int) -> str:
    """What the user wrote: a framed item also carries the reply and the filter's question."""
    p = g.payload.get(m)
    return p.text if isinstance(p, Message) and p.framed else g.item[m]


def thread_text(g: Graph, t: int) -> str:
    th = g.payload[t]
    assert isinstance(th, Thread)
    return ledger.render(th.title, th.facts)


def context_text(g: Graph, q: data.Question, res: Result) -> str:
    from memtech.dmm import qa

    if res.empty:
        return ""
    qid_of = {canon(t.id): t.id for t in q.turns}
    parts = []
    if res.rules_shown:
        rules = "\n".join(f"- ({g.date[m]}) {rule_text(g, m)}" for m in res.rules_shown)
        parts.append(f"### Standing instructions from the user\n{rules}\n")
    if res.threads_shown:
        shown = "\n\n".join(thread_text(g, t) for t in res.threads_shown)
        parts.append(f"### Topic threads (dated notes)\n{shown}\n")
    ranked_ids = [qid_of[g.ids[n]] for n in res.messages_shown]
    parts.append(qa.context(q, ranked_ids, 10**9)[0])
    return "\n".join(parts)


def summary(res: Result) -> dict:
    return {
        "sessions_opened": len(res.sessions_opened),
        "blocks_opened": len(res.blocks_opened),
        "messages_scored": len(res.p_message),
        "threads_shown": len(res.threads_shown),
        "threads_scored": len(res.p_thread),
        "themes_opened": len(res.themes_opened),
        "rules_shown": len(res.rules_shown),
        "tokens": res.tokens,
        "empty": res.empty,
        "widened": res.widened,
    }


def dumps(res: Result) -> str:
    return json.dumps(summary(res))

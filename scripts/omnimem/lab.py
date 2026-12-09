"""Loaders for analysing an OmniMemEval BEAM run of the graph backend: the harness's conversations
and questions, the store the run built, and where each evidence message sits in it.

Run with the harness's Python. OMNIMEMEVAL and MEMTECH_STATE_DIR override the default locations.
"""

from __future__ import annotations

import dataclasses
import json
import os
import sys
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HARNESS = Path(os.environ.get("OMNIMEMEVAL", REPO / "data/vendor/OmniMemEval"))
STATE = Path(os.environ.get("MEMTECH_STATE_DIR", REPO / "data/omnimem/state-beam10m-graph"))
OUT = REPO / "data/omnimem"
sys.path[:0] = [str(REPO / "src"), str(HARNESS / "scripts/beam"), str(HARNESS / "scripts")]
os.environ.setdefault("OPENROUTER_API_KEY", os.environ.get("OPENROUTER_API", ""))

from beam_ingestion import flatten_session  # noqa: E402
from beam_search import parse_probing_questions  # noqa: E402

from memtech.dmm import data  # noqa: E402
from memtech.dmm.filter import (  # noqa: E402
    RELEVANCE,
    SystemOne,
    _chunks,
    item_block,
    noul,
    query_block,
)
from memtech.dmm.omnimem import FORMATS  # noqa: E402
from memtech.dmm.tree import GIST_RELEVANCE, labelled  # noqa: E402
from memtech.memgraph import build as gbuild  # noqa: E402
from memtech.memory import graph, recall, store  # noqa: E402

FILES = {"100k": "beam_100k.json", "10m": "beam_10m_10m.json"}
SPLIT = {"dev": ("1", "2", "4"), "val": ("3", "5")}  # BEAM-10M; conversations 6-10 are the test set


def jsonl(path) -> list[dict]:
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def split_of(conv_id: str) -> str:
    return next((name for name, ids in SPLIT.items() if conv_id in ids), "test")


def _flat(v) -> list:
    return [y for x in v for y in _flat(x)] if isinstance(v, list) else [v]


def groups(ids) -> dict[str, list[str]]:
    """Evidence a question needs, as named groups of message ids: every group must be found."""
    if isinstance(ids, dict):
        return {g: [str(i) for i in _flat(v)] for g, v in ids.items()}
    if isinstance(ids, list) and any(isinstance(x, list) for x in ids):
        return {f"event{k + 1}": [str(i) for i in _flat(x)] for k, x in enumerate(ids)}
    return {"evidence": [str(i) for i in _flat(ids)]} if ids else {}


@dataclass
class Ask:
    idx: int
    dimension: str
    text: str
    groups: dict[str, list[str]]  # BEAM message ids
    score: float | None  # the run's nugget score


@dataclass
class Lab:
    """One conversation of one run. The graph is built once: it does not depend on the question."""

    name: str  # results folder, memtech-<version>
    scale: str
    conv_id: str

    @cached_property
    def conv(self) -> dict:
        with open(HARNESS / "data/beam" / FILES[self.scale]) as f:
            return next(
                c
                for c in map(json.loads, filter(str.strip, f))
                if str(c["conversation_id"]) == self.conv_id
            )

    def _by_question(self, filename: str) -> dict[int, dict]:
        with open(HARNESS / "results/beam" / self.name / filename) as f:
            saved = json.load(f)
        mine = [e for es in saved.values() for e in es if str(e["conv_id"]) == self.conv_id]
        return {e["question_idx"]: e for e in mine}

    @cached_property
    def judged(self) -> dict[int, dict]:
        return self._by_question("memtech_beam_judged.json")

    @cached_property
    def saved(self) -> dict[int, dict]:
        return self._by_question("memtech_beam_search_results.json")

    @cached_property
    def asks(self) -> list[Ask]:
        pairs = [(d, q) for d, qs in parse_probing_questions(self.conv).items() for q in qs]
        return [
            Ask(
                i,
                d,
                q["question"],
                groups(q.get("source_chat_ids", [])),
                self.judged.get(i, {}).get("nugget_score"),
            )
            for i, (d, q) in enumerate(pairs)
        ]

    @cached_property
    def messages(self) -> dict[str, dict]:
        return {str(m.get("id")): m for s in self.conv["chat"] for m in flatten_session(s)}

    @cached_property
    def project(self) -> str:
        return f"beam_exp_user_{self.name.removeprefix('memtech-')}_{self.conv_id}"

    @cached_property
    def turns(self) -> list:
        store.HOME = STATE
        return store.turns(self.project)

    @cached_property
    def today(self) -> str:
        return max(t.date for t in self.turns)

    @cached_property
    def state(self) -> dict:
        store.HOME = STATE
        return graph._load(self.project)

    @cached_property
    def _built(self):
        q, turn_of = graph.question(self.turns, "", self.today)
        rules = [{"id": k, "rule": v} for k, v in self.state["rules"].items()]
        g = gbuild.build("plugin", graph.CONV, q, self.state["rows"], rules, theme_rows=[])
        openings = {s: g.item[s] for s in g.of_kind("session")}
        graph._topics(g, self.state["rows"])
        return q, turn_of, g, openings

    @property
    def g(self):
        return self._built[2]

    @property
    def turn_of(self) -> dict:
        return self._built[1]

    @property
    def openings(self) -> dict[int, str]:
        """Each session's item before the topics replaced it: 60 characters of every message."""
        return self._built[3]

    def question(self, text: str) -> data.Question:
        return dataclasses.replace(self._built[0], question=text)

    @cached_property
    def parent(self) -> dict[int, int]:
        return self.g.parent_of()

    @cached_property
    def node_of(self) -> dict[str, int]:
        """BEAM message id -> the stored exchange holding it. A reply belongs to the user message
        before it; a reply that follows another reply was not stored."""
        g = self.g
        by_turn = {
            (t.session, t.index): g.index[gbuild.canon(iid)] for iid, t in self.turn_of.items()
        }
        # ingestion order: the adapter adds a running second to each session's date, and BEAM dates
        # one session out of order (conversation 5 opens on March-31-2025, then July 2024)
        chrono = sorted(self.turns, key=lambda t: tuple(map(int, t.timestamp[11:19].split(":"))))
        out, k, prev = {}, -1, None
        for s in self.conv["chat"]:
            prev = None
            for m in flatten_session(s):
                if m["role"] == "user":
                    k += 1
                if m["role"] == "user" or prev == "user":
                    t = chrono[k]
                    assert m["role"] != "user" or t.text == FORMATS["beam"].clean(m["content"]), (
                        m.get("id")
                    )
                    out[str(m.get("id"))] = by_turn[(t.session, t.index)]
                prev = m["role"]
        assert k + 1 == len(chrono), (k + 1, len(chrono))
        return out

    def evidence(self, ask: Ask, level: str = "message") -> dict[str, list[int]]:
        """Each evidence group's nodes at `level` (message, block or session), without repeats."""
        up = {"message": 0, "block": 1, "session": 2}[level]
        out = {}
        for name, ids in ask.groups.items():
            nodes = [self.node_of[i] for i in ids if i in self.node_of]
            for _ in range(up):
                nodes = [self.parent[n] for n in nodes]
            if nodes:
                out[name] = list(dict.fromkeys(nodes))
        return out

    @cached_property
    def facts(self) -> dict[int, list[dict]]:
        """Block node -> the notes written for it, in writing order."""
        out: dict[int, list[dict]] = {}
        for r in self.state["rows"]:
            b = self.g.index.get(gbuild.block_id(r["block"]))
            if b is not None:
                out.setdefault(b, []).append(r)
        return out


def run_client() -> SystemOne:
    """The filter with the run's own cache, so a replayed walk sees the answers the run saw."""
    store.HOME = STATE
    return graph._client()


def lab_client() -> SystemOne:
    return SystemOne(
        "https://openrouter.ai/api",
        recall.MODEL,
        recall._key_env(),
        cache_path=OUT / "lab-cache.sqlite",
        concurrency=8,
    )


async def decide(client: SystemOne, q: data.Question, items: list[str]) -> tuple[list[float], int]:
    """The decision model's probability for each item under `q` -> (probabilities, tokens)."""
    import asyncio

    out: list[float] = [0.0] * len(items)
    spent = 0

    async def call(chunk: list[int]) -> None:
        nonlocal spent
        qs = {f"i{j}": {"type": "noul", "instructions": items[j]} for j in chunk}
        answers, tokens, _ = await client.ask(query_block(q), qs)
        spent += tokens
        for j in chunk:
            out[j] = noul(answers[f"i{j}"])

    await asyncio.gather(*(call(c) for c in _chunks(items, 256, 80_000)))
    return out, spent


NEGATIVES = {"block": 150, "session": 30}


def candidates(lb: Lab, ask: Ask) -> dict[str, tuple[dict[str, list[int]], list[int], list[int]]]:
    """level -> (evidence groups, their nodes, sampled other nodes): the fixed set every item
    design is judged on."""
    import random

    rng = random.Random(f"{lb.conv_id}-{ask.idx}")
    out = {}
    for level, n in NEGATIVES.items():
        ev = lb.evidence(ask, level)
        positives = list(dict.fromkeys(x for nodes in ev.values() for x in nodes))
        pool = [x for x in lb.g.of_kind(level) if x not in set(positives)]
        out[level] = (ev, positives, rng.sample(pool, min(n, len(pool))))
    return out


BLOCK_NOTES = "Notes on consecutive messages of the user's past conversations"
SESSION_SUBJECTS = "What one session of the user's past conversations dealt with"
SUBJECTS_CHARS = {"subjects-1x": 660, "subjects-2x": 1320}  # 660: the topics item's mean length


def cost(item: str) -> int:
    """Filter tokens of one item, as the walk estimates them."""
    return len(item) // 4 + 8


def part(lb: Lab, label: str, node: int, text: str) -> str:
    """An item that stands for a part of the conversation, with the question asked of it."""
    return f"{labelled(label, lb.g.date[node], text)}\n\n{GIST_RELEVANCE}"


def block_notes(lb: Lab, block: int) -> str:
    return "\n".join(f"- {r['thread']}: {r['fact']}" for r in lb.facts.get(block, []))


def subjects(lb: Lab, design: str = "subjects-1x") -> dict[int, str]:
    """Session -> its written subjects item, cut to the design's length (items.py writes them)."""
    written = {
        r["session"]: r["reply"]
        for r in jsonl(OUT / f"items-{design}-{lb.name}-c{lb.conv_id}.jsonl")
    }
    cap = SUBJECTS_CHARS[design]
    return {s: " ".join(written[lb.g.ids[s]].split())[:cap] for s in lb.g.of_kind("session")}


def user_item(lb: Lab, m: int) -> str:
    """An exchange as its user's message alone: recognised more often than with the reply (91% of
    evidence groups against 78% on BEAM-10M dev) at a seventh of the tokens."""
    g = lb.g
    return f"{item_block(data.Item(g.ids[m], '', g.payload[m].text, g.date[m]))}\n\n{RELEVANCE}"

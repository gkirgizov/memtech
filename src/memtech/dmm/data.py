"""LongMemEval loading in the paper's retrieval units, plus the fixed dev/test split.

Unit ids and gold labels follow LongMemEval's `process_item_flat_index`: a turn item is one
user utterance with id `<session>_<turn_index+1>`; an id containing "answer" is gold.
"""

from __future__ import annotations

import dataclasses
import json
import random
from collections import defaultdict
from functools import cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "longmemeval"
FILES = {
    "oracle": "longmemeval_oracle.json",
    "s": "longmemeval_s_cleaned.json",
    "m": "longmemeval_m_cleaned.json",
}


@dataclasses.dataclass
class Scored:
    scores: list[float]
    is_prob: bool = False
    tokens: int = 0
    usd: float = 0.0
    requests: int = 0
    extra: dict = dataclasses.field(default_factory=dict)


@dataclasses.dataclass(frozen=True)
class Item:
    id: str
    session_id: str
    text: str
    date: str
    reply: str = ""  # the assistant message that answered this user turn
    framed: str = ""  # the filter's whole item, when the loader writes it (exchanges, pieces)

    @property
    def gold(self) -> bool:
        return "answer" in self.id


@dataclasses.dataclass(frozen=True)
class Question:
    qid: str
    qtype: str
    question: str
    answer: str
    date: str
    answer_session_ids: tuple[str, ...]
    turns: tuple[Item, ...]
    sessions: tuple[Item, ...]  # user utterances of a session joined by spaces
    abstention_override: bool = False
    stale_ids: tuple = ()  # superseded evidence (BEAM knowledge updates)
    rubric: tuple = ()  # BEAM nugget rubric; empty for LongMemEval

    @property
    def abstention(self) -> bool:
        return "_abs" in self.qid or self.abstention_override

    @property
    def scorable(self) -> bool:
        """LongMemEval's retrieval metrics skip abstention and questions without gold turns."""
        return not self.abstention and any(t.gold for t in self.turns)


def _items(raw: dict) -> tuple[tuple[Item, ...], tuple[Item, ...]]:
    turns, sessions = [], []
    for sid, sess, date in zip(
        raw["haystack_session_ids"], raw["haystack_sessions"], raw["haystack_dates"], strict=True
    ):
        user = [(i, t) for i, t in enumerate(sess) if t["role"] == "user"]
        for i, t in user:
            tid = f"{sid}_{i + 1}"
            if "answer" in sid and not t.get("has_answer"):
                tid = tid.replace("answer", "noans")
            nxt = sess[i + 1] if i + 1 < len(sess) else None
            reply = nxt["content"] if nxt and nxt["role"] == "assistant" else ""
            turns.append(Item(tid, sid, t["content"], date, reply))
        ssid = sid
        if "answer" in sid and not any(t.get("has_answer") for _, t in user):
            ssid = sid.replace("answer", "noans")
        sessions.append(Item(ssid, sid, " ".join(t["content"] for _, t in user), date))
    return tuple(turns), tuple(sessions)


@cache
def load(variant: str = "s") -> tuple[Question, ...]:
    """LongMemEval `oracle|s|m`, or BEAM `beam-<tier>[:<n conversations>]`, e.g. `beam-1m:5`."""
    if variant.startswith("claude:"):
        from memtech.dmm import claude_dataset

        return claude_dataset.load(variant.split(":", 1)[1])
    if variant.startswith("locomo"):
        from memtech.dmm import locomo

        _, _, n = variant.partition(":")
        return locomo.load(int(n) if n else None)
    if variant.startswith("beam-"):
        from memtech.dmm import beam

        tier, _, n = variant.removeprefix("beam-").partition(":")
        return beam.load(tier, int(n) if n else None)
    raw = json.loads((DATA_DIR / FILES[variant]).read_text())
    out = []
    for r in raw:
        turns, sessions = _items(r)
        out.append(
            Question(
                qid=r["question_id"],
                qtype=r["question_type"],
                question=r["question"],
                answer=str(r["answer"]),
                date=r["question_date"],
                answer_session_ids=tuple(r["answer_session_ids"]),
                turns=turns,
                sessions=sessions,
            )
        )
    return tuple(out)


def split(questions: tuple[Question, ...], n_dev: int = 100, seed: int = 0) -> dict[str, str]:
    """qid -> "dev" | "test", stratified by question type (abstention counted as its own type)."""
    by_type: dict[str, list[str]] = defaultdict(list)
    for q in sorted(questions, key=lambda q: q.qid):
        by_type[q.qtype + ("_abs" if q.abstention else "")].append(q.qid)
    rng = random.Random(seed)
    assignment = {}
    total = len(questions)
    for qids in by_type.values():
        rng.shuffle(qids)
        k = round(n_dev * len(qids) / total)
        for i, qid in enumerate(qids):
            assignment[qid] = "dev" if i < k else "test"
    return assignment

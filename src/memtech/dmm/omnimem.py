"""memtech as an OmniMemEval backend (`add`, `search`, `delete`; one store per user).

`FlatMemory` scores every stored message for the query and returns the 16k-character context our
QA rows use. The harness passes timestamps as ISO strings; each benchmark's own date format is
rebuilt from them, so filter requests equal those of the original flat runs and are served from
their cache. `GraphMemory` is the memory graph the Claude Code plugin reads past a long history.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import threading
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from memtech.dmm import qa
from memtech.dmm.claude_sessions import Turn
from memtech.dmm.data import Item, Question
from memtech.dmm.filter import SystemOne, scorer
from memtech.dmm.run import Scored

BUDGET = 16_000
_BEAM_MARK = re.compile(r"\s*->->\s*\d+,\d+\s*$")
_TRAILING_NUMBER = re.compile(r"(\d+)$")


def _locomo_date(dt: datetime) -> str:
    half = "am" if dt.hour < 12 else "pm"
    return f"{dt.hour % 12 or 12}:{dt.minute:02d} {half} on {dt.day} {dt:%B}, {dt.year}"


@dataclass(frozen=True)
class Format:
    date: Callable[[datetime], str]
    salt: str  # the original run's name, which namespaces its cache
    max_chars: (
        int  # request size of the original run; it decides how items are chunked into requests
    )
    every_turn: bool  # LoCoMo scores both speakers' turns; the others score user turns with replies
    clean: Callable[[str], str] = lambda text: text


FORMATS = {
    "lme": Format(lambda dt: dt.strftime("%Y/%m/%d (%a) %H:%M"), "jev-branches", 100_000, False),
    "beam": Format(
        lambda dt: dt.strftime("%B %d %Y"), "jev", 80_000, False, lambda t: _BEAM_MARK.sub("", t)
    ),
    "locomo": Format(_locomo_date, "jev", 80_000, True),
}


class FlatMemory:
    def __init__(
        self,
        state_dir: str | Path,
        fmt: str,
        base_url: str = "https://openrouter.ai/api",
        model: str = "typesafe/jev-1.13",
        key_env: str = "OPENROUTER_API",
        concurrency: int = 8,
    ):
        self.dir = Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.fmt = FORMATS[fmt]
        self.base_url, self.model, self.key_env = base_url, model, key_env
        self.concurrency = concurrency
        self._lock = threading.Lock()

    def _path(self, user_id: str) -> Path:
        return self.dir / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', str(user_id))}.json"

    def _sessions(self, user_id: str) -> list[dict]:
        path = self._path(user_id)
        return json.loads(path.read_text()) if path.exists() else []

    def add(self, messages: list[dict], user_id: str, session_key: str | None = None) -> None:
        session = {
            "key": session_key,
            "time": next((m["chat_time"] for m in messages if m.get("chat_time")), None),
            "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
        }
        with self._lock:
            sessions = self._sessions(user_id) + [session]
            self._path(user_id).write_text(json.dumps(sessions))

    def delete(self, user_id: str) -> None:
        with self._lock:
            self._path(user_id).unlink(missing_ok=True)

    def items(self, sessions: list[dict]) -> list[Item]:
        if self.fmt.every_turn:  # the harness may add sessions out of their numbered order
            sessions = sorted(sessions, key=lambda s: int(_TRAILING_NUMBER.search(s["key"])[1]))
        out = []
        for si, s in enumerate(sessions):
            date = self.fmt.date(datetime.fromisoformat(s["time"])) if s["time"] else ""
            msgs = s["messages"]
            for i, m in enumerate(msgs):
                if self.fmt.every_turn:
                    out.append(Item(f"s{si}_{i}", f"s{si}", m["content"], date))
                elif m["role"] == "user":
                    nxt = msgs[i + 1] if i + 1 < len(msgs) else None
                    reply = nxt["content"] if nxt and nxt["role"] == "assistant" else ""
                    out.append(
                        Item(f"s{si}_{i + 1}", f"s{si}", self.fmt.clean(m["content"]), date, reply)
                    )
        return out

    def search(self, query: str, user_id: str, question_date: str | None = None) -> list[str]:
        items = self.items(self._sessions(user_id))
        if not items:
            return []
        q = Question(
            str(user_id), "", query, "", question_date or items[-1].date, (), tuple(items), ()
        )
        scored = asyncio.run(self._score(q, items))
        ranked = [items[i].id for i in sorted(range(len(items)), key=lambda i: -scored.scores[i])]
        render = qa.locomo_context if self.fmt.every_turn else qa.context
        context = render(q, ranked, BUDGET)[0]
        with self._lock, (self.dir / "search-stats.jsonl").open("a") as f:
            f.write(
                json.dumps(
                    {
                        "user": user_id,
                        "items": len(items),
                        "tokens": scored.tokens,
                        "requests": scored.requests,
                        "cache_hits": scored.extra["cache_hits"],
                    }
                )
                + "\n"
            )
        return [context] if context else []

    async def _score(self, q: Question, items: list[Item]) -> Scored:
        client = SystemOne(
            self.base_url,
            self.model,
            self.key_env,
            cache_salt=self.fmt.salt,
            concurrency=self.concurrency,
        )
        try:
            return await scorer(client, "branches", 256, self.fmt.max_chars, 6000)(q, items)
        finally:
            await client.aclose()


class GraphMemory:
    """The plugin's memory graph: `add` stores a session and writes its notes, `search` walks them.

    A harness session can hold thousands of exchanges (BEAM-10M flattens ten dated batches into
    one), so each is stored as sessions of `SESSION` exchanges, the size the walk was fit on.
    """

    SESSION = 90  # user turns: a BEAM-1M session, and a BEAM-10M batch

    def __init__(self, state_dir: str | Path, fmt: str):
        from memtech.memory import store

        if FORMATS[fmt].every_turn:
            raise ValueError(f"the graph stores user turns with their replies, and {fmt} has none")
        self.fmt = FORMATS[fmt]
        store.HOME = Path(state_dir)  # the plugin's store: one project per user, under this run
        store.HOME.mkdir(parents=True, exist_ok=True)
        if not os.environ.get("OPENROUTER_API_KEY") and os.environ.get("OPENROUTER_API"):
            os.environ["OPENROUTER_API_KEY"] = os.environ["OPENROUTER_API"]
        self._lock = threading.Lock()

    @staticmethod
    def _project(user_id: str) -> str:
        return re.sub(r"[^A-Za-z0-9_.-]", "_", str(user_id))

    def _exchanges(self, messages: list[dict]) -> list[tuple[str, str]]:
        out = []
        for i, m in enumerate(messages):
            if m["role"] == "user":
                nxt = messages[i + 1] if i + 1 < len(messages) else None
                reply = nxt["content"] if nxt and nxt["role"] == "assistant" else ""
                out.append((self.fmt.clean(m["content"]), reply))
        return out

    def add(self, messages: list[dict], user_id: str, session_key: str | None = None) -> None:
        from memtech.memory import graph, store

        project = self._project(user_id)
        when = next((m["chat_time"] for m in messages if m.get("chat_time")), None)
        start = datetime.fromisoformat(when) if when else datetime(2024, 1, 1, tzinfo=UTC)
        pairs = self._exchanges(messages)
        d = store.HOME / "projects" / project
        d.mkdir(parents=True, exist_ok=True)
        seen = len(store.turns(project))  # a running second keeps same-day sessions in order
        for c in range(0, len(pairs), self.SESSION):
            sid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{project}/{seen + c}"))
            rows = []
            for j, (text, reply) in enumerate(pairs[c : c + self.SESSION]):
                at = (start + timedelta(seconds=seen + c + j)).strftime("%Y-%m-%dT%H:%M:%SZ")
                rows.append(asdict(Turn(sid, j, at, text, reply)))
            store_file = {"stamp": [store.FORMAT, 0, 0], "turns": rows}
            (d / f"{sid}.json").write_text(json.dumps(store_file))
        asyncio.run(graph.build(project))

    def delete(self, user_id: str) -> None:
        from memtech.memory import store

        d = store.HOME / "projects" / self._project(user_id)
        if d.exists():
            shutil.rmtree(d)

    def search(self, query: str, user_id: str, question_date: str | None = None) -> list[str]:
        from memtech.memory import graph, store

        project = self._project(user_id)
        turns = store.turns(project)
        if not turns:
            return []
        asyncio.run(graph.build(project))  # notes an add left unwritten, if it failed midway
        if not graph.complete(project, turns):
            raise RuntimeError(f"notes for {project} are incomplete: another build holds the lock")
        today = question_date or max(t.date for t in turns)
        context, n, res = asyncio.run(graph.walk_read(project, query, today))
        stats = {"user": user_id, "exchanges": len(turns), "entries": n, "tokens": res.tokens}
        with self._lock, (store.HOME / "search-stats.jsonl").open("a") as f:
            f.write(json.dumps(stats) + "\n")
        return [context] if context else []

"""TypeSafe System One wire-format client (Jev, and open clones such as Kev that speak it).

Packings of "is this memory item relevant to the query?":
  branches  state = the query; one Noul per item, item text inside the question (default)
  pairs     one request per item: state = the item, one Noul about the query
  pointer   state = query + numbered items; one Noul per item id
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import sqlite3
from collections.abc import Sequence
from pathlib import Path

import httpx

from memtech.dmm import data
from memtech.dmm.data import Scored

CACHE = Path(__file__).resolve().parents[3] / "data" / "dmm-cache.sqlite"
ITEM_CHAR_CAP = (
    6000  # a few pasted documents dominate cost otherwise; median user turn is 184 chars
)
RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504, 520, 521, 522, 523, 524, 529}


class SystemOne:
    def __init__(
        self,
        base_url: str = "https://api.typesafe.ai",
        model: str = "jev-latest",
        api_key_env: str | None = "TYPESAFE_API_KEY",
        usd_per_mtok: float = 0.042,
        concurrency: int = 16,
        timeout: float = 120.0,
        cache_path: Path = CACHE,
        cache_salt: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        headers = {"content-type": "application/json"}
        if api_key_env:
            key = os.environ.get(api_key_env)
            if not key:
                raise RuntimeError(f"{api_key_env} is not set")
            headers["Authorization"] = f"Bearer {key}"
        self.http = httpx.AsyncClient(headers=headers, timeout=timeout, transport=transport)
        self.usd_per_mtok = usd_per_mtok
        self.sem = asyncio.Semaphore(concurrency)
        self.salt = cache_salt
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(cache_path, timeout=60)  # concurrent runs share it
        self.db.execute("create table if not exists r (k text primary key, v text)")

    def _key(self, state, questions) -> str:
        blob = json.dumps([self.base_url, self.model, self.salt, state, questions], sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    async def ask(self, state, questions: dict) -> tuple[dict, int, bool]:
        """-> (answers, input_tokens, cache_hit). Cached tokens are still reported for costing."""
        key = self._key(state, questions)
        row = self.db.execute("select v from r where k=?", (key,)).fetchone()
        if row:
            v = json.loads(row[0])
            return v["answers"], v["tokens"], True
        body = {"model": self.model, "state": state, "questions": questions}
        async with self.sem:
            for attempt in range(8):
                try:
                    resp = await self.http.post(f"{self.base_url}/v1/systemone", json=body)
                except httpx.TransportError:
                    if attempt == 7:
                        raise
                    await asyncio.sleep(min(60, 2**attempt) * (0.5 + random.random()))
                    continue
                if resp.status_code in RETRY_STATUS and attempt < 7:
                    await asyncio.sleep(min(60, 2**attempt) * (0.5 + random.random()))
                    continue
                resp.raise_for_status()
                break
        out = resp.json()
        tokens = int(out.get("usage", {}).get("input_tokens", 0))
        self.db.execute(
            "insert or replace into r values (?, ?)",
            (key, json.dumps({"answers": out["answers"], "tokens": tokens})),
        )
        self.db.commit()
        return out["answers"], tokens, False

    async def aclose(self) -> None:
        await self.http.aclose()


def _clip(text: str, cap: int = ITEM_CHAR_CAP) -> str:
    return text if len(text) <= cap else text[:cap] + " […]"


def query_block(q: data.Question) -> str:
    return f'On {q.date}, the user asks their AI assistant:\n"{q.question}"'


def item_block(it: data.Item, cap: int = ITEM_CHAR_CAP) -> str:
    head = f"A message the user sent the assistant in an earlier conversation ({it.date}):"
    return f'{head}\n"""{_clip(it.text, cap)}"""'


RELEVANCE = "Does this earlier message contain information needed to answer the user's question?"
POINTER_RELEVANCE = "Does message [m{i}] contain information needed to answer the user's question?"
PAIR_RELEVANCE = "Does the message above contain information needed to answer this question?"


def _chunks(texts: Sequence[str], max_n: int, max_chars: int) -> list[list[int]]:
    out, cur, size = [], [], 0
    for i, t in enumerate(texts):
        if cur and (len(cur) >= max_n or size + len(t) > max_chars):
            out.append(cur)
            cur, size = [], 0
        cur.append(i)
        size += len(t)
    if cur:
        out.append(cur)
    return out


def noul(answer: dict) -> float:
    return float(answer["noul"])


def scorer(
    client: SystemOne,
    packing: str = "branches",
    max_n: int = 256,
    max_chars: int = 100_000,
    item_chars: int = ITEM_CHAR_CAP,
):
    async def score(q: data.Question, items: Sequence[data.Item]) -> Scored:
        probs = [0.0] * len(items)
        tokens = requests = hits = 0

        async def call(state, questions, idx_of_key):
            nonlocal tokens, requests, hits
            answers, tok, hit = await client.ask(state, questions)
            tokens += tok
            requests += 1
            hits += hit
            for k, i in idx_of_key.items():
                probs[i] = noul(answers[k])

        jobs = []
        if packing == "branches":
            texts = [f"{item_block(it, item_chars)}\n\n{RELEVANCE}" for it in items]
            for chunk in _chunks(texts, max_n, max_chars):
                qs = {f"m{i}": {"type": "noul", "instructions": texts[i]} for i in chunk}
                jobs.append(call(query_block(q), qs, {f"m{i}": i for i in chunk}))
        elif packing == "pairs":
            instr = f"{query_block(q)}\n\n{PAIR_RELEVANCE}"
            for i, it in enumerate(items):
                jobs.append(
                    call(
                        item_block(it), {"rel": {"type": "noul", "instructions": instr}}, {"rel": i}
                    )
                )
        elif packing == "pointer":
            texts = [f"[m{i}] ({it.date}) {_clip(it.text)}" for i, it in enumerate(items)]
            for chunk in _chunks(texts, 50, 60_000):
                state = (
                    query_block(q)
                    + "\n\nEarlier messages from the user:\n"
                    + "\n".join(texts[i] for i in chunk)
                )
                qs = {
                    f"m{i}": {
                        "type": "noul",
                        "instructions": POINTER_RELEVANCE.format(i=i),
                    }
                    for i in chunk
                }
                jobs.append(call(state, qs, {f"m{i}": i for i in chunk}))
        else:
            raise ValueError(packing)
        await asyncio.gather(*jobs)
        return Scored(
            probs,
            is_prob=True,
            tokens=tokens,
            usd=tokens * client.usd_per_mtok / 1e6,
            requests=requests,
            extra={"cache_hits": hits},
        )

    return score

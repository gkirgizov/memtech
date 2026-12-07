"""The plugin's own read path (prompt with reply) on BEAM-1M conversations, on Prime.

With MEMTECH_HOME at a scratch folder: `uv run python scripts/beam_plugin_sample.py 6 7`.

argv: conversations, e.g. 6 7. Writes QA rows for the plugin graph and the matching subsets of the
benchmarked flat filter and research graph, so all three are answered on the same questions."""

import asyncio
import json
import sys
import uuid
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from verifiers.v1.configs.client import EvalClientConfig, resolve_api_key

from memtech.dmm import data, qa
from memtech.dmm.claude_sessions import Turn
from memtech.dmm.filter import SystemOne
from memtech.memory import graph, store

CONVS = sys.argv[1:]
QA = Path("results/dmm/qa")
TAG = "sample" + "".join(CONVS)
CFG = EvalClientConfig()
HEADERS = {**CFG.headers, "Authorization": f"Bearer {resolve_api_key(CFG)}"}


class PrimeJev(httpx.AsyncBaseTransport):
    """OpenRouter's systemone protocol answered by Prime's evaluations endpoint."""

    def __init__(self):
        self.inner = httpx.AsyncClient(base_url=CFG.base_url, headers=HEADERS, timeout=180)

    async def handle_async_request(self, request):
        body = json.loads(await request.aread())
        qs = {
            k: {"type": "boolean", "instructions": v["instructions"]}
            for k, v in body["questions"].items()
        }
        r = await self.inner.post(
            "/evaluations",
            json={"model": "typesafe-ai/jev", "state": body["state"], "questions": qs},
        )
        if r.status_code != 200:
            return httpx.Response(r.status_code, content=r.content)
        out = r.json()
        answers = {k: {"noul": float(a["probability"])} for k, a in out["answers"].items()}
        tokens = (out.get("usage") or {}).get("inputTokens", 0)
        return httpx.Response(200, json={"answers": answers, "usage": {"input_tokens": tokens}})

    async def aclose(self):
        await self.inner.aclose()


graph._client = lambda: SystemOne(
    "https://prime-jev",
    "typesafe-ai/jev",
    None,
    cache_path=store.HOME / "cache.sqlite",
    concurrency=8,
    transport=PrimeJev(),
    usd_per_mtok=0.09,
)
graph._writer_http = lambda: httpx.AsyncClient(base_url=CFG.base_url, headers=HEADERS, timeout=180)


def _rows(name: str) -> dict:
    with open(QA / name) as f:
        return {r["qid"]: r for r in map(json.loads, f)}


def iso(d: str) -> datetime:
    return datetime.strptime(d, "%B %d %Y")


def load_store(conv: str, questions: list) -> dict:
    """One BEAM conversation as a plugin store; -> plugin item id of each (session, text)."""
    project = f"beam1m-{conv}"
    root = store.HOME / "projects" / project
    root.mkdir(parents=True, exist_ok=True)
    by_session: dict[str, list] = {}
    for t in questions[0].turns:
        by_session.setdefault(t.session_id, []).append(t)
    where = {}
    for k, (sid, items) in enumerate(by_session.items()):
        sess = str(uuid.uuid5(uuid.NAMESPACE_URL, f"beam1m-{conv}-{sid}"))
        rows = []
        for i, t in enumerate(items):
            ts = iso(t.date) + timedelta(seconds=k * 1000 + i)
            rows.append(asdict(Turn(sess, i, ts.strftime("%Y-%m-%dT%H:%M:%SZ"), t.text, t.reply)))
            where[(sid, t.text)] = f"{graph.CONV}s{sess.replace('-', '')[:12]}_{i}"
        (root / f"{sess}.json").write_text(json.dumps({"stamp": [1, 0, 0], "turns": rows}))
    return {"project": project, "where": where}


async def main():
    qs = [q for q in data.load("beam-1m:15") if q.qid.split("-")[1] in CONVS]
    stores = {c: load_store(c, [q for q in qs if q.qid.split("-")[1] == c]) for c in CONVS}
    probe = graph._client()
    a, _, _ = await probe.ask(
        "On 2024-01-01 the user asks: what is 2+2?",
        {"x": {"type": "noul", "instructions": "Is the answer 4?"}},
    )
    await probe.aclose()
    print("adapter ok:", a, flush=True)
    built = await asyncio.gather(*(graph.build(s["project"]) for s in stores.values()))
    print("blocks written:", built, flush=True)
    gate = asyncio.Semaphore(4)

    async def one(q):
        s = stores[q.qid.split("-")[1]]
        async with gate:
            ctx, n, res = await graph.walk_read(
                s["project"], q.question, iso(q.date).strftime("%Y-%m-%d")
            )
        gold = [t for t in q.turns if t.gold]
        ev = sum(t.text[:60] in ctx for t in gold) / len(gold) if gold else None
        return q, ctx, res.tokens, ev

    out = await asyncio.gather(*(one(q) for q in qs))
    flat = _rows("beam-1m:15-turn-jev--b16000.jsonl")
    rgraph = _rows("beam-1m:15-graph-soft-raw-blocks-by-p--b16000.jsonl")
    with (
        open(QA / f"beam-1m:15-plugin-graph--{TAG}--b16000.jsonl", "w") as fp,
        open(QA / f"beam-1m:15-turn-jev--{TAG}--b16000.jsonl", "w") as ff,
        open(QA / f"beam-1m:15-graph-soft-raw-blocks-by-p--{TAG}--b16000.jsonl", "w") as fg,
    ):
        for q, ctx, tokens, ev in out:
            row = dict(flat[q.qid])
            row.update(
                prompt=qa.PROMPT.format(ctx or "(none)", q.date, q.question),
                context_chars=len(ctx),
                filter_tokens=tokens,
                evidence_turns_in_context=ev,
            )
            fp.write(json.dumps(row) + "\n")
            ff.write(json.dumps(flat[q.qid]) + "\n")
            fg.write(json.dumps(rgraph[q.qid]) + "\n")
    toks = sorted(t for _, _, t, _ in out)
    empty = sum(not c for _, c, _, _ in out)
    median = toks[len(toks) // 2] / 1e3
    print(f"{len(out)} questions; filter tokens median {median:.0f}k; empty contexts {empty}")


asyncio.run(main())

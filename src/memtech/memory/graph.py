"""The memory graph over a project's store, for histories that cost more to read whole than to walk.

As sessions end, a background build writes dated notes on each block of ten exchanges into topic
threads (the ledger) and flags the prompts that set a lasting rule. A recall then walks sessions,
blocks and threads instead of scoring every exchange: the read path benchmarked in
`memtech.memgraph.soft`, over the items the plugin scores, each prompt with its reply.
"""

from __future__ import annotations

import asyncio
import fcntl
import json
import os
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import date
from pathlib import Path

import httpx

from memtech.dmm import data, ledger, rules
from memtech.dmm.claude_sessions import Turn
from memtech.dmm.filter import SystemOne, _chunks, item_block, noul
from memtech.dmm.need import STATE
from memtech.dmm.run import blocks
from memtech.memgraph import attach, soft, walk
from memtech.memgraph import build as graph
from memtech.memory import recall, store

FORMAT = 1  # bump when what the build keeps changes, so stored graphs are rebuilt
CONV = "c1"
WRITER = "google/gemini-2.5-flash-lite"  # the ledger writer the graph was benchmarked with
SCREEN = Path(__file__).with_name("screen-stopics.json")  # results/dmm/screen-stopics-lf0.0.json
CONFIG = soft.SoftConfig(calibrated=False, screen_path=SCREEN)


def _dir(project: str) -> Path:
    """The graph's own folder: the project's folder holds one JSON file per session."""
    d = store.HOME / "projects" / project / "graph"
    d.mkdir(parents=True, exist_ok=True)
    return d


def question(turns: list[Turn], query: str = "", today: str = "") -> tuple[data.Question, dict]:
    """The project as one conversation of the benchmark's data model, sessions in time order;
    -> (question, the stored turn behind each item id)."""
    by_session: dict[str, list[Turn]] = defaultdict(list)
    for t in turns:
        by_session[t.session].append(t)
    items, sessions, turn_of = [], [], {}
    for s in sorted(by_session, key=lambda s: by_session[s][0].timestamp):
        sid = f"{CONV}s{s.replace('-', '')[:12]}"  # hex: ids split on the first "s"
        ts = sorted(by_session[s], key=lambda t: t.index)
        for i, t in enumerate(ts):
            iid = f"{sid}_{i}"
            items.append(data.Item(iid, sid, t.text, t.date, t.reply, recall._exchange(t)))
            turn_of[iid] = t
        sessions.append(data.Item(sid, sid, " ".join(t.text for t in ts), ts[0].date))
    q = data.Question("recall", "", query, "", today, (), tuple(items), tuple(sessions))
    return q, turn_of


def walk_pays(turns: list[Turn]) -> bool:
    """Whether reading the whole history costs more than the walk's budget."""
    if not turns:
        return False
    flat = sum(len(recall._exchange(t)) // 4 + 8 for t in turns)
    unit = max(1.0, flat / len(turns) / soft.REF_MESSAGE_TOKENS)
    scaled = ("block", "message")
    budget = sum(
        v * CONFIG.scan_budget * (unit if k in scaled else 1) for k, v in CONFIG.shares.items()
    )
    return flat > budget


def _empty() -> dict:
    return {"format": FORMAT, "rows": [], "built": {}, "rules": {}, "previous": []}


def _load(project: str) -> dict:
    try:
        state = json.loads((_dir(project) / "state.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return _empty()
    return state if state.get("format") == FORMAT else _empty()


def _save(project: str, state: dict) -> None:
    out = _dir(project) / "state.json"
    fd, tmp = tempfile.mkstemp(dir=out.parent, suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(state, f)
    os.replace(tmp, out)


def _pending(q: data.Question, state: dict) -> list[tuple[str, list[str]]]:
    """Blocks not yet written up, as (block, its exchanges not yet written up): a block that grew
    since, in a resumed session, is written up for its new exchanges."""
    out = []
    for _, ids in blocks(q):
        done = state["built"].get(ids[0], 0)
        if done < len(ids):
            out.append((ids[0], ids[done:]))
    return out


def complete(project: str, turns: list[Turn]) -> bool:
    state = _load(project)
    q, _ = question(turns)
    return not _pending(q, state) and all(t.id in state["rules"] for t in q.turns)


async def _write(http: httpx.AsyncClient, prompt: str) -> str:
    body = {
        "model": WRITER,
        "temperature": 0,
        "max_tokens": 1500,
        "messages": [{"role": "user", "content": prompt}],
    }
    for attempt in range(6):
        try:
            resp = await http.post("/chat/completions", json=body)
        except httpx.TransportError:
            if attempt == 5:
                raise
            await asyncio.sleep(2**attempt)
            continue
        if resp.status_code in (429, 500, 502, 503, 520, 529) and attempt < 5:
            await asyncio.sleep(2**attempt)
            continue
        resp.raise_for_status()
        break
    return resp.json()["choices"][0]["message"]["content"] or ""


async def _rate(client: SystemOne, state: str, threads: dict, titles: list[str]) -> dict:
    if not titles:
        return {}
    texts = [
        f"{ledger.render(t, threads[t], ledger.THREAD_CHARS)}\n\n{attach.CONTINUES}" for t in titles
    ]
    qs = {f"t{i}": {"type": "noul", "instructions": x} for i, x in enumerate(texts)}
    answers, _, _ = await client.ask(state, qs)
    return {t: noul(answers[f"t{i}"]) for i, t in enumerate(titles)}


async def write_up(
    client: SystemOne, http: httpx.AsyncClient, key: str, msgs: list, state: dict
) -> list[dict]:
    """One block through the ledger writer, as `attach.build` does it in `titles` mode."""
    threads: dict[str, list[dict]] = defaultdict(list)
    for r in state["rows"]:
        threads[r["thread"]].append(r)
    seen = {(r["thread"], r["fact"]) for r in state["rows"]}
    view = attach._writer_view(msgs)
    lexical = attach._lexical_candidates(threads, view, attach.CANDIDATES)
    cands = list(dict.fromkeys(state["previous"] + lexical))
    p = await _rate(client, attach._heads(msgs), threads, cands)
    attached = [t for t in sorted(cands, key=lambda t: -p[t]) if p[t] >= attach.ATTACH_TAU]
    attached = attached[: attach.MAX_ATTACH]
    others = [t for t in cands if t not in attached]
    prompt = attach.PROMPT.format(
        attached=attach._listing(threads, attached, 0),
        others=attach._listing(threads, others, 0),
        date=msgs[0].date,
        messages=view,
    )
    reply = await _write(http, prompt)
    rows, previous = [], []
    for title, fact in (x for x in map(attach.parse_line, reply.splitlines()) if x):
        if (title, fact) in seen:
            continue
        seen.add((title, fact))
        rows.append(
            {"conv": CONV, "thread": title, "date": msgs[0].date, "fact": fact, "block": key}
        )
        if title not in previous:
            previous.append(title)
    state["previous"] = previous
    return rows


async def _flag_rules(client: SystemOne, items: list[data.Item], state: dict) -> None:
    texts = [f"{item_block(t, 2000)}\n\n{rules.RULE}" for t in items]

    async def one(chunk: list[int]) -> None:
        qs = {f"r{i}": {"type": "noul", "instructions": texts[i]} for i in chunk}
        answers, _, _ = await client.ask(STATE, qs)
        for i in chunk:
            state["rules"][items[i].id] = noul(answers[f"r{i}"])

    await asyncio.gather(*(one(c) for c in _chunks(texts, 128, 60_000)))


def _writer_http() -> httpx.AsyncClient:
    key = os.environ[recall._key_env()]
    return httpx.AsyncClient(
        base_url="https://openrouter.ai/api/v1",
        headers={"Authorization": f"Bearer {key}"},
        timeout=180,
    )


def _client() -> SystemOne:
    return SystemOne(
        "https://openrouter.ai/api",
        recall.MODEL,
        recall._key_env(),
        cache_path=store.HOME / "cache.sqlite",
        concurrency=8,
    )


async def build(project: str) -> int:
    """Flag new rules and write up every block not yet in the ledger; -> blocks written.
    One build per project at a time: a second returns at once, and the next one catches up."""
    lock = _dir(project) / "lock"
    with lock.open("w") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        q, _ = question(store.turns(project))
        state = _load(project)
        by_id = {t.id: t for t in q.turns}
        client, http = _client(), _writer_http()
        written = 0
        try:
            await _flag_rules(client, [t for t in q.turns if t.id not in state["rules"]], state)
            _save(project, state)
            for block, ids in _pending(q, state):
                msgs = [by_id[i] for i in ids]
                state["rows"] += await write_up(client, http, ids[0], msgs, state)
                state["built"][block] = state["built"].get(block, 0) + len(ids)
                _save(project, state)  # progress survives a build cut short
                written += 1
            from memtech.memory import combined

            if combined.enabled():
                await combined.index(project, q, state, http)
        finally:
            await client.aclose()
            await http.aclose()
        return written


def start_build(project: str) -> None:
    """A build in its own process, so a hook returns at once; its errors go to graph/log."""
    log = (_dir(project) / "log").open("a")
    subprocess.Popen(
        [sys.executable, "-m", "memtech.memory.cli", "build", "--", project],  # names begin "-"
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=log,
        start_new_session=True,
    )


def _topics(g, rows: list[dict]) -> None:
    """Each session scored by the topics of its blocks' notes, the item the screen was fit on."""
    by_block: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_block[r["block"]].append(r)
    for s in g.of_kind("session"):
        sid = g.ids[s]
        keys = sorted(k for k in by_block if k.split("_")[0] == sid)
        titles = dict.fromkeys(r["thread"] for k in keys for r in by_block[k])
        g.item[s] = "Topics: " + "; ".join(titles)[:2000]


def render(g, res: walk.Result, turn_of: dict, budget: int = recall.BUDGET) -> tuple[str, int]:
    """Rules and topic notes the walk kept, then the exchanges it scored, admitted as the flat
    recall admits its own: the walk decides what is read, not how the context is packed."""
    if res.empty:
        return "", 0
    sides = []
    if res.rules_shown:
        lines = "\n".join(f"- ({g.date[m]}) {walk.rule_text(g, m)}" for m in res.rules_shown)
        sides.append(f"Standing instructions the user gave in earlier sessions:\n{lines}")
    if res.threads_shown:
        notes = "\n\n".join(walk.thread_text(g, t) for t in res.threads_shown)
        sides.append(f"Dated notes on topics from earlier sessions:\n\n{notes}")
    parts, used = [], 0
    for side in sides:
        if part := recall.cut(side, budget - used):
            parts.append(part)
            used += recall.units(part) + 2
    hits = [recall.Hit(turn_of[g.ids[m]], p) for m, p in res.p_message.items()]
    hits.sort(key=lambda h: -h.p)
    exchanges, n = recall.render(hits, max(0, budget - used))
    shown = len(res.rules_shown) + len(res.threads_shown) + n
    return "\n\n".join([*parts, exchanges] if exchanges else parts), shown


async def read(
    project: str, query: str, today: str | None = None, budget: int = recall.BUDGET
) -> tuple[str, int]:
    from memtech.memory import combined

    if combined.enabled():
        q, turn_of = question(store.turns(project), query, today or date.today().isoformat())
        state = _load(project)
        if combined.ready(q, state):
            rules = [{"id": k, "rule": v} for k, v in state["rules"].items()]
            g = graph.build("plugin", CONV, q, state["rows"], rules, theme_rows=[])
            _topics(g, state["rows"])
            client = _client()
            try:
                result = await combined.read(g, q, turn_of, state, client, budget)
            finally:
                await client.aclose()
            if result is not None:
                return result
        elif combined.supported(q, state):
            start_build(project)
    context, n, _ = await walk_read(project, query, today, budget)
    return context, n


async def walk_read(
    project: str, query: str, today: str | None = None, budget: int = recall.BUDGET
):
    """-> (context of at most `budget` units, entries in it, the walk's result)."""
    turns = store.turns(project)
    q, turn_of = question(turns, query, today or date.today().isoformat())
    state = _load(project)
    rule_rows = [{"id": k, "rule": v} for k, v in state["rules"].items()]
    g = graph.build("plugin", CONV, q, state["rows"], rule_rows, theme_rows=[])
    _topics(g, state["rows"])
    client = _client()
    try:
        res = await soft.recall(g, q, walk.Live(client), CONFIG)
    finally:
        await client.aclose()
    return (*render(g, res, turn_of, budget), res)

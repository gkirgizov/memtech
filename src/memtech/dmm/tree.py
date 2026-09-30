"""Hierarchical routing over condensed memory: session gist -> block gist -> message note.

Gists are topic indexes written at storage time from notes v2. At read time the filter scores the
session gists, expands sessions above a threshold (at least `min_s`), scores their block gists,
expands blocks above a threshold (at least `min_b`), then scores the message notes inside. Every
filter call is live; tokens and requests are what was actually sent.

    uv run python -m memtech.dmm.tree gists beam-1m:5
    uv run python -m memtech.dmm.tree route beam-1m:5 --base-url https://openrouter.ai/api \
        --model typesafe/jev-1.13 --key-env OPENROUTER_API
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections.abc import Sequence
from pathlib import Path

import httpx

from memtech.dmm import data, metrics
from memtech.dmm.filter import RELEVANCE, SystemOne, _chunks, noul, query_block
from memtech.dmm.need import canon
from memtech.dmm.run import HEAD, RESULTS, blocks, load_rows

GIST = (
    "Below are memory notes from {what} of conversations between a user and their AI assistant "
    "({date}). Write a topic index of them: one short line per distinct topic, task, decision, "
    "person, number or date that comes up, in order. Keep names, versions and dates. At most "
    "{n} lines.\n\n{notes}"
)
KEYWORDS = (
    "Below are memory notes from {what} of conversations between a user and their AI assistant "
    "({date}). List every distinct topic, task, tool, person, number and date in them as "
    "comma-separated keywords, most specific first. Cover all of them; at most {n} words, no "
    "sentences.\n\n{notes}"
)
GIST_RELEVANCE = (
    "Does this part of the user's past conversations contain information needed to answer the "
    "user's question?"
)
NOTES = "notes4"


def notes(variant: str) -> dict[str, str]:
    return {
        r["id"]: r["note"]
        for r in load_rows(RESULTS / f"{NOTES}-{variant}-gemini-2.5-flash-lite.jsonl")
    }


def structure(variant: str) -> dict[str, dict[str, list[str]]]:
    """session key -> block key -> message keys (canonical ids), in time order."""
    out: dict[str, dict[str, list[str]]] = {}
    for q in data.load(variant):
        for _, ids in blocks(q):
            keys = [canon(i) for i in ids]
            out.setdefault(keys[0].split("_")[0], {}).setdefault(keys[0], keys)
    return out


def gists_path(variant: str, level: str, kind: str = "") -> Path:
    return RESULTS / f"gists{kind}-{level}-{variant}.jsonl"


async def build_gists(
    variant: str, model: str, base_url: str, key_env: str, concurrency: int, kind: str = ""
) -> str:
    prompt, n_block, n_session = (KEYWORDS, 50, 100) if kind == "-kw" else (GIST, 12, 30)
    nt = notes(variant)
    dates = {canon(t.id): t.date for q in data.load(variant) for t in q.turns}
    tree = structure(variant)
    headers = {"Authorization": f"Bearer {os.environ[key_env]}"}
    sem = asyncio.Semaphore(concurrency)
    usage = {"in": 0, "out": 0, "cut": 0}

    async with httpx.AsyncClient(base_url=base_url, headers=headers, timeout=180) as http:

        async def one(prompt: str) -> str:
            body = {
                "model": model,
                "temperature": 0,
                "max_tokens": 1500,
                "messages": [{"role": "user", "content": prompt}],
            }
            async with sem:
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
            d = resp.json()
            usage["in"] += d["usage"]["prompt_tokens"]
            usage["out"] += d["usage"]["completion_tokens"]
            usage["cut"] += d["choices"][0].get("finish_reason") != "stop"
            return d["choices"][0]["message"]["content"].strip()

        async def level(name: str, items: dict[str, tuple[str, str, int, str]]) -> dict[str, str]:
            path = gists_path(variant, name, kind)
            done = {r["id"]: r["gist"] for r in load_rows(path)} if path.exists() else {}
            todo = [k for k in items if k not in done]

            async def write(k: str) -> None:
                what, date, n, body = items[k]
                g = await one(prompt.format(what=what, date=date, n=n, notes=body))
                done[k] = g
                with path.open("a") as fh:
                    fh.write(json.dumps({"id": k, "gist": g}) + "\n")

            await asyncio.gather(*(write(k) for k in todo))
            return done

        block_items = {
            b: ("a stretch", dates[keys[0]], n_block, "\n\n".join(nt[k] for k in keys if nt.get(k)))
            for s in tree.values()
            for b, keys in s.items()
        }
        bg = await level("block", block_items)
        session_items = {
            s: ("one day", dates[_first(bs)], n_session, "\n\n".join(bg[b] for b in bs))
            for s, bs in tree.items()
        }
        await level("session", session_items)
    return f"gists for {variant}: {usage}"


def load_gists(variant: str, level: str, kind: str = "") -> dict[str, str]:
    return {r["id"]: r["gist"] for r in load_rows(gists_path(variant, level, kind))}


async def score(client: SystemOne, q: data.Question, texts: dict[str, str], question: str):
    keys = list(texts)
    blocks_ = [f"{texts[k]}\n\n{question}" for k in keys]
    out, tokens, requests = {}, 0, 0

    async def call(chunk):
        nonlocal tokens, requests
        qs = {f"i{j}": {"type": "noul", "instructions": blocks_[j]} for j in chunk}
        answers, tok, _ = await client.ask(query_block(q), qs)
        tokens += tok
        requests += 1
        out.update({keys[j]: noul(answers[f"i{j}"]) for j in chunk})

    await asyncio.gather(*(call(c) for c in _chunks(blocks_, 256, 80_000)))
    return out, tokens, requests


def labelled(label: str, date: str, text: str) -> str:
    return f'{label} ({date}):\n"""{text}"""'


def _first(bs: dict[str, list[str]]) -> str:
    return next(iter(bs.values()))[0]


def expand(p: dict[str, float], tau: float, k_min: int) -> list[str]:
    ranked = sorted(p, key=lambda k: -p[k])
    return [k for n, k in enumerate(ranked) if n < k_min or p[k] >= tau]


async def route(
    client,
    variant,
    tau_s,
    min_s,
    tau_b,
    min_b,
    name,
    limit,
    concurrency,
    msg_items,
    gist_chars,
    kind,
) -> Path:
    nt = notes(variant) if msg_items == "note" else {}
    sg = load_gists(variant, "session", kind) if kind not in ("heads", "combo") else {}
    bg = load_gists(variant, "block", "" if kind == "combo" else kind) if kind != "heads" else {}
    kw = load_gists(variant, "block", "-kw") if kind == "combo" else {}
    sg = {k: v[:gist_chars] for k, v in sg.items()}
    bg = {k: v[:gist_chars] for k, v in bg.items()}
    raw = {canon(t.id): t.text for q in data.load(variant) for t in q.turns}
    dates = {canon(t.id): t.date for q in data.load(variant) for t in q.turns}
    out = RESULTS / f"{variant}-route-{name}.jsonl"
    done = {r["qid"] for r in load_rows(out)} if out.exists() else set()
    qs = [q for q in data.load(variant) if q.qid not in done][:limit]
    sem = asyncio.Semaphore(concurrency)

    async def one(q: data.Question) -> None:
        tree: dict[str, dict[str, list[str]]] = {}
        for _, ids in blocks(q):
            keys = [canon(i) for i in ids]
            tree.setdefault(keys[0].split("_")[0], {})[keys[0]] = keys
        id_of = {canon(t.id): t.id for t in q.turns}
        async with sem:
            t0 = time.perf_counter()
            if min_s >= len(tree):  # every session is expanded; scoring them buys nothing
                ps, tok1, r1 = dict.fromkeys(tree, 1.0), 0, 0
            else:
                day = "A summary of the user's conversations"
                s_text = {s: labelled(day, dates[_first(bs)], sg[s]) for s, bs in tree.items()}
                ps, tok1, r1 = await score(client, q, s_text, GIST_RELEVANCE)
            sessions = expand(ps, tau_s, min_s)
            if kind in ("heads", "combo"):  # message openings, as in the block scan of run.py
                part = "The openings of consecutive messages the user sent"
                b_text = {}
                for s in sessions:
                    for b in tree[s]:
                        text = "\n".join(f"- {raw[k][:HEAD]}" for k in tree[s][b])
                        if kind == "combo":
                            text += (
                                f"\nTopics:\n{bg[b][:gist_chars]}\nKeywords: {kw[b][:gist_chars]}"
                            )
                        b_text[b] = labelled(part, dates[b], text)
            else:
                part = "A summary of part of the user's conversation"
                b_text = {b: labelled(part, dates[b], bg[b]) for s in sessions for b in tree[s]}
            pb, tok2, r2 = await score(client, q, b_text, GIST_RELEVANCE)
            chosen = expand(pb, tau_b, min_b)
            note = "A memory note from an earlier conversation"
            item = raw if msg_items == "raw" else nt
            m_text = {
                k: labelled(note, dates[k], item.get(k, "")[:6000])
                for b in chosen
                for k in tree[b.split("_")[0]][b]
            }
            pm, tok3, r3 = await score(client, q, m_text, RELEVANCE)
            ms = (time.perf_counter() - t0) * 1000
        # Reached messages rank by their own P; the rest by their block's, then session's P, below.
        scores = {}
        for s, bs in tree.items():
            for b, keys in bs.items():
                for k in keys:
                    scores[id_of[k]] = (
                        2 + pm[k] if k in pm else (pb.get(b, 0) - 1 if b in pb else ps[s] - 2)
                    )
        ranked = sorted(scores, key=lambda i: -scores[i])
        tokens = tok1 + tok2 + tok3
        row = {
            "qid": q.qid,
            "qtype": q.qtype,
            "scorable": q.scorable,
            "gran": "turn",
            "is_prob": False,
            "metrics": metrics.all_metrics(ranked, list(scores), True),
            "scores": {i: round(v, 5) for i, v in scores.items()},
            "n_items": len(scores),
            "tokens": tokens,
            "usd": tokens * client.usd_per_mtok / 1e6,
            "requests": r1 + r2 + r3,
            "ms": round(ms, 1),
            "sessions": f"{len(sessions)}/{len(tree)}",
            "blocks": f"{len(chosen)}/{sum(len(bs) for bs in tree.values())}",
            "messages_read": len(pm),
            "ps": {k: round(v, 4) for k, v in ps.items()},
            "pb": {k: round(v, 4) for k, v in pb.items()},
        }
        with out.open("a") as fh:
            fh.write(json.dumps(row) + "\n")

    await asyncio.gather(*(one(q) for q in qs))
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gists")
    g.add_argument("variant")
    g.add_argument("--model", default="google/gemini-2.5-flash-lite")
    g.add_argument("--base-url", default="https://openrouter.ai/api/v1")
    g.add_argument("--key-env", default="OPENROUTER_API")
    g.add_argument("--concurrency", type=int, default=16)
    g.add_argument("--kind", default="", choices=["", "-kw"], help="'-kw': keyword gists")
    r = sub.add_parser("route")
    r.add_argument("variant")
    r.add_argument("--name", default="t1")
    r.add_argument("--tau-s", type=float, default=0.5)
    r.add_argument("--min-s", type=int, default=2)
    r.add_argument("--tau-b", type=float, default=0.5)
    r.add_argument("--min-b", type=int, default=4)
    r.add_argument("--limit", type=int)
    r.add_argument("--msg-items", default="note", choices=["note", "raw"])
    r.add_argument("--gist-chars", type=int, default=100_000, help="clip gists to this length")
    r.add_argument("--kind", default="", choices=["", "-kw", "heads", "combo"])
    r.add_argument("--concurrency", type=int, default=6)
    r.add_argument("--base-url", default="https://api.typesafe.ai")
    r.add_argument("--model", default="jev-latest")
    r.add_argument("--key-env", default="TYPESAFE_API_KEY")
    a = ap.parse_args(argv)
    if a.cmd == "gists":
        args = (a.variant, a.model, a.base_url, a.key_env, a.concurrency, a.kind)
        print(asyncio.run(build_gists(*args)))
    else:
        client = SystemOne(a.base_url, a.model, a.key_env, cache_salt=f"route-{a.name}")
        args = (a.tau_s, a.min_s, a.tau_b, a.min_b, a.name, a.limit, a.concurrency)
        args += (a.msg_items, a.gist_chars, a.kind)
        print(asyncio.run(route(client, a.variant, *args)), file=sys.stderr)


if __name__ == "__main__":
    main()

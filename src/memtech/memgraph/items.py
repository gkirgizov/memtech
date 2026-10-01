"""Measure one level's index items in isolation.

For threads: how well the filter's score over an item shape (title only; title with first and
latest facts; the full thread) separates threads that cite an evidence block from the rest, under
two questions (relevance; topic match), and how many evidence blocks the top-k threads reach.
For themes: a level above threads made by grouping thread titles once per conversation, scored
the same way, with the thread-scan tokens it would save.

    uv run python -m memtech.memgraph.items threads --variant beam-1m:15
    uv run python -m memtech.memgraph.items themes --variant beam-1m:15
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict
from collections.abc import Sequence

import httpx

from memtech.dmm import data, ledger, metrics, offline
from memtech.dmm.filter import SystemOne, _chunks, noul, query_block
from memtech.dmm.run import RESULTS, load_rows

from . import build
from .store import Graph, Thread

TOPIC = "Is the user's question about the topic of this thread?"
FULL_CAP = 4000
THEME_CAP = 600
GROUP = (
    "Below are the titles of topic threads from one user's conversations with an AI assistant. "
    "Group them into at most {n} themes (short names a person would use as tags). Every title "
    "goes in exactly one theme. Output one line per theme: `<theme> || <title>; <title>; ...` "
    "using the titles verbatim. Output only these lines.\n\n{titles}"
)


def thread_item(g: Graph, t: int, shape: str) -> str:
    th = g.payload[t]
    assert isinstance(th, Thread)
    if shape == "title":
        return f"Thread: {th.title}"
    if shape == "headtail":
        return ledger.render(th.title, th.facts, ledger.THREAD_CHARS)
    return ledger.render(th.title, th.facts, FULL_CAP)


def scored_threads(g: Graph) -> list[int]:
    return [t for t in g.of_kind("thread") if len(g.payload[t].facts) >= ledger.MIN_FACTS]


def labels(g: Graph, q: data.Question, nodes: Sequence[int], edge: str) -> dict[int, bool]:
    gold = {g.index[t.id.replace("answer_", "").replace("noans_", "")] for t in q.turns if t.gold}
    block_of = g.parent_of()
    gold_blocks = {block_of[m] for m in gold}
    return {n: bool(set(g.children(edge, [n])) & gold_blocks) for n in nodes}


async def score_items(
    client: SystemOne, q: data.Question, texts: dict[int, str], question: str
) -> tuple[dict[int, float], int]:
    keys = list(texts)
    blocks_ = [f"{texts[k]}\n\n{question}" for k in keys]
    out, tokens = {}, 0
    for chunk in _chunks(blocks_, 256, 80_000):
        qs = {f"i{j}": {"type": "noul", "instructions": blocks_[j]} for j in chunk}
        answers, tok, _ = await client.ask(query_block(q), qs)
        tokens += tok
        out.update({keys[j]: noul(answers[f"i{j}"]) for j in chunk})
    return out, tokens


def report(rows: dict[str, dict[str, list]]) -> str:
    lines = ["variant | group | n pairs | AUROC | evidence blocks under top-5 | tokens / q"]
    lines.append(" | ".join("---" for _ in range(6)))
    for name, r in rows.items():
        for group in ("single-fact", "aggregation", "all"):
            ys, ps = r[f"y:{group}"], r[f"p:{group}"]
            if not ys:
                continue
            cov = r[f"cov:{group}"]
            lines.append(
                f"{name} | {group} | {len(ys)} | {metrics.auroc(ps, ys):.3f} | "
                f"{sum(cov) / len(cov):.3f} | {sum(r[f'tok:{group}']) / len(cov) / 1000:.1f}k"
            )
    return "\n".join(lines)


def _record(rows, name, group, p, y, cov, tok):
    for grp in (group, "all"):
        r = rows[name]
        r[f"p:{grp}"] += p
        r[f"y:{grp}"] += y
        r[f"cov:{grp}"].append(cov)
        r[f"tok:{grp}"].append(tok)


async def threads(variant: str, client: SystemOne, shapes: Sequence[str], only=()) -> str:
    cached = {r["qid"]: r["scores"] for r in load_rows(RESULTS / f"{variant}-ledger-jev.jsonl")}
    rows: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    block_of_cache: dict[int, dict] = {}
    for conv, (g, qs) in build.load_all(variant).items():
        if only and conv not in only:
            continue
        nodes = scored_threads(g)
        block_of_cache[id(g)] = g.parent_of()
        for q in qs:
            if not q.scorable:
                continue
            group = "aggregation" if q.qtype in offline.AGGREGATION else "single-fact"
            y = labels(g, q, nodes, "provenance")
            gold_blocks = {
                block_of_cache[id(g)][g.index[t.id.replace("answer_", "").replace("noans_", "")]]
                for t in q.turns
                if t.gold
            }
            for shape in shapes:
                for qname, question in (("relevance", ledger.RELEVANCE), ("topic", TOPIC)):
                    if shape == "headtail" and qname == "relevance" and q.qid in cached:
                        s = cached[q.qid]
                        p = {t: s[g.payload[t].title] for t in nodes if g.payload[t].title in s}
                        tok = sum(len(thread_item(g, t, shape)) // 4 + 20 for t in p)
                    else:
                        texts = {t: thread_item(g, t, shape) for t in nodes}
                        p, tok = await score_items(client, q, texts, question)
                    top = sorted(p, key=lambda t: -p[t])[:5]
                    reached = set(g.children("provenance", top))
                    cov = len(reached & gold_blocks) / len(gold_blocks)
                    _record(
                        rows,
                        f"{shape} + {qname}",
                        group,
                        [p[t] for t in p],
                        [y[t] for t in p],
                        cov,
                        tok,
                    )
    return report(rows)


async def group_titles(variant: str, model: str, key_env: str, n: int = 20) -> dict:
    out = RESULTS / f"themes-{variant}.jsonl"
    done = {r["conv"]: r for r in load_rows(out)} if out.exists() else {}
    headers = {"Authorization": f"Bearer {os.environ[key_env]}"}
    async with httpx.AsyncClient(
        base_url="https://openrouter.ai/api/v1", headers=headers, timeout=180
    ) as http:
        for conv, (g, _) in build.load_all(variant).items():
            if conv in done:
                continue
            titles = [g.payload[t].title for t in scored_threads(g)]
            body = {
                "model": model,
                "temperature": 0,
                "max_tokens": 2000,
                "messages": [
                    {"role": "user", "content": GROUP.format(n=n, titles="\n".join(titles))}
                ],
            }
            resp = await http.post("/chat/completions", json=body)
            resp.raise_for_status()
            themes: dict[str, list[str]] = {}
            placed = set()
            for line in resp.json()["choices"][0]["message"]["content"].splitlines():
                name, sep, rest = line.strip().strip("`").partition("||")
                if not sep:
                    continue
                members = [x.strip() for x in rest.split(";") if x.strip() in titles]
                members = [m for m in members if m not in placed]
                if members:
                    themes[name.strip(" -*")] = members
                    placed.update(members)
            rest_titles = [t for t in titles if t not in placed]
            if rest_titles:
                themes["Other"] = rest_titles
            done[conv] = {"conv": conv, "themes": themes}
            with out.open("a") as fh:
                fh.write(json.dumps(done[conv]) + "\n")
            print(
                f"[themes] {conv}: {len(themes)} themes over {len(titles)} threads", file=sys.stderr
            )
    return done


async def themes(variant: str, client: SystemOne, model: str, key_env: str) -> str:
    grouped = await group_titles(variant, model, key_env)
    rows: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    saved = []
    score_rows = RESULTS / f"{variant}-graph-theme.jsonl"  # read by walk.Cached for the cascade
    score_rows.write_text("")
    for conv, (g, qs) in build.load_all(variant).items():
        th = grouped[conv]["themes"]
        by_title = {g.payload[t].title: t for t in scored_threads(g)}
        members = {name: [by_title[x] for x in ts if x in by_title] for name, ts in th.items()}
        names = [n for n in members if members[n]]
        block_of = g.parent_of()
        for q in qs:
            if not q.scorable:
                continue
            group = "aggregation" if q.qtype in offline.AGGREGATION else "single-fact"
            gold_blocks = {
                block_of[g.index[t.id.replace("answer_", "").replace("noans_", "")]]
                for t in q.turns
                if t.gold
            }
            texts = {
                i: f"Theme: {n}\nThreads: " + "; ".join(g.payload[t].title for t in members[n])
                for i, n in enumerate(names)
            }
            texts = {i: x[:THEME_CAP] for i, x in texts.items()}
            p, tok = await score_items(client, q, texts, ledger.RELEVANCE)
            with score_rows.open("a") as fh:
                row = {"qid": q.qid, "scores": {names[i]: v for i, v in p.items()}, "tokens": tok}
                fh.write(json.dumps(row) + "\n")
            y = {}
            for i, n in enumerate(names):
                blocks_ = set(g.children("provenance", members[n]))
                y[i] = bool(blocks_ & gold_blocks)
            top = sorted(p, key=lambda i: -p[i])[:3]
            reached = set(g.children("provenance", [t for i in top for t in members[names[i]]]))
            cov = len(reached & gold_blocks) / len(gold_blocks)
            _record(
                rows,
                "theme (title list) + relevance",
                group,
                list(p.values()),
                list(y.values()),
                cov,
                tok,
            )
            scanned = sum(len(members[names[i]]) for i in top)
            saved.append((scanned, len(by_title), len(names)))
    s, t, n = (sum(x[i] for x in saved) / len(saved) for i in range(3))
    tail = (
        f"themes per conversation {n:.1f}; threads under the top-3 themes {s:.1f} of {t:.1f} "
        f"({s / t:.2f} of the thread scan)"
    )
    return f"{report(rows)}\n\n{tail}"


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["threads", "themes"])
    ap.add_argument("--variant", default="beam-1m:15")
    ap.add_argument("--shapes", nargs="+", default=["title", "headtail", "full"])
    ap.add_argument("--only", nargs="*", default=())
    ap.add_argument("--writer", default="google/gemini-2.5-flash-lite")
    ap.add_argument("--key-env", default="OPENROUTER_API")
    a = ap.parse_args(argv)
    client = SystemOne(
        "https://openrouter.ai/api", "typesafe/jev-1.13", a.key_env, cache_salt="items"
    )
    if a.what == "threads":
        print(asyncio.run(threads(a.variant, client, a.shapes, a.only)))
    else:
        print(asyncio.run(themes(a.variant, client, a.writer, a.key_env)))


if __name__ == "__main__":
    main()

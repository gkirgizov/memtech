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
    "Group them into at most {n} themes (short names a person would use as tags). {facet} Every "
    "title goes in exactly one theme. Output one line per theme: `<theme> || <title>; <title>; "
    "...` using the titles verbatim. Output only these lines.\n\n{titles}"
)
FACETS = {
    "generic": "",
    "domain": (
        "Group by subject domain: the area of the user's life or work a thread belongs to "
        "(a project, health, travel, money, a hobby, a technology, relationships, ...)."
    ),
    "entity": (
        "Group by the main entity involved: the person, organization, product, place or "
        "object a thread is mainly about, regardless of what is done with it."
    ),
    "activity": (
        "Group by what the user is doing: planning, deciding, learning, troubleshooting, "
        "tracking a habit or metric, buying, creating something, recounting an event, stating "
        "a preference or rule, ..., regardless of the subject."
    ),
}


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
    lines = ["variant | group | n | AUROC | evidence blocks reached | tokens / q"]
    lines.append(" | ".join("---" for _ in range(6)))
    for name, r in rows.items():
        for group in ("single-fact", "aggregation", "all"):
            ys, ps, cov = r[f"y:{group}"], r[f"p:{group}"], r[f"cov:{group}"]
            if not cov:
                continue
            auroc = f"{metrics.auroc(ps, ys):.3f}" if ys and len(set(ys)) > 1 else "—"
            lines.append(
                f"{name} | {group} | {len(ys) or len(cov)} | {auroc} | "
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


INFER = (
    "Below are questions a user later asked their AI assistant about these conversations, and "
    "the titles of the topic threads in the conversations. Propose at most {n} themes (short "
    "names a person would use as tags) that would let a system find the threads needed for "
    "questions like these, then assign every title to exactly one theme. Output one line per "
    "theme: `<theme> || <title>; <title>; ...` using the titles verbatim. Output only these "
    "lines.\n\nQuestions:\n{questions}\n\nThread titles:\n{titles}"
)


def themes_path(variant: str, facet: str, ledger_name: str = "ledger"):
    tag = "" if ledger_name == "ledger" else f"-{ledger_name}"
    name = (
        f"themes-{variant}{tag}.jsonl"
        if facet == "generic"
        else f"themes-{variant}{tag}-{facet}.jsonl"
    )
    return RESULTS / name


async def group_titles(
    variant: str,
    model: str,
    key_env: str,
    n: int = 20,
    facet: str = "generic",
    build_half: int | None = None,
    ledger_name: str = "ledger",
) -> dict:
    """`facet` names an a-priori grouping instruction, or "inferred": the grouping is asked for
    with the wording of one half of the conversation's questions (never their answers)."""
    name = f"inferred{build_half}" if facet == "inferred" else facet
    out = themes_path(variant, name, ledger_name)
    done = {r["conv"]: r for r in load_rows(out)} if out.exists() else {}
    headers = {"Authorization": f"Bearer {os.environ[key_env]}"}
    async with httpx.AsyncClient(
        base_url="https://openrouter.ai/api/v1", headers=headers, timeout=180
    ) as http:
        for conv, (g, qs) in build.load_all(variant, ledger_name).items():
            if conv in done:
                continue
            titles = [g.payload[t].title for t in scored_threads(g)]
            if facet == "inferred":
                asked = [q.question for i, q in enumerate(qs) if i % 2 == build_half]
                content = INFER.format(n=n, questions="\n".join(asked), titles="\n".join(titles))
            else:
                content = GROUP.format(n=n, facet=FACETS[facet], titles="\n".join(titles))
            body = {
                "model": model,
                "temperature": 0,
                "max_tokens": 2000,
                "messages": [{"role": "user", "content": content}],
            }
            resp = await http.post("/chat/completions", json=body)
            resp.raise_for_status()
            themes: dict[str, list[str]] = {}
            placed = set()
            for line in resp.json()["choices"][0]["message"]["content"].splitlines():
                name_, sep, rest = line.strip().strip("`").partition("||")
                if not sep:
                    continue
                members = [x.strip() for x in rest.split(";") if x.strip() in titles]
                members = [m for m in members if m not in placed]
                if members:
                    themes[name_.strip(" -*")] = members
                    placed.update(members)
            rest_titles = [t for t in titles if t not in placed]
            if rest_titles:
                themes["Other"] = rest_titles
            done[conv] = {"conv": conv, "themes": themes}
            with out.open("a") as fh:
                fh.write(json.dumps(done[conv]) + "\n")
            print(
                f"[themes/{name}] {conv}: {len(themes)} themes over {len(titles)} threads",
                file=sys.stderr,
            )
    return done


def oracle_facet(variant: str, build_half: int = 0) -> dict:
    """Themes derived from questions: one theme per build-half question, holding the threads that
    cite its evidence blocks (threads may repeat); an upper bound for question-shaped binning,
    to be evaluated on the other half of each conversation's questions."""
    out = themes_path(variant, "oracle")
    done = {}
    for conv, (g, qs) in build.load_all(variant).items():
        block_of = g.parent_of()
        cites = defaultdict(set)
        for t in scored_threads(g):
            for b in g.children("provenance", [t]):
                cites[b].add(g.payload[t].title)
        themes: dict[str, list[str]] = {}
        for i, q in enumerate(qs):
            if i % 2 != build_half or not q.scorable:
                continue
            gold_blocks = {
                block_of[g.index[t.id.replace("answer_", "").replace("noans_", "")]]
                for t in q.turns
                if t.gold
            }
            members = sorted({t for b in gold_blocks for t in cites.get(b, ())})
            if members:
                themes[f"{q.qtype} #{i}"] = members
        done[conv] = {"conv": conv, "themes": themes}
    with out.open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in done.values())
    return done


def _nmi(a: dict[int, str], b: dict[int, str]) -> float:
    """Normalized mutual information between two labelings of the same threads."""
    import math

    keys = [k for k in a if k in b]
    if len(keys) < 2:
        return float("nan")
    n = len(keys)
    pa, pb, pab = defaultdict(int), defaultdict(int), defaultdict(int)
    for k in keys:
        pa[a[k]] += 1
        pb[b[k]] += 1
        pab[(a[k], b[k])] += 1
    mi = sum(c / n * math.log((c / n) / ((pa[x] / n) * (pb[y] / n))) for (x, y), c in pab.items())
    ha = -sum(c / n * math.log(c / n) for c in pa.values())
    hb = -sum(c / n * math.log(c / n) for c in pb.values())
    return mi / math.sqrt(ha * hb) if ha and hb else float("nan")


async def themes(
    variant: str,
    client: SystemOne,
    model: str,
    key_env: str,
    facets: Sequence[str],
    eval_half: int | None = None,
    top_k: int = 3,
    only: Sequence[str] = (),
) -> str:
    """Per facet: theme AUROC, evidence blocks under the top-k themes' threads, the same count of
    top threads by thread score (equal budget), tokens. Across facets: the union of the top-k
    themes' threads, and the normalized mutual information between facet partitions."""
    grouped = {}
    build_half = 1 - eval_half if eval_half is not None else 0
    for f in facets:
        if f == "oracle":
            grouped[f] = oracle_facet(variant, build_half)
        else:
            grouped[f] = await group_titles(variant, model, key_env, facet=f, build_half=build_half)
    thread_scores = {
        r["qid"]: r["scores"] for r in load_rows(RESULTS / f"{variant}-ledger-jev.jsonl")
    }
    rows: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    nmi: dict[tuple[str, str], list[float]] = defaultdict(list)
    sizes: dict[str, list[float]] = defaultdict(list)
    score_rows = {f: RESULTS / f"{variant}-graph-theme-{f}.jsonl" for f in facets}
    for f in facets:
        score_rows[f].write_text("")
    for conv, (g, qs) in build.load_all(variant).items():
        if only and conv not in only:
            continue
        by_title = {g.payload[t].title: t for t in scored_threads(g)}
        block_of = g.parent_of()
        members = {}
        for f in facets:
            members[f] = {
                name: [by_title[x] for x in ts if x in by_title]
                for name, ts in grouped[f][conv]["themes"].items()
            }
            members[f] = {n: m for n, m in members[f].items() if m}
        labelings = {}
        for f in facets:
            lab: dict[int, str] = {}
            for name, ms in members[f].items():
                for t in ms:
                    lab.setdefault(t, name)
            labelings[f] = lab
        for i, f1 in enumerate(facets):
            for f2 in facets[i + 1 :]:
                nmi[(f1, f2)].append(_nmi(labelings[f1], labelings[f2]))
        for i, q in enumerate(qs):
            if not q.scorable or (eval_half is not None and i % 2 != eval_half):
                continue
            group = "aggregation" if q.qtype in offline.AGGREGATION else "single-fact"
            gold_blocks = {
                block_of[g.index[t.id.replace("answer_", "").replace("noans_", "")]]
                for t in q.turns
                if t.gold
            }
            sp = thread_scores.get(q.qid, {})
            ranked_threads = [
                by_title[t] for t in sorted(sp, key=lambda t: -sp[t]) if t in by_title
            ]

            def cov(threads, g=g, gold_blocks=gold_blocks) -> float:
                reached = set(g.children("provenance", list(threads)))
                return len(reached & gold_blocks) / len(gold_blocks)

            union: set[int] = set()
            for f in facets:
                names = list(members[f])
                texts = {}
                for j, n in enumerate(names):
                    titles = "; ".join(g.payload[t].title for t in members[f][n])
                    texts[j] = f"Theme: {n}\nThreads: {titles}"[:THEME_CAP]
                p, tok = await score_items(client, q, texts, ledger.RELEVANCE)
                with score_rows[f].open("a") as fh:
                    row = {
                        "qid": q.qid,
                        "scores": {names[j]: v for j, v in p.items()},
                        "tokens": tok,
                    }
                    fh.write(json.dumps(row) + "\n")
                y = {j: cov(members[f][n]) > 0 for j, n in enumerate(names)}
                top = sorted(p, key=lambda j: -p[j])[:top_k]
                opened = {t for j in top for t in members[f][names[j]]}
                union |= opened
                same_k = ranked_threads[: len(opened)]
                _record(
                    rows,
                    f"{f}: top-{top_k} themes' threads",
                    group,
                    list(p.values()),
                    list(y.values()),
                    cov(opened),
                    tok,
                )
                _record(rows, f"{f}: same count of top threads", group, [], [], cov(same_k), 0)
                sizes[f].append(len(opened) / max(1, len(by_title)))
            if len(facets) > 1:
                _record(rows, "union of facets", group, [], [], cov(union), 0)
                same_u = ranked_threads[: len(union)]
                _record(rows, "union: same count of top threads", group, [], [], cov(same_u), 0)
                sizes["union"].append(len(union) / max(1, len(by_title)))
    lines = [report(rows)]
    lines.append(
        "share of threads opened: "
        + ", ".join(f"{f} {sum(v) / len(v):.2f}" for f, v in sizes.items())
    )
    if nmi:
        cells = []
        for (a, b), v in nmi.items():
            ok = [x for x in v if x == x]
            cells.append(f"{a}×{b} {sum(ok) / max(1, len(ok)):.2f}")
        lines.append("facet orthogonality (NMI, 0 = independent): " + ", ".join(cells))
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["threads", "themes"])
    ap.add_argument("--variant", default="beam-1m:15")
    ap.add_argument("--shapes", nargs="+", default=["title", "headtail", "full"])
    ap.add_argument("--only", nargs="*", default=())
    ap.add_argument("--writer", default="google/gemini-2.5-flash-lite")
    ap.add_argument("--key-env", default="OPENROUTER_API")
    ap.add_argument("--facets", nargs="+", default=["generic"], help=f"{list(FACETS)} or oracle")
    ap.add_argument("--eval-half", type=int, help="0|1: this half of each conversation's questions")
    ap.add_argument("--top-k", type=int, default=3)
    a = ap.parse_args(argv)
    client = SystemOne(
        "https://openrouter.ai/api", "typesafe/jev-1.13", a.key_env, cache_salt="items"
    )
    if a.what == "threads":
        print(asyncio.run(threads(a.variant, client, a.shapes, a.only)))
    else:
        out = themes(a.variant, client, a.writer, a.key_env, a.facets, a.eval_half, a.top_k, a.only)
        print(asyncio.run(out))


if __name__ == "__main__":
    main()

"""F: query-free need scores per memory item, and evidence retained under a storage budget.

Each unique user turn gets two isolated Nouls in one pass: `need` (will the user come back to
this?) and `personal` (does it state a fact about the user?). `personal` is the artifact control:
LongMemEval's evidence is LLM-written personal facts inserted into generic chat, so a style
detector could retain evidence without estimating need at all.

    uv run python -m memtech.dmm.need score kev08b --base-url http://127.0.0.1:8009 --key-env ''
    uv run python -m memtech.dmm.need retain results/dmm/need-kev08b.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
from collections.abc import Sequence
from pathlib import Path

from memtech.dmm import data, metrics
from memtech.dmm.filter import SystemOne, _chunks, item_block
from memtech.dmm.run import RESULTS

STATE = (
    "You are the memory of a personal AI assistant. You see one message a user sent in a past "
    "conversation and decide what is worth keeping for future conversations with this user."
)
NEED = "Is the user likely to rely on the information in this message in a future conversation?"
PERSONAL = "Does this message state a fact about the user's own life, plans, or preferences?"


def unique_turns(variant: str) -> dict[str, data.Item]:
    out: dict[str, data.Item] = {}
    for q in data.load(variant):
        for t in q.turns:
            out.setdefault(t.id, t)
    return out


async def score(client: SystemOne, name: str, variant: str, max_n: int, concurrency: int) -> Path:
    items = list(unique_turns(variant).values())
    out = RESULTS / f"need-{name}.jsonl"
    done = set()
    if out.exists():
        done = {json.loads(line)["id"] for line in out.read_text().splitlines() if line}
    todo = [it for it in items if it.id not in done]
    blocks = [item_block(it, 2000) for it in todo]
    chunks = _chunks(blocks, max_n // 2, 60_000)
    sem = asyncio.Semaphore(concurrency)
    n = 0

    async def one(chunk: list[int]) -> None:
        nonlocal n
        qs = {}
        for i in chunk:
            qs[f"n{i}"] = {"type": "noul", "instructions": f"{blocks[i]}\n\n{NEED}"}
            qs[f"p{i}"] = {"type": "noul", "instructions": f"{blocks[i]}\n\n{PERSONAL}"}
        async with sem:
            answers, tokens, _ = await client.ask(STATE, qs)
        with out.open("a") as fh:
            for i in chunk:
                row = {
                    "id": todo[i].id,
                    "need": answers[f"n{i}"]["noul"],
                    "personal": answers[f"p{i}"]["noul"],
                    "tokens": tokens / len(chunk),
                }
                fh.write(json.dumps(row) + "\n")
        n += 1
        if n % 20 == 0 or n == len(chunks):
            print(f"[need-{name}] {n}/{len(chunks)} requests", file=sys.stderr, flush=True)

    await asyncio.gather(*(one(c) for c in chunks))
    return out


def retain(need_file: Path, budgets: Sequence[float], variant: str = "s", split: str = "test"):
    """Keep turns by policy up to `budget` of the user-text chars; report evidence kept."""
    scores = {}
    for line in need_file.read_text().splitlines():
        r = json.loads(line)
        scores[r["id"]] = r
    qs = [q for q in data.load(variant) if q.scorable]
    assign = data.split(data.load(variant))
    qs = [q for q in qs if split == "all" or assign[q.qid] == split]
    rng = random.Random(0)
    policies = {
        "need": lambda t, i: scores[t.id]["need"],
        "personal": lambda t, i: scores[t.id]["personal"],
        "need×personal": lambda t, i: scores[t.id]["need"] * scores[t.id]["personal"],
        "recency": lambda t, i: i,
        "random": lambda t, i: rng.random(),
    }
    rows = []
    for b in budgets:
        for name, key in policies.items():
            kept_turns, kept_sess = [], []
            for q in qs:
                turns = list(q.turns)
                total = sum(len(t.text) for t in turns)
                order = sorted(range(len(turns)), key=lambda i: -key(turns[i], i))
                kept, used = set(), 0
                for i in order:
                    if used + len(turns[i].text) > b * total:
                        continue
                    kept.add(turns[i].id)
                    used += len(turns[i].text)
                gold = [t.id for t in turns if t.gold]
                gold_s = {t.session_id for t in turns if t.gold}
                kept_s = {t.session_id for t in turns if t.id in kept and t.gold}
                kept_turns.append(sum(g in kept for g in gold) / len(gold))
                kept_sess.append(len(kept_s) / len(gold_s))
            lo, hi = metrics.bootstrap_ci(kept_turns)
            rows.append((b, name, sum(kept_turns) / len(qs), lo, hi, sum(kept_sess) / len(qs)))
    ys = [("answer" in i) for i in scores]
    need_auc = metrics.auroc([s["need"] for s in scores.values()], ys)
    pers_auc = metrics.auroc([s["personal"] for s in scores.values()], ys)
    lines = [
        f"AUROC vs gold turns (all unique turns): need {need_auc:.3f}, personal {pers_auc:.3f}",
        "budget | policy | gold turns kept [95% CI] | gold turns' sessions kept",
        "--- | --- | --- | ---",
    ]
    for b, name, m, lo, hi, s in rows:
        lines.append(f"{b:.0%} | {name} | {m:.3f} [{lo:.3f},{hi:.3f}] | {s:.3f}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score")
    s.add_argument("name")
    s.add_argument("--base-url", default="https://api.typesafe.ai")
    s.add_argument("--model", default="jev-latest")
    s.add_argument("--key-env", default="TYPESAFE_API_KEY")
    s.add_argument("--usd-per-mtok", type=float, default=0.042)
    s.add_argument("--variant", default="s")
    s.add_argument("--max-n", type=int, default=256)
    s.add_argument("--concurrency", type=int, default=2)
    r = sub.add_parser("retain")
    r.add_argument("need_file", type=Path)
    r.add_argument("--budgets", default="0.5,0.25,0.1")
    r.add_argument("--split", default="test")
    a = ap.parse_args(argv)
    if a.cmd == "score":
        client = SystemOne(
            a.base_url, a.model, a.key_env or None, a.usd_per_mtok, cache_salt=a.name
        )
        out = asyncio.run(score(client, a.name, a.variant, a.max_n, a.concurrency))
        print(out)
    else:
        print(retain(a.need_file, [float(x) for x in a.budgets.split(",")], split=a.split))


if __name__ == "__main__":
    main()

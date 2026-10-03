"""Look into any benchmark `data.load` knows: what is on disk, how big it is, and random questions
with the turns that answer them. Claude Code projects are built here too; the rest are downloads.

    uv run datasets                                    # names on disk
    uv run datasets build claude:<slug>
    uv run datasets stats beam-1m:5
    uv run datasets sample claude:<slug> -n 5 --type knowledge_update
"""

from __future__ import annotations

import argparse
import asyncio
import random
import re
import statistics
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from dotenv import load_dotenv

from memtech.dmm import beam, claude_dataset, data, locomo

SHOWN_EVIDENCE = 10
ENV = Path(__file__).resolve().parents[3] / ".env"


def _canon(turn_id: str) -> str:
    return re.sub(r"^(answer|noans)_", "", turn_id)


def available() -> list[str]:
    names = [v for v, f in data.FILES.items() if (data.DATA_DIR / f).exists()]
    names += [
        f"beam-{t}"
        for t, f in beam.TIERS.items()
        if (beam.DATA / f"{f}-00000-of-00001.parquet").exists()
    ]
    names += ["locomo"] if locomo.DATA.exists() else []
    names += [f"claude:{p.stem}" for p in sorted(claude_dataset.OUT.glob("*.json"))]
    return names


def _spread(xs: list[int]) -> str:
    if min(xs) == max(xs):
        return f"{xs[0]:,}"
    return f"{int(statistics.median(xs)):,} median ({min(xs):,}–{max(xs):,})"


def stats(name: str) -> str:
    qs = data.load(name)
    histories: dict[tuple, data.Question] = {}
    for q in qs:
        histories.setdefault(tuple(_canon(s.id) for s in q.sessions), q)
    hs = list(histories.values())
    chars = [sum(len(t.text) + len(t.reply) for t in q.turns) for q in hs]
    evidence = [sum(t.gold for t in q.turns) for q in qs if not q.abstention] or [0]
    lines = [
        f"{name}: {len(qs):,} questions over {len(hs):,} histor{'y' if len(hs) == 1 else 'ies'}",
        f"history: {_spread([len(q.turns) for q in hs])} turns, "
        f"{_spread([len(q.sessions) for q in hs])} sessions, {_spread(chars)} chars",
        f"evidence turns per question: {_spread(evidence)}; "
        f"{sum(q.abstention for q in qs):,} abstention, "
        f"{sum(bool(q.stale_ids) for q in qs):,} with stale turns",
        "",
    ]
    types = Counter(q.qtype for q in qs)
    width = max(map(len, types))
    lines += [f"  {t:<{width}}  {n:>5,}" for t, n in sorted(types.items())]
    return "\n".join(lines)


def _turn(tag: str, t: data.Item) -> str:
    out = f"  {tag} {_canon(t.id)} ({t.date})\n    user: {t.text[:500]!r}"
    return out + (f"\n    assistant: {t.reply[:300]!r}" if t.reply else "")


def sample(name: str, n: int = 5, qtype: str = "", seed: int = 0) -> str:
    """Questions with their provenance: the evidence turns and, for updates, the stale ones."""
    qs = data.load(name)
    pool = [q for q in qs if not qtype or q.qtype == qtype]
    if not pool:
        types = sorted({q.qtype for q in qs})
        raise SystemExit(f"no {qtype!r} questions in {name}; types: {', '.join(types)}")
    out = []
    for q in random.Random(seed).sample(pool, min(n, len(pool))):
        stale = {str(i) for i in q.stale_ids}
        is_stale = [t for t in q.turns if {_canon(t.id), t.id.rsplit("_", 1)[-1]} & stale]
        gold = [t for t in q.turns if t.gold and t not in is_stale]
        out.append(f"### {q.qid} [{q.qtype}{', abstention' if q.abstention else ''}] {q.date}")
        out.append(f"Q: {q.question}\nA: {q.answer}")
        if q.rubric:
            out.append(f"rubric: {list(q.rubric)}")
        out.append(f"history: {len(q.turns):,} turns in {len(q.sessions):,} sessions")
        out += [_turn("evidence", t) for t in gold[:SHOWN_EVIDENCE]]
        if len(gold) > SHOWN_EVIDENCE:
            out.append(f"  … {len(gold) - SHOWN_EVIDENCE} more evidence turns")
        out += [_turn("stale", t) for t in is_stale]
        if not gold:
            out.append("  no evidence turns")
        out.append("")
    return "\n".join(out)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="datasets", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("list", help="names on disk (the default)")
    sub.add_parser("stats").add_argument("name")
    p = sub.add_parser("sample")
    p.add_argument("name")
    p.add_argument("-n", type=int, default=5)
    p.add_argument("--type", default="", help="one question type, e.g. knowledge_update")
    p.add_argument("--seed", type=int, default=0)
    p = sub.add_parser("build", help="claude:<slug> from ~/.claude/projects/<slug>")
    p.add_argument("name")
    p.add_argument("--model", default="openai/gpt-4.1-mini")
    p.add_argument("--key-env", default="OPENROUTER_API")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        kind, _, slug = a.name.partition(":")
        if kind != "claude" or not slug:
            raise SystemExit(f"only claude:<slug> is built here, got {a.name!r}")
        load_dotenv(ENV)
        print(asyncio.run(claude_dataset.build(slug, a.model, a.key_env)))
    elif a.cmd == "stats":
        print(stats(a.name))
    elif a.cmd == "sample":
        print(sample(a.name, a.n, a.type, a.seed))
    else:
        print("\n".join(available()))
        print("\nbeam-* and locomo take :<n> for the first n conversations, e.g. beam-1m:5")


if __name__ == "__main__":
    main()

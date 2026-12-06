"""Look into any benchmark `data.load` knows: what is on disk, how big it is, and random questions
with the turns that answer them. Claude Code projects are built here too; the rest are downloads.

    uv run datasets                                    # names on disk
    uv run datasets build claude:<slug>[@<version>]
    uv run datasets stats beam-1m:5
    uv run datasets sample claude:<slug> -n 5 --type knowledge_update
"""

from __future__ import annotations

import asyncio
import random
import re
import statistics
from collections import Counter
from typing import Annotated

import typer

from memtech.dmm import beam, claude_dataset, data, locomo

SHOWN_EVIDENCE = 10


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


app = typer.Typer(
    help=__doc__.split("\n\n")[0],
    add_completion=False,
    rich_markup_mode=None,
    pretty_exceptions_show_locals=False,
)


@app.callback(invoke_without_command=True)
def _default(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        list_()


@app.command("list")
def list_() -> None:
    """Names on disk."""
    print("\n".join(available()))
    print("\nbeam-* and locomo take :<n> for the first n conversations, e.g. beam-1m:5")


@app.command("stats")
def stats_cmd(name: str) -> None:
    """Questions, histories, evidence and question types."""
    print(stats(name))


@app.command("sample")
def sample_cmd(
    name: str,
    n: Annotated[int, typer.Option("-n")] = 5,
    qtype: Annotated[str, typer.Option("--type", help="e.g. knowledge_update")] = "",
    seed: int = 0,
) -> None:
    """Random questions with their evidence and stale turns."""
    print(sample(name, n, qtype, seed))


@app.command("build")
def build_cmd(
    name: Annotated[str, typer.Argument(help="claude:<slug>[@<version>]")],
    model: Annotated[str, typer.Option(help="for the local claude -p, at high effort")] = "sonnet",
    openrouter: Annotated[str, typer.Option(metavar="MODEL", help="write with OpenRouter")] = "",
    verifier: Annotated[
        str, typer.Option(metavar="MODEL", help="check the questions with this OpenRouter model")
    ] = "",
    seed: Annotated[
        int, typer.Option(help="which facts become questions; vary it for a new set")
    ] = 0,
    automated: Annotated[
        bool,
        typer.Option(
            "--automated",
            help="keep the user turns nobody typed: hooks, tasks, teammates, compactions",
        ),
    ] = False,
) -> None:
    """A benchmark from ~/.claude/projects/<slug>."""
    kind, _, slug = name.partition(":")
    if kind != "claude" or not slug:
        raise SystemExit(f"only claude:<slug> is built here, got {name!r}")
    print(
        asyncio.run(
            claude_dataset.build(slug, model, openrouter, automated, seed=seed, verifier=verifier)
        )
    )


if __name__ == "__main__":
    app()

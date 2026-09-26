"""Arms composed from per-item score files.

Questions in a System One request are evaluated in isolation, so an arm that asks the filter
about a subset of items gets exactly the flat run's scores for that subset. B and C are therefore
exact re-rankings of existing runs; their read cost is estimated from the share of item text read.

    uv run python -m memtech.dmm.arms rerank results/dmm/s-turn-bm25-norm.jsonl \
        results/dmm/s-turn-kev08b-branches.jsonl --top 50
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from memtech.dmm import data, metrics
from memtech.dmm.run import RESULTS, load_rows, summarize


def _texts(variant: str, gran: str) -> dict[str, dict[str, int]]:
    """qid -> item id -> text length in chars (proxy for tokens read)."""
    out = {}
    for q in data.load(variant):
        items = q.turns if gran == "turn" else q.sessions
        out[q.qid] = {it.id: len(it.text) for it in items}
    return out


def _row(base: dict, ranked: list[str], all_ids: list[str], read_share: float, filt: dict) -> dict:
    return {
        **{k: base[k] for k in ("qid", "qtype", "split", "scorable", "gran")},
        "is_prob": False,
        "metrics": metrics.all_metrics(ranked, all_ids, base["gran"] == "turn"),
        "scores": {i: -r for r, i in enumerate(ranked)},
        "n_items": len(all_ids),
        "tokens": round(filt["tokens"] * read_share),
        "usd": filt["usd"] * read_share,
        "requests": filt["requests"],
        "ms": filt["ms"] * read_share,
        "read_share": round(read_share, 4),
    }


def rerank(first: Path, filt: Path, top: int, variant: str = "s") -> Path:
    """B: first-stage top-k re-ordered by filter probability; the tail keeps first-stage order."""
    f = {r["qid"]: r for r in load_rows(filt)}
    sizes = _texts(variant, f[next(iter(f))]["gran"])
    out = RESULTS / f"{first.stem}--rerank{top}-{filt.stem.split('-', 2)[-1]}.jsonl"
    with out.open("w") as fh:
        for r in load_rows(first):
            if r["qid"] not in f:
                continue
            order = sorted(r["scores"], key=lambda i: -r["scores"][i])
            head = sorted(order[:top], key=lambda i: -f[r["qid"]]["scores"][i])
            ranked = head + order[top:]
            sz = sizes[r["qid"]]
            share = sum(sz[i] for i in order[:top]) / max(1, sum(sz.values()))
            fh.write(json.dumps(_row(r, ranked, list(r["scores"]), share, f[r["qid"]])) + "\n")
    return out


def fuse(a: Path, b: Path, k: int = 60) -> Path:
    """Reciprocal-rank fusion of two full runs (cost = both runs)."""
    rows_b = {r["qid"]: r for r in load_rows(b)}
    out = RESULTS / f"{a.stem}--rrf--{b.stem.split('-', 2)[-1]}.jsonl"
    with out.open("w") as fh:
        for ra in load_rows(a):
            rb = rows_b.get(ra["qid"])
            if rb is None:
                continue
            rank_a = {
                i: n for n, i in enumerate(sorted(ra["scores"], key=lambda i: -ra["scores"][i]))
            }
            rank_b = {
                i: n for n, i in enumerate(sorted(rb["scores"], key=lambda i: -rb["scores"][i]))
            }
            fused = sorted(ra["scores"], key=lambda i: -(1 / (k + rank_a[i]) + 1 / (k + rank_b[i])))
            row = _row(ra, fused, list(ra["scores"]), 1.0, rb)
            fh.write(json.dumps(row) + "\n")
    return out


def expand(sess: Path, turns: Path, top_sessions: int, variant: str = "s") -> Path:
    """C: rank sessions with any session-level run, then rank turns inside the top sessions.

    Cost = the session run's own cost + the turn run's cost for the expanded turns only.
    Turns outside the expanded sessions follow, ordered by their session's rank.
    """
    s_rows = {r["qid"]: r for r in load_rows(sess)}
    t_rows = {r["qid"]: r for r in load_rows(turns)}
    tsize = _texts(variant, "turn")
    out = RESULTS / f"{variant}-turn-expand{top_sessions}--{sess.stem}--{turns.stem}.jsonl"

    def session_of(turn_id: str) -> str:
        return "_".join(turn_id.split("_")[:-1]).replace("noans", "answer")

    with out.open("w") as fh:
        for qid, t in t_rows.items():
            if qid not in s_rows:
                continue
            s = s_rows[qid]
            sess_rank = [
                x.replace("noans", "answer")
                for x in sorted(s["scores"], key=lambda i: -s["scores"][i])
            ]
            pos = {sid: r for r, sid in enumerate(sess_rank)}
            chosen = set(sess_rank[:top_sessions])
            inside = [i for i in t["scores"] if session_of(i) in chosen]
            outside = [i for i in t["scores"] if session_of(i) not in chosen]
            ranked = sorted(inside, key=lambda i: -t["scores"][i])
            ranked += sorted(outside, key=lambda i: (pos.get(session_of(i), 1e9), -t["scores"][i]))
            share = sum(tsize[qid][i] for i in inside) / max(1, sum(tsize[qid].values()))
            row = _row(t, ranked, list(t["scores"]), share, t)
            row["tokens"] += s["tokens"]
            row["usd"] += s["usd"]
            row["ms"] += s["ms"]
            row["requests"] += s["requests"]
            row["n_expanded_turns"] = len(inside)
            fh.write(json.dumps(row) + "\n")
    return out


def expand_blocks(blk: Path, turns: Path, top: int, variant: str) -> Path:
    """C at block granularity: score blocks, then rank turns inside the top blocks."""
    from memtech.dmm.run import blocks

    b_rows = {r["qid"]: r for r in load_rows(blk)}
    t_rows = {r["qid"]: r for r in load_rows(turns)}
    qs = {q.qid: q for q in data.load(variant)}
    tsize = _texts(variant, "turn")
    out = RESULTS / f"{variant}-turn-bexpand{top}--{blk.stem}--{turns.stem}.jsonl"
    with out.open("w") as fh:
        for qid, t in t_rows.items():
            if qid not in b_rows:
                continue
            b = b_rows[qid]
            members = {item.id: ids for item, ids in blocks(qs[qid])}
            order = sorted(b["scores"], key=lambda i: -b["scores"][i])
            chosen = [i for bid in order[:top] for i in members[bid]]
            rest = [i for bid in order[top:] for i in members[bid]]
            ranked = sorted(chosen, key=lambda i: -t["scores"][i]) + rest
            share = sum(tsize[qid][i] for i in chosen) / max(1, sum(tsize[qid].values()))
            row = _row(t, ranked, list(t["scores"]), share, t)
            for k in ("tokens", "usd", "ms", "requests"):
                row[k] += b[k]
            fh.write(json.dumps(row) + "\n")
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rerank")
    r.add_argument("first", type=Path)
    r.add_argument("filt", type=Path)
    r.add_argument("--top", type=int, default=50)
    f = sub.add_parser("fuse")
    f.add_argument("a", type=Path)
    f.add_argument("b", type=Path)
    f.add_argument("--k", type=int, default=60)
    be = sub.add_parser("bexpand")
    be.add_argument("blk", type=Path)
    be.add_argument("turns", type=Path)
    be.add_argument("--top", type=int, default=8)
    be.add_argument("--variant", default="s")
    e = sub.add_parser("expand")
    e.add_argument("sess", type=Path)
    e.add_argument("turns", type=Path)
    e.add_argument("--top-sessions", type=int, default=5)
    a = ap.parse_args(argv)
    if a.cmd == "rerank":
        out = rerank(a.first, a.filt, a.top)
    elif a.cmd == "bexpand":
        out = expand_blocks(a.blk, a.turns, a.top, a.variant)
    elif a.cmd == "fuse":
        out = fuse(a.a, a.b, a.k)
    else:
        out = expand(a.sess, a.turns, a.top_sessions)
    print(summarize([out], split="test"))


if __name__ == "__main__":
    main()

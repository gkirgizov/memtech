"""End-to-end benchmark tables from QA traces: an arm's accuracy against a reference arm, paired
on the questions both answered, by split and question group, with cost per question.

    uv run python -m memtech.memgraph.bench beam --arm beam-1m:15-graph-soft-raw \
        --ref beam-1m:15-turn-jev
    uv run python -m memtech.memgraph.bench locomo --arm locomo-graph-soft-raw \
        --ref locomo-turn-jev--clean
"""

from __future__ import annotations

import argparse
import re
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from memtech.dmm import metrics, offline, qa

OUTPUTS = Path(__file__).resolve().parents[3] / "outputs"


def runs_for(stems: Sequence[str]) -> list[Path]:
    """Every run directory whose tasks file stem is one of `stems` (exact), oldest first."""
    out = []
    for cfg in OUTPUTS.glob("longmemeval-dmm--*/*/config.toml"):
        m = re.search(r'tasks_file = "results/dmm/qa/(.+)\.jsonl"', cfg.read_text())
        if m and m.group(1) in stems and (cfg.parent / "traces.jsonl").exists():
            out.append(cfg.parent)
    return sorted(out, key=lambda p: p.stat().st_mtime)


def answers(stems: Sequence[str]) -> dict[str, dict]:
    """qid -> trace row, later runs overriding earlier ones for the same question."""
    rows: dict[str, dict] = {}
    for d in runs_for(stems):
        for r in qa.load_traces(d):
            if r.get("correct") is not None:
                rows[r["qid"]] = r
    return rows


def group_of(r: dict, dataset: str, by_type: bool = False) -> str:
    if dataset != "beam" or by_type:
        return r.get("qtype", "?")
    if r.get("qtype") == "abstention":
        return "abstention"
    return "aggregation" if r.get("qtype") in offline.AGGREGATION else "single-fact"


def table(dataset: str, arm: Sequence[str], ref: Sequence[str], by_type: bool = False) -> str:
    a, b = answers(arm), answers(ref)
    shared = sorted(set(a) & set(b))
    lines = [
        f"{dataset}: {' + '.join(arm)} vs {' + '.join(ref)}; answered {len(a)} / {len(b)}, "
        f"paired on {len(shared)}",
        "split | group | n | arm | ref | Δ [95% CI] | cost per q arm / ref",
        " | ".join("---" for _ in range(7)),
    ]
    splits = ("dev", "held-out") if dataset == "beam" else ("all",)  # claude: one split
    for split in splits:
        qids = [
            q for q in shared if dataset != "beam" or (offline.conv(q) <= 5) == (split == "dev")
        ]
        groups = defaultdict(list)
        for q in qids:
            groups[group_of(a[q], dataset, by_type)].append(q)
        groups["all"] = qids
        for g, qs in sorted(groups.items(), key=lambda kv: (kv[0] == "all", kv[0])):
            if not qs:
                continue
            x = [float(a[q]["correct"]) for q in qs]
            y = [float(b[q]["correct"]) for q in qs]
            d, lo, hi = metrics.paired_diff_ci(x, y)
            ca = sum(a[q]["cost"] for q in qs) / len(qs)
            cb = sum(b[q]["cost"] for q in qs) / len(qs)
            lines.append(
                f"{split} | {g} | {len(qs)} | {sum(x) / len(x):.3f} | {sum(y) / len(y):.3f} | "
                f"{d:+.3f} [{lo:+.3f}, {hi:+.3f}] | ${ca:.4f} / ${cb:.4f}"
            )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", choices=["beam", "locomo", "claude"])
    ap.add_argument("--arm", required=True, nargs="+", help="tasks-file stems of the arm")
    ap.add_argument("--ref", required=True, nargs="+", help="tasks-file stems of the reference")
    ap.add_argument("--by-type", action="store_true")
    a = ap.parse_args(argv)
    print(table(a.dataset, a.arm, a.ref, a.by_type))


if __name__ == "__main__":
    main()

"""One-line live verdict for a growing run: paired R@5 vs a reference run, spend, kill flag.

while true; do uv run python -m memtech.dmm.watch RUN.jsonl REF.jsonl; sleep 60; done
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from memtech.dmm import metrics


def line(run: Path, ref: Path, metric: str = "recall_all@5", level: str = "turn") -> str:
    rows = [json.loads(x) for x in run.read_text().splitlines() if x] if run.exists() else []
    refs = {r["qid"]: r for r in map(json.loads, ref.read_text().splitlines())}
    pairs = [(r, refs[r["qid"]]) for r in rows if r["scorable"] and r["qid"] in refs]
    usd = sum(r["usd"] for r in rows)
    if len(pairs) < 10:
        return f"{run.stem}: n={len(pairs)} (waiting for 10) ${usd:.3f}"
    a = [r["metrics"][level][metric] for r, _ in pairs]
    b = [f["metrics"][level][metric] for _, f in pairs]
    d, lo, hi = metrics.paired_diff_ci(a, b)
    verdict = "KILL" if hi < 0 else "WIN" if lo > 0 else "open"
    return (
        f"{run.stem}: n={len(pairs)} {level}.{metric} "
        f"{sum(a) / len(a):.3f} vs ref {sum(b) / len(b):.3f} "
        f"Δ{d:+.3f} [{lo:+.3f},{hi:+.3f}] {verdict} | ${usd:.3f} (${usd / len(rows):.4f}/q)"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("ref", type=Path)
    ap.add_argument("--metric", default="recall_all@5")
    ap.add_argument("--level", default="turn")
    a = ap.parse_args()
    print(line(a.run, a.ref, a.metric, a.level), flush=True)


if __name__ == "__main__":
    main()

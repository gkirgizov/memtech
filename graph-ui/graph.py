"""Generate a frozen BEAM conversation using the same graph projection as live memory."""

from __future__ import annotations

import gzip
import json
from dataclasses import asdict
from pathlib import Path

from memtech.memory.graph_ui import Graph, Node, project, schema

HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE / "snapshots" / "beam-1m-c6.json.gz"


def snapshot():
    """Freeze one public dev conversation, using the same builder as the experiments."""
    from memtech.dmm import beam
    from memtech.memgraph import arrays, build

    variant = "beam-1m:15"

    def read(name):
        with (HERE.parent / "results" / "dmm" / f"{name}-{variant}.jsonl").open() as f:
            return [r for r in map(json.loads, f) if r["conv"] == "c6"]

    q = next(q for q in beam.load("1m", 6) if build.conv_key(q) == "c6")
    g = build.build(variant, "c6", q, read("ledger"), [], arrays.Numpy(), read("themes"))
    nodes, links = project(g)
    obj = {"schema": schema(), "nodes": {k: asdict(n) for k, n in nodes.items()}, "links": links}
    SNAPSHOT.parent.mkdir(exist_ok=True)
    tmp = SNAPSHOT.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(obj, ensure_ascii=False).encode(), mtime=0))
    tmp.replace(SNAPSHOT)
    print(f"Snapshot {SNAPSHOT} ({len(nodes)} nodes, {len(links)} links)")


def demo():
    if not SNAPSHOT.exists():
        snapshot()
    with gzip.open(SNAPSHOT, "rt") as f:
        obj = json.load(f)
    return Graph({k: Node(**v) for k, v in obj["nodes"].items()}, obj["links"])


if __name__ == "__main__":
    snapshot()

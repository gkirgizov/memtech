"""Read-only projection of memtech's graph. Stable IDs survive appends and reindexing."""

from __future__ import annotations

import gzip
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE / "snapshots" / "beam-1m-c6.json.gz"


def schema():
    """Adapter hints, independent of which kinds are present or how they are nested."""
    return {
        "anchor": "block",
        "levels": {
            "theme": dict(color="#ffcf84", prominent=True, trim=" Concepts", countChildren=True),
            "thread": dict(color="#94d8ff", prominent=True, body="Topic notes"),
            "session": dict(color="#88e6c8", evidence="thread", countChildren=True),
            "block": dict(color="#bba6ff", evidence="thread"),
            "message": dict(color="#bed2e7", evidence="block", exchange=True),
        },
    }


def shorten(text, size=62):
    clean = " ".join(text.split())
    if len(clean) <= size:
        return clean
    return (clean[:size].rsplit(" ", 1)[0] or clean[:size]) + "…"


def date_label(day):
    for fmt in ("%B %d %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(day, fmt).strftime("%b %d, %Y").replace(" 0", " ")
        except ValueError:
            pass
    return day


@dataclass(frozen=True, slots=True)
class Node:
    kind: str
    title: str
    date: str = ""
    text: str = ""
    reply: str = ""
    preview: str = ""


def excerpt(text, day):
    """An extract from the first saved note, falling back to the first prompt."""
    text = re.sub(
        r"^(?:User asks (?:about |for (?:help (?:with |on )?|explanation of )?|to )?"
        r"|Assistant explains )",
        "",
        text,
        flags=re.IGNORECASE,
    )
    if day:
        text = re.sub(r"(?i)[, (]*(?:on )?" + re.escape(day) + r"[.)]*$", "", text)
    return shorten(text[:1].upper() + text[1:], 46)


def project(g):
    """Read the store's typed payloads and CSR, including all cross-links."""
    nodes, links = {}, []
    notes = {}
    for index in g.of_kind("thread"):
        for entry in g.payload[index].facts:
            notes.setdefault(entry["block"], entry["fact"])
    for name, adj in g.edges.items():
        ptr, indices = adj.csr(len(g))
        for i in range(len(g)):
            for j in indices[ptr[i] : ptr[i + 1]]:
                links.append((g.ids[i], g.ids[j], name))
    for i, key in enumerate(g.ids):
        kind, day = g.kind[i], g.date[i]
        if kind == "message":
            msg = g.payload[i]
            node = Node(kind, shorten(msg.text or msg.reply), day, msg.text, msg.reply)
        elif kind == "theme":
            node = Node(kind, key.split("/theme/", 1)[-1])
        elif kind == "thread":
            topic = g.payload[i]
            body = "\n\n".join(r["fact"] for r in topic.facts)
            node = Node(kind, topic.title, day, body)
        elif kind == "session":
            node = Node(kind, date_label(day) or key, day)
        elif kind == "block":
            first = g.index[key.removeprefix("block:")]
            start = g.payload[first].position + 1
            prompt = g.payload[first].text
            preview = excerpt(notes.get(g.ids[first]) or prompt, day)
            node = Node(kind, f"{date_label(day)} · #{start}", day, g.item[i], preview=preview)
        else:
            # New kinds work with a plain item until a richer payload adapter is available.
            node = Node(kind, shorten(g.item[i] or key), day, g.item[i])
        nodes[key] = node
    return nodes, links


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


class Live:
    """Only re-read changed session files. No recalls, model calls or writes to the store."""

    def __init__(self, path):
        self.path = path
        self.stamps = None
        self.sessions = {}
        self.topics = ({}, [])

    def poll(self):
        state = self.path / "graph" / "state.json"
        files = list(self.path.glob("*.json"))
        if state.is_file():
            files.append(state)
        stamps = {p: (s.st_mtime_ns, s.st_size, s.st_ino) for p in files if (s := p.stat())}
        if stamps == self.stamps:
            return None

        from memtech.dmm.claude_sessions import Turn
        from memtech.memgraph import arrays, build
        from memtech.memory import graph

        def part(turns, rows):
            q, _ = graph.question(turns)
            return project(build.build("plugin", graph.CONV, q, rows, [], arrays.Numpy(), []))

        sessions = {}
        for p in sorted(files):
            if p == state:
                continue
            if p in self.sessions and self.stamps[p] == stamps[p]:
                sessions[p] = self.sessions[p]
            else:
                turns = [Turn(**t) for t in json.loads(p.read_text())["turns"]]
                sessions[p] = part(turns, [])
        topics = self.topics
        if state not in stamps:
            topics = ({}, [])
        elif (self.stamps or {}).get(state) != stamps[state]:
            body = json.loads(state.read_text())
            if body["format"] != graph.FORMAT:
                raise ValueError("Unsupported memory graph format")
            # Threads can span session files. Keep provenance until both endpoints exist.
            rows = body["rows"]
            threads, _ = part([], rows)
            edges = dict.fromkeys(
                (build.thread_id(graph.CONV, r["thread"]), build.block_id(r["block"]), "provenance")
                for r in rows
            )
            topics = threads, list(edges)
        nodes, links = {}, []

        for ns, es in sessions.values():
            nodes.update(ns)
            links.extend(es)
        nodes.update(topics[0])
        links.extend(e for e in topics[1] if e[1] in nodes)
        result = Graph(nodes, links)
        self.sessions, self.stamps, self.topics = sessions, stamps, topics
        return result


class Graph:
    def __init__(self, nodes, links):
        self.nodes = nodes
        self.links = dict.fromkeys(map(tuple, links))

    def delta(self, old=None):
        # Send only new/updated labels and edge changes. Full bodies stay on the server.
        before = old.nodes if old else {}
        edges = old.links if old else {}
        nodes = {
            k: dict(kind=n.kind, title=n.title, date=n.date, preview=n.preview)
            for k, n in self.nodes.items()
            if before.get(k) != n
        }
        return dict(
            **({"schema": schema()} if old is None else {}),
            reset=old is None,
            nodes=nodes,
            removed=list(before.keys() - self.nodes.keys()),
            links=[e for e in self.links if e not in edges],
            unlinked=[e for e in edges if e not in self.links],
        )

    def matches(self, query):
        terms = query.casefold().split()
        for k, n in self.nodes.items():
            if all(t in n.title.casefold() for t in terms):
                continue
            body = (n.title + "\n" + n.text + "\n" + n.reply).casefold()
            if all(t in body for t in terms):
                yield k


if __name__ == "__main__":
    snapshot()

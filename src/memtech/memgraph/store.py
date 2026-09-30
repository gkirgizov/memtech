"""Nodes, edges and payloads. Arrays come from an array namespace so the backend can change."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

KINDS = ("message", "block", "session", "thread")
EDGES = ("child", "provenance")  # session→block→message; thread→block


@dataclass
class Message:
    text: str
    reply: str
    date: str
    session: str
    position: int


@dataclass
class Thread:
    title: str
    facts: list[dict]  # {date, fact, block} in time order


class Adjacency:
    """Append-only edge list with a CSR view rebuilt lazily after appends."""

    def __init__(self, xp: Any):
        self.xp = xp
        self._src: list[int] = []
        self._dst: list[int] = []
        self._csr: tuple[Any, Any] | None = None

    def add(self, src: int, dst: int) -> None:
        self._src.append(src)
        self._dst.append(dst)
        self._csr = None

    def csr(self, n: int) -> tuple[Any, Any]:
        if self._csr is None:
            xp = self.xp
            src = xp.asarray(self._src, dtype=xp.int64)
            dst = xp.asarray(self._dst, dtype=xp.int64)
            order = xp.argsort(src, stable=True)
            counts = xp.zeros(n, dtype=xp.int64)
            if len(self._src):
                counts = xp.bincount(src, minlength=n)
            indptr = xp.concatenate([xp.zeros(1, dtype=xp.int64), xp.cumsum(counts)])
            self._csr = (indptr, dst[order])
        return self._csr

    def children(self, frontier: Iterable[int], n: int) -> list[int]:
        indptr, indices = self.csr(n)
        xp = self.xp
        f = xp.asarray(sorted(set(frontier)), dtype=xp.int64)
        if len(f) == 0:
            return []
        parts = [indices[int(indptr[i]) : int(indptr[i + 1])] for i in f.tolist()]
        return xp.unique(xp.concatenate(parts)).tolist() if parts else []


@dataclass
class Graph:
    xp: Any = np
    ids: list[str] = field(default_factory=list)
    index: dict[str, int] = field(default_factory=dict)
    kind: list[str] = field(default_factory=list)
    date: list[str] = field(default_factory=list)
    item: list[str] = field(default_factory=list)  # text the filter scores
    payload: dict[int, Message | Thread] = field(default_factory=dict)
    flags: dict[str, dict[int, float]] = field(default_factory=dict)  # e.g. rule P per message
    edges: dict[str, Adjacency] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for e in EDGES:
            self.edges.setdefault(e, Adjacency(self.xp))

    def __len__(self) -> int:
        return len(self.ids)

    def add(self, nid: str, kind: str, item: str, date: str = "", payload=None) -> int:
        if nid in self.index:
            return self.index[nid]
        i = len(self.ids)
        self.ids.append(nid)
        self.index[nid] = i
        self.kind.append(kind)
        self.date.append(date)
        self.item.append(item)
        if payload is not None:
            self.payload[i] = payload
        return i

    def link(self, edge: str, src: int, dst: int) -> None:
        self.edges[edge].add(src, dst)

    def children(self, edge: str, frontier: Iterable[int]) -> list[int]:
        return self.edges[edge].children(frontier, len(self))

    def descendants(self, frontier: Iterable[int], kind: str) -> list[int]:
        """Follow child edges from `frontier` until nodes of `kind` (a level below)."""
        cur = list(frontier)
        while cur and any(self.kind[i] != kind for i in cur):
            cur = self.children("child", [i for i in cur if self.kind[i] != kind]) + [
                i for i in cur if self.kind[i] == kind
            ]
        return sorted(set(cur))

    def of_kind(self, kind: str) -> list[int]:
        return [i for i, k in enumerate(self.kind) if k == kind]

    def parent_of(self) -> dict[int, int]:
        indptr, indices = self.edges["child"].csr(len(self))
        out = {}
        for s in range(len(self)):
            for c in indices[int(indptr[s]) : int(indptr[s + 1])].tolist():
                out[c] = s
        return out

    def messages(self, nodes: Sequence[int]) -> list[Message]:
        return [self.payload[i] for i in nodes if isinstance(self.payload.get(i), Message)]

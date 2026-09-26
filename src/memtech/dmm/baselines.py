"""Lexical baselines. `bm25_paper` is LongMemEval's exact BM25 (whitespace split, case kept)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from rank_bm25 import BM25Okapi

_WORD = re.compile(r"\w+")


def bm25_paper(query: str, docs: Sequence[str]) -> list[float]:
    return list(BM25Okapi([d.split(" ") for d in docs]).get_scores(query.split(" ")))


def bm25_norm(query: str, docs: Sequence[str]) -> list[float]:
    tok = [_WORD.findall(d.lower()) or [""] for d in docs]
    return list(BM25Okapi(tok).get_scores(_WORD.findall(query.lower())))

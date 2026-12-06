"""Local neural controls (Apple MPS or CUDA): a dense retriever and a cross-encoder reranker.

uv run --group dmm-local python -m memtech.dmm.neural dense --model Qwen/Qwen3-Embedding-0.6B
uv run --group dmm-local python -m memtech.dmm.neural ce --model BAAI/bge-reranker-v2-m3
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
from collections.abc import Sequence

import numpy as np

from memtech.dmm import data
from memtech.dmm.run import Scored, run, summarize

MAX_CHARS = 2000  # both models truncate near 512 tokens anyway


def _device() -> str:
    import torch

    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


def dense_scorer(model_name: str, batch: int = 64):
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name, device=_device())
    cache: dict[str, np.ndarray] = {}

    async def score(q: data.Question, items: Sequence[data.Item]) -> Scored:
        texts = [it.text[:MAX_CHARS] for it in items]
        keys = [hashlib.sha1(t.encode()).hexdigest() for t in texts]
        missing = [i for i, k in enumerate(keys) if k not in cache]
        if missing:
            vecs = model.encode(
                [texts[i] for i in missing], batch_size=batch, normalize_embeddings=True
            )
            for i, v in zip(missing, vecs, strict=True):
                cache[keys[i]] = v
        qv = model.encode([q.question], prompt_name="query", normalize_embeddings=True)[0]
        return Scored([float(cache[k] @ qv) for k in keys])

    return score


def ce_scorer(model_name: str, batch: int = 64):
    from sentence_transformers import CrossEncoder

    model = CrossEncoder(model_name, device=_device(), max_length=512)

    async def score(q: data.Question, items: Sequence[data.Item]) -> Scored:
        pairs = [(q.question, it.text[:MAX_CHARS]) for it in items]
        logits = model.predict(pairs, batch_size=batch, activation_fn=None, show_progress_bar=False)
        probs = 1 / (1 + np.exp(-np.asarray(logits, dtype=float)))
        return Scored([float(p) for p in probs], is_prob=True)

    return score


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["dense", "ce"])
    ap.add_argument("--model", required=True)
    ap.add_argument("--name", help="run name; defaults to the model's short name")
    ap.add_argument("--split", default="test")
    ap.add_argument("--gran", default="turn", choices=["turn", "session"])
    a = ap.parse_args(argv)
    qs = data.load("s")
    assign = data.split(qs)
    qids = {q.qid for q in qs if a.split == "all" or assign[q.qid] == a.split}
    scorer = dense_scorer(a.model) if a.kind == "dense" else ce_scorer(a.model)
    name = a.name or f"{a.kind}-{a.model.split('/')[-1].lower()}"
    out = asyncio.run(run(name, scorer, gran=a.gran, qids=qids, concurrency=1))
    print(summarize([out], split=None))


if __name__ == "__main__":
    main()

"""Structure search in batch: regroup a ledger's threads into K groups per conversation and write
the merged ledger, so retrieval can be scored at several granularities over the same facts.

    uv run --env-file .env python -m memtech.memgraph.regroup --ledger ledger-titles \
        --k 25 50 100 --only c1 c2 c3 c4 c5
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict
from collections.abc import Sequence

import httpx

from memtech.dmm.run import RESULTS, load_rows

PROMPT = (
    "Below are the titles of topic threads from one user's conversations with an AI assistant. "
    "Merge them into at most {k} threads: group titles that belong to the same topic, keep "
    "distinct topics apart, and give each group a short title. Every title goes in exactly one "
    "group. Output one line per group: `<group title> || <title>; <title>; ...` using the "
    "titles verbatim. Output only these lines.\n\n{titles}"
)


async def regroup(
    ledger_name: str, variant: str, ks: Sequence[int], only: Sequence[str], model: str, key_env: str
) -> str:
    rows = load_rows(RESULTS / f"{ledger_name}-{variant}.jsonl")
    by_conv: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_conv[r["conv"]].append(r)
    headers = {"Authorization": f"Bearer {os.environ[key_env]}"}
    written = []
    async with httpx.AsyncClient(
        base_url="https://openrouter.ai/api/v1", headers=headers, timeout=240
    ) as http:
        for k in ks:
            out = RESULTS / f"{ledger_name}-k{k}-{variant}.jsonl"
            if out.exists():
                out.unlink()
            for conv, rs in by_conv.items():
                if only and conv not in only:
                    continue
                titles = list(dict.fromkeys(r["thread"] for r in rs))
                body = {
                    "model": model,
                    "temperature": 0,
                    "max_tokens": 6000,
                    "messages": [
                        {"role": "user", "content": PROMPT.format(k=k, titles="\n".join(titles))}
                    ],
                }
                resp = await http.post("/chat/completions", json=body)
                resp.raise_for_status()
                group_of: dict[str, str] = {}
                for line in resp.json()["choices"][0]["message"]["content"].splitlines():
                    name, sep, rest = line.strip().strip("`").partition("||")
                    if not sep:
                        continue
                    for t in (x.strip() for x in rest.split(";")):
                        if t in titles and t not in group_of:
                            group_of[t] = name.strip(" -*")
                merged = [{**r, "thread": group_of.get(r["thread"], r["thread"])} for r in rs]
                with out.open("a") as fh:
                    fh.writelines(json.dumps(r) + "\n" for r in merged)
                n_groups = len({r["thread"] for r in merged})
                print(
                    f"[regroup k={k}] {conv}: {len(titles)} threads -> {n_groups}", file=sys.stderr
                )
            written.append(str(out))
    return "\n".join(written)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default="ledger-titles")
    ap.add_argument("--variant", default="beam-1m:15")
    ap.add_argument("--k", nargs="+", type=int, default=[25, 50, 100])
    ap.add_argument("--only", nargs="*", default=())
    ap.add_argument("--model", default="google/gemini-2.5-flash-lite")
    ap.add_argument("--key-env", default="OPENROUTER_API")
    a = ap.parse_args(argv)
    print(asyncio.run(regroup(a.ledger, a.variant, a.k, a.only, a.model, a.key_env)))


if __name__ == "__main__":
    main()

"""Judge floor: re-score answers with BEAM's rubric judge several times and take the majority, to
see how much of a measured arm difference survives judge noise.

    uv run --env-file .env python -m memtech.memgraph.rejudge cases.jsonl --samples 3
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import statistics
from collections.abc import Sequence
from pathlib import Path

import httpx

JUDGE = (
    Path(__file__).resolve().parents[3] / "environments" / "longmemeval_dmm" / "beam_judge.txt"
).read_text()
SCORE = re.compile(r'"score"\s*:\s*\[?\s*([01](?:\.\d+)?)')


async def judge_once(http: httpx.AsyncClient, model: str, rubric: str, response: str, temp: float):
    body = {
        "model": model,
        "temperature": temp,
        "max_tokens": 400,
        "messages": [
            {
                "role": "user",
                "content": JUDGE.replace("<rubric_item>", rubric).replace(
                    "<llm_response>", response
                ),
            }
        ],
    }
    for attempt in range(5):
        resp = await http.post("/chat/completions", json=body)
        if resp.status_code in (429, 500, 502, 503) and attempt < 4:
            await asyncio.sleep(2**attempt)
            continue
        resp.raise_for_status()
        break
    text = resp.json()["choices"][0]["message"]["content"]
    m = SCORE.search(text)
    return float(m.group(1)) if m else 0.0


async def rejudge(cases: Path, model: str, samples: int, temp: float, key_env: str) -> str:
    rows = [json.loads(line) for line in cases.read_text().splitlines() if line.strip()]
    headers = {"Authorization": f"Bearer {os.environ[key_env]}"}
    sem = asyncio.Semaphore(16)
    out = []
    async with httpx.AsyncClient(
        base_url="https://openrouter.ai/api/v1", headers=headers, timeout=120
    ) as http:

        async def score_arm(answer: str, rubric: list[str]) -> tuple[float, float]:
            """(majority score, single-sample score) over rubric items, like the harness: mean."""
            per_item_major, per_item_single = [], []
            for item in rubric:
                async with sem:
                    vals = await asyncio.gather(
                        *(judge_once(http, model, item, answer, temp) for _ in range(samples))
                    )
                per_item_major.append(statistics.median(vals))
                per_item_single.append(vals[0])
            return statistics.mean(per_item_major), statistics.mean(per_item_single)

        async def one(r: dict) -> None:
            if not r.get("rubric"):
                return
            (g_major, g_single), (f_major, f_single) = await asyncio.gather(
                score_arm(r["graph"]["answer"], r["rubric"]),
                score_arm(r["flat"]["answer"], r["rubric"]),
            )
            out.append(
                {
                    "qid": r["qid"],
                    "qtype": r["qtype"],
                    "orig": (r["graph"]["score"], r["flat"]["score"]),
                    "single": (g_single, f_single),
                    "majority": (g_major, f_major),
                }
            )

        await asyncio.gather(*(one(r) for r in rows))
    lines = [f"qtype | n | Δ graph−flat: original | one new sample | majority of {samples}"]
    lines.append(" | ".join("---" for _ in range(5)))
    by_type: dict[str, list[dict]] = {}
    for o in out:
        by_type.setdefault(o["qtype"], []).append(o)
    by_type["all"] = out
    for t, rs in by_type.items():

        def d(k: str, rs=rs) -> float:
            return sum(x[k][0] - x[k][1] for x in rs) / len(rs)

        lines.append(
            f"{t} | {len(rs)} | {d('orig'):+.3f} | {d('single'):+.3f} | {d('majority'):+.3f}"
        )
    flips = sum(
        1 for o in out if (o["orig"][0] < o["orig"][1]) != (o["majority"][0] < o["majority"][1])
    )
    lines.append(f"\ncases whose winner changes under the majority judge: {flips} of {len(out)}")
    (cases.with_name(cases.stem + "-rejudged.jsonl")).write_text(
        "".join(json.dumps(o) + "\n" for o in out)
    )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", type=Path)
    ap.add_argument("--model", default="openai/gpt-4.1-mini")
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--key-env", default="OPENROUTER_API")
    a = ap.parse_args(argv)
    print(asyncio.run(rejudge(a.cases, a.model, a.samples, a.temperature, a.key_env)))


if __name__ == "__main__":
    main()

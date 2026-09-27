"""B: per-message notes written at storage time, so a context budget holds more evidence.

Each unique user message is condensed once to the facts it states. Uses any OpenAI-compatible
chat endpoint (default: OpenRouter, key from OPENROUTER_API).

    uv run python -m memtech.dmm.notes beam-100k
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Sequence

import httpx

from memtech.dmm.need import unique_turns
from memtech.dmm.run import RESULTS

PROMPT = (
    "Rewrite the message below, which a user sent to their AI assistant, as the facts and requests "
    "it contains. Keep every name, number, date, decision, preference, instruction, and anything "
    "the user reports others said or did. Drop only pleasantries and filler. Use short standalone "
    "sentences starting with 'The user', at most 4. If nothing is stated, answer NONE.\n\n"
    'Message:\n"""{text}"""'
)
EXCHANGE = (
    "Rewrite the exchange below between a user and their AI assistant as the facts it contains. "
    "Keep every name, number, date, decision, preference and instruction from the user, anything "
    "the user reports others said or did, and the assistant's concrete recommendations, answers "
    "and plans. Drop pleasantries, filler and generic advice. Use short standalone sentences "
    "starting with 'The user' or 'The assistant', at most 6. If nothing is stated, answer NONE."
    '\n\nUser:\n"""{text}"""\n\nAssistant:\n"""{reply}"""'
)


async def build(
    variant: str, model: str, base_url: str, key_env: str, concurrency: int, exchange: bool
) -> str:
    items = unique_turns(variant)
    kind = "notes3" if exchange else "notes2"
    out = RESULTS / f"{kind}-{variant}-{model.split('/')[-1]}.jsonl"
    done = set()
    if out.exists():
        done = {json.loads(line)["id"] for line in out.read_text().splitlines() if line}
    todo = [(k, t) for k, t in items.items() if k not in done]
    headers = {"Authorization": f"Bearer {os.environ[key_env]}"}
    sem = asyncio.Semaphore(concurrency)
    usage = {"in": 0, "out": 0}
    n = 0

    async with httpx.AsyncClient(base_url=base_url, headers=headers, timeout=120) as http:

        async def one(key: str, item) -> None:
            nonlocal n
            prompt = (
                EXCHANGE.format(text=item.text[:6000], reply=item.reply[:6000])
                if exchange
                else PROMPT.format(text=item.text[:6000])
            )
            body = {
                "model": model,
                "temperature": 0,
                "max_tokens": 400 if exchange else 250,
                "messages": [{"role": "user", "content": prompt}],
            }
            async with sem:
                for attempt in range(6):
                    try:
                        resp = await http.post("/chat/completions", json=body)
                    except httpx.TransportError:
                        if attempt == 5:
                            raise
                        await asyncio.sleep(2**attempt)
                        continue
                    if resp.status_code in (429, 500, 502, 503, 520, 529) and attempt < 5:
                        await asyncio.sleep(2**attempt)
                        continue
                    resp.raise_for_status()
                    break
            data = resp.json()
            note = data["choices"][0]["message"]["content"].strip()
            usage["in"] += data["usage"]["prompt_tokens"]
            usage["out"] += data["usage"]["completion_tokens"]
            with out.open("a") as fh:
                fh.write(json.dumps({"id": key, "note": "" if note == "NONE" else note}) + "\n")
            n += 1
            if n % 500 == 0:
                print(f"[notes] {n}/{len(todo)}", file=sys.stderr, flush=True)

        await asyncio.gather(*(one(k, t) for k, t in todo))
    return f"{out} (+{len(todo)} notes, {usage['in']} in / {usage['out']} out tokens)"


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("variant")
    ap.add_argument("--model", default="google/gemini-2.5-flash-lite")
    ap.add_argument("--base-url", default="https://openrouter.ai/api/v1")
    ap.add_argument("--key-env", default="OPENROUTER_API")
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--exchange", action="store_true", help="note the assistant reply too")
    a = ap.parse_args(argv)
    print(asyncio.run(build(a.variant, a.model, a.base_url, a.key_env, a.concurrency, a.exchange)))


if __name__ == "__main__":
    main()

"""Recall arms on a Claude Code project's benchmark, judged by whether the context holds the answer.

A judge marks each rubric item the context supports and must quote the span that supports it, so a
fact counts wherever the history restates it, not only in the turn the question cites.

    uv run python -m memtech.dmm.claude_bench contexts claude:<slug>@v2 --arm exchange
    uv run python -m memtech.dmm.claude_bench judge claude:<slug>@v2 --arm exchange
    uv run python -m memtech.dmm.claude_bench report claude:<slug>@v2 --arms exchange segment
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
from collections import defaultdict
from pathlib import Path

import httpx

from memtech.dmm.claude_dataset import OUT as DATASETS
from memtech.dmm.claude_sessions import Turn
from memtech.dmm.qa import PROMPT
from memtech.memory import recall
from memtech.memory.pieces import Piece, _head, piece_item, segment

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "results" / "dmm" / "claude"
CACHE = ROOT / "data" / "dmm-cache.sqlite"
JUDGE_MODEL = "openai/gpt-4.1-mini"  # BEAM's judge
SUFFICIENCY = """You check whether a context holds the information needed to answer a question.

Question (asked {date}): {question}
Reference answer: {answer}

Statements a correct answer makes:
{items}

Context:
<<<
{context}
>>>

For each numbered statement, decide whether the context supports it: the context states it, or \
states facts it follows from directly. For a supported statement, copy a short verbatim span \
(under 200 characters) of the context that supports it. Reply with JSON only: \
{{"items": [{{"n": 1, "supported": true, "quote": "..."}}]}}"""


def short(variant: str) -> str:
    """claude:-Users-x-dev-proj@v2+segment -> proj@v2"""
    return variant.split(":", 1)[1].partition("+")[0].split("-dev-")[-1]


def dataset(variant: str) -> dict:
    name = variant.split(":", 1)[1].partition("+")[0]  # the items' suffix does not change the set
    return json.loads((DATASETS / f"{name}.json").read_text())


def turns_of(d: dict) -> tuple[list[Turn], dict[int, str]]:
    """The history as the plugin stores it, and each turn's dataset id."""
    turns, ids = [], {}
    for s in d["sessions"]:
        for i, t in enumerate(s["turns"]):
            ids[len(turns)] = t["id"]
            turns.append(Turn(s["id"], i, t["date"], t["text"], t["reply"]))
    return turns, ids


def render_pieces(hits: list[tuple[Piece, float]], budget: int = recall.BUDGET) -> tuple[str, list]:
    """Pieces above the floor, best first, until the budget; shown grouped by their turn."""
    chosen, used = [], len(recall.HEADER)
    for p, prob in hits:
        if prob < recall.FLOOR:
            break
        cost = len(p.text) + 8 + (len(_head(p.turn)) if p.role == "assistant" else 0)
        if used + cost > budget:
            continue
        chosen.append((p, prob))
        used += cost
    groups: dict[tuple, list] = defaultdict(list)
    for p, prob in chosen:
        groups[(p.turn.session, p.turn.index)].append((p, prob))
    entries = []
    for members in sorted(groups.values(), key=lambda g: -max(x[1] for x in g)):
        t, best = members[0][0].turn, max(x[1] for x in members)
        user = [p for p, _ in members if p.role == "user"]
        reply = [p for p, _ in members if p.role == "assistant"]
        e = f"[{t.timestamp[:16].replace('T', ' ')} · p {best:.2f}]\nUser: "
        e += " […] ".join(p.text for p in sorted(user, key=lambda p: p.k)) if user else _head(t)
        if reply:
            e += "\nAssistant: " + " […] ".join(p.text for p in sorted(reply, key=lambda p: p.k))
        entries.append(e)
    context = recall.HEADER + "\n\n".join(entries) if entries else ""
    return context, chosen


async def _contexts(variant: str, arm: str) -> Path:
    d = dataset(variant)
    turns, ids = turns_of(d)
    segs = segment(turns) if arm == "segment" else []
    items = [piece_item(p) for p in segs] if segs else [recall._exchange(t) for t in turns]
    out = RESULTS / f"{short(variant)}-{arm}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    gate = asyncio.Semaphore(4)

    async def one(q: dict) -> dict:
        if arm == "plugin-graph":  # the plugin's graph over its store under MEMTECH_HOME
            from memtech.memory import graph

            async with gate:
                context, _, res = await graph.walk_read(d["project"], q["question"], q["date"])
            return {
                **{k: q[k] for k in ("qid", "ability", "question", "answer", "date", "rubric")},
                "context": context,
                "context_chars": len(context),
                "filter_tokens": res.tokens,
                "evidence_in_context": None,
                "best_p": max(res.p_message.values(), default=0.0),
            }
        async with gate:
            probs = await recall.score(
                q["question"], turns, today=q["date"], cache_path=CACHE, items=items
            )
        if arm == "segment":
            hits = sorted(zip(segs, probs, strict=True), key=lambda h: -h[1])
            context, chosen = render_pieces(hits)
            shown = {ids[turns.index(p.turn)] for p, _ in chosen}
        else:
            ranked = recall.ranked(turns, probs)
            context, n = recall.render(ranked)
            shown = {ids[turns.index(h.turn)] for h in ranked[:n]}
        evidence = set(q["evidence"])
        return {
            "qid": q["qid"],
            "ability": q["ability"],
            "question": q["question"],
            "answer": q["answer"],
            "date": q["date"],
            "rubric": q["rubric"],
            "context": context,
            "context_chars": len(context),
            "filter_tokens": sum(len(x) // 4 + 8 for x in items),
            "evidence_in_context": len(evidence & shown) / len(evidence) if evidence else None,
            "best_p": max(probs, default=0.0),
        }

    qs = [q for q in d["questions"] if q.get("verified")]
    rows = await asyncio.gather(*(one(q) for q in qs))
    with out.open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)
    return out


def facts_needed(rubric: list[str]) -> list[str]:
    """What the context must hold for each rubric item. Items about the answer's conduct are
    restated as the fact they rest on, and "does not present the old value" is dropped: a context
    that holds the old value next to the new one serves the question."""
    out = []
    for item in rubric:
        if item.lower().startswith("does not present"):
            continue
        out.append(re.sub(r"^the reply applies:\s*", "the user's standing instruction: ", item))
    return out


def _norm(s: str) -> str:
    """Comparable text: JSON escapes decoded (the graph renders sessions as JSON), quotes, markup
    and control characters dropped, case and spacing folded."""
    s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
    s = s.replace("\\n", " ").replace("\\t", " ").replace('\\"', '"').replace("\\\\", "\\")
    s = re.sub(r"[\x00-\x1f]", " ", s)
    return " ".join(re.sub(r"[`*_\"'“”‘’]", "", s).lower().split())


def quoted(quote: str, context: str) -> bool:
    """The quote occurs in the context, or 70% of its 3-word runs do (judges trim and rejoin)."""
    q, c = _norm(quote), _norm(context)
    if not q:
        return False
    if q in c:
        return True
    w = q.split()
    runs = [" ".join(w[i : i + 3]) for i in range(max(len(w) - 2, 1))]
    return sum(r in c for r in runs) >= 0.7 * len(runs)


def _judge_client(via: str) -> httpx.AsyncClient:
    """Prime Inference through the `prime login` the QA harness uses, or OpenRouter."""
    if via == "openrouter":
        base, headers = "https://openrouter.ai/api/v1", {}
        key = os.environ["OPENROUTER_API"]
    else:
        from verifiers.v1.configs.client import EvalClientConfig, resolve_api_key

        cfg = EvalClientConfig()
        base, headers, key = cfg.base_url, dict(cfg.headers), resolve_api_key(cfg)
    headers["Authorization"] = f"Bearer {key}"
    return httpx.AsyncClient(base_url=base, headers=headers, timeout=120)


async def _judge(variant: str, arm: str, via: str = "prime") -> Path:
    path = RESULTS / f"{short(variant)}-{arm}.jsonl"
    rows = [json.loads(line) for line in path.open()]
    gate = asyncio.Semaphore(8)
    async with _judge_client(via) as http:

        async def one(r: dict) -> None:
            if r["ability"] == "abstention" or not r["context"]:
                r["sufficiency"] = None if r["ability"] == "abstention" else 0.0
                return
            needed = facts_needed(r["rubric"])
            items = "\n".join(f"{i + 1}. {x}" for i, x in enumerate(needed))
            prompt = SUFFICIENCY.format(
                date=r["date"],
                question=r["question"],
                answer=r["answer"],
                items=items,
                context=r["context"],
            )
            body = {
                "model": JUDGE_MODEL,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": prompt}],
            }
            for attempt in range(6):
                async with gate:
                    resp = await http.post("/chat/completions", json=body)
                if resp.status_code in (429, 500, 502, 503) and attempt < 5:
                    await asyncio.sleep(2**attempt)
                    continue
                resp.raise_for_status()
                try:
                    reply = json.loads(resp.json()["choices"][0]["message"]["content"])
                    verdict = [v for v in reply["items"] if str(v.get("n", "")).isdigit()]
                    break
                except (json.JSONDecodeError, KeyError, TypeError):
                    if attempt == 5:
                        raise
            ok = {
                int(v["n"])
                for v in verdict
                if v.get("supported") and quoted(str(v.get("quote", "")), r["context"])
            }
            r["judged"] = verdict
            r["sufficiency"] = len(ok & set(range(1, len(needed) + 1))) / len(needed)

        await asyncio.gather(*(one(r) for r in rows))
    with path.open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)
    return path


def adopt(variant: str, arm: str, rows_path: Path) -> Path:
    """QA rows another pipeline wrote (the memory graph's) as this harness's rows for `arm`."""
    qs = {q["qid"]: q for q in dataset(variant)["questions"]}
    out = RESULTS / f"{short(variant)}-{arm}.jsonl"
    with out.open("w") as fh:
        for line in rows_path.open():
            r = json.loads(line)
            q = qs[r["qid"]]
            context = r["prompt"].split("History Chats:\n\n", 1)[1].split("\n\nCurrent Date:")[0]
            row = {
                "qid": r["qid"],
                "ability": q["ability"],
                "question": q["question"],
                "answer": q["answer"],
                "date": q["date"],
                "rubric": q["rubric"],
                "context": "" if context == "(none)" else context,
                "context_chars": r["context_chars"],
                "filter_tokens": (r.get("walk") or {}).get("tokens"),
                "evidence_in_context": r.get("evidence_turns_in_context"),
            }
            fh.write(json.dumps(row) + "\n")
    return out


def qa_rows(variant: str, arm: str) -> Path:
    """The arm's contexts as rows for `uv run eval @ configs/dmm/qa.toml`."""
    rows = [json.loads(line) for line in (RESULTS / f"{short(variant)}-{arm}.jsonl").open()]
    out = ROOT / "results" / "dmm" / "qa" / f"claude-{short(variant)}-{arm}--b16000.jsonl"
    with out.open("w") as fh:
        for r in rows:
            row = {
                "qid": r["qid"],
                "qtype": r["ability"],
                "abstention": r["ability"] == "abstention",
                "split": "test",
                "question": r["question"],
                "answer": r["answer"],
                "prompt": PROMPT.format(r["context"] or "(none)", r["date"], r["question"]),
                "context_chars": r["context_chars"],
                "evidence_turns_in_context": r["evidence_in_context"],
                "n_evidence": 0,
                "rubric": r["rubric"],
            }
            fh.write(json.dumps(row) + "\n")
    return out


def rescore(variant: str, arm: str) -> Path:
    """Sufficiency again from the stored verdicts, for a change to the quote check alone."""
    path = RESULTS / f"{short(variant)}-{arm}.jsonl"
    rows = [json.loads(line) for line in path.open()]
    for r in rows:
        if "judged" in r:
            needed = facts_needed(r["rubric"])
            ok = {
                int(v["n"])
                for v in r["judged"]
                if v.get("supported") and quoted(str(v.get("quote", "")), r["context"])
            }
            r["sufficiency"] = len(ok & set(range(1, len(needed) + 1))) / len(needed)
    with path.open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)
    return path


def report(variants: list[str], arms: list[str]) -> str:
    lines = ["project | arm | n | sufficiency | evidence turn shown | filter tokens | context"]
    for v in variants:
        for arm in arms:
            path = RESULTS / f"{short(v)}-{arm}.jsonl"
            if not path.exists():
                continue
            rows = [json.loads(line) for line in path.open()]
            judged = [r["sufficiency"] for r in rows if r.get("sufficiency") is not None]
            shown = [r["evidence_in_context"] for r in rows if r["evidence_in_context"] is not None]
            mean = lambda xs: sum(xs) / len(xs) if xs else float("nan")  # noqa: E731
            tokens = mean([r["filter_tokens"] for r in rows if r.get("filter_tokens")])
            lines.append(
                f"{short(v)} | {arm} | {len(judged)} | {mean(judged):.3f} | {mean(shown):.3f} | "
                f"{tokens / 1e3:.0f}k | "
                f"{mean([r['context_chars'] for r in rows]) / 1e3:.1f}k chars"
            )
    return "\n".join(lines)


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    os.environ.setdefault("OPENROUTER_API_KEY", os.environ.get("OPENROUTER_API", ""))
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["contexts", "adopt", "judge", "rescore", "qa", "report"])
    ap.add_argument("variants", nargs="+")
    ap.add_argument(
        "--arm", default="exchange", help="exchange | segment | plugin-graph, or any adopted arm"
    )
    ap.add_argument("--rows", type=Path, help="adopt: the QA rows to take the contexts from")
    ap.add_argument("--judge-via", default="prime", choices=["prime", "openrouter"])
    ap.add_argument("--arms", nargs="+", default=["exchange", "segment"])
    a = ap.parse_args()
    for v in a.variants:
        if a.cmd == "contexts":
            print(asyncio.run(_contexts(v, a.arm)))
        elif a.cmd == "adopt":
            print(adopt(v, a.arm, a.rows))
        elif a.cmd == "judge":
            print(asyncio.run(_judge(v, a.arm, a.judge_via)))
        elif a.cmd == "rescore":
            print(rescore(v, a.arm))
        elif a.cmd == "qa":
            print(qa_rows(v, a.arm))
    if a.cmd == "report":
        print(report(a.variants, a.arms))


if __name__ == "__main__":
    main()

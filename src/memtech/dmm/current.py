"""Supersession at read time: among the relevant messages in context, shown in time order, a Jev
Choice picks the one that gives the up-to-date answer, so the context can mark it.

    uv run python -m memtech.dmm.current --base-url https://openrouter.ai/api \
        --model typesafe/jev-1.13 --key-env OPENROUTER_API
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Sequence

from memtech.dmm import offline, qa
from memtech.dmm.filter import SystemOne, _clip, query_block
from memtech.dmm.need import canon

PICK = (
    "Messages are numbered in the order the user sent them; a later message can update or "
    "correct an earlier one. Which message gives the up-to-date answer to the user's question?"
)


UPDATES = (
    "Does the LATER message update, correct or replace information from the EARLIER message that "
    "matters for the user's question?"
)


async def updates(client: SystemOne, q, earlier, later) -> float:
    state = (
        f"{query_block(q)}\n\nEARLIER message ({earlier.date}):\n{_clip(earlier.text, 1200)}"
        f"\n\nLATER message ({later.date}):\n{_clip(later.text, 1200)}"
    )
    answers, _, _ = await client.ask(state, {"u": {"type": "noul", "instructions": UPDATES}})
    return float(answers["u"]["noul"])


async def pairwise(client: SystemOne) -> None:
    """P(update) for (stale, current) pairs vs pairs of other relevant messages, time-ordered."""
    from memtech.dmm import metrics

    for name in offline.SETS:
        ys, ps = [], []
        for q, s in offline.questions(name):
            if q.qtype != "knowledge_update" or not q.stale_ids:
                continue
            by = {t.id: t for t in q.turns}
            stale = {i for i in by if int(canon(i).split("_")[1]) in set(q.stale_ids)}
            cur = {t.id for t in q.turns if t.gold} - stale
            pos = [(a, b) for a in stale for b in cur if time_key(a) < time_key(b)]
            others = [i for i in sorted(s, key=lambda i: -s[i]) if i not in stale | cur][:6]
            neg = [(a, b) for a in others for b in others if time_key(a) < time_key(b)][:6]
            for pairs, y in ((pos, 1), (neg, 0)):
                for a, b in pairs:
                    ps.append(await updates(client, q, by[a], by[b]))
                    ys.append(y)
        n1 = sum(ys)
        tp = sum(p >= 0.5 for p, y in zip(ps, ys, strict=True) if y) / max(1, n1)
        fp = sum(p >= 0.5 for p, y in zip(ps, ys, strict=True) if not y) / max(1, len(ys) - n1)
        print(f"{name}: AUROC {metrics.auroc(ps, ys):.3f}, detect {tp:.2f} ({n1}), false {fp:.2f}")


CONFLICT = (
    "Do these two messages make claims about the user that cannot both be true (for example, "
    "one says they did something and the other says they never did)?"
)


async def conflicts(client: SystemOne) -> None:
    """P(conflict) for the evidence pair of contradiction questions vs other relevant pairs."""
    from memtech.dmm import metrics

    for name in offline.SETS:
        ys, ps = [], []
        for q, s in offline.questions(name):
            if q.qtype != "contradiction_resolution":
                continue
            by = {t.id: t for t in q.turns}
            gold = sorted((t.id for t in q.turns if t.gold), key=time_key)
            pos = [(a, b) for n, a in enumerate(gold) for b in gold[n + 1 :]]
            others = [i for i in sorted(s, key=lambda i: -s[i]) if i not in gold][:5]
            neg = [(a, b) for n, a in enumerate(others) for b in others[n + 1 :]][:6]
            neg += [(g, o) for g in gold[:1] for o in others[:3]]
            for pairs, y in ((pos, 1), (neg, 0)):
                for a, b in pairs:
                    state = (
                        f"{query_block(q)}\n\nMessage A ({by[a].date}):\n{_clip(by[a].text, 1200)}"
                        f"\n\nMessage B ({by[b].date}):\n{_clip(by[b].text, 1200)}"
                    )
                    answers, _, _ = await client.ask(
                        state, {"c": {"type": "noul", "instructions": CONFLICT}}
                    )
                    ps.append(float(answers["c"]["noul"]))
                    ys.append(y)
        n1 = sum(ys)
        tp = sum(p >= 0.5 for p, y in zip(ps, ys, strict=True) if y) / max(1, n1)
        fp = sum(p >= 0.5 for p, y in zip(ps, ys, strict=True) if not y) / max(1, len(ys) - n1)
        print(f"{name}: AUROC {metrics.auroc(ps, ys):.3f}, detect {tp:.2f} ({n1}), false {fp:.2f}")


def time_key(turn_id: str) -> tuple[int, int]:
    sid, n = canon(turn_id).split("_")
    return int(sid.split("s")[1]), int(n)


def candidates(q, s: dict[str, float], k: int, tau: float) -> list[str]:
    used = qa.context(q, sorted(s, key=lambda i: -s[i]), 16000)[1]
    rel = [i for i in used if s[i] >= tau][:k] or used[:1]
    return sorted(rel, key=time_key)


async def pick(client: SystemOne, q, cands: Sequence[str]) -> str:
    by = {t.id: t for t in q.turns}
    lines = [f"[{n + 1}] ({by[i].date}) {_clip(by[i].text, 800)}" for n, i in enumerate(cands)]
    state = (
        query_block(q) + "\n\nEarlier messages from the user, oldest first:\n" + "\n".join(lines)
    )
    labels = [str(n + 1) for n in range(len(cands))]
    question = {"type": "choice", "instructions": PICK, "criteria": dict.fromkeys(labels)}
    answers, _, _ = await client.ask(state, {"pick": question})
    probs = answers["pick"]["probabilities"]
    return cands[labels.index(max(labels, key=lambda x: probs[x]))]


async def main_async(client: SystemOne, k: int, tau: float) -> None:
    for name in offline.SETS:
        pairs = [
            (q, s)
            for q, s in offline.questions(name)
            if q.qtype == "knowledge_update" and q.stale_ids
        ]
        hits = n = 0
        for q, s in pairs:
            stale = {t.id for t in q.turns if int(canon(t.id).split("_")[1]) in set(q.stale_ids)}
            cur = {t.id for t in q.turns if t.gold} - stale
            if not stale or not cur:
                continue
            cands = candidates(q, s, k, tau)
            if not cur & set(cands):
                continue  # current value not in context: a retrieval miss, not a supersession error
            n += 1
            hits += await pick(client, q, cands) in cur
        print(f"{name}: Jev picks the current message in {hits}/{n} (current in candidates)")


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="https://api.typesafe.ai")
    ap.add_argument("--model", default="jev-latest")
    ap.add_argument("--key-env", default="TYPESAFE_API_KEY")
    ap.add_argument("-k", type=int, default=10)
    ap.add_argument("--tau", type=float, default=0.3)
    ap.add_argument("--pairwise", action="store_true")
    ap.add_argument("--conflicts", action="store_true")
    a = ap.parse_args(argv)
    client = SystemOne(a.base_url, a.model, a.key_env, cache_salt="current")
    if a.conflicts:
        asyncio.run(conflicts(client))
    else:
        asyncio.run(pairwise(client) if a.pairwise else main_async(client, a.k, a.tau))


if __name__ == "__main__":
    main()

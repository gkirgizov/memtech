"""BEAM (ICLR 2026) in the LongMemEval shapes used by the rest of the pipeline.

Unit = a user message (its assistant reply rides along for QA). Evidence ids may point at either
side of an exchange; both map to the exchange's user message. Ids follow LongMemEval's convention
so `metrics` works unchanged: an evidence session is named `answer_…`, its evidence messages keep
`answer`, its other messages become `noans_…`.
"""

from __future__ import annotations

import ast
import re
from functools import cache
from pathlib import Path

from memtech.dmm.data import Item, Question

ROOT = Path(__file__).resolve().parents[3] / "data"
DATA = ROOT / "beam" / "data"
TIERS = {"100k": "100K", "500k": "500K", "1m": "1M", "10m": "10M"}
_MARK = re.compile(r"\s*->->\s*\d+,\d+\s*$")


def _flat(v) -> list[int]:
    if isinstance(v, dict):
        return [x for xs in v.values() for x in _flat(xs)]
    if isinstance(v, list | tuple):
        return [x for xs in v for x in _flat(xs)]
    return [int(v)]


def _ids(raw) -> tuple[list[int], list[int]]:
    """-> (all evidence ids, stale ids). Stale = superseded info in knowledge updates."""
    v = ast.literal_eval(raw) if isinstance(raw, str) else raw
    stale = _flat(v.get("original_info", [])) if isinstance(v, dict) else []
    return _flat(v), stale


def _sessions(chat: list) -> list[list[dict]]:
    """Sessions as message lists. A BEAM-10M session nests plan -> batches -> turns; each batch,
    about 90 user messages under one date like a BEAM-1M session, becomes a session of its own."""
    out = []
    for session in chat:
        if isinstance(session, list):
            out.append(session)
            continue
        for plan in sorted(session, key=lambda k: int(re.sub(r"\D", "", k) or 0)):
            for batch in session[plan] or []:
                turns = batch.get("turns") or []
                out.append([m for t in turns for m in (t if isinstance(t, list) else [t])])
    return out


def _rows(tier: str, conversations: int | None):
    import pyarrow.parquet as pq

    folder = ROOT / "beam10m" / "data" if tier == "10m" else DATA
    seen = 0
    for f in sorted(folder.glob(f"{TIERS[tier]}-*.parquet")):
        for batch in pq.ParquetFile(f).iter_batches(batch_size=1):
            for row in batch.to_pylist():
                if conversations is not None and seen >= conversations:
                    return
                seen += 1
                yield row


def _conversation(row: dict):
    """-> list of (session index, user msg, assistant reply or None, date) and id -> user id."""
    exchanges, owner = [], {}
    for s, session in enumerate(_sessions(row["chat"])):
        date = next((m.get("time_anchor") for m in session if m.get("time_anchor")), "")
        for i, m in enumerate(session):
            if m["role"] != "user":
                continue
            nxt = (
                session[i + 1]
                if i + 1 < len(session) and session[i + 1]["role"] == "assistant"
                else None
            )
            exchanges.append((s, m, nxt, date.replace("-", " ")))
            owner[m["id"]] = m["id"]
            if nxt is not None:
                owner[nxt["id"]] = m["id"]
    return exchanges, owner


@cache
def load(tier: str = "100k", conversations: int | None = None) -> tuple[Question, ...]:
    out = []
    for row in _rows(tier, conversations):
        conv = str(row["conversation_id"])
        exchanges, owner = _conversation(row)
        last_date = exchanges[-1][3] if exchanges else ""
        probes = ast.literal_eval(row["probing_questions"])
        for ability, qs in probes.items():
            for n, p in enumerate(qs):
                gold_ids, stale = _ids(p["source_chat_ids"]) if "source_chat_ids" in p else ([], [])
                gold_users = {owner[i] for i in gold_ids if i in owner}
                gold_sessions = {s for s, m, _, _ in exchanges if m["id"] in gold_users}
                turns, sessions = [], {}
                for s, m, reply, date in exchanges:
                    sname = f"answer_c{conv}s{s}" if s in gold_sessions else f"c{conv}s{s}"
                    tid = f"{sname}_{m['id']}"
                    if s in gold_sessions and m["id"] not in gold_users:
                        tid = tid.replace("answer", "noans")
                    text = _MARK.sub("", m["content"])
                    turns.append(Item(tid, sname, text, date, reply["content"] if reply else ""))
                    sessions.setdefault(sname, []).append((text, date))
                answer = (
                    p.get("answer")
                    or p.get("ideal_answer")
                    or p.get("ideal_response")
                    or p.get("ideal_summary")
                    or p.get("expected_compliance")
                    or ""
                )
                out.append(
                    Question(
                        qid=f"beam{tier}-{conv}-{ability}-{n}",
                        qtype=ability,
                        question=p["question"],
                        answer=str(answer),
                        date=last_date,
                        answer_session_ids=tuple(
                            sorted(f"answer_c{conv}s{s}" for s in gold_sessions)
                        ),
                        turns=tuple(turns),
                        sessions=tuple(
                            Item(sid, sid, " ".join(t for t, _ in v), v[0][1])
                            for sid, v in sessions.items()
                        ),
                        abstention_override=ability == "abstention",
                        stale_ids=tuple(owner[i] for i in stale if i in owner),
                        rubric=tuple(str(x) for x in p.get("rubric", [])),
                    )
                )
    return tuple(out)

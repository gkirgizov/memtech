"""Build QA task rows (answer prompt with retrieved context baked in) for longmemeval_dmm.

Context = top-ranked user turns with the assistant reply that followed each, grouped by session in
date order, in LongMemEval's JSON history format, cut at a fixed character budget so every arm
gives the answerer the same room.

    uv run python -m memtech.dmm.qa build results/dmm/s-turn-bm25-norm.jsonl --budget 16000
    uv run python -m memtech.dmm.qa build oracle
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from memtech.dmm import data
from memtech.dmm.need import canon
from memtech.dmm.run import RESULTS, load_rows

# LongMemEval run_generation.py, chain-of-note + JSON history (their best reading setting).
PROMPT = (
    "I will give you several history chats between you and a user. Please answer the question "
    "based on the relevant chat history. Answer the question step by step: first extract all the "
    "relevant information, and then reason over the information to get the answer.\n\n\n"
    "History Chats:\n\n{}\n\nCurrent Date: {}\nQuestion: {}\nAnswer (step by step):"
)
DATES_HINT = (
    " Write every date with the month spelled out (for example 'May 1, 2024'), never as "
    "ambiguous digits."
)
REPLY_CAP = 2000  # assistant replies average 1.7k chars and carry little of the user's facts


def _session_block(date: str, msgs: Sequence[tuple[str, str]]) -> str:
    out = []
    for text, reply in msgs:
        if text:
            out.append({"role": "user", "content": text})
        if reply:
            out.append({"role": "assistant", "content": reply})
    return f"\n### Session Date: {date}\nSession Content:\n{json.dumps(out)}\n"


def context(
    q: data.Question,
    ranked_ids: Sequence[str],
    budget: int,
    reply_cap: int = REPLY_CAP,
    notes: dict[str, str] | None = None,
    raw_top: int = 0,
) -> tuple[str, list[str]]:
    """Notes, when given, stand in for the user message (keyed by canonical message id), except
    for the `raw_top` best-ranked messages, which keep their raw text and reply."""
    by_id = {t.id: t for t in q.turns}
    shown = {}
    for t in q.turns:
        text = notes.get(canon(t.id), t.text) if notes is not None else t.text
        shown[t.id] = (text, t.reply[:reply_cap])
    for i in ranked_ids[:raw_top]:
        shown[i] = (by_id[i].text, by_id[i].reply[:REPLY_CAP])
    chosen, used = [], 0
    for i in ranked_ids:
        t = by_id[i]
        if not shown[i][0] and not shown[i][1]:
            continue
        cost = len(shown[i][0]) + len(shown[i][1]) + 40
        if used + cost > budget:
            if not chosen:
                continue
            break
        chosen.append(t)
        used += cost
    order = {sid: n for n, sid in enumerate(dict.fromkeys(t.session_id for t in q.turns))}
    groups: dict[tuple, list[data.Item]] = defaultdict(list)
    for t in sorted(chosen, key=lambda t: (order[t.session_id], int(t.id.rsplit("_", 1)[1]))):
        groups[(t.session_id, t.date)].append(t)  # a working session spans days; date each one
    blocks = [_session_block(ts[0].date, [shown[t.id] for t in ts]) for ts in groups.values()]
    return "".join(blocks), [t.id for t in chosen]


def build(
    source: str,
    budget: int,
    variant: str = "s",
    reply_cap: int = REPLY_CAP,
    notes_path: Path | None = None,
) -> Path:
    qs = data.load(variant)
    notes = None
    if notes_path:
        notes = {}
        for line in notes_path.read_text().splitlines():
            r = json.loads(line)
            notes[r["id"]] = r["note"]
    assign = data.split(qs)
    if source in ("oracle", "none"):
        ranked = {
            q.qid: [t.id for t in q.turns if t.gold]
            + [t.id for t in q.turns if t.session_id in q.answer_session_ids and not t.gold]
            if source == "oracle"
            else []
            for q in qs
        }
        name = f"{variant}-{source}" if variant != "s" else source
    else:
        rows = load_rows(Path(source))
        ranked = {r["qid"]: sorted(r["scores"], key=lambda i: -r["scores"][i]) for r in rows}
        name = Path(source).stem
    if reply_cap != REPLY_CAP:
        name += f"--r{reply_cap}"
    if notes_path:
        name += "--xnotes" if notes_path.name.startswith("notes3") else "--notes"
    out = RESULTS / "qa" / f"{name}--b{budget}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as fh:
        for q in qs:
            if q.qid not in ranked:
                continue
            ctx, used = (
                context(q, ranked[q.qid], budget, reply_cap, notes) if ranked[q.qid] else ("", [])
            )
            gold = {t.id for t in q.turns if t.gold}
            gold_sessions = {t.session_id for t in q.turns if t.gold}
            fh.write(
                json.dumps(
                    {
                        "qid": q.qid,
                        "qtype": q.qtype,
                        "abstention": q.abstention,
                        "split": assign[q.qid],
                        "question": q.question,
                        "answer": q.answer,
                        "prompt": PROMPT.format(ctx or "(none)", q.date, q.question),
                        "context_chars": len(ctx),
                        "evidence_turns_in_context": len(gold & set(used)) / len(gold)
                        if gold
                        else None,
                        "evidence_sessions_in_context": (
                            len(gold_sessions & {i.rsplit("_", 1)[0] for i in used})
                            / len(gold_sessions)
                            if gold_sessions
                            else None
                        ),
                        "n_evidence": len(gold),
                        "rubric": list(q.rubric),
                    }
                )
                + "\n"
            )
    return out


JEVMEM = Path(__file__).resolve().parents[3] / "data" / "vendor" / "jev-mem"


def locomo_context(
    q: data.Question, ranked_ids: Sequence[str], budget: int
) -> tuple[str, list[str]]:
    """Top turns within `budget` chars, shown per session in date order as `Speaker: text` lines."""
    by_id = {t.id: t for t in q.turns}
    chosen, used = [], 0
    for i in ranked_ids:
        cost = len(by_id[i].text) + 1
        if used + cost > budget:
            break
        chosen.append(by_id[i])
        used += cost
    order = {t.id: n for n, t in enumerate(q.turns)}
    groups: dict[str, list[data.Item]] = defaultdict(list)
    for t in sorted(chosen, key=lambda t: order[t.id]):
        groups[t.session_id].append(t)
    blocks = [
        f"### Conversation on {ts[0].date}\n" + "\n".join(t.text for t in ts)
        for ts in groups.values()
    ]
    return "\n\n".join(blocks), [t.id for t in chosen]


def build_locomo(source: str, budget: int, protocol: str) -> Path:
    """LoCoMo rows with Jev-Mem's own answer prompts. `jevmem` passes the gold category to the
    prompt builder as their paper does; `clean` passes none, so it routes on question text only."""
    import sys

    sys.path.insert(0, str(JEVMEM))
    from memory.answer_formatter import AnswerFormatter

    from memtech.dmm.locomo import CATEGORY

    fmt = AnswerFormatter()
    cat_id = {v: k for k, v in CATEGORY.items()}
    qs = data.load("locomo")
    rows = {r["qid"]: r for r in load_rows(Path(source))}
    out = RESULTS / "qa" / f"{Path(source).stem}--{protocol}--b{budget}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as fh:
        for q in qs:
            s = rows[q.qid]["scores"]
            ctx, used = locomo_context(q, sorted(s, key=lambda i: -s[i]), budget)
            category = cat_id[q.qtype]
            prompt = fmt.build_qa_prompt(
                ctx, q.question, category=category if protocol == "jevmem" else None
            )
            gold = {t.id for t in q.turns if t.gold}
            fh.write(
                json.dumps(
                    {
                        "qid": q.qid,
                        "qtype": q.qtype,
                        "abstention": q.abstention,
                        "split": "all",
                        "question": q.question,
                        "answer": q.answer,
                        "prompt": prompt,
                        "context_chars": len(ctx),
                        "evidence_turns_in_context": len(gold & set(used)) / len(gold)
                        if gold
                        else None,
                        "n_evidence": len(gold),
                        "category": category,
                        "protocol": protocol,
                    }
                )
                + "\n"
            )
    return out


SHORT = {
    "single-session-user": "ssu",
    "single-session-assistant": "ssa",
    "single-session-preference": "ssp",
    "multi-session": "ms",
    "temporal-reasoning": "tr",
    "knowledge-update": "ku",
}


def load_traces(run_dir: Path) -> list[dict]:
    out = []
    for line in (run_dir / "traces.jsonl").read_text().splitlines():
        r = json.loads(line)
        for t in r["traces"] if isinstance(r["traces"], list) else r["traces"].values():
            d = t["task"]["data"]
            usage = [c.get("usage") or {} for c in t.get("calls") or []]
            cost = sum(u.get("cost") or 0 for u in usage)
            cost += sum(u.get("cost") or 0 for u in t.get("extra_usage") or [])
            score = ((t.get("rewards") or {}).get("correct") or {}).get("score")
            out.append({**d, "correct": score, "ok": t.get("ok"), "cost": cost})
    return out


def summary(run_dirs: Sequence[Path], ref: Path | None = None) -> str:
    from memtech.dmm import metrics

    ref_rows = {r["qid"]: r for r in load_traces(ref)} if ref else {}
    head = "run | n | acc [95% CI] | Δ vs ref | acc given evidence | errors | $ | per type"
    lines = [head, " | ".join("---" for _ in head.split(" | "))]
    for d in run_dirs:
        rows = [r for r in load_traces(d)]
        good = [r for r in rows if r["correct"] is not None]
        acc = [r["correct"] for r in good]
        lo, hi = metrics.bootstrap_ci(acc) if acc else (0, 0)
        delta = ""
        shared = [
            r for r in good if r["qid"] in ref_rows and ref_rows[r["qid"]]["correct"] is not None
        ]
        if ref_rows and shared:
            m, dlo, dhi = metrics.paired_diff_ci(
                [r["correct"] for r in shared], [ref_rows[r["qid"]]["correct"] for r in shared]
            )
            delta = f"{m:+.3f} [{dlo:+.3f},{dhi:+.3f}]"
        ev = [r["correct"] for r in good if r.get("evidence_sessions_in_context") == 1.0]
        by_type: dict[str, list[float]] = defaultdict(list)
        for r in good:
            by_type["abs" if r["abstention"] else r["qtype"]].append(r["correct"])
        types = " ".join(
            f"{SHORT.get(k, k)}={sum(v) / len(v):.2f}({len(v)})" for k, v in sorted(by_type.items())
        )
        lines.append(
            " | ".join(
                [
                    d.parent.name.split("--", 1)[1] + "/" + _tasks_file(d),
                    str(len(good)),
                    f"{sum(acc) / max(1, len(acc)):.3f} [{lo:.3f},{hi:.3f}]",
                    delta,
                    f"{sum(ev) / len(ev):.3f} ({len(ev)})" if ev else "—",
                    str(len(rows) - len(good)),
                    f"{sum(r['cost'] for r in rows):.3f}",
                    types,
                ]
            )
        )
    return "\n".join(lines)


def bucket(n: int) -> str:
    return (
        "0"
        if n == 0
        else "1"
        if n == 1
        else "2"
        if n == 2
        else "3-4"
        if n <= 4
        else "5-9"
        if n <= 9
        else "10+"
    )


def by_evidence(run_dirs: Sequence[Path]) -> str:
    """Accuracy per number-of-evidence-messages bucket (0 = abstention)."""
    order = ["0", "1", "2", "3-4", "5-9", "10+"]
    lines = ["run | " + " | ".join(order), " | ".join("---" for _ in range(len(order) + 1))]
    for d in run_dirs:
        acc: dict[str, list[float]] = defaultdict(list)
        for r in load_traces(d):
            if r["correct"] is not None:
                acc[bucket(r.get("n_evidence", 0))].append(r["correct"])
        cells = [f"{sum(v) / len(v):.2f} ({len(v)})" if (v := acc.get(b)) else "—" for b in order]
        lines.append(_tasks_file(d) + " | " + " | ".join(cells))
    return "\n".join(lines)


def _tasks_file(run_dir: Path) -> str:
    for line in (run_dir / "config.toml").read_text().splitlines():
        if line.strip().startswith("tasks_file"):
            return Path(line.split("=", 1)[1].strip().strip('"')).stem
    return "?"


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("source", help="retrieval jsonl, or 'oracle' / 'none'")
    b.add_argument("--budget", type=int, default=16000, help="context chars")
    b.add_argument("--variant", default="s")
    b.add_argument("--reply-cap", type=int, default=REPLY_CAP, help="assistant reply chars")
    b.add_argument("--notes", type=Path, help="notes jsonl standing in for user messages")
    b.add_argument("--locomo", choices=["jevmem", "clean"], help="LoCoMo rows, Jev-Mem prompts")
    sm = sub.add_parser("summary", help="accuracy table over eval output dirs")
    sm.add_argument("run_dirs", nargs="+", type=Path)
    sm.add_argument("--ref", type=Path, help="run dir to pair against")
    sm.add_argument("--by-evidence", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        if a.locomo:
            print(build_locomo(a.source, a.budget, a.locomo))
        else:
            print(build(a.source, a.budget, a.variant, a.reply_cap, a.notes))
    else:
        print(by_evidence(a.run_dirs) if a.by_evidence else summary(a.run_dirs, a.ref))


if __name__ == "__main__":
    main()

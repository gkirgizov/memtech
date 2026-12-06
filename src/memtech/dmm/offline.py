"""Offline verdicts for read-path changes: what reaches the answerer's context, without running QA.

Dev = BEAM-100K and 1M conversations 1-5; held-out = 1M conversations 6-15.

    uv run python -m memtech.dmm.offline threshold
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from collections.abc import Callable, Sequence

from memtech.dmm import data, qa
from memtech.dmm.run import RESULTS, load_rows

SETS = {
    "dev-100k": ("beam-100k", lambda c: True),
    "dev-1m": ("beam-1m:15", lambda c: c <= 5),
    "test-1m": ("beam-1m:15", lambda c: c > 5),
    "locomo": ("locomo", lambda c: True),
}
AGGREGATION = ("event_ordering", "summarization")


def origins(variant: str) -> dict[str, dict[str, str]]:
    """qid -> evidence turn id -> which side of the exchange is cited: user, assistant or both."""
    import ast

    import pyarrow.parquet as pq

    from memtech.dmm import beam
    from memtech.dmm.need import canon

    tier, _, n = variant.removeprefix("beam-").partition(":")
    rows = pq.read_table(beam.DATA / f"{beam.TIERS[tier]}-00000-of-00001.parquet").to_pylist()
    cited: dict[tuple[str, int], set[int]] = {}
    for row in rows[: int(n) if n else None]:
        c = str(row["conversation_id"])
        role = {m["id"]: m["role"] for s in row["chat"] for m in s}
        _, owner = beam._conversation(row)
        for ability, qs in ast.literal_eval(row["probing_questions"]).items():
            for k, p in enumerate(qs):
                ids = beam._ids(p["source_chat_ids"])[0] if "source_chat_ids" in p else []
                for i in ids:
                    if i in owner:
                        key = (f"beam{tier}-{c}-{ability}-{k}", owner[i])
                        cited.setdefault(key, set()).add(role[i] == "user")
    out: dict[str, dict[str, str]] = {}
    for q in data.load(variant):
        for t in q.turns:
            sides = cited.get((q.qid, int(canon(t.id).rsplit("_", 1)[1])))
            if t.gold and sides:
                side = "both" if len(sides) == 2 else "user" if True in sides else "assistant"
                out.setdefault(q.qid, {})[t.id] = side
    return out


def compare_index(variant: str, runs: Sequence[str], k: int = 10) -> str:
    """Evidence recall@k by cited side, over the questions every run covers."""
    rows = {r: {x["qid"]: x["scores"] for x in load_rows(RESULTS / f"{r}.jsonl")} for r in runs}
    shared = set.intersection(*(set(v) for v in rows.values()))
    orig = origins(variant)
    lines = [
        "run | " + " | ".join(f"{side} R@{k}" for side in ("user", "assistant", "both", "all"))
    ]
    lines.append(" | ".join("---" for _ in range(5)))
    for r in runs:
        hit: dict[str, list[bool]] = defaultdict(list)
        for qid in shared:
            s = rows[r][qid]
            top = set(sorted(s, key=lambda i: -s[i])[:k])
            for tid, side in orig.get(qid, {}).items():
                hit[side].append(tid in top)
                hit["all"].append(tid in top)
        cells = [
            f"{sum(v) / len(v):.3f} ({len(v)})"
            for v in (hit[x] for x in ("user", "assistant", "both", "all"))
        ]
        lines.append(f"{r} | " + " | ".join(cells))
    return "\n".join(lines)


_NUM = re.compile(r"\d[\d.,:/%-]*\d")
_NAME = re.compile(r"(?<=[^.:;!?\n] )[A-Z][\w.+-]*[\w+]")  # capitalised, not sentence-initial
_STOP = {"LLM", "The", "You", "Your", "I", "It", "This", "They", "He", "She", "We"}


def answer_keys(q: data.Question) -> set[str]:
    """Numbers (2+ chars) and mid-sentence capitalised names in the gold answer and rubric."""
    keys = set()
    for part in [q.answer, *q.rubric]:
        part = re.sub(
            r"^\s*(LLM response should (?:contain|state|mention|include)|should \w+)\W*", "", part
        )
        keys |= {k.lower() for k in _NUM.findall(part)}
        keys |= {k.lower() for k in _NAME.findall(part) if k not in _STOP}
    return keys


def notes_file(kind: str, variant: str) -> dict[str, str]:
    return {
        r["id"]: r["note"]
        for r in load_rows(RESULTS / f"{kind}-{variant}-gemini-2.5-flash-lite.jsonl")
    }


def fidelity(name: str, budget: int = 16000) -> str:
    """Share of answer key facts present in the context text, per context format."""
    variant = "beam-1m:5" if name == "dev-1m" else SETS[name][0]  # notes exist per built variant
    arms: dict[str, Callable] = {
        "raw": lambda q, r: qa.context(q, r, budget)[0],
    }
    for kind, label in (("notes2", "message notes"), ("notes4", "notes v2")):
        if (RESULTS / f"{kind}-{variant}-gemini-2.5-flash-lite.jsonl").exists():
            nt = notes_file(kind, variant)
            arms[label] = lambda q, r, nt=nt: qa.context(q, r, budget, 0, nt)[0]
            arms[label + " + raw top3"] = lambda q, r, nt=nt: qa.context(q, r, budget, 0, nt, 3)[0]
    oracle = lambda q, r: qa.context(q, [t.id for t in q.turns if t.gold] + r, budget)[0]  # noqa: E731
    arms["oracle raw"] = oracle
    acc: dict[str, dict[str, list[float]]] = {a: defaultdict(list) for a in arms}
    for q, s in questions(name):
        keys = answer_keys(q)
        if not keys or q.qtype == "abstention":
            continue
        ranked = sorted(s, key=lambda i: -s[i])
        n = sum(t.gold for t in q.turns)
        for a, f in arms.items():
            ctx = f(q, ranked).lower()
            v = sum(k in ctx for k in keys) / len(keys)
            acc[a]["all"].append(v)
            acc[a]["3+" if n >= 3 else "1-2"].append(v)
    cols = ["all", "1-2", "3+"]
    lines = [f"{name} | " + " | ".join(cols), " | ".join("---" for _ in range(4))]
    for a, d in acc.items():
        lines.append(
            f"{a} | " + " | ".join(f"{sum(d[c]) / len(d[c]):.3f} ({len(d[c])})" for c in cols)
        )
    return "\n".join(lines)


def compare_runs(name: str, runs: Sequence[str], budgets=(16000, 32000)) -> str:
    """Evidence share in top-k and in the context, paired against the first run, per group."""
    from memtech.dmm import metrics

    per = {r: dict((q.qid, (q, s)) for q, s in questions(name, r)) for r in runs}
    shared = sorted(set.intersection(*(set(v) for v in per.values())))
    cols = ["top10", "top30", *(f"ctx{b // 1000}k" for b in budgets)]
    lines = [f"{name} | group | run | n | " + " | ".join(cols)]
    lines.append(" | ".join("---" for _ in range(len(cols) + 4)))
    for group in ("single-fact", "aggregation", "all"):
        vals: dict[str, dict[str, list[float]]] = {r: defaultdict(list) for r in runs}
        for qid in shared:
            q = per[runs[0]][qid][0]
            gold = {t.id for t in q.turns if t.gold}
            agg = q.qtype in AGGREGATION
            if not gold or (group == "single-fact" and agg) or (group == "aggregation" and not agg):
                continue
            for r in runs:
                s = per[r][qid][1]
                ranked = sorted(s, key=lambda i: -s[i])
                vals[r]["top10"].append(len(gold & set(ranked[:10])) / len(gold))
                vals[r]["top30"].append(len(gold & set(ranked[:30])) / len(gold))
                for b in budgets:
                    used = set(qa.context(q, ranked, b)[1])
                    vals[r][f"ctx{b // 1000}k"].append(len(gold & used) / len(gold))
        if not vals[runs[0]]["top10"]:
            continue
        for r in runs:
            cells = []
            for c in cols:
                v, ref = vals[r][c], vals[runs[0]][c]
                if r == runs[0]:
                    cells.append(f"{sum(v) / len(v):.3f}")
                else:
                    d, lo, hi = metrics.paired_diff_ci(v, ref)
                    cells.append(f"{sum(v) / len(v):.3f} ({d:+.3f} [{lo:+.3f},{hi:+.3f}])")
            lines.append(f"{name} | {group} | {r} | {len(vals[r]['top10'])} | " + " | ".join(cells))
    return "\n".join(lines)


def conv(qid: str) -> int:
    return int(qid.split("-")[1])


def questions(name: str, run: str = "jev") -> list[tuple[data.Question, dict[str, float]]]:
    variant, keep = SETS[name]
    scores = {r["qid"]: r["scores"] for r in load_rows(RESULTS / f"{variant}-turn-{run}.jsonl")}
    return [(q, scores[q.qid]) for q in data.load(variant) if keep(conv(q.qid)) and q.qid in scores]


Policy = Callable[[data.Question, dict[str, float]], list[str]]


def fill(budget: int) -> Policy:
    def pick(q, s):
        return qa.context(q, sorted(s, key=lambda i: -s[i]), budget)[1]

    return pick


def threshold(tau: float, budget: int) -> Policy:
    def pick(q, s):
        ranked = [i for i in sorted(s, key=lambda i: -s[i]) if s[i] >= tau]
        return qa.context(q, ranked, budget)[1] if ranked else []

    return pick


def gated(gate: float, tau: float, k_min: int, budget: int) -> Policy:
    """Empty context when nothing clears the gate; else everything above tau, at least k_min."""

    def pick(q, s):
        ranked = sorted(s, key=lambda i: -s[i])
        if s[ranked[0]] < gate:
            return []
        keep = [i for n, i in enumerate(ranked) if n < k_min or s[i] >= tau]
        return qa.context(q, keep, budget)[1]

    return pick


def evaluate(pairs, policy: Policy) -> dict[str, float]:
    """Coverage: share of evidence in context. Precision: share of context that is evidence."""
    cov, prec, chars, empty_abs, empty_ans = [], [], [], [], []
    by_bucket: dict[str, list[float]] = defaultdict(list)
    for q, s in pairs:
        used = policy(q, s)
        by_id = {t.id: t for t in q.turns}
        chars.append(sum(len(by_id[i].text) + min(len(by_id[i].reply), qa.REPLY_CAP) for i in used))
        gold = {t.id for t in q.turns if t.gold}
        if q.qtype == "abstention":
            empty_abs.append(not used)
            continue
        empty_ans.append(not used)
        if gold:
            c = len(gold & set(used)) / len(gold)
            cov.append(c)
            by_bucket[qa.bucket(len(gold))].append(c)
            if used:
                prec.append(len(gold & set(used)) / len(used))
    out = {
        "coverage": sum(cov) / len(cov),
        "precision": sum(prec) / max(1, len(prec)),
        "chars": sum(chars) / len(chars),
        "abstain_empty": sum(empty_abs) / max(1, len(empty_abs)),
        "answerable_empty": sum(empty_ans) / len(empty_ans),
    }
    out.update({f"cov_{b}": sum(v) / len(v) for b, v in sorted(by_bucket.items())})
    return out


def table(rows: Sequence[tuple[str, dict[str, float]]]) -> str:
    keys = list(rows[0][1])
    head = "policy | " + " | ".join(keys)
    lines = [head, " | ".join("---" for _ in range(len(keys) + 1))]
    for name, m in rows:
        cells = [f"{m[k]:.0f}" if k == "chars" else f"{m[k]:.3f}" for k in keys]
        lines.append(name + " | " + " | ".join(cells))
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["threshold", "index", "fidelity", "compare"])
    ap.add_argument("--variant", default="beam-100k")
    ap.add_argument("--runs", nargs="+")
    ap.add_argument("--sets", nargs="+", default=list(SETS))
    a = ap.parse_args(argv)
    if a.what == "index":
        print(compare_index(a.variant, a.runs))
        return
    if a.what == "compare":
        for name in a.sets:
            print(compare_runs(name, a.runs))
        return
    if a.what == "fidelity":
        for name in a.sets:
            print(fidelity(name))
        return
    for name in a.sets:
        pairs = questions(name)
        budgets = (16000, 20000, 24000, 32000)
        rows = [(f"fill {b // 1000}k", evaluate(pairs, fill(b))) for b in budgets]
        for tau in (0.3, 0.5):
            rows.append((f"P>={tau} ≤32k", evaluate(pairs, threshold(tau, 32000))))
        for gate in (0.3, 0.4):
            label = f"gate {gate} + fill 16k"
            rows.append((label, evaluate(pairs, gated(gate, 1.1, 10**6, 16000))))
            for tau, k in ((0.3, 3), (0.3, 5), (0.5, 5)):
                label = f"gate {gate}, P>={tau} or top{k}, ≤32k"
                rows.append((label, evaluate(pairs, gated(gate, tau, k, 32000))))
        print(f"\n## {name} ({len(pairs)} q)\n{table(rows)}")
        (RESULTS / f"offline-threshold-{name}.json").write_text(json.dumps(rows))


if __name__ == "__main__":
    main()

"""The routing objective for item designs judged on the same candidates: how often a question's
evidence ranks in the top k of its level, what the level costs, and agreement with a teacher.

argv: level, teacher design, jsonl files of ladder.py or items.py (merged by question)."""

import statistics as st
import sys

from lab import jsonl

# ranks come from sampled others: below about four sampled steps the estimate runs high
# (56% in the top 4 by sample was 39% exact), so only deeper cuts are reported
TOP = {"session": (16, 32), "block": (50, 100)}


def rho(a: list[float], b: list[float]) -> float:
    def order(x):
        idx = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        for pos, i in enumerate(idx):
            r[i] = pos
        return r

    return st.correlation(order(a), order(b))


def main() -> None:
    level, teacher = sys.argv[1:3]
    merged: dict[tuple, dict] = {}
    for path in sys.argv[3:]:
        for r in jsonl(path):
            row = merged.setdefault(
                (r["conv"], r["question_idx"]), {"_nodes": r["levels"][level]["_nodes"]}
            )
            row.update({d: v for d, v in r["levels"][level].items() if not d.startswith("_")})
    rows = list(merged.values())
    ks = TOP[level]
    n = st.median(r["_nodes"] for r in rows)
    groups = sum(len(r[teacher]["evidence"]) for r in rows)
    print(
        f"{level}s: {len(rows)} questions, {groups} evidence groups, "
        f"about {n:.0f} {level}s a conversation"
    )
    print(
        f"{'item':28s} {'tokens':>6s} {'level':>8s}  "
        + " ".join(f"top{k:<3d}" for k in ks)
        + f"  all<{ks[-1]}  agree  p ev/other"
    )
    for d in [k for k in rows[0] if not k.startswith("_")]:
        ranks, worst, ev_p, other_p, chars, agree = [], [], [], [], [], []
        for r in rows:
            v, t = r[d], r[teacher]
            est = {
                g: sum(o >= max(ps) for o in v["others"]) / len(v["others"]) * (r["_nodes"] - 1)
                for g, ps in v["evidence"].items()
            }
            ranks += est.values()
            worst.append(max(est.values()))
            ev_p += [max(ps) for ps in v["evidence"].values()]
            other_p += v["others"]
            chars.append(v["chars"])
            a = v["others"] + [max(ps) for ps in v["evidence"].values()]
            b = t["others"] + [max(ps) for ps in t["evidence"].values()]
            agree.append(rho(a, b))
        tok = st.mean(chars) / 4
        print(
            f"{d:28s} {tok:6,.0f} {tok * n:8,.0f}  "
            + " ".join(f"{sum(x < k for x in ranks) / len(ranks):5.0%} " for k in ks)
            + f" {sum(x < ks[-1] for x in worst) / len(worst):5.0%}  {st.mean(agree):5.2f}"
            + f"  {st.median(ev_p):.2f}/{st.median(other_p):.2f}"
        )


main()

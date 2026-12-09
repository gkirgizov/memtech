"""Append a BEAM run's failures to the dev set: every question below full credit, with the context
it got, the answer, the judge's reasons and which of the evidence BEAM names was quoted.

`lost_at` is a first pass from quoted evidence alone: none quoted -> retrieval, all -> answerer (or
the judge), some -> undetermined. Notes paraphrase, so evidence that arrived only as a note counts
as missing. With a trace from replay.py, each row also carries the first decision that dropped it.
argv: results folder, scale, run label, [trace jsonl]; --dry prints instead of appending."""

import json
import re
import sys
from collections import Counter

from lab import HARNESS, REPO, Lab, jsonl, split_of
from replay import STAGES

from memtech.dmm.omnimem import FORMATS

DEV = REPO / "data/dev/graph-failures.jsonl"


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def first_drops(path: str) -> dict[tuple[str, int], dict]:
    """(conversation, question) -> each evidence group's furthest stage, and the weakest of them."""
    rank = {s: i for i, s in enumerate(STAGES)}
    out = {}
    for r in jsonl(path):
        groups: dict[str, str] = {}
        for e in r["evidence"]:
            if rank[e["stage"]] > rank.get(groups.get(e["group"]), -1):
                groups[e["group"]] = e["stage"]
        weakest = min(groups.values(), key=rank.get) if groups else None
        out[(r["conv"], r["question_idx"])] = {"first_drop": weakest, "evidence_stages": groups}
    return out


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--dry"]
    name, scale, label = args[:3]
    drops = first_drops(args[3]) if len(args) > 3 else {}
    with open(HARNESS / "results/beam" / name / "memtech_beam_judged.json") as f:
        convs = sorted({str(e["conv_id"]) for es in json.load(f).values() for e in es}, key=int)
    rows = []
    for conv_id in convs:
        lb = Lab(name, scale, conv_id)
        for ask in lb.asks:
            e = lb.judged.get(ask.idx)
            if e is None or e["nugget_score"] >= 1:
                continue
            context = norm(lb.saved[ask.idx]["search_context"])
            quoted = {}
            for group, ids in ask.groups.items():
                found = [i for i in ids if i in lb.messages]
                hit = [
                    i
                    for i in found
                    if norm(FORMATS["beam"].clean(lb.messages[i]["content"]))[:80] in context
                ]
                quoted[group] = (len(hit), len(found))
            k, n = sum(h for h, _ in quoted.values()), sum(t for _, t in quoted.values())
            if ask.dimension == "abstention" or n == 0:
                lost_at = "undetermined"
            elif ask.dimension == "knowledge_update" and "updated_info" in quoted:
                lost_at = "retrieval" if quoted["updated_info"][0] == 0 else "answerer"
            elif len(quoted) > 1:
                lost_at = "retrieval" if any(h == 0 for h, _ in quoted.values()) else "answerer"
            else:
                lost_at = "retrieval" if k == 0 else "answerer" if k == n else "undetermined"
            rows.append(
                {
                    "id": f"beam-{scale}/c{conv_id}/q{ask.idx}/{label.split(',')[0]}",
                    "benchmark": f"BEAM-{scale.upper()}",
                    "split": split_of(conv_id) if scale == "10m" else "dev",
                    "harness": "OmniMemEval f231d8c",
                    "run": label,
                    "conv": conv_id,
                    "question_idx": ask.idx,
                    "dimension": ask.dimension,
                    "difficulty": e["difficulty"],
                    "question": e["question"],
                    "gold": e["golden_answer"],
                    "rubric": e["rubric"],
                    "system": "memtech graph (GraphMemory: the plugin's build and walk)",
                    "context": lb.saved[ask.idx]["search_context"],
                    "answer": e["answer"],
                    "score": e["nugget_score"],
                    "judge": e.get("rubric_item_scores")
                    or {"method": e.get("scoring_method"), "reasons": e.get("run_reasons")},
                    "flat_score": None,
                    "lost_at": lost_at,
                    "evidence_in_context": None if n == 0 else k > 0,
                    "evidence_quoted": {g: f"{h}/{t}" for g, (h, t) in quoted.items()},
                    "diagnosis": "auto",
                    "note": "",
                    **drops.get((conv_id, ask.idx), {}),
                }
            )
    print(f"{len(rows)} below full credit:", dict(Counter(r["lost_at"] for r in rows)))
    if "--dry" in sys.argv:
        for r in rows:
            print(
                f"   c{r['conv']} q{r['question_idx']:<3d} {r['dimension']:26s} {r['score']:.2f} "
                f"{r['lost_at']:12s} {r['evidence_quoted']}"
            )
        return
    with DEV.open("a") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    print(f"appended {len(rows)} rows to {DEV}")


if __name__ == "__main__":
    main()

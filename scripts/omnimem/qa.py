"""Put an offline read's contexts through the harness's own answerer and judge.

make: write a results folder the harness answers from, one entry per question of a contexts jsonl
(rows with conv, question_idx, context), copied from the base run's entries with the new context.
With `run` in place of a jsonl, the base run's own contexts for the given conversations.
show: per-arm scores on the questions all arms share, with paired differences against the first.

argv: make <base results folder> <new version> <contexts jsonl | run:1,2,4>
      show <results folder> <results folder> ..."""

import json
import statistics as st
import sys
from collections import defaultdict

from lab import HARNESS, jsonl

PREFIX = "Conversation memories:\n\n"  # what the harness puts before every backend's context


def entries(folder: str) -> dict[tuple[str, int], dict]:
    with open(HARNESS / "results/beam" / folder / "memtech_beam_search_results.json") as f:
        return {
            (str(e["conv_id"]), e["question_idx"]): e for es in json.load(f).values() for e in es
        }


def make(base: str, version: str, source: str) -> None:
    saved = entries(base)
    if source.startswith("run:"):
        convs = source[4:].split(",")
        contexts = {
            k: e["search_context"].removeprefix(PREFIX) for k, e in saved.items() if k[0] in convs
        }
    else:
        contexts = {(r["conv"], r["question_idx"]): r["context"] for r in jsonl(source)}
    out = defaultdict(list)
    for (conv, idx), context in sorted(contexts.items(), key=lambda kv: (int(kv[0][0]), kv[0][1])):
        user = f"beam_exp_user_{version}_{conv}"
        out[user].append(
            saved[(conv, idx)]
            | {
                "key": f"{user}__q{idx}",
                "search_context": PREFIX + context,
                "status": "success" if context else "success_empty",
            }
        )
    folder = HARNESS / "results/beam" / f"memtech-{version}"
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "memtech_beam_search_results.json", "w") as f:
        json.dump(out, f, indent=1)
    print(f"{folder.name}: {sum(map(len, out.values()))} questions")


def show(folders: list[str]) -> None:
    scores = {}
    for folder in folders:
        with open(HARNESS / "results/beam" / folder / "memtech_beam_judged.json") as f:
            scores[folder] = {
                (str(e["conv_id"]), e["question_idx"]): (e["nugget_score"], e["dimension"])
                for es in json.load(f).values()
                for e in es
            }
    shared = sorted(set.intersection(*(set(s) for s in scores.values())))
    first = folders[0]
    dims = sorted({scores[first][k][1] for k in shared})
    print(f"{len(shared)} questions shared")
    print(
        f"{'arm':34s}  score   vs first: mean [95% of the paired mean]  better/worse   "
        + " ".join(d[:6] for d in dims)
    )
    for folder in folders:
        s = [scores[folder][k][0] for k in shared]
        diff = [scores[folder][k][0] - scores[first][k][0] for k in shared]
        half = 1.96 * st.stdev(diff) / len(diff) ** 0.5 if folder != first else 0.0
        by = [
            st.mean(scores[folder][k][0] for k in shared if scores[folder][k][1] == d) for d in dims
        ]
        name, m = folder.removeprefix("memtech-"), st.mean(diff)
        print(
            f"{name:34s}  {st.mean(s):.3f}   {m:+.3f} [{m - half:+.3f}, {m + half:+.3f}]"
            f"           {sum(d > 0 for d in diff):2d}/{sum(d < 0 for d in diff):2d}        "
            + " ".join(f"{x:6.2f}" for x in by)
        )


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(*sys.argv[2:5])
    else:
        show(sys.argv[2:])

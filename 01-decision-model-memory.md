# 01 — Decision-model memory: a Jev-class filter as the retrieval primitive

*memtech research report 01. Started 2026-09-26. Plan and rationale: `docs/decisions.md` D14–D17.*

**Question.** System One decision models (TypeSafe's Jev, 2026-09-15, and open clones such as Kev) answer many isolated yes/no questions about a shared text in one call, cheaply, with probabilities. Can "is this memory needed for this query?" asked of every stored item replace embedding retrieval as the core of a memory, and do typed questions (need, supersession) buy storage policies that similarity search cannot?

**Testbed.** LongMemEval-S (500 questions, ~48 sessions per history). Retrieval is scored on LongMemEval's own unit and question filter: user turns, 419 questions with gold turns. Our corpus construction and metrics match its reference code on all 27,000 values we compared. A fixed dev split (98 questions) is used for every choice; tables report the test split. QA uses one answerer (gpt-6-luna) and LongMemEval's per-type judge prompts under a 16k-character context budget.

## Results so far

Filter so far: open Kev-0.8B, zero-shot, run locally on an M5 Pro (MLX). Jev is pending an API key. Test split: 337 questions for retrieval, 402 for QA. Δ is paired against tuned BM25 with a 95% bootstrap CI.

| Arm | What it reads | Turn R@5 | Δ R@5 | QA acc | Δ QA |
|---|---|---|---|---|---|
| BM25, paper tokenization | nothing | 0.501 | −0.113 [−0.154, −0.074] | — | — |
| BM25, tuned (control) | nothing | 0.614 | — | 0.734 | — |
| Filter over every turn | all user turns | 0.407 | −0.208 [−0.270, −0.148] | — | — |
| BM25 top-10, filter reranks | 5% of turn text | 0.671 | +0.056 [+0.021, +0.095] | 0.759 | +0.025 [−0.002, +0.052] |
| BM25 ⊕ filter, rank fusion | all user turns | 0.709 | +0.095 [+0.050, +0.139] | 0.796 | +0.062 [+0.030, +0.100] |
| Oracle evidence | — | — | — | 0.935 | — |
| No memory | — | — | — | 0.087 | — |

- **The small filter cannot be the index.** Alone it ranks far below BM25, and its probabilities are overconfident (AUROC 0.93 but ECE 0.21).
- **It is a strong second opinion.** Its errors are nearly disjoint from BM25's, so fusion lifts recall and QA together. The paper's best retriever reaches 0.644 turn R@5, measured on the harder M variant.
- **Retrieval is the whole gap.** Whenever every evidence session is in context, QA accuracy is 0.94 for every arm, equal to oracle.
- **Supersession fails at this size.** Shown the stale and the updated evidence for 70 knowledge-update questions, Kev-0.8B picks the current value 41% of the time with dates and 60% with explicit earlier/later labels, against 50% chance.

## What this means

A 0.8B decision model already makes memory retrieval better when paired with a lexical index, at no API cost. It does not yet justify the stronger claim, that typed questions replace similarity search or supply storage policy (supersession fails). The open questions are whether scale (Kev-4B, Jev) closes the flat-filter gap, and whether a cross-encoder reranker of similar size does the same job, which would make the decision model "just a reranker".

## Reproduce

```bash
uv sync --group dev --group dmm
hf download xiaowu0162/longmemeval-cleaned --repo-type dataset --local-dir data/longmemeval
uv run python -m memtech.dmm.run bm25 --gran turn --tok norm
# open filter on the Mac (Apple Silicon): Kev's MLX server, then the flat pass
(cd data/vendor/kev && uv run --extra serve python -m kev.serve --run jaredpalmer/kev-0.8b --port 8009)
uv run python -m memtech.dmm.run filter kev08b-branches --base-url http://127.0.0.1:8009 --model kev-latest --key-env '' --usd-per-mtok 0
# Jev (needs TYPESAFE_API_KEY)
uv run python -m memtech.dmm.run filter jev-branches
# arms composed from per-item scores (no new calls)
uv run python -m memtech.dmm.arms rerank results/dmm/s-turn-bm25-norm.jsonl results/dmm/s-turn-<filter>.jsonl --top 20
uv run python -m memtech.dmm.arms fuse results/dmm/s-turn-bm25-norm.jsonl results/dmm/s-turn-<filter>.jsonl
uv run python -m memtech.dmm.run summary results/dmm/s-turn-*.jsonl --ref results/dmm/s-turn-bm25-norm.jsonl
# QA
uv run python -m memtech.dmm.qa build results/dmm/<arm>.jsonl --budget 16000
uv run eval @ configs/dmm/qa.toml --env.taskset.tasks-file results/dmm/qa/<arm>--b16000.jsonl --env.taskset.split test
```

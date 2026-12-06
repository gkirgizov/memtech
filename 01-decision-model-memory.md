# 01 — Decision-model memory: a Jev-class filter as the retrieval primitive

*memtech research report 01. Started 2026-09-26. Plan and rationale: `docs/decisions.md` D14–D17.*

**Question.** System One decision models (TypeSafe's Jev, 2026-09-15, and open clones such as Kev) answer many isolated yes/no questions about a shared text in one call, cheaply, with probabilities. Can "is this memory needed for this query?" asked of every stored item replace embedding retrieval as the core of a memory, and do typed questions (need, supersession) buy storage policies that similarity search cannot?

**Testbed.** LongMemEval-S (500 questions, ~48 sessions per history). Retrieval is scored on LongMemEval's own unit and question filter: user turns, 419 questions with gold turns. Our corpus construction and metrics match its reference code on all 27,000 values we compared. A fixed dev split (98 questions) is used for every choice; tables report the test split. QA uses one answerer (gpt-6-luna) and LongMemEval's per-type judge prompts under a 16k-character context budget.

## Results so far

Filters: Jev 1.13 via OpenRouter, and open Kev-0.8B zero-shot on an M5 Pro (MLX). Kev-4B is running. Test split: 337 questions for retrieval, 402 for QA. Δ is paired against tuned BM25 with a 95% bootstrap CI.

| Arm | What it reads | Turn R@5 | Δ R@5 | QA acc | Δ QA |
|---|---|---|---|---|---|
| BM25, paper tokenization | nothing | 0.501 | −0.113 [−0.154, −0.074] | — | — |
| BM25, tuned (control) | nothing | 0.614 | — | 0.734 | — |
| Kev-0.8B over every turn | all user turns | 0.407 | −0.208 [−0.270, −0.148] | — | — |
| BM25 top-10, Kev-0.8B reranks | 5% of turn text | 0.671 | +0.056 [+0.021, +0.095] | 0.759 | +0.025 [−0.002, +0.052] |
| BM25 ⊕ Kev-0.8B, rank fusion | all user turns | 0.709 | +0.095 [+0.050, +0.139] | 0.796 | +0.062 [+0.030, +0.100] |
| Jev over every turn | all user turns, $0.0011/q | 0.875 | +0.261 [+0.214, +0.312] | 0.910 | +0.177 [+0.134, +0.221] |
| Jev session-head scan → top-10 sessions | 49% of turn text | 0.849 | +0.235 | — | — |
| Cross-encoder bge-reranker-v2-m3 over every turn | all user turns, local | 0.763 | +0.148 [+0.107, +0.193] | — | — |
| Dense Qwen3-Embedding-0.6B (205 of 337 q) | index | 0.693 | +0.112 [+0.054, +0.171] | — | — |
| Oracle evidence | — | — | — | 0.935 | — |
| No memory | — | — | — | 0.087 | — |

- **Jev is the index.** Alone it beats BM25 by +0.26 recall with calibrated probabilities (ECE 0.021), and QA lands 2.5 points under oracle. Supersession: 94% (Kev-0.8B: 41%).
- **Zero-shot need-scoring fails.** On LongMemEval a "personal fact?" detector retains more evidence (93% vs 77% at half the storage); on BEAM need is at chance (AUROC ≈ 0.5) and loses to simply keeping the shortest messages (0.72 vs 0.56).
- **The small filter cannot be the index.** Alone it ranks far below BM25, and its probabilities are overconfident (AUROC 0.93 but ECE 0.21).
- **It is a strong second opinion.** Its errors are nearly disjoint from BM25's, so fusion lifts recall and QA together. The paper's best retriever reaches 0.644 turn R@5, measured on the harder M variant.
- **Retrieval is the whole gap.** Whenever every evidence session is in context, QA accuracy is 0.94 for every arm, equal to oracle.
- **Supersession fails at this size.** Shown the stale and the updated evidence for 70 knowledge-update questions, Kev-0.8B picks the current value 41% of the time with dates and 60% with explicit earlier/later labels, against 50% chance.

### BEAM (histories of 100K and 1M tokens)

| Tier | Arm | Turn R@5 | Turn R@10 | Tokens read / q | $ / q |
|---|---|---|---|---|---|
| 100K (355 q) | BM25 | 0.346 | 0.417 | — | 0 |
| 100K | Jev over every message | 0.479 (+0.132 [+0.085, +0.177]) | 0.563 | ~20k | 0.0007 |
| 1M, 5 conversations (89 q) | BM25 | 0.202 | 0.247 | — | 0 |
| 1M | Jev over every message | 0.303 (+0.101 [+0.034, +0.169]) | 0.360 | 156k | 0.0066 |
| 1M | Jev block scan → top 8 blocks | — | 0.371 (vs flat +0.011 [−0.034, +0.067]) | 46k | 0.0019 |

Evidence averages 6.3 messages per question at 1M, so "all evidence in the top 5" is capped; recall@30 shows the same ordering (Jev 0.48 vs BM25 0.34). Aggregation questions (event ordering, summarization) stay near zero for every method.

### BEAM QA (rubric judge, per-item 0 / 0.5 / 1, BEAM's own prompt)

| Tier | Context | Accuracy | Δ vs BM25 |
|---|---|---|---|
| 100K (400 q) | oracle | 0.843 | +0.164 [+0.128, +0.201] |
| 100K | Jev | 0.755 | +0.079 [+0.044, +0.116] |
| 100K | BM25 | 0.676 | — |
| 1M, 5 conv (100 q) | oracle | 0.792 | +0.163 [+0.093, +0.235] |
| 1M | Jev | 0.674 | +0.045 [−0.016, +0.106] |
| 1M | Jev block walk (3.4× fewer tokens) | 0.652 | +0.023 [−0.045, +0.097] |
| 1M | BM25 | 0.629 | — |

Accuracy by number of evidence messages (100K): oracle 0.88 / 0.78 / 0.84 / 0.86 for 1 / 2 / 3–4 / 5–9; Jev 0.83 / 0.72 / 0.77 / 0.62; BM25 0.74 / 0.69 / 0.66 / 0.49. At 1M with 10+ evidence messages even oracle context scores 0.42: the evidence exceeds the context budget.

### Multi-fact questions: budget, condensation, second pass, timeline (BEAM QA)

| Tier | Context | Accuracy | 3+ evidence Δ vs raw 16k | 10+ evidence |
|---|---|---|---|---|
| 100K | raw 8k / 16k / 32k / 64k | 0.680 / 0.755 / 0.779 / 0.776 | 32k: +0.075 [+0.030, +0.120] (3–9) | — |
| 100K | message notes, 16k | 0.762 | +0.027 [−0.024, +0.077] (3–9) | — |
| 100K | exchange notes, 16k | 0.757 | +0.055 [+0.009, +0.106] (3–9) | — |
| 100K | oracle without replies, 16k | 0.824 (vs 0.843 with) | — | — |
| 1M, 5 conv | raw 16k / 32k | 0.674 / 0.722 | — | 0.23 / 0.29 |
| 1M | message notes, 16k | 0.739 | +0.168 [+0.069, +0.269] | 0.51 |
| 1M | session timeline + raw, 32k | 0.726 | — | 0.47 |
| 1M | oracle, 16k / 64k | 0.792 / 0.829 | — | 0.42 / 0.66 |

Evidence-conditioned second pass (top-5 found messages in the state, ranks 6–100 rescored, 100K): AUROC among the rescored 0.69 vs 0.70 flat; killed.

## What this means

At Jev's scale a decision model replaces the retrieval index outright and resolves superseded facts without a graph, for about a tenth of a cent per query. The small open model only helps as a fusion partner. On multi-fact questions the lever is storage-time condensation: a Jev index over short notes lifts the 1M 10+ band from 0.23 to 0.51 at the same budget, while a smarter read (second pass) adds nothing; the query-free timeline test is inconclusive (truncated digests). Failure analysis and plan v2: `02-dmm-failure-analysis.md`. The remaining gap to oracle is ranking among same-topic items, the target for a trained, query-conditioned need signal.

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

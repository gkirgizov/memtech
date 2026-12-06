# 07 — Decision-model memory: summary

A long-term memory for LLM agents whose retrieval step is a decision model: one call asks whether each of many stored items holds what a question needs, and gets calibrated probabilities back. This report sums up eight days of experiments (2026-09-26 to 10-03, $45 of API spend) on three public benchmarks and one real Claude Code project, negative results included. The details are in reports 01–06, the reasoning in `JOURNAL.md`, and every number with its conditions in `docs/leaderboard.md`.

## The idea

Similarity search ranks stored items by how much they resemble the question. A decision model judges each item against the question instead. TypeSafe's Jev does this for hundreds of items per request, with calibrated probabilities, at $0.042 per million tokens. If that judgement is cheap enough to apply to every item, the model can be the index: a flat filter. Where it is not, a structure above the items can choose which ones to ask about, so that a read touches a fraction of the history. Both were tested.

## Setup

- Benchmarks: LongMemEval-S (500 questions, about 50 sessions per history), BEAM at 100K and 1M tokens of history, and LoCoMo (1,986 questions).
- One answerer for every arm, gpt-6-luna with a 16k-character context, judged by each benchmark's own prompt (gpt-5-mini on LongMemEval, gpt-4.1-mini on BEAM). LoCoMo uses gpt-4o-mini for both, with Jev-Mem's prompts minus the gold question category they pass to the answerer.
- Every knob is chosen on dev data and confirmed once on held-out data (BEAM-1M conversations 6–15). Arms are compared on the same questions, with bootstrap 95% intervals.

## What worked

| finding | evidence |
|---|---|
| The decision model is a better index than similarity search | LongMemEval-S QA 0.910 against BM25's 0.734 (oracle context 0.935). Recall@5 0.875 against 0.61–0.76 for BM25, a dense retriever and a cross-encoder. Calibrated (ECE 0.02), $0.001 per query |
| A memory graph matches the flat filter at a third of the tokens | BEAM-1M held-out 0.693 against 0.684 (+0.008 [−0.039, +0.055], 200 questions). LoCoMo 0.684 against 0.668 (+0.016 [0.000, +0.031], 1,986 questions). 38k filter tokens per question against 105k |
| Standing instructions need an always-on slot | +0.15 on instruction following and on preference following (20 questions each, intervals starting at zero). A rule shares no words with the questions it governs, so retrieval never finds it |
| Questions that aggregate many facts need condensation at write time, not a better read | Notes written at storage time lift BEAM-1M questions with 10+ evidence messages from 0.23 to 0.51 (dev, 5 conversations). A per-topic thread ledger adds +0.08 on 60 aggregation questions (held-out alone +0.04, not significant) |
| A session screen trained on one benchmark transfers to another | AUROC 0.90 on BEAM held-out and 0.91 on LoCoMo. Opening a quarter of the sessions keeps the flat filter's top-10 recall at 0.43× its tokens |
| Abstaining after an empty read pays on unanswerable questions | +0.10 on LoCoMo's unanswerable questions |

The graph has two layers. The index holds what the filter scores: the openings of messages grouped into blocks and sessions, topic threads of dated facts written at storage time, and flagged standing rules. The store holds the full messages. A read proposes blocks from a session screen, BM25 and the threads, has the filter score block openings and then messages, and fills one context by probability under a token budget. Every cap is a confidence-weighted share rather than a top-k, so the whole read is one function of probabilities and a budget, which keeps it trainable end to end.

## What did not

- A small open clone as the index. Kev-0.8B alone ranks below BM25 (recall@5 0.41 against 0.61) and is overconfident. It helps only fused with BM25 (+0.06 QA).
- Predicting at write time what will be needed. Zero-shot need scores keep 93% of the evidence at half the storage on LongMemEval and are at chance on BEAM, where keeping the shortest messages does better.
- A second read conditioned on the first read's evidence. It ranks no better (AUROC 0.69 against 0.70).
- Typed supersession ("which value is current?"). It works on LongMemEval (94%) and is unreliable on BEAM (AUROC 0.61–0.78).
- A trained reranker and a "how many facts" regressor. Both learned BEAM's recency and question templates, not need.
- LLM-written summaries as index items. Raw message openings rank better and cost nothing to build.
- Topic themes and facets as routers. None beats scanning the threads by score at equal budget.
- Adaptive stopping per level. It does no better than a fixed budget at matched tokens.
- Most targeted repairs of the graph's losses. They fall inside the judge's noise, which accounts for a quarter of the measured gap on the decisive cases.

The abstention gate is a dial, not a fix. It costs temporal questions 0.175 on BEAM, because it empties 15% of their contexts. A fallback that fills them instead recovers most of it (+0.125) and loses about as much on abstention (−0.10).

## Where it breaks

On a real Claude Code project (14 sessions, 956 turns of code and pasted output, 35 questions) the graph scores 0.548 against the flat filter's 0.688 (−0.14, interval −0.29 to +0.01). The losses trace to constants that encode BEAM's geometry. A BEAM message is about 250 characters, its sessions are of similar size, and its facts sit in user messages. A real turn is ten times longer with a tenfold spread, one session held 38% of the history, and facts often live in the assistant's replies, which the filter never reads. So 150-character openings stop representing their turns, a large session costs more to open than its share of the budget, and long threads are judged through a window of 9% of their text.

The direction this points to is units that do not depend on the corpus: segments of bounded size instead of turns, budgets in probability mass instead of bytes, and the learned parts refit on each corpus's own labels. None of it is confirmed. Judge errors, facts restated across many turns, and questions the verifier could not check were as large as the effects, so that dataset has been deleted.

## Cost

A read at 1M tokens of history takes 38k filter tokens ($0.0016) in 4 requests, 1.7 s median. The answer costs more than the memory. Writes cost about $0.001 per ten messages, independent of the store's size. The saving is tokens and how they grow with history, not latency: a flat scan runs its requests in parallel and finishes in similar time. Below a few hundred thousand characters of history, the flat filter already finds nearly all the evidence and the graph does not pay.

## Against published systems

There is no head-to-head result. Published numbers come with their own answerer, judge and context budget, which move LongMemEval by 10–40 points. The one shared harness, OmniMemEval, re-ran 14 systems under one answerer and one judge, and vendor claims fell by 10–38 points. `docs/leaderboard.md` lists the published rows with their conditions, unranked against ours. The cheapest fair comparison is to add this memory as an OmniMemEval backend: the harness runs locally and calls model APIs, about $5 without BEAM-10M.

## Open

- Corpus-independent units, confirmed on several real projects: the plan in `06-real-transcript-gap.md`.
- A real-data benchmark clean enough to confirm a repair: a judge that must quote its support, evidence that counts every restatement of a fact, and facts marked when they live in replies.
- A utility model for the context. Calibrated probabilities alone let short messages crowd it.
- Scale: BEAM-10M, projected at 65k filter tokens per question (0.04× a flat scan).
- A self-hosted filter, so the memory does not depend on one API.
- The write path: extraction separate from attachment, hub splitting, structure learned end to end.

## Reproduce

The code is in `src/memtech/dmm` (filter clients, benchmark loaders, QA rows) and `src/memtech/memgraph` (store, writer, walk, read path, evaluation). `docs/components.md` maps every component to the run and commit that measured it, and `results/runs.jsonl` records each run's command and commit. The filter and the writers run through OpenRouter; answering and judging run through Prime Inference.

# Leaderboard

Our arms against published systems, per benchmark. Kept current with each result; the narrative is in `JOURNAL.md`. Sources and conditions for every rival row: `docs/rival-systems.md`. Numbers are comparable only within one harness: the answerer, judge and context budget move LongMemEval by 10–40 points (see `docs/rival-systems.md`). Our rows use one harness per benchmark, stated once at the top of each table. Rival rows carry their own conditions; **same harness** marks rows measured under one protocol by a neutral party.

## OmniMemEval: every system under one harness

MemTensor's [OmniMemEval](https://github.com/MemTensor/OmniMemEval) runs each memory through the same data, prompts, answerer (gpt-4.1-mini-2025-04-14) and judge (gpt-4o-mini-2024-07-18). Our flat filter entered as one more backend: `src/memtech/dmm/omnimem.py`, plus `scripts/omnimemeval-memtech.patch` on OmniMemEval `f231d8c`. Context tokens are the answer prompt per question. Rival rows are the harness's reproduced results as of 2026-12-04; several are contributor-run.

| system | LongMemEval-S | context tokens | BEAM-100K | context tokens | LoCoMo | context tokens |
|---|---|---|---|---|---|---|
| Maasv | 91.2 | 3,999 | 76.4 | 8,526 | 87.7 | 1,551 |
| **ours: Jev flat filter, 16k characters** | **90.4** | **3,890** | **71.2** | **3,806** | **91.8** | **4,562** |
| cachly | 89.6 | 4,564 | 73.0 | 5,189 | 90.7 | 6,673 |
| CPersona | 89.6 | 4,262 | - | - | 84.0 | 4,441 |
| MemOS | 89.2 | 4,151 | 66.9 | 1,636 | 88.8 | 5,400 |
| ThreadAtlas | 87.0 | 4,351 | 73.1 | 5,664 | 88.9 | 6,213 |
| LCM-X | 87.0 | 5,164 | 71.8 | 11,926 | 78.8 | 1,659 |
| EverOS | 80.4 | 12,379 | 58.6 | 7,393 | 82.8 | 8,559 |
| Zep / Graphiti | 79.8 | 117,106 | 68.7 | 8,667 | 63.8 | 1,862 |
| mem9 | 78.0 | 3,805 | 65.8 | 5,372 | 73.6 | 1,597 |
| Letta | 77.7 | 49,431 | 69.2 | 82,013 | 77.1 | 14,188 |
| Hindsight | 72.2 | 29,755 | 70.2 | 24,085 | 82.0 | 24,683 |
| Supermemory | 66.1 | 6,635 | 66.0 | 6,294 | 73.5 | 15,238 |
| MemMachine | 63.6 | 2,803 | 64.8 | 5,413 | 73.9 | 2,577 |
| Viking | 61.1 | 2,291 | 70.8 | 2,023 | 69.3 | 5,964 |
| Mem0 | 56.0 | 856 | 70.4 | 1,055 | 77.7 | 17,395 |
| Cognee | 51.8 | 10,305 | 59.3 | 33,065 | 83.5 | 32,532 |
| Memori | 20.8 | 2,779 | - | - | 41.3 | 8,139 |
| MemoryLake | - | - | - | - | 72.5 | 5,202 |
| Backboard.io | - | - | - | - | 22.4 | 1,198 |

- Ours, LongMemEval-S by type: single-session user 100.0, assistant 92.9, preference 93.3; knowledge update 89.7; multi-session 87.2; temporal 87.2. All 500 questions answered and judged. At n = 500 the 95% interval is ±2.6 points, so the top five are not separable.
- Ours, BEAM-100K by ability: preference following 90.6, instruction following 83.1, information extraction 82.0, abstention 81.3, contradiction 77.2, summarization 69.0, multi-session 67.5, knowledge update 66.9, temporal 60.0, event ordering 34.0. All 400 questions; the 95% interval is ±3.5 points, so second to fifth place are not separable, while Maasv's 76.4 is ahead.
- Context tokens count only the answer prompt. Our memory also reads 27k (LongMemEval), 17k (BEAM) and 53k (LoCoMo) filter tokens per question, at $0.042 per million; the other systems' write-time extraction and embedding are not counted either.
- Our filter reads only the user's side of each exchange. That shows in the assistant-fact questions (92.9 against 98–100 for the leaders).
- The memory returns up to 16,000 characters; the harness's top_k is not used.
- Filter answers came from the cache of identical requests made in September with the same model (`typesafe/jev-1.13`); 9 of LongMemEval's 854 requests were made live. The search latency in the harness report (37 ms) therefore reflects the cache: live, one search takes about 0.7 s.
- Run by us on 2026-12-06 through OpenRouter (`openai/gpt-4.1-mini`, which OpenRouter maps to the 2025-04-14 snapshot, and `openai/gpt-4o-mini-2024-07-18`). Not reviewed by MemTensor. Answering and judging cost $0.86 for LongMemEval, $1.00 for BEAM-100K and $3.00 for LoCoMo.
- Ours, LoCoMo by category: single-hop 95.8, temporal 88.8, multi-hop 87.2, open-domain 79.2. All 1,540 non-adversarial questions; the 95% interval is ±1.4 points, so first place over cachly (90.7) is not separable, while the lead over ThreadAtlas and MemOS (88.9, 88.8) is. The harness de-duplicates a shared store's memories before answering, so the context holds them once.

## LongMemEval-S (500 questions; ours: 400-question test split, answerer gpt-6-luna, judge gpt-5-mini with the official per-type prompts, 16k-character context)

| system | QA accuracy | turn R@5 | conditions | date |
|---|---|---|---|---|
| **ours: Jev flat filter** | **0.910** | **0.875** | one Noul per stored message | 2026-09-26 |
| ours: Kev-0.8B + BM25 fusion | 0.796 | 0.709 | open 0.8B model, RRF with BM25 | 2026-09-26 |
| ours: Kev-0.8B rerank of BM25 top 10 | 0.759 | 0.670 | reads 5% of the text | 2026-09-26 |
| ours: BM25 (tuned) | 0.734 | 0.614 | control | 2026-09-26 |
| ours: Kev-4B flat | — | 0.753 | 93 questions | 2026-09-26 |
| ours: cross-encoder bge-reranker-v2-m3 | — | 0.763 | control, 337 questions | 2026-09-27 |
| ours: dense Qwen3-Embedding-0.6B | — | 0.693 | control, 205 questions | 2026-09-27 |
| ours: oracle context | 0.935 | 1.0 | gold sessions in context | 2026-09-26 |
| ours: no memory | 0.066 | — | | 2026-09-26 |
| Mastra Observational Memory | 0.949 | — | vendor; gpt-5-mini answerer, gpt-4o judge; ~30k-token log in prompt, no retrieval | 2026-02 |
| Hindsight | 0.946 / 0.914 | — | vendor page (answerer and judge undisclosed) / paper (Gemini-3 Pro, judge gpt-oss-120b) | 2025-12 |
| Mem0 (cloud) | 0.944 | — | vendor; gpt-4o answerer and judge; contested judge prompt | 2026-09 |
| Honcho | 0.904 / 0.926 | — | vendor; Haiku 4.5 / Gemini 3 Pro answerer, gpt-4o judge, agentic multi-call read | 2025-12 |
| MemOS | 0.892 | — | same harness (OmniMemEval: gpt-4.1-mini answerer, gpt-4o-mini judge), run by its authors | 2026 |
| Emergence (RAG + cross-encoder) | 0.860 | — | vendor; gpt-4o answerer | 2025-06 |
| Zep / Graphiti | 0.798 / 0.712 | — | same harness, 117k tokens of context / paper, gpt-4o | 2026 / 2025-01 |
| Letta | 0.777 | — | same harness | 2026 |
| Hindsight | 0.722 | — | same harness | 2026 |
| Supermemory | 0.661 / 0.852 | — | same harness / vendor (gemini-3-pro, gpt-4o judge) | 2026 |
| MAGMA | 0.612 | — | paper; gpt-4o-mini judge | 2026-04 |
| Mem0 (open source) | 0.560 / 0.727 | — | same harness / independent 88-question subset (MemDelta) | 2026 |
| full context, gpt-4o | 0.606 | — | LongMemEval paper (S) | 2024 |
| best RAG in the paper | 0.720 | 0.644 | LongMemEval paper (M, Stella-v5, fact-expanded keys) | 2024 |
| oracle, gpt-4o | 0.870 / 0.924 | 1.0 | LongMemEval paper, plain / chain-of-note | 2024 |

Read cost of our flat filter: 27k tokens, $0.0011, 0.7 s per query.

## BEAM-100K (20 conversations, 400 questions; ours: answerer gpt-6-luna, BEAM's official gpt-4.1-mini rubric judge, all questions)

| system | accuracy | turn R@5 | conditions | date |
|---|---|---|---|---|
| **ours: Jev flat, 32k context** | **0.779** | 0.479 | | 2026-09-27 |
| ours: Jev flat, 64k | 0.776 | 0.479 | plateau | 2026-09-27 |
| ours: Jev flat + message notes, 16k | 0.762 | | notes replace user text, no replies | 2026-09-27 |
| ours: Jev flat + exchange notes, 16k | 0.757 | | +0.055 on 3–9-evidence questions | 2026-09-27 |
| ours: Jev flat, 16k | 0.755 | 0.479 | reference | 2026-09-27 |
| ours: Jev flat, 8k | 0.680 | | | 2026-09-27 |
| ours: BM25, 16k | 0.676 | 0.346 | control | 2026-09-27 |
| ours: oracle, 16k | 0.843 | 1.0 | | 2026-09-27 |
| Hindsight | 0.734 / 0.750 | — | vendor blog / vendor page; judge unstated | 2026-04 |
| Viking / Mem0 / Hindsight / Letta / Zep / MemOS | 0.708 / 0.704 / 0.702 / 0.692 / 0.687 / 0.669 | — | same harness (OmniMemEval: gpt-4.1-mini answerer, gpt-4o-mini judge, not BEAM's official rubric judge) | 2026 |
| Honcho | 0.630 | — | vendor, custom rubric harness | 2025-12 |
| LIGHT (BEAM paper) | 0.358 | — | paper; Llama-4-Maverick | 2025-10 |
| RAG (BEAM paper) | 0.323 | — | paper; Llama-4-Maverick | 2025-10 |

## BEAM-1M (ours: first 5 conversations = dev, 100 questions; conversations 6–15 = held-out, 200 questions; same harness as 100K)

| system | accuracy | turn R@5 | tokens read / query | conditions | date |
|---|---|---|---|---|---|
| **ours: Jev flat + message notes, 16k** | **0.739** | 0.303 | 156k | dev; 10+-evidence band 0.51 vs 0.23 raw | 2026-09-27 |
| ours: Jev flat, 32k | 0.722 | 0.303 | 156k | dev | 2026-09-27 |
| ours: session timeline + raw, 32k | 0.726 | | 156k | dev; digests truncated, inconclusive | 2026-09-27 |
| ours: Jev flat, 16k | 0.674 | 0.303 | 156k | dev | 2026-09-27 |
| ours: block walk (heads, live), 16k | 0.652 | ≈ flat | 46–61k | dev; recall parity at 0.39× tokens | 2026-09-27 / 09-30 |
| ours: BM25, 16k | 0.629 | 0.202 | 0 | dev, control | 2026-09-27 |
| ours: oracle, 16k / 64k | 0.792 / 0.829 | 1.0 | | dev | 2026-09-27 |
| **ours: memory graph (soft path over the titles ledger), 16k** | **0.693 held-out / 0.676 dev** | — | 38k billed (0.3× flat) | all 300 q paired with flat: +0.008 [−0.039, +0.055] held-out; instruction +0.146, preference +0.150, aggregation +0.055, temporal −0.175; $0.0016 filter + $0.003 answer per q; 1.7 s recall | 2026-10-03 |
| ours: Jev flat, 16k, held-out | 0.684 | 0.224 | 105k | conversations 6–15, all 200 q (abstention included) | 2026-10-03 |
| ours: block walk (heads, live), held-out | — | top-10 share −0.006 vs flat | 62k (0.63×) | conversations 6–15, 200 q | 2026-09-30 |
| ours: session screen + block walk, held-out single-fact | — | top-10 share +0.002, top-30 −0.04 vs flat | 0.43× flat | trained screen (session openings + BM25), opens 26% of sessions | 2026-09-30 |
| ours: thread ledger, aggregation questions (60, conv 1–15), 16k | 0.538 vs 0.457 raw | | 13k thread scan + flat | +0.082 [+0.017, +0.147]; held-out alone +0.039 (n.s.) | 2026-09-30 |
| ours: memory graph, temporal + lexical feeders, held-out single-fact | — | coverage 16k 0.636 vs flat 0.584 (+0.052 [+0.018, +0.086]) | 35k (0.34×) | offline, cached scores; QA pending | 2026-10-01 |
| ours: memory graph, lexical feeder only, held-out single-fact | — | coverage 16k 0.599 (+0.015 n.s.) | 13k (0.13×), constant in history | offline | 2026-10-01 |
| Hindsight | 0.739 | — | | vendor; judge unstated; all 35 conversations | 2026-04 |
| Mem0 (cloud) | 0.641 / 0.701 | — | 6.7k | vendor blog / vendor harness README (gpt-4o); inconsistent | 2026-09 |
| Honcho | 0.631 | — | | vendor | 2025-12 |
| LIGHT (BEAM paper) | 0.336 | — | | paper | 2025-10 |
| RAG (BEAM paper) | 0.307 | — | | paper | 2025-10 |

## BEAM-10M (ours: conversation 1 only, 20 questions; same harness as 1M; each 10M batch of about 90 user messages counts as a session, the size of a BEAM-1M session)

| arm | QA, two passes | single-fact evidence in a 16k context | filter tokens per question | read time | date |
|---|---|---|---|---|---|
| **ours: memory graph (soft path over the titles ledger)** | **0.717 / 0.626** | 0.363, or 0.435 counting thread facts | about 81k (0.04× flat) | about 2 s | 2026-12-06 |
| ours: Jev flat filter | 0.655 / 0.661 | 0.381 | 1.82M | about 18 s | 2026-12-06 |

- The two passes answer and judge the same contexts again, with the same models (through Prime, then OpenRouter). Averaged, the graph is +0.014 [−0.175, +0.195] over flat. One question's score moves 0.10–0.17 between passes, so 20 questions cannot rank the arms: parity is the finding.
- By group, both passes averaged: single-fact 0.71 against 0.62 (14 questions), aggregation 0.48 against 0.63 (4), abstention 0.75 against 1.0 (2).
- A read is 15k tokens for the sessions, 44k for the threads (165 scored) and about 22k for blocks and messages. An earlier version of this section said 212k and 0.692: that run scored each session by its openings instead of its topics item, a fallback the code now refuses.
- Aggregation questions get their evidence almost only through thread facts: 0.149 of it in context against 0.008 for flat.
- The ledger has 342 threads with 15,204 facts. Building the graph for the conversation cost $1.19: $0.37 of filter and $0.75 of writer for the ledger, $0.07 for the rules. The estimator said $0.34, because without an earlier ledger it prices every block against an empty store.
- Rival numbers at 10M come from other answerers and harnesses and are not comparable with these: OmniMemEval (gpt-4.1-mini answering) has 13 systems from 43.3 to 65.1 (Maasv 65.1, LCM-X 63.3, Hindsight 59.8); vendors: Hindsight 0.641, Mem0 0.486, Honcho 0.406; BEAM paper: LIGHT 0.266, RAG 0.249.

## Real Claude Code projects (ours only: five of the user's projects, questions written by gpt-6-luna and checked by gpt-5-mini; private, so not reproducible from this repository)

Context sufficiency: the share of what a correct answer needs that the 16k context holds, judged by gpt-4.1-mini with a verbatim quote. Abstention questions are left out.

| project | exchanges | flat filter, whole exchanges (the plugin) | flat filter, pieces ≤600 chars | memory graph | flat tokens per lookup |
|---|---|---|---|---|---|
| ARC-AGI, two question sets | 335 | 0.778 (45 q) | 0.545 (22 q, first set) | 0.667 at 52k tokens | 228k |
| memtech | 77 | 0.682 (22 q) | 0.727 | flat: reading it whole costs less than the walk's 69k | 55k |
| three more projects | 59–75 | 0.885 (61 q) | 0.705 | flat, by the same rule (walk 62–66k) | 36–47k |

Over the five projects' first question sets, whole exchanges hold the answer in 0.800 of cases and pieces in 0.676 (105 questions). A history is read whole when that costs no more than the walk's budget, about 65k tokens or 95 exchanges with these items.

End to end on ARC (57 questions, gpt-6-luna answering, BEAM's gpt-4.1-mini judge, two passes each): flat 0.765, graph 0.754, −0.011 [−0.103, +0.079], at 0.23× the filter tokens. The graph runs `soft-raw-blocks-by-p`, with budgets scaled by message cost. The plugin's own graph, built from its store as sessions end: 0.724, −0.042 [−0.129, +0.044], at 49k tokens. Four graph runs on this project land 1 to 4 points below flat. October's run on an earlier, noisier ARC build: graph 0.548 against flat 0.688.

## LoCoMo (10 conversations, 1,986 questions; ours: answerer and judge gpt-4o-mini at temperature 0, Jev-Mem's prompts and scoring code, 16k-character context)

Jev-Mem's protocol passes the gold question category to the answer prompt and scores adversarial questions by string match ("not found" gets full credit), so its adversarial number measures the prompt, not the memory. We report it both ways.

| system | accuracy | turn R@5 | conditions | date |
|---|---|---|---|---|
| **ours: Jev flat, Jev-Mem protocol** | **0.791** | 0.773 | category-aware prompts, as in their paper; single-hop 0.879, multi-hop 0.724, open-domain 0.679, temporal 0.531, adversarial 0.879 | 2026-09-30 |
| ours: Jev flat, clean protocol | 0.668 (0.722 without adversarial) | 0.773 | same prompts and judge, no category label; adversarial 0.482 | 2026-09-30 |
| **ours: memory graph (soft path over the titles ledger), clean protocol** | **0.684** (+0.016 [+0.000, +0.031] paired vs flat) | — | same prompts and judge; adversarial 0.585 (+0.103), multi-hop 0.628 (−0.033), single-hop 0.816, temporal 0.577, open-domain 0.510; 31k filter tokens per question vs 53k flat; $0.0006 per answer | 2026-10-03 |
| ours: BM25 | — | 0.404 | control | 2026-09-30 |
| MemOS | 0.888 | same harness (OmniMemEval) | 2026 |
| Hindsight | 0.820 / 0.896 | same harness / paper (Gemini-3 Pro) | 2026 / 2025-12 |
| Jev-Mem | 0.777 | paper; gpt-4o-mini answerer and judge; adversarial 0.96 | 2026-09 |
| Mem0 | 0.777 / 0.669 / 0.925 | same harness / paper / vendor 2026 | 2026 / 2025-04 / 2026-09 |
| Letta | 0.771 | same harness | 2026 |
| MAGMA | 0.700 | paper; gpt-4o-mini answerer and judge | 2026-04 |
| Zep | 0.638 | same harness | 2026 |
| full context, gpt-4o-mini | 0.481 / 0.729 | Jev-Mem paper / Mem0 paper | 2026 / 2025 |

## Our revisions, in order

| date | change | LongMemEval-S QA | BEAM-100K | BEAM-1M dev | tokens / query at 1M |
|---|---|---|---|---|---|
| 09-26 | BM25 baseline | 0.734 | 0.676 | 0.629 | 0 |
| 09-26 | Kev-0.8B fusion | 0.796 | | | |
| 09-26 | Jev as the index | 0.910 | 0.755 | 0.674 | 156k |
| 09-27 | 32k budget | | 0.779 | 0.722 | 156k |
| 09-27 | storage-time notes | | 0.762 | 0.739 | 156k |
| 09-27 | block walk | | | 0.652 | 46k |
| 09-30 | gate, rules slot, notes v2, live routing | offline verdicts only | | | 61k |
| 09-30 | session screen (trained, transfers to LoCoMo) | | | | 0.43× flat (single-fact) |
| 09-30 | thread ledger (aggregation) | | | +0.08 on aggregation | |
| 09-30 | LoCoMo, Jev flat | | | | LoCoMo 0.791 (Jev-Mem protocol) / 0.668 (clean) |
| 10-01 | memory graph read path (session screen + BM25 feeders → block walk), offline | | | held-out single-fact coverage 0.636 vs flat 0.584 at 16k | 35k (0.34×); lexical path alone 13k, constant in history size |
| 10-01 | adaptive thread share + widen before abstaining; store-enforced attachment (c1/c6/c13) | | | held-out single-fact coverage 0.647 vs flat 0.584; thread growth slope 1.2 → 0.6 | 36k (0.34×) without threads, 54k (0.52×) with |
| 10-03 | memory graph benchmark: soft path, titles ledger, topics session item, all threads under a cap | | | BEAM-1M held-out 0.693 vs flat 0.684 (300 q paired); LoCoMo 0.684 vs 0.668 (1,986 q) | 38k billed (0.3×), 1.7 s |
| 12-06 | the same graph on BEAM-10M, conversation 1 (batches as sessions) | | | 0.717 / 0.626 vs flat 0.655 / 0.661 (20 q, two passes; averaged +0.014 [−0.175, +0.195]) | about 81k (0.04×), about 2 s vs 18 s |
| 12-06 | graph on real coding transcripts: budgets scaled by message cost, days dated, blocks opened by P | | | ARC-AGI 57 q: 0.754 vs flat 0.765 (−0.011 [−0.103, +0.079]) | 52k (0.23×) |

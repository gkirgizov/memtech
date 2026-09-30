# Rival memory systems on LongMemEval, BEAM and LoCoMo

*Survey as of 2026-09-30. Every number carries its source and evaluation conditions. "Vendor" means the system's authors reported it. "Independent" means a party with no stake in the system did.*

Almost no vendor number can be set next to ours as reported. Each vendor picks its own answerer (from gpt-4o-mini to Gemini-3.1-Pro), its own judge (gpt-4o, gpt-5, GPT-OSS-120B, gemini-2.5-flash-lite) and often its own judge prompt. They hand the answerer 1.6k to 43k tokens of context, where we allow 16k characters (≈ 4k tokens). None reports retrieval against gold evidence, except SmartSearch on its own derived labels. The top of LongMemEval-S (Mem0 v3, Mastra, Hindsight, Chronos: 93–97) is saturated and tracks the answerer more than the memory. On BEAM, vendors (Hindsight, Honcho, Mem0, Cognee) score themselves with their own answerer and judge. The paper's own rows use weak 2025 readers (best 0.36 at 100K against our 0.755). One same-harness table now exists. OmniMemEval, run by the MemOS vendor MemTensor, re-ran 14 backends with one answerer (gpt-4.1-mini) and one judge (gpt-4o-mini). There vendor LongMemEval claims of 85–95 fall to 56–80: Hindsight 72.2, Supermemory 66.1, Mem0 56.0. BEAM-100K scores land at 0.59–0.71, the same range as our BM25 control (0.676). The cheapest fair comparison is to enter our memory as an OmniMemEval backend (≈ $5 without BEAM-10M). Next come re-answering Hindsight's published per-question contexts under our answerer and judges (≈ $2), and re-running the BEAM authors' baselines. Zep/Graphiti is the most informative, because its edge invalidation is the direct counterpart of our typed supersession.

## Our reference row

| Benchmark | Our setup | Result | Source |
|---|---|---|---|
| LongMemEval-S (cleaned), test split, 402 q | Jev scores every user turn; top turns up to 16k chars; answerer gpt-6-luna; judge gpt-5-mini with LongMemEval's per-type prompts | QA 0.910 (oracle 0.935, BM25 0.734); turn R@5 0.875 (337 q) | `01-decision-model-memory.md` |
| BEAM-100K, 20 conversations, 400 q | same read path; BEAM's official per-item rubric prompt, judge gpt-4.1-mini | 0.755 (oracle 0.843, BM25 0.676) | same |
| BEAM-1M, conversations 1–5, 100 q | same; notes as context | 0.674 raw, 0.739 notes (oracle 0.792) | same |

## Comparison table

LME = LongMemEval-S unless marked. Brackets give answerer, judge and context where they matter. Details and sources are in each system's subsection.

| System | Store | Index / read path | Write-time condensation | Update handling | LME | BEAM 100K / 1M | LoCoMo | Same harness: OmniMemEval LME / LoCoMo / BEAM 100K / 10M | Comparable to us? |
|---|---|---|---|---|---|---|---|---|---|
| **Ours (DMM)** | raw messages, notes, rules slot | Jev yes/no on every item; block walk | a note per message; rule flag | typed probe (unreliable on BEAM) | 0.910 [gpt-6-luna; gpt-5-mini, official prompts; 16k chars] | 0.755 / 0.674 [official rubric, gpt-4.1-mini] | — | not run | — |
| Full context (benchmark authors) | raw | none | none | none | 0.606 [GPT-4o] | 0.280 / 0.259 [best 2025 reader] | 37.8 F1 [GPT-3.5-16K] | — | rerun with our answerer |
| Best RAG (benchmark authors) | raw rounds; key = round + extracted facts | dense (Stella-v5) | fact expansion of keys | none | 0.720 on **M** [GPT-4o, top-10] | 0.323 / 0.307 [bge-small top-5; Maverick] | 41.4 F1 [GPT-3.5] | — | rerun with our answerer |
| LIGHT (BEAM authors) | turn keys, scratchpad, recent turns | dense top-k; yes/no LLM filter on scratchpad chunks | per-turn key-value extraction; scratchpad compressed at 30k tokens | none | — | 0.358 / 0.336 [Maverick, 32K] | — | — | rerunnable (BEAM repo) |
| Hindsight | facts + entities + source chunks | dense + BM25 + graph + time, RRF, cross-encoder | fact extraction per session | revises opinions; never deletes | 0.946 [Gemini-3.1-Pro; flash-lite judge; 43.6k tokens] (vendor) | 0.734 / 0.739 [same] (vendor) | 0.920 [same] | 72.2 / 82.0 / 70.2 / 59.8 | per-question contexts public → re-answerable |
| Mem0 v3 platform | facts | dense + BM25 + entity boost, top-50/200 | extraction per message pair | ADD/UPDATE/DELETE/NOOP | 0.934 committed (0.944 README) [answerer = judge = gpt-5; top-200] (vendor) | — / 0.641 [answerer = judge = gpt-5] (vendor) | 0.925 [same] | 56.0 / 77.7 / 70.4 / 43.3 (cloud, pre-Sept 2026 version) | answers public, contexts not |
| Mastra OM | dated observation log | none: whole log in context | observer + reflector at token thresholds | reflector rewrites the log | 0.949 [gpt-5-mini]; 0.842 [gpt-4o]; gpt-4o judge, official prompts (vendor) | — | — | — | no: ~30k tokens in context |
| Honcho | derived conclusions per peer | agentic "dialectic" | deriver + offline "dreamer" | consolidation | 0.904 [Haiku 4.5]; 0.926 [Gemini 3 Pro] (vendor) | 0.630 / 0.618 (blog: 0.631) [custom rubric harness; gpt-4o judge, helper-sourced] (vendor) | 0.899 | — | no |
| Supermemory | atomic memories + source chunks | hybrid search, top-20 | memory extraction per chunk | `updates` / `extends` / `derives` relations | 0.816 [gpt-4o]; 0.846 [gpt-5]; 0.852 [gemini-3-pro]; gpt-4o judge (vendor); the "97%" is labelled Recall@20 | — | — | 66.1 / 73.5 / 66.0 / 52.5 | no |
| Chronos | dated event tuples + turn calendar | dense + rerank, then agent tool loop | event extraction | dated events | 0.926 [GPT-4o]; 0.956 [Opus 4.6] (vendor) | — | — | — | no |
| SmartSearch | raw passages, no index | grep + entity expansion; cross-encoder + ColBERT | none | none | 0.884 [gpt-4.1-mini; gpt-4o-mini judge; no abstention] | — | 0.919 [gpt-4o-mini] | — | closest philosophy; reports evidence recall |
| Zep / Graphiti | episodes, entities, fact edges | dense + BM25 + graph walk; rerankers | 6–8 LLM calls per message | bi-temporal edge invalidation | 0.712 [GPT-4o; official prompts; 1.6k tokens] (vendor) | — | 0.66–0.85, by who runs it | 79.8 (117k-token context, ≈ full context) / 63.8 / 68.7 / 56.1 | closest vendor setup; rerunnable |
| Mem0 / Mem0ᵍ (2025 paper) | facts (+ triplets) | dense (+ graph) | extraction per message pair | as above; graph invalidates | 0.676 [GPT-4o, TiMem]; 0.664 [gpt-4.1-mini, SmartSearch] | — | 66.9 / 68.4 J [gpt-4o-mini] (vendor; full context 72.9) | see v3 row | rerunnable; no source pointers |
| Emergence | raw sessions | turn match, cross-encoder, whole sessions by NDCG | none (Simple Fast: fact extraction at read) | none | 0.860 [GPT-4o] (vendor) | — | — | — | no |
| Memobase | user profile + event timeline | profile in prompt + event search | batched, 3 LLM calls per flush | profile rewrite | — | — | 75.8 J (vendor) | — | no |
| Letta (MemGPT) | files / archival store | agent with grep and search tools | none (agent-managed) | agent-managed | — | — | 74.0 [gpt-4o-mini] (vendor) | 77.7 / 77.1 / 69.2 / 52.3 | no |
| A-MEM | linked notes | dense + links | a note per interaction; linked notes rewritten | note evolution | 0.634 [GPT-4o, TiMem] | — | 48.4 J (Mem0's rerun) | — | no |
| MemoryOS | 3-tier pages / segments / persona | semantic over segments | heat-based promotion | FIFO + segment update | 0.612 [GPT-4o, TiMem] | — | 0.553 (MAGMA's rerun) | — | no |
| Jev-Mem | observations + 4 typed edge sets | vector + lexical anchors; Jev routes, expands, stops | Jev typing and relation scoring | maintenance flags contradictions; never deletes | — | — | 0.777 [gpt-4o-mini; adversarial included] | — | no: LoCoMo only |
| MemOS (MemTensor; runs OmniMemEval) | not described here | — | — | — | 89.2 own harness, 4.2k tokens | — | 88.8 own harness | 89.2 / 88.8 / 66.9 / 56.8 (its own harness) | no |
| EverMemOS / EverOS | MemCells + MemScenes | agentic BM25 + vector | LLM consolidation, ~100× ingest amplification (helper-sourced) | not described here | 83.0 [gpt-4.1-mini] (vendor) | — | 93.05 [gpt-4.1-mini] (vendor) | 80.4 / 82.8 / 58.6 / 47.7 | no |
| Cognee | knowledge graph + embeddings | chunk / graph search | "cognify" extraction | not described here | — | 0.79 / — (10M 0.67), self-flagged tuning (helper-sourced) | 0.803 on 152 q (AMB) | 51.8 / 83.5 / 59.3 / 56.0 | no |
| MAGMA | items in 4 graphs | policy-guided traversal | LLM causal and entity links | not specified | 0.612 [gpt-4o-mini] | — | 0.700 [same] | — | no |


## Benchmark authors' own baselines

These are the only rows where a neutral party varies the memory and holds everything else fixed.

**LongMemEval** (Wu et al., ICLR 2025, arXiv 2410.10813). Judge gpt-4o-2024-08-06 with per-type prompts, >97% agreement with human experts.

| Setting | Reader | Accuracy | Source |
|---|---|---|---|
| Oracle sessions | GPT-4o / + chain-of-note | 0.870 / 0.924 | Fig. 3b |
| Full context, S (~115k tokens) | GPT-4o / + CoN | 0.606 / 0.640 | Fig. 3b |
| Full context, S | Llama-3.1-70B / 8B | 0.334 / 0.454 | Fig. 3b |
| Best RAG on **M** (~1.5M tokens): Stella-v5, round values, key = round + extracted user facts, top-10 | GPT-4o / Llama-3.1-70B / 8B | 0.720 / 0.682 / 0.572 | Table 3 |
| Same, session values, top-5 | GPT-4o | 0.714 | Table 3 |
| ChatGPT memory (GPT-4o), 97 q, 3–6-session histories replayed by annotators | — | 0.577 (same model reading offline: 0.918) | Fig. 3a |
| Coze (GPT-4o) | — | 0.330 | Fig. 3a |

Retrieval on M, recall@5 (Table 9): BM25 session 0.634 / round 0.472; Contriever 0.723 / 0.589; Stella-v5 0.720 / 0.660. Table 3 gives 0.582 for the same Stella round row, so the two tables disagree. Best round recall@5 is 0.644 (key expansion with facts, Table 3). Small readers on S with RAG (Table 8): Llama-3.2-3B oracle 0.522, full context 0.008, fact-expanded RAG 0.508. In 15–19% of all questions retrieval was correct and the answer wrong (App. E.5).

**BEAM** (Tavakoli et al., ICLR 2026, arXiv 2510.27246). Judge: an LLM scores each rubric nugget 0 / 0.5 / 1; event ordering uses Kendall τ-b. The paper does not name the judge model; the official code (`src/llm.py`) uses gpt-4.1-mini. RAG = bge-small-en-v1.5 over user–assistant pairs, top-5, FAISS. RAG and LIGHT readers get a 32K context. Qwen2.5-32B reads with a 128K window in the long-context rows.

Average score, Table 1 (four readers: Qwen2.5-32B-AWQ, Llama-4-Maverick, Gemini-2.0-Flash, GPT-4.1-nano):

| Tier | Long context (best reader) | RAG (best) | LIGHT (best) | LIGHT with GPT-4.1-nano |
|---|---|---|---|---|
| 100K | 0.280 (Qwen) | 0.323 (Maverick) | 0.358 (Maverick) | 0.345 |
| 500K | 0.283 (Maverick) | 0.330 (Maverick) | 0.359 (Maverick) | 0.335 |
| 1M | 0.259 (Maverick) | 0.307 (Maverick) | 0.336 (Maverick; nano ties) | 0.336 |
| 10M | 0.133 (Qwen, last window) | 0.249 (Maverick) | 0.266 (Maverick) | 0.226 |

ReadAgent (Table 13, Qwen2.5-32B): 0.206 / 0.191 / 0.186 / 0.148. SPLADE beats bge-small by 0.7–1.7% below 10M (App. C.2). Top-15 beats top-5 by 6–11% (Fig. 4). These scores sit far below ours (0.755 at 100K) because the readers are weaker, not because the retrieval is. Vendors quote the Maverick rows as "LIGHT 35.8 / RAG 32.3" next to their own frontier-model scores (Hindsight's BEAM post, AMB). That comparison is meaningless.

**LoCoMo** (Maharana et al., ACL 2024, arXiv 2402.17753). Metric: token F1, not an LLM judge. Human 87.9 F1. GPT-3.5-turbo-16K with full context 37.8; GPT-4-turbo with a 4K window 32.1; best RAG (GPT-3.5, top-5 "observations", i.e. LLM-extracted assertions) 41.4 (Tables 2–3). The LLM-judge "J" that later papers report comes from the Mem0 paper, usually on categories 1–4 only (1,540 questions of LoCoMo-10). Judge protocols alone move full context from 77.1 to 91.2 (SmartSearch, §3.1).

**LoCoMo label quality.**
- *LoCoMo-Refined* (mem-eval-suite, April 2026) revises 337 QA samples: ambiguous wording, reversed subject and object, and times inconsistent with the conversation. It keeps 1,382 questions and replaces the judge with Qwen3-14B. The new judge agrees with humans 86.3% of the time, against 43.7% for the original. Re-scoring the same predictions drops every system: EverMemOS 58.25 (−22.1), MemOS 63.60 (−17.3), MemPalace 58.68 (−15.8), Mem0 48.91 (−15.6). The top entry, MemoraX 82.65, has no drop listed.
- *Penfield audit* (April 2026; scripts in dial481/locomo-audit; helper-sourced) counts 99 of 1,540 labels wrong (6.4%). It finds the gpt-4o-mini judge accepts 62.8% of wrong but on-topic answers. No corrected answer key was released, and snap-research/locomo issue #27 is unanswered.
- *Zep's rebuttal* lists the same classes of defect: category 5 lacks usable gold answers, some questions ask about image content that is absent, some misattribute speakers, and some are ambiguous.

**The Mem0–Zep dispute.** The Mem0 paper ran Zep at 65.99. Zep's blog first claimed 84. Mem0's CTO replied in getzep/zep-papers issue #5 that Zep had counted adversarial answers in the numerator but left them out of the denominator (+25.56 points), and put Zep at 58.44. Zep revised to 75.14 ± 0.17 and argued Mem0 had misconfigured Zep: both speakers mapped to the user role, timestamps appended to message text instead of `created_at`, and sequential searches. Letta reports 74.0 with a plain file-system agent on gpt-4o-mini, adversarial skipped, judge unnamed. The Omi harness scores Letta 74.0, Mem0 66.9, Zep 58.4 (helper-sourced). The dispute continues in 2026. Mem0's `memory-benchmarks` issue #30 (2026-09-23) points out three things: its LoCoMo answer prompt contains examples matching specific gold answers; its result file merges 156 re-run question ids; and its judge accepts dates within 14 days, durations within 50%, and any single item of a list. Scored with the earlier Zep/Mem0 judge, the same answers get 88.46 instead of 94.32. One system (Zep) therefore spans 58–85 on LoCoMo depending on who runs it (58.44 by Mem0, 63.83 in OmniMemEval, 75.14 by itself, 85.2 under EverMemOS's protocol). LoCoMo numbers are unusable across papers, and LoCoMo is only a smoke test for us.

## Same-harness re-evaluations

**OmniMemEval** (MemTensor, the MemOS vendor; `docs/user_memory/results.md`). One harness runs every backend with the same data, prompts, answerer (gpt-4.1-mini-2025-04-14, also the memory model where one is needed) and judge (gpt-4o-mini-2024-07-18). Metrics are LLM-judge accuracy on LongMemEval-S (cleaned) and LoCoMo (1,540 q, no adversarial), and the BEAM nugget score (0 / 0.5 / 1) at 100K (400 q) and 10M (200 q). It also reports the context tokens sent to the answerer.

| Backend | Deployment (LME) | LME-S | LME context tokens | LoCoMo | BEAM-100K | BEAM-10M | Vendor's own LME claim |
|---|---|---|---|---|---|---|---|
| MemOS (the runner's own) | cloud | **89.2** | 4,151 | **88.83** | 66.87 | 56.75 | — |
| EverOS (EverMemOS) | self-hosted | 80.4 | 12,379 | 82.75 | 58.64 | 47.73 | 83.0 |
| Zep / Graphiti | self-hosted | 79.8 | **117,106** | 63.83 | 68.70 | 56.11 | 90.2 (site, no method) |
| mem9 | cloud | 78.0 | 3,805 | 73.64 | 65.75 | 57.30 | — |
| Letta | cloud | 77.67 | 49,431 | 77.12 | 69.22 | 52.30 | — |
| Hindsight | self-hosted | 72.2 | 29,755 | 81.99 | 70.22 | 59.75 | 94.6 |
| Supermemory | cloud | 66.07 | 6,635 | 73.53 | 65.98 | 52.49 | 85.2 / 95.0 |
| MemMachine | self-hosted | 63.6 | 2,803 | 73.90 | 64.80 | 51.90 | — |
| Viking | cloud | 61.07 | 2,291 | 69.33 | 70.76 | 58.14 | — |
| Mem0 | cloud | 56.0 | 856 | 77.68 | 70.41 | 43.33 | 94.4 |
| Cognee | self-hosted | 51.8 | 10,305 | 83.48 | 59.30 | 56.02 | — |
| Memori | cloud | 20.8 | 2,779 | 41.34 | — | — | — |
| Backboard.io | cloud | — | — | 22.40 | — | — | 93.4 |

- **Why it matters.** It is the only table where many memories share one answerer and one judge, and the answerer is close to ours in strength. The BEAM-100K range (0.59–0.71) brackets our BM25 control (0.676; answerer gpt-6-luna, judge gpt-4.1-mini). Our Jev arm (0.755) sits above every backend, but the judges differ, so this needs a same-harness run to count.
- **Caveats.** The runner is a vendor, and its own system tops two of four columns. Several cells look like adapter failures rather than memory quality: Mem0's single-session-user score is 8.6 on LME, Hindsight's single-session-assistant 14.3, and Memori is near zero on most types. The page itself says adapters are not claimed to be optimal. Zep's 79.8 uses 117k tokens of context, i.e. effectively full context. On LME, vendor claims exceed the reruns by 10–38 points. Helper-sourced: the Mem0 run predates its Sept 2026 version.

**Other third-party reruns (helper-sourced).**
- MemDelta (arXiv 2606.29914): Mem0 OSS v2 scores 72.7 against 73.9 for plain embedding RAG on an 88-question LME-S subset. Ingestion takes ~1,000 LLM calls and ~$0.50 per instance.
- The Omi harness (github.com/BasedHardware/omi-memory-benchmarks) scores LoCoMo at Letta 74.0, Mem0 66.9, Zep 58.4.
- arXiv 2607.29104 reproduces LightMem and finds naive RAG matches it. Swapping only the retriever moves LME-S from 58.1 to 75.5.
- An "academic reproducible tier" with gpt-4o-mini gives TiMem 76.9, LiCoMemory 73.8, LightMem 68.6, Nemori 64.2.

**Plain RAG with a frontier reader.** The strongest plain-RAG rows under a modern answerer come from Vectorize's AMB harness: hybrid dense + sparse search (Qwen3-Embedding-0.6B + BM42, RRF, 512-token chunks, top-50), with a gemini-3.1-pro-preview answerer and a gemini-2.5-flash-lite judge. It scores LME-S 0.740 (23k tokens of context) and LoCoMo 0.791. The same harness gives Hindsight 0.946 and 0.920. Neither benchmark author ran a frontier reader, so this is the nearest thing to a modern RAG baseline, run by a vendor.

## Systems

### Hindsight (Vectorize, with Virginia Tech and The Washington Post; paper 2025-12, arXiv 2512.12818; repo vectorize-io/hindsight)

- **Store.** LLM-extracted "narrative facts" with time ranges, canonical entities and links, in four networks (world, experience, opinion, observation); each fact keeps a pointer to its raw source chunk.
- **Retrieve.** Four parallel channels (dense, BM25 over a Postgres full-text index, entity-graph walk, temporal filter), fused by RRF, reranked by a cross-encoder (ms-marco-MiniLM-L-6-v2), cut to a token budget. An answer step ("reflect") conditions on a configurable disposition profile.
- **Write-time condensation.** Yes: fact extraction per session; entity summaries refreshed in the background. **Updates:** new evidence reinforces or revises the opinion network; facts are not deleted.
- **Read cost.** On AMB: 0.7 s retrieval on LongMemEval, 2–15 s on BEAM; context handed to the answerer 17.7k–43.6k tokens (median 185k characters on LongMemEval, 87k on BEAM-1M).
- **Results.** Paper, LME-S 500 q: 83.6 (GPT-OSS-20B for memory and answers), 89.0 (OSS-120B), 91.4 (Gemini-3-Pro answerer); judge GPT-OSS-120B with a custom binary prompt; LoCoMo 83.2 / 85.7 / 89.6 (Table 4). Vectorize's AMB leaderboard: LME-S (cleaned) **0.946**, LoCoMo 1,540 q **0.920**, BEAM **0.734 / 0.711 / 0.739 / 0.641** at 100K / 500K / 1M / 10M (400 / 700 / 700 / 200 q); all with answerer gemini-3.1-pro-preview and judge gemini-2.5-flash-lite.
- **Caveats.** Vendor numbers on a vendor-run leaderboard. The paper's LongMemEval table mixes judges: its baselines (Zep, Supermemory, full-context GPT-4o) are copied from Supermemory's report with a gpt-4o judge, its own rows use GPT-OSS-120B; the retrieval token budgets are left as "<add>" in the published PDF. AMB's BEAM scorer uses the paper's per-item 0/0.5/1 prompt but a Gemini judge, normalizes event ordering to (τ_b + 1)/2 (a random order scores 0.5; the BEAM paper reports ≈ 0.2 for every system), and its answer prompt carries per-ability instructions whose code comments record tuning against BEAM scores. BEAM-100K per ability (AMB): abstention 0.975, preference 0.95, instruction 0.91, event ordering 0.81, summarization 0.79, IE 0.65, contradiction 0.62, KU 0.59, temporal 0.58, multi-session 0.47.
- **Same-harness rerun (OmniMemEval, self-hosted).** LME-S 72.2 (29.8k context tokens; single-session-assistant 14.3, which suggests an adapter problem), LoCoMo 82.0, BEAM-100K 0.702, BEAM-10M 0.598.
- **Comparable?** Not as reported (answerer, judge, 4–11× our context). The per-question contexts are published (see §What a fair comparison requires), so the memory's output can be re-answered and re-judged under our conditions at almost no cost.

### Mastra Observational Memory (Mastra; 2026-02; research page mastra.ai/research/observational-memory; open source in mastra-ai/mastra)

- **Store.** A dated, prioritized text log of "observations" written by a background Observer agent, 3–6× shorter than the text it replaces; a Reflector agent rewrites the log when it passes a token threshold.
- **Retrieve.** None. The whole observation log stays in context (stable, prompt-cacheable prefix). **Condensation:** all of it happens at write time, triggered by token counts. **Updates:** the Reflector restructures and drops superseded observations; mechanism not specified beyond that.
- **Results.** LME-S 500 q, judge gpt-4o with LongMemEval's question-specific prompts, observer/reflector gemini-2.5-flash: **94.87** (gpt-5-mini answerer), 93.27 (gemini-3-pro), 89.20 (gemini-3-flash, helper-sourced), 84.23 (gpt-4o; their gpt-4o oracle run 82.4). Helper-sourced from the Mastra blog: the Observer runs once per 30k new tokens and the Reflector at 40k. Average context ~30k tokens. Runner: `explorations/longmemeval` in the Mastra repo.
- **Caveats.** Vendor. Beating oracle with gpt-4o means the observation format itself helps the reader (dated, pre-digested), which is our notes finding. With no retrieval it cannot scale past what the reflected log compresses to: at BEAM-10M the log would need >100× compression to fit a context window. No BEAM or retrieval numbers.
- **Comparable?** No: 30k tokens of context and a different judge. A fair run caps the log at 16k characters, which turns it into a different system.

### Zep / Graphiti (Zep AI; paper 2025-01, arXiv 2501.13956; Graphiti open source, Zep cloud commercial)

- **Store.** Temporal knowledge graph in Neo4j: raw message episodes, LLM-extracted entities (resolved against existing nodes) and facts as edges, plus label-propagation communities with summaries.
- **Retrieve.** Cosine over embeddings + BM25 full text + breadth-first graph walk, then rerankers (RRF, MMR, episode-mention frequency, graph distance, cross-encoder); returns formatted facts and entity summaries.
- **Write-time condensation.** Several LLM calls per message (entity extraction with the last 4 messages as context and a reflexion pass, entity resolution, fact extraction, edge dedup, date extraction, contradiction check). **Updates:** bi-temporal edges (valid / invalid time, created / expired); an LLM compares each new edge with related ones and sets `t_invalid` on contradicted edges instead of deleting them. This is the closest published analogue of our typed supersession.
- **Results.** LME-S, judge gpt-4o with LongMemEval's prompts, graph built with gpt-4o-mini: **71.2** (gpt-4o answerer; full context 60.2), 63.8 (gpt-4o-mini; full context 55.4); median latency 2.6 s vs 28.9 s; **average context 1.6k tokens** vs 115k (Table 2). Per type (gpt-4o): single-session-user 92.9, assistant 80.4, preference 56.7, KU 83.3, temporal 62.4, multi-session 57.9. DMR 94.8 (gpt-4-turbo) vs MemGPT 93.4. LoCoMo: see the dispute in §Benchmark authors' baselines. Zep's research page now claims LME 90.2 and LoCoMo 94.7 with no methodology (OmniMemEval reference table).
- **Same-harness rerun (OmniMemEval, self-hosted Graphiti).** LME-S 79.8, but with 117k context tokens, which is effectively full context. LoCoMo 63.8 (cloud, 1.9k tokens). BEAM-100K 0.687, BEAM-10M 0.561 (176k tokens at 10M).
- **Comparable?** Closest of the vendors: official LongMemEval prompts, a context smaller than ours. Answerer and judge differ.

### Mem0 and Mem0-graph (Mem0; paper 2025-04, arXiv 2504.19413; Apache-2.0 SDK + cloud platform)

- **Store.** Mem0: short natural-language facts in a vector store. Mem0-graph (Mem0ᵍ): additionally (entity, relation, entity) triplets in Neo4j.
- **Retrieve.** Dense similarity over facts (text-embedding-3-small in the paper); Mem0ᵍ adds entity-anchored subgraph expansion and triplet similarity.
- **Write-time condensation.** Per message pair, one extraction call (conversation summary + last 10 messages + the new pair → candidate facts), then one update call per fact against its 10 nearest memories. **Updates:** the LLM picks ADD / UPDATE / DELETE / NOOP; Mem0ᵍ marks contradicted relations invalid instead of deleting them.
- **Results.** LoCoMo, categories 1–4 (adversarial excluded), gpt-4o-mini for memory and answers, J = gpt-4o-mini judge: Mem0 **66.88**, Mem0ᵍ **68.44**, **full context 72.90**, Zep 65.99, best RAG 61.0, LangMem 58.10, OpenAI memory 52.90, A-Mem 48.38. Memory tokens per query: Mem0 1,764, Mem0ᵍ 3,616, Zep 3,911, full context 26,031. p95 total latency 1.44 s (Mem0) vs 17.1 s (full context) (Table 2).
- **Caveats.** In its own paper Mem0 loses to full context on accuracy; its case is cost and latency. Zep's rebuttal and Letta's post dispute the baseline runs (see §Benchmark authors' baselines, LoCoMo).
- **Comparable?** The paper has no LongMemEval or BEAM numbers. Open SDK, so rerunnable.

**Mem0 platform v3 (2026; `mem0ai/memory-benchmarks`, pushed 2026-08-06).** Search is now semantic + BM25 + entity boost over top-50 or top-200 memories. Vendor numbers (README): LME-S **94.4** (top-200) / 94.8 (top-50); LoCoMo 1,540 q 92.5; BEAM-1M (700 q) average rubric score **0.641**, BEAM-10M (200 q) 0.486. The committed result files say answerer = judge = gpt-5 with Mem0's own PASS/FAIL judge prompt. They give LME-S **93.4** (top-200) and **90.4** (top-50), not the README's 94.4 / 94.8. BEAM-1M per ability (top-200): preference 0.88, instruction 0.85, IE 0.70, multi-session 0.65, KU 0.65, summarization 0.64, temporal 0.62, event ordering 0.54, abstention 0.53, contradiction 0.36. Self-hosted OSS with a GPT-5 answerer and judge: LME-S 91.0 (GPT-5 extraction) to 88.6 (Gemma-4-31B extraction). Not comparable: gpt-5 as its own judge, and 50–200 memories in context. Independent reruns disagree sharply. OmniMemEval (cloud, gpt-4.1-mini): LME-S 56.0 with 856 context tokens (single-session-user 8.6), LoCoMo 77.7, BEAM-100K 0.704, BEAM-10M 0.433. MemDelta (helper-sourced): OSS v2 72.7 vs plain embedding RAG 73.9 on 88 LME-S questions. On the LoCoMo prompt and judge issues raised in issue #30, see §Benchmark authors' baselines.

### LIGHT (BEAM authors; ICLR 2026, arXiv 2510.27246; code in mohammadtavakoli78/BEAM)

- **Store.** (1) Episodic index: per turn, an LLM (Qwen2.5-32B-AWQ) writes key–value pairs and a summary; these are embedded (bge-small-en-v1.5) as keys, the raw turn is the value. (2) Working memory: the last z turns. (3) Scratchpad: salient facts extracted per turn, merged, compressed by GPT-4.1-nano to 15k tokens whenever it exceeds 30k.
- **Retrieve.** Dense top-k over keys, returning raw turns (k = 15 best; 5 in the main table); the scratchpad is split into semantic chunks and each chunk is kept or dropped by a yes/no LLM relevance call. The per-chunk yes/no filter is our primitive, applied to a condensed store with an ordinary LLM.
- **Updates.** None explicit; the scratchpad merge and compression is the only consolidation.
- **Results.** See §Benchmark authors' baselines: 0.358 / 0.359 / 0.336 / 0.266 (Llama-4-Maverick reader, 32K context).
- **Comparable?** Same benchmark and rubric; different readers. Re-runnable from the BEAM repo.

### Honcho (Plastic Labs; evals page honcho.dev/evals; open source)

- **Store / condensation.** A "deriver" (gemini-2.5-flash-lite) extracts conclusions about each peer as messages arrive; a "dreamer" (claude-haiku-4.5) consolidates them offline; a "dialectic" agent (claude-haiku-4.5) answers questions over them. Retrieval details are not on the evals page.
- **Results (vendor).** LME-S 90.4 (Claude Haiku 4.5 full context 62.6); LoCoMo 1,540 q 89.9 (75.6); BEAM 0.630 / 0.646 / 0.618 / 0.409 at 100K / 500K / 1M / 10M (Haiku 4.5 at 100K: 0.533). Token use vs full context: −89% on LME-S, −16% on BEAM-100K (evals page). Helper-sourced from the Plastic Labs benchmark post: LME-S 92.6 with Gemini 3 Pro, oracle 91.8, LME-M 88.8; BEAM 0.630 / 0.649 / 0.631 / 0.406 from a custom rubric harness with a gpt-4o judge; ~12.65k tokens per question; about $47 for a full S run. The read path is an agentic multi-call loop.
- **Comparable?** No: undisclosed judge, answer produced by Honcho's own agent.

### Jev-Mem (UT Dallas: Jiang, Li, Li; arXiv 2609.23986, 2026-09-21; repo libingzheren/Jev-Mem)

The only published memory besides ours built on a System One model, by the MAGMA authors.
- **Store.** Every observation is kept as a canonical node (text, time, provenance, embedding, entities) with four soft type scores; typed edges (semantic, temporal, causal, entity) over the same nodes, plus a vector and a lexical index.
- **Write path.** Deterministic candidate search (vector, lexical, shared entities, time) proposes ≤ K_w neighbours; one batched Jev request types the node and one scores relations for candidate pairs; an edge is inserted when P ≥ θ. Periodic maintenance checks a bounded neighbourhood for redundancy, contradiction and obsolescence without deleting evidence; LLM summarization only on escalation.
- **Read path.** Jev routes the query over the four graphs (probabilities, multi-hop depth, recency weight), anchors come from vector + lexical search, then rounds of graph expansion where Jev scores candidates (relevance, relation usefulness, novelty, support) and decides evidence sufficiency and stopping. An LLM answers.
- **Results.** LoCoMo only, gpt-4o-mini answerer, LLM-as-judge, **adversarial category included**: **0.777** vs MAGMA 0.700, Nemori 0.590, A-MEM 0.580, MemoryOS 0.553, full context 0.481 (Table 1). Build 158 s vs 1,044 s (Nemori, the fastest baseline) and 1,404 s (MAGMA); latency 0.93 s vs 1.47 s (MAGMA) (Table 2).
- **Caveats.** Claims two benchmarks, reports one. Text and table disagree on several per-category values (e.g. multi-hop 0.625 vs 0.623). Full context scores 0.481 with gpt-4o-mini, far below Mem0's 72.9 on the same data with the same answerer. The adversarial category (0.205) explains only part of the gap, so the judge or prompt must be harsher. All baselines are the authors' own re-runs. Our earlier plan note compared its build time with MAGMA's; the 1,044 s figure is Nemori's.
- **jev-recall** (github.com/samdotmak/jev-recall) is the other public Jev memory: 238 memories packed as ids in one state, one yes/no per id. It found 19 of 20 key memories at $0.00044 and 0.35 s per request. It is a demo, not a benchmark result.
- **Difference from us.** Jev is a controller over an embedding-anchored graph; it never scores the whole store. We use it as the index itself and report retrieval against gold labels.

### MAGMA (UT Dallas; arXiv 2601.03236, 2026-01, ACL 2026; repo FredJiang0324/MAGMA)

- **Store.** Each memory item in four graphs (semantic, temporal, causal, entity); causal and entity links built by an LLM at write time; a temporal inference engine resolves relative dates.
- **Retrieve.** Intent-aware "adaptive traversal policy" over the graphs from embedding anchors, building a structured context of 0.7k–4.2k tokens.
- **Results.** LoCoMo (gpt-4o-mini, LLM judge, adversarial included) 0.700; LME-S (gpt-4o-mini) 61.2 vs full context 55.0 and Nemori 56.2 (Table 2). Build 0.39 h, 3.37k tokens and 1.47 s per query (Table 3).
- **Comparable?** No: gpt-4o-mini reader, judge prompt in the appendix, not LongMemEval's.

### SmartSearch (Derehag, Calva, Ghiurau; arXiv 2603.15599, 2026-03)

- **Store.** Raw conversation passages; no consolidation and, in the index-free variant, no index.
- **Retrieve.** spaCy NER-weighted substring matching (grep) for recall, rule-based entity discovery and pseudo-relevance feedback for multi-hop expansion, then cross-encoder + ColBERT rank fusion on CPU (~650 ms); no LLM in the retrieval loop. Truncated to a token budget.
- **Results.** LME-S 88.4 (index-free) / 87.6 (indexed), gpt-4.1-mini answerer, gpt-4o-mini binary judge, **abstention excluded** (470 q), ~3.4k tokens of context. LoCoMo-10 (1,540 q) 91.9 (gpt-4o-mini answer and judge) and 93.5 under EverMemOS's protocol (gpt-4.1-mini, 7-step CoT judge).
- **Findings that bear on us.** Grep recall is 98.6% but only 22.5% of gold evidence survives truncation to the budget without a good ranker: ranking under a budget is the bottleneck. That is our crowding result from the other side. They also show full context on LoCoMo moving from 77.1% to 91.2% between two judge protocols, a 14-point swing with no retrieval change.
- **Caveats.** Its "uniform conditions" LongMemEval table copies rows from other papers: the Zep row (63.8, per type 74.4 / 47.4 / 75.0 / 53.3 / 92.9 / 54.1) is exactly Zep's gpt-4o-mini row with a gpt-4o judge, not a gpt-4.1-mini run. No code link.
- **Comparable?** Closest philosophy to ours (raw store, the ranker is the memory), and it reports evidence recall. Different answerer, judge and question set.

### Chronos (PwC; arXiv 2603.16862, 2026-03)

- **Store.** Event tuples with datetime ranges extracted from each turn (an "event calendar") plus a turn calendar of raw exchanges.
- **Retrieve.** Dense top-100 turns → Cohere Rerank v3 → top-15 turns ± one neighbour each, then an LLM agent with vector and grep tools over both calendars; a Gemini-3-Flash "dynamic prompt" per question tells the agent what to look for.
- **Results.** LME-S 500 q with LongMemEval's per-category judge prompts (judge model not named): **92.6** (GPT-4o), **95.6** (Claude Opus 4.6). Its comparison table lists EmergenceMem Internal 86.0, Mastra 84.8 and Zep 71.2 (GPT-4o), Honcho 90.4 (Haiku 4.5), and flags Hindsight's OSS-120B judge as not comparable.
- **Caveats.** Vendor-style paper, no code; an agent loop, so read cost is several LLM calls per question.
- **Comparable?** No (answerer, agentic read).

### Letta / MemGPT (Letta, formerly MemGPT, UC Berkeley; MemGPT arXiv 2310.08560, 2023; Letta open source)

- **Store / read.** An LLM agent pages information between a small in-context "core memory" and external archival (vector) and recall (message history) stores through tool calls. Letta's LoCoMo run instead put the conversation in files and gave the agent `grep`, `search_files`, `open`, `close`.
- **Results (vendor).** LoCoMo 74.0 with gpt-4o-mini, file-system agent, 2025-08-12 blog; judge GPT-4.1 per AMB's annotation; adversarial excluded. The post argues the agent's skill with ordinary tools matters more than a specialized memory. MemGPT's DMR number 93.4 (gpt-4-turbo) is quoted by Zep.
- **Same-harness rerun (OmniMemEval, Letta cloud).** LME-S 77.7 (49k context tokens), LoCoMo 77.1, BEAM-100K 0.692 (82k tokens), BEAM-10M 0.523.
- **Comparable?** No: the score tracks the agent model and its search loop, not a store.

### A-MEM (Rutgers; arXiv 2502.12110, 2025-02, NeurIPS 2025; repo WujiangXu/A-mem-sys)

- **Store / condensation.** Zettelkasten-style notes: per interaction an LLM writes a note with keywords, tags and context, links it to related notes, and may rewrite ("evolve") the linked notes. **Retrieve:** dense similarity over notes plus linked neighbours.
- **Results.** Own paper: LoCoMo token F1 by category only (e.g. gpt-4o-mini temporal F1 45.9 vs MemGPT 25.5), ~1.2–2.5k tokens per query. Third parties: Mem0's re-run J = 48.38 (gpt-4o-mini); MAGMA's table 0.580; TiMem's LME-S 63.4 (GPT-4o, as catalogued by AMB). Build 3,636 s on LoCoMo (Jev-Mem Table 2).
- **Comparable?** No; dominated in every third-party table.

### MemoryOS (BUPT + Tencent AI Lab; arXiv 2506.06326, 2025-06; repo BAI-LAB/MemoryOS)

- **Store.** Three tiers: short-term dialogue pages (FIFO), mid-term topic segments, long-term persona and knowledge; heat-based promotion between tiers. **Retrieve:** semantic retrieval over segments and pages plus persona.
- **Results.** Own paper: LoCoMo +49.11% F1 and +46.18% BLEU-1 over baselines with gpt-4o-mini; 4.9 LLM calls and 3,874 recalled tokens per response (A-Mem 13.0 calls) (Table 3). Third parties: 0.553 on LoCoMo (MAGMA/Jev-Mem tables, 32.7 s per query); LME-S 61.2 with GPT-4o (TiMem, via AMB).
- **Comparable?** No.

### Supermemory (Supermemory Inc.; report "LongMemEval-S", May 2026, supermemory.ai/research/longmembench; open-source components in the supermemory GitHub org, hosted API)

- **Store.** Sessions are split into semantic chunks; an LLM writes "atomic memories" that resolve references within each chunk, each with a documentDate and an eventDate; the source chunk stays attached as evidence.
- **Retrieve.** Hybrid search over memories; a matched memory brings its source chunk into the result; top 20 results go to the answerer ("Recall@20 with aggregation" is the retrieval setting, not a retrieval metric).
- **Updates.** Relations between memories: `updates` (contradiction or correction, recorded as a state change), `extends`, `derives`; history is kept.
- **Results (vendor).** LME-S 500 q, judge gpt-4o with LongMemEval's question-specific prompts: 81.6 (gpt-4o), 84.6 (gpt-5), 85.2 (gemini-3-pro). The May 2026 page adds a "97%" row for gpt-4o labelled "Recall@20 with aggregation". The helpers read it as a retrieval figure, not QA accuracy; the page is ambiguous. OmniMemEval rerun (cloud): LME-S 66.1, LoCoMo 73.5, BEAM-100K 0.660, BEAM-10M 0.525.
- **Caveats.** In the same table gpt-4o scores 12 points above gpt-5 on the same memory, which points to different system versions per row; the page does not say. No latency or cost numbers.
- **Comparable?** No; the 20 results with source chunks are far above our budget.

### Memobase (MemoDB; open source memodb-io/memobase)

- **Store.** A structured user profile (topic / sub-topic / content) plus an event timeline with fine-grained event gists. **Write:** chats are buffered per user and flushed in batches (at ~1,024 tokens or after idle time); since v0.0.40 a flush costs a fixed 3 LLM calls. **Read:** the profile goes into the system prompt; events are searched; "under 100 ms" online latency (README).
- **Results (vendor).** LoCoMo, Mem0's evaluation harness (forked), LLM-judge J, categories 1–4: **75.78** (v0.0.37; temporal 85.05), 70.91 (v0.0.32); other rows pasted from the Mem0 paper. Per-question predictions and judge outputs are committed in the repo.
- **Comparable?** No LongMemEval or BEAM numbers; a profile is not a retrieval index.

### LangMem (LangChain; 2025)

- **Store / read.** A library, not a service: memory tools an agent calls in the hot path (manage, search) and a background memory manager that extracts and consolidates memories into a LangGraph store with vector search.
- **Results.** Only third-party: LoCoMo J 58.10 with gpt-4o-mini, 127 memory tokens per query, search latency p50 18.0 s / p95 59.8 s (Mem0 paper, Table 2). No LongMemEval or BEAM numbers found.
- **Comparable?** No.

### Cognee (Topoteretes; open source)

- **Store / read.** Documents are "cognified" into a knowledge graph plus embeddings (in AMB's adapter: gpt-4o-mini extraction, bge-small-en-v1.5 embeddings, chunk search at query time).
- **Results.** Vectorize's AMB: LoCoMo 0.803 on **152 of 1,540** questions, with a gemini-3.1-pro-preview answerer and a gemini-2.5-flash-lite judge. OmniMemEval (self-hosted): LME-S 51.8, LoCoMo 83.5, BEAM-100K 0.593, BEAM-10M 0.560. Helper-sourced vendor post (2026-06-26): BEAM-100K 0.79 and 10M 0.67 with GPT-4-family models, retrieval tuned on the scored questions (self-flagged).
- **Comparable?** No.

### EverMemOS and Memora (2026)

- **EverMemOS** (Hu et al., 2026, "A Self-Organizing Memory Operating System for Structured Long-Horizon Reasoning"): an LLM agent consolidates episodes into MemCells (atomic facts) and MemScenes (episode summaries); agentic multi-round retrieval (BM25 + vector + exact match). LoCoMo 92.3 under its own protocol (gpt-4.1-mini answer and 7-step CoT judge); LME-S 83.0 (gpt-4.1-mini, gpt-4o-mini judge), as reported by SmartSearch. Primary paper arXiv 2601.02163: LoCoMo 93.05 (gpt-4.1-mini), and roughly 100× ingestion amplification, 9.42M tokens to ingest LoCoMo (helper-sourced). OmniMemEval rerun as "EverOS" (self-hosted): LME-S 80.4, LoCoMo 82.75, BEAM-100K 0.586, BEAM-10M 0.477.
- **Memora** (Xia et al., 2026): LLM-written abstract indices for routing over concrete memory values. LME-S 87.4, LoCoMo 86.3, same source.
- Memora is not verified against its primary paper.

### Emergence (Emergence AI; blog "SOTA on LongMemEval with RAG", 2025; code EmergenceAI/emergence_simple_fast)

- **Read path.** Turn-level matching, cross-encoder reranking, then whole sessions retrieved, ranked by the NDCG of their matched turns; chain-of-thought before answering. The "Simple Fast" variant skips reranking and runs two LLM calls (fact extraction over retrieved turns, then answer).
- **Results (vendor).** LME-S, GPT-4o-2024-08-06 answerer: EmergenceMem Internal **86.0** (5.65 s per item), Simple 82.4 (7.12 s), Simple Fast 79.0 (helper-sourced); their GPT-4o oracle run 82.4; full context 60–64.
- **Comparable?** No: whole sessions in context. It is one more data point that retrieval plus a good reader beats full context on S.

### Other LongMemEval-S claims, 2026 (helper-sourced unless noted)

- Backboard: 93.4 on s_cleaned with gpt-4.1; four judges spread 91.2–93.4. Its LoCoMo claim of 90.0 reruns at 22.4 in OmniMemEval (verified).
- ByteRover: 92.8 with Gemini 3.1 Pro and a Gemini 3 Flash judge.
- Caura: 92.2, falling to 90.2 under a stricter judge.
- arXiv 2609.38021: 479/500 with a Claude Opus reader, developed on the test set.
- MemOS: 89.2 in its own OmniMemEval harness, with 4.2k context tokens (verified).
- **Critique.** "Benchmark Theatre" (Dell Zhang, 2026-05-20, essays.bloo-mind.ai) makes the general case against these numbers.
- **Leaderboards.** LongMemEval has no official leaderboard. Third-party ones are jamjet.dev/benchmarks/engram-longmemeval, omegamax.co/benchmarks and agentmemorybenchmark.ai (Vectorize's). OmniMemEval's table (MemTensor's) is the only one that reruns systems under one harness.

### MemTrace (Long, Chen, Zeng, Wang, Guo, Tang; arXiv 2606.17328, 2026-06)

Not a memory system: a diagnostic benchmark that probes each fact by memory age, question type and evidence condition across 13 system configurations. Its headline, that evidence is retrievable far more often than it is used, is the reason we report QA conditional on evidence present. Nothing to run as a rival.

## Memory in production assistants and agent harnesses

No vendor of a consumer assistant publishes a recall, precision, latency or scale characterization of its memory. The only benchmark number for any of them is the LongMemEval authors' hand replay: ChatGPT (GPT-4o) scored 0.577 and Coze 0.330 on 97 questions with 3–6-session histories, against 0.918 for the same model reading the history offline (arXiv 2410.10813, Fig. 3a). Mem0's 2025 paper adds "OpenAI" memory at 52.9 J on LoCoMo, a run whose method is not described beyond the table (arXiv 2504.19413, Table 2).

| Product | Mechanism (vendor-disclosed unless marked) | Write / read time | User-editable | Published characterization |
|---|---|---|---|---|
| ChatGPT | Saved memories (editable) plus "reference chat history". Three system-prompt teardowns agree it is not retrieval: a regenerated ~10-paragraph profile plus a continuity log of the ~15–40 most recent conversations (user messages only), injected into every chat (Willison 2025-05-21, citing Rehberger; Khemani; Gupta; the latter two helper-sourced). Helper-sourced: "Dreaming" (2026-06-04) replaced it with one background-rewritten, editable summary and "2x more memory" (unit unstated) | summary written offline; injected whole at chat start | saved memories and (since Dreaming) the summary | capacity never published; not in the API; LongMemEval hand replay 0.577 (2024 version) |
| Claude (claude.ai) | Topic-organized memories saved as you chat, per project or global; separate "chat search" that does RAG over past chats as visible tool calls (helper-sourced: `conversation_search` with k 1–10 and `recent_chats`). Legacy version synthesized a summary every 24 h. The API's memory tool (`memory_20250818`) is a client-side file scratchpad whose view truncates at 16k characters (helper-sourced) | memories at write time; chat search at read time | yes, per topic | none found |
| Claude Code | `CLAUDE.md` files you write (loaded in full every session, skipped over 4 MiB); auto memory: a `MEMORY.md` index (first 200 lines or 25 KB loaded) plus topic files the model opens on demand with file tools | write: the agent edits files; read: index at start, files on demand | yes, plain Markdown | none |
| OpenAI Codex CLI | Two-phase background pipeline at session start: per-session extraction (raw memory + summary), then a consolidation agent that rewrites `MEMORY.md` / `memory_summary.md`. Inputs are ranked by usage count and recency, and memories unused for `max_unused_days` drop out (codex-rs/memories/README.md) | write offline, read injected at start | yes (files under `~/.codex/memories`) | none |
| OpenClaw | Markdown files: `USER.md` and `MEMORY.md` injected at start under a byte budget (truncated when over); dated daily notes indexed for `memory_search` (hybrid vector + keyword over SQLite); a "dreaming" sweep distills daily notes into `MEMORY.md` | both | yes | none |
| Gemini | "Personalization from past chats": Gemini learns from chat history when Memory and Keep Activity are on; answers can say whether past chats were used; not in Gems or Live | not disclosed | delete chats; correct in chat | none found |
| Letta (product) | Agent-edited memory in "MemFS", a git-backed memory filesystem; background "dreaming" subagents consolidate recent conversations after N steps or at context compaction, optionally reviewed by the agent | write in loop and offline | yes | Letta's LoCoMo 74.0 (file-system agent, gpt-4o-mini) |
| Mem0 cloud | Same pipeline as the SDK (v3: facts; semantic + BM25 + entity search) | extraction at write | via API | vendor benchmarks above; free tier 10k adds / 1k retrievals per month, Pro $249 for 500k / 50k |
| Zep cloud | Graphiti temporal graph | extraction at write | via API | "sub-200ms retrieval" (marketing); 1 credit per 350 bytes ingested, Flex $125 for 50k credits, Flex Plus $375 for 200k |
| Supermemory cloud | Atomic memories + source chunks, hybrid search | extraction at write | via API | "187ms median recall" (marketing); memory ingestion $5 per M tokens, search $5 per M queries |

| Microsoft Copilot (helper-sourced) | Saved and inferred memories stored as IPM.Contact items in a hidden Exchange mailbox folder (learn.microsoft.com, Copilot personalization memory) | write-time extraction | yes | none |
| Grok (helper-sourced) | Extracted memories plus "Referenced chats"; not offered in the EU or UK (TechCrunch, 2025-04-16) | not disclosed | yes | none |
| Perplexity (helper-sourced) | Retrieval over search history plus "Notes", i.e. extracted memories; 30-day undelete (Supermemory's teardown, supermemory.ai/blog/how-perplexity-memory-works) | both | yes | none |

Sources for this section: LongMemEval Fig. 3a (https://arxiv.org/abs/2410.10813); Willison, "ChatGPT's new memory" (https://simonwillison.net/2025/May/21/chatgpt-new-memory/); Khemani (https://www.shloked.com/writing/chatgpt-memory-bitter-lesson) and Gupta (https://manthanguptaa.in/posts/chatgpt_memory/), helper-sourced; Claude memory blog (https://claude.com/blog/memory); Copilot memory (https://learn.microsoft.com/en-us/microsoft-365/copilot/copilot-personalization-memory); Perplexity teardown (https://supermemory.ai/blog/how-perplexity-memory-works/); Claude help center (https://support.claude.com/en/articles/11817273); Claude Code memory docs (https://code.claude.com/docs/en/memory); Codex memories README (https://github.com/openai/codex/blob/main/codex-rs/memories/README.md); OpenClaw memory docs (https://github.com/openclaw/openclaw/blob/main/docs/concepts/memory.md); Gemini help (https://support.google.com/gemini/answer/16598469); Letta docs (https://docs.letta.com/guides/agents/architectures/sleeptime); pricing pages of Mem0 (https://mem0.ai/pricing), Zep (https://www.getzep.com/pricing) and Supermemory (https://supermemory.ai/pricing).

Cloud ingestion at list price, by our estimate (≈ 4 characters per token). Zep: LongMemEval-S (~230 MB of text) ≈ 660k credits ≈ $1,200; BEAM-100K plus 1M conversations 1–15 ≈ 195k credits ≈ $375. Supermemory: ≈ $285 and ≈ $85. Mem0: one add per message pair fits the $249 tier for all of LongMemEval-S, and the $19 tier for the BEAM subset. Self-hosting the open versions with gpt-6-luna costs about a quarter of that.

### How to compare with them

Four routes, from cheapest and cleanest to least controlled.

1. **Re-answer or re-judge published per-question outputs.** Hindsight's AMB result files contain, for every LongMemEval-S and BEAM question, the question id, the retrieved context, the answer and the judge verdict. Mem0's `memory-benchmarks/results/` contain generated answers and verdicts for LongMemEval, LoCoMo and BEAM-1M/10M, but not the retrieved memories. Memobase commits its LoCoMo predictions. With contexts, we can truncate to 16k characters and answer with gpt-6-luna, which fixes everything except the memory (≈ $1–2 per benchmark). With answers only, we can re-judge with our judges, which fixes the judge but not the answerer or budget (≈ $0.3). Caveat: the memory was built by the vendor, from the same transcript but with the vendor's LLM.
2. **Run the open SDK under our answerer and judge.** Mem0 OSS, Graphiti, Letta, Hindsight, Honcho, Mastra and MemoryOS are open source. Runners already exist: `mem0ai/memory-benchmarks` (LoCoMo, LongMemEval, BEAM; `--predict-only` stops after search, so the retrieved memories can be fed to our QA pipeline), `getzep/zep-papers` (LongMemEval and LoCoMo notebooks), `supermemoryai/memorybench` (Supermemory, Mem0 and Zep cloud on LoCoMo, LongMemEval and ConvoMem, answerer and judge swappable), and `vectorize-io/agent-memory-benchmark` (adapters for Hindsight, Mem0 local and cloud, Mastra OM, Supermemory, Cognee, BM25, hybrid search). Every multi-provider runner is maintained by one of the vendors. Cost is dominated by ingestion; see §What a fair comparison requires.
3. **Use the vendor's hosted API.** Mem0, Zep, Supermemory and Letta cloud expose memory through an API, so the same runners work against them. This adds rate limits, account pricing and opaque model versions. Results are not reproducible after the vendor updates its pipeline (e.g. Mem0 platform v3 vs the 2025 paper).
4. **Replay through a consumer product with memory enabled** (ChatGPT, Claude, Gemini and others; see above). The LongMemEval authors did this for ChatGPT and Coze by hand, on 97 questions with histories 10× shorter than S. It is infeasible at benchmark scale: no API exposes these memories, one account's memory contaminates every later question, replaying a 115k-token history per question means hundreds of sessions, and automated UI use conflicts with the vendors' terms. The answerer is the product's own model, and the context budget is unknown.

## What a fair comparison requires

OmniMemEval now shows what a shared harness does to vendor claims: they drop by 10–38 points. A number is comparable to ours only if five things match: the same questions (LongMemEval-S cleaned test split; BEAM tiers and conversations), the same answerer (gpt-6-luna), the same judge and prompt (gpt-5-mini with LongMemEval's per-type prompts; gpt-4.1-mini with BEAM's per-item rubric prompt), the same context budget (16k characters), and a memory built from the same transcript. Retrieval against gold evidence additionally needs the system to return pointers to source messages. Vendors vary all five at once, and the answerer alone moves LongMemEval-S by up to 10 points (Mastra: 84.2 with gpt-4o, 94.9 with gpt-5-mini; Hindsight: 89.0 → 91.4 swapping only the answerer). The context budget matters as much: rivals report 1.6k (Zep) to 43.6k (Hindsight) tokens against our ≈ 4k.

Cost estimates below are ours: gpt-6-luna at $0.10 / $0.50 per M tokens on Prime Inference, LongMemEval-S ≈ 57M history tokens (500 histories, almost no shared sessions), BEAM-100K ≈ 2M tokens (20 conversations), BEAM-1M ≈ 1M tokens per conversation. QA plus judging costs ≈ $0.5–1 per arm per benchmark, as in our ledger.

Ranked shortlist:

1. **Enter OmniMemEval as a backend (≈ $5 without BEAM-10M, ≈ $20–30 with it).** Its harness is public and already holds 14 backends under one answerer (gpt-4.1-mini) and one judge (gpt-4o-mini). Adding our memory as a backend puts us in that table on LME-S, LoCoMo, BEAM-100K and BEAM-10M, with context tokens reported (ours ≈ 4k, next to MemOS 4.2k and Mem0 0.9k). Costs: Jev passes are ≈ $0.6 on LME-S and ≈ $0.3 on BEAM-100K. BEAM-10M needs the block walk or ≈ $13 of flat scoring, plus ≈ $10 of notes. Answering and judging with their models is ≈ $3–4 across benchmarks. This covers Mem0, Zep, Letta, Hindsight and Supermemory at once. Caveat: their judge is gpt-4o-mini, not ours, so we also report our own judges on the same answers.
2. **Hindsight, re-answered from its published contexts (≈ $2, no ingestion).** Vectorize publishes every per-question context for its LongMemEval-S (500 q) and BEAM (100K–10M) runs, with question ids, in the AMB result files. Truncate each ranked context to 16k characters, answer with gpt-6-luna, judge with our judges. This fixes answerer, judge and budget, and leaves only the memory, built by Hindsight's own pipeline from the same transcript. Run two variants, facts only and facts with source chunks, because each memory carries a long raw excerpt. The same files give AMB's hybrid-search baseline (Qwen3-Embedding-0.6B + BM42, RRF), a stronger plain-RAG control than our BM25. Contexts quote source chunks with turn markers, so an approximate evidence recall may be computable; unverified.
3. **The BEAM authors' RAG and LIGHT, re-run under our answerer and judge (≈ $5–10).** Code is in the BEAM repo. RAG (bge-small, top-5 or top-15 turn pairs) costs nothing to build. LIGHT needs two extraction calls per turn plus one filter call per scratchpad chunk per question: ≈ 15k turns for BEAM-100K plus 1M conversations 1–15, ≈ 90M tokens on gpt-6-luna, or free with Qwen2.5-32B on the GPU day. It is the benchmark's own method, and its per-chunk yes/no filter over a condensed store is the nearest published cousin of our design.
4. **Zep / Graphiti (≈ $40–70).** Open-source Graphiti on a local Neo4j. It is the rival on update handling: bi-temporal edge invalidation against our typed supersession, on BEAM knowledge-update and contradiction questions and LongMemEval knowledge-update. Its facts link back to source episodes, so gold-evidence recall is computable. Ingestion is the cost: 6–8 LLM calls per message, ≈ 10–15k tokens per message by our estimate. That is ≈ $7 for BEAM-100K, ≈ $40 for five 1M conversations, and ≈ $300 for all of LongMemEval-S, so run a 100-question LongMemEval subset (≈ $30–60).
**Lower priority now: Mem0 OSS (≈ $10–25).** The most-cited baseline, but OmniMemEval and MemDelta have already rerun it independently. Its own runner (`mem0ai/memory-benchmarks`) covers LoCoMo, LongMemEval and BEAM, and `--predict-only` stops after search, so the retrieved memories can go through our QA pipeline. Two LLM calls per message pair, ≈ 5k tokens: ≈ $8 for BEAM-100K plus 1M conversations 1–15, ≈ $12 for a 100-question LongMemEval subset. Facts come without source pointers, so only QA is comparable. Its v3 platform answers are also published and can be re-judged for ≈ $0.3, but that fixes only the judge.

Not worth running ourselves now: Mastra OM (no retrieval, so a 16k-character cap changes the system; its LongMemEval claim is already strong evidence for write-time condensation), Letta (an agent loop whose score tracks the agent model), A-MEM / MemoryOS / LangMem (dominated in every third-party table), and the closed products (see §How to compare with them).

Things no rival run removes, to report next to any comparison: BEAM's temporal wording rubric, mislabeled update evidence, judge noise on abstention (`02-dmm-failure-analysis.md`), and LoCoMo's wrong gold answers.

## Sources

Benchmarks
- LongMemEval: Wu et al., ICLR 2025 — https://arxiv.org/abs/2410.10813 ; cleaned data https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned
- BEAM and LIGHT: Tavakoli et al., ICLR 2026 — https://arxiv.org/abs/2510.27246 ; code and judge model https://github.com/mohammadtavakoli78/BEAM (`src/llm.py`)
- LoCoMo: Maharana et al., ACL 2024 — https://arxiv.org/abs/2402.17753

Systems
- Hindsight — https://arxiv.org/abs/2512.12818 ; https://github.com/vectorize-io/hindsight ; BEAM post https://hindsight.vectorize.io/blog/2026/04/02/beam-sota
- Agent Memory Benchmark (Vectorize) — https://agentmemorybenchmark.ai ; https://github.com/vectorize-io/agent-memory-benchmark (`src/memory_bench/dataset/beam.py`, `longmemeval.py`; per-run files via `/api/results` and `/api/run-url`)
- Mastra Observational Memory — https://mastra.ai/research/observational-memory ; https://github.com/mastra-ai/mastra/tree/main/explorations/longmemeval
- Honcho — https://honcho.dev/evals/ ; https://github.com/plastic-labs/honcho
- Supermemory — https://supermemory.ai/research/longmembench/ ; https://github.com/supermemoryai/memorybench
- Zep / Graphiti — https://arxiv.org/abs/2501.13956 ; https://github.com/getzep/graphiti ; https://github.com/getzep/zep-papers ; rebuttal https://blog.getzep.com/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/
- Mem0 — https://arxiv.org/abs/2504.19413 ; https://github.com/mem0ai/mem0 ; https://github.com/mem0ai/memory-benchmarks
- Memobase — https://github.com/memodb-io/memobase/tree/main/docs/experiments/locomo-benchmark
- Letta / MemGPT — https://arxiv.org/abs/2310.08560 ; https://www.letta.com/blog/benchmarking-ai-agent-memory
- A-MEM — https://arxiv.org/abs/2502.12110
- MemoryOS — https://arxiv.org/abs/2506.06326 ; https://github.com/BAI-LAB/MemoryOS
- Jev-Mem — https://arxiv.org/abs/2609.23986 ; https://github.com/libingzheren/Jev-Mem
- MAGMA — https://arxiv.org/abs/2601.03236 ; https://github.com/FredJiang0324/MAGMA
- SmartSearch — https://arxiv.org/abs/2603.15599
- Chronos — https://arxiv.org/abs/2603.16862
- Emergence — https://www.emergence.ai/blog/sota-on-longmemeval-with-rag ; https://github.com/EmergenceAI/emergence_simple_fast
- EverMemOS, Memora — cited via SmartSearch (arXiv 2603.15599), primary papers not read
- TiMem (third-party LongMemEval table for Mem0, A-MEM, MemoryOS, MemOS; seen via AMB, not read directly) — https://arxiv.org/abs/2601.02845
- MemTrace — https://arxiv.org/abs/2606.17328
- Cognee — https://github.com/topoteretes/cognee (numbers via AMB only)

Same-harness reruns, label audits, disputes
- OmniMemEval results (MemTensor) — https://github.com/MemTensor/OmniMemEval/blob/main/docs/user_memory/results.md
- LoCoMo-Refined — https://github.com/mem-eval-suite/LoCoMo_refined
- Penfield LoCoMo audit (helper-sourced) — https://penfieldlabs.substack.com/p/we-audited-locomo-64-of-the-answer ; https://github.com/dial481/locomo-audit
- Mem0 CTO on Zep's numbers — https://github.com/getzep/zep-papers/issues/5
- Mem0 memory-benchmarks issue #30 — https://github.com/mem0ai/memory-benchmarks/issues/30
- Omi harness (helper-sourced) — https://github.com/BasedHardware/omi-memory-benchmarks
- MemDelta (helper-sourced) — https://arxiv.org/abs/2606.29914 ; LightMem reproduction (helper-sourced) — https://arxiv.org/abs/2607.29104
- EverMemOS (helper-sourced for ingestion cost) — https://arxiv.org/abs/2601.02163
- Honcho benchmark post (helper-sourced) — https://plasticlabs.ai/blog/research/Benchmarking-Honcho ; Mastra blog — https://mastra.ai/blog/observational-memory
- "Benchmark Theatre" (helper-sourced) — https://essays.bloo-mind.ai/posts/2026-05-20-mem-eval/
- jev-recall — https://github.com/samdotmak/jev-recall

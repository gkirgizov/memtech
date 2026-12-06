# Memory graph: intermediate benchmark (2026-10-03)

The best read path so far, benchmarked end to end on every question of two datasets against the flat filter, with the cost and latency of one question measured live. The read path is the soft path over the titles-only ledger: BM25 and a trained session screen over the sessions' thread titles propose blocks; block heads and then messages are judged by the filter; every thread with 3+ facts is judged and the best enter the context in full up to half of it; flagged standing rules fill a 2k slot; a question whose best score misses the gate gets one wider pass, then an empty context. Answerer and judge are the ones used throughout (BEAM: gpt-6-luna with BEAM's gpt-4.1-mini rubric judge; LoCoMo: gpt-4o-mini for both under Jev-Mem's prompts without the gold category). Contexts are 16k characters in every arm.

## Accuracy

BEAM-1M, 15 conversations, all 300 questions, paired with the flat filter (dev = conversations 1–5, held-out = 6–15):

| split | group | n | memory graph | flat filter | Δ [95% CI] |
|---|---|---|---|---|---|
| held-out | all | 200 | **0.693** | 0.684 | +0.008 [−0.039, +0.055] |
| held-out | single-fact types | 140 | 0.710 | 0.718 | −0.007 [−0.063, +0.051] |
| held-out | aggregation (event ordering, summarization) | 40 | 0.578 | 0.523 | +0.055 [−0.027, +0.139] |
| held-out | abstention | 20 | 0.800 | 0.775 | +0.025 |
| dev | all | 100 | 0.676 | 0.669 | +0.007 [−0.050, +0.063] |

Held-out by question type, where the two arms differ: instruction following 0.975 vs 0.829 (+0.146 [+0.004, +0.312]) and preference following 0.904 vs 0.754 (+0.150 [0.000, +0.333]) from the rules slot; summarization +0.064, event ordering +0.046, contradiction +0.056 from the threads; temporal reasoning 0.300 vs 0.475 (−0.175 [−0.325, −0.050]) because the gate leaves 15% of those questions with an empty context where the flat arm always fills; information extraction −0.132 and knowledge update −0.100 (both inside their intervals) where exact raw evidence matters and threads take half the context.

LoCoMo, 10 conversations, all 1,986 questions, clean protocol, paired:

| category | n | memory graph | flat filter | Δ [95% CI] |
|---|---|---|---|---|
| all | 1,986 | **0.684** | 0.668 | +0.016 [+0.000, +0.031] |
| single-hop | 841 | 0.816 | 0.819 | −0.003 |
| multi-hop | 282 | 0.628 | 0.661 | −0.033 [−0.065, −0.001] |
| temporal | 321 | 0.577 | 0.581 | −0.004 |
| open-domain | 96 | 0.510 | 0.529 | −0.019 |
| adversarial (unanswerable) | 446 | 0.585 | 0.482 | +0.103 [+0.054, +0.148] |

LoCoMo histories are small (≈ 30k characters, so a 16k context holds half of one) and the flat arm's context already carries 0.95–0.99 of the evidence; the graph's walk, tuned on 1M histories, carries 0.59–0.97 and still answers at parity on answerable categories, with the gain coming from empties on unanswerable questions. Below a few hundred thousand characters of history, reading everything is the right memory and the graph's economy is not needed.

## Cost and latency of one question

| component | at 1M tokens of history, measured | what it grows with |
|---|---|---|
| filter tokens scanned per query | 38k billed, 4 requests (flat scan 105–161k in 5–11 requests) | sessions (1.9k per 10 sessions with the topics item) and threads (≈ 200 per thread, thread count growing with slope ≈ 0.6 in blocks); blocks and messages are bounded by the walk |
| filter cost per query | $0.0016 at $0.042 per M tokens | same |
| recall wall time, live and uncached | median 1.7 s (1.6–3.1 s) | the number of sequential levels, not the history |
| answer + judge per question | BEAM $0.003 (gpt-6-luna, gpt-4.1-mini); LoCoMo $0.0006 (gpt-4o-mini); 5–10 s | fixed by the 16k context |
| storage per block of 10 messages | ≈ $0.001 writer (5k tokens in, 0.6k out, flash-lite) + ≈ $0.0003 filter judgement | linear in the stream, independent of the store |
| storage per 1M-token history | ≈ $0.10; amortized over the benchmark's 20 questions ≈ $0.005 per question | |

Memory recall is therefore about $0.002 and 2 seconds per question at 1M, a third of the flat filter's tokens; the answerer costs more than the memory. Latency is not the saving: the flat scan's requests run in parallel and finish in a similar time; the saving is tokens and, at scale, the growth law.

## Does it pay off

Against the flat filter: the same accuracy on 2,286 paired questions (+0.008 and +0.016, both intervals touching zero) at 0.3× the filter tokens, with a clear gain on standing instructions and preferences (+0.15) and on aggregation (+0.055, not significant at n = 40) and a clear loss on temporal reasoning (−0.175) that has one known cause (the gate's empties). Against full context: a 1M-token history fed to the answerer costs $0.1–0.5 per question, takes tens of seconds and degrades the model; the graph reads 38k filter tokens and gives the answerer 16k characters. Against BM25 retrieval at the same context size: +0.05–0.06 accuracy on BEAM-1M dev (0.629 earlier) for $0.002 more per question. It pays off above a few hundred thousand characters of history and does not below.

## Could it serve as a chat agent's memory

Yes, as a design with known holes. Writes cost a tenth of a cent per ten messages and do not grow with the store; reads cost $0.002 and 2 s at 1M and the two terms that still grow (sessions, threads) are bounded by the topics item and the thread cap, so a 10M history projects to ≈ 65k filter tokens per question (≈ $0.003, 0.04× of a flat scan). What is missing: a self-hosted filter (the whole path runs on a $0.042-per-million API; Kev at 4B is the local candidate), the gate's abstention behaviour on time questions, the utility model that would let threads and messages compete in the context by expected answer value instead of a fixed half, and evidence beyond two benchmarks of synthetic and semi-synthetic dialogue.

## Spend

Benchmark runs today: OpenRouter $2.12 (LoCoMo writer, session items, live scoring of 1,986 graph rows, LoCoMo QA, probes), Prime $1.68 (BEAM QA, 606 answers). Track total $42.13 of $100.

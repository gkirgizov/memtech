# Memory graph v1: design, offline verdicts, test plan

A memory is a growing graph with two layers. The **index** holds short items the filter scores: message openings grouped into blocks and sessions, topic threads with dated facts, flagged standing rules. The **store** holds the full messages the answerer reads. Writes append to both and attach each new block to the topics it continues. Recall runs several walks in parallel over the index, scores only what they reach, and fills one context by calibrated probability. Package: `src/memtech/memgraph/` (store, build, walk, evaluate, attach). Everything below runs on CPU against the Jev API; the arrays sit behind one namespace so the same code can move to the device the filter runs on.

## What the evidence fixes

- **The filter is the index.** One calibrated Noul per item beats BM25, dense and cross-encoder controls on four benchmarks. The graph changes *which* items get scored, never *how*.
- **Items are raw openings, not summaries.** Block heads (150 characters × 10 messages) out-rank LLM gists and keyword lists (AUROC 0.80 vs 0.77 vs 0.72); session items are 60-character openings. Zero build cost, no fidelity loss.
- **Two kinds of questions need two paths.** Single-fact evidence sits in a quarter of the blocks and one session in ten: walk to it. Aggregation evidence spans most of the history and no ranking reaches it at 16k: condense it at write time (thread ledger, +0.08 accuracy).
- **Topics need the store to attach them.** With the writer deciding attachment by reusing a title, threads grow linearly with blocks (slope 1.00; 68% hold one fact). In the five conversations where it did reuse, the slope was 0.70–0.83. Hubs form only if the index proposes them.
- **Rules are a slot, not a search result.** Standing instructions share no words with the questions they govern; an always-on 2k slot of write-time-flagged rules lifts their coverage 0.21 → 0.61 and costs other types ≤ 0.015.
- **Depth comes from scores, not question words.** The count regressor and the trained reranker were benchmark artifacts. Thresholds on calibrated P decide how far a walk goes.
- **Gate on the top score.** Nothing above 0.3 → empty context; abstention questions get an empty context half the time at 0.6% false empties.

## The graph

| node | item the filter scores | payload | edges |
|---|---|---|---|
| message | the user text (with date) | text, assistant reply, date, position | ← block |
| block (10 messages of one session) | openings, 150 chars each | — | ← session, → messages |
| session | openings, 60 chars each | — | → blocks |
| thread (topic) | title + first and latest dated facts, ≤ 1,500 chars | all facts, each with the block it came from | → blocks (provenance) |
| rule | a message flagged at write time, P(rule) | — | a flag on the message |

**Write path** (`attach.py`, per new block, online). The lexical index proposes up to 20 candidate threads (BM25 over thread text with the block as query) plus the threads the previous block continued. The filter rates each candidate against the block's heads: *does this stretch continue this thread?* Candidates above 0.5 (at most 5) are attached. The writer sees only those threads, with their latest facts, and the other candidates' titles; it appends `title || dated fact` lines and opens a new thread only for a topic no candidate covers. Cost per block is bounded by the candidate count, not by the number of threads. Attachment favours threads that already have text to match, which is the preferential-attachment bias.

**Read path** (`walk.py`). Three feeders run concurrently and each proposes blocks:
- *temporal*: the trained session screen (filter P over session items + BM25 session evidence, fit on BEAM dev) opens the top 20% of sessions → their blocks;
- *threads*: filter P over thread items (title, first and latest facts) → the provenance blocks of the top 5 threads;
- *lexical*: BM25 top-20 messages → their blocks, and the messages themselves.

Candidate blocks are scored by their heads; blocks above 0.5, at least 4, open; their messages plus the lexical hits are scored. Context = rules slot (2k) + threads with P ≥ 0.5 in full (≤ half the budget) + messages by P. Nothing above the gate → empty. Defaults were chosen on BEAM-1M dev single-fact coverage.

## Why it can scale

Filter tokens per query at 1M, by term: sessions 10 × 1.35k ≈ 13k (grows with the number of sessions); threads 20–60 × 330 ≈ 7–20k (grows with threads, today linearly); lexical 0 (inverted index); blocks ≤ 10 × 354 ≈ 3.5k and messages 60–110 × 186 ≈ 11–20k (both bounded by the walk, not the history). The lexical-then-walk path is therefore **constant in history size** and already gives flat coverage on held-out (below). The temporal and thread feeders are the linear terms; they are optional and their value is measured per feeder. Making them sublinear is v2: hubs above threads (bounded top level, threads under them) and a lexical or dense candidate stage above sessions, both of which the graph accommodates as one more level.

## Backend

Torch tensors hold every numeric structure (node ids as rows, kinds, dates, CSR edges, later token buffers and BM25 postings); text stays on the host. One device argument moves the index between CPU and CUDA; nothing else branches. The survey (`docs/graph-backends.md`, 83 sources) found no GPU graph framework that fits: cuGraph, cugraph-pyg, cuVS and cuDF are Linux-only and none offers cheap appends from Python; GraphBLAS has incremental updates but its CUDA backend is a draft; the research dynamic GPU graph stores have no Python bindings. Torch is the one library that runs on every target, will host the scorer, and covers the walk's ops (range gather, scatter-add, top-k, stable sort) without shims. v1 keeps the integer ops behind a 60-line adapter (`arrays.py`) with a numpy fallback, so the `dmm` dependency group stays light; edges are append-only lists with a CSR view rebuilt lazily, which is enough at 10^5 nodes.

The GPU port, when the scorer runs locally: items pre-tokenized into a flat token buffer with offsets, gathered and padded per level into the scorer's batch on the same device; lexical scoring as lazy BM25 in torch over append-only postings (bm25s cannot absorb new documents; no maintained GPU BM25 exists); any dense top level as an exact matrix-vector product plus top-k up to about 10^4 nodes, FAISS beyond. Each walk level costs one device-to-host sync for its data-dependent child counts. Constraints the survey measured: Apple MPS is not a target (a frontier expansion took 60 µs on CPU and 2.7 ms on MPS, and MPS lacks sparse kernels), ranking must use a stable sort because top-k does not fix tie order, tests must tolerate float32 drift between devices, and at ≤ 10^5 messages the GPU buys co-location rather than speed.

## Offline verdicts (BEAM-1M, cached scores, 16k context; coverage = evidence messages in context; tokens estimated by one estimator for all arms; all arms include the rules slot)

| set | config | coverage 16k (Δ vs flat, 95% CI) | coverage 32k | blocks opened | tokens (× flat) |
|---|---|---|---|---|---|
| held-out single-fact (140) | flat | 0.584 | 0.716 | — | 105k |
| | temporal + lexical | **0.636 (+0.052 [+0.018, +0.086])** | 0.743 (+0.027 n.s.) | 6.9 | 35k (0.34×) |
| | lexical only (BM25-20 → blocks → messages) | 0.599 (+0.015 n.s.) | 0.693 (−0.023 n.s.) | 5.5 | 13k (0.13×) |
| | lexical only, BM25-50 | 0.609 (+0.024 n.s.) | 0.721 (+0.006) | 7.3 | 25k (0.24×) |
| | temporal only | 0.606 (+0.022 n.s.) | 0.650 (−0.065) | 5.7 | 29k (0.27×) |
| dev single-fact (69) | flat | 0.633 | 0.728 | — | 161k |
| | temporal + lexical | 0.630 (−0.002 n.s.) | 0.762 (+0.034 n.s.) | 5.6 | 38k (0.23×) |
| | lexical only | 0.588 (−0.045 [−0.110, +0.011]) | 0.701 (−0.026) | 4.7 | 18k (0.11×) |
| aggregation (dev 20 / held-out 39) | any raw arm | 0.02–0.05 | 0.05–0.08 | | |
| | topic + lexical, evidence blocks reached by shown threads | +0.26 / +0.35 over flat | | 12–24 | 0.32× / 0.50× |

The walk restricts candidates and so removes the crowding that fills a flat 16k context with confident non-evidence: on held-out it gains coverage at a third of the tokens. Thread scores exist for aggregation questions only, so the topic feeder is unmeasured on single-fact questions (209 questions, ≈ $0.09 to score).

## Test plan (online; each step has a keep rule; ≈ $3.3 total)

| # | experiment | cost | keep if | command |
|---|---|---|---|---|
| 1 | Topic feeder on single-fact questions: thread scores for the 209 questions, then `compare` with `topic+lexical` and `all` | $0.09 (OpenRouter) | topic+lexical ≥ temporal+lexical − 0.02 at fewer tokens, or all ≥ temporal+lexical + 0.02 | `ledger score beam-1m:15 --all-types …` |
| 2 | Store-enforced attachment on c1, c6, c13 (one linear, one hub-forming, one large conversation): growth slope, one-fact share, provenance coverage; thread scores for their 60 questions on the new ledger | $0.15 + $0.04 | slope ≤ 0.8 and provenance ≥ old − 0.03; then all 15 conversations ($0.7) | `attach build beam-1m:15 --only c1 c6 c13`; `topics growth --ledger ledger2`; `compare --ledger ledger2 --live` |
| 3 | QA confirmation on held-out (200 questions): graph `temporal+lexical` (rows built) vs flat, 16k, gpt-6-luna + BEAM's rubric judge | ≈ $2.5 (Prime; wallet $3.8) | graph ≥ flat − 2 points at ≤ 0.35× tokens; single-fact expected + | `prime eval run @ configs/dmm/qa.toml` on `results/dmm/qa/beam-1m:15-graph-temporal+lexical--b16000.jsonl` and the flat rows |
| 4 | LoCoMo transfer of the read path (300 questions; block heads and walk messages scored live, cached for later) | ≈ $0.2 | coverage within 0.03 of flat at ≤ 0.3× tokens | `evaluate compare --variant locomo --live --limit 300` |

After 1–4: BEAM-10M with the lexical path only (its cost does not grow, so 3 conversations cost ≈ $0.05 plus a flat reference on one conversation ≈ $1.3), then hubs (v2 write path) if step 2 shows attachment alone does not bend the growth curve.

## Status after steps 1–2 (2026-10-01)

Graph shape is measured per experiment (`memgraph.stats`: size, hubs, degree distributions, block-projection connectivity, small-world factor, growth slope). Step 1: the topic feeder adds nothing for single-fact questions (no raw coverage, no answer-key fidelity), while threads add fidelity on aggregation questions (0.60 vs 0.50); the number of threads clearing 0.5 (median 1 vs 6) now sets the thread budget share, and a walk under the gate widens once before returning empty (held-out single-fact 0.647 vs flat 0.584 at 0.34× tokens). Step 2: store-enforced attachment bends thread growth (slopes 1.24/0.70/1.42 → 0.69/0.49/0.56 on c1/c6/c13, c1 from 15 components to 1) but the writer, shown only attached threads, writes 25–33% fewer facts on hub-forming conversations and their threads carry less answer content; extraction and attachment will be separated (the writer extracts every fact, the store attaches each). Spend for both steps $0.50.

**Components measured alone (later on 2026-10-01).** Thread items are weak routers in every shape (AUROC 0.68–0.73 vs 0.80–0.85 for block heads); they stay as condensed context. A theme level grouped from thread titles (13.7 per conversation, bounded) routes as well at 1.1k tokens per query; opening only the threads under the top 3–5 themes cuts the thread scan by 55–75% with no change on single-fact questions and an insignificant loss on aggregation. The component map is `docs/components.md`.

## Plan v4 (2026-10-02): soften, calibrate, re-base, then learn

Gaps seen so far: the session scan is the last read-cost term growing with history; aggregation questions depend on condensation and the budget it is admitted under; probabilities above the message level are uncalibrated (thread and theme P so low that thresholds open nothing); hard caps remain in the read path; every held-out thread/theme number was measured on the broken v1 structure; structure versus accuracy is unmeasured; attach-after-extraction under-attaches.

| # | experiment | expectation | cost |
|---|---|---|---|
| 1 | Soft read path: every cap becomes confidence-weighted allocation under one token budget | single-fact parity at ≤ 0.3× tokens; the path becomes one function of probabilities and a budget | $0 |
| 2 | Per-level calibration (isotonic on c1–c5, ECE on held-out) and a cross-level consistency check | thread/theme P under-confident; thresholds usable again; +0.02–0.05 from soft allocation | $0 |
| 3 | Titles-only writer on c6–c15 | c11–c15 provenance ~1.0; thread-feeder coverage there ≥ 0.6; held-out structure re-based | $0.85 |
| 4 | Batch structure search over the titles-only facts at 50–400 threads per conversation, scored at equal budget and on aggregation fidelity | a knee; the winner's assignments label the attacher | $0.4 |
| 5 | Bounded session item and a BM25-first session cascade | AUROC 0.90 → ~0.85 at 20 openings; per-session cost constant | $0.1 |
| 6 | Soft themes on single-fact after calibration | partial recovery; themes serve aggregation | $0 |
| 7 | QA confirmation, graph vs flat, BEAM held-out and LoCoMo | single-fact parity, aggregation +0.05–0.10 | ≈ $6 |
| 8 | End-to-end contrastive structure learning (hard tree divisions, soft sibling allocation), LoCoMo + LongMemEval pairs, BEAM test | needs 2 and 4 and a trainable scorer | GPU day |

**The soft system, defined once: the Model for Memory-Calibrated Decisions (MMCD).** Every node carries p(n) from the filter over its item, a scoring cost and a reading cost. Scanning opens a node's children when p(n) × expected value per scoring token ≥ λ; the context admits a node when p(n) per reading token ≥ μ; widening lowers λ until the best p clears the gate or the budget is spent. Calibration: per-level isotonic fits on dev labels with held-out ECE; a cross-level check that p(parent) ≥ max p(child) and ≈ 1 − Π(1 − p(child)), corrected per level where it fails; λ and μ from the knee of the dev coverage-versus-tokens curve, confirmed on held-out. The same definition is the later training objective: expected coverage under budget with softmax allocation over log p minus cost per sibling set, a learned temperature per level.

## Plan v5 (2026-10-03): repairs that must not regress the gains

Three case-by-case analyses of the benchmark's losses (`docs/analyses/loss-*.md`; 90 cases, 16 losses, 10 wins read in full) find six causes. By losses explained: the gate emptying an answerable question's context (4, plus 15% of temporal contexts); judge inconsistency on equivalent answers (4); the walk never scoring the evidence (2–3: session not opened, no thread and no BM25 hit; a different turn of the same date); the rules slot (3: a preference stated inside a question kept as a rule and never revised; a date-format rule inducing an ambiguous date; a rule carrying the session date); thread paraphrase (2: a hedge flattened into an assertion, a goal statement never written). Budget displacement by threads and rules, my prior hypothesis for information extraction, explains none of its losses. Each repair below names the metric that must hold.

| # | repair | cases | test | must hold | ≈ $ |
|---|---|---|---|---|---|
| 1 | Judge floor first: majority-of-3 judging of the 26 decisive cases | measurement | re-judge | — | 0.1 |
| 2 | Gate fallback: after widening, fill with the best candidates whenever BM25 has a hit or any candidate scores ≥ 0.15; empty only when both signals are near zero | 4 | offline empties by type on BEAM and LoCoMo; QA on temporal, knowledge update, extraction, abstention held-out (80 q) and LoCoMo adversarial (446 q) | abstention accuracy (0.80) and LoCoMo adversarial (+0.103) within −0.03 | 0.55 |
| 3 | Rules hygiene at write time: the classifier excludes preferences embedded in questions and requires an explicit standing instruction; a later same-session message that revises a rule retires it (one filter question per rule) | 3 | offline rules-slot coverage of instruction and preference evidence; QA on instruction, preference, knowledge update held-out (60 q) | instruction 0.975, preference 0.904 within −0.03 | 0.25 |
| 4 | Unambiguous dates in the answer prompt (month names) | 1–2 | QA temporal held-out (20 q) | nothing else touched | 0.05 |
| 5 | Walk funnel: BM25 top-50 and 30% of sessions at equal tokens; segment items as the thread index (segments already scored for all 15 conversations) | 2–3 | offline coverage at matched tokens; then QA on extraction and temporal | tokens ≤ 0.4× flat; aggregation unchanged | 0.1 |
| 6 | Thread writer fidelity: keep qualifiers and hedges, keep the message's own dates, write goal statements as facts | 2 | rebuild c1–c5, fidelity and aggregation QA | aggregation 0.578 within −0.03 | 0.6 |
| 7 | Order-aware block choice for "first / initial" questions | 1 | offline | — | 0 |

Order: 1 before anything (it sets the floor of what any repair can show), then 2 and 3 in parallel, 4 with 2's QA, 5 offline, 6 last.

## Not in v1

Hubs above threads and thread splitting (a thread of 212 facts exists); supersession edges (typed probes were unreliable on BEAM); a dense or ANN top level; token-tensor items and the device port; notes v2 as message payload (a proven +0.02–0.07 that composes with everything here and is left out only to keep the first comparison clean).

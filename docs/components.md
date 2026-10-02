# Component map

The experimental surface of the memory graph: every component we can intervene on, its parameters, the default, what measured it, and the commit the measurement ran at. One row per component; results trace through `run_id` to `results/runs.jsonl` (which carries the repo SHA) and to `docs/leaderboard.md`. Updated with every experiment; the git history of this file is the version trail.

Status: **kept** (measured, in the default path), **off** (measured, not in the default path), **open** (built or designed, not yet measured), **killed** (measured, dropped).

## Index items (what the filter scores)

| component | parameters | default | measured by | result | commit | status |
|---|---|---|---|---|---|---|
| message item | text cap 6,000 chars; date header | as is | flat passes on 4 benchmarks | beats BM25/dense/cross-encoder; R@5 0.875 LME, 0.773 LoCoMo | fb25cce | kept |
| block item | heads 150 chars × block 10 | heads | gists vs keywords vs heads vs concat (dmm-d7/d8) | AUROC 0.80 vs 0.77 vs 0.72; concat 0.76 at 2.4× tokens | 1937567 | kept |
| session item | openings 60 chars/message | openings + trained screen | screen fit/eval, LoCoMo transfer | AUROC 0.90 held-out, 0.91 LoCoMo | fb25cce | kept |
| thread item | title + first/latest facts ≤ 1,500 chars; shapes title / headtail / full | headtail | `memgraph.items threads` (dmm-g1-items) | weak router in every shape: AUROC 0.68 / 0.72 / 0.73 (title / headtail / full), evidence blocks under top-5 0.56 / 0.63 / 0.65, at 2k / 9k / 17k tokens per query; block heads reach 0.80–0.85 | b759f26 | kept as context, off as router |
| theme item (level above threads) | ≤ 20 themes per conversation from grouped titles; item = name + member titles ≤ 600 chars | — | `memgraph.items themes` (dmm-g1-items) | 13.7 themes per conversation; AUROC 0.71 (0.66 on aggregation, above any thread shape) at 1.1k tokens per query; top-3 themes hold 26% of threads and reach 0.69 / 0.54 of single-fact / aggregation evidence blocks | b759f26 | open: cascade measured below; themes still built in one batch, not at write time |
| theme facets (domain / entity / activity; question-inferred; question-derived oracle) | one LLM grouping per facet per conversation; union of top-3 themes per facet | — | `memgraph.items themes --facets … --eval-half` (dmm-g1-facets), two folds, c1–c10 then c11–c15 | no facet beats the equal-budget thread scan: generic/inferred/oracle open ~30% of threads at −3 to −8 points of evidence-block coverage; domain/activity open 57–66% (large themes); union of six facets opens 86–92%; facets are not orthogonal (NMI 0.4–0.7, lowest domain×oracle 0.25–0.37); held-out c11–c15 is hard for every router (0.3–0.5) | 2349d3e | killed as routing; theme level stays a cost lever only |
| soft allocation over themes | share of each theme's threads opened ∝ its P (largest threads first); normalized to a budget | — (hard top-3 in the cascade arm) | scratch soft.py over cached theme scores, 268 q | at matched budget soft beats top-3 by +0.02–0.09 (generic: single-fact 0.713 vs 0.689 at 29%, aggregation 0.630 vs 0.543); reaches parity with the full thread scan on aggregation (0.67 vs 0.67) and trails it on single-fact (0.67–0.71 vs 0.72–0.75); thresholds on raw theme P fail (P ≥ 0.5 opens ~nothing: theme scores are low) | pending | open: make soft allocation the cascade default; calibrate theme P |
| soft read path (`soft.py`) | one scan budget split by level shares; candidates open by p per scoring token; threads scanned ∝ theme p; context by p; widening doubles the budget once | soft-raw = default arm | evaluate compare `soft*` (plan v4 step 1) | held-out single-fact 0.621 vs flat 0.584 (+0.037 [+0.007, +0.068]) at 0.34× tokens with threads in; dev aggregation fidelity +0.079 [+0.003, +0.153]; with the titles ledger on held-out 0.629 (+0.045 [+0.017, +0.077]) at 0.33× | pending | kept (raw admission) |
| per-level calibration (`calib.py`) | isotonic per level on c1–c5; gate mapped per level; thread value = evidence blocks per hit (1.3) | scan allocation and gate | plan v4 step 2 | held-out ECE message 0.137 → 0.004, block 0.201 → 0.020, thread 0.060 → 0.038, theme 0.117 → 0.077, session 0.149 → 0.087; parents understate children's union (block 0.23 vs 0.59, session 0.34 vs 0.79). Calibrated cross-level *admission* fails: message p compresses to the 0.6% gold base rate and threads crowd messages out (single-fact coverage 0.29–0.39, fidelity −0.07); a per-char order fills with short messages (−0.2). Admission needs a utility model, not probabilities alone | pending | kept for scan and gate; open for admission |
| bounded session item (first 20 openings) | `--gran shead20` | — | screen fit/eval held-out (step 5) | AUROC 0.832 vs 0.897; recall at 20% of sessions 0.64 vs 0.80 | pending | killed |
| BM25-first session cascade | filter scores only the top share of sessions by BM25 evidence | — | screen `--lexical-first` held-out | 50%: AUROC 0.871, recall at 20% 0.78 vs 0.80; 30%: 0.876 / 0.72 | pending | kept: halves the session scan at −0.02 |
| batch regrouping of titles-only threads (`regroup.py`) | LLM merges titles into ≤ K groups | — | step 4 on c1–c5, K 25/50/100 (the model returned 10–31 groups regardless of K) | single-fact unchanged; aggregation threads-in-context 0.36 → 0.08–0.20, fidelity −0.04..0: coarser threads lose at equal budget; the titles-only granularity (~65 threads per 1M conversation) beats both the free writer (~300) and merged (~15) | pending | killed as coarse merge; granularity search needs a K-respecting grouper |
| titles-only writer on c6–c15 | — | the ledger for held-out | step 3 ($0.84) | facts 12,571 vs 8,178; threads 595 vs 2,434; provenance 0.98 / 0.99 vs 0.80 / 0.74; c11–c15 giant share ≥ 0.97, slopes 0.54–0.91. Threads-in-context on held-out falls (0.75 → 0.66) because hubs are bigger and the 1,500-char head-and-tail item under-scores them: 5–6 threads scored vs 10–16 | pending | kept; thread item must adapt to hub size |
| multi-index (`multi.py`) | the same facts indexed as merged groups (~14/conv), threads (~37 scored/conv) and hub segments of 10 facts (~117/conv), scored in one or two batched requests | — | c1–c5 on the titles ledger, coverage at equal blocks opened | pooled by P beats every single level on single-fact (0.711 / 0.832 / 0.908 at 10 / 20 / 40 blocks vs best level 0.674 / 0.817 / 0.887); on aggregation groups win alone (0.581 / 0.641 / 0.702) and a yield-weighted pooled rule (confident items ranked by blocks cited) reaches 0.737 / 0.767 / 0.807. Costs 58k tokens per query (segments 27k) in 1.8 requests, 0.8 s | pending | open: the pooling rule must weigh item yield, by question shape |
| theme cascade v2 (themes choose threads to score, scores choose threads to open) | scan share ×1 / ×2 | — | simulation on cached scores, 268 q | equal to opening by size at ×1; +0.015 single-fact and +0.003 aggregation at ×2 (34–65% of threads scored); full scan still +0.035 ahead on single-fact | pending | killed: the per-case misses (docs/analyses/theme-misses.md) do not add up in aggregate |
| session item from the ledger: topics (thread titles the session feeds) / facts | `--gran stopics` / `sfacts` | openings | screen fit/eval held-out; soft path end to end | AUROC 0.844 / 0.863 vs 0.897 at 1.9k / 12.2k vs 14.3k tokens per query; end to end on held-out single-fact: topics 0.609 vs openings 0.629 (flat 0.584), fidelity 0.869 vs 0.903 | pending | open: topics item is 7× cheaper at −0.02 coverage; the sublinear candidate for the session level |
| batched attachment judge (blind mode) | one request per block carrying every fact × candidate pair, block heads as state | — | c1, blind, batched vs per fact | same facts (837); 11× fewer requests at equal tokens (583k vs ~480k per conversation); but less attachment (182 threads vs 157, one-fact share 0.60 vs 0.42): the judge is more conservative with the block as state than with the fact | pending | killed for the a-posteriori attacher; the per-block judge of the titles writer is already batched |
| Jev request packing | max 256 questions / 80k chars per request | 80k chars | probes | 180k chars (300 questions, 65k tokens) pass, 220k fail (`max_tokens_exceeded`); 150k packing changes scores by a mean 0.007 (p95 0.03, top-20 overlap 0.89 = call-to-call noise) and cuts a 1M flat scan from 11 to 5 requests; latency is flat in question count (0.48 s at 10, 0.70 s at 150) | pending | kept: raise the scan cap to 150k chars |
| theme cascade in the thread feeder | open the threads under the top-k themes only | k off (arms k 3, 5) | evaluate compare `all-themes3/5` | threads scored 44 → 12 / 19 (held-out); single-fact unchanged; aggregation threads-in-context 0.375 → 0.290 / 0.364, fidelity 0.603 → 0.599 / 0.588 (n.s.); tokens 0.52× → 0.45× / 0.47× | pending commit | open: default once themes are assigned incrementally |
| exchange notes as items | notes v2 per message | off | dmm-d8 compare | +0.065 top-10 (dev) | 6b16d26 | off |

## Filter questions

| component | parameters | default | measured by | result | commit | status |
|---|---|---|---|---|---|---|
| relevance Noul | "contains information needed to answer" | all levels | every pass | calibrated, ECE 0.02–0.05 | fb25cce | kept |
| thread topic-match Noul | "is the question about this thread's topic" | — | `memgraph.items threads` (dmm-g1-items) | +0.03 AUROC on single-fact over the relevance question (0.72 vs 0.69 headtail), none on aggregation | b759f26 | open |
| rule flag (write time) | "lasting instruction or preference" | τ 0.5 | rules eval, LME preferences | AUROC 0.83–0.87; weak (0.65) on implicit preferences | 1937567 | kept |
| attachment Noul (write time) | "does this stretch continue this thread" | τ 0.5, ≤ 5 attached | attach build c1/c6/c13 | bends growth, fewer facts written | fcb7a96 | open |
| supersession / contradiction probes | Choice, pairwise, conflict | — | current.py on BEAM | AUROC 0.61–0.78 | 6b16d26 | killed |
| need (query-free) | frozen H4 | — | need.py | AUROC ~0.5 | 02 report | killed |

## Read path (feeders, walk, context)

| component | parameters | default | measured by | result | commit | status |
|---|---|---|---|---|---|---|
| lexical feeder | BM25 top-k messages → blocks | k 20 | evaluate compare, sweep | alone: 0.599 vs flat 0.584 held-out at 0.13× tokens | b6ca78f | kept |
| temporal feeder | trained screen opens share of sessions | 0.2 | sweep | with lexical: 0.647 at 0.34× | e85749b | kept |
| thread feeder, routing half | top-k threads' provenance blocks → candidates | k 5 | step 1 (dmm-g1-threads-single) | no raw/fidelity gain on single-fact | fcb7a96 | off (to drop) |
| thread feeder, context half | threads ≥ τ in full; share per relevant thread | τ 0.5, 0.1 each, ≤ 0.5 | step 1; adaptive vs fixed | +0.10 fidelity on aggregation; adaptive +0.01 raw single-fact | e85749b | kept |
| block expansion | P ≥ τ, at least k | τ 0.5, k 4 | sweep | k 4–12 within noise | b6ca78f | kept |
| widen before abstain | factor on sessions/lexical/k | 2.5 | compare with/without | empties 0.02 → 0.01; +0.011 coverage; fidelity restored | e85749b | kept |
| gate | top message P < 0.3 → empty | 0.3 | offline threshold (dmm-d7) | abstention empty 50%, false empty 0.6% | 6b16d26 | kept |
| rules slot | always-on, 2k chars | 2k | rules eval | IF/PF coverage 0.21 → 0.61; others −0.015 | 1937567 | kept |
| budget | context chars | 16k | budget sweep | plateau at 32k on 100K | 1937567 | kept |
| reranker (trained need) | LR over portable features | — | rerank.py | +0.005 held-out, −0.015 LoCoMo | fb25cce | killed |
| count regressor | from question words | — | stage-2 | template detector | 1937567 | killed |
| second pass, diversity rules, adaptive size | — | — | plan v2 | no gain | 6b16d26 | killed |

## Write path (storage)

| component | parameters | default | measured by | result | commit | status |
|---|---|---|---|---|---|---|
| thread writer (free listing) | writer sees all titles | ledger v1 | topics growth | slope 1.00, 68% one-fact threads | 6a6a98b | off |
| store-enforced attachment | BM25 top-20 candidates + previous; Noul τ 0.5; writer sees attached + candidates | ledger2 | step 2 on c1/c6/c13; replay with raw replies | slope 0.56 median, c1 one component. The fact deficit was the parser: the writer imitated the listing format (`title: fact || date`) and such lines were dropped (c13 73/154 blocks empty, c6 half the facts); fixed in 2349d3e, rerun on c1–c5 pending | 2349d3e | open |
| writer modes (attachment bias test) | free (all titles listed) / enforced (attached threads with facts + candidate titles) / titles only / blind + attach each fact after / theme tags + attach after | — | attach build --mode on c1–c5, 439 blocks each (dmm-g1-modes), tolerant parser | facts 3,704 / 4,278 / 5,132 / 4,169 / 4,263; threads 1,516 / 586 / 329 / 972 / 549; growth slope 1.19 / 0.90 / 0.66 / 0.88 / 0.72; orphan blocks 0.17 / 0 / 0 / 0 / 0; evidence blocks reached by 3+ threads 0.84 / 0.99 / 1.00 / 1.00 / 1.00 (single-fact). Retrieval on dev (n=69/20) indistinguishable across writers; titles-only +0.035 fidelity on single-fact [0, +0.087]. Showing thread content buys nothing over titles; attaching after extraction with 3 lexical candidates at τ 0.5 under-attaches (972 threads) | 2349d3e | titles-only kept as the writer; blind variant open (more candidates / lower τ) |
| extraction/attachment split | writer extracts all facts; store attaches each | — | — | designed | — | open |
| exchange notes (storage) | notes v2 | off in graph | dmm-d6/d8 | +0.02–0.07 accuracy | 6b16d26 | off |
| thread splitting / hub cap | — | — | — | not designed; largest thread 212 facts | — | open |

## Backend

| component | parameters | default | measured by | result | commit | status |
|---|---|---|---|---|---|---|
| array namespace | torch / numpy | torch CPU | tests on both | identical verdicts | 55561ad | kept |
| graph-shape metrics | per conversation | printed with every compare | `memgraph.stats` | two writer regimes found | baf8639 | kept |

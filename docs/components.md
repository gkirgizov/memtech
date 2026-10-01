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

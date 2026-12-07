# Cost ledger

Updated same-day as spend (RunPod community pod history evaporates — do not defer).
Budget ceiling: $1000. Mid-case plan: $425–635.

| date | phase | what | provider | resource | hours | $ | run_id(s) |
|---|---|---|---|---|---|---|---|
| 2026-09-26 | dmm-d1 | QA answerer selection + test-split QA (oracle, none, bm25, kev rerank10, kev rrf) | Prime Inference | gpt-6-luna, gemini-2.5-flash-lite, gpt-5-mini judge | — | 1.28 | dmm-d1-qa-* |
| 2026-09-26 | dmm-d1/d2 | Jev: flat pass, supersession, need scores, session-head scan | OpenRouter | typesafe/jev-1.13 | — | 1.80 | dmm-d1-jev-*, dmm-d2-jev-* |
| 2026-09-26 | dmm-d1 | QA for Jev arm (test) | Prime Inference | gpt-6-luna + gpt-5-mini judge | — | 0.44 | dmm-d1-qa-* |
| 2026-10-01 | dmm-d8 | Plan v3: held-out routing, block-item combo, LoCoMo Jev + session items, rules on LongMemEval, ledger build + thread scoring, LoCoMo QA (2 protocols) | OpenRouter | typesafe/jev-1.13, gemini-2.5-flash-lite, gpt-4o-mini | — | 9.10 | dmm-d8-* |
| 2026-10-01 | dmm-d8 | Ledger QA on aggregation questions (2 arms × 60) | Prime Inference | gpt-6-luna + gpt-4.1-mini | — | 0.76 | dmm-d8-ledger-qa |
| 2026-10-01 | dmm-g1 | Memory graph step 1: thread scores for 209 single-fact questions (2.75M Jev tokens) | OpenRouter | typesafe/jev-1.13 | — | 0.12 | dmm-g1-threads-single |
| 2026-10-01 | dmm-g1 | Memory graph step 2: store-enforced attachment on c1, c6, c13 (336 blocks; 2.0M Jev + 1.7M flash-lite tokens; estimate was 0.15) | OpenRouter | typesafe/jev-1.13, gemini-2.5-flash-lite | — | 0.35 | dmm-g1-attach-3conv |
| 2026-10-01 | dmm-g1 | Memory graph step 2: thread scores on the new ledger, 60 questions (0.69M Jev tokens) | OpenRouter | typesafe/jev-1.13 | — | 0.03 | dmm-g1-ledger2-threads |
| 2026-10-01 | dmm-g1 | Thread items in 3 shapes × 2 questions and a theme level, 268 questions (13.6M Jev tokens; estimate was 0.3) | OpenRouter | typesafe/jev-1.13, gemini-2.5-flash-lite | — | 0.59 | dmm-g1-items |
| 2026-10-02 | dmm-g1 | Replay of 20 attachment blocks with raw replies (c13, c6); six theme facets grouped and scored on two folds | OpenRouter | typesafe/jev-1.13, gemini-2.5-flash-lite | — | 0.12 | dmm-g1-facets |
| 2026-10-02 | dmm-g1 | Five writer variants on c1–c5 (439 blocks each; writer 11M + Jev 11M tokens, Jev partly cached) and thread scores for their ledgers (7M Jev tokens); estimate was ≈ 1.2 | OpenRouter | gemini-2.5-flash-lite, typesafe/jev-1.13 | — | 2.40 | dmm-g1-modes |
| 2026-10-02 | dmm-g2 | Plan v4 steps 1–6: titles writer on c6–c15 (0.84), regroup + scoring at 3 granularities, bounded session items, thread scores for the titles ledger on held-out | OpenRouter | gemini-2.5-flash-lite, typesafe/jev-1.13 | — | 1.10 | dmm-g2-plan4 |
| 2026-10-03 | dmm-g3 | Multi-index scoring on c1–c5 (5.2M Jev tokens), ledger-based session items on 300 q (4.2M), batched attachment on c1, request-size / packing / latency probes | OpenRouter | typesafe/jev-1.13, gemini-2.5-flash-lite | — | 0.62 | dmm-g3-multi |
| 2026-10-03 | dmm-g3 | Batched judge on c2–c5 (0.31) + thread scores; prominence session item (0.03) after a mis-scored run that spent 0.19 on the wrong item; residual and reconciliation probes | OpenRouter | typesafe/jev-1.13, gemini-2.5-flash-lite | — | 0.60 | dmm-g3-checks |
| 2026-10-03 | dmm-g4 | Full benchmark, OpenRouter side: titles writer on LoCoMo (0.25), LoCoMo session items (0.16), live block + thread scores for 1,986 graph rows (≈ 0.55), LoCoMo graph QA with gpt-4o-mini (1.12), latency and abstention-thread probes (0.04); one LoCoMo QA attempt failed on a missing env var at no cost | OpenRouter | typesafe/jev-1.13, gemini-2.5-flash-lite, gpt-4o-mini | — | 2.12 | dmm-g4-bench |
| 2026-10-03 | dmm-g4 | Full benchmark, Prime side: BEAM-1M QA, graph 300 + flat 274 answers (gpt-6-luna + gpt-4.1-mini) | Prime Inference | gpt-6-luna, gpt-4.1-mini | — | 1.68 | dmm-g4-bench-qa |
| 2026-10-03 | dmm-g5 | Three levers on the titles ledger: themes regrouped (0.02), theme scores, segment items scored live for c6–c15 (0.64; estimate 0.25) | OpenRouter | typesafe/jev-1.13, gemini-2.5-flash-lite | — | 0.68 | dmm-g5-levers |
| 2026-10-03 | dmm-g6 | Repairs: majority re-judging (0.15), gate-floor QA on BEAM (Prime 0.4) and LoCoMo adversarial + temporal (≈ 0.35); claude_dataset builds on this project (0.1) | OpenRouter + Prime | gpt-4.1-mini, gpt-6-luna, gpt-4o-mini | — | 1.00 | dmm-g6-repairs |
| 2026-10-03 | dmm-g7 | Repairs 3–5 QA on Prime (dates, lex50, rules2 ≈ 0.55), ARC project: dataset build (0.35), titles writer + flat scan + session items + graph rows (≈ 0.5), QA both arms (0.25) | OpenRouter + Prime | gpt-4.1-mini, typesafe/jev-1.13, gpt-6-luna | — | 1.65 | dmm-g7-arc |
| 2026-12-07 | dmm-g10 | The plugin's read path on BEAM-1M conversations 6 and 7: two builds, 40 walks, QA twice for it and flat; Prime's Jev checked against OpenRouter's on 55 pairs | Prime Inference | typesafe-ai/jev, gemini-2.5-flash-lite, gpt-6-luna, gpt-4.1-mini | — | 0.88 | dmm-g10-beam-plugin-sample |
| 2026-12-07 | dmm-g10 | Plugin graph on ARC: three note builds (reply heads, whole replies, heads again), the plugin's walk on 57 questions three times, six read variants replayed on 45 questions (void: question sets withdrawn) | OpenRouter | typesafe/jev-1.13, gemini-2.5-flash-lite | — | 0.80 | dmm-g10-arc-plugin-graph |
| 2026-12-07 | dmm-g10 | Sufficiency judging and QA for the plugin arms (57 questions × 3 arms × 2 passes) (void: question sets withdrawn) | Prime Inference | gpt-6-luna, gpt-4.1-mini | — | 1.41 | dmm-g10-arc-plugin-graph |
| 2026-12-07 | dmm-g10 | Blocks by probability held out: BEAM-1M and LoCoMo replays (0.06), QA on the changed questions (BEAM 99 × 2 arms × 2 passes, LoCoMo 1,635 × 2 arms) | OpenRouter, Prime Inference | typesafe/jev-1.13, gpt-6-luna, gpt-4.1-mini, gpt-4o-mini | — | 2.81 | dmm-g10-blocks-by-p-heldout |
| 2026-12-06 | dmm-o1 | OmniMemEval: the flat filter as a backend; LongMemEval-S (500) and BEAM-100K (400) answered by gpt-4.1-mini and judged by gpt-4o-mini, LoCoMo ingested and searched; filter calls served from cache (9 live) | OpenRouter | gpt-4.1-mini, gpt-4o-mini-2024-07-18, typesafe/jev-1.13 | — | 1.90 | dmm-o1-omnimemeval |
| 2026-12-06 | dmm-g9 | Real Claude Code projects: five question sets (gpt-6-luna, checked by gpt-5-mini) and a second ARC set; flat, pieces and graph arms; sufficiency judging; QA twice per arm on ARC | OpenRouter | typesafe/jev-1.13, gpt-6-luna, gpt-5-mini, gpt-4.1-mini, gemini-2.5-flash-lite | — | 3.05 | dmm-g9-claude-real |
| 2026-12-06 | dmm-g8 | BEAM-10M conversation 1, corrected: the topics item per session, graph rows again, three QA passes ($0.06 of it on Prime) | OpenRouter, Prime | typesafe/jev-1.13, gpt-6-luna, gpt-4.1-mini | — | 0.39 | dmm-g8-beam10m |
| 2026-12-06 | dmm-g8 | BEAM-10M conversation 1: rules, titles ledger, graph and flat reads for 20 questions, coverage compare; QA on Prime (free allowance) | OpenRouter | typesafe/jev-1.13, google/gemini-2.5-flash-lite | — | 2.53 | dmm-g8-beam10m |
| 2026-12-06 | dmm-o1 | OmniMemEval LoCoMo: 1,540 questions answered by gpt-4.1-mini and judged by gpt-4o-mini from the saved searches | OpenRouter | gpt-4.1-mini, gpt-4o-mini-2024-07-18 | — | 3.00 | dmm-o1-omnimemeval |
| 2026-09-30 | dmm-d7 | Plan v2 offline: held-out 1M flat pass, index samples, rule flags, supersession/conflict probes, notes v2, gists, live routing | OpenRouter | typesafe/jev-1.13, gemini-2.5-flash-lite | — | 5.40 | dmm-d7-* |
| 2026-09-27 | dmm-d6 | Multi-fact hypotheses A-D: budget sweep, notes/exchange-notes/oracle-no-reply QA, timeline QA | Prime Inference | gpt-6-luna + gpt-4.1-mini | — | 7.26 | dmm-d6-qa-* |
| 2026-09-27 | dmm-d6 | Notes, digests, second pass, digest scoring | OpenRouter | gemini-2.5-flash-lite, typesafe/jev-1.13 | — | 1.36 | dmm-d6-notes-beam, dmm-d6-digest-beam-1m5, dmm-d6-second-beam-100k |
| 2026-09-27 | dmm-d5 | BEAM QA: oracle/BM25/Jev at 100K, + block walk at 1M; judge gpt-4.1-mini | Prime Inference | gpt-6-luna + gpt-4.1-mini | — | 3.70 | dmm-d5-beam-qa-* |
| 2026-09-26 | dmm-d4 | BEAM: need scores | OpenRouter | typesafe/jev-1.13 | — | 0.16 | dmm-d4-need-jev-* |
| 2026-09-26 | dmm-d4 | BEAM: Jev flat 100K (all) and 1M (5 conv), session-head and block scans | OpenRouter | typesafe/jev-1.13 | — | 1.10 | dmm-d4-beam-* |
| 2026-09-26 | dmm-d1 | Kev-0.8B flat pass + supersession probe, local MLX | Mac (M5 Pro) | — | ~1 | 0.00 | dmm-d1-kev08b-flat-s-turn, dmm-d2-kev08b-supersede |

**Running total: $62.23** (OpenRouter Jev figures are token-count estimates at $0.042/M)

## Projected $/run (P1 gate — fill from measured tokens/sec before any P3 launch)

| arch | tokens/sec (8×H100) | projected hours (15B tok) | $/run spot | $/run on-demand |
|---|---|---|---|---|
| transformer++ | | | | |
| retnet | | | | |
| gla | | | | |
| delta_net | | | | |
| delta_net+swa | | | | |
| gated_deltanet | | | | |

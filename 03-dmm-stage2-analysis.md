# DMM stage 2: what limits sublinear recall, and plan v3

Five read-only analyses of the plan v2 results (routing per level, session representations, the residual gap after the kept fixes, trained need, validity and cost), with the load-bearing numbers re-derived by hand. No new spend. Held-out = BEAM-1M conversations 6–15; the routing rows cover its harder 103 questions (flat recall@10 0.22 vs 0.36 on the 76 not yet routed), so held-out routing numbers are conservative.

## The organizing fact: two kinds of questions

| | single-fact types (7 of 9) | aggregation (event ordering, summarization) |
|---|---|---|
| share of all evidence messages | 35% | 65% |
| sessions that are relevant | ~10% (1 of 10) | 26–56% |
| block-level separability (heads, AUROC) | 0.85 | 0.63 |
| blocks to open for 90% of relevant blocks (of 90) | 24 | > 61 (85% at 61) |
| coverage at 16k: fill / perfect rerank in top 100 / oracle order | 0.49 / 0.85 / 0.99 | 0.03 / 0.27 / 0.47 |
| misses: Jev P < 0.3 / rank ≥ 100 / crowded out inside top 100 | 115 / 10 / 91 | 182 / 360 / 232 |

For single-fact questions the walk already works: a quarter of the blocks holds 90% of the evidence, and the rest of the gap is ranking inside Jev's top 100 (perfect reranking would lift coverage from 0.49 to 0.85) plus messages Jev does not recognize at all (half the misses). For aggregation questions retrieval is the wrong lever: their evidence spans most blocks and sessions, and even perfectly ordered evidence covers 0.47 at 16k. They need condensation at storage time and a larger budget, not a better filter.

## Findings

- **The session level is where the saving lives, and it is not working yet.** Every kept routing config scores all sessions; the measured 0.39–0.65× saving is a constant factor that does not shrink as history grows. Zero-shot session gists separate relevant sessions at AUROC 0.70–0.72, twice. Even the upper bound that reads every block (session score = max block P) reaches 0.76 overall, because aggregation questions have no session structure to exploit. For single-fact types the same bound is 0.78–0.96: a session screen is viable there, and only there.
- **Block representation is settled.** Raw message openings beat LLM gists and keyword lists (AUROC 0.83 vs 0.74 vs 0.68) at zero build cost. Longer heads do not help: 89% of lost evidence already shows an answer token in its first 150 characters. Block size 5 vs 10 is worth ≤ 5 points. The 7–10 point gap to an oracle block score is scorer quality, not representation.
- **Trained need is real and cheap.** A logistic regression on features we already have (Jev P, rank, block and session P, rule P, lexical overlap, position, crowd density) fitted on dev and applied to Jev's top 100 lifts held-out evidence share at top 10 by +0.059 (CI +0.028 to +0.093) without any question-type label, and +0.11 with it. A "how many to take" regressor from crowd density and question words predicts the evidence count at Spearman 0.81. The ceiling for this lever on single-fact questions is +0.36 coverage.
- **The rules slot helps where it should and costs a little elsewhere.** Instruction and preference evidence in context rises 0.21 → 0.61 on held-out; other types lose 0.015 coverage at 16k and gain at 32k. Its accuracy effect is unproven: coverage predicts accuracy weakly for these two types (R² 0.03–0.09).
- **Notes v2 stand.** With the key extractor fixed, all note formats beat raw on the answer-fact proxy and sit at the oracle's level (dev 1M 3+ evidence: raw 0.67, notes v2 0.78, oracle 0.78). Notes never pay for themselves in filter tokens (break-even ≈ 460 queries per conversation); their value is accuracy.
- **Diversity rules, head length, LLM gists, typed supersession on BEAM: dropped.** Simulated one-per-block and round-robin selection are flat to −0.10; block gists cost more and rank worse than heads; the supersession probes stay at AUROC 0.61–0.78.
- **Measurement.** Routing configs were chosen on 30 questions where five configs tied; the full dev set confirms parity, not a win. Jev repeat calls move block P by 0.013 and flip 1.6% of expansion decisions. Coverage predicts accuracy at pooled R² 0.12, so every offline verdict needs one QA confirmation. The answer-fact proxy is silent on 98 of 360 questions (instruction and preference types have no extractable keys).

## Cost model

Tokens per query ≈ 176 per session scored + 354 per block scored + 186 per message read. At 1M: flat 156k; two-level walk 61k. At 10M (100 sessions, 900 blocks): flat ≈ 1.5M, two-level ≈ 640k (0.41×, the same ratio), a working session screen keeping 10% of sessions ≈ 74k (20×) if the number of sessions to open stays constant with history, ≈ 3× if it stays a fixed fraction. The latter is what the current session signal implies; the former needs a trained, query-conditioned session scorer.

## Plan v3

Order by signal per dollar. Each step has an offline verdict on dev and held-out first; QA only confirms survivors.

| # | Step | Tests | Keep if | ≈ $ |
|---|---|---|---|---|
| 1 | Finish held-out routing (84 questions) | the held-out routing numbers on the full set | — | 0.25 |
| 2 | Trained reranker + count regressor in the live read path (LR on existing features; no type label) | H4: hindsight-trained need beats zero-shot relevance | held-out top-10 share +0.05 (done offline: +0.059); QA on single-fact held-out at 32k with notes v2 context vs raw: ≥ +3 points | 1.5 |
| 3 | Session screen for single-fact questions: a trained session scorer (features: heads-400 P, BM25 hits, rule density, dates, block-head P of the first block) with a depth policy from the count regressor (few facts expected → screen sessions; many → skip to blocks) | the sublinear read | session recall ≥ 0.9 at ≤ 3 of 10 sessions on held-out single-fact questions; end-to-end recall within 0.02 of flat at ≤ 0.2× tokens | 1.0 |
| 4 | Aggregation questions: storage-time thread ledger (running dated notes per topic, appended as messages arrive, never truncated), retrieved as one item; context = ledger entries + notes v2 | condensation as the fix for the 65% of evidence retrieval cannot reach | QA on event ordering and summarization at 1M ≥ +10 points over notes v2 at the same budget | 2.5 |
| 5 | Scale test on BEAM-10M (10 conversations, ~200 questions): routed with the session screen vs BM25, flat on 3 conversations as the reference | the cost slope with a working session level | recall within 0.05 of flat at ≤ 0.1× tokens | 8–12 |
| 6 | Kev-4B with the reranker's labels (GPU day) | an open filter at BEAM scale | within 0.05 of Jev on held-out | 0–5 |

Total ≈ $13–22 on top of the $22.50 spent. Steps 2–3 are mostly offline; step 5 is the only expensive one and runs only after step 3 succeeds.

What no retrieval design fixes, and is reported as a ceiling: evidence Jev scores below 0.3 (half the single-fact misses), the 16k budget on aggregation questions (oracle order 0.47), and the benchmark artifacts listed in `02-dmm-failure-analysis.md`.

## Additions (2026-09-30, later)

- **Block representation, closed.** Heads + topic gist + keywords as one item: block AUROC 0.759 vs 0.803 for heads alone, at 2.4× the scan tokens (30 dev questions). Score fusion of the three was no better (0.78–0.79). Heads stay.
- **Rules slot, more data (offline, dev 100K / held-out 1M).** The write-time flag separates instruction and preference evidence from other messages at AUROC 0.87 / 0.83; 69% / 53% of that evidence is flagged at P ≥ 0.5, against 6.7% / 2.7% of other messages. A conversation carries ~10 (100K) or ~30 (1M) flagged messages, of which 40% / 18% are evidence of some question. An always-on 2k slot is the best trade (instruction and preference coverage 0.92 / 0.61; other types −0.004 / −0.015); 4k costs other types −0.04 at 1M. Filtering the slot by the query's relevance score destroys it (0.92 → 0.76), which confirms why the slot exists: rules are not relevant to the questions they govern. Still to test: the same flag on LongMemEval's preference questions (≈ $0.4), rule supersession (a later rule replacing an earlier one), and the accuracy effect inside the combined-path QA.
- **Count regressor, dropped as designed.** It keys on BEAM's templates ("order", "ONLY", "summary"): Spearman 0.57 from question words alone, 0.28–0.37 on LongMemEval. Depth policy must come from the store (block-score density), not the question's wording.
- **LoCoMo joins the plan** as the transfer dev-test set for the reranker and session screen (LongMemEval is too easy for a reranker: Jev alone puts 0.875 of evidence in the top 10) and as the comparable baseline under Jev-Mem's protocol (gpt-4o-mini answerer and judge; corrected labels). Loader + BM25 + Jev flat pass ≈ $0.5; QA ≈ $2.
- **Leaderboard:** `docs/leaderboard.md`, one table per benchmark with our revisions and the published systems under their stated conditions; updated with each result.

Revised step list for approval (plan v3 steps 1–4 plus the checks above): finish held-out routing ($0.25); LoCoMo ingestion, BM25 and Jev flat ($0.5); trained reranker in the live path with an offline verdict on BEAM held-out and LoCoMo, then one QA confirmation on BEAM held-out single-fact questions at 32k with notes v2 ($1.5) and LoCoMo QA under the Jev-Mem protocol ($2); rules flag on LongMemEval preference questions ($0.4); trained session screen with a store-side depth policy ($1); thread ledger for aggregation questions ($2.5). Total ≈ $8.

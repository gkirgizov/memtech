# DMM failure analysis and plan v2

Where the Jev-as-index memory fails on BEAM, why, and what to test next. Based on five independent read-only analyses of every BEAM run so far (retrieval ranks for all 1,527 evidence messages, 74 failing answers read in full, 40 judge verdicts re-read, 90 notes rated by two raters, all 16 QA arms per ability), with the load-bearing numbers re-derived by hand. No new spend.

## The gap to oracle, decomposed

At 100K, Jev at 16k scores 0.755 against oracle 0.843. About 78% of that gap is evidence missing from context and 22% is evidence present but a worse answer. At 1M the whole gap is missing evidence. The gap is not spread evenly: summarization, event ordering and knowledge update make up over half of it; preference following, contradiction resolution and multi-session reasoning are already at oracle level at 100K.

| Failure | Where it shows | Share / size | Memory can fix it? |
|---|---|---|---|
| Crowding: the question's thread has dozens of same-topic messages, all scored relevant | event ordering, summarization, contradiction | 75% of hand-read retrieval misses; 55–117 non-evidence messages with P > 0.5 per aggregation question | yes: selection, condensation |
| Evidence lives in the assistant reply, which the index never reads | information extraction, knowledge update | 37% of 100K evidence; top-10 miss rate 55–76% vs 37% for user-message evidence | yes: reply-aware index |
| Standing rules ("always include version numbers") share no words with later questions | instruction and preference following | 13% of misses; instruction evidence misses 62–79% | yes: always-on rules slot |
| Stale fact ranked above the current one | knowledge update | current above stale in 12 of 37 questions at 100K | yes: typed supersession in the pipeline |
| Distractors cost answers even when evidence is complete | knowledge update, temporal, multi-session, abstention | −4 points at matched evidence coverage; abstention and multi-session get worse with more budget | yes: calibrated threshold instead of filling the budget |
| Notes drop negations, detach dates from events, reduce long code to "the user provided code" | contradiction, temporal, 1M | 16–23% major loss at 1M, concentrated in long messages; 25–28% of notes' losses | yes: better note format |
| Answerer resolves contradictions instead of flagging them | contradiction | ~half of its failures, same in oracle | partly: surface conflicts explicitly |
| Answerer drops required items from long syntheses | summarization, event ordering at 1M | oracle 0.66–0.76 even at 64k | partly: denser context |

## Benchmark and measurement artifacts

- The temporal "from X till Y" rubric item is failed on wording, not content: 17 of 35 such items even with oracle context. Correct date arithmetic lifts oracle temporal accuracy from 0.71 to about 0.89. It also produced most of the notes' temporal "wins" and some of their losses.
- Some knowledge-update evidence labels point at the wrong messages (e.g. "30 cupcakes" labelled with two Netflix messages; cupcakes appear 39 times elsewhere). A failure-only sample found 4 of 6; a conservative full scan found 2 of 50.
- Oracle abstention is trivially 1.0: the oracle arm shows the answerer no context at all. The judge is also lenient on confident answers to abstention questions, which inflates the Jev arms.
- Nothing on BEAM was held out. The 1M split is all dev, and every BEAM table used the full set. BEAM results so far are exploratory.
- 1M claims rest on 5 conversations (100 questions). Their direction holds in every conversation; their magnitudes are not reliable.
- Session digests were cut off by a 500-token output cap (44 of 50). The timeline verdict is inconclusive, not negative. The timeline's gains that did appear came from digests covering every session's topics, on event ordering.
- The block walk's cost saving is simulated from flat-pass scores; no live two-stage run exists.
- The judge rarely gives 0.5 (4% of items); its random error is about 5% of items, in both directions.

## Corrections to earlier claims

- "The typed supersession probe solves update-correctness" held on LongMemEval only. The pipeline never used it, and on BEAM the relevance score prefers the stale fact.
- "Timeline adds nothing": inconclusive (truncated digests). "Timeline 10+ below notes": a tie.
- The 1M "10+ evidence" band is event ordering and summarization, not a general multi-fact effect.
- Nothing tested is sublinear. Flat pass, notes, digests and the block walk all scale with history size (slope 0.97 across three orders of magnitude); they differ by a 2–5× constant. At 10M tokens the flat pass would cost ≈ $0.07 and 15–20 s per query.

## Plan v2

Order: fix measurement first, then the cheap read-path fixes that the analysis says are large, then condensation v2, then the sublinear index. Each step is decided on a fixed dev set and confirmed once on held-out data. Kill rule unchanged: a paired CI upper bound below zero.

| # | Step | Hypothesis it tests | Kill / keep | ≈ $ |
|---|---|---|---|---|
| 0a | Held-out BEAM: 1M conversations 6–20 (300 q) and 500K (first 10) | results replicate; gives the scaling law a midpoint | — | 3.0 |
| 0b | Hygiene: fix digest cap and answer `max_tokens`; report official judge plus a rubric-corrected score; flag mislabeled questions | measurement noise, not memory, explains part of the deltas | — | 0.3 |
| 1 | Calibrated context size: include messages above a P threshold (fit on dev), not up to the budget | precision beats filling the budget; fixes abstention and distraction | keep if ≥ +2 points overall and no loss on 3+ evidence | 0.8 |
| 2 | Reply-aware index: Jev scores the exchange note (or message + reply head) | reply-only evidence stops losing | keep if reply-origin evidence recall@10 rises ≥ 10 points | 0.7 |
| 3 | Standing-rules slot: a write-time Jev question "is this a lasting instruction or preference?"; rules always in context | typed write-time questions add value that relevance can't | keep if instruction following gains ≥ 5 points | 0.3 |
| 4 | Supersession in the pipeline: for knowledge-update and contradiction candidates, a Jev Choice "which is the current value?" and a Noul "do these conflict?"; context says so explicitly | update-correctness and contradiction flagging at BEAM scale | keep if either ability gains ≥ 5 points | 0.4 |
| 5 | Notes v2: length-proportional, dated events, keep negations and assistant recommendations, key values from code, hypotheticals marked; context = raw top messages + notes tail | condensation without the single-fact cost | keep if 3+ evidence gain holds and 1–2 evidence loss disappears | 1.5 |
| 6 | Live hierarchical routing: session digest → block → message, measured, not simulated; on 500K and 1M held-out | a sublinear read at equal recall | keep if recall@10 within 0.02 of flat at < 1/5 the tokens and a falling cost slope | 1.5 |
| 7 | Trained need (H4 proper): fit "needed among relevant" on dev hindsight labels (Jev features first, then a Kev-4B LoRA on the GPU day) | crowding needs a learned, query-conditioned selector | keep if evidence share in context rises ≥ 5 points on held-out | 0–5 |

Notes v2 comes after the read-path steps on purpose: perfect note fidelity would recover only about +0.025, while coverage is the larger lever.

Steps 1–4 reuse cached Jev scores for most of their retrieval analysis, so their verdicts on evidence share are free; only QA on the surviving arms costs money. Total ≈ $10–13 on top of the $17 spent.

What no memory design will fix, and should be reported as ceilings: the temporal wording rubric, mislabeled evidence, judge noise on abstention, and the answerer's habit of resolving rather than flagging contradictions.

## Status (2026-09-30)

Offline verdicts on dev, confirmed on held-out BEAM-1M conversations 6–15:
- Gate on Jev's top score: keep (abstention gets empty context, coverage unchanged). Adaptive context size: no gain.
- Reply-aware index: hypothesis fails; condensed items as index items do help (+0.065 top 10).
- Standing-rules slot: keep (instruction and preference evidence in context 0.21 → 0.61 held-out).
- Typed supersession and contradiction checks: not reliable on BEAM (AUROC 0.61–0.78).
- Notes v2: keep as the context format (fixes audited losses; ties v1 on the proxy).
- Routing: two-level block walk over message heads, live: recall parity at 0.39× (dev) and 0.65× (held-out, not significant −0.04) the tokens. Session level not yet working.

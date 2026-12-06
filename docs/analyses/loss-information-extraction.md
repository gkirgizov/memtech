# Information-extraction losses: root cause

## Headline

Of 30 `information_extraction` cases, 6 have graph < flat (qids 11-1, 2-1, 4-1,
6-1, 7-0, 7-1), 3 have graph > flat, 21 tie. None of the 6 losses comes from
the rules slot or topic threads displacing a raw message that would otherwise
have fit. The read path has an earlier, separate bottleneck: before any budget
is spent, a temporal walk opens only the **top 20% of sessions** (a trained
screen model, `cfg.sessions=0.2`), and a thread feeder adds only the
provenance blocks of its **top 5 threads** (`src/memtech/memgraph/walk.py:214-228`).
A message whose session isn't opened, and whose block no thread or BM25 top-20
surfaces, is never scored, so it cannot appear regardless of free budget.
That funnel, not the budget split, is the dominant cause here. A second,
independent cause: the judge scores near-identical paraphrases of the same
evidence inconsistently.

## Cause per case

| qid | evidence in graph prompt? | decisive cause | rules+threads / budget |
|---|---|---|---|
| 11-1 | no, context empty | gate never clears: 162 messages scored, none ≥0.3, even widened | 0 / 462 |
| 2-1 | no | evidence session (Jan 10) never opened; its thread has no fact entry for that session either; BM25 misses it | 9,379 / 16,583 (56%) |
| 6-1 | session yes, block no | session has 3 near-duplicate sub-chats; block scorer keeps the last, drops the first; question needs chronological order, scoring has none | 2,238 / 17,918 (12%) |
| 4-1 | yes | same sentence in both prompts; judge accepts flat's paraphrase ("annotation files" = JSON) and rejects graph's for the same fact | 4,067 / 17,358 (23%) |
| 7-0 | flagged no, text yes | "0.035" is in both prompts; both answers list 4 candidate rates and both conclude "0.1"; judge gives flat 1.0, graph 0.0 for the same reasoning | 2,444 / 18,067 (14%) |
| 7-1 | flagged no, text yes | Euler's-method text is in graph's context too, but the answerer reports the RK4 exchange instead, since both reuse the same r/K/P0 numbers; graph also lacks one corroborating session | 2,444 / 17,803 (14%) |

Counts: funnel miss upstream of budget — 2 (11-1, 2-1); within-session block
truncation — 1 (6-1); judge inconsistency on equivalent content — 2 (4-1,
7-0); answerer confuses a recurring near-duplicate episode — 1 (7-1).

Wins (graph > flat: 10-1, 12-1, 15-1) all stitch a date or named entity across
sessions, exactly what threads compress. Repairs below should keep these.

## Budget question

Rules + threads take 12-56% of budget in the 5 non-empty losses (mean 24%),
never the full 2,000-char rules cap, since fewer rules are flagged than the
cap allows. In every case the missing fact still wouldn't appear if rules and
threads were removed. In 2-1 and 11-1 the message was never a scored
candidate, so freed space has nothing to give it to. In 6-1, over 15k of the
17.9k budget was already unspent when the needed block was cut. In 4-1, 7-0
and 7-1 the evidence text was already in context. The outlier, 2-1's
7,180-char thread (~90 mostly-boilerplate one-liners for one topic), is worth
trimming on cost grounds, but would not have fixed that case.

## Repairs, ranked by cases fixed vs. regression risk

1. **Scale the session-open share with transcript size**, instead of a flat
   20% (`walk.py:214`). Fixes 2-1, likely 11-1. Watch: token cost from more
   opened sessions, and whether aggregation/preference-following — which
   lean on the same walk — lose ground from noisier opened sets.
2. **Add a global top-K safety net on the semantic relevance score** (not
   just BM25's `lexical_k=20`), able to pull in one high-scoring message
   regardless of its session or thread. Fixes 2-1/11-1-style misses more
   cheaply than widening the whole walk. Watch: context bloat, and whether
   it steals headroom from threads on aggregation questions.
3. **Make block selection order-aware within a session**: don't let
   same-topic blocks outrank the earliest one on "first/initial" questions.
   Fixes 6-1, likely similar `temporal_reasoning` cases. Watch: context
   size, and whether it just swaps which duplicate wins.
4. **Audit thread/ledger extraction for coverage gaps** — the 2-1 "Project
   management" thread skips the one session it most needed. A ledger-build
   fix, not a read-path weight; fixes 2-1 if threads are meant as a
   complete fallback net.
5. **Judge stability check, not a system fix**: re-score 4-1 and 7-0 at
   temperature 0 / majority-of-3. Two of six "losses" are judge noise on
   equivalent content, not context failures, and will add variance to
   every experiment above if left uncorrected.

The team lead's four candidates (shrinking thread_share, domain-filtered
rules, raw-messages-first ordering, a smaller rules cap) all target budget
displacement. That mechanism isn't the binding constraint here, so expect
near-zero effect on `information_extraction` from any of them. Still worth
running, but as a no-regression check for instruction-following and
aggregation, not as the fix for this loss.

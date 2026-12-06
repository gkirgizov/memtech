# Theme pre-selector misses: cause analysis

The dominant failure isn't theme scoring. It's how a theme's thread budget gets spent: a theme with the right topic and a thread that Jev scores highly can still lose that thread, because the opener fills each theme's slice by thread *size* (facts/length), largest first, not by the thread's own score.

## Cause tally (one dominant cause per case, 35 misses)

| Cause | Aggregation (12) | Single-fact (23) | Total |
|---|---|---|---|
| (a) block cited by no thread | 0 | 0 | 0 |
| (b) theme scored low / mis-signaled | 1 | 3 | 4 |
| (c) right theme, wrong (bigger) thread opened | 8 | 20 | 28 |
| (d) catch-all "Other" theme | 0 | 0 | 0 |
| (e) evidence spread thin across themes | 3 | 0 | 3 |

(a) and (d) never occur here: every lost block has a citing thread, and "Other" is small in every conversation and was never the limiting theme.

**(c), four-fifths of the misses.** The correct thread scores well and sits in a well-ranked (often #1) theme, but a larger sibling in the same theme takes the slot instead. Sharpest examples: `beam1m-12-contradiction_resolution-1` (hospital interview) and `beam1m-12-knowledge_update-1` (association fee) — thread scores of 0.91 and 0.93, about as confident as Jev gets — still lose, purely because the theme's budget is spent on size. `beam1m-5-knowledge_update-0` (Winston logger): the thread named exactly for the question scores 0.62 and its theme ranks #1, but has only 3 facts and loses to bigger threads in the same 5-member theme. A related variant hits small themes directly: with 1-3 members, `P × size` often rounds to zero even when `P` is the conversation's highest (`beam1m-15-contradiction_resolution-0`, `beam1m-6-instruction_following-0`, `beam1m-14-multi_session_reasoning-0`). About a quarter of the (c) cases also pair with a tiny total open-budget for the question (1-3 threads across the whole conversation, e.g. `beam1m-11-knowledge_update-0` at 1/21, `beam1m-14-knowledge_update-0` at 1/66) — with that little room, even the correct top theme can't clear the rounding floor.

**(b), theme scoring, 4 cases, two different flavors.** In `beam1m-13-contradiction_resolution-0` (real-estate webinars) and `beam1m-14-event_ordering-0` (DeFi/staking read as separate from "investment interest"), the theme and its member titles are topically adjacent but don't contain the words the question needs — a theme-item wording problem. In `beam1m-3-temporal_reasoning-0` (sprint deadline) and `beam1m-5-instruction_following-0` (middleware), the fact sits inside a thread that is substantively about something else entirely (a trading-bot thread, a matchmaking-perf thread) — no theme wording fixes this, since the thread itself isn't about the question's topic.

**(e), spread too thin, 3 aggregation cases** (`beam1m-3-event_ordering-0`, `beam1m-12-event_ordering-1`, `beam1m-15-event_ordering-0`). These need evidence from many themes at once, each cited weakly; proportional allocation gives each a sliver and none clears enough to open the needed thread. Aggregation questions are both more likely to lose blocks to themes and more likely to gain them, relative to single-fact questions — they're the volatile case, not the typical one.

## Why scan won the 22 "better" cases (sample of 10)

The recurring pattern mirrors (c): a thread's own score is low (commonly 0.02-0.16), so scan's flat top-K never opens it, but its theme clears a reasonable share and opens it anyway by size. Two distinct reasons the score is low. First, the question needs broad coverage and scan's top-K concentrates on a handful of best global matches instead of one-per-subtopic: in `beam1m-8-event_ordering-0`, "GCD" and "Prime Factorization" score 0.39-0.51 — not low in absolute terms — yet still miss a top-19-of-50 cut because the field is crowded with on-topic threads. Second, the thread is long and its scan item (title + first/latest facts only) misses the relevant middle content: "Redis Caching" (30 facts) recurs across `beam1m-1-event_ordering-0`, `beam1m-1-summarization-0`, and `beam1m-1-temporal_reasoning-0`, always scoring 0.04-0.16 despite being large and genuinely relevant each time. A few wins, like `beam1m-2-knowledge_update-1`, have near-zero scores on both sides and look like noise rather than real advantage.

## Recommendations, ranked by expected fix count

1. **Open each theme's slice by thread score, not size** (and floor at least the theme's top-scored thread even when `P × size` rounds to zero). Fixes essentially all of (c): ~28 of 35 cases, including ones where the right thread already scored 0.91-0.93.
2. **Give aggregation questions a second allocation pass** that tops up any theme with nonzero cited relevance after the first proportional pass, instead of letting the split starve every theme a little. Targets (e): 3 cases, all `event_ordering`.
3. **Enrich theme items with 2-3 sampled facts, not just member titles**, surfacing vocabulary the titles don't carry (webinar, staking-as-investment). Targets the wording half of (b): ~2 cases directly, plausibly more beyond this sample.
4. **Splitting "Other"/catch-all themes is not supported by this data** — it was never the limiting theme in any of the 35 misses. Deprioritize.
5. **Structural re-attachment of stray facts to a second, on-topic thread** is the only lever for the other half of (b) (~2 cases), but this sample can't size the problem — worth a targeted check on how often facts land in a thread whose topic doesn't match them.

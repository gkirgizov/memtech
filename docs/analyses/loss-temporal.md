# Temporal reasoning: why the graph arm loses

All 30 BEAM-1M `temporal_reasoning` cases (15 conversations × 2 questions) read in full. Graph averages 0.45, flat 0.55: six losses, two wins, rest tied. Three mechanisms drive the losses; a fourth apparent cause is judge noise that cuts both ways.

## Causes

| Cause | qids | Effect |
|---|---|---|
| Gate empties the context; flat's unthresholded top-K still has the buried evidence | beam1m-10-0, beam1m-15-0 | loss ×2 |
| Gate empties the context; evidence isn't recoverable by either arm | beam1m-7-0 | tie at 0 |
| Walk opens the right session date but the wrong turn within it | beam1m-8-1 | loss ×1 |
| Graph-only context (rules/threads) overrides a correct in-message date | beam1m-12-1, beam1m-9-0 | loss ×2 |
| Judge inconsistent on "state the range as 'from X till Y'" for equivalent content | beam1m-4-1 (loss); beam1m-2-0, beam1m-3-1 (wins) | nets ~0 |

## Empty-context cases

Three of 30 contexts are empty (10% here, not the quoted 15% — this set may be the full temporal pool, the headline figure a larger one). None are lazy misses: each scores 130–157 messages across 4–5 sessions and 17–30 threads, inspects up to 56k tokens, widens once, and still clears nothing above the 0.3 gate. That's a calibration failure, not a coverage one.

In beam1m-10-0 and beam1m-15-0, the answer-bearing clause ("the exam is on January 10," "studying since March 20," "declined ... on April 6") is one subordinate clause inside a message mostly about something else (geometry homework, fitness-vs-social-life advice). Flat has no absolute threshold, just fills to 16k by rank, so the same under-scored message still gets in and earns partial credit. The gate discards a message flat shows verbatim.

In beam1m-7-0, flat also scores 0: its context is tangential math with no mention of a "project kickoff" or "final review meeting." This looks like gold evidence neither pool contains — abstaining costs nothing, since flat lands on the same "cannot be determined."

## Non-empty losses

beam1m-8-1 asks which of two topics started first. The walk's January-24 block is a different turn than flat's January-24 block — same date, same slot, but that date held multiple distinct exchanges, and the two scorers picked different ones. Flat's turn anchors the true first-mention; graph's contains none of the three gold evidence messages despite a full 17.5k-char context. A single-message ranking failure, not a budget or gate problem.

beam1m-12-1 and beam1m-9-0 both have the right evidence in context and still fail. In beam1m-12-1 a standing instruction ("always format dates day-month-year") makes the model write "01-05-2024" for May 1; the judge reads it as January 5 and fails the range item — a graph-exclusive feature manufacturing an ambiguity flat never introduces. In beam1m-9-0 the needed date, April 25, appears only inside a raw message, but a standing instruction and a thread line both tag "April 18" (the session date) with "multi-hypothesis" content; three skimmable anchors outvote the one embedded date, and the model reports the session date instead.

## Judge noise, not signal

beam1m-4-1, beam1m-2-0 and beam1m-3-1 all show near-identical answer structure in both arms ("X date, Y date, Y−X = N days"), yet the judge splits the "state the range" item 1.0/0.0 with no visible pattern — in beam1m-3-1 the two answers are nearly word-for-word identical and still split. This item is close to a coin flip whenever an answer states both endpoints without literally saying "from...till." It explains volatility, not the net gap: it cost graph once and paid it twice here.

## Repairs, ranked

1. **Never truly empty an answerable-looking question.** After widening fails the gate, fall back to the best-scored candidates instead of blanking the context; keep hard-empty only when the best score is near-floor. Fixes beam1m-10-0, beam1m-15-0; free on beam1m-7-0. Watch LoCoMo's unanswerable-question score, where empty currently nets +0.10 — confirm the floor still catches those.
2. **A date-aware evidence feature for temporal questions**, not generic BM25: flag messages with a date adjacent to a question-relevant entity and let that override a low holistic score. More surgical than BM25, which would also fire on irrelevant dates. Targets the same cases as #1 — pick one, don't stack both.
3. **Spell out months when a date-format standing instruction is active** ("10 March 2024," not "10-03-2024"), keeping the user's order preference without the ambiguity the judge mis-parses. Fixes beam1m-12-1. Trivial, low risk.
4. **Smaller thread share for "when/how long/which first" questions** — lower priority. Would plausibly help beam1m-9-0 but not beam1m-8-1, where the thread was already correct. Test for regressions where threads carry real cross-session signal.

beam1m-8-1's within-session block-selection miss has no cheap fix among these candidates; track separately. Also flag to the rubric owner: "from X till Y" phrasing is adding noise neither arm can reliably satisfy.

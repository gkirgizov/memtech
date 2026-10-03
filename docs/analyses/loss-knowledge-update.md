# knowledge_update losses: root cause

## Headline
Graph never beats flat on knowledge_update: 0 wins, 4 losses, 26 ties (20 both right, 5 both
wrong, 1 both half-credit). The four losses' deltas sum to exactly -3.0 of 30, reproducing the
reported -0.100 gap: these four cases are the effect. Each has a different decisive cause, no
single dominant bug.

| qid | graph | flat | cause | stale value in a thread? | thread date order |
|---|---|---|---|---|---|
| beam1m-2-knowledge_update-1 | 0.0 | 1.0 | empty context | no thread rendered at all | n/a |
| beam1m-12-knowledge_update-0 | 0.5 | 1.0 | stale value in rules slot | no thread covers this attribute | n/a |
| beam1m-15-knowledge_update-0 | 0.0 | 1.0 | thread paraphrase invents the wrong "latest" | thread holds only the wrong value; gold value never in a thread | ascending, oldest→newest |
| beam1m-7-knowledge_update-1 | 0.5 | 1.0 | judge phrasing sensitivity | thread shown is off-topic | ascending |

0 of 4 losses have a thread that retains the pre-update value while a newer entry holds the
update — the failure mode supersession, latest-first and exclude-old-facts all assume barely
appears here. Where threads are relevant, their dates run oldest-first with no "latest" marker
(`ledger.render`, `src/memtech/dmm/ledger.py:153`, joins `date: fact` lines in stored order).

## The four cases
**2-1** (DB pool size, gold 75): the walk scored 96 messages and 35 threads, set `widened=true`,
and still rendered `(none)` — `context_chars=0`. A retrieval/assembly bug, not a judgment error;
flat saw both the "50" and "75" messages and answered correctly.

**12-0** (job count + search radius, gold includes "slightly beyond 50 km"): the write-time rule
classifier (`src/memtech/dmm/rules.py`, whose prompt gives "I prefer Z" as a qualifying example)
flagged a dated user question — "I prefer roles within 30 km of North Ericshire" — as a standing
instruction. The real correction ("expanded it slightly beyond 50 km") sits in a raw message in
the **same session, same date** (March 03 2024). Dates can't help: both carry an identical
timestamp, so only turn order distinguishes them, and the rules slot has no notion of turn order
or revision — once a statement becomes a rule it is never re-checked against later turns.

**15-0** (hydration goal, gold 3 liters): the one explicit goal statement — "I've set a goal to
drink 3 liters... but I'm not sure if that's too much" — never made it into any thread, only a
raw message. The "Hydration Tracking" thread instead holds later, hedged mentions ("I'm drinking
2.7 liters daily, is this sufficient...") flattened at write time into an assertive "User is
trying to drink 2.7 liters of water daily." The thread is internally in date order, and that
order is what misleads the answerer: recency is the wrong resolution rule when the "latest"
mention was never a goal update. Flat, reading the unparaphrased messages, separated "stated
goal" from "later reported intake" correctly.

**7-1** (problem count/accuracy, gold "6... 91%"): both arms had full evidence
(`graph_evidence_in_context=1.0`) and gave essentially the same answer (4→88%, then 6→91%, then a
retraction to "never solved any"). The judge scored the 91%-criterion 1.0 for flat and 0.0 for
graph solely because flat's last sentence repeats "91%" and graph's does not, though both state
the number. Judge noise, not a memory-system defect — and it alone is a quarter of the gap.

## Repairs, ranked by cases fixed vs. risk
1. **Fix the empty-walk/widen path** that rendered `(none)` despite scored evidence. Fixes 2-1.
   Near-zero risk. Metric: rate of `context_chars=0` with `n_evidence>0` across held-out (should
   hit ~0; likely recovers similar cases outside knowledge_update too).
2. **Re-check rule candidates against later same-topic turns**, or drop a preference embedded in
   a question once revised in the same session (`src/memtech/dmm/rules.py`). Fixes 12-0. Metric:
   instruction/preference-qtype score, what the rules slot serves — watch for over-filtering.
3. **Preserve hedge and completeness at thread-write time**: don't drop an explicit "I've set a
   goal" statement in favor of only the extractor's chosen "latest" fact, and keep goal-type and
   report-type mentions distinguishable. Fixes 15-0. Metric: aggregation-qtype score (threads are
   its main input); risk is longer thread entries competing for `THREAD_CHARS`/`FULL_CAP`.
4. **Judge-noise check**: re-score knowledge_update with a second judge pass or majority vote
   before trusting the -0.100 point estimate — its CI already spans to 0.000, and one of four
   decisive cases is pure rubric sensitivity. Not a code fix; gates how much to invest in 1-3.
5. **Mark latest fact per attribute, render latest-first, or exclude thread facts older than the
   newest message on topic.** Deprioritize: 0 of 4 losses involve a thread retaining a stale fact
   that outcompetes a newer one, the premise all three assume. Fold in cheaply once 1-3 land, but
   validate against a larger loss sample before paying for it as a standalone bet.

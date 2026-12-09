---
name: loss-analysis
description: Account for a memory run before proposing any repair - every failure at the first decision that dropped its evidence, the budget level by level, and what the decision model recognises in each form of the index - then decompose a paired QA gap per case. Use after any benchmark run of the memory, and whenever a result needs explaining.
---

# Loss analysis of a paired QA run

The question is never "why is the score lower". It is, for every decisive case: **who decided, at which point, and does the ground truth say what was dropped was valuable?** A repair is only proposed once the cases it would fix are named and counted.

## First, the account of the run

Three ledgers come before any case is read or any repair named (`docs/rnd-loop.md`, "The account of a run"). They cover every question, not the decisive few.

1. **Failures by first drop.** `scripts/omnimem/replay.py <results folder> <scale> <conversation> <out.jsonl>` replays each walk from the run's cache and gives every evidence message its stage: session not opened, block not opened, exchange not read, scored below the floor, displaced (context budget), in context. Count each question at its weakest evidence group. Check `matches_run`; `ties.py` explains replays that differ.
2. **Budget by level.** The same file: tokens by level, each allowance, what was spent opening and what it opened.
3. **Signal by form.** `ladder.py` asks the decision model about the evidence as the exchange itself, as its block's openings and notes, and as each session item, against sampled others; `items.py` adds written items; `report.py` prints the table. Rank cheap items over the whole level: sampled ranks run high near the top.

Run them with the OmniMemEval harness's Python from `scripts/omnimem/`. Fit on the dev conversations only (`lab.SPLIT`), confirm on validation, leave the test set unread. `triage.py` appends the failures, with their first drop, to the dev set. An item or a fix is judged by evidence in the context at the same tokens, never by its own level's ranking.

Then, for the cases where two arms differ:

## Inputs

- Paired table: `uv run python -m memtech.memgraph.bench <beam|locomo|claude> --arm <graph stem> --ref <flat stem> --by-type`, or the per-question table built from `bench.answers(...)` and the QA rows. Decisive cases are those where the arms differ; the rest are ties and are not analysed beyond a count.
- QA rows `results/dmm/qa/<stem>--b16000.jsonl`: the `prompt` field is the exact context the answerer saw; `walk` holds what the graph opened (sessions, blocks, messages scored, threads shown, rules shown, tokens, `empty`, `widened`).
- Traces: `outputs/longmemeval-dmm--*/<run>/traces.jsonl` (found by `bench.runs_for([stem])`): the answer, the judge's verdict per rubric item, `correct`.
- Ground truth: the dataset's evidence ids per question (BEAM `source_chat_ids`, Claude datasets `data/claude/<slug>.json` → `questions[].evidence`, `stale`), and the evidence text itself.
- Score rows per level, `results/dmm/<variant>-graph-<level>.jsonl` (`scores: {node_id: P}`), `-stopics-jev.jsonl` (sessions), `-turn-jev.jsonl` and `-turn-bm25-norm.jsonl` (flat and lexical): what each scorer saw and the probability it gave the evidence.
- The ledger `results/dmm/ledger-titles-<variant>.jsonl` (thread, fact, date, block) and the raw writer replies `-raw.jsonl`: what the writer kept of the evidence.
- The read path: `src/memtech/memgraph/soft.py` (`recall`, `assemble`, `SoftConfig`), `walk.py` (scorers, item texts, `_screen`), `build.py` (items per level).

## Decision points, in walk order

1. **Proposal**: session screen (trained; `_screen`) and BM25 top-k. Was the evidence's session opened? Was its block proposed by the lexical feeder?
2. **Block scorer**: did the block containing the evidence get scored, and what P? Compare with the item text it was judged on (150-char heads: does the head represent the evidence?).
3. **Message scorer**: was the evidence turn scored, what P, where did it rank among scored messages?
4. **Thread scorer and ledger**: does any thread hold the fact? Was that thread scored, shown? Did the writer paraphrase away what the question needs?
5. **Rules slot**: flagged, shown, stale?
6. **Gate and widening**: did the best score clear the gate; did widening run; `empty`?
7. **Assembly**: was the evidence admitted, or displaced by threads/rules/other messages? Check `context_chars` against the budget: an unfilled budget rules displacement out.
8. **Answerer**: evidence in the prompt, answer wrong anyway. Quote the sentence and the answer.
9. **Judge**: both answers state the fact, one scored lower. Count separately; this is the noise floor, not a memory defect.

For a case, walk these in order and stop at the first point where the evidence was lost; the cause is that point. Record what the component saw (the item text, the P), not only that it failed.

## Checks that have bitten before

- `evidence_turns_in_context` can read 0 when the ids in the prompt use a different convention (`block:` prefix, `answer_` prefix, turn vs message). Grep the evidence text in the prompt before trusting the metric.
- "Budget displacement" is a hypothesis to test, not a default: it requires the evidence to have been a scored candidate that lost admission to something else. If it was never scored, freed budget fixes nothing.
- Both-wrong cases are not losses, but they say whether the question is answerable; check that the gold answer is in the cited turns.
- A thread shown in date order is not "latest-first". Paraphrase at write time (a hedge flattened, a goal turned into a report) is a writer defect, not a read defect.
- Correct answers with evidence not in context mean the fact is duplicated elsewhere or guessed; note it, it inflates both arms.

## Output

One markdown file under `docs/analyses/loss-<name>.md`:

1. **Headline**: n decisive, wins/losses/ties, and the one or two mechanisms that account for most of the gap, with counts.
2. **Per-case table**: qid, decisive cause (one of the nine points), evidence in prompt (graph/flat), what the component saw, one line of evidence text.
3. **Counts per cause**, with the judge-noise count kept separate from memory defects.
4. **What the lead's hypotheses got right and wrong**, stated plainly.
5. **Repairs, ranked by cases fixed vs regression risk**, each with the metric that would show the regression and the question types it touches. Prefer repairs that fix two or more cases. Say which cases stay unfixed.
6. **Sample size** in every claim; a cause with one case is "one case", not a trend.

Run one analyst per question-type group (single-fact, aggregation, abstention and empties, and a distribution-shift analyst that compares the dataset's shape to the one the design was tuned on). Give each the inputs above, the decisive qids, and the lead's current hypotheses to confirm or refute.

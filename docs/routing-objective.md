# The routing objective

One measure for the index writer and the decision model, set on 2026-12-09 after the first half of BEAM-10M.

## The definition

The memory keeps every exchange as written. The index decides nothing about what matters. It exists so the decision model can tell, for any later question, where to look without reading everything.

- An **item** is the text that stands for a part of the history: a block of exchanges, a session, anything above. A **writer** produces it. The **decision model** reads an item with the question and gives the probability that the part holds what the question needs.
- The **target** of an item is the decision model's own verdict on what the item stands for, read whole. A writer is right when its short item draws the verdict the full content draws, for any question. That needs questions and no labels. A benchmark's evidence ids are the outside check.
- The **objective** is end to end: evidence in the context at a fixed number of filter tokens per question. Item designs and the split of the budget between levels are optimized against it together.

Before this, the two halves were built apart. The session item was a list of topic titles, chosen for its cost and asked about as if it were a message. The decision model reads little in it, and a trained screen with keyword features made up the difference.

## How a design is judged

1. **Recognition, cheap.** Each question gets a fixed set of candidates per level: its evidence nodes and sampled others (30 sessions, 150 blocks). Every item design is scored on the same set. Reported: the share of evidence groups whose best node ranks in the top k, the tokens the level costs, and rank agreement with the teacher's scores. Ranks from a sample run high below about four sampled steps (56% in the top 4 by sample was 39% exact), so cheap items are ranked exactly over the whole level.
2. **The walk, end to end.** The run's walk with the design in place, same allowances: evidence groups whose session was opened, whose exchange was read, and that reached the context.
3. **QA**, only for a design that moves the second measure, on held-out conversations.

A question's evidence comes in groups (the original and the update, both events, each event of an ordering). A question is covered when every group is.

## Baseline: BEAM-10M, conversations 1, 2 and 4

52 questions with named evidence, 108 evidence groups, about 110 sessions and 964 blocks a conversation. The run reads 116k filter tokens a question.

**Where the run's tokens go** (median per question): every session's topic list 18k, every note thread 32k, block openings of the opened sessions 14k, exchanges 50k. The allowance to open sessions is a fixed 9,000 tokens. It is spent, and it opens 4 of 110 sessions.

**What the decision model recognises**, evidence group by evidence group (p ≥ 0.3): the exchange itself 77%, its block's notes 78%, its block's openings 81%. In 14 of 108 groups it recognises neither the exchange nor its notes.

**Sessions**: share of evidence groups with a session in the top 16 and top 32.

| session item | tokens | whole level | top 16 | top 32 |
|---|---:|---:|---:|---:|
| topics, decision model alone | 166 | 18k | 55% | 66% |
| topics with the trained screen (the run), exact | 166 | 18k | 78% | 93% |
| subjects, written (round 1), exact | 204 | 22k | 74% | 91% |
| subjects at twice the length | 350 | 38k | 81% | 92% |
| openings, 60 characters a message | 1,404 | 154k | 76% | 92% |
| notes: every fact of the session (the teacher) | 3,554 | 391k | 91% | 94% |

**Blocks**: top 50 and top 100 of 964. Openings 78% and 92% at 386 tokens; notes 77% and 88% at 454.

**End to end**: the run opens an evidence session for 31% of groups and brings 20% into the context; 11 of 52 questions have every group there.

## Round 1: a session item written for the decision model

A writer listed what each session dealt with (named tools with versions, people, metrics, decisions, events), cut to the topics item's length.

- On the decision model's score alone it ranks as the trained screen does (74% and 91% against 78% and 93%) and as the openings do at a seventh of their cost. No screen, no keyword feature.
- Two controls say where the topics item fails. Asking about it as a part of the conversation and not as a message: 50% and 72%. Dropping the titles shared by more than a tenth of the sessions: 63% and 72%, at under half the cost.
- In the walk nothing moves: 23 of 108 groups in context against 22 or 23. The walk still opens four sessions, and at that depth both rankings hold the same evidence.
- The writer ignored its length limit (a median of about 2,200 characters against 650). Items were cut, so this is a floor for the design.

## What follows

Depth binds before ranking does. The next step is a table of the decision model's scores for every item of every level on the dev questions, so that any split of the budget and any item design can be replayed without spending. Then the writer and the split are optimized together against evidence in context.

## Run it

With the harness's Python, from `scripts/omnimem/`:

```bash
python replay.py memtech-graph-v1-10m 10m 1 trace-c1.jsonl      # each evidence message's first drop, spend per level
python ladder.py memtech-graph-v1-10m 10m 1 ladder-c1.jsonl     # the reference items
python items.py memtech-graph-v1-10m 10m 1 items-c1.jsonl       # a round of written items
python walk_items.py memtech-graph-v1-10m 10m 1 subjects-1x walk-c1.jsonl
python report.py session notes ladder-c1.jsonl items-c1.jsonl
```

Conversations 1, 2 and 4 are dev, 3 and 5 validation, 6 to 10 the untouched test.

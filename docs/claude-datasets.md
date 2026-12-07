# Memory benchmarks from Claude Code projects

**Withdrawn (2026-12-07).** The question sets this tool wrote failed review: scenarios the projects never had, referents the questions never name, "no information" questions whose answer is in the history. They are deleted, and no result in this repository rests on them.

Real multi-session work as a memory benchmark: a project's transcripts under `~/.claude/projects/<slug>/` become a history, typed facts are extracted from it, questions of six of BEAM's abilities are synthesized from the facts with their evidence turns, each question is checked against the turns it cites, and a review sheet lets the person who lived the sessions strike what is wrong. Everything stays under `data/claude/` (git-ignored); transcripts never enter the repository.

```
uv run python -m memtech.dmm.claude_sessions stats --project=<slug>   # size and cost, free
uv run datasets build claude:<slug>@v2 --openrouter openai/gpt-6-luna --verifier openai/gpt-5-mini
uv run datasets sample claude:<slug>@v2 -n 5 [--type knowledge_update]
```

`uv run datasets` lists every benchmark on disk, BEAM, LoCoMo and LongMemEval included, and `stats` and `sample` work on any of them.

Write through OpenRouter, as above. The default writer, the local `claude -p` with Sonnet, now has some calls refused by Sonnet's safeguards: a block of a Claude Code transcript can read as a request for Claude's internal reasoning. Don't route around that. gpt-6-luna wrote the most concrete facts of the models tried, at $0.0008 per block, and `--verifier` checks its questions with a second model, since a model checking its own questions passes what it got wrong. A build of a 335-turn project costs about $0.05 and takes 20 seconds. A `@<version>` suffix keeps several builds of one project side by side, and `--seed` draws a different set of questions from the same facts.

Project histories include sessions recovered after Claude Code's cleanup deleted their transcripts (`data/claude/sessions/<slug>.*.json`).

## What a turn is

One typed user prompt and the assistant text that followed it, with the prompt's date. Tool calls, tool results, thinking blocks, local commands and sidechains (subagent conversations) are dropped, and so are the "user" turns nobody typed: stop-hook feedback, task notifications, teammate messages, compaction summaries, `/context` dumps, interrupted requests, slash commands. On ARC they are two thirds of the turns, and they produce noise facts and wrong dates. `build --automated` keeps them. The memory is about what the two parties said to each other. Prompts are cut at 6,000 characters and replies at 4,000. Sessions with fewer than 10 turns are skipped. Ids follow the benchmark convention `c1s<session>_<turn>`.

## How facts are extracted

Per block of 10 turns, one call to the writer with the turns numbered `[1]..[10]`, asking for JSON lines `{type, attribute, value, turns}` where `type` is one of decision, preference, rule, value, event, plan, update and `turns` lists the bracketed numbers the fact comes from. The numbers are mapped back to turn ids; a fact without a source is discarded. This is a plain model call, not an agent.

## How questions are made

From the facts, per ability, up to six questions, each by one model call with a template prompt and a JSON answer `{question, answer, rubric}`:

- information extraction: one fact → a question whose answer is that fact;
- knowledge update: two facts on the same attribute (attributes matched by word overlap ≥ 0.5) with different values and dates → "what is the current …", with the earlier turns recorded as `stale`;
- temporal reasoning: one dated fact → "when did …", answer the date;
- instruction following: a rule or preference → a later request a good assistant must handle by applying it;
- summarization: a topic with facts on 3+ distinct dates → "summarize what we did about …", rubric of three facts;
- abstention: a fact → a question about a closely related attribute the user never mentioned, answer "no information".

Rubric items are the checkable statements BEAM's judge scores, so the same QA harness and judge run unchanged.

## How questions are verified

Each non-abstention question goes to the model once more with its cited turns, shown exactly as the extractor saw them: "is the proposed answer fully supported by the evidence and unambiguous?" → `{supported, reason}`. An update question also shows the stale turns, and the check is that they state an earlier, different value of the same thing. An instruction-following question is checked for the instruction being the user's own words and the invented request being one it applies to. Only `verified: true` questions are loaded as the benchmark; the reason is kept in the JSON. Abstention questions are marked verified and left to the human, since there is nothing to cite. This is a model check, not an agent: it catches wrong sources and over-reaching answers, not subtle misreadings, which is what the review sheet is for.

## How to look at it

- `data/claude/<slug>-review.md`: every question with its answer, rubric and the opening of each evidence turn; set `verified` to false in the JSON for anything wrong.
- `uv run datasets sample claude:<slug> -n 5 --type …`: random verified questions with full provenance, the cited turns' ids, dates, user text and assistant reply, and the stale turns for updates. `uv run datasets stats claude:<slug>` gives the size and the questions per ability.
- `data/claude/<slug>.json`: sessions with turns, the facts (each with its source turns), the questions.

## Measuring recall on it

`memtech.dmm.claude_bench` puts recall arms side by side on one dataset. Each arm builds a context per question. A judge (gpt-4.1-mini) marks each rubric item the context supports and must quote the supporting span; a quote not found in the context does not count. A fact therefore counts wherever the history restates it, not only in the turn the question cites.

```
uv run python -m memtech.dmm.claude_bench contexts claude:<slug>@v2 --arm exchange   # the plugin's own recall
uv run python -m memtech.dmm.claude_bench contexts claude:<slug>@v2 --arm segment    # pieces of ≤600 characters
uv run python -m memtech.dmm.claude_bench adopt claude:<slug>@v2 --arm graph --rows <graph QA rows>
uv run python -m memtech.dmm.claude_bench judge claude:<slug>@v2 --arm exchange
uv run python -m memtech.dmm.claude_bench report claude:<slug>@v2 --arms exchange graph
uv run python -m memtech.dmm.claude_bench qa claude:<slug>@v2 --arm exchange         # rows for the QA harness
```

A dataset also loads as `claude:<slug>@v2+exchange` (each turn scored with its reply, as the plugin scores it) or `+segment` (pieces). The memory graph then scores the same items the flat arm scores. Run the QA harness on these rows with `--env.taskset.split all`.

## Running the memory on it

The variant `claude:<slug>` loads through `data.load`, so every existing tool works: `memgraph.attach build claude:<slug> --mode titles` writes the ledger, `dmm.run bm25 / filter jev --gran turn|stopics` scores it, `memgraph.evaluate qa --variant claude:<slug> --live` builds graph rows, `dmm.qa build` the flat rows, and the usual eval config judges them.

## Lessons from the first builds

The first three builds (this repository with a gpt-4.1-mini writer; the largest local project with Sonnet, once with every turn and once with typed turns only) were deleted on 2026-12-06 as too noisy to confirm a repair. What they taught:

- Sonnet writes better questions than gpt-4.1-mini. They name what they ask about and read like the user asking; gpt-4.1-mini let broken questions through verification.
- Turns nobody typed (hook feedback, task notifications, teammate relays, compaction summaries) produce noise facts and wrong dates. They are dropped by default now.
- The verifier reads only the cited turns, so it misses what a human pass catches: one attribute worded differently across facts, which gives one update question several "current" answers; a one-off instruction applied to an unrelated request; an abstention question whose answer the history states elsewhere.
- A working transcript restates its facts many times. A hit on the cited turn understates recall, and a miss overstates loss (`06-real-transcript-gap.md`).
- Rebuilding a project under the same name leaves the rows cached from the old build looking valid. Give every build its own `@version`.

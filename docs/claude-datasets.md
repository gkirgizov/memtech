# Memory benchmarks from Claude Code projects

Real multi-session work as a memory benchmark: a project's transcripts under `~/.claude/projects/<slug>/` become a history, typed facts are extracted from it, questions of six of BEAM's abilities are synthesized from the facts with their evidence turns, each question is checked against the turns it cites, and a review sheet lets the person who lived the sessions strike what is wrong. Everything stays under `data/claude/` (git-ignored); transcripts never enter the repository.

```
uv run python -m memtech.dmm.claude_sessions stats --project=<slug>   # size and cost, free
uv run datasets build claude:<slug>[@<version>]                        # dataset + review sheet
uv run datasets sample claude:<slug> -n 5 [--type knowledge_update]
```

`uv run datasets` lists every benchmark on disk, BEAM, LoCoMo and LongMemEval included, and `stats` and `sample` work on any of them.

The writer is the local `claude -p` with sonnet at high effort, four calls at a time, on your Claude subscription. Each call is a bare model call: no tools, settings, hooks, CLAUDE.md or saved session. `--openrouter openai/gpt-4.1-mini` writes through OpenRouter instead, with the key from `.env`. A `@<version>` suffix keeps several builds of one project side by side; it loads as `claude:<slug>@<version>`.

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

## Running the memory on it

The variant `claude:<slug>` loads through `data.load`, so every existing tool works: `memgraph.attach build claude:<slug> --mode titles` writes the ledger, `dmm.run bm25 / filter jev --gran turn|stopics` scores it, `memgraph.evaluate qa --variant claude:<slug> --live` builds graph rows, `dmm.qa build` the flat rows, and the usual eval config judges them.

## First numbers (2026-10-03)

| project | writer | sessions | turns | characters | facts | questions (verified) | build |
|---|---|---|---|---|---|---|---|
| memtech (this repo) | gpt-4.1-mini | 2 | 96 | 0.4M | 199 | 30 (27) | $0.05 |
| ARC-AGI-3-Kaggle-Starter@sonnet, all turns, event ordering, old verifier | claude -p sonnet, high | 14 | 956 | 2.8M | 1,910 | 42 (26) | 10 min |
| ARC-AGI-3-Kaggle-Starter, typed turns only | claude -p sonnet, high | 11 | 324 | 0.8M | 737 | 32 (29) | 6 min |

Across the 22 local projects there are about 1,400 typed turns; most projects are too short to carry questions.

Sonnet writes better questions than gpt-4.1-mini did: they name what they ask about, read like the user asking, and its abstention questions are specific to the project. The gpt-4.1-mini build of ARC passed 35 of 38 through verification, broken ones included, and was deleted. Dropping the harness-produced turns removed the questions about `/context` dumps, hook feedback and compaction summaries, and the verifier's three rejections on the cleaned build are all right (a plan pairing that is not an update, a date off by a day, a stale pair with no earlier value). Reading the 29 verified questions against their turns: information extraction, temporal reasoning and summarization are sound; two of six instruction-following questions apply a one-off or domain-specific instruction to an unrelated request.

What the verifier cannot see is what remains wrong, because it only reads the cited turns:
- Four of the six update questions ask for the current commit of `dev`, each pairing a different earlier and later turn, so they give four different "current" answers. Only one is the latest, and that one was rejected because its earlier turns name no commit. Facts about one attribute land in different groups when the extractor words the attribute differently, and each group has its own "latest".
- One of six abstention questions asks for the pod's hourly rate, which the history states.

Both need the verifier to look beyond the cited turns: retrieve the history's turns on the question's topic and check that nothing later supersedes an update's answer, and that nothing answers an abstention question.

<h1 align="center">memtech</h1>

<p align="center">
  <b>Agent memory that decides what matters when you ask, not when you store.</b><br>
  Nobody knows in advance what will matter later. So it doesn't guess.
</p>

<p align="center">
  <a href="https://github.com/gkirgizov/memtech/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/gkirgizov/memtech/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/idea-dark.svg">
  <img alt="Two timelines. Most memory decides while storing: it keeps what looks important before any question exists, so the detail needed later is not there when the question arrives. memtech keeps every message as written and decides when the question arrives, so the detail is found." src="docs/img/idea-light.svg">
</picture>

Most agent memory extracts, summarizes and indexes each message as it arrives, before anyone has asked a question. That works when the task is narrow enough to predict the questions. memtech keeps every message as written, and when a question comes, a small model checks each one against it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/omnimemeval-dark.svg">
  <img alt="OmniMemEval scores of every memory system on LoCoMo, LongMemEval-S and BEAM-100K. memtech is 1st of 20 with 91.8, 2nd of 18 with 90.4 and 5th of 16 with 71.2." src="docs/img/omnimemeval-light.svg">
</picture>

**1st of 20, 2nd of 18, 5th of 16** on [OmniMemEval](https://github.com/MemTensor/OmniMemEval), a public test bench for agent memory. That is ahead of Mem0, Zep and Letta on all three boards, narrowly on BEAM. The top few on each board are close enough to call a tie, and the memtech rows are our own run. [All the numbers](docs/leaderboard.md).

## Try it in Claude Code

```bash
claude plugin install memtech --marketplace gkirgizov/memtech
```

Claude now remembers your earlier sessions in each project. Your first message in a new session arrives with the past exchanges that matter for it, and Claude can look up more whenever it needs to.

It needs [uv](https://docs.astral.sh/uv/) and an [OpenRouter key](https://openrouter.ai/keys) in `OPENROUTER_API_KEY`. A lookup costs about 3 cents per thousand stored exchanges. Past about a hundred exchanges, the plugin also writes short notes on your sessions in the background and looks things up through them: a fifth of the cost at 335 exchanges, less as the history grows. Sessions and notes are kept in `~/.memtech`. Delete the folder to forget everything.

<details>
<summary>Options</summary>

- `/plugin configure memtech@memtech` stores the key in Claude Code instead of the environment.
- `MEMTECH_AUTO_RECALL=0` turns off the lookup on the first message and keeps the tool.
- The same lookup runs in a terminal, from a project folder: `uvx --from git+https://github.com/gkirgizov/memtech memtech-memory recall "question"`.

</details>

## What deciding late buys you

- **Nothing is forgotten by mistake.** No step decides at storage what is worth keeping. The detail you need next month is still there, in the exact words.
- **It doesn't need to know your task.** No schema to design, no prompt telling it what to extract.
- **Nothing to set up.** No database, no embeddings, no background jobs. Storing a message is appending it.
- **Fast and cheap.** About 2 seconds per lookup, up to a million tokens of history. A tenth of a cent at 100k tokens, under half a cent at a million.
- **Honest about doubt.** Every result comes with the probability that it is relevant. When nothing fits, it says so.

We tested deciding early too: a model that predicts at storage time what will be needed. It worked on one benchmark and did no better than chance on the other.

## What it costs

- **The work moves to the question.** Each lookup reads the history, so cost grows with it: 8 cents at ten million tokens when it reads everything. The plugin's notes cut that to a fraction, and keep the decision at the question.
- **Some things are worth preparing.** Standing instructions ("always use metric") and totals over many scattered facts did better in our tests with some work at storage time. The plugin does neither yet.
- **It loses track of order.** "Which came first?" is the question it misses most: 34 out of 100 on BEAM.
- **Your messages go to hosted models.** Lookups run on TypeSafe's Jev through OpenRouter, and the notes are written by Gemini Flash-Lite there. The open model we tried in place of Jev did worse than keyword search.
- **The plugin is new.** It works end to end in real sessions. Its answers have not been benchmarked the way the core has.

## What's next

Deciding late does not have to mean reading everything. Every message is kept as written, so an index can be built over the messages at any time, and rebuilt or thrown away without losing anything. The memory graph groups messages by session and topic, so a lookup can skip most of the history. Relevance is still judged only when the question comes.

On a ten-million-token conversation it answered as well as reading everything, at a twentieth of the cost. On a real coding project of 335 exchanges it answers almost as well as reading everything, from a fifth of the tokens. The plugin now switches to it once a project's history is long enough to pay. That rests on one real project and 57 questions. What it misses is a result whose prompt said little, like "continue".

## Go deeper

- [The summary](07-summary.md): eight days of experiments in one report. What worked, what did not, what is open.
- [The leaderboard](docs/leaderboard.md): every result next to published systems, with the conditions of each.
- [The journal](JOURNAL.md): the reasoning behind each step, newest first.
- [The memory graph, part by part](docs/components.md): each piece and the run that measured it.
- The field: [rival systems](docs/rival-systems.md), [how memories get inspected](docs/memory-inspection.md), [the market](docs/memory-market.md).
- [Where the project started](00-background-native-memory.md): memory learned inside the model itself, and [the test harness planned for it](docs/foundation-plan.md).

<details>
<summary><b>Run the research yourself</b></summary>

The decision-model track runs on a Mac against APIs. The filter (TypeSafe's Jev) and the writers go through OpenRouter, with the key in `.env` as `OPENROUTER_API`. Answering and judging go through Prime Inference (`prime login`), in the QA environment under `environments/longmemeval_dmm`.

```bash
uv sync --group dev --group dmm
hf download xiaowu0162/longmemeval-cleaned --repo-type dataset --local-dir data/longmemeval
hf download Mohammadta/BEAM --repo-type dataset --local-dir data/beam
hf download Mohammadta/BEAM-10M --repo-type dataset --local-dir data/beam10m
curl -L --create-dirs -o data/locomo/locomo10.json https://raw.githubusercontent.com/snap-research/locomo/main/data/locomo10.json
uv run datasets                       # benchmarks on disk
uv run datasets sample beam-1m -n 3   # questions with their evidence
just test                             # CPU tests
```

`results/runs.jsonl` records every run's command and commit. `scripts/omnimemeval-memtech.patch` adds this memory to [OmniMemEval](https://github.com/MemTensor/OmniMemEval) (at `f231d8c`) as the `memtech` backend, configured by `MEMTECH_REPO`, `MEMTECH_STATE_DIR` and `MEMTECH_FORMAT` (`lme`, `beam` or `locomo`). `uv run datasets build claude:<slug>` turns one of your own Claude Code projects into a memory benchmark ([`docs/claude-datasets.md`](docs/claude-datasets.md)).

    src/memtech/dmm/                  filter clients, benchmark loaders, retrieval arms, QA rows, the Claude-project dataset tool
    src/memtech/memory/               the Claude Code plugin: store, recall, MCP server and hooks (manifest in .claude-plugin/)
    src/memtech/memgraph/             the memory graph: store, writer, walk, read path, calibration, evaluation
    environments/                     the QA environment that answers and judges
    configs/  results/                run configs; small committed results and the runs.jsonl registry
    docker/  skypilot/  third_party/  the architecture harness: images, launch specs, zoology and flame
    scripts/                          the OmniMemEval backend patch and the generators of the two figures above
    tests/                            CPU only

</details>

## License

MIT. See [`LICENSE`](LICENSE).

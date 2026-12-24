<h1 align="center">memtech</h1>

<p align="center">
  <b>Agent memory that decides what matters when you recall, not when you store.</b><br>
  Nobody knows in advance what will matter later. So it doesn't guess with similarity heuristic.
</p>

<p align="center">
  <a href="https://github.com/gkirgizov/memtech/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/gkirgizov/memtech/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/recall-dark.svg">
    <img alt="An animation. Nine kept messages are drawn as bars. A question is typed: which port did we pick? Each message gets a probability of answering it, and the two that score high show their exact words. Two more questions follow, and other messages answer them." src="docs/img/recall-light.svg">
  </picture>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/idea-dark.svg">
  <img alt="Two timelines. Most memory decides while storing: it keeps what looks important before any question exists, so the detail needed later is not there when the question arrives. memtech keeps every message as written and decides when the question arrives, so the detail is found." src="docs/img/idea-light.svg">
</picture>

Most agent memory extracts, summarizes and indexes each message as it arrives, before anyone has asked a question. That works when the task is narrow enough to predict the relevant contexts. memtech keeps every message as written, and when a question comes, a small decision model retrieves contextually relevant data.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/omnimemeval-dark.svg">
  <img alt="OmniMemEval scores of every memory system on LoCoMo, LongMemEval-S and BEAM-100K. memtech is 1st of 20 with 91.8, 2nd of 18 with 90.4 and 5th of 16 with 71.2." src="docs/img/omnimemeval-light.svg">
</picture>

**1st of 20, 2nd of 18, 5th of 16** on [OmniMemEval](https://github.com/MemTensor/OmniMemEval), a public test bench for agent memory. That is ahead of Mem0, Zep and Letta on all three boards, narrowly on BEAM. The top few on each board are close enough to call a tie, and the memtech rows are our own run. [All the numbers](docs/leaderboard.md).

## Explore your memory graph

Run `/memtech:graph` in Claude Code or `memtech-service graph` from a shared
Codex or Grok project. The browser opens a local, read-only view. Move between
levels, follow related records and open the saved prompt and reply behind each
exchange. See the [graph controls](graph-ui/README.md) and the
[v0.4.0 demo and walkthrough](https://github.com/gkirgizov/memtech/releases/tag/v0.4.0).

## Share memory between Codex and Grok

[Install the shared macOS service](docs/shared-memory.md) to carry decisions between agents in the same project. It stores new prompts and final replies locally and uses OpenRouter for recall and indexing.

[Try the optional combined graph reader](docs/shared-memory.md#optional-combined-graph-reader-in-031) for longer histories. It adds a paid indexing step.

## Try it in Claude Code

```bash
claude plugin install memtech --marketplace gkirgizov/memtech
```

For an existing installation, run `claude plugin update memtech@memtech` and restart Claude Code.

Claude now remembers your earlier sessions in each project. Your first message in a new session arrives with the past exchanges that matter for it, and Claude can look up more whenever it needs to.

It needs [uv](https://docs.astral.sh/uv/) and an [OpenRouter key](https://openrouter.ai/keys) in `OPENROUTER_API_KEY`. A lookup costs about 3 cents per thousand stored exchanges. Past about a hundred exchanges, the plugin also writes short notes on your sessions in the background and looks things up through them, so a lookup's cost stops growing with the history. Sessions and notes are kept in `~/.memtech`. Delete the folder to forget everything.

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

- **The work moves to the recall stage.** Each lookup reads the history graph, so cost grows with it: 8 cents at ten million tokens when it reads everything. The plugin's notes cut that to a fraction, and keep the decision at the question.
- **Some things are worth preparing.** Standing instructions ("always use metric") and totals over many scattered facts did better in our tests with some work at storage time. The plugin does neither yet.
- **Your messages go to hosted models.** Lookups run on TypeSafe's Jev through OpenRouter, and the notes are written by Gemini Flash-Lite there. The open model we tried in place of Jev did worse than keyword search.

## What's next

Deciding late does not have to mean reading everything. Every message is kept as written, so an index can be built over the messages at any time, and rebuilt or thrown away without losing anything. The memory graph groups messages by session and topic, so a lookup can skip most of the history. Relevance is still judged only when the question comes.

On a ten-million-token conversation it answered as well as reading everything, at a twentieth of the cost. The plugin now switches to it once a project's history is long enough to pay. It has not been measured on coding sessions yet.

## Go deeper

- [The summary](07-summary.md): eight days of experiments in one report. What worked, what did not, what is open.
- [The leaderboard](docs/leaderboard.md): every result next to published systems, with the conditions of each.
- [The journal](JOURNAL.md): the reasoning behind each step, newest first.
- [The memory graph, part by part](docs/components.md): each piece and the run that measured it.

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

`results/runs.jsonl` records every run's command and commit. `scripts/omnimemeval-memtech.patch` adds this memory to [OmniMemEval](https://github.com/MemTensor/OmniMemEval) (at `f231d8c`) as the `memtech` backend, configured by `MEMTECH_REPO`, `MEMTECH_STATE_DIR`, `MEMTECH_FORMAT` (`lme`, `beam` or `locomo`) and `MEMTECH_BACKEND` (`flat`, or `graph` for the memory graph the plugin uses on long histories).

    src/memtech/dmm/                  filter clients, benchmark loaders, retrieval arms, QA rows
    src/memtech/memory/               the Claude Code plugin: store, recall, MCP server and hooks (manifest in .claude-plugin/)
    src/memtech/memgraph/             the memory graph: store, writer, walk, read path, calibration, evaluation
    environments/                     the QA environment that answers and judges
    configs/  results/                run configs; small committed results and the runs.jsonl registry
    docker/  skypilot/  third_party/  the architecture harness: images, launch specs, zoology and flame
    scripts/                          the OmniMemEval backend patch and the generators of the three figures above
    tests/                            CPU only

</details>

## License

MIT. See [`LICENSE`](LICENSE).

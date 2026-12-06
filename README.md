# memtech

**Memory for LLM agents that judges instead of searching.** On every question, a decision model reads the stored messages and returns, for each one, a calibrated probability that it holds what the question needs. No embeddings, no index, no fact extraction: a message is searchable the moment it is stored.

In [OmniMemEval](https://github.com/MemTensor/OmniMemEval), where every memory system runs under the same answerer and judge, that one step ranks **first of 20 on LoCoMo, second of 18 on LongMemEval-S and fifth of 16 on BEAM-100K**, with about 4k tokens of context per question.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/omnimemeval-dark.svg">
  <img alt="OmniMemEval scores against tokens of memory context per question for every system, one panel each for LongMemEval-S, BEAM-100K and LoCoMo; memtech sits at the top left of the first and last and in the leading group of the second." src="docs/img/omnimemeval-light.svg">
</picture>

The leaders on each benchmark sit within sampling noise of each other, except Maasv's five-point lead on BEAM-100K. We ran our own rows; OmniMemEval's authors have not reviewed them. Every row and its conditions: [`docs/leaderboard.md`](docs/leaderboard.md).

## Try it in Claude Code

```bash
claude plugin install memtech --marketplace gkirgizov/memtech
```

Your earlier sessions in a project become its memory. The first prompt of each session gets the exchanges that bear on it, and Claude calls `recall` when it needs more. It needs [uv](https://docs.astral.sh/uv/) and an [OpenRouter key](https://openrouter.ai/keys), exported as `OPENROUTER_API_KEY` or saved with `/plugin configure memtech@memtech`.

- A session is copied to `~/.memtech` when it ends, so it outlives Claude Code's transcript cleanup. Delete that folder to forget.
- Exchanges rated at p 0.3 or more go into the context, up to 16k characters.
- `MEMTECH_AUTO_RECALL=0` turns off the first-prompt recall and keeps the tool. The same recall runs in a terminal: `uvx --from git+https://github.com/gkirgizov/memtech memtech-memory recall "question"`.

## What you get

| | |
|---|---|
| **Accuracy** | 91.8 on LoCoMo, 90.4 on LongMemEval-S, 71.2 on BEAM-100K, under OmniMemEval's answerer and judge |
| **Small context** | about 4k tokens per question reach the answerer, the fewest among the leaders on LongMemEval-S and BEAM-100K |
| **Latency** | about 2 s per recall up to 1M tokens of history: one round of parallel requests. At 10M a flat read takes 18 s, a graph read 2 s |
| **Cost** | $0.042 per million tokens read: about $0.001 per question at 100k tokens of history, $0.004 at 1M, $0.08 at 10M ($0.009 with the graph) |
| **Writes** | free and instant: storing a message is appending it |
| **Setup** | one command in Claude Code. No database and no embedding model: the memory is a folder of JSON files |
| **Confidence** | calibrated probabilities (ECE 0.02). A low top score means nothing relevant is stored, so the memory can say so |
| **Inspectable** | recall returns stored messages verbatim, each with its probability. Nothing is paraphrased |

## Where it falls short

- **Reading cost grows with history.** The flat filter reads every stored message on every question: at 10M tokens of history that is 1.8M tokens and 18 s per question. The memory graph reads an eighth of that in 2 s and matched flat on BEAM-1M, LoCoMo and one BEAM-10M conversation, but lost on a real Claude Code project and is not in the plugin.
- **Order and time are its weakest abilities:** 34 on BEAM's event ordering, 60 on temporal reasoning.
- **Your text leaves the machine.** Each recall sends stored messages to TypeSafe's Jev through OpenRouter. The open clone we tried, Kev-0.8B, ranks below BM25 on its own.
- **The plugin reads replies too.** In coding sessions results live in the assistant's replies, so the plugin judges each prompt with its reply. The benchmark runs judged the user's messages alone, so this variant is not benchmarked.

## How it works

A question and up to 256 stored messages go into one request to the decision model, which returns a probability for each message. The messages are ranked by that probability and fill a 16k-character context in order. That is the whole read path, the *flat filter*, and it is what the numbers above measure.

On top of it, the research built a memory graph: blocks, sessions and topic threads written at storage time, so a read scores only the parts likely to matter. At 1M tokens of history it reaches the flat filter's accuracy with 38k filter tokens instead of 105k; on one 10M conversation, with 212k instead of 1.82M. It is research code and not part of the plugin. [`07-summary.md`](07-summary.md) tells the whole story, negative results included.

## The research

| | |
|---|---|
| [`00-background-native-memory.md`](00-background-native-memory.md) | the founding report: memory learned inside the model, design laws, a hypothesis ladder |
| `01`–`06` | the decision-model memory track, in the order it ran |
| [`07-summary.md`](07-summary.md) | that track in one report: what worked, what did not, what is open |
| [`JOURNAL.md`](JOURNAL.md) | the reasoning behind each step, newest first |
| [`docs/leaderboard.md`](docs/leaderboard.md) | every result, next to published systems under their stated conditions |
| [`docs/components.md`](docs/components.md) | each part of the memory graph, its default, and the run and commit that measured it |
| [`docs/rival-systems.md`](docs/rival-systems.md), [`docs/memory-inspection.md`](docs/memory-inspection.md), [`docs/memory-market.md`](docs/memory-market.md) | surveys of other memory systems |
| [`docs/foundation-plan.md`](docs/foundation-plan.md) | a benchmark harness for memory architectures, built for the founding report's program and not yet run |

## Running it

The decision-model track runs on a Mac against APIs. The filter (TypeSafe's Jev) and the writers go through OpenRouter, with the key in `.env` as `OPENROUTER_API`. Answering and judging go through Prime Inference (`prime login`), in the QA environment under `environments/longmemeval_dmm`.

```bash
uv sync --group dev --group dmm
hf download xiaowu0162/longmemeval-cleaned --repo-type dataset --local-dir data/longmemeval
hf download Mohammadta/BEAM --repo-type dataset --local-dir data/beam
curl -L --create-dirs -o data/locomo/locomo10.json https://raw.githubusercontent.com/snap-research/locomo/main/data/locomo10.json
uv run datasets                       # benchmarks on disk
uv run datasets sample beam-1m -n 3   # questions with their evidence
just test                             # CPU tests
```

`results/runs.jsonl` records every run's command and commit. `scripts/omnimemeval-memtech.patch` adds this memory to [OmniMemEval](https://github.com/MemTensor/OmniMemEval) (at `f231d8c`) as the `memtech` backend, configured by `MEMTECH_REPO`, `MEMTECH_STATE_DIR` and `MEMTECH_FORMAT` (`lme`, `beam` or `locomo`). `uv run datasets build claude:<slug>` turns one of your own Claude Code projects into a memory benchmark ([`docs/claude-datasets.md`](docs/claude-datasets.md)).

## Layout

    src/memtech/dmm/                  filter clients, benchmark loaders, retrieval arms, QA rows, the Claude-project dataset tool
    src/memtech/memory/               the Claude Code plugin: store, recall, MCP server and hooks (manifest in .claude-plugin/)
    src/memtech/memgraph/             the memory graph: store, writer, walk, read path, calibration, evaluation
    environments/                     the QA environment that answers and judges
    configs/  results/                run configs; small committed results and the runs.jsonl registry
    docker/  skypilot/  third_party/  the architecture harness: images, launch specs, zoology and flame
    scripts/                          the OmniMemEval backend patch and the generator of the chart above
    tests/                            CPU only

## License

MIT, see [`LICENSE`](LICENSE).

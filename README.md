# memtech

Research on long-term memory for LLMs that stays cheap and fast as history grows.

Most of the work so far is one track, decision-model memory. A model that judges stored items against a question, with calibrated probabilities, serves as the retrieval step. In OmniMemEval's shared harness that step alone ranks first of 20 systems on LoCoMo, second of 18 on LongMemEval-S and fifth of 16 on BEAM-100K, with about 4k tokens of context per question. A memory graph around it scores only a fraction of the history. On BEAM-1M and LoCoMo the graph matches scoring every message at a third of the tokens, about $0.002 and 2 seconds per question. On a real Claude Code project it does not transfer yet. Start with [`07-summary.md`](07-summary.md), negative results included.

## What is here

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
    src/memtech/memgraph/             the memory graph: store, writer, walk, read path, calibration, evaluation
    environments/                     the QA environment that answers and judges
    configs/  results/                run configs; small committed results and the runs.jsonl registry
    docker/  skypilot/  third_party/  the architecture harness: images, launch specs, zoology and flame
    tests/                            CPU only

## License

MIT, see [`LICENSE`](LICENSE).

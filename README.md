# memtech

R&D program on native (in-loop learned) memory for LLMs. The founding background report is
[`00-background-native-memory.md`](00-background-native-memory.md); numbered research reports
live at the repo root.

This repo currently holds the **foundation layer**: a calibrated benchmark harness with
baselines of existing architectures, assembled from the field's standard open-source stack.
No models of our own design, no invented benchmarks — the point is that any new memory
mechanism later plugs in as one more row in an already-trusted comparison.
The full plan with verified stack facts is in [`docs/foundation-plan.md`](docs/foundation-plan.md).

## Stack (all reused, pinned)

| Role | Tool |
|---|---|
| Synthetic memory batteries (MQAR) | [zoology](https://github.com/HazyResearch/zoology) (submodule, pristine pin) |
| Architectures | [flash-linear-attention](https://github.com/fla-org/flash-linear-attention) 0.5.2 |
| Pretraining | [flame](https://github.com/fla-org/flame) (our fork carries known pin patches) |
| LM-quality + long-context evals | lm-evaluation-harness 0.4.12 (`ruler`, `babilong`, zero-shot battery) |
| KV-budget frontier | [kvpress](https://github.com/NVIDIA/kvpress) 0.5.4 |
| Orchestration | SkyPilot (RunPod + Prime Intellect), W&B, checkpoints on R2 |

## Layout

    00-*.md            research reports (root-level, numbered)
    configs/           experiment configs, each tool's native format
    docker/            train + eval image definitions (the pin set lives here)
    docs/              runbook, plug-in checklist (new_arch.md), decisions, cost ledger
    results/           small committed summaries + runs.jsonl provenance registry
    scripts/           thin executable glue (lm-eval wrapper, dataset freeze, ...)
    skypilot/          launch specs per workload
    src/memtech/       thin library glue (registry, analysis) — nothing framework-like
    src/memtech/dmm/   decision-model memory track: filter clients, benchmarks, claude_* (your Claude Code projects as memory benchmarks, see docs/claude-datasets.md; `uv run datasets` lists, sizes and samples every benchmark)
    src/memtech/memgraph/  the memory graph: store, walk, soft read path, writer, evaluation
    tests/             CPU-only; GPU work never runs locally (no macOS triton)
    third_party/       submodules: zoology (upstream pin), flame (our fork)

## Local dev (macOS)

The training stack cannot install on macOS (no triton wheels). Local work is configs,
CPU tests, and analysis; all GPU work runs on cloud via SkyPilot.

    uv sync --group dev --group synth   # dev tools + zoology CPU path
    just test                           # CPU-only test suite
    just lint

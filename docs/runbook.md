# Runbook

Operational truth for the foundation harness. Every acceptance claim below must exist as
an exact command + output path recorded in `results/runs.jsonl`. Statuses: `[ ]` pending,
`[x]` done + registry run_id.

## Environments

| Where | What runs | How |
|---|---|---|
| Mac (local) | configs, CPU tests, analysis | `uv sync --group dev --group synth` |
| RunPod Community 4090 | dev/debug, zoology pool | SkyPilot `skypilot/dev.yaml` / `zoology-pool.yaml` |
| Prime Intellect spot 8×H100 | 340M matrix (non-anchor rows) | SkyPilot managed jobs, `skypilot/train-340m.yaml` |
| On-demand 8×H100 | 2 anchor rows (transformer++, gla) | same yaml, `use_spot: false` |
| Modal (free credits) | A0 + post-train T1 batteries; weekly image smoke | `scripts/` (P1) |

Images: `ghcr.io/gkirgizov/memtech-train`, `ghcr.io/gkirgizov/memtech-eval` (defs in
`docker/`). No per-pod pip resolution, ever. Remote dev mode: git push → pull on pod
(single documented mode; no hand-rsync).

## Pin set (P1 resolves exact SHAs; recorded here + in images)

- fla `flash-linear-attention[cuda]==0.5.2`; requires `import fla.models` for HF
  registration (flame issue #52) — always go through `scripts/lm_eval_fla.py`.
- flame: fork `gkirgizov/flame@memtech` (carries #52 workaround, `datasets==4.5.0` pin
  per #53); torchtitan pinned `@0b44d4c` inside the train image.
- flash-attn: prebuilt wheel `v2.8.3.post1+cu12torch2.7cxx11abiTRUE-cp311` (URL in
  `docker/train.Dockerfile`; required by fla attention layers at train AND inference —
  eval image includes it too; image build smoke-imports it to catch ABI drift).
- Tokenizer: from `fla-hub/gla-340M-15B` (bundled, ungated, matches anchor checkpoint).
- All HF checkpoints referenced with pinned `revision=`.

## Drills (rerun after ANY pin/image change)

- [ ] kill/resume on real spot: preempt mid-run, verify auto-recovery + loss-curve
      continuity + dataloader position (flame mid-iteration resume).
- [ ] kill DURING checkpoint write: verify clean resume from checkpoint N-1.
      (Checkpoints go local-NVMe → post-write sync to R2; retain last 2. Never DCP
      directly onto a FUSE bucket mount.)
- [ ] DCP → HF → lm-eval roundtrip on a smoke checkpoint.
- [ ] batch-equivalence: bs=1 vs bs=8 generation on one fla checkpoint (left-padding vs
      recurrent state). If diverging: force bs=1 for recurrent generation tasks, record
      throughput cost here.

## Acceptance gates

- [ ] A0: fla-hub battery numbers reproduced (commands + diffs recorded). Tolerance for
      P3 is DERIVED from the spread measured here — write it down: `tolerance = ___`.
- [ ] P1: per-arch tokens/sec table + projected $/run in `docs/cost-ledger.md` before any
      P3 launch.
- [ ] P2: figure-corner cells match published qualitative orderings.
- [ ] P3: transformer++ vs paper table → gate; GLA ≈ fla-hub/gla-340M-15B identity
      check → gate; then parallel spot runs.
- [ ] P4: kvpress leaderboard anchor cell matched before the 1B/3B grid.
- [ ] P5: rwkv7 onboarded end-to-end by following `docs/new_arch.md` alone.

## Provenance rules

1. Registry row (`results/runs.jsonl` via `memtech.registry`) BEFORE interpreting any run.
2. Cost ledger updated the same day compute is spent (`docs/cost-ledger.md`); RunPod
   community pod history evaporates — don't defer.
3. W&B: entity = ___ (decide before P2; sweep runs can't be bulk-migrated), project
   `memtech-foundation`, scalars only — artifacts go to R2/HF.
4. Frozen dataset: `scripts/freeze_slimpajama_subset.py` manifest hash goes in every
   train-run registry row; pinned seed + world size across all matrix runs.

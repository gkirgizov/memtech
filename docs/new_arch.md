# Onboarding a new architecture (plug-in contract)

A checklist, deliberately NOT a config meta-framework. Each step uses the tool's native
config format. Rehearsed end-to-end on rwkv7 in P5; keep this document in sync with what
that rehearsal actually required.

## Steps

1. **Layer.** The mechanism exists as an importable module following fla layer
   conventions (`__init__(d_model, ...)`, forward over `(B, T, D)`, optional recurrent
   state API). If it's in fla already, done. If custom: lives in its own package or
   `src/memtech_arch/` (never inside third_party/).
2. **T2 synthetics.** Add a zoology config in `configs/zoology/` referencing the mixer by
   dotted path — `ModuleConfig(name="fla.layers.rwkv7.RWKV7Attention", kwargs={...})` or
   your module's path. Zoology resolves arbitrary import paths; no adapter code.
   Run the smoke cell first (1 run), then the figure-corner cells, then the focused grid.
3. **Training config.** `configs/flame/<arch>_340m.json` (HF-style model config) — diff it
   against the nearest shipped flame example (`third_party/flame/configs/`) and record the
   diff in the PR; recipe drift (init, LR, warmup, batch, ctx) enters here.
   If the model class is not in fla: register via flame `custom_models/` (see the rwkv7
   rehearsal notes below for the alias mechanics).
4. **Smoke train.** ~125M / 0.5B tokens on one GPU with the train image. Gate: loss curve
   sane vs transformer++ smoke; tokens/sec recorded; projected $/run to cost ledger.
5. **340M run.** `skypilot/train-340m.yaml` with the arch config; frozen dataset manifest,
   pinned seed + world size (same as matrix). Registry row first.
6. **Evals.** T1 battery + T3 (PG-19 loss-vs-position, extrapolation, babilong short) via
   `scripts/lm_eval_fla.py`. Dynamic-range gate: a task only counts for this model class
   if the baseline set shows spread on it; otherwise mark out-of-range, don't report.
7. **Report row.** Append to the current results doc with: anchor status (paper row?
   third-party band? unanchored-informational?), deviations, cost.

## Anchor policy

Rows without a published number to check against are marked `informational` in the
results table and never used to debug the harness. Calibration rows (with anchors) are
the only ones that gate infra changes.

## rwkv7 rehearsal notes (P5)

_To be filled during the rehearsal; whatever friction appears here becomes a checklist fix._

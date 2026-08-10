# Experiment configs

Each tool keeps its NATIVE format — no unifying config layer (docs/new_arch.md).

- `flame/` — HF-style model JSONs (`<arch>_340m.json`) + the shared job TOML. Every
  hand-authored model JSON is diffed against the nearest shipped example in
  `third_party/flame/configs/` before first use; the diff goes in the PR.
- `zoology/` — python sweep configs launched with `python -m zoology.launch <file> -p`.
  Naming: `smoke.py`, `figure_corners.py`, `grid_dmodel_kv.py`.
- `kvpress/` — yaml configs for its evaluation harness (P4).
- `lm_eval/` — recorded task lists / metadata snippets (length sweeps) so eval commands
  are reproducible from the repo alone; invoked via `scripts/lm_eval_fla.py`.

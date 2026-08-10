# Decisions log

One line of context each; full rationale in `docs/foundation-plan.md`. Newest last.

- **D1** (2026-08-10) Stack = field's de-facto standard: zoology + fla/flame + lm-eval +
  kvpress. Verified no branded "linear-attention arena" exists; this battery IS the one
  the 2025–26 architecture literature uses.
- **D2** Calibration anchor = DeltaNet-paper setting (SlimPajama, Mistral-family 32k
  tokenizer from `fla-hub/gla-340M-15B`, 340M/15B tokens). GDN-paper setting (100B tok)
  rejected on cost (~7×).
- **D3** RetNet replaces plain linear_attn in the 340M matrix (anchored + stable vs
  unanchored + divergence-prone); linear_attn stays in T2 synthetics where the Hebbian
  interference floor is actually demonstrated and runs cost cents.
- **D4** Primary hybrid row = DeltaNet+SWA (the paper's own hybrid row), not GDN-H1
  (unanchored twice over). GDN-H1 → backlog.
- **D5** Titans/TTT are wave-1 plug-ins, not foundation baselines: no official Titans
  code; TTT training code JAX-only; a row that can't be calibrated can't de-risk a
  harness. TTT enters T2 now via zoology's upstream `ttt.py`.
- **D6** Two container images (train/eval) on GHCR; no per-pod pip resolution. flash-attn
  in BOTH (fla attention layers require it at inference too).
- **D7** flame is forked (`gkirgizov/flame@memtech`) to carry pin patches; zoology stays a
  pristine upstream pin — forking it would kill the zero-adapter plug-in story.
- **D8** Exactly two GPU providers: RunPod (dev + sweeps) and Prime Intellect spot
  (8×H100); Modal free credits for eval batteries. [user decision]
- **D9** Compute posture: anchor runs on-demand, rest of matrix on spot. [user decision]
- **D10** 340M matrix = core 6 only; GDN-H1/Mamba2/MesaNet/DeltaProduct → backlog via
  `new_arch.md`. [user decision]
- **D11** Checkpoints: local NVMe → post-write R2 sync, retain 2; never DCP onto FUSE
  mounts (corruption on preemption).
- **D12** Frozen tokenized 15B SlimPajama subset with manifest; pinned seed + world size
  across matrix → paired comparisons; P3 tolerance derived from A0 measured spread, not
  chosen a priori.
- **D13** Report-specific evals (value-weighted recall@budget, update-correctness)
  deferred: confirmed absent from public benchmarks; building them now = benchmark
  invention. Future home: zoology generator interface.

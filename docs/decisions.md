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
- **D14** (2026-09-26) DMM track (decision-model memory, `src/memtech/dmm/`): a System One filter
  (Jev or an open clone speaking its wire format) as the retrieval primitive, tested on
  LongMemEval-S gold labels before any QA spend. Jev API first, one GPU day last; open filters
  run locally on the Mac via Kev's MLX backend in the meantime. Plan:
  `~/.claude/plans/this-is-r-d-project-prancy-clover.md`.
- **D15** Fixed dev/test split (seeded, stratified by type, 100 dev): every fitted or chosen knob
  (calibration, packing, thresholds, gist type, answerer) is picked on dev; tables report test.
  Retrieval metrics use LongMemEval's own unit and filter (user turns; 419 scorable questions),
  verified identical to its reference code.
- **D16** The BM25 control is the tokenized/lowercased variant, not the paper's whitespace BM25:
  it is +0.12 turn R@5 stronger on S, and beating a weak control is not evidence.
- **D17** QA answerer = gpt-6-luna, chosen on dev by dynamic range: oracle 0.939 vs no-memory
  0.066, against gemini-2.5-flash-lite's 0.82–0.87 vs 0.071 (its two oracle runs differed by 5
  points; Luna's two oracle runs disagree on 2 of 98 questions). Judge = gpt-5-mini with LongMemEval's per-type prompts,
  byte-identical to `evaluate_qa.py`.

# memtech foundation: benchmark + baselines infrastructure

## Context

The founding report (`00-background-native-memory.md`) defines a hypothesis ladder H0–H8 for in-loop learned LLM memory. Before any hypothesis runs, we need the "H-minus-1" layer: a benchmark harness with baselines of *existing* architectures, built from established open-source components — no models of our own design, no invented benchmarks. Deliverable: a **calibrated** harness where any new memory mechanism later plugs in as one more row. Everything below was verified against live sources on 2026-08-10 (three research agents + one red-team review).

## Decisions taken (positions, marked)

1. **Stack = the field's de-facto standard**, not a bespoke assembly: zoology (MQAR synthetics; fla mixers already upstream), fla+flame (training; reference implementations by the papers' authors), lm-eval 0.4.12 (T1/T3 tasks incl. `ruler`, `babilong`, `longbench2`), kvpress 0.5.4 (KV-budget frontier). Verified: no branded "linear-attention arena" exists; the 2025–26 architecture literature uses exactly this battery.
2. **Calibration anchor = DeltaNet-paper setting** (SlimPajama subset, Mistral-family 32k tokenizer taken from `fla-hub/gla-340M-15B` itself, 340M params / 15B tokens). Forced by economics: the GDN paper's richer table uses 100B tokens (~7× cost). GDN rows therefore have no exact paper anchor — they get an empirical band from third-party checkpoints instead.
3. **Calibrate before spending**: eval harness calibrated on released fla-hub checkpoints (~$5) before any training; training calibrated anchor-first (2 gated runs) before the parallel matrix.
4. **Titans/TTT are wave-1 plug-ins, not foundation baselines.** Verified: fla ships neither; official TTT training code is JAX-only/dormant; Titans has no official code, and "Titans Revisited" used its own reimpl, validated only on MLM/time-series. A row that can't be calibrated can't de-risk a harness. TTT enters T2 immediately via zoology's upstream `ttt.py` mixer; full integration later via flame's `custom_models/` (user-approved reimplementation-as-next-iteration path). MesaNet + DeltaProduct (in fla) are the cheap in-tree relatives of that family.
5. **Report-specific evals stay deferred** (value-weighted recall@budget, update-correctness): confirmed to not exist publicly; building them now = benchmark invention. Extension point: zoology's generator interface (`forgetting_mqar` in-repo is a starting point).

## Tasks & datasets (the central question)

| Track | Measures | Tool (verified) | Scope |
|---|---|---|---|
| T1 LM quality | wikitext ppl, lambada, piqa, hellaswag, winogrande, arc_e/c, boolq, sciq, copa, openbookqa — the exact battery fla's README ships, so our numbers are directly comparable to published fla results | lm-eval 0.4.12 | foundation |
| T2 Synthetic memory | MQAR capacity/interference curves: accuracy vs num_kv_pairs × d_model (state size), `power_a` power-law key→query spacing, distractors; variants compositional/forgetting/stacked in-repo | zoology (fla mixers upstream; Ray launcher; wandb) | foundation |
| T3 Long-context, split by model class (dynamic-range gate) | 340M trained models: PG-19 loss-vs-position (~100-line glue), length-extrapolation to 2–8× train ctx, babilong qa1–5 at 0k–4k. Frozen ≥1B models: full `ruler` length sweeps + babilong to 128k | lm-eval + PG-19 glue | foundation |
| T4 KV-budget frontier | quality vs cache budget {1.0, .5, .25, .1} × presses {no-op, StreamingLLM, SnapKV, ObservedAttention(H2O), TOVA, ExpectedAttention}; the report's §9a "best lazy baseline" null, instantiated | kvpress 0.5.4 + its eval harness + public leaderboard | foundation |
| T5 Multi-session | LongMemEval (GPT-judge), BEAM (public, 128K-min, judge), MemoryArena (preview, frontier-API), LoCoMo (legacy) | — | phase 2, documented |
| T6 Value-weighted recall@budget; update-correctness | the report's §8 gaps | none public (re-confirmed) | deferred; extension point |

Training data: **frozen tokenized 15B-token SlimPajama subset**, materialized once to R2 with a shard manifest + hashes; all runs read the same copy with pinned seed and world size → paired comparisons (seed noise would otherwise eat the acceptance tolerance). PG-19 (HF) as eval-only corpus. Reuse-structured streams (§4) are H3 research, not foundation.

## Baselines

**Track A0 — zero-training eval calibration.** T1 battery on `fla-hub/gla-340M-15B`, `fla-hub/transformer-340M-10B` (harness anchor only — token-count mismatch), `fla-hub/{gla,delta_net,transformer}-1.3B-100B`, all with pinned HF revisions. Acceptance: reproduce **fla's own published battery numbers** (tighter than paper tables — same models, same task list); the measured spread *derives* the P3 tolerance. GDN empirical band: `puigde/gated-deltanet-360M-15B-slimpajama` + `linear-moe-hub/Gated-Deltanet-340M`. Optional: ~6 relevant rows of the m-a-p 1.3B hybrid collection (tagged provenance=unverified).

**Track A — 340M/15B calibration matrix** (fla v0.5.2 via flame; 5 of 6 rows paper-anchored):
1. Transformer++ (anchored; validates data/tokenizer/ctx first)
2. RetNet (anchored; Hebbian+fixed-decay rung — replaces divergence-prone, unanchored linear_attn, which stays in T2 only)
3. GLA (anchored twice: paper row + identity check vs fla-hub/gla-340M-15B — same arch, same recipe, same org)
4. DeltaNet (anchored)
5. DeltaNet + SWA hybrid (anchored — the paper's own hybrid row; fla `attn: {layers, window_size}` config)
6. Gated DeltaNet (unanchored exactly; banded by A0 third-party checkpoints; the program's substrate bet)
(USER DECIDED: core 6 only. GDN-H1/Mamba2/MesaNet/DeltaProduct move to the post-foundation backlog — addable later via the `new_arch.md` checklist. Note Mamba2 still appears in T2 synthetics where runs cost cents.)

**Track A-tiny (T2)**: mixers attention, linear_attn/based, gla, delta_net, gated_delta_net, mamba2 (+ ttt, mesa_net, deltaproduct extended) — staged: (i) reproduce the defining published-figure cells (4–6 cells/mixer), (ii) focused grid d_model × num_kv_pairs, 3 seeds (~400–600 runs), (iii) full 4-axis grid only if a question demands it.

**Track B — frozen-model KV frontier**: Llama-3.2-1B/3B-**Instruct** (+ one exact kvpress-leaderboard anchor cell: Llama-3.1-8B-Instruct + SnapKV at a listed setting = P4 acceptance gate). VRAM caps: 64k ctx (3B) / 32k (8B) on 24GB; longer → 48–80GB card.

## Infrastructure

**Repo** (private `gkirgizov/memtech`): uv + ruff + pytest + pre-commit + GH Actions (CPU-only: config parsing, tokenizer roundtrip, registry; MQAR gen tests if zoology imports CPU-clean — verify import graph, else they run in the Linux eval image). Numbered research reports at root. Layout: `configs/{flame,zoology,kvpress,lm_eval}/` in each tool's native format; `skypilot/*.yaml` per workload; `src/memtech/` thin glue ONLY (frozen-subset script, loss-vs-position with frozen CLI, registry); `tests/`; `docs/` (runbook, new_arch.md, decisions); `third_party/`: **flame as fork** `gkirgizov/flame@memtech` carrying the known patches (`import fla.models`, issue #52; `datasets==4.5.0`, #53; `torchtitan@0b44d4c`) — **zoology as pristine upstream pin, never forked** (dotted-path pluggability is the zero-adapter story).

**Containers (required — no per-pod pip resolution)**: two images on GHCR, `train` (fla 0.5.2[cuda] + flash-attn wheel + flame fork + torchtitan pin) and `eval` (lm_eval[hf] + kvpress + **flash-attn too** — transformer/hybrid rows hard-require it at inference); per-group `uv.lock` + flash-attn wheel URL committed. Weekly Modal job (free credits): `import fla.models` + one forward pass per image — the GPU smoke CPU-CI can't provide.

**Eval correctness glue** (small, tested): `scripts/lm_eval_fla.py` wrapper (lm-eval CLI never does `import fla.models`; trust_remote_code doesn't cover it) + **batch-equivalence check** (bs=1 vs bs=8 generation on one fla checkpoint; left-padding can leak pads into recurrent state → if diverging, force bs=1 for recurrent generation tasks and record cost).

**Cloud**: **two providers only** — RunPod (Community 4090 $0.34/hr: dev box + zoology Ray pool, capped 1–2 GPUs until >70% util confirmed) + Prime Intellect spot (~$8–12/node-hr) or SF Compute (~$18.4) for 8×H100 runs; SkyPilot v0.13 managed jobs. Checkpoints: **local NVMe → post-write sync to R2**, retain last 2 (DCP on FUSE mounts risks corruption on preemption); drill includes kill *during* checkpoint write. Modal free credits assigned: A0 + post-training T1 batteries. Remote-dev mode: git-push-pull to ephemeral pods (one documented mode, no hand-rsync).

**Provenance (fixed at P1, not P5)**: single `runs.jsonl` registry — config hash, repo+submodule SHAs, image tag, dataset manifest hash, HF revisions, lm-eval version+command, cost, wandb URL, artifact paths; ~100-line append/query script. Live cost ledger from first paid run. W&B entity decided before P2 (sweep runs can't be bulk-migrated). Every acceptance claim = exact command + output path. Kill/resume re-drilled after any pin/image change.

**Gated access (P0, day 1)**: request Meta Llama-3.1/3.2 access (hours–days lead time, blocks P4). Tokenizer pulled from `fla-hub/gla-340M-15B` (bundled, ungated, exact match with anchor checkpoint).

## Execution phases (each gated)

- **P0** — scaffold: git init, `gh repo create gkirgizov/memtech --private`, uv env groups {train,eval,synth,dev}, CI, submodule pins, flame fork + patches, Llama access request, W&B entity + HF namespace setup. Gate: CI green.
- **P1** — env + drills (~$30–40): build/push both images; **smoke-matrix all 7 architectures** at ~125M/0.5B tokens on one GPU (~1h each) with diff review of every hand-authored config vs nearest shipped example (retnet/hybrids have no flame examples — hand-authored = where silent recipe drift enters); freeze SlimPajama subset to R2; kill/resume drill **on real spot** incl. mid-checkpoint-write kill; DCP→HF→lm-eval roundtrip; registry live. Gate: per-arch tokens/sec table → projected $/run written to ledger; no P3 launch without it.
- **P1.5 (A0)** — eval calibration (~$5–10, Modal credits): battery on fla-hub checkpoints vs fla's published numbers; batch-equivalence check; GDN band measured; tolerance derived. Gate: harness reproduces published numbers.
- **P2** — zoology staged sweep (~$40–85): per-mixer 1-run smoke vs pinned fla (layer-API drift is chronic), then figure-corner cells vs published MQAR results (attention saturates at small d_model; Hebbian degrades with kv_pairs; delta/gated resist), then focused grid.
- **P3** — 340M/15B matrix (~$300–440): anchor ladder on-demand — transformer++ (gate: acceptance vs paper) → GLA (gate: ≈parity with fla-hub/gla-340M-15B) → remaining 4 in parallel **on spot** (USER DECIDED: mixed posture, core 6 only). T1+T3 per checkpoint. Gate: anchored rows within derived tolerance; deviations documented per-row.
- **P4** — kvpress frontier (~$30–40): leaderboard anchor cell first (gate), then the 1B/3B budget×press grid.
- **P5** — deliverables: results doc (`01-*.md` at root), runbook, `new_arch.md` checklist (zoology config → flame TOML+JSON → eval yaml → registry row — a checklist, NOT a config meta-framework), **plug-in rehearsal: onboard rwkv7 end-to-end at smoke scale via flame `custom_models/` alias (~$10)** — tests the actual deliverable including the custom-registration path; phase-2 backlog (T5/T6, H0 instrumentation, wave-1 TTT/Titans).

**Budget** (locked to user's choices — mixed posture, RunPod + Prime Intellect, core 6): ≈ **$425–635 mid-case** vs $1000 ceiling — headroom for a full matrix re-run on spot if calibration finds a systematic error.

## Verification (foundation definition-of-done)

1. A0: fla-hub battery numbers reproduced (exact commands recorded). 2. P3 anchored rows within A0-derived tolerance of DeltaNet-paper table; GLA≈fla-hub identity check passed. 3. Kill/resume proven on spot incl. mid-checkpoint kill, and after final pin set. 4. T2 figure-corner cells match published qualitative orderings. 5. P4 leaderboard cell matched. 6. rwkv7 onboarded via checklist by following `new_arch.md` alone. 7. Every result row in `runs.jsonl` with full provenance; cost ledger complete. 8. CPU CI green on Mac-runnable subset.

## Risks

- flame×fla×torchtitan×datasets pin lattice (Apr-2026 flame vs Jul-2026 fla): resolved once in P1 inside images; fallback = pin fla to flame-contemporary commit.
- No exact GDN anchor: accepted; banded via third-party checkpoints; qualitative cross-check vs GDN-paper orderings.
- Spot preemption: SkyPilot managed jobs + NVMe→R2 checkpoints; anchor runs on-demand.
- MFU below plan (20–25% typical for chunked-scan at this width): P1 measures before commitment; spot absorbs cost.
- Mac: fla/Triton cannot install locally (no macOS wheels) — all GPU work remote by design; local = configs, CPU tests, analysis.
- lm-eval padding × recurrent state: batch-equivalence gate in P1.5.

## Deferred (phase-2 backlog, explicitly out of foundation)

T5 multi-session suites; T6 value-weighted recall@budget + update-correctness (future home: zoology generator interface); H0 retrieval-head instrumentation; wave-1 TTT/Titans integration via `custom_models/`; 1.3B/100B scale (H8 gate); reuse-structured training streams (H3).

## User decisions (2026-08-10)

1. Compute posture: **mix** — anchor runs on-demand, remaining matrix on spot via SkyPilot managed jobs.
2. Providers: **RunPod + Prime Intellect** (Modal free credits for eval batteries; no other accounts/credits declared).
3. Matrix: **core 6 only**; GDN-H1/Mamba2/extended rows → post-foundation backlog via plug-in checklist.
4. (Earlier in conversation) "Novel models" = our own designs only; reimplementing published designs is acceptable as a next iteration → wave-1 TTT/Titans path via flame `custom_models/`.

Execution prerequisites to collect at start: W&B entity name, HF username/token, `gh` auth confirmed, R2 (or S3) bucket credentials, RunPod + Prime Intellect accounts, Meta-Llama access request submitted.

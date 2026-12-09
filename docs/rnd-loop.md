# The R&D loop

How experiments are set up and reviewed on this track, written to be automated later as an experimenter–reviewer pair. Grown from the user's questions; refined with every round.

## Before an experiment (experimenter)

1. **Name the decision points.** Which component decides the outcome, with what input, under which threshold or cap? Who could drop a valuable item (model, parser, filter, budget)?
2. **Fix the reference arm and the budget.** Every comparison runs at equal budget (items opened, tokens). A coarser level has easier labels: never carry AUROC across granularities; report coverage at the same count opened.
3. **Prefer soft knobs.** Confidence-weighted allocation (share ∝ P) over hard caps (top-k, minimums). Hard caps hide calibration problems and block end-to-end optimization later.
4. **Separate atoms from structure.** Fix the atoms (facts, messages), then search the structure; a writer is built back from the structure that retrieves best, never the other way round.
5. **Is the test end-to-end?** A mechanism judged through a proxy item (a title list, a truncated string) or a zero-shot scorer is a test of the proxy. State what the test can and cannot reject.
6. **Measure the structure.** Graph shape (size, hubs, growth slope, connectivity, small-world factor) is part of every result.
7. **Size the sample honestly.** Directional verdicts on 5 conversations; held-out conversations for confirmation; QA only for survivors. State n and intervals.
8. **Estimate cost from measured token counts**, and record the overrun when it happens.
9. **Log raw model outputs.** Anything parsed must be re-parseable later.

## After an experiment (reviewer)

- Did the result come from the mechanism or from the harness (parser, prompt format, cache, split)? Replay a few failures with ground truth before believing a verdict.
- Decompose a loss by stage (grouping vs scoring; recall vs ranking vs budget) before killing a hypothesis. The procedure is the `loss-analysis` skill (`.claude/skills/loss-analysis/SKILL.md`): per decisive case, walk the decision points in order, stop at the first that dropped the evidence, count causes, keep judge noise separate, rank repairs by cases fixed.
- A hypothesis with a strong structural prior gets a constructive second test (build it so it works by construction, then learn the discriminating projection), not a one-shot rejection.
- Which knobs were hard caps? Would soft allocation at the same budget change the verdict?
- What did it cost against the estimate; what goes in `docs/components.md`, `results/runs.jsonl`, `docs/cost-ledger.md`, `JOURNAL.md`?

## Hypotheses this loop has sorted (2026-10-02)

Kept: the filter as the index; raw openings as items; the two-kinds-of-questions split; store-enforced attachment with a titles-only writer; soft allocation over themes. Open: a theme level that routes at equal budget (soft allocation reaches parity on aggregation questions, trails on single-fact); contrastive end-to-end structure learning with hard and soft divisions. Killed: trained need from question features; typed supersession on BEAM; thread items as routers; LLM facets as disjoint top-k partitions.

Open hypotheses since the BEAM-10M run are in `docs/hypotheses.md`, each with its test.

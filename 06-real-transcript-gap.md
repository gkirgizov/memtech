# The real-transcript gap: why the graph loses on a Claude Code project and how to close it (2026-10-03)

On the ARC-AGI project transcript (14 sessions, 956 turns, 2.8M characters, 35 verified questions) the memory graph scores 0.548 against the flat filter's 0.688 (−0.140, CI −0.29 to +0.01). On BEAM-1M it is at parity at a third of the filter tokens. This report says where the 0.14 goes, which assumptions baked into the design broke, and what to run to close the gap without re-tuning constants per corpus. Three analysts walked every decisive case to the decision point that dropped the evidence (their per-case notes quote a private project and are not published); the corpus comparison below was measured directly on the cached score rows; the load-bearing code claims were re-checked in the source.

## Where the 0.14 goes

35 questions, 10 losses, 5 wins, 20 ties. By group:

| group | n | graph | flat | Δ points | share of the gap |
|---|---|---|---|---|---|
| single-fact (extraction, instruction, update, temporal) | 20 | 0.475 | 0.638 | −3.25 | 66% |
| abstention | 6 | 0.667 | 1.000 | −2.00 | 41% |
| aggregation (ordering, summarization) | 8 | 0.521 | 0.479 | +0.34 | −7% |

Each loss, by the component that decided it:

| decision point | losses | cases | what the component saw |
|---|---|---|---|
| block scorer on 150-char heads of 2–10k-char turns | 3 | extraction-5, instruction-1, update-2 | instruction-1: the evidence turn scores 0.63 on its full text (rank 1 of 956) and its block scores 0.10 on the heads; extraction-5: ten heads that are all "Another Claude session sent a message" |
| proposal: the evidence session never opened | 1 (+2 contributing) | instruction-3 (extraction-5, instruction-1) | session c1s11 holds 277 turns and 1.07M chars; opening it costs 10.7k scan tokens, more than the 9k session share, so it opens in 0 of 5 questions whose evidence is there, even when ranked first |
| gate | 1 | extraction-2 | message P 0.24 against gate 0.30; its block scored 0.45 but the gate never consults blocks; the thread holding the fact was scored on a 1,500-char excerpt that does not include it (fact at char 14,100 of 17,166) |
| answerer with the evidence in the prompt | 1 | update-5 | evidence verbatim at char 10,705; the model answered from a neighbouring thread |
| answerer hallucinating on a filled context | 2 | abstention-3, -5 | an adjacent pasted table and a paraphrased thread line, each read as the answer |
| judge crediting content absent from the answer | 2 | ordering-3, summarization-3 | both arms missed the evidence and confabulated; the judge credited flat for numbers that are not in its answer |

Nothing was lost at assembly: no decisive case had the evidence scored well and then displaced by threads or rules (the hypothesis of the BEAM analyses). The two wins on single-fact questions came from redundancy, not the designed path: a fact restated in six ledger threads, and a lexical rescue. Of the three aggregation wins, one is a bug in the flat arm (its packer stops at the first turn that does not fit).

The flat arm is not a clean reference either. Its context holds 3 turns (median), its evidence coverage is 0.29, and six questions are answered correctly by both arms with no evidence turn in either context: facts in this transcript are repeated often enough that both arms answer from echoes.

## What broke: BEAM geometry inside the constants

Every constant in the read path is a count of bytes or units that was right for BEAM. On the same scorer, with the same per-question statistic, the two corpora look like this:

| quantity | BEAM-1M | ARC |
|---|---|---|
| chars per unit (message / turn), median | 246 | 2,375 text, +1.7k reply |
| units a 16k context holds | 65 | 3–7 |
| block (10 units), chars | ~2.5k | 24k–100k |
| share of a unit its 150-char head shows | ~60% | ~6% |
| largest session, share of all chars | 12% (median conversation; max 16%) | 38% |
| best evidence unit, P ≥ 0.3 (single-fact questions) | 160 / 179 | 12 / 23 |
| best evidence unit inside the context by rank | 166 / 179 | 11 / 23 |
| facts stated in the assistant's reply | none (user-fact dialogues) | common; the filter item carries only the user's text |
| threads above the 8k-char render cap | none | 6 of 88, holding 54% of all facts |
| standing rules flagged | 27 per conversation (median) | none computed |
| turns with no information (continuations, relays, "No response requested") | none | frequent, and admitted |

Six mechanisms follow, each testable on its own:

1. **The atom is too big and too uneven.** A turn is 10× a BEAM message with a 10× spread. Heads stop representing their units, blocks become 50k-char bags, the context holds a handful of units, and cost-weighted admission (P per token) systematically drops the longest, densest turns: status reports, relays, code. Three losses, and the flat arm's low coverage.
2. **Opening cost scales with size.** A session is opened by scoring all its block heads; a session with 28 blocks costs more than the share. Skewed session sizes are the norm in real projects. One loss plus two contributing.
3. **Threads are read through a keyhole and shown whole.** The scorer sees 1,500 chars of a thread; assembly shows the full render or nothing, under an 8k cap. Big threads are scored on 9% of their content and can never be shown. One loss; 54% of facts unreachable through threads. Segments (10-fact pieces) fixed the same problem on BEAM offline (0.943 vs 0.899 held-out) and were never wired into the read path.
4. **The writer does not extract what code transcripts carry.** Against the gold facts behind the aggregation questions: 33% present, 20% corrupted (wrong date, number dropped), 47% absent, including every templated status report. A random ledger sample is 55% concrete, 38% boilerplate, 7% wrong.
5. **The gate only decides fill or empty.** Once a context is filled at P ≥ 0.3 nothing checks that it answers the question; adjacent pasted content and paraphrased threads produce confident wrong answers. Two losses, more than the empties cost (two).
6. **The filter never reads the assistant's reply.** Shared by both arms; it caps extraction questions whose fact lives in the reply (one both-wrong case confirmed, two likely).

## The dataset is noisy

The measurement carries noise of the same size as the mechanisms, and it has to be stated before the plan, because it decides what ARC can and cannot be used for:

- 2 of 10 losses are judge errors: the judge credited numbers that are not in the graded answer. 1 of 5 wins is a bug in the reference arm.
- 1 question is defective: it asks for the order of two verbatim-identical restatements of a standing budget cap, and the verifier accepted it. The generator mistakes a repeated constraint for a sequence of events.
- 6 questions are answered correctly by both arms with no evidence turn in either context. Facts in a working transcript are restated many times; the cited turn is one echo among several, so a hit on the cited id understates recall and a miss overstates loss.
- 6 both-wrong questions have the evidence in neither arm's context; three of them cite facts that live in the assistant's reply, which no scorer reads.
- Verification is one model call over the cited turns. It catches wrong citations, not duplicate facts, reply-borne facts, or unanswerable phrasing ("when was this line first written").

Consequence: ARC at n = 35 can rank mechanisms by how many cases they decide; it cannot confirm a repair. Nothing in this plan is confirmed on ARC alone. Offline coverage on the ladder (experiment 1), computed against all turns that state the fact rather than the cited one, is the primary metric on real data; QA confirmation needs the quote-requiring judge, accuracy conditional on evidence present, and three or more projects.

The dataset tool moved while this analysis ran (commit 48afa89, built in a parallel session): turns nobody typed (stop-hook feedback, task notifications, teammate relays, compaction summaries, `/context` dumps; two thirds of ARC's "user" turns) are dropped by default, event ordering is no longer generated, the verifier sees the turns as the extractor saw them and checks update pairs against their stale turns, and ARC was rebuilt with Sonnet (42 questions, 26 verified, `data/claude/…@sonnet.json`). That removes the relay-boilerplate heads and the defective ordering question from the next run. Still to add to the generator: mark reply-borne facts, and record every turn that restates a fact so coverage can count echoes.

## Why this is a generalization problem, not an ARC problem

The design was selected on one corpus whose units were small and uniform, whose facts sat in user messages, whose sessions were equal, and whose standing rules existed. Each constant encoded one of those properties. A second real project will differ in other ways. The fix is to remove the corpus from the constants:

- **Atoms of bounded size.** Cut turns into segments of a few hundred characters at paragraph and code-fence boundaries; merge trivial turns into their neighbour. A "message" then means the same thing on every corpus: heads represent, blocks are comparable, the context holds a stable count, per-unit cost is flat so probability-per-cost collapses to probability. Both the BEAM messages and the ARC turns are then the same object.
- **Items that are gists, not slices.** The 150-char head worked on BEAM because a short message is its own gist. For segments it is a quarter of the text; for anything larger it should be a writer-made line. The thread level already has this (title and dated facts); the block level does not.
- **Budgets in confidence mass, not bytes.** A session or thread is opened to the depth its probability earns, independent of how many blocks or facts it has; the oversized ones are sampled, not skipped. Threads are read and shown as segments, so the scored item and the shown item are the same object.
- **Learned pieces refit per corpus from self-labels.** The session screen, the calibration and the rule flag were fit on BEAM. The dataset tool gives every project its own labels for a few dollars; refitting is a build step, not a research step.
- **Writer judged on fact recall against gold facts**, with the templated-report and number-dropping failures as named test cases.
- **Measurement that can tell the mechanisms apart.** The coverage ladder (evidence session opened, block scored, block opened, message scored, in context) per question and arm; accuracy conditional on evidence present; a judge that must quote the supporting span; a verifier that rejects duplicate-text ordering questions.

BEAM stays as the regression set: a change that moves ARC must not move BEAM held-out at equal budget.

## Plan: experiments in order, with the expectation stated before each

Offline means cached scores or Jev at $0.042 per million tokens; QA means answers and judging through Prime (wallet needs a top-up for anything beyond the first run). Cost per line is an estimate from measured token counts; the day's record says these run 2× when they overrun.

| # | experiment | decides | expectation | cost |
|---|---|---|---|---|
| 1 | **Coverage ladder as a command**: per question and arm, evidence session opened / block scored / block opened / message scored / in context, from cached rows; plus accuracy conditional on evidence present | whether every later repair can be judged offline | reproduces the per-case counts above; conditional accuracy shows the echo effect | $0 |
| 2 | **Measurement repairs**: judge re-run with a quote requirement, majority-of-3 on the 10 decisive cases; generator rejects duplicate-text ordering questions, marks reply-borne facts, records echoes; flat packer fixed | the true size of the gap | −0.14 shrinks toward −0.08; ordering-0 removed; flat context 3 → 6 turns at unchanged coverage (simulated: 0.293 both ways) | $0.3 |
| 3 | **Segment atoms**: re-cut ARC into ≤600-char segments (text and reply, split at paragraphs and fences), blocks of 10 segments, heads of segments; score flat and graph at equal scan tokens; coverage ladder and 16k coverage vs the turn atoms | mechanism 1 | flat coverage 0.29 → above 0.5 with 25+ units in context; block AUROC up; instruction-1 and update-2 recovered | Jev ≈ $1.5 (one flat pass over 0.7M tokens per question is $0.03) |
| 4 | **Size-free opening**: a session opens by scoring its top-m blocks by head and lexical score, m fixed; or no session level when sessions are few (102 block heads cost 15k tokens, inside the scan budget) | mechanism 2 | the 5 c1s11 questions regain their block candidate at equal tokens; sessions level kept only where sessions > ~50 | $0 (cached) |
| 5 | **Admission by P, not P per cost**, at equal budget, on turn atoms and on segment atoms | whether 3 makes 5 moot | on turns, P ordering recovers instruction-1 and update-2 at higher spend; on segments no difference | $0 |
| 6 | **Thread segments in the read path** (`multi.py` segment level): the scorer and the context see the same 10-fact piece; the 8k cap applies per piece | mechanism 3 | extraction-2's thread becomes visible; the 6 big threads enter contexts; aggregation unchanged or up; BEAM aggregation unchanged | $0.3 |
| 7 | **Replies in the item**, as a separately named level (text + reply capped at 1k) on the 29 answerable questions | mechanism 6 | extraction-3 recovered; best-evidence P ≥ 0.3 from 12/23 toward 16/23; tokens ×1.6 | $0.5 |
| 8 | **Writer fact recall**: ledger facts matched against the dataset's gold facts; the v1 prompt vs a prompt that keeps numbers and status reports; same equal-budget retrieval check | mechanism 4 | present 33% → above 60%; corrupted dates below 10% | $0.5 writer |
| 9 | **Sufficiency check before answering**: one Jev question over the assembled context ("does this contain the answer"); abstain below a threshold fit on BEAM dev | mechanism 5 | abstention-3 and -5 recovered without losing answerable questions; BEAM abstention unchanged | $0.1 + QA |
| 10 | **Refit the learned pieces on the project's own labels**: session screen, calibration, rule flag from the dataset tool's facts and questions (held-out questions for the check) | the refit-per-corpus build step | rules_shown > 0; gate calibrated so that empties fall on abstention questions, not temporal ones | $0.5 |
| 11 | **Confirmation**: the surviving changes as one configuration on ARC (QA), on the memtech project (27 questions) and on one more large project built with the tool; BEAM held-out at equal budget as the regression check | whether the gap closed and nothing regressed | ARC within noise of flat or above at a third of the tokens; BEAM held-out Δ within ±0.02 | Prime ≈ $3 after top-up, Jev ≈ $2 |

Lines 1–2 first: they cost nothing and change what the other numbers mean. Lines 3–5 are one block, the atom geometry; 3 is the experiment with the largest expected effect and the one that makes the design corpus-independent. 6–9 are independent of each other and of 3–5 and can run in parallel once 1 exists. 10 and 11 close.

What this plan does not do: tune the gate, the shares or the scan budget on ARC. Those are the knobs that would make ARC look fixed and the next project break again.

## Record

Spend for this analysis: $0 (offline, cached scores; the analysts were Claude sessions, not API spend). The run is registry row `dmm-g7-arc`. The ARC dataset and every row built from it were deleted on 2026-12-06: the build was too noisy to confirm a repair (see above), so the numbers here cannot be reproduced from this repository. The procedure the analysts followed is the `loss-analysis` skill (`.claude/skills/loss-analysis/SKILL.md`).

## What ran on 2026-12-06

A new benchmark: five projects, questions written by gpt-6-luna and checked by gpt-5-mini, and a judge that must quote the context it relies on. Details are in `JOURNAL.md` (2026-12-06, late night) and `docs/leaderboard.md` (real Claude Code projects). Against this plan:

- Lines 1–2, measurement: replaced by the quote-checked sufficiency judge. It counts every restatement of a fact.
- Line 7, replies in the item: the largest effect. Flat's evidence coverage on ARC went from 0.29 to 0.64, and the plugin already scores this way.
- Line 3, segment atoms: rejected. Pieces of at most 600 characters held the answer less often than whole exchanges on four of five projects (0.68 against 0.80, 105 questions), at 1.7× the tokens.
- Lines 4–5, opening cost and admission: done as budgets that scale with message cost, and blocks opened by probability rather than per token.
- Not in the plan: the answer's context dated a multi-day session by its first day.

The graph now matches flat end to end on ARC (57 questions, −0.011 [−0.103, +0.079]) at 0.23× the filter tokens. Lines 6 and 8–10 (thread segments, writer recall, sufficiency check, refit) did not run.


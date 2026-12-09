# Journal

What we learnt and what we expect to learn next, newest first. Numbers and tables live in the numbered reports; this file keeps the reasoning.

## 2026-12-09 (later) — A read shaped by the account: +0.08 on dev at the same tokens

**What.** Three changes to the read, one for each place the account showed tokens or space buying no evidence, on BEAM-10M's dev conversations at the run's 116k filter tokens: the thread scan's tokens moved to session depth; blocks decided on their notes and then on single notes; the keyword feeder's exchanges judged on the user's message alone. Each step got the same first-drop account, then the harness's answerer and judge. The method itself is now in `docs/rnd-loop.md` and the `loss-analysis` skill. $1.44.

**Conclusions.**
- Evidence groups in context: 22 of 108 in the run, 62 in the combined read. Questions with every group covered: 11 and 30 of 52. QA over two passes each: 0.552 and 0.637, +0.084 [+0.011, +0.158], better on 22 questions and worse on 7. Validation has not seen it yet.
- The reply hurts recognition. From the user's message alone the decision model recognises an evidence exchange in 91% of groups, with the reply in 78%, at a seventh of the tokens. The run spent 43% of its tokens reading whole exchanges.
- The run's evidence came through keywords: 75 of the 86 evidence exchanges it read were in a block the feeder proposed. The written index alone brought 11.
- More evidence is not a better answer by itself. Notes alone took evidence in context from 22 to 50 groups and left QA where it was: spread questions rose (temporal 0.17 to 0.42), single facts fell (0.67 to 0.17), because a missed session was replaced by look-alike facts from others. One pass of 60 questions moves by ±0.05, so every arm was answered twice or compared in pairs.
- After each change the binding point moved where the account said it would: context space with whole blocks' notes (39 groups recognised and not fitting), tokens with single notes, the missed session without the feeder.

**Next.** Validation for the combined read. Then the writers inside it, optimized end to end against the decision model's own verdicts (`docs/routing-objective.md`).

## 2026-12-09 — BEAM-10M, first half: where the walk loses evidence, and one objective for the index

**What.** The plugin's graph as an OmniMemEval backend, on BEAM-10M conversations 1 to 5 (100 questions, gpt-4.1-mini answering, the harness's judge): nugget score 52.8, where the board runs from 43.3 to 65.1 on all 200. Every question's walk was then replayed from the run's cache and each evidence message placed at the first decision that dropped it. The decision model was asked about the same evidence in every form an index could show it. A first round of session items written for the decision model followed. Conversations 1, 2 and 4 are dev, 3 and 5 validation, 6 to 10 untouched. $5.73 for the run, $1.60 for the analysis.

**Conclusions.**
- Of 64 failures, 40 never reach the evidence: its session is not opened in 32, its block in 8. In 13 the exchange is read and then scores under the floor or does not fit. In 8 every piece is in the context and the answer or the judge fails. 3 name no evidence.
- The walk spends what it is given, in the wrong place. Of 116k tokens a question, 43% score every topic list and every note thread. The allowance that opens sessions is a fixed 9,000 tokens: 4 of 110 sessions. The ranking would support more depth: an evidence session is in the top 16 for 78% of evidence groups on dev, the top 32 for 93%.
- The notes hold what questions ask. The decision model recognises an evidence group from its block's notes as often as from the exchange itself (78% and 77%).
- The topics item is the weak link of the session level, and a screen with keyword features has been covering for it. On the decision model's score alone it puts an evidence session in the top 16 for 55% of groups. A written list of the session's specific subjects reaches 74% at the same cost, as the screen does (78%). The session's full notes reach 91%, at twenty times the cost: that verdict is a teacher for any shorter item.
- Better ranking did not reach the context. With the subjects item the walk brings 23 of 108 groups into the context against 22: it still opens four sessions. Depth binds first.
- Ranks estimated against sampled candidates run high near the top (56% in the top 4 by sample, 39% exact). Cheap items are now ranked over the whole level.
- A replay differed from its run in 18 of 100 questions. All 18 are reproduced by the order in which concurrent scoring requests returned: equal scores ranked by arrival. Scores now come back in the order asked.
- Opening sessions by score instead of score per token: 36 of 108 groups with a session opened against 33, at equal tokens. It is the plugin's default now; the first half ran before it.
- BEAM dates one session wrongly (conversation 5 opens on March-31-2025, then July 2024), and the harness stamps a whole session with its first date, which is wrong for an event in 2 of 10 temporal questions. Every system on the board gets the same stamps.
- Two claims of mine from the first pass were wrong and are withdrawn: that the harness dates both events of every temporal question correctly, and the session-level shares computed while conversation 5's evidence was mapped to the wrong exchanges.

**Next.** The objective in `docs/routing-objective.md`: evidence in context at fixed tokens, with each item's target set by the decision model's verdict on the full content. First a table of scores for every item of every level on the dev questions, so that splits of the budget and item designs replay for free; then the writer and the split optimized together. The other hypotheses are in `docs/hypotheses.md`.

## 2026-12-07 — The plugin's read path on BEAM's assistant chats, sampled

**What.** The plugin's own read path, each prompt scored with its reply, on two held-out BEAM-1M conversations (6 and 7, 40 questions). Its store was built as the plugin builds it, notes and all. The filter and the note writer ran on Prime, whose Jev scores like OpenRouter's (r 0.993 on 55 sampled pairs). Answered and judged twice, against the benchmarked flat filter on the same questions.

**Conclusions.**
- The plugin's graph holds against reading everything: 0.604 against 0.563 (+0.041 [−0.068, +0.146], better on 14, worse on 11), at a median 56k filter tokens.
- Four of its five empty contexts are "no information" questions, where empty is right.
- Forty questions catch a broken path, not a small gap.

**Next.** The 200 held-out questions would narrow the interval, for about $4 on Prime.

## 2026-12-07 — Our own question sets are withdrawn

**What.** Every question set written from the user's Claude Code projects is deleted: October's ARC set and December's five-project sets. All 57 ARC questions were read. They invent scenarios the project never had ("continue the website redesign"), leave referents unnamed ("the source", "the next session"), ask "no information" questions whose answer is in the history, and garble the stale value in rubric items. A sample of the other sets shows the same faults. The sessions themselves are kept.

**Conclusions.**
- Every number from these sets is void: report 06, the real-project table, and the real-data results in the entries of 2026-10-03 and 2026-12-06.
- The code they prompted is a no-op on the external benchmarks: BEAM-1M and LoCoMo contexts replay identically before and after it.
- Decisions rest on external benchmarks only: BEAM, LoCoMo and LongMemEval.

**Next.** The plugin's read path on BEAM's assistant chats, each prompt with its reply: flat against the graph, before the graph serves long histories.

## 2026-12-07 — Blocks by probability, held out; the plugin's graph packs as flat does

**What.** Blocks opened by probability, on the BEAM-1M and LoCoMo questions whose context it changes, answered and judged on Prime. And how the plugin's graph fills its context.

**Conclusions.**
- Opening blocks by probability changes nothing where it was not tuned: +0.007 [−0.033, +0.047] on BEAM-1M's 99 changed questions, −0.005 [−0.016, +0.006] on LoCoMo's 1,635. It is the default now; `soft-raw-per-cost` keeps the old order.
- The plugin's graph filled its context by its own rule. It dropped the reply of an exchange it also showed as a standing instruction, and skipped a long exchange for shorter, lower-scored ones. It now fills its context from what it read exactly as the flat recall does. A test pins the dropped reply.
- Replays from cached scores no longer reproduce October's contexts (LoCoMo 614 of 1,986 differ, BEAM-1M 15 of 300): live runs since then added scores. A config is compared against a fresh replay of its baseline, never against old rows.
- Answering and judging ran on the Prime login. The filter and the note writer stay on OpenRouter.


## 2026-12-06 (late night) — The graph on real coding transcripts

**What.** A benchmark built from five of the user's Claude Code projects: 135 verified questions, written by gpt-6-luna and checked by gpt-5-mini. Recall arms are judged on whether the context holds the answer; the judge must quote the span it relies on. Questions and contexts quote private sessions and stay out of the repository. On the largest project (ARC-AGI: 11 sessions, 335 exchanges, about 0.8M characters) there were two question sets and end-to-end QA, with gpt-6-luna answering and BEAM's judge grading twice. $3.05.

**Conclusions.**
- The plugin's unit is right: a prompt scored with its whole reply. Pieces of at most 600 characters, the unit the October plan expected to win, held the answer less often on four of five projects, 0.68 against 0.80 on 105 questions, at 1.7× the filter tokens. A standing instruction needs its whole exchange to be recognized as one.
- The October gap was mostly the item, not the geometry. With the reply scored too, flat's evidence coverage on ARC is 0.64, against 0.29 then.
- Three constants set on BEAM made the graph lose. Its budgets bought 15 of the 681-token exchanges, where BEAM's messages cost 115. The answer's context dated a multi-day session by its first day. Blocks opened by probability per token, which skips likely blocks when costs differ several-fold. Now budgets scale with message cost, exactly 1 on every benchmarked corpus; contexts date each day; and blocks can open by probability, an option until BEAM is checked.
- After the fixes the graph matches flat end to end on 57 ARC questions: 0.754 against 0.765, −0.011 [−0.103, +0.079], better on 8 and worse on 8. It reads 52k filter tokens to flat's 228k. Its contexts hold the answer less often (0.667 against 0.778, [−0.244, 0.000]). It gains on abstention and standing instructions, where a leaner context invites fewer confident wrong answers. It loses on single facts deep inside long replies, 0.69 against 0.92 on 12 questions.
- A history that costs no more to read whole than to walk is now read whole, so the graph behaves as flat on small projects. Four of the five projects, at 36–55k tokens per flat lookup, are below that line.
- Sonnet's safeguards refused some calls that send Claude Code transcripts, so the question writer moved to OpenRouter. My first judge was biased against the graph twice. Quotes from its JSON-escaped contexts failed the check, and contexts were asked to "not present the old value". Both were fixed before the numbers above.

**Next.** Facts deep inside long replies, the remaining loss. Then BEAM-1M held-out with blocks opened by probability, before that becomes the default. Then the switch in the plugin: flat below a few hundred thousand tokens of history, the graph above, built from the store as sessions end.

## 2026-12-06 (night) — The graph on one BEAM-10M conversation

**What.** BEAM-10M's first conversation (9,948 user messages, 49M characters, 20 questions) through the BEAM-1M benchmark's pipeline: rules, the titles ledger, the topics item per session, the soft read, and QA by gpt-6-luna under BEAM's judge. The flat filter ran on the same questions, and both arms were answered and judged twice. A 10M session nests ten dated batches of about 90 user messages, the size of a BEAM-1M session, so each batch became a session. $2.92.

**Conclusions.**
- At 10M the graph holds the flat filter's accuracy on this sample: 0.717 and 0.626 over the two passes against 0.655 and 0.661 (averaged +0.014 [−0.175, +0.195]). It reads about 81k filter tokens against 1.82M, in about 2 s against 18 s.
- Twenty questions cannot rank the arms. Answering and judging the same context again moves a question's score by 0.10–0.17. A pass graded by another judge model by mistake (gpt-5.4-nano) put flat ahead, 0.49 to 0.41.
- The read lands near the projection, 81k against 65k. The difference is threads: 165 scored at 267 tokens each, against 137 at 200.
- The first version of this run reported 212k and 0.692. It had skipped the topics item. The read fell back to scoring each session by its openings (147k of the 212k) and fed those scores to a screen trained on the topics item. The live path now refuses that fallback.
- Building the graph cost $1.19 against an estimate of $0.34. Without an earlier ledger for a conversation, the estimator prices every block against an empty store. In the real build each block's facts are judged against candidate threads (25× the filter tokens), and the writer reads twice and writes three times as much. The estimate now says it is a lower bound.
- Only about a third of single-fact evidence reaches a 16k context in either arm. Aggregation evidence arrives almost only as thread facts (0.15 against 0.01).
- Overriding a judge's URL on the eval command line resets its model to the library default. Pin the model in the same override.

**Next.** All ten conversations in OmniMemEval's harness, where 13 systems have 10M scores (best 65.1). The flat backend exists (about $16); the graph needs one.

## 2026-12-06 (evening) — The flat filter as a Claude Code plugin

**What.** `src/memtech/memory`: each project's exchanges copied out of Claude Code's transcripts, recall by the flat filter, an MCP `recall` tool, and two hooks (recall on a session's first prompt, copy at its end). One-line install, in the README. Tested in real Claude Code sessions: a fact planted in one session came back in the next through both the hook and the tool.

**Conclusions.**
- In coding sessions a turn's result lives in the assistant's reply, so the plugin's filter reads the prompt and its reply together. Prompt alone, a question about BEAM-10M's cost found nothing; with the reply it found the exchange at p 0.82. Not benchmarked.
- Typed turns had two holes: messages typed while the assistant worked (queued) and prompts given through `claude -p` (`turnOrigin: sdk`) were dropped as automated. Both count now, and a turn keeps the message each hand-back ended with.
- Injected memory has to say where it came from. Unlabelled, Haiku declined to use a recalled fact it could not verify. With the source named, Haiku and Sonnet both used it.

## 2026-12-06 (later) — In a shared harness the flat filter stands with the leaders

**What.** The flat filter entered MemTensor's OmniMemEval as a backend (`src/memtech/dmm/omnimem.py`, harness patch in `scripts/`). The harness's answerer (gpt-4.1-mini) and judge (gpt-4o-mini) ran LongMemEval-S (500 questions), BEAM-100K (400) and LoCoMo (1,540) next to its other systems. Filter requests were rebuilt byte for byte and came from the September cache; answering and judging cost $4.90.

**Conclusions.**
- LoCoMo 91.8, first of 20 (cachly 90.7). LongMemEval-S 90.4, second of 18 (Maasv 91.2). BEAM-100K 71.2, fifth of 16 (Maasv 76.4). Context tokens 4.6k, 3.9k and 3.8k; on the last two the fewest among the leaders. A memory that does nothing at write time and judges every message at query time stands with systems that extract and index facts.
- The weak spots are the ones our own harness showed: facts in the assistant's replies (92.9 against 98–100 for the leaders) and event ordering (34).
- In our own harness, with gpt-6-luna answering, the same filter scored 0.910 on LongMemEval's test split and 0.755 on BEAM-100K. On LoCoMo the same context scored 0.722 under gpt-4o-mini and Jev-Mem's prompts: the harness moves the number by 20 points, more than any memory change we made.

**Next.** BEAM-10M in the same harness: thirteen rivals, scores that separate, and the scale where the flat filter's cost (about 1.5M filter tokens per question) is what the graph exists to cut.

## 2026-12-06 — Wrap-up

**What.** The decision-model memory track, summarized for readers outside the project in `07-summary.md`. The Claude-project datasets were deleted as too noisy to confirm a repair, with every row built from them; their session text is kept locally. The per-case ARC analyses quote a private project and were removed from the history.

**Next.** The plan in `06-real-transcript-gap.md` stands, starting with the coverage ladder and the measurement repairs, then corpus-independent units. A real-data verdict first needs a cleaner benchmark: a judge that must quote its support, evidence that counts every restatement of a fact, and three or more projects.

## 2026-10-03 (loss analysis on real data) — The gap is geometry, and the dataset is noisy

**What.** The ARC gap (graph 0.548 vs flat 0.688, n = 35) decomposed per decisive case by three analysts following the new `loss-analysis` skill, each replaying the cached walk to the decision point that dropped the evidence; code claims re-checked; corpus geometry measured against BEAM on the same scorer. Report: `06-real-transcript-gap.md`. Spend $0.

**Conclusions.**
- Nothing is lost at assembly, the gate is a minor cause (1 of 10), and the session screen ranks correctly. The losses sit upstream, in constants that encode BEAM's unit geometry: 150-char heads of 2.4k-char turns (3 losses; the same turn scores 0.63 whole and 0.10 through its heads), a session whose opening cost exceeds the session share because it holds 38% of the corpus (1 loss + 2 contributing), threads scored on 1,500 chars and shown whole under an 8k cap so that 54% of facts can never be shown (1 loss), admission by P per token that discards the densest turns.
- Two abstention losses are confident answers over a filled context (a pasted table, a paraphrased thread); the gate decides fill or empty and nothing checks sufficiency. They cost more than the two empties did.
- Aggregation is not where the gap lives (+0.04 on 8 questions); both of its losses are judge errors and one win is a flat-arm packer bug.
- The dataset is noisy: 2 judge errors among 10 losses, 1 defective ordering question (verbatim-identical "events") accepted by the verifier, 6 echo answers correct in both arms without the cited evidence, facts in assistant replies that no scorer reads. ARC at n = 35 ranks mechanisms; it cannot confirm a repair. Offline coverage against all restatements of a fact is the metric on real data; QA confirmation needs a quote-requiring judge and several projects.
- Generalization is the real problem: every constant was right for small, uniform units with facts in user messages and equal sessions. The fix is corpus-free atoms (bounded segments), gist items, budgets in confidence mass, learned pieces refit from the project's own labels, writer judged on fact recall, and a coverage ladder that can tell mechanisms apart. BEAM stays as the regression set.

**Next.** The plan in `06-real-transcript-gap.md`: coverage ladder and measurement repairs first ($0.3), then the atom block (segments, size-free opening, admission by P; ≈ $1.5), then thread segments, replies in the item, writer fact recall, sufficiency check, per-corpus refit, confirmation on three projects with BEAM held-out at equal budget (≈ $5 Jev, ≈ $3 Prime after a top-up). Not on the plan: tuning the gate, the shares or the scan budget on ARC. First, though: the plain-named ARC variant was rebuilt (324 typed turns) while its cached score and QA rows still come from the 956-turn build; tag builds in the variant name and key caches by dataset checksum before anything reads them again.

## 2026-10-03 (repairs run, real data) — Most repairs die in QA; the design does not transfer to real transcripts

**What.** Plan v5 repairs 1–5 and 7 run to QA (6, writer fidelity, not run). A tool that turns any Claude Code project into a memory benchmark (`docs/claude-datasets.md`), built on this repo (30 questions, 27 verified) and on the largest local project, ARC-AGI (956 turns, 2.8M characters, 1,794 facts, 35 verified questions), then the memory run on the ARC history against flat. Spend ≈ $2.65 for the day's second half; total $45.46.

**Conclusions.**
- Judge floor: a quarter of the measured gap on the decisive cases is judge noise (majority-of-3 moves the mean Δ from −0.478 to −0.367 and flips 3 of 21 winners); the rest is real.
- Gate floor: fixes temporal (+0.125) and knowledge update (+0.100) on BEAM, costs LoCoMo's unanswerable questions −0.057 and BEAM abstention −0.10: one dial between answerable recall and abstention, no net gain; default unchanged.
- Dates hint, earliest-block rule, wider lexical feeder, strict rules flag: all null or negative in QA. The lexical widening recovered temporal and extraction *coverage* to the flat level offline and moved accuracy 0.000 / −0.008; the strict flag dropped rules the benchmark relies on (instruction −0.075, preference −0.071). Offline coverage is a weak predictor of accuracy, again, and repairs aimed at 2–4 cases are inside the judge's noise.
- Real transcripts: on the ARC project the graph scores 0.548 against flat 0.688 (−0.140, CI touching zero at n = 35), with evidence in context 0.10 vs 0.29 and 7 empty contexts. Turns average ~3k characters of code and pasted output; a 16k context holds five, a block head shows 150 characters of each, the session screen and rule flags were trained on BEAM. The design tuned on synthetic dialogue does not transfer to this data as it stands. That is the gap to work on next, and the dataset tool is how to measure it.

**Next.** Make the real-data gap the target: items and blocks sized for long turns (segments per turn, heads from the whole turn), a session screen and rule flag refit on Claude transcripts (the dataset tool gives labels), and the QA harness on 3–5 projects with the user's review of the questions.

## 2026-10-03 (repairs) — Where the benchmark's losses come from, and the repair series

**What.** Three Sonnet analysts read all 90 temporal, extraction and knowledge-update cases (16 losses, 10 wins) with both arms' prompts, answers and judge verdicts (`docs/analyses/loss-*.md`). The three levers on the titles ledger ran ($0.68, estimate 0.25: 117 segments per held-out conversation). Plan v5 in the design doc.

**Conclusions.**
- Six causes, no single bug. The gate emptying answerable questions explains 4 of 16 losses and 15% of temporal contexts. Judge inconsistency on equivalent answers explains 4: a quarter of the measured gap is measurement, which sets the floor for every repair. The walk never scoring the evidence explains 2–3. The rules slot explains 3, in two forms: a preference inside a question kept as a rule and never revised, and rules that reshape the answer (an ambiguous date format, a session date). Thread paraphrase explains 2 (a flattened hedge, a goal never written). Budget displacement, my hypothesis for extraction, explains none of its losses; the funnel upstream of the budget does.
- Supersession, latest-first rendering and date exclusion, the planned fixes for knowledge update, address a failure that did not occur in any case: no thread held a stale value that a newer one should have replaced. Deprioritized.
- Segment items are the structural lever for threads: within a theme's quota the max over 10-fact segments orders best on both splits (0.943 vs 0.923 by thread score, 0.899 by size, held-out single-fact) and a full scan by max segment beats one by thread score on dev (0.978 vs 0.917). Score × facts is unstable across splits; length calibration adds nothing.

**Next.** Plan v5 in order: judge floor, gate fallback, rules hygiene, unambiguous dates, funnel and segment items, writer fidelity.

## 2026-10-03 (benchmark) — The graph read path on every question of BEAM-1M and LoCoMo

**What.** The soft path over the titles ledger (topics session item, all threads under a cap, threads at half the context, rules slot, gate with one widening) against the flat filter, both at 16k, all 300 BEAM-1M questions paired and all 1,986 LoCoMo questions paired, plus live cost and latency. Report: `05-memory-graph-benchmark.md`. Spend $3.80 (OpenRouter 2.12, Prime 1.68); total $42.13. Two harness mistakes cost time, not money: a LoCoMo QA run without the env file (401 on every call) and a chain waiting on a marker the harness's carriage returns never let match.

**Conclusions.**
- Parity with the flat filter at a third of its tokens, on both datasets: BEAM held-out 0.693 vs 0.684 (+0.008 [−0.039, +0.055], 200 q), dev 0.676 vs 0.669; LoCoMo 0.684 vs 0.668 (+0.016 [+0.000, +0.031], 1,986 q). The structure moves accuracy where its parts are designed to: rules slot +0.146 / +0.150 on instruction and preference following (significant), threads +0.055 on aggregation (n = 40, not significant), the gate +0.103 on LoCoMo's unanswerable questions.
- The losses have names. Temporal reasoning −0.175 [−0.325, −0.050] on held-out: the gate empties 15% of those contexts where flat always fills. Information extraction −0.13 and knowledge update −0.10 (inside their intervals): exact raw evidence displaced by threads taking half the context. LoCoMo multi-hop −0.033: the walk tuned on 1M histories opens too little of a 30k-character one.
- Cost of one question at 1M: 38k billed filter tokens ($0.0016), 4 requests, 1.7 s median live; the answerer costs more ($0.003 on BEAM's harness). Writes: $0.001 per ten messages, independent of store size. The economy is tokens and the growth law, not latency: flat requests run in parallel.
- It pays off above a few hundred thousand characters of history and not below, where reading everything is already near-oracle (LoCoMo's flat context carries 0.95–0.99 of the evidence).
- As a chat agent's memory it is viable in design: predictable write and read costs, 2 s recall, two growth terms bounded by the topics item and the thread cap (10M ≈ 65k tokens, 0.04× a flat scan). Missing: a self-hosted filter, the gate's behaviour on time questions, a utility model for the context, and non-synthetic evidence.

**Next.** Fix the gate (never empty an answerable question: fall back to the best candidates after widening; test on the 32 abstention questions against the 20 temporal ones), the context utility model, then the self-hosted filter.

## 2026-10-03 (late) — Adaptiveness one level at a time; levers for the asymmetry

**What.** Redone per the loop: per-level stop rules in isolation at a 60k scan budget (share of raw mass; calibrated expected evidence left), against budget-only arms at 20k–60k as the token-matched reference, expectations written before the run. Within-theme ordering alternatives for the +21 / −12 asymmetry. All offline, no spend.

**Conclusions.**
- Scan budget is not the lever any more. Budget-only coverage on held-out single-fact is 0.597 / 0.604 / 0.608 / 0.608 at 39k / 43k / 49k / 55k tokens: flat above ~43k. The binding constraints are the 16k context and candidate ranking, not how much is scanned.
- Per-level adaptive stopping does not beat a fixed budget at matched tokens. Sessions: the rule opens 2 of 10 sessions instead of 4.6 and loses (0.591–0.594 at 47–49k vs 0.608 at 49k). Blocks: identical. Threads: slightly fewer threads shown and a slight aggregation loss. The calibrated "expected evidence left" rule behaves like the raw-mass rule. Expectations before the run: sessions no change (wrong: worse), blocks tokens down at flat coverage (right), threads aggregation up (wrong), calibrated rule better (wrong). Differences sit inside ±0.03 single-fact and ±0.1 aggregation, so only the flat budget curve and the session loss are trustworthy.
- "Enough" was decided by a per-level share of mass or a per-level ε, neither tied to value per token. The principled stop is one global λ on calibrated probability × the unit's value per token, as in the MMCD definition, and that needs the utility model we still lack. `adaptive` stays off.
- Asymmetry levers (all threads scored, equal budget): ordering a theme's quota by score matches the full scan on held-out single-fact (0.712 vs 0.711) but loses aggregation (0.667 vs size 0.690); score × facts recovers aggregation (0.696) and keeps most of single-fact (0.693); length-conditioned calibration helps dev only. No single ordering recovers both sides; the structural lever (segment items, 0.817 vs 0.673 at 20 blocks in the multi-index) is untested on the theme study's ledger.
- The batched judge's loss is the state, not the batch size: the judge sees the block instead of the fact. A smaller batch keeps the same state; more candidates per fact in the per-fact shape is the lever.

**Next.** Segment items for threads on the titles ledger with themes regrouped there (≈ $0.1); the utility model; then QA.

## 2026-10-03 (night) — Adaptive flag, prominence order, batched judge on five conversations, residual corrected

**What.** An `adaptive` flag in the soft path (open nodes until a share of the score mass is covered, budget as the cap); the thread level allowed to score every thread under a cap with threads limited to half the context; session topics ordered by prominence; the batched attachment judge on c2–c5; the residual of the theme misses re-examined. ≈ $0.60 including $0.19 spent by a run that scored the wrong session item before the branch was fixed; total ≈ $38.33.

**What we learnt.**
- Correction: the threads the equal-budget scan found and the score-ordered cascade still missed are short (median 3 facts against 5) with low item scores (median 0.27, 84% under 0.5): weak-signal threads that only a deep scan reaches. Not under-scored hubs, as I had claimed from the analyst's example. The symmetric losses (11 of 22 wins) are the mirror image: long relevant threads that size ordering opened despite low scores.
- The adaptive mass rule at the session and block levels is a token governor, not a smarter spend: at a 30k scan budget the cap binds; at 60k it stops early (36k tokens, coverage 0.611) where budget-only reaches 0.624 at 47k. Coverage tracks tokens here.
- The thread level was starved by the theme allocation (4–10 threads scored). Scoring every thread when there are at most 150, with threads capped at half the context, lifts held-out aggregation fidelity to 0.622 (+0.122 over flat) and threads-in-context 0.240 → 0.349, at −0.007 single-fact coverage on held-out and −0.04 on dev, 0.41× tokens. Now the default; the next step is a context share proportional to thread mass instead of a fixed half.
- Prominence order for session topics equals first-mention order (AUROC 0.844 both) at 20% more tokens: killed.
- The batched attachment judge on all five conversations under-attaches (1,080 threads vs 972; 270 vs 350 with 3+ facts) and aggregation pays (threads-in-context 0.10 vs 0.25, fidelity 0.50 vs 0.54) with single-fact unchanged. 11× fewer requests do not buy the same structure: killed; the per-fact judge stays.

**Next.** Thread share ∝ thread mass; the multi-index inside the soft path with level shares ∝ mass (segments as the single-fact items); then QA.

## 2026-10-03 (later) — Soft selection by confidence mass; the analyst's finding reconciled

**What.** Verified the theme-miss analysis case by case against the cascade simulation; tested soft thread selection (open threads until a share of the score mass is covered) against hard caps; a multi-index pooling rule with level shares proportional to confidence mass; the batched attachment judge's effect on retrieval; thread titles made the default session item. No spend beyond $0.03.

**What we learnt.**
- Size was never a selector by design: inside the cascade the threads of a theme had no scores yet, and size stood in as a prior (hubs recur, and they are cheapest per fact). It is a poor one, as the analyst found. The reconciliation shows why the fix is small in aggregate: scoring the themes' allocation and opening by score fixes 13 of the 35 misses fully and improves 15 (52 → 73 of the scan's 98 blocks), but gives back half of the 22 wins (102 → 90), where size had opened long relevant threads whose item scores low; 22 misses remain and in 15 of them the scan's extra thread itself scored under 0.5. Net 0.668 → 0.680 against 0.706 for the scan. The residual is the thread item under-scoring long threads, which segments fix.
- Hard caps are the wrong selector for aggregation, as suspected. Opening threads in score order until half the score mass is covered adapts the count to the question (11.2 threads on single-fact, 13.4 on aggregation) and beats a hard top-10 by +0.087 on aggregation (0.641 vs 0.554) and +0.017 on single-fact, matching a top-15 with fewer threads. Thresholds on raw thread probabilities fail (P ≥ 0.5 opens two threads): uncalibrated.
- The same principle picks granularities: giving each level of the multi-index a share of the block budget equal to its share of the score mass is the best single-fact rule of all (0.879 at 20 blocks vs 0.832 pooled by probability) and within 0.06 of the hand-tuned yield rule on aggregation. No exponent, no question-shape heuristic; the yield exponent is dropped.
- The batched attachment judge changes structure (182 vs 157 threads on c1) but not retrieval on c1's 18 questions.
- Fidelity, for the record: the share of the gold answer's key facts (numbers and names from the answer and rubric) present verbatim in the context; it sees thread content, which message coverage does not.

**Next.** Put the mass rule into the soft path at the thread level and across the multi-index levels, with the thread-scan budget itself scaling with the score mass; score the multi-index on held-out (≈ $0.5); then the by-construction structure.

## 2026-10-03 — Multi-index, theme misses case by case, cheaper session items, Jev packing

**What.** A multi-index over the titles ledger (merged groups, threads, hub segments, scored together); a Sonnet analyst's case-by-case reading of where themes miss (`docs/analyses/theme-misses.md`); session items built from the ledger (a session's topics, a session's facts); the attachment judge batched per block; probes of Jev's request limit, packing density and latency. ≈ $0.62; total ≈ $37.73. The soft system is now named: the Model for Memory-Calibrated Decisions.

**What we learnt.**
- Several granularities at once beat any one of them, with the pooling rule depending on the question's shape. Pooled by probability, the multi-index reaches 0.832 of single-fact evidence blocks at 20 blocks opened against 0.817 for the best single level (segments) and 0.673 for threads; on aggregation questions coarse groups win alone (0.641) and a yield-weighted rule (confident items ranked by the blocks they cite) reaches 0.767. Hub segments are the right item for single facts: a 1,500-character head-and-tail cannot stand for a 200-fact hub. The index costs 58k tokens per query, in two requests and under a second.
- The analyst found the themes' misses almost all in one place: 28 of 35 were a thread scoring 0.6–0.93 inside the right theme losing its slot to a bigger sibling, because the share was spent by size; never the catch-all theme; theme wording in 4. Simulating the fix (themes choose which threads to score, scores choose which to open) gains only +0.015 on single-fact at 1.5× the scoring and nothing on aggregation: the per-case fix is real and the aggregate is a wash, because size-ordering also won the 22 cases where a relevant long thread scored low. The thread scan stays the single-fact router; themes stay the aggregation cost lever.
- A session's thread titles make a 7× cheaper session item (1.9k vs 14.3k tokens per query) at AUROC 0.844 vs 0.897; end to end on held-out single-fact 0.609 vs 0.629 (flat 0.584), fidelity 0.869 vs 0.903. Its length grows with topics, not messages. The session's facts (12k tokens) buy nothing over openings.
- Batching the a-posteriori attachment judge (every fact × candidate of a block in one request) cuts requests 11× at equal tokens but attaches less (182 vs 157 threads on c1): the judge is more conservative with the block as state than with the fact. The per-block judge of the titles writer is already batched.
- Jev: 180k characters of items (300 questions, 65k tokens) pass, 220k fail; packing at 150k changes scores by the model's own call-to-call noise (mean 0.007) and halves request counts; latency is flat in question count (0.48 s at 10, 0.70 s at 150), so query latency is the number of sequential levels.

**Next.** Raise the scan cap to 150k characters and merge the independent levels of the soft path into one request; a pooling rule for the multi-index with a learned yield exponent; the topics session item inside the soft path with the BM25-first cascade; then the by-construction structure.

## 2026-10-02 (night) — Plan v4 steps 1–6: the soft path holds, calibration is not utility, hubs outgrow their items

**What.** The soft read path (one scan budget, allocation by probability per cost at every level, threads scanned in proportion to theme probability, widening instead of minimums); per-level isotonic calibration with a cross-level consistency check; the titles-only writer on c6–c15; batch regrouping of threads at three granularities; a bounded session item and a BM25-first session cascade. ≈ $1.10; total ≈ $37.11.

**What we learnt.**
- The soft path with raw admission is the best read path so far: held-out single-fact 0.621 vs flat 0.584 at 0.34× tokens with threads included, 0.629 (+0.045 [+0.017, +0.077]) on the titles ledger; dev aggregation fidelity +0.079 [+0.003, +0.153]. It scores 5–16 threads and 43–60 messages per query.
- Calibration works per level (held-out ECE: messages 0.137 → 0.004, blocks 0.201 → 0.020, threads 0.060 → 0.038, themes 0.117 → 0.077) and shows parents understating their children's union (a block's p 0.23 against 0.59). But calibrated probabilities are not utilities: a message's p compresses to the 0.6% base rate of gold labels, so threads (13% base rate) crowd messages out of the context and coverage falls to 0.3–0.4; ordering by value per character fills the context with short confident messages (−0.2). Calibrated numbers now drive scan allocation and the gate; admission stays on the filter's own scale until a utility model exists (expected answer gain per unit, fit on fidelity or QA).
- Titles-only on c6–c15: facts +54%, threads 2,434 → 595, provenance 0.80 → 0.98, c11–c15 connected (giant share ≥ 0.97). The hubs are bigger, and the 1,500-character head-and-tail item under-scores them: fewer threads clear the bar and threads-in-context falls 0.75 → 0.66 on held-out while fidelity holds. Thread items must scale with the hub (several items per hub, or facts selected by the question).
- Granularity: merging titles-only threads to ~15 per conversation loses aggregation coverage at equal budget (0.36 → 0.08–0.20); the free writer's ~300 lose too. The knee is near the titles-only granularity (~65 threads per 1M conversation). The LLM regrouper ignored K, so only the coarse end was tested.
- Session level: a 20-opening item loses too much (AUROC 0.832 vs 0.897, recall at 20% 0.64 vs 0.80). Scoring only the half of sessions with the strongest BM25 evidence keeps AUROC 0.871 and recall 0.78: the session scan halves at −0.02, and the halving compounds with history if lexical hits stay sparse.
- Soft themes on single-fact: still behind the thread scan; themes serve aggregation.

**Next.** Thread items that scale with hubs (facts chosen per question, or one item per segment); a utility model for cross-level admission; a K-respecting regrouper for the granularity knee; then QA.

## 2026-10-02 (evening) — Soft allocation over themes beats top-k; titles-only writer is the default

**What.** Following the user's rule that budget-defining parameters be soft and confidence-weighted, compared theme policies at matched budget from cached scores (free): top-3 themes; themes above a threshold; a share of each theme's threads proportional to its probability; the same, normalized to a 30% budget. Reference: the same number of top threads by thread score. Titles-only is now the default writer. `docs/rnd-loop.md` records the loop for later automation.

**What we learnt.**
- Soft allocation beats hard top-k at the same budget by +0.02 to +0.09 (generic themes: single-fact 0.713 vs 0.689 at 29% of threads; aggregation 0.630 vs 0.543). On aggregation questions it reaches the full thread scan's coverage (0.67 vs 0.67) at 40% of its cost; on single-fact it still trails by 0.04–0.08. With question-derived (oracle) themes it beats the thread scan on aggregation (0.665 vs 0.629; normalized: 0.594 vs 0.513 at 15% of threads).
- Thresholds on raw theme probabilities fail: P ≥ 0.5 opens almost nothing. Theme scores are low and uncalibrated at this level; normalization sidesteps it, calibration would fix it.
- A question's evidence spans several themes; the ceiling I quoted (81% inside one build theme) was a hard-partition artifact, which is why the soft policy recovers coverage the top-k policy lost.

**Next.** Soft allocation as the cascade default (and soft knobs at the thread and block levels: no minimums, τ with widening); calibrate theme probabilities; then the end-to-end contrastive setup with hard and soft divisions, starting from the structural half (batch regroupings of the titles-only facts at equal budget).

## 2026-10-02 (later) — Writer variants on c1–c5: what the writer sees decides the graph, not the facts

**What.** Five writers over the same 439 blocks with the tolerant parser: the free v1 prompt (all titles listed), store-enforced with thread content shown, titles only, blind extraction with each fact attached afterwards by the filter among 3 lexical candidates, and blind extraction with the conversation's theme names as suggested tags. Shape, provenance and retrieval for each ($2.40 against a $1.2 estimate: writer prompts are 5k tokens per block).

**What we learnt.**
- The fair baseline is unchanged: the free writer with the tolerant parser writes 3,704 facts against 3,671 before, so the v1 ledger lost almost nothing to parsing; the store-enforced run did, because its listing format induced the drift.
- Every store-enforced writer writes more facts than the free one (4,169–5,132 vs 3,704), cites every block, and connects the graph (giant share 1.0, evidence blocks reached by 3+ threads 0.98–1.00 vs 0.84). Titles only is the best writer: most facts (+39%), fewest threads (329 vs 1,516), slope 0.66. Showing the attached threads' content adds nothing over their titles and yields fewer facts.
- Attaching after extraction keeps the facts (4,169) but under-attaches with 3 lexical candidates at τ 0.5 (972 threads, slope 0.88); theme tags as vocabulary anchors bring it to 549 threads. The a-posteriori path needs more candidates or a merge pass before it matches the title-anchored writer.
- Retrieval on the 89 dev questions cannot separate the five graphs (single-fact coverage 0.613–0.625 vs flat 0.633; aggregation fidelity 0.47–0.53, intervals ±0.1). Titles-only shows +0.035 answer-key fidelity on single-fact questions [0, +0.087]. Structure is where these writers differ; whether structure moves accuracy needs the QA confirmation.

**Next.** Titles-only becomes the writer for new ledgers. Then the batch structure search over its facts (regroupings at several thread counts, scored by retrieval at equal budget), and the QA confirmation on held-out with the graph against flat.

## 2026-10-02 — Facets of the theme level; the attachment gap was the parser

**What.** Six facets of the theme level (generic grouping, domain, entity, activity, a facet inferred from half of each conversation's questions, and an oracle facet derived from their evidence), each evaluated on the other half of the questions, on c1–c10 and separately on c11–c15, at equal budget against the thread scan ($0.12 with the attachment replays). Replayed the blocks the store-enforced writer had left empty, with raw replies logged. Writer-bias variants (titles only; blind extraction and theme-tagged extraction, each with attachment after the fact) are running on c1–c5.

**What we learnt.**
- No facet beats the thread scan at equal budget. Generic, inferred and oracle themes open about 30% of the threads and reach 3–8 points fewer evidence blocks than the same number of top threads by thread score (c1–c10 single-fact: oracle 0.79 vs 0.89, generic 0.81 vs 0.85). Domain and activity themes are few and large, so their top 3 open 57–66% of threads. The union of all six opens 86–92%, which is no longer an index. Question-derived binning, the strongest form of the "themes are predictive" idea, does not transfer across questions of the same conversation at this granularity.
- LLM-produced facets are not orthogonal: normalized mutual information 0.4–0.7 between any two; lowest between domain and the oracle (0.25–0.37).
- c11–c15 are hard for every router (0.3–0.5 coverage), including the plain thread scan: these are the fragmented conversations with 300–590 threads.
- The step-2 "writer compresses facts" verdict is withdrawn. The writer answered `title: fact || date`, imitating my listing format, and the parser dropped every such line as a short fact: 73 of c13's 154 blocks came out empty (14 of its 45 evidence blocks), and c6's deficit matches (replayed blocks: 9–18 facts where 5–10 were kept). The decision point was the parser, not the model. Threads are now listed in the output format, the parser accepts the drifted forms, and raw replies are logged.
- Methodology, now a standing rule: compare structures at equal budget; a coarser level's labels are easier, so its AUROC says nothing about routing.

**Next.** Evaluate the four writer variants on c1–c5 (facts written, shape, provenance, retrieval); then the "optimal attachment" search in batch over the free writer's facts.

## 2026-10-01 (late) — Components measured alone: thread items, the question, a theme level

**What.** Measured the thread item as an index item in three shapes under two questions, and a theme level made by grouping each conversation's thread titles once (`memgraph.items`, $0.59 against a $0.3 estimate: both questions were run on the full shape). Built the theme cascade into the thread feeder and compared it offline. Started `docs/components.md`, the versioned map of every intervention surface. Total ≈ $33.49.

**What we learnt.**
- Thread items route poorly whatever their shape: AUROC 0.68 with the title alone, 0.72 with first and latest facts, 0.73 with the full thread, against 0.80–0.85 for block heads; the top 5 threads reach 0.56–0.65 of evidence blocks at 2k–17k tokens per query. Shape buys little and costs eightfold. Threads stay in the design as condensed context for aggregation questions, not as a router.
- The question matters a little: "is the question about this thread's topic" beats the relevance wording by +0.03 AUROC on single-fact questions and nothing on aggregation.
- A theme level routes as well as threads at an eighth of the cost: 13.7 themes per conversation, AUROC 0.71 (0.66 on aggregation, above any thread shape) at 1.1k tokens per query; the top 3 themes hold 26% of the threads and reach 0.69 / 0.54 of single-fact / aggregation evidence blocks. Scanning only their threads cuts thread items scored from 44 to 12 (top 3) or 19 (top 5) with no change on single-fact questions and a small, insignificant loss on aggregation (fidelity 0.60 → 0.59). Themes are bounded by construction, so the thread scan stops growing with thread count; the session scan (13.5k tokens at 1M) is now the only term that grows with history.
- Caveats: the themes were grouped in one batch per conversation, not assigned as threads are born; labels for themes are easier than for threads (a theme covers more blocks), so AUROC is not comparable across levels and the top-k coverage is the fairer figure.

**Next.** Assign themes at write time (a new thread joins the best theme or opens one; bounded count); separate extraction from attachment in the writer; then QA confirmation.

## 2026-10-01 (night) — Memory graph: shape metrics, steps 1–2 online, what they say to improve

**What.** Added graph-shape metrics (size, hub and degree distributions, block-projection connectivity, small-world factor, thread growth slope) printed with every comparison. Ran step 1 (thread scores for the 209 single-fact questions, $0.12) and step 2 (store-enforced attachment on c1, c6, c13, $0.35 against a $0.15 estimate; thread scores on the new ledger $0.03). Two offline fixes followed step 1 and are now defaults. Total ≈ $32.90.

**What we learnt.**
- Shape, old ledger (median of 15): 313 threads over 92 blocks, 14 hubs, 68% one-fact threads, 17% of blocks cited by no thread, slope 0.90, 24 components, giant share 0.70, σ 2.4. Two regimes: five conversations where the writer reused titles (27–88 threads, giant share ≥ 0.94) and ten where it did not (300–590 threads, 23–86 components).
- Topic routing adds nothing for single-fact questions: raw coverage −0.014 held-out (−0.053 dev), no answer-key fidelity gain in any type. Threads do carry answers for aggregation questions (fidelity 0.60 vs 0.50). The count of relevant threads separates the kinds (median 1 vs 6), so the thread budget share now grows with that count. A walk whose top message score is under the gate now widens every feeder once before returning empty: temporal questions emptied 15% of the time, now 5%; held-out single-fact coverage 0.647 vs flat 0.584 at 0.34× tokens.
- Store-enforced attachment bends growth: slopes 1.24/0.70/1.42 → 0.69/0.49/0.56; c1 goes from 316 threads in 15 components to 94 threads in one; hubs rise; one-fact threads fall 0.61 → 0.37. Evidence blocks reached by threads stay ≥ 0.9 on single-fact. But the writer, shown only the attached threads and candidate titles, writes fewer facts on the conversations where it used to reuse titles (c6 974 → 650, c13 1133 → 848), leaves 47% of c13's blocks uncited, and the new threads carry less answer content on the eight held-out aggregation questions (fidelity 0.47 vs 0.62). Attachment and extraction should be separate: the writer extracts every fact, the store attaches each one.
- The thread scan is the graph's largest read cost at 1M (19k of 54k tokens) and is linear in thread count; with slopes 0.5–0.7, a 10M history would carry 100–500 threads, so a level above threads is needed before BEAM-10M.
- Estimates: the attachment estimate undercounted the writer's prompt (the earlier ledger was a poor proxy for candidate text); the thread-scan estimate was right ($0.09 → $0.12).

**Next.** Separate extraction from attachment (writer writes all facts; Jev attaches each to one of the BM25-proposed threads or opens one), rerun on c6 and c13 (≈ $0.3); route by topic only when ≥ 3 threads clear 0.5 (free); then step 3 QA confirmation on held-out and step 4 LoCoMo transfer.

## 2026-10-01 (evening) — Memory graph v1: built offline, first verdicts, test plan

**What.** Designed the graph memory (`04-memory-graph-design.md`) and built it as `memtech.memgraph`: an index graph (sessions → blocks → messages, topic threads with block provenance, rule flags) over a store, with three concurrent feeders (session screen, topic threads, BM25) that propose blocks, a walk that scores only what they reach, and one context filled by calibrated P. Scorers are a protocol: cached run rows for offline verdicts, the live filter with identical item texts (cache hits), or a hybrid that scores only missing levels and keeps the results. Store-enforced attachment for the write path is implemented with a cost estimator. No spend; unit tests pass.

**What we learnt.**
- The lexical-then-walk path costs the same at any history size (BM25 index → ≤ 10 blocks → ≤ 100 messages, ≈ 13–25k filter tokens) and already matches the flat filter's coverage on held-out single-fact questions (0.599–0.609 vs 0.584 at 16k; −0.045 n.s. on dev). Sublinear recall is no longer hypothetical for the single-fact half.
- Adding the session screen gives the best held-out result: 0.636 vs flat 0.584 (+0.052, CI +0.018 to +0.086) at 0.34× tokens, parity on dev. The walk wins by removing crowding: a flat 16k context fills with confident non-evidence.
- Threads, where scored, put +0.26 / +0.35 of aggregation evidence blocks into the context at 0.3–0.5× tokens. Their raw-message coverage stays near zero, as it must.
- Knob sweep (dev-chosen): open 20% of sessions, BM25 top-20, at least 4 blocks, block P ≥ 0.5. The rules slot is worth ≈ +0.08 pooled single-fact coverage in every arm, flat included.
- Block nodes must not share ids with their first message: a silent collision turned blocks into messages on the first run; caught by the unit test.
- Backend survey (`docs/graph-backends.md`, 83 sources, ops tested on the Mac): no GPU graph framework fits (Linux-only, no cheap appends, or no Python); torch tensors for structure with text on the host is the one layout that runs on every target and hosts the scorer. Lazy BM25 in torch over append-only postings is the GPU lexical path. MPS is not a target. The store's integer ops now go through a torch-or-numpy adapter; both backends pass the same tests.

**Next (needs approval, ≈ $3.3).** Thread scores for single-fact questions ($0.09); store-enforced attachment on three conversations ($0.2) to see whether the growth slope bends; QA confirmation on held-out, graph vs flat (≈ $2.5 on Prime); LoCoMo transfer of the read path ($0.2). Then BEAM-10M with the constant-cost path, and hubs if attachment alone does not form them.

## 2026-10-01 (later) — Graph memory: what the ledger's structure says before designing it

**What.** New direction from the user: a growing memory graph (preferential attachment; an index graph Jev walks and a store it reads on need; CPU now behind a backend abstraction, GPU-native later). Before designing, measured the structure of the thread ledger and the reach of every cheap block feeder from existing runs (`memtech.dmm.topics`, no spend). A backend survey is in progress (`docs/graph-backends.md`).

**What we learnt.**
- Threads do not form hubs on their own. Thread count grows linearly with blocks (log-log slope 1.00, range 0.70–1.42 over 15 conversations); 68% of threads hold one fact; the top 10% hold 59% of the facts; the largest has 212. The writer decides attachment by reusing a title, and it mostly does not. Preferential attachment has to be enforced by the store: the index proposes the candidate threads, the writer only appends.
- Topic provenance reaches most evidence: some thread points at 0.887 of single-fact evidence blocks (0.811 for threads with 3+ facts) and 0.856 of aggregation blocks. That is the ceiling for routing by topic; whether Jev ranks the right threads for single-fact questions is untested (thread scores exist for aggregation questions only).
- Feeders on held-out single-fact questions, block coverage at blocks opened: BM25 top-50 messages 0.825 at 35; trained session screen at 30% of sessions 0.860 at 32; block heads top-16 0.838 at 16; flat top-30 messages 0.907 at 21. A lexical feeder alone already reaches most single-fact evidence.
- For aggregation questions, routing by topic equals the temporal route at equal cost (held-out: top-5 threads 0.518 at 35 blocks vs screen 0.513 at 33); topic ∪ BM25 reaches 0.666 at 55 blocks. The ledger's value there stays its condensed facts, not block routing.

**Next.** Design `04-memory-graph-design.md` around store-enforced attachment and parallel walks; build the graph offline over cached scores; online: thread scores for single-fact questions (≈ $0.13) and a rebuilt ledger with store-proposed attachment on three conversations (≈ $0.2).

## 2026-10-01 — Plan v3 steps 1–4, LoCoMo

**What.** Finished held-out routing; added LoCoMo (loader, BM25, Jev flat pass, QA under Jev-Mem's protocol and a clean one); tested the trained reranker, a trained session screen, and a storage-time thread ledger; checked the rules flag on LongMemEval. Spend ≈ $9.90 (OpenRouter ≈ $9.10, Prime $0.76) against the approved $8; LoCoMo's Jev pass cost $4.40 against a $0.5 estimate.

**What we learnt.**
- LoCoMo: Jev is far ahead of BM25 (recall@5 0.773 vs 0.404, AUROC 0.974). Under Jev-Mem's own protocol and scoring code, our flat filter scores 0.791, above their published 0.777 with a graph memory. Their protocol passes the gold question category to the answer prompt: without it the same system scores 0.668, and adversarial questions fall from 0.88 to 0.48. Temporal is our weak category (0.53 vs their 0.64).
- Trained need is dead in this form. With portable features the reranker adds nothing on BEAM held-out (+0.005) and hurts on LoCoMo (−0.015). Its earlier gain came from recency, and BEAM puts 45% of its evidence in the oldest fifth of sessions, against uniform placement in LongMemEval and LoCoMo.
- The session screen works and transfers. The filter's score over session openings plus BM25 session evidence, fit on BEAM dev only, reaches AUROC 0.90 on held-out and 0.91 on LoCoMo. With the block walk inside the chosen sessions it keeps single-fact recall (top 10 +0.002) at 0.43× flat's tokens, against 0.63× for the walk alone. It still grows with history: the session item lists every message's opening. Only its BM25 half is sublinear.
- The thread ledger helps aggregation questions: +0.082 on 60 event-ordering and summarization questions (CI +0.017 to +0.147), +0.10 on summarization, +0.04 on held-out alone (not significant). Evidence in context rises from 0.04 to 0.53 by block provenance, so the answerer, not coverage, now limits it. flash-lite needed deduplication (it looped lines) and produced ~400 threads per conversation; only threads with 3+ facts are scored.
- The rules flag is specific to explicit standing instructions. On LongMemEval's implicit preferences it catches 7% of evidence, harmlessly: relevance alone already puts 96% of that evidence in context.
- Held-out routing on all 200 questions: top-10 share −0.006, top-30 −0.033 (n.s.) at 0.63× tokens.

**Next.** The sublinear gap is now concrete: a bounded session item for the Jev half of the screen (or a BM25-first cascade), and a ledger that merges threads and is read by a stronger answer step. Fair comparisons per `docs/rival-systems.md`: enter our memory as an OmniMemEval backend.

## 2026-09-30 (evening) — Checks before plan v3: block items, rules, count regressor, LoCoMo, leaderboard

**What.** Free checks plus one $0.16 Jev scan. Rival-system survey in progress (`docs/rival-systems.md`); running leaderboard started (`docs/leaderboard.md`).

**What we learnt.**
- Concatenating heads, gist and keywords into one block item ranks worse than heads alone (AUROC 0.76 vs 0.80) at 2.4× the tokens. Block representation is closed.
- The standing-rules flag is precise (AUROC 0.83–0.87 against instruction and preference evidence, 3–7% false positives) and must be always-on: filtering rules by query relevance drops coverage from 0.92 to 0.76, because rules share nothing with the questions they govern. 2k characters is the right slot size.
- The "how many facts" regressor reads BEAM's question templates, not the memory; transfer to LongMemEval collapses (0.57 → 0.3). Dropped; depth must be decided from block-score density.
- LongMemEval cannot test a reranker (Jev already places 0.875 of evidence in the top 10). LoCoMo becomes the transfer set and the comparable baseline.

**Next.** Awaiting approval for plan v3 steps 1–4 with LoCoMo and the rules checks (≈ $8).

## 2026-09-30 (later) — Stage-2 analysis: where sublinear recall is blocked, plan v3

**What.** Five read-only analyses of the plan v2 results (routing loss per level, session representations, residual gap, trained need, validity and cost); key numbers re-derived. Written up in `03-dmm-stage2-analysis.md`. No spend.

**What we learnt.**
- Two kinds of questions. Single-fact types (35% of evidence): a quarter of the blocks holds 90% of the evidence, one session in ten is relevant, and the remaining gap is ranking inside Jev's top 100 (perfect reranking 0.49 → 0.85 coverage) plus unrecognized evidence (P < 0.3, half the misses). Aggregation types (event ordering, summarization; 65% of evidence): evidence spans most blocks and 26–56% of sessions, block separability is 0.63, and even oracle ordering covers 0.47 at 16k. Retrieval is the wrong lever there.
- The session level is where the saving lives and it is not working: every kept config scores all sessions, so the 0.39–0.65× saving is a constant factor. Zero-shot session gists reach AUROC 0.70–0.72 twice; the read-everything bound is 0.76 overall and 0.78–0.96 on single-fact types. A session screen is viable for single-fact questions only and must be trained.
- Trained need works without a type label: a logistic regression on existing features lifts held-out top-10 evidence share by +0.059 (CI +0.028 to +0.093); a count regressor predicts the evidence count at Spearman 0.81. Ceiling on single-fact questions: +0.36 coverage.
- Settled: raw message heads as block items (AUROC 0.83 vs 0.74 for gists); longer heads, block size, diversity rules, typed supersession do not help. Notes v2 stand after fixing the proxy.
- Measurement: held-out routing rows are the harder half (flat R@10 0.22 vs 0.36 on the rest); config choice at n=30 was a tie; coverage predicts accuracy at R² 0.12 pooled, so offline verdicts need QA confirmation; the answer-fact proxy is silent on instruction and preference questions.

**Next.** Plan v3: finish held-out routing; trained reranker plus count regressor in the live path; a trained session screen with a depth policy for single-fact questions; a storage-time thread ledger for aggregation questions; then the BEAM-10M scale test.

## 2026-09-30 — Plan v2, steps 2–7 offline; routing verified live

**What.** Held-out set: BEAM-1M conversations 6–15 (200 questions), used only to confirm. Read-path steps 2–5 judged offline on what reaches the answerer's context (no QA). Notes v2 and hierarchical routing built and checked on small samples first. Spend ≈ $5.40, all OpenRouter; the credit ran out during the last run (116 of 200 held-out questions routed).

**What we learnt.**
- (2) Calibrated context: a gate works, adaptive size does not. Empty context when Jev's top score is below 0.3 gives abstention questions no context half the time on held-out, at unchanged coverage (0.386 vs 0.386) and 0.6% false-empty. A threshold instead of a fixed budget buys nothing at equal context size (0.655 vs 0.657 coverage).
- (3) Reading the reply does not rescue reply-only evidence (recall@10 0.35 → 0.30–0.35). Condensed items rank better overall: exchange notes as index items +0.065 evidence share in the top 10.
- (4) The standing-rules slot works. One write-time Jev question per message ("is this a lasting instruction or preference?") and a 2k-character always-on slot raise instruction and preference evidence in context from 0.59 to 0.92 (dev 100K) and 0.21 to 0.61 (held-out 1M). Cost $0.10 for 17.5k messages.
- (5) Typed supersession and contradiction checks are not reliable on BEAM. Picking the current value among up to 10 candidates: 54%. Pairwise "does the later message update the earlier?": AUROC 0.78 dev, 0.61 held-out. Pairwise conflict: 0.76 at 100K, worse at 1M, where contradiction labels have many non-conflicting copies. The 94% on LongMemEval was a two-message, earlier/later-labelled task.
- (6) Notes v2 keep what the audit found missing (negations, dates bound to events, code values, assistant hypotheticals marked) and are never cut off. On an answer-fact proxy all note formats beat raw and sit near oracle; v2 ties message notes, trading density for fidelity. As index items v2 ranks like v1 at depth 30.
- (7) Routing: raw message heads beat LLM gists as block summaries. Block walk live (blocks of 10 message openings, expand blocks with P ≥ 0.4, at least 8): dev 1M recall level with flat (top 30 −0.013 [−0.063, +0.040]) at 0.39× the tokens; held-out −0.038 [−0.095, +0.016] at 0.65×. LLM gists cost more tokens and lose recall when clipped; session gists separate sessions only at AUROC 0.70, so the session level (the truly sublinear one) does not work yet.

**Next.** Needs OpenRouter credit. Finish held-out routing (84 questions, ≈ $0.25); QA on the combined read path (gate + rules slot + routing + notes v2 context) against raw 16k on dev and held-out; a session-level representation that separates sessions (heads of heads, or trained).

## 2026-09-28 — Failure analysis: what actually breaks, and plan v2

**What.** Five read-only analyses of every BEAM run (retrieval ranks of all evidence, failing answers and judge verdicts read by hand, note fidelity rated twice, per-ability map, system limits); key numbers re-derived. Written up in `02-dmm-failure-analysis.md`. No spend.

**What we learnt.**
- Crowding is the main retrieval failure: aggregation questions sit in threads where 55–117 other messages are also relevant, and a pointwise judge cannot pick among true positives.
- The index never reads assistant replies, yet 37% of evidence involves them; that evidence misses the top 10 about twice as often.
- Relevance is not currency: on BEAM-100K the stale fact outranks the current one in 25 of 37 update questions. The 94% supersession probe was never in the pipeline.
- Filling the budget hurts. With evidence complete, extra context costs ~4 points; abstention and multi-session answers get worse with more budget. Jev's top score alone separates abstention questions (AUROC 0.92), so a calibrated threshold should replace the fixed budget.
- Notes lose content on long messages (16–23% major loss at 1M), drop negations, and detach dates from events.
- Artifacts: the temporal "from X till Y" rubric item fails correct answers on wording; some update labels point at the wrong messages; oracle abstention is trivially perfect; nothing on BEAM was held out.
- Nothing tested is sublinear: every arm scales with history size and differs by a 2–5× constant.

**Next.** Plan v2 in `02-dmm-failure-analysis.md`: held-out BEAM first, then calibrated context size, a reply-aware index, a standing-rules slot, supersession in the pipeline, notes v2, live hierarchical routing, trained need.

## 2026-09-27 (night) — Multi-fact questions: condensation is the lever, not a smarter read

**What.** Tested the four hypotheses for why questions with several evidence messages fail, on BEAM with the same answerer, judge and rubric. Spend ≈ $8.60, of which $3.30 inside the final $4 cap.

**What we learnt.**
- (A) The context budget binds, then stops mattering. At 100K, raw retrieved context goes 0.680 / 0.755 / 0.779 / 0.776 at 8k / 16k / 32k / 64k characters. Questions with 3–9 evidence messages gain +0.075 from 16k to 32k and nothing after; they stall at ~0.70 while oracle context reaches 0.86. At 1M, 32k gives +0.048.
- Assistant replies are 86% of the context and carry 23% of BEAM's evidence. Dropping them is worth only 2 points at oracle level (0.824 vs 0.843), and it lets 2–3× more messages in.
- (B) Notes written at storage time buy density, and pay more as history grows. At 100K, exchange notes (user message and reply condensed together) at 16k add +0.055 on 3–9 evidence (CI +0.009 to +0.106), about what doubling the raw budget buys, with a small, insignificant cost on 1–2-evidence questions. At 1M, plain message notes at 16k beat raw 16k by +0.17 on 3+ evidence and lift the 10+ band from 0.23 to 0.51, above raw context at twice the budget (+0.22).
- (C) An evidence-conditioned second pass does not help. With the top-5 found messages in the state, Jev separates the remaining evidence no better than before (AUROC 0.69 vs 0.70 among ranks 6–100). Missed evidence is on-topic but buried among dozens of same-topic messages; knowing what was found does not tell the filter which of them the question wants. Averaging two passes helps single facts (sampling noise), nothing else.
- (D) *Inconclusive — 44 of 50 session digests were cut off by a 500-token output cap (see 2026-09-28).* A query-free compressed log did not beat query-conditioned retrieval over notes. A timeline of session digests (~22k characters for the whole 1M conversation) plus top raw messages at 32k scores 0.726, level with raw 32k; its 10+ band (0.47) is below retrieved notes at half the budget (0.51). Block digests (one per 10 exchanges) rank poorly for scattered evidence: the top 32 of 84 cover 60% of it.
- Oracle context at 64k on 1M reaches 0.66 on 10+ (0.42 at 16k): the widest questions are budget-bound even with perfect retrieval.

**What it means for the program.** Storage-time condensation is the organ with measured value at scale: a Jev index over condensed items is the best read path we have for multi-fact questions. The rest of the gap to oracle is ranking among same-topic items, which neither a second read pass nor a query-free summary closes. That points at a trained, query-conditioned need signal (H4 proper): the runs above give hindsight labels of which relevant items a question actually needed.

## 2026-09-27 — BEAM QA: where retrieval gains turn into answers

**What.** QA on BEAM with its own rubric judge (gpt-4.1-mini, the official per-item prompt verbatim) for oracle, BM25, Jev, and the 1M block walk. Answerer gpt-6-luna, 16k-character context, as on LongMemEval. Spend ≈ $3.70.

**What we learnt.**
- At 100K the retrieval gain carries into answers: Jev 0.755 vs BM25 0.676 (+0.079, CI +0.044 to +0.116); oracle 0.843.
- At 1M it mostly does not, on 100 questions: Jev 0.674 vs BM25 0.629 (+0.045, CI −0.016 to +0.106); the block walk 0.652 (+0.023, not significant). Oracle 0.792. The retrieval lead (+0.10 R@5) shrinks in QA because the answerer often copes with partial evidence, and because n=100 is too small for a 5-point effect.
- The middle ground is where retrieval matters most. With oracle context, accuracy stays ~0.85 from 1 to 9 evidence messages: the answerer can aggregate a handful of facts when it has them. With retrieved context it falls with evidence count: at 100K, Jev drops from 0.83 (one message) to 0.62 (5–9), BM25 from 0.74 to 0.49. So multi-fact questions fail on finding the facts, not on reasoning over them.
- At 10+ evidence messages even oracle context fails (0.42 at 1M): twenty evidence messages do not fit a 16k-character budget. That band needs condensation (summaries written at storage time), not better retrieval.

- Cross-encoder control, final (bge-reranker-v2-m3, 0.57B, all 337 LongMemEval test questions): R@5 0.763, +0.148 over BM25 but −0.113 below Jev (CI −0.154 to −0.074). Reranking BM25's top 20: cross-encoder +0.131, Jev +0.166. Kev-4B vs the cross-encoder on the 93 shared questions: +0.054, within noise. So Jev is clearly more than a reranker; a 4B open decision model is roughly a good reranker plus calibrated probabilities (ECE 0.04 vs 0.49).

- Why multi-fact questions miss evidence (BEAM-100K, Jev): the evidence is recognized, not found. For 3–9 evidence messages the median P(relevant) of evidence is 0.64, as for single facts, but only 39% of it ranks in the top 10 (54% at ranks 10–100) and a 16k-character context holds 32% of it. Many messages are about as relevant; nothing prefers the needed subset, and raw messages are too bulky. At 1M with 10+ evidence messages, recognition itself degrades (median P 0.29, 64% ranked below 100).
- Hypotheses from this, in test order: (A) the context budget is binding — sweep 8k–64k; (B) per-message notes written at storage time raise evidence density; (C) an evidence-conditioned second pass lifts evidence out of the crowd; (D) a topic ledger (running notes per entity) serves the 10+ band where even oracle context fails.

- Dense-retriever control (Qwen3-Embedding-0.6B, stopped at 205 scorable LongMemEval test questions to free the Mac): R@5 0.693, +0.112 over BM25, level with the cross-encoder (−0.024, within noise), −0.166 below Jev (CI −0.224 to −0.112). Ordering on retrieval: Jev > Kev-4B ≈ cross-encoder ≈ dense > BM25.

**Next.** Budget sweep (A) first. More 1M conversations if the block walk's QA equivalence matters (the retrieval equivalence already holds at 3.4× fewer tokens).

## 2026-09-26 (evening) — BEAM: scale and the cost of reading everything

**What.** Moved to BEAM, whose histories are longer and whose evidence is not stylistically marked. 100K tier: all 20 conversations (400 questions). 1M tier: first 5 conversations (100 questions, ~840 user messages and ~156k tokens per history). Spend ≈ $1.10.

**What we learnt.**
- The filter keeps winning where BM25 degrades. Jev over every message beats BM25 by +0.13 turn R@5 at 100K (0.48 vs 0.35) and +0.10 at 1M (0.30 vs 0.20); at recall@30 the gap is +0.17 and +0.15. All CIs exclude zero.
- It is weaker than on LongMemEval: AUROC drops from 0.99 to 0.86 at 1M, and calibration error rises to 0.11. Longer, denser project chats are harder than inserted personal facts.
- Per-message relevance struggles to gather "every mention". Measured as the share of evidence in the top 30, event ordering and summarization reach ~50% at 100K but only 15–20% at 1M, where they span ~20 messages; "all evidence in top 30" is near zero. Those questions need aggregation, not retrieval. Preference questions are where typed relevance shines: 0.78 vs 0.22 recall@30 at 1M.
- Reading everything is avoidable at 1M. Scan blocks of 10 messages (150 characters of each), then score messages only in the top 8 blocks: recall@10 0.371 vs 0.360 for reading everything, at 46k instead of 156k tokens (3.4× cheaper, $0.0019 per question). This is the first measured constant-factor saving of a structured walk that loses nothing.
- Coarse gists fail. Whole-session heads (400 characters for ~84 messages) rank sessions worse than BM25. The first-stage unit has to be small enough that a head summarizes it.
- Engineering: OpenRouter returns occasional 520 gateway errors; the client now retries them and skips a question instead of crashing the run.

- Need-scored retention is dead in its zero-shot form. On BEAM, query-free "will this be needed later?" separates evidence from other messages at chance (AUROC 0.50–0.53). Its apparent gain under a storage budget is a length artifact: keeping the shortest messages retains more evidence than keeping the "needed" ones (0.72 vs 0.56 at half the storage on 100K; 0.54 vs 0.39 at a quarter on 1M). On LongMemEval need beats shortest but loses to a personal-fact detector. So the frozen version of H4 fails on both benchmarks: need is question-relative, and a query-free judge has no question. The founding report's actual H4 (need trained from hindsight reuse labels) is untouched by this.

- Interim cross-encoder control (bge-reranker-v2-m3, 0.57B, 95 LongMemEval test questions of the single- and multi-session types): R@5 0.695, above BM25 (+0.12) but below Jev (−0.13, CI excludes zero) and level with Kev-4B (−0.05, within noise). Its probabilities are uncalibrated (ECE 0.49 vs Jev's 0.02). So Jev is more than a reranker on retrieval quality alone, and calibration is a second, separate advantage. Whether Kev-4B beats a same-size reranker is still open. The run continues over the remaining question types.

**Next.** Then: a two-level block walk with a cheaper second stage; and QA on BEAM for the winning arms.

## 2026-09-26 (later) — Jev via OpenRouter

**What.** Ran Jev (through OpenRouter, no invite) on the same testbed: flat filter over all 500 questions, supersession probe, need-scored retention, and a session scan over 400-character session heads. Total Jev spend ≈ $2.

**What we learnt.**
- At Jev's scale the filter *is* the index. Scoring every message alone beats tuned BM25 by +0.26 turn R@5 (0.875 vs 0.614) and reaches R@10 0.967, at $0.0011 and 0.7 s per question. QA rises from 0.734 to 0.910, 2.5 points under the oracle ceiling.
- Its probabilities are calibrated out of the box (ECE 0.021, AUROC 0.994), so thresholds can replace a fixed top-k.
- Fusion with BM25 now hurts: BM25 only adds noise once the filter is strong. The Kev-0.8B lesson ("fusion partner") was a small-model lesson.
- Typed questions solve supersession at this scale: 94% correct on "which message holds the current value", with or without dates. Update-correctness does not need a knowledge graph here. Kev-0.8B was at 41%.
- Need-scoring is confounded by the benchmark's style. "Will this be needed later?" keeps far more evidence than recency under a budget (77% vs 54% at half the storage), but a plain "is this a personal fact?" keeps 93%. LongMemEval's evidence is personal facts inserted into generic chat, so it cannot tell need from style. H4 needs a benchmark whose evidence is not stylistically marked.
- Structured walks trade a little recall for reads. Scanning 400-character session heads with Jev, then scoring messages in the top 10 sessions, reads half the tokens and loses 0.027 R@5. On LongMemEval-S histories are too short for this to matter; it is the arm to test on BEAM's 1M-token histories.

Kev-4B on the first 100 test questions (93 scorable, stopped there to free the Mac): R@5 0.753 vs Jev 0.828 on the same questions (−0.075, CI −0.13 to −0.02), vs BM25 0.581 (+0.17) and Kev-0.8B 0.484 (+0.27); calibration error 0.042. At 65 questions it had looked within 0.03 of Jev; the gap grew with more data. The open 4B model is a usable index, clearly below Jev.

**Next.** Cross-encoder control on the GPU day. BEAM for scale and for a need signal that is not pure style.

## 2026-09-26 — DMM track, day 0–1

**What.** Started the decision-model memory track (report `01-decision-model-memory.md`, decisions D14–D17). Question: can a System One decision model (Jev, or open clones like Kev) asking "is this memory needed for this query?" of every stored item replace embedding retrieval, and can its typed questions supply storage policy?

**What we learnt.**
- A small decision model cannot be the index. Zero-shot Kev-0.8B scoring every memory ranks far below tuned BM25 (turn R@5 0.41 vs 0.61).
- It is a strong second opinion. Its mistakes barely overlap with BM25's: rank fusion reaches R@5 0.71 (+0.095) and lifts QA from 0.73 to 0.80, both significant. Letting it rerank only BM25's top 10 reads 5% of the text and still adds +0.056 R@5.
- Retrieval is the whole problem on LongMemEval. When the evidence is in context, the answerer is at 0.94 in every arm, the same as with oracle context. So retrieval gains pass straight through to QA.
- Typed judgments fail at 0.8B. Asked which of two dated messages holds the current value, it is right 41% of the time, below chance. Its probabilities are overconfident (ECE 0.21 despite AUROC 0.93).
- The testbed is trustworthy and cheap. Metrics match LongMemEval's reference code on all 27,000 values checked. Answerer noise is ~2 points (gpt-6-luna). Total spend so far $1.28.
- Jev needs no TypeSafe invite: OpenRouter serves it at `/api/v1/systemone` with an ordinary key. A full LongMemEval-S pass costs ~$0.57, because the benchmark's retrieval unit is short user turns.

**Gotchas.** Raw per-item score files (~4 MB each) exceed the repo's 2 MB hook, so they stay local under `results/dmm/`; the registry records the exact commands to regenerate them. The paper's whitespace BM25 is a weak control; the tokenized one is +0.11 R@5 stronger, and it is the one we beat. Kev servers of different sizes report the same model name, so the answer cache is namespaced by run name. The first Qwen3.5-4B download stalled at 0 KB/s over HF's Xet transport; `HF_HUB_DISABLE_XET=1` fixed it.

**What the next experiments will tell us.**
- Kev-4B and Jev over every memory: does scale let the filter stand alone? If yes, a memory with no index works at ~$0.001 per query. If no, the decision model's role is a fusion partner.
- A same-size cross-encoder reranker as control: if a 0.6B reranker matches Kev's fusion gain, "decision model" adds nothing beyond "reranker", and the novelty must come from typed questions.
- Supersession with Jev and Kev-4B: is update-correctness a size problem? If they pass, "which fact is current" needs no knowledge graph. If they fail, the graph arm comes back.
- Need-scored retention: does "will this be needed later?" beat keeping the most recent messages under a storage budget, and does it beat a plain personal-fact detector (which would mean it only spots the benchmark's style)? This is the frozen-model version of the founding report's H4.
- BEAM at 1M tokens: does session-scan-then-expand keep recall when histories exceed any context window, and do one-time gist costs pay off across its 20 questions per history?

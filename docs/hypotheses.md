# Open hypotheses

What the first half of BEAM-10M suggests and what would test it. Each is judged on the routing objective (`docs/routing-objective.md`): dev conversations first, validation for what survives, QA last. Earlier verdicts are in `docs/rnd-loop.md` and `docs/components.md`; where a hypothesis meets one, it says so.

## Routing and budget

**R1. The walk's depth must grow with the history.** The session allowance is a fixed 9,000 tokens: about a quarter of the ten sessions at 1M, 4 of 110 at 10M. The ranking would support more: an evidence session is in the top 16 for 78% of evidence groups on dev and in the top 32 for 93%. Meanwhile 43% of the tokens score every topic list and every note thread, and over a quarter of the exchange allowance is never used. *Test:* replay splits of the same 116k tokens from a full table of scores; allowances as shares of confidence mass, no fixed counts.

**R2. An item written for the decision model needs no screen.** Round 1: a list of a session's specific subjects ranks as the trained screen with its keyword features does, on the decision model's score alone. The teacher (the session's full notes) is 17 points higher at the top 16. *Test:* optimize the writer against the teacher's verdicts: tell it which subjects the whole conversation shares, hold it to a length, vary the question asked of the item.

**R3. How much can one item stand for?** A session's 3,500 tokens of notes are still recognised (91% in the top 16), so the decision model is not the limit at that size. Unknown: where recognition falls as an item covers more, which sets the fan-out of any level above sessions. *Test:* items covering 1, 3, 10 and 30 sessions, written and concatenated, on the same candidates.

**R4. Several needs, several walks.** Temporal, update and contradiction questions need two places, an ordering about nine. One ranking per question finds every group's session in the top 16 for 70% of temporal and update questions and 30% of orderings (all five conversations). *Test:* state the needs first (the decision model or the answerer), walk once per need, same total tokens.

## Projections of the same facts

The facts are written and hold what questions ask: the decision model recognises an evidence group from its block's notes as often as from the exchange itself (78% and 77%). What is missing is the arrangement. Themes are one projection, and at 10M a few of them cover over a hundred sessions.

**P1. By subject.** File each fact under the thing it is about (a tool, a metric, a person, a decision), so a node is bounded and a question that names the thing lands on it. *Test, by construction:* regroup the existing facts by subject, write items for the groups, measure recognition and the walk against sessions at equal tokens.

**P2. By time.** A chain per subject (each state with its date, the latest at the head) and a timeline of dated events. "What is it now", "what was it before" and "how long between" then read off one node. Earlier verdict to respect: a model asked whether a later message updates an earlier one was unreliable on BEAM (AUROC 0.61 held out), so the chain is built from subject identity and dates, never from a supersession judgement. *Test:* on update and temporal questions, do both evidence facts sit in one chain, and does the walk reach the chain?

**P3. Links across sessions.** Written at storage (a fact points to the earlier state of its subject) or found at recall through the subject node. *Test:* after P1, count the cross-session evidence pairs each route connects, and its cost.

## What the context holds

**C1. Facts with their sentence, exchanges for detail.** A quoted exchange is the user's message and the reply, up to 6,000 characters. A median of 8 exchanges clear the relevance floor and 3 fit in 16,000 characters. A fact is one line. *Test:* the same walk, the context filled with facts and the sentence each came from; evidence groups in context, then QA on dev.

**C2. A fact points to its exchange.** Today a fact knows its block of ten, so reading on from a relevant fact means scoring ten exchanges. A pointer to the one exchange removes that step. *Test:* tokens and evidence read per question with and without it.

**C3. What a user denies is a claim.** "I have never done X" was not written in the one contradiction case read. *Test:* count denials among the contradiction questions' evidence and in the notes of their blocks.

## The reader

**D1. Evidence the decision model does not recognise.** In 14 of 108 groups neither the exchange nor its notes reaches 0.3. *Test:* read them; is the question indirect (a preference to follow, an instruction), and would a different question to the model find them?

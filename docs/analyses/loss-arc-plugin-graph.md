# Coding sessions: where the plugin's graph loses to reading everything

The plugin's graph against the flat filter on ARC-AGI's history (335 exchanges, 57 questions in two sets), each answered and judged twice. For this run the notes were written from whole replies. 13 questions are decisive: the graph wins 6 and loses 7.

Three losses are real. In each, the block holding the evidence was never opened. In two of them the block was judged by prompts that do not describe it: a coding prompt says "continue" and the reply holds what happened. The other four losses are one judge miss and three questions where neither arm showed the evidence. Three wins come from the rules slot. The other three are noise.

The questions quote private sessions, so this file gives qids, ranks and scores, not text.

## Cases

| qid | flat → graph | lost at | evidence shown (graph / flat) | what the deciding component saw |
|---|---|---|---|---|
| v2 information_extraction-5 | 1.0 → 0.0 | block scorer | no / yes | block 5th of 32 at p 0.10, two opened. A 44-char prompt; the fact 482 chars into the reply. Keyword rank 26; the feeder scores 20. |
| v3 information_extraction-0 | 1.0 → 0.0 | block scorer | no / yes | block 22nd of 32 at p 0.07. A 48-char prompt; the fact 422 chars into the reply. Keyword rank 26. |
| v2 knowledge_update-5 | 0.75 → 0.5 | block scorer | no / yes | block 5th of 32 at p 0.27, two opened. The evidence is the user's own 733-char prompt. Keyword ranks 143 and 253. |
| v3 knowledge_update-0 | 1.0 → 0.5 | judge | yes / yes | evidence 1st at p 0.95. Both graph answers state the fact. A "does not present" item was failed for text neither answer contains. |
| v2 information_extraction-1 | 0.5 → 0.0 | neither arm | no / no | scored at p 0.37, 11th of 34, six shown. Flat's half credit came from related exchanges. |
| v2 knowledge_update-3 | 0.625 → 0.5 | neither arm | no / no | block 5th at p 0.29. |
| v3 information_extraction-2 | 0.5 → 0.0 | neither arm | no / no | block 18th of 30 at p 0.08. |
| v2 instruction_following-1 | 0.5 → 1.0 | rules slot (win) | — | six standing instructions shown on every question; flat shows none. |
| v3 instruction_following-0 | 0.0 → 0.5 | rules slot (win) | — | the judge credits the instruction the slot carried. |
| v3 instruction_following-3 | 0.75 → 1.0 | rules slot (win) | — | as above. |
| v2 abstention-0 | 0.0 → 1.0 | noise (win) | — | flat answered from a near match that the question's writer counted as absent. |
| v3 abstention-1 | 0.0 → 0.5 | judge (win) | — | the graph's passing answer invents the same value the judge failed elsewhere. |
| v3 knowledge_update-1 | 0.75 → 1.0 | answerer (win) | yes / yes | same evidence in both contexts. |

## Counts

- Block never opened: 3 losses (one with a fitting prompt, two whose prompts say nothing of the fact).
- Neither arm showed the evidence: 3 losses. Not a graph defect.
- Judge: 1 loss, 1 win. Answerer: 1 win.
- Rules slot: 3 wins. Abstention by not finding a near match: 1 win.

## What the hypotheses got right

- "Facts deep inside long replies" is half right. The facts are in replies in two of three real losses, but near the start (78 to 482 chars), not deep. They are lost before any reply is read: their block is judged by its prompts, and the walk opens two blocks.
- "The note writer sees 300 characters of each reply" is true and beside the point: notes never reach the block scorer. Reading whole replies left QA unchanged (+0.018 [−0.044, +0.083]) and folded the history into 5 topic threads, one of 652 notes. With reply heads the same builder keeps 55.
- Not hypothesized: the graph packed its context differently from flat. It skipped an exchange that did not fit and admitted smaller, lower-scored ones. It also dropped the reply of an exchange it showed as a standing instruction.

## Repairs

Measured by whether the evidence reaches the context, on the 45 questions with evidence. The probe replays the walk from cached scores, so a variant costs only its new filter calls.

| read | evidence shown | any shown | filter tokens |
|---|---|---|---|
| flat | 0.689 | 0.733 | 228k |
| graph as measured | 0.589 | 0.622 | 43k |
| + flat's packing | 0.615 | 0.644 | 43k |
| + the keyword feeder's next ten | 0.630 | 0.667 | 48k |
| + block notes ordered by the question, 1,000 chars | 0.626 | 0.667 | 50k |
| + block notes, 4,000 chars, twice the blocks | 0.637 | 0.667 | 79k |
| twice the blocks, no notes | 0.585 | 0.622 | 59k |

1. **Pack the context as flat does.** Shipped. Free, one question more, and an exchange shown as a standing instruction keeps its reply. Same candidates, flat's own packing, so no regression is expected.
2. **Score the keyword feeder's next ten.** One question more for 11% more tokens: three never-scored evidence messages rank 26th. Not shipped, because the cut is fit to this project's ranks.
3. **Block notes ordered by the question.** One question more for 17% more tokens. They raised the right block in two of the three losses. One note phrases a follow-up as a state, and the filter does not connect the two. Not shipped.
4. **Open more blocks.** No gain. More candidates crowd the 16k context.

Unfixed: 10 of 13 never-scored evidence messages rank 67th or worse by keyword, in blocks whose prompts do not describe them. Only a better description of a block than its prompts or these notes will reach them.

One project, 57 questions, three real losses. Every repair moves at most one of 45 questions, so none is significant on its own.

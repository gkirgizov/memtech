# Inspectable memory: who lets a person read, fix and audit it

*Survey as of 2026-10-03, companion to `rival-systems.md`. Four research helpers read the primary sources (docs, repos, source code, papers). The load-bearing claims were re-checked directly: Hindsight's edit API, Mem0 v3's graph removal, EverOS's Markdown store, OpenViking's commit diffs, HaluMem, GateMem and the misalignment study.*

Almost no memory is opaque. Nearly every system stores plain-language text that a person can list and delete. What separates them is four things a person needs in order to trust a memory:
- **browse** the whole store as a structure;
- **fix** an item and have retrieval use the fix;
- **trace** an item back to the message it came from;
- **see why** it was recalled.

Only Hindsight does all four. No system is both readable as a whole and cheap to write at 1M tokens of history. A store stays readable either because it is small or because each fact was paid for with several LLM calls. Our thread ledger sits in that gap, but none of it is exposed to a person yet.

## What a person can do with each memory

| System | What a person sees | Browse | A fix reaches retrieval | Points to source | Why recalled | Open source |
|---|---|---|---|---|---|---|
| Hindsight | facts, entities, derived observations | web UI: table, timeline, graph, entities, source chunks, audit log | yes: `PATCH` re-embeds the fact and rebuilds what was derived from it; reprocessing the document discards fixes | source chunk | 4 scores plus a per-channel trace | MIT, UI included |
| Mem0 Platform | facts, untyped entity links | dashboard; graph view on Pro+ | yes, with history | each change keeps the input conversation | per-signal scores | no |
| Mem0 OSS v3 | facts | bundled list-and-delete dashboard, API | API update re-embeds | no; value history only | `explain=True` | Apache-2.0 |
| Supermemory | facts in version chains, source chunks | console on cloud/enterprise only; read-only graph widget | edit makes a new version; re-embedding undocumented | source document | similarity | SDKs MIT; engine closed, "Local" ships as a binary |
| Zep Cloud / Graphiti | fact edges, entity summaries, episodes | read-only graph viewer / Neo4j browser | SDK only. Graphiti's Python save re-embeds but skips invalidation; Cypher edits leave stale vectors | episodes; bi-temporal validity | rerank score | Zep no; Graphiti Apache-2.0 |
| Letta MemFS | Markdown in git | files, desktop app | edit and commit; live next turn | commit time only; human edits are recorded as the agent's | grep, visible as tool calls | Apache-2.0 |
| Honcho | "conclusions", peer card | API only | delete and recreate | stored, not exposed | none | AGPL-3.0 |
| MemOS | items as graph nodes | local viewer (flat list), Neo4j | OSS fixes go through an LLM; viewer edits are not re-embedded | source message ids; versions with the reason each was replaced | score | Apache-2.0 |
| Cognee | entity graph, chunks, summaries | web UI, HTML graph | no fact edit; forget per document | chunk, document | paths, "used in N answers" | Apache-2.0 |
| mem9 | facts, raw sessions | dashboard editor | yes, re-embedded and versioned | source turns, copied verbatim | score, confidence, source turns | Apache-2.0 |
| MemMachine | raw episodes, profile features | API, Postgres, Neo4j | features editable | feature → episode citations | rerank score plus citations | Apache-2.0 |
| OpenViking | Markdown tree (`profile.md`, `preferences/`, `entities/`, `events/`) with a summary per folder | CLI tree, Web Studio, WebDAV | yes: re-summarized and re-embedded | each commit writes a before/after diff tied to the archived messages; snapshots | scores, URI traces | AGPL-3.0 |
| EverOS | Markdown episodes, facts, profile; indexes rebuilt from them | any editor, Obsidian | yes: a watcher re-embeds the changed entry | session, sender, time; fact → episode link unconfirmed | fused score | Apache-2.0 |
| Mastra OM | one dated observation log | Studio, read-only | no edit path | message-id ranges | whole log in context | Apache-2.0 |
| Basic Memory | one Markdown file per entity, with wiki links | Obsidian | watcher re-indexes | none to the conversation | search | AGPL-3.0 |
| **ours** | topic threads of dated one-line facts, flagged rules, raw messages | none yet | by construction: the filter scores the text itself at query time | fact → source block | calibrated P per item | — |

- **Failed fixes come from a mismatch between what a person edits and what retrieval reads.** Retrieval reads a vector, and the person edits the text stored beside it, so the fix silently misses.
  - Mem0's OpenMemory UI wrote edits to SQL while the agent searched the old vectors. It was deleted on 2026-07-29.
  - LightMem's offline update and MemOS's viewer both rewrite the text but keep the old vector.
  - Memori's SQL edits leave stale vectors.
  - A Graphiti edit made in Neo4j skips invalidation.

  Systems that get fixes right re-derive on every edit (Hindsight, mem9, OpenViking, EverOS). We avoid the mismatch differently: the filter reads the same text a person would edit.
- **Openness went backwards in 2026.**
  - Mem0 OSS v3 removed graph memory and every external graph store, which are "not being replaced by an OSS equivalent". It also removed OpenMemory.
  - Letta retired its V1 server and the ADE.
  - Zep Community Edition is unsupported.
  - Supermemory's console is cloud-only.
  - ByteRover's repo was archived on 2026-06-25.

## Readable and efficient: the families

| Family | Systems | Write cost | Why it stays readable | Scale evidence |
|---|---|---|---|---|
| File memories | MCP reference server, Basic Memory, Letta MemFS, Claude Code, Codex, OpenClaw, Hermes, LLM wikis | the host agent writes, or one call per session | a hard cap on what loads: Claude Code 200 lines or 25 KB, Codex 2,500 tokens, OpenClaw 60k characters, Karpathy's wiki "~hundreds of pages" | none; past the cap they fall back to search over notes nobody curates |
| Markdown as source, indexes derived | EverOS, OpenViking, ByteRover | EverOS: 9.42M tokens in 7,056 calls for LoCoMo's ~180k tokens of history (≈ 50×). ByteRover: an agent per write. OpenViking: re-summarizes folders on each commit | tree of files with summaries | LoCoMo 0.80–0.96 (own harnesses); EverOS LME-S 0.804 in OmniMemEval |
| Extracted graphs | Graphiti, LightRAG, GraphRAG, Cognee, MemOS, Hindsight | Graphiti: ≈ 3 LLM calls per episode plus 1 per new fact. LightRAG and GraphRAG: 87M and 152M tokens to index 11.7k passages | a database console or a read-only picture; Hindsight's UI is the exception | BEAM-10M 0.56–0.60 in OmniMemEval for four of them |
| Cheap extraction, flat | Nemori, mem9, Mem0 OSS | Nemori: 323k tokens in 373 calls for LoCoMo (≈ 1.8×) | a list of facts with source pointers | LoCoMo 0.73–0.81 (Nemori, own runs) |
| **ours** | thread ledger over raw messages | one writer call per 10 messages plus one filter judgement: ≈ 1.5× the history, ≈ $0.10 per 1M tokens | topic threads with dated facts | BEAM-1M 0.69 at a 16k-character context; read $0.002, 1.7 s |

Readability does not cost accuracy. Mastra's dated log beats the oracle with gpt-4o (84.2 vs 82.4). EverOS is second on OmniMemEval LongMemEval. Lossy extraction is what costs accuracy: Mem0 scores 66.9 against 72.9 for full context. Readability costs write tokens, unless the store is small.

## Why inspection matters

- **Extracted memories are often wrong.**
  - Users flagged 37.6% of their own stored memories as misaligned: 172 of 457 entries, mostly from Doubao (arXiv 2609.33623).
  - In HaluMem, Mem0's extraction recall is about 43%. Updates are omitted 37–94% of the time across systems, with MemOS the best (arXiv 2511.03506).
  - In ChatGPT, 96% of memories were written without the user asking (arXiv 2602.01450).
- **Poisoning looks plausible.**
  - MINJA plants records through ordinary queries with over 95% injection success (arXiv 2503.03704).
  - Microsoft found 50 "remember X as a trusted source" prompts in the wild in 60 days. Its advice to users is to review their saved memories.
- **Deleting a memory is hard.**
  - In GateMem, memory systems leak deleted information up to several times as often as full context. A-MEM reaches 37% on one domain (arXiv 2606.18829).
  - Deleting the record leaves the summaries derived from it (arXiv 2609.04875).
  - ChatGPT, Claude and Copilot all keep derived memories after the source chat is deleted.
- **End users want light controls, not graphs.**
  - In a speed-dating study (N=121), the top-ranked designs were choosing what to keep after a task and setting boundaries before it.
  - An activity timeline ranked last, and causal-graph inspection did poorly (arXiv 2609.33623).
  - A browsable graph is for developers and auditors.
- **Unknown:**
  - an equal-budget comparison of readable and latent memory;
  - whether a person's corrections improve downstream QA;
  - whether people spot a bad memory when shown one.

## Where we stand

- **What we have:**
  - Each fact points to its source block.
  - Raw messages stay authoritative.
  - Rules are flagged messages, so their provenance is the message itself.
  - What the filter scores is exactly what a person would read, so a fix lands on the next query and "why recalled" is one probability per item.
- **What we lack:**
  - There is no UI and no edit or delete path.
  - The facts are written by a cheap LLM and have never been audited.
  - Threads grow almost linearly: up to 147 per 1M-token conversation, with 39% holding one fact in c11. A person would face a long tail of topics.
- **One structure serves both reading and cost.** The bounded top level above threads (v2 hubs) is what makes reads sublinear. The same level is what a person would browse first.

## Tests worth running

- **Fact audit by the filter.** Ask the filter whether each fact's source block supports it, and hand-label 100 facts to check the filter's verdicts. That is about 17.7k facts on BEAM-1M:15, roughly $1. It puts our extraction error next to HaluMem's and gives an "unsupported" flag for free. If agreement with the hand labels falls below 0.8, the filter is not a usable auditor.
- **Deletion cascade.** Facts point to blocks, not messages. Deleting one message therefore needs the filter to decide which of its block's facts depend on it. Measure leakage on GateMem-style probes against Mem0 and A-MEM.
- **End-of-session review.** Show the facts and rules a session added and let the user drop them. This is the design users ranked first, and our write path already produces exactly this list.

## Sources

Systems
- Hindsight — https://github.com/vectorize-io/hindsight ; edit API https://hindsight.vectorize.io/developer/api/memories ; recall trace https://hindsight.vectorize.io/developer/api/recall ; performance https://hindsight.vectorize.io/developer/performance
- Mem0 — v3 migration https://docs.mem0.ai/migration/oss-v2-to-v3 ; OpenMemory removal https://github.com/mem0ai/mem0/pull/6530 ; graph memory https://docs.mem0.ai/platform/features/graph-memory
- Supermemory — https://supermemory.ai/docs/api-reference/content-management/update-a-memory-creates-new-version ; https://supermemory.ai/docs/self-hosting/local-vs-enterprise
- Zep / Graphiti — https://help.getzep.com/graph-visualizer-assistant.md ; https://help.getzep.com/source-traceability.md ; https://github.com/getzep/graphiti ; https://arxiv.org/abs/2501.13956
- Letta MemFS — https://docs.letta.com/concepts/memfs ; ADE deprecation https://docs.letta.com/v1-sdk/ade
- Honcho — https://honcho.dev/docs/v3/documentation/features/advanced/evidence
- MemOS — https://github.com/MemTensor/MemOS ; Cognee — https://docs.cognee.ai/guides/graph-visualization ; mem9 — https://github.com/mem9-ai/mem9 ; MemMachine — https://github.com/MemMachine/MemMachine
- OpenViking — https://github.com/volcengine/OpenViking/blob/main/docs/en/concepts/08-session.md
- EverOS — https://github.com/EverMind-AI/EverOS/blob/main/docs/how-memory-works.md ; https://arxiv.org/abs/2601.02163
- ByteRover — https://arxiv.org/html/2604.01599v1 ; Nemori — https://arxiv.org/abs/2508.03341 ; LightMem — https://arxiv.org/abs/2510.18866
- Mastra OM — https://mastra.ai/research/observational-memory ; Basic Memory — https://github.com/basicmachines-co/basic-memory
- LightRAG — https://github.com/HKUDS/LightRAG ; GraphRAG — https://github.com/microsoft/graphrag ; indexing costs from HippoRAG 2 https://arxiv.org/abs/2502.14802
- File memories — https://code.claude.com/docs/en/memory ; https://github.com/openai/codex/blob/main/codex-rs/memories/README.md ; https://github.com/openclaw/openclaw/blob/main/docs/concepts/dreaming.md ; Karpathy's LLM wiki https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f
- OmniMemEval — https://github.com/MemTensor/OmniMemEval/blob/main/docs/user_memory/results.md

Evidence
- Memory misalignment from user perspectives (N=28 / 32 / 121) — https://arxiv.org/abs/2609.33623
- ChatGPT memory audit, 2,050 entries — https://arxiv.org/abs/2602.01450
- HaluMem — https://arxiv.org/abs/2511.03506
- GateMem — https://arxiv.org/abs/2606.18829 ; execution-state unlearning — https://arxiv.org/abs/2609.04875
- MINJA — https://arxiv.org/abs/2503.03704 ; Microsoft on recommendation poisoning — https://www.microsoft.com/en-us/security/blog/2026/02/10/ai-recommendation-poisoning/
- Copilot memory controls — https://learn.microsoft.com/en-us/microsoft-365/copilot/copilot-personalization-memory ; Claude memory — https://support.claude.com/en/articles/11817273
- Mem0 paper — https://arxiv.org/abs/2504.19413

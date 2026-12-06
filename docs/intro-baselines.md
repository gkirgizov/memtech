# Intro: the models, baselines and benchmarks in the DMM track

A reader's guide to every named thing in `01-decision-model-memory.md` and `JOURNAL.md`. Each entry says what it is and how it works, in a paragraph.

## The shape of a memory system

A conversational memory has three jobs. **Store** the past (here: every user message, with its date). **Retrieve** the few items that matter for the current question. **Read**: an answering LLM gets the question plus the retrieved items and writes the answer.

Retrieval is the expensive part to get right, because the store grows without bound while the answerer's context stays small. Everything below is about retrieval, and about how to measure it.

## Index, and why a decision model is not one

An **index** is a structure built once, at write time, so that a query can find relevant items without reading all of them. A book index maps words to pages. BM25 maps words to messages. An embedding index maps each message to a point in space and finds the nearest points to the query's point. Building costs O(N) once; each query then touches only a small part of the store, which is what makes retrieval fast and sublinear.

A **decision model** has no index. It reads the query and each candidate together and answers "is this relevant?" for that pair. Nothing is precomputed, so every query re-reads every candidate: O(N) per query. That is also why it is more accurate: it judges the actual pair instead of comparing two precomputed summaries.

So "the small decision model cannot be the index" meant: Kev-0.8B, asked about every message, ranked worse than BM25, so it could not replace the index as the thing that narrows the store. Jev can: scoring every message alone beats BM25 by +0.26 recall. The price is that its cost per query grows with the store (≈ $0.001 for a 48-session history), which is why the structured arms below put a cheap first stage in front of it.

## Retrievers and rankers

**BM25.** The classic lexical ranking formula behind most search engines. A message scores high when it shares words with the query, weighted up for rare words and down for long messages. No learning, instant, free. It misses paraphrases ("my car" vs "the vehicle"). We use a tokenized, lowercased variant as the control; the paper's version splits on spaces only and is much weaker.

**Dense retrievers (Contriever, Stella).** Neural encoders that map any text to a vector so that texts with similar meaning land close together. The store is encoded once (an index); a query is encoded and its nearest vectors are returned. They catch paraphrases but compress each message into one vector before seeing the question. LongMemEval's paper reports these; we cite their numbers and run them on the GPU day.

**Cross-encoder reranker (e.g. Qwen3-Reranker-0.6B, bge-reranker).** A model that reads the query and one candidate together and outputs a relevance score. More accurate than dense vectors, too slow to run over a whole store, so it reranks a first stage's top results. It is the control that matters: a Jev-style filter used as a reranker is, mechanically, a cross-encoder.

**Reciprocal-rank fusion (RRF).** A way to combine two rankings: each item scores 1/(60 + its rank) in each list, summed. It rewards items both rankers like and needs no score calibration. Used here to combine BM25 with a decision model.

## Decision models ("System One" models)

**Jev** (TypeSafe AI, released 2026-09-15). A model that does not write text. You send a *state* (any text) and a set of typed *questions*: yes/no ("Noul", returns a probability), multiple choice (up to 255 options, returns a distribution), or an ordered score. All questions are answered in one call, each isolated from the others, with probabilities trained to be calibrated. Architecture is undisclosed; outside probing suggests a transformer that reads the state once and answers each question in its own branch. Price $0.042 per million input tokens, output free. We call it through OpenRouter's `/api/v1/systemone` endpoint.

**Kev** (open source, Apache-2.0). A community re-creation of Jev's interface on Qwen3.5 base models (0.8B, 4B, 9B): a small LoRA adapter plus a "pointer head" that scores answer options. Trained on ~12.6k public and generated examples. Speaks Jev's exact API, runs on a Mac through Apple's MLX. We use it as the free, local, open stand-in for Jev.

**Other clones** (reflex, JevK5, Nimble, …). Same idea: a Qwen3.5 4B–9B model plus a LoRA, reading answer-letter probabilities after one pass. Not run yet; they are candidates for the GPU day.

**Packing** is how memory items are laid out in a request. *Branches* (our default): the query is the state, and each memory item is one yes/no question, so one call scores a whole history. *Pairs*: one call per item. *Pointer*: all items in the state, one question per item id.

## Memory arms (the architectures compared)

- **Flat filter**: the decision model scores every stored message; take the top. No index.
- **Rerank**: BM25 picks the top k messages; the decision model reorders them. Reads only k messages.
- **Fusion**: BM25 and the decision model both rank everything; combine with RRF.
- **Scan → expand**: rank sessions first (by BM25, or by the decision model reading a short "gist" of each session), then score messages only inside the top sessions. A two-level walk that reads a fraction of the store.
- **Need-scored retention**: under a storage budget, keep the messages the model rates most likely to be needed later; compare with keeping the most recent, or a random subset.
- **Supersession probe**: given an old and an updated fact, can the model pick the current one? Tests whether update-correctness needs a knowledge graph.

Because questions in one call are isolated, rerank and scan → expand can be computed exactly from the flat run's per-message scores; only their read cost differs.

## Benchmarks

**LongMemEval** (ICLR 2025; primary). 500 questions, each over a synthetic chat history between a user and an assistant; the S variant has ~48 sessions (~115k tokens) per question. Question types: single-session facts, multi-session synthesis, temporal reasoning, knowledge updates, preferences, and unanswerable questions. Gold labels mark which user messages contain the evidence, so retrieval can be scored without any answering model.

**BEAM** (ICLR 2026; next). 100 long conversations of 100k to 10M tokens, 20 questions each, with message-level evidence labels and separate labels for stale vs updated facts. Used to test scale (histories larger than any context window) and to amortize gist-building over many questions per history.

**LoCoMo** (2024). 10 long conversations, ~2k questions, evidence labels. Small and noisy (6% wrong gold answers); used only as training labels for fine-tuning a filter later.

## Metrics

- **Recall@k (turn / session)**: share of questions for which *all* evidence messages (or their sessions) are in the top k. LongMemEval's own definition, reproduced exactly.
- **NDCG@k**: like recall, but rewards putting evidence higher in the top k.
- **AUROC**: probability that a random evidence message scores above a random non-evidence one. 0.5 is chance, 1.0 is perfect separation.
- **ECE** (expected calibration error): how far the model's stated probabilities are from observed frequencies. 0.02 means "80%" really is right about 80% of the time.
- **QA accuracy**: an answering model (gpt-6-luna) reads the retrieved context and answers; a judge model (gpt-5-mini) marks it right or wrong with LongMemEval's per-type prompts. Oracle context (only the evidence) gives the ceiling, no context gives the floor.
- **Δ with 95% CI**: paired difference against the BM25 control on the same questions, with a bootstrap confidence interval; a CI that excludes zero is a real difference.

# Native Memory for LLMs: From Bolted-On Stores to In-Loop Learned Memory

*Founding background report for the memtech R&D program. 2026-08-03.*
*Status: v0.1 — synthesis draft; Appendices A/B carry citation verification and a Dec-2025→Aug-2026 literature sweep.*

---

## 0. Thesis and scope

Two different things get called "LLM memory" and conflating them wrecks research programs:

- **Content-memory**: the product feature — remembering user facts, past sessions, preferences. Today implemented with engineering (vector stores, summaries, profiles).
- **Mechanism-memory**: the architectural question — by what learned operations does information persist, compress, and return across time, inside the model's own computational calculus.

This program targets mechanism-memory. Content-memory is its eventual consequence, the way "translation" was a consequence of attention, not its definition.

Formally, we want three coupled operations, learned end-to-end:

- **R (retrieval)**: query → content, where the query is internal model state, not text.
- **S (storage)**: experience → state update, under a bounded state budget.
- **C (condensation)**: state → smaller state, preserving *future utility*, not past surface form.

S and C are one operation viewed at different granularity — storage under a bound *is* compression — and the report treats them together. I'll additionally distinguish **consolidation**: transfer of content *between* stores operating at different timescales (context → fast state → weights). Condensation is synchronic; consolidation is diachronic. Both are missing from today's stack.

The report's method is the analogy you proposed, taken seriously as a *directed* structure: decompile what actually happened between word2vec (2013) and the Transformer (2017), extract the transferable invariants as design laws, and superimpose them on the current memory landscape to see where the vector points. 

Positions this report takes that go beyond survey (so you know what is synthesis and what is literature):

1. Five "laws" extracted from the 2013→2017 transition (§1) as filters on memory designs.
2. The transformer is *already* a full memory system sitting at a degenerate point of the design space; retrieval is essentially solved and already learned — the missing organs are bounded storage, condensation, and consolidation (§2).
3. The field's unification already exists: **memory = learning at another timescale**; fast weights ≡ linear attention ≡ online regression; ROME-style knowledge editing and DeltaNet-style writes are literally the same rank-one operation applied at different timescales (§3).
4. The binding constraint is not architecture but **training signal**: natural text under-supervises memory. The signal must be manufactured — and it can be, largely from the stream itself: surprise as write signal, hindsight-realized reuse as retention label, future-behavior matching as condensation objective ("next-need prediction" as the memory analog of next-token prediction) (§4).
5. A **write–read asymmetry principle**: supervision for reads is immediate, for writes delayed; therefore prefer error-correcting, recoverable writes, and put learned intelligence at read time wherever budgets allow (§7).
6. The cheap experimental path is **grafting**: pretrained models already contain sparse, universal retrieval circuitry ("retrieval heads"); build learnable storage/condensation that is *legible to frozen retrieval*, rather than re-learning retrieval (§7, H1).
7. Temporal placement: the memory field entered 2026 at its "2015" — mechanisms proliferating, unification just published, data pressure not yet industrialized. The Dec-2025→mid-2026 wave (Appendix B) reads like "2016": deflationary unification theory, first frontier-scale production landings of the fast-memory substrate (delta-rule attention in Kimi K3 and Qwen3.5), consolidation moving from position papers to mechanisms (Google's "Sleep," Amazon's composable cartridges, DeepSeek-V4's learned condensation). The "2017 moment" is still open — and it will not be another architecture paper; it is architecture × manufactured data pressure × parallel trainability landing together (§7, §9).

---

## 1. Decompiling 2013→2017: what actually changed

### 1.1 The compressed history, read mechanically

**word2vec (Mikolov 2013).** The lesson is not "embeddings are good." It is: *a representation learned as a byproduct of a trivially simple predictive objective, with dense supervision on abundant data, beats every hand-engineered representation.* The objective (predict co-occurrence) is almost insultingly dumb; the value lives in what the gradient pressure does to the geometry. Limitation: type-level vectors — one meaning per word, context ignored.

**The contextualization thread (2014–2018).** Seq2seq (Sutskever 2014) hit the fixed-vector bottleneck; Bahdanau (2014) fixed it with content-based soft selection over encoder states. Note what this *is*: a differentiable read over an episodic store of past states — attention was born as a memory operation, though nobody framed it that way. CoVe and ELMo (2017–18) then tried contextual representations as a *sidecar*: pretrain a contextualizer, freeze it, feed features to task models. Useful, and a dead end — the representation loop and the task loop were decoupled. GPT/BERT closed the loop: one network, one objective, representation learned fully in-loop. The sidecar era lasted about eighteen months.

**The explicit-memory thread (2014–2016).** Neural Turing Machines (Graves 2014), Memory Networks (Weston 2014), End-to-End MemNN (Sukhbaatar 2015), DNC (Graves 2016). Differentiable controllers with external slot matrices, learned read *and* write addressing (content-based plus location-based), erase/add vectors, usage trackers, link matrices. Trained on synthetic algorithmic tasks (copy, sort, associative recall) and bAbI. This thread — the direct ancestor of what we want — died. The autopsy matters more than the obituary:

1. **Credit-path length and density.** In attention-for-translation, every output token's loss backpropagates through the read operation in one short hop: loss → read weights → query/key projections. Supervision at token frequency. In an NTM, the loss must credit a *write* decision made hundreds of steps earlier, through a chain of soft addressings whose products vanish and whose variance explodes. The write policy was the most important thing to learn and had the worst learning signal.
2. **Decision surface.** NTM learned where to write, what to erase, what to add, where to read, how to shift, what to track for usage — a policy space vastly larger than the supervision could constrain, over a memory of ~128 slots.
3. **Sequentiality.** State depended on previous state; no teacher-forced parallelism; GPUs vote against.
4. **No data pressure.** bAbI and copy-tasks are toys; nothing in abundant natural data *forced* these mechanisms, so nothing paid for their fragility.

**Transformer (2017).** Against that background, the move is legible as a set of *eliminations*:

- **Write policy: eliminated.** Store everything, verbatim (the KV cache is an append-only log). No learned decision at write time at all.
- **Location addressing: eliminated.** Content-based only; position is injected as a feature (a kind of content), not as structural addressing. Set-symmetric, "token-abstract" in your phrase.
- **Read: fixed functional form.** softmax(QKᵀ)V — competition via normalization, selection via content match. The *only* learned degrees of freedom are the linear projections Q, K, V (and the head mixture). Every one of them sits on the dense supervision path, exercised at every position of every sequence.
- **Recurrence: eliminated.** Full teacher-forced parallelism across positions.

The Transformer won not by adding capability to NTMs but by *deleting almost every learned decision they had* and drowning the few that remained in dense gradient signal. It solved memory-for-context by refusing to solve storage: keep everything, be smart only at read time. That refusal is a profound design decision, and — flag it now — it is also the exact thing that cannot survive contact with unbounded lifetimes. §7 returns to this tension; it is the central dialectic of the field.

**The same vector, re-run in actions (2023–2025).** Tool use went from prompt-orchestrated external scaffolds (LangChain-era), to SFT on traces, to RL with verifiable rewards where *the decision to act is just another token*, credited by outcome — search-during-reasoning, deep-research agents. Externally-scripted policy → in-loop learned policy, the moment (a) the action became expressible in the native token calculus and (b) a training signal reached it. Your observation is right and it is an existence proof that the vector repeats across domains — and a hint that where gradients can't reach memory decisions, outcome-RL can.

### 1.2 The laws

**L1 — In-loop, dense credit.** A mechanism becomes native when every use of it lies on the training objective's gradient (or reward) path, with supervision at high frequency and short credit chains. Anything trained outside the loop — frozen embedders, heuristic retrievers, prompted policies — plateaus at feature-engineering quality. ELMo is the canonical transitional form; every current memory system has an ELMo inside it.

**L2 — Fixed form, few learned DOFs.** Winning operations have a fixed algebraic form; learning is confined to projections and input-conditioned scalars (gates) that sit on the dense path. Do not learn a policy where a fixed rule plus learned coefficients spans the useful space.

**L3 — Lazy commitment.** Where budget allows, store verbatim and defer selection to read time, where supervision is immediate. Write-time intelligence is only justified by bounded state — and then it must be *error-correcting and recoverable*, because write-time credit is delayed (§7.2).

**L4 — The trainability filter.** Only mechanisms that are chunk-parallelizable and numerically stable at scale survive. NTMs died of this as much as of L1/L2. The delta rule was proposed in 2021 and became relevant in 2024 when a chunkwise-parallel form (WY representation / Householder products) was found. Any proposed memory rule must ship with its scan, or it is a paper, not a mechanism.

**L5 — Data pressure precedes the organ.** Circuits crystallize when data statistics make them necessary. In-context learning emerges under bursty, long-tailed, non-stationary data distributions (Chan et al. 2022) and induction heads form in a phase change when data has repeated structure — architecture supplies the *possibility*, data supplies the *pressure*. A memory mechanism trained on shuffled web text will learn to not need memory.

These five are the filters everything below is passed through.

---

## 2. The transformer is already a memory system

The correct starting point is not "how do we attach memory to LLMs" but "what memory system does an LLM already implement, and where is it degenerate?"

**Episodic store: the KV cache.** Append-only, verbatim, per-layer-per-head. Attention over it is a one-shot content-addressed read with softmax competition. Three independent formal identifications of this read operation exist, and they agree: it is the retrieval step of a modern Hopfield network with exponential-in-d capacity (Ramsauer 2020); it approximates Kanerva's Sparse Distributed Memory (Bricken & Pehlevan 2021); it is nonparametric kernel regression over stored (k,v) pairs (the test-time-regression view). Attention is not "like" memory. It *is* the read operation of an associative memory, with β (softmax temperature) as retrieval sharpness.

**Semantic store: the MLPs.** Feed-forward layers are key–value associative memories (Geva 2020); factual associations causally localize to mid-layer MLPs and can be edited by closed-form rank-one updates treating the down-projection as a linear associative map (ROME, Meng 2022; scaled by MEMIT). Capacity is quantifiable: ~2 bits per parameter when training saturates (Allen-Zhu & Li, Physics of LMs 3.3). Written only by pretraining SGD; no runtime write path.

**Retrieval circuitry: sparse, universal, already learned.** Induction heads — [find previous occurrence of current pattern; attend to what followed; copy] — are the minimal in-context memory circuit, and they emerge in a phase change during training. At long range, a small set of "retrieval heads" (~5% of heads; universal across model families; causal — mask them and needle recall dies) implement content retrieval from distant context (Wu 2024). Retrieval is not a missing capability to be built. It is a solved, learned, *localized* capability. (2026 process-level benchmarking sharpens rather than contradicts this: in mature memory systems, failures concentrate in evidence *use* and arbitration, not in retrieval — MemTrace, Appendix B.)

**The degenerate policy.** Now list the memory-policy choices the architecture hard-codes: write = append everything; condense = never; forget = cliff at the window edge; allocate = uniformly (every token gets the same KV budget regardless of value). The costs are the known ones — O(n) state, O(n²) read — and the pathologies are the known ones: "lost in the middle," effective context far below nominal context, attention-sink hacks to survive streaming. Read-side sparsity at scale (DeepSeek's DSA-style learned top-k indexing) fixes the *cost* of reading a huge verbatim log; it does not create condensation, and the log still grows without bound.

**Consequence for the program.** The task is re-balancing an existing memory system, not transplanting a foreign organ. Specifically: (a) we do not need to learn retrieval — we need storage and condensation *legible to the retrieval that exists*; (b) we know the address space new organs must write into — the QK geometry the retrieval heads already read; (c) the open problems are exactly the three hard-coded degeneracies: bounded storage policy, condensation, and traffic across timescales (consolidation into the parametric store).

This answers, in inverted form, your question "how to update the retrieval circuits given storage operations": mostly, *don't*. Keep retrieval fixed (it is good, and it is the part with dense supervision); constrain storage to produce entries the frozen reader can resolve; handle drift by re-encoding on read (§5, reconsolidation) and by error-correcting writes (§3). Light co-adaptation (low-rank updates on retrieval-head QK) is the fallback, not the plan.

---

## 3. The unification: memory is learning at another timescale

Here is where the superimposition of your vector onto the current landscape snaps into focus. The field has, in the last ~24 months, quietly converged on a single mathematical identity:

**A causal linear-attention state S_t = Σ v_i k_iᵀ is a linear associative map written by Hebbian outer products and read by S q. This is exactly the 1991 fast-weight programmer (Schlag, Irie & Schmidhuber 2021 proved the equivalence). And every subsequent improvement in the efficient-sequence-model line is precisely an upgrade of the online learning rule that writes this map:**

| Model line | Write rule | In optimizer terms |
|---|---|---|
| Linear attention (2020) | S += v kᵀ | Hebbian; interference piles up |
| GLA / Mamba-2 (2023–24) | S ← diag(α) S + v kᵀ | Hebbian + input-dependent forgetting (weight decay) |
| DeltaNet (2021/2024) | S += (v − S k) kᵀ | one SGD step on ‖S k − v‖²; error-correcting |
| Gated DeltaNet (2024) | decay + delta | SGD + weight decay |
| Mesa / RLS layer | closed-form recursive least squares | second-order online regression |
| TTT layers (2024) | explicit inner-loop SGD on self-supervised loss; state is a linear map or MLP | learning-to-learn made literal |
| Titans (2024–25) | SGD on a *deep* memory MLP — the write is the "surprise" itself (the inner-loss gradient), with momentum ("past surprise") and adaptive weight-decay forgetting | full optimizer with heuristic value-weighting |
| Atlas / MIRAS (2025) | windowed (multi-token) inner updates; better inner optimizers; richer feature maps; MIRAS names the whole design space | memory design = choice of (substrate × inner objective × retention × inner optimizer) |

And softmax attention is the *nonparametric limit* of the same family: store all pairs exactly, pay growing cost, suffer zero interference. Mamba's celebrated "selectivity" is, in this frame, the same move attention made in 2014 — make the state update content-dependent — applied to the write side.

(Status, mid-2026: the unification has since been sharpened from both ends — a broad class of TTT/KV-binding architectures was shown to be expressible as learned linear-attention operators, and associative-memory capacity theory now quantifies the interference wall these designs push against; Appendix B, items 14–16. The frame above stopped being an interpretation and became the field's working language.)

Three consequences of taking this identity seriously:

**(1) The triad collapses cleanly.** Retrieval = evaluating the learned map at a query. Storage = an online learning step. Condensation = what bounded capacity forces the learning rule to do, shaped by the inner objective and the retention term. Your intuition that storage and condensation "may be thought as one" is exactly right, and the unification says *what* they jointly are: **online compression = learning**. A memory is a model of the past, continually fit under a capacity constraint; forgetting is its regularizer.

**(2) Editing, fast weights, and memory are one operation at three timescales.** ROME's knowledge edit is a rank-one, covariance-preconditioned, error-correcting update to an MLP-as-associative-map — i.e., *the delta rule / recursive least squares, applied offline by researchers to the slow store*. DeltaNet applies the same equation online, per token, to the fast store. Pretraining SGD applies a batched, iterated version to all stores at once. There is one write primitive in this whole field: **error-correcting rank-limited regression update**. "Native memory" means the model invoking that primitive on itself, at multiple timescales, under a learned schedule. (This is the report's cleanest claim, and it immediately organizes the design space.)

**(3) The DOF question gets a precise answer.** Compare the decision surfaces:

| System | Substrate | Write | Read | Retention | Learned DOFs | Credit path |
|---|---|---|---|---|---|---|
| NTM/DNC | ~10² slots | learned policy | learned policy | learned (usage) | everything | long, noisy — died of it |
| Transformer | unbounded KV log | fixed: append | fixed form; learned projections | none (cliff) | Q,K,V projections | one hop, dense |
| Mamba/GLA | d×n matrix | fixed rule; learned gates | linear query | learned input-dep decay | projections + gates | dense, but BPTT-bounded |
| DeltaNet/Titans line | matrix or small MLP | fixed *optimizer* form; learned lr/decay/momentum gates | forward pass | weight decay (learned gates) | projections + a few gate scalars | dense; chunk-parallel scans exist |
| RAG/MemGPT | text chunks | heuristic/prompted | frozen embedder + prompted | heuristic | ~none in-loop | none — the ELMo zone |

The historical pattern (L2) says the winners fix the operation's form and learn only input-conditioned coefficients on the dense path. The Titans/DeltaNet line is the first memory family that is *shaped correctly* by this criterion: write is a fixed optimizer step; the learned DOFs are a handful of gates (learning rate = write strength, weight decay = retention, momentum = write inertia) plus the shared projections. That is why this line, and not slot machines or text stores, is the substrate this program bets on.

**What the unification does *not* yet solve** — these five gaps define the program:

- **G1. The inner objective is wrong.** ‖S k − v‖² reconstruction of the past is the default everywhere. But the point of memory is future utility, not past fidelity (§4, §7: condensation should match *future behavior*, not reconstruct surface). Early 2026 confirmed the direction: TTT-E2E and In-Place TTT replaced reconstruction with next-token-prediction-aligned inner objectives and beat the bespoke-module zoo with it (Appendix B); the need-probability and future-distillation objectives of §4 are the next steps on the same gradient.
- **G2. Retention is heuristic.** Decay gates and surprise-weighting (Titans) are hand-shaped priors. Nothing estimates *need probability* — the probability the item will be used — although this is learnable from hindsight (§4).
- **G3. The learned horizon is bounded by the training procedure.** Gates are trained by backprop through inner updates within the pretraining context length. A memory mechanism trained with credit horizon H learns policies for horizon ≤ H. This is the quiet killer of the whole line (§9).
- **G4. No path into the parametric store.** The fast state lives and dies within a sequence; nothing consolidates it into MLP/memory-layer weights. The two halves of the memory system (fast associative state; slow parametric store) exist separately in the literature and are not yet connected by a learned channel.
- **G5. Frontier-scale evidence exists only at the working-memory timescale.** By mid-2026 the fast substrate is production-validated: delta-rule attention carries Kimi K3 (2.8T MoE, 1M context) and Qwen3.5's flagship hybrid; DeepSeek-V4 ships learned KV condensation (Appendix B). But no public system demonstrates learned *beyond-episode* memory beating context engineering, and the bespoke test-time-memorization architectures (Titans/ATLAS/MIRAS) still lack independent >1B validation (Appendix B, item 5). The race is open exactly where this program aims.

Expressivity footnote, because it bounds design choices: the write rule changes the *computational class*, not just capacity. Diagonal-gated SSMs and transformers sit in TC⁰ and provably cannot do general state tracking; delta-rule models with appropriate eigenvalue ranges climb strictly higher (state-swap tracking). Deep substrates (MLP memories) buy capacity beyond the rank-d limit of matrix states. These are the beginnings of a real theory of memory-capacity/expressivity tradeoffs — use it, don't rediscover it.

---

## 4. The data problem: what is "abundant data" for memory?

This is, in my judgment, the binding constraint — more than architecture — and the reason the field hasn't had its 2017. Language modeling had its data lying in the street: every token of human text supervises next-token prediction. Memory does not get this for free, for a structural reason:

**Natural text under-supervises memory.** (a) Most next-token predictions are resolvable locally; loss-relevant long-range dependencies are thin. (b) Dependencies that cross the training context boundary contribute *exactly zero* gradient — the model never even sees them as dependencies. (c) Document-shuffled corpora actively teach the model that the distant past is uninformative. Under L5, the expected result is precisely what we observe: superb local contextualization, retrieval circuits that reach only as far as pressure reached, and no storage policy at all.

So the data question decomposes into: what statistics create memory pressure, and where do we get streams with those statistics?

**What statistics create the pressure.** Two independent literatures give the same answer, which is a good sign:

- From ML: in-context learning (the within-window memory behavior) emerges under *burstiness* (items recur within episodes), *large numbers of rare classes* (Zipfian long tails — too many entities to memorize in weights), and *dynamic meanings* (non-stationarity — weights can't cache the answer) (Chan et al. 2022). These are the conditions under which storing-and-retrieving beats amortizing-into-weights.
- From cognitive science: environmental need-statistics are power-law — the probability a memory is needed again decays as a power law in time since last use, measured in speech, headlines, correspondence (Anderson & Schooler 1991) — and human forgetting curves match this, i.e., human retention approximates the *rational* policy for the environment's reuse distribution.

Composite prescription: **the memory corpus is a stream whose reuse structure is bursty, long-tailed, power-law-spaced, paraphrastically transformed, interference-laden, and update-bearing** — items recur at intervals spanning well beyond any single context window; recur in changed surface form (so verbatim matching fails and semantic addressing is forced); near-collide (so pattern separation is forced); and get *revised* (so overwrite-correctness, not append-only recall, is tested).

**Where such streams exist naturally:** code repositories (a symbol is defined once and used everywhere, at power-law distances, with renames and refactors as natural updates — and everything is *verifiable*); long serial fiction and novels (entity webs, callbacks, retcons); longitudinal dialog and agent trajectories (multi-session, with genuine revisits); scientific corpora (notation introduced, then used). Where they don't exist at the needed timescales, they can be *manufactured* — and note that corpus construction is already the field's core industrial competency; this is an execution question, not a research miracle.

**The free supervision signals.** The deeper point — the constructive answer to "what is the data for memory" — is that the memory-specific labels can be *generated from the stream itself*, in-loop:

1. **Write signal: surprise.** The training loss at encode time is itself the salience signal — high-loss tokens are where the model's slow knowledge failed, hence what's worth storing. Titans already uses gradient magnitude this way; event-segmentation research (and EM-LLM) uses the same signal to draw episode boundaries. Free.
2. **Retention label: realized reuse, in hindsight.** After running a stream, you know which stored items were later retrieved with effect — estimable by attention-mass attribution, or properly by counterfactual replay (loss with vs. without the entry). Train the retention gate to *predict expected future utility at write time*. This is "**next-need prediction**": the memory-native analog of next-token prediction, with hindsight labels that cost only replay compute. It is Anderson's rational-memory account and Mattar & Daw's replay theory (prioritize by gain × need) turned into a trainable objective. Nobody, to my knowledge, has done this cleanly at scale. Amusingly, the systems literature already validated its crudest form: H2O-style KV eviction by cumulative attention mass — "keep heavy hitters" — is a zeroth-order need-probability estimator, reinvented as an engineering hack, and it works. That is evidence the signal is real and learnable.
3. **Condensation objective: future-behavior matching.** Compress evicted state such that *continuations match the uncompressed model's continuations* (per-segment context distillation), not such that the past is reconstructable. Reconstruction is the wrong distortion metric — it spends bits on surface the future never asks for, and it Goodharts to verbatim-needle benchmarks. Match-on-future-loss is the information-bottleneck-correct target and is already validated piecemeal (gist tokens, activation beacons, cartridges/self-study) — but always as offline product tricks, not as the in-loop objective of a memory organ.
4. **RL for the irreducibly discrete.** Eviction commits, external-store writes, budget allocation across stores — where gradients can't reach, outcome-RL with cost-penalized reward can, and the tool-RL trajectory is the template (that's your point (1) closing the loop: memory operations as internal actions, credited by verifiable long-horizon success).

**The meta-learning frame ties it together.** The outer loop learns the *mechanism* — gates, projections, rules — across a distribution of streams; the inner loop *is* the memory, fit per stream by the fixed rule. "Data for memory" therefore means a distribution over streams-with-reuse-structure, not a pile of tokens. This also clarifies your efficiency intuition (§0 of your prompt): the memory system is a learned memory hierarchy — window (fast, tiny, verbatim), fast state (bounded, associative), parametric store (huge, slow, amortized), external corpora (unbounded, retrieval-only) — and the learned policies are its paging (retention/eviction), prefetch (retrieval), and writeback (consolidation). But memory is not *only* a cache: consolidation into weights changes the function, not just data availability — it is how facts become skills. A pure-cache framing (RAG's framing) structurally undershoots for that reason.

---

## 5. Constraints from memory science (taken as math, not inspiration)

The useful imports are the ones that arrive with mechanisms or quantities attached. Each row below is a design commitment this program adopts, with its source.

| Import | Content | Design commitment |
|---|---|---|
| **Complementary Learning Systems** (McClelland/McNaughton/O'Reilly 1995; Kumaran 2016) | One store cannot both learn fast and generalize: fast learning in overlapping representations ⇒ catastrophic interference. Hence *two* stores — sparse, pattern-separated, fast episodic (hippocampus) + overlapping, statistical, slow (neocortex) — coupled by **replay-interleaved** consolidation. | Multi-store is forced, not optional. Monolithic fixed-size-state architectures will hit an interference wall (consistent with pure-SSM recall deficits and the empirical dominance of hybrids). Consolidation must interleave replay of old with new — matching the known failure of naive finetuning. |
| **Hippocampal indexing** (Teyler & DiScenna 1986; Marr 1971) | The episodic store holds *indices* that reinstate cortical activity patterns, not content copies. | Memory entries should be compact addresses that re-evoke computation in the base network (synthetic KV / landmark-style tokens reinstating activations), not text blobs re-fed through the tokenizer. |
| **Pattern separation / completion** (dentate gyrus / CA3) | Decorrelate at write; complete from partial cues at read. | Write-time key decorrelation against the current store contents (interference-aware writes). The delta rule already implements read-then-correct; add explicit separation for near-collisions. |
| **SDM / modern Hopfield capacity math** (Kanerva 1988; Ramsauer 2020) | High-dim addresses, access within a critical radius; capacity and crosstalk are computable; softmax β sets sharpness; exponential capacity with strong separation. | Dimensionality, β, and top-k are first-class design parameters with theory. Product-key factorization = tractable SDM addressing for huge slot counts. |
| **Rational analysis of memory / ACT-R** (Anderson & Schooler 1991) | Optimal retention tracks environmental need probability; power-law forgetting is rational under power-law reuse. Base-level activation: B_i = ln Σ_j t_j^{−d}. | Retention gates should be *need-probability estimators* (trained per §4.2), initialized/regularized toward power-law decay in time-since-use and use-count. Forgetting is a feature with an optimal shape, not a failure. |
| **Prioritized replay** (Mattar & Daw 2018; sharp-wave ripples) | Replay is scheduled by expected value: gain × need. | Consolidation scheduling = the same estimator that drives retention, reused to decide *what gets distilled into weights first*. |
| **Event segmentation** (Zacks; Baldassano) | Experience is chunked at prediction-error boundaries into episodes; episodes are retrieval units. | Surprise-gated segmentation defines storage granularity: store episode-level condensates with gist addresses, not per-token slots (EM-LLM validates this shape for LLMs). |
| **Reconsolidation** | Retrieval renders a memory labile; it is re-encoded in the current context. | Re-write on read: retrieved entries get refreshed embeddings under the *current* reader. This is the principled fix for reader–writer drift/staleness (the failure Memorizing Transformers hit with frozen keys). |
| **Engram allocation** (Josselyn; Tonegawa) | Which neurons capture an engram is decided by transient excitability — a cheap availability lottery, not a learned per-event decision. | Slot allocation can be simple (availability/recency-biased), saving learned capacity for retention and condensation. Don't learn what a lottery can do (L2). |
| **Working memory & chunking** (Baddeley; Cowan's ~4) | Tiny active focus + hierarchical chunking. | Small active memory-token budget per step is fine — provided condensation builds gists of gists. Matches the observed sparsity of useful attention. |

Note how *convergent* this table is with §3's math and §4's data story: rational forgetting (Anderson) is the retention gate's objective; prioritized replay (Mattar–Daw) is the consolidation scheduler; CLS is the store topology; indexing theory is the readout format; separation/completion is the delta rule plus key decorrelation. The cognitive imports don't decorate the engineering — they *specify* it.

---

## 6. Autopsy of the external-memory era (one lesson per line)

Superimposing §1's laws on the existing memory literature, each line resolves into "which law it violates, and what it proved anyway." This is the equivalent of the 2014–2016 exploratory era in your analogy.

- **RAG** (2020→): retrieval trained on proxy similarity (if at all), never on downstream loss; text-chunk interface discards computation state; no write or condensation path. *The ELMo of memory*: genuinely useful, transitional, ceiling-bounded by L1. Lesson: the interface must carry gradients or rewards, or it stays feature engineering.
- **kNN-LM** (2019): frozen nonparametric memory helps perplexity even with logit-level interpolation. Lesson: episodic stores have value *even frozen* — imagine what an in-loop one buys.
- **RETRO** (2021): retrieval fused mid-network via cross-attention at 7B scale — right integration depth — but keys from a frozen BERT (L1 violation on the address space). Helped memorization-heavy eval; limited elsewhere.
- **Memorizing Transformers** (2022): kNN over the model's *own* past KV at one layer — the closest early form of native episodic memory. Lessons: a single memory layer suffices (pre-echo of retrieval-head sparsity — memory access is naturally localized, cheap to graft); and a non-differentiable cache whose keys drift as the encoder trains goes stale — they patched it with normalization; the principled fix is reconsolidation (§5).
- **Long-context brute force** (Transformer-XL → RoPE scaling → 1M+ windows): proves the *demand* for memory; "lost in the middle" and the effective-context gap prove verbatim-append is the wrong storage policy at scale. Read-side learned sparsity (DeepSeek DSA) rescues cost, not condensation.
- **Compressive Transformer** (2019): learned condensation of evicted states — right instinct, wrong distortion (reconstruction loss) and no data pressure at the time (L5).
- **RMT / block-recurrent / memory-token recurrences** (2022→): the state exists, but the learned policy is bounded by BPTT truncation — memory trained with short credit horizons learns short-horizon policies (G3). Lesson: the *training procedure's* credit horizon, not the architecture, bounds the memory's learned horizon.
- **Gist / ICAE / activation beacons / cartridges** (2023–25): condensed attention-native representations are learnable at 4–30× compression; objectives are reconstruction or behavior matching; used as offline product tricks. Lesson: C works; it just has no organ to live in.
- **MemGPT / Letta, Mem0, Zep/Graphiti, A-MEM; Generative Agents** (2023–25): memory-as-tool with a *prompted* (not trained) policy over text stores; hierarchical paging by analogy to OSes; hand-built temporal knowledge graphs. This is the LangChain-stage of the vector — legitimate transitional engineering, structurally capped by L1 (no learning anywhere in the loop). Generative Agents' retrieval scoring (recency × importance × relevance) is, notably, a hand-coded ACT-R activation — the right function, unlearned. The knowledge-graph strand is the "syntax trees" of this era: hand-crafted structure that end-to-end learning historically replaces (your analogy, exactly).
- **Knowledge editing** (ROME/MEMIT/Larimar): one-shot parametric writes are cheap and work — the fast write primitive into the slow store *exists* (§3's identity). But repeated edits ripple and degrade: writes without consolidation/repair corrupt. Lesson: the missing piece is not the write op but the *scheduler and the repair loop* (replay).
- **PKM / Memory Layers at scale** (2019; Meta 2024): huge learned KV stores with factorized product-key top-k addressing, trained fully in-loop (L1-compliant, L2-compliant), beating dense/MoE baselines on factual tasks at fixed compute. This is the slow semantic store, industrialized. It lacks a runtime write path — one half of CLS, waiting for its hippocampus and a consolidation channel. (Meta's follow-up line on sparse memory finetuning — updating only the slots relevant to new facts — is the first consolidation experiment on it; see Appendix B.)
- **Hybrid linear-attention production models** (Qwen3-Next, Kimi Linear, MiniMax-01, Samba/Jamba line): gated-delta fast memory is *already shipping* inside frontier-adjacent models as a context-cost optimization. The vector from §1 is visibly in motion at the working-memory timescale — it just hasn't been *aimed at memory as a capability* yet. (Counter-signal to hold honestly: the Feb-2026 flagship generation *split* — Qwen3.5 doubled down on the delta hybrid and Moonshot shipped K3 on delta attention in July, while MiniMax M2.5 and Kimi K2.5 stayed on full attention and GLM-5 chose sparse-attention MLA instead. The fast store is not yet a free lunch; see §9.)
- **The predicted merger happened** (Jan 2026): Sakana's FwPKM — a product-key memory layer whose activated slots are updated by chunk-level gradient descent at train *and* test time — is exactly the "memory layers + fast write path" assembly this section anticipates: Meta's slow store given a Titans-style hippocampus. Small scale so far; right shape (Appendix B).
- **Condensation industrialized** (2026): DeepSeek-V4 runs learned KV compression plus sparse read at 1M context in production (KV ≈ 2% of vanilla); the UMD/Columbia latent-context line trains 4–16× learned context compression end-to-end over 350B+ tokens. C is no longer exotic — it is a deployed operation still waiting for the right policy signals (§4).
- **Consolidation mechanized** (June 2026): Google's "Language Models Need Sleep" — replay-interleaved upward distillation of fragile fast-weight memories into stable parameters, plus RL-generated "dreaming" curricula — is §7.3's consolidation daemon, published; Amazon's Cartridges-at-Scale made trained KV caches composable and competitive with RAG at 3–4× fewer prompt tokens.

The pattern across every line: whatever worked did so exactly insofar as it was in-loop (L1) and fixed-form (L2); every ceiling is an L-violation you can name. The literature is not a graveyard; it is a disassembled prototype whose parts have each been validated separately: episodic KV store (Memorizing Tf), condensation (beacons/cartridges), slow store (memory layers), fast write primitive (ROME/delta), retrieval circuitry (native), policy signals (H2O's accidental need-estimator). *No one has assembled the machine with the training loop closed over all of it.*

---

## 7. Where the vector points: the synthesis bet

### 7.1 The central dialectic, resolved by timescale

L3 (lazy commitment: store everything, be smart at read) is in direct tension with bounded state — and the resolution is economic, not ideological:

- **Within-session (10⁴–10⁶ tokens):** lazy wins and will keep winning. Verbatim KV + learned sparse read is close to optimal; the fight is over cost constants. Don't fight attention here; hybridize with it (every empirically strong system keeps some full-attention layers — CLS predicts exactly this).
- **Lifetime (10⁸+ tokens, cross-session):** storage, bandwidth, and — decisively — *skill accumulation* force consolidation into weights. Context cannot hold a life, and in-context adaptation does not compound the way weight changes do.
- **The middle (hours→weeks, 10⁶–10⁸):** currently served by nothing but text-notes engineering. This is where native fast memory + consolidation wins first, and where this program aims.

### 7.2 The write–read asymmetry principle

Reads get immediate supervision (the current token's loss); writes get delayed, sparse credit — this asymmetry is *the* structural difficulty of learning memory, and it dictates three design choices:

1. **Prefer recoverable writes.** Error-correcting rules (delta/RLS family) make a bad write cheap: it is corrected by later writes and doesn't monopolize capacity. Never make an irreversible commitment where a soft, correctable one exists. (This is *why* the delta-rule family wins, stated as a principle rather than an ablation.)
2. **Label writes in hindsight.** Realized-reuse labels (§4) convert delayed credit into supervised targets — sidestepping both long BPTT chains and high-variance RL for the continuous gates.
3. **Spend RL only on the irreducibly discrete** (external commits, budget allocation), with cost-penalized outcome rewards.

### 7.3 The reference architecture (falsifiable sketch, not sacred)

Three stores, one address space, one write primitive at three timescales:

- **Episodic window:** sliding verbatim KV, a few thousand tokens. Untouched attention. (The lazy-optimal recent store.)
- **Fast store:** per-layer-block gated-delta/RLS state (matrix or shallow MLP), written at surprise-segmented *episode boundaries* — condense the evicted window segment (future-behavior-matching objective), write with strength = f(surprise, predicted need), retain with decay = learned need-probability estimator. **Readout: k synthetic KV entries / memory tokens injected into the streams the existing retrieval heads read** — memory legible to frozen retrieval, arbitrated by ordinary attention (this is the "seamless interoperation with the contextual calculus": memory answers arrive as just more tokens to attend to, and softmax competition between window and memory *is* the arbitration).
  *Substrate fork (2026), which H1/H2 must race rather than assume:* (i) a dedicated module with the synthetic-KV readout above; (ii) *in-place* — the base model's own MLP down-projections used as fast weights, updated by an NTP-aligned delta step (In-Place TTT; §3's ROME-identity made literal), which buys legibility for free because the network already reads its own MLPs. TTT-E2E's result — sliding-window attention + whole-weights-as-memory, meta-learned end-to-end, matching full attention's context scaling where Mamba-2 and Gated DeltaNet fall off — is evidence that the in-place family is stronger than module aesthetics suggested.
- **Slow store:** product-key memory layers, read-only at runtime, written only by the consolidation daemon.
- **Consolidation daemon (offline, amortized):** replay-interleaved distillation of high-(gain × need) fast-store content into sparse slow-store slots, plus a repair pass (re-embedding, contradiction resolution, ROME-style closed-form inserts where localized). Scheduling by the Mattar–Daw estimator. Economically this is "sleep-time compute" — idle-capacity batch jobs, already a viable industry pattern; by mid-2026 it exists at both levels — mechanized architecturally (Google's "Sleep": consolidation + dreaming) and shipped as product-level background memory curation (OpenAI's "Dreaming," architecture undisclosed).
- **Training:** outer LM loss on reuse-structured streams (§4 corpus) + hindsight need-prediction loss on gates + per-segment future-distillation loss on the condenser; every rule chunk-parallel (L4); graft-first strategy (below) before any pretraining.

Every component above exists and is separately validated in the literature (§6). The program is the closed training loop over the assembly — plus the corpus that makes the loop mean something (L5).

---

## 8. The R&D loop: hypothesis ladder

Ordered by cost-of-falsification; each with its kill criterion. H0–H1 and H4–H6 run on *frozen pretrained open models* — no pretraining required. H2–H3 need small-scale pretraining (≤1B). H8 is the gate before any strong claim.

**H0 — Memory anatomy (instrumentation).** Map retrieval heads and long-range information flow in the chosen base model (attention attribution on memory-heavy tasks). *Deliverable:* the address space and probes reused by everything below. *Kill:* none — pure instrumentation.

**H1 — Grafted legibility.** A trained write-side condenser turning evicted KV segments into k≪n synthetic KV entries, injected for *frozen* retrieval heads to read, recovers most of full-context performance. *Tests:* unified-address-space claim; "storage is the missing organ, retrieval exists." *Measure:* recovery fraction vs. compression ratio; comparison vs. Landmark-style block tokens and vs. truncation/H2O baselines. *Kill:* if no write-side training makes evicted content legible without tuning the reader, the graft strategy dies and co-adaptation cost enters every downstream estimate.

**H2 — Minimal DOFs of the write rule.** Small-scale pretraining sweep over write ∈ {Hebbian, delta, RLS-lite} × retention ∈ {none, scalar decay, input-gated, need-trained} × inner objective ∈ {reconstruction, future-matching}, on MQAR-style interference batteries + value-weighted recall. *Prediction (from §3/§5 theory):* error-correcting write and input-dependent retention carry most of the gain; momentum and deep substrates are second-order at this scale. *Kill for components:* any DOF whose removal costs nothing at matched FLOPs is out of the reference design (this is the memory analog of the head-pruning/simplified-transformer dissections).

**H3 — Data pressure creates the organ.** Pretrain twins on streams with controlled reuse statistics (power-law recurrence spanning the window boundary; paraphrastic recurrence; interference; updates) vs. shuffled controls. *Prediction:* beyond-window reuse pressure produces a phase-change emergence of write-gate structure and "memory heads" — the induction-bump of memory — absent in controls; mech-interp confirms the circuit. *Kill:* if no curriculum induces beyond-window policy structure, the in-loop thesis itself is in trouble at this scale — escalate scale once before abandoning.

**H4 — Need-probability retention beats surprise heuristics.** On frozen models with a fast store (from H1), train retention gates on hindsight realized-reuse labels (attention-attribution first, counterfactual replay for calibration); compare vs. Titans-style surprise+decay and vs. H2O heavy-hitters. *Prediction:* learned need-prediction dominates on value-weighted recall under budget, approaching the rational (Anderson) curve on power-law streams. *Kill:* if hindsight labels don't beat cumulative-attention heuristics, retention learning is not where the value is — demote G2.

**H5 — Condensation distortion metric.** Compare condensers trained by (a) reconstruction, (b) future-continuation matching, (c) query-conditioned reconstruction. *Prediction:* (b) wins on downstream tasks and on reasoning-dependent recall (compute-state preserved); (a) wins only verbatim needles — the Goodhart witness. *Kill:* if (a) ≥ (b) broadly, the information-bottleneck framing of C is wrong and §4.3 needs rethink.

**H6 — Consolidation without forgetting (CLS in vivo).** Periodically distill fast-store content into sparse slow-store slots (memory-layer finetuning) with replay interleaving; measure forward transfer, retention of old capability, and *migration* (facts answerable without context that previously required it — probe-style). Compare vs. naive finetuning and vs. no consolidation; include ROME-style closed-form inserts + replay-repair arm. *Prediction:* interleaved sparse distillation retains and migrates; naive finetuning forgets. *Kill:* if migration never beats retrieval-at-runtime on cost-quality, the slow-store write channel is not worth its complexity at this scale (the "middle timescale" claim weakens).

**H7 — Arbitration emerges.** Full three-store assembly on multi-session streams; log attention/gate traffic. *Prediction:* CLS-like specialization emerges (recency→window; within-episode→fast store; stable facts→slots), and ablating each store produces its signature failure at its timescale. *Kill:* if traffic is undifferentiated mush, the unified-token-interface arbitration claim (C2/§7.3) fails — replace with learned routing and re-test.

**H8 — The scale gate.** Whatever survives must show flat-or-better loss-vs-FLOPs at 1–3B against a strong hybrid-window baseline, with the chunk-parallel training path demonstrated. *No capability claims cross this gate unpaid.* (L4 discipline; this is where the NTM-repeat risk is caught.)

**Evaluation kit** (assembled once, in H0): interference-capacity curves (MQAR-family with distractor density sweeps); value-weighted recall@budget (items weighted by downstream utility, not uniform needles); update-correctness (newest-wins under revision — append-only stores fail this by construction); multi-session consistency; consolidation transfer/retention/migration; cost frontier (quality vs. state size vs. latency); and the mech-interp probes (memory-head emergence, gate statistics, store-traffic maps). External anchors from the post-needle generation: MemoryArena (memory acquired while *acting* in session N, required to act in session N+k), MemTrace (process-level probing; its headline — failures dominated by evidence *use*, not retrieval — independently confirms this program's arbitration focus), BEAM (1–10M-token conversations). As of Aug 2026 no public benchmark implements value-weighted recall under budget — build it; it is a standalone contribution. Never let a single needle benchmark headline a result (§9d).

**Loop governance:** every hypothesis pairs a *task delta* with a *mechanistic observable* (circuit found, gate distribution shifted, traffic specialized). That's the induction-heads methodology, and it is what "building up understanding from basic assumptions" means operationally — capability claims must come with their circuit, or they don't accumulate into understanding.

---

## 9. Counter-positions and risks (held honestly)

**(a) "Long context + cheap sparse read wins; condensation is unnecessary."** The strongest objection, and *partially correct* — that is exactly the §7.1 within-session verdict, and the bitter-lesson prior (spend compute, not cleverness) backs it. Where it breaks: unbounded lifetimes (no verbatim log survives economics at 10⁸+ tokens of per-user state); skill accumulation (context doesn't compound; weights do); and the empirical middle-timescale vacuum that pure context engineering demonstrably serves badly today. Hold the objection as a standing null hypothesis: every H-result must beat the best lazy baseline at matched cost, not a strawman. The mid-2026 production record keeps the objection alive: the flagship generation split between delta hybrids (Qwen3.5, Kimi K3) and full/sparse attention (MiniMax M2.5, GLM-5) — efficiency pressure is forcing the fast store in, but nobody has yet bought *capability* with it, only cost.

**(b) "Text-notes memory is enough at the product layer."** For today's content-memory products, true — and the §1 history says such transitional forms (ELMo, LangChain) are how eras look right before the in-loop version lands. The structural caps (no gradients anywhere, computation-state loss at the text bottleneck, prompted-not-trained policies) are permanent; the question is only *when* the in-loop version pays, which is the timescale-economics question of §7.1.

**(c) The NTM-repeat risk inside the TTT/Titans line.** Deep memory substrates, momentum terms, and inner-loop optimizers are new degrees of freedom with exactly the fragile-credit profile that killed NTMs; some reported gains may not survive matched-FLOPs scale. This is no longer speculative: "Titans Revisited" (arXiv:2510.09551) could not reproduce several claimed ablations from the paper alone; an author self-correction in the surprisal-TTT line found a variant scoring 0% on needle retrieval once evaluation leaks were fixed (arXiv:2603.06642); and no independent >1B validation of Titans/ATLAS/MIRAS exists as of Aug 2026. Mitigations are the report's spine: L2 discipline (H2 prunes DOFs), L4 discipline (H8 gate), and hindsight labels replacing long BPTT chains (§7.2). Also the honest reading of G5: nothing in this line has yet beaten context engineering at frontier scale on real *memory* tasks — the frontier-scale wins (K3, Qwen3.5, DeepSeek-V4) are all efficiency wins. The program is a bet that this is 2015–16's "attention looks promising," not a rerun of "NTMs still don't train" — and TTT-E2E's result (vanilla transformer, meta-learned in-place weight updates, beating the bespoke-module zoo) marks the currently safest corner of the line.

**(d) Benchmark Goodhart.** Needle-in-haystack is the MNIST of memory and already saturated/gamed; reconstruction-trained condensers ace it while failing behavior preservation (H5's predicted dissociation). The kit in §8 exists to prevent the program from optimizing the wrong target. Value-weighted, update-bearing, multi-session benchmarks or nothing.

**(e) BPTT truncation bounds the learned horizon (G3).** The quiet killer: gates trained within H-token windows learn ≤H-horizon policies, then get marketed as "long-term memory." Hindsight labeling (§4) is the primary mitigation because it decouples the label horizon from the backprop horizon; H3's beyond-window curricula are the test.

**(f) Self-writing systems: safety and integrity.** A learned write path turns prompt injection into *persistent contamination* (poisoned writes survive the session), and consolidation can entrench errors. The same design choices that serve learning serve safety: recoverable writes (§7.2), replay-repair in consolidation, audit logs of write provenance, and reversibility as a first-class property. Flagged here as a design input, not an afterthought; a real deployment needs its own treatment.

---

## 10. Reading list (by section, one line each)

**The transition (§1):** Mikolov 2013 (word2vec); Bahdanau 2014 (attention as memory read); Graves 2014 NTM & 2016 DNC (the autopsy subjects); Sukhbaatar 2015 (end-to-end MemNN); Vaswani 2017; Peters 2018 (ELMo — the sidecar form); Olsson/Elhage 2022 (induction heads & the phase change).

**Transformer-as-memory (§2):** Ramsauer 2020 (Hopfield ≡ attention); Bricken & Pehlevan 2021 (attention ≈ SDM); Geva 2020 (FFN as KV memory); Meng 2022 ROME & MEMIT (editing = delta-rule writes to the slow store); Allen-Zhu & Li 2404.05405 (2 bit/param capacity); Wu 2024 (retrieval heads); Liu 2023 (lost in the middle); Xiao 2023 (attention sinks).

**Unification (§3):** Schlag/Irie/Schmidhuber 2021 (linear attention ≡ 1991 fast weights; delta rule); Katharopoulos 2020; Yang 2023 GLA, 2024 DeltaNet parallelization & Gated DeltaNet; Dao & Gu 2024 (SSD duality); von Oswald 2023 (mesa-optimization); Sun 2024 (TTT); Behrouz 2501.00663 (Titans), 2025 (Atlas; MIRAS "It's All Connected"; Nested Learning/HOPE); Merrill 2024 (illusion of state); Arora 2023 (Zoology/MQAR).

**Data (§4):** Chan 2022 (distributional drivers of ICL); Anderson & Schooler 1991 (environmental need statistics); Mattar & Daw 2018 (gain × need replay); H2O 2023 (accidental need-estimators); Snell 2022 (context distillation).

**Memory science (§5):** McClelland/McNaughton/O'Reilly 1995 + Kumaran 2016 (CLS); Teyler & DiScenna 1986 (indexing); Kanerva 1988 (SDM); Zacks (event segmentation); Josselyn & Tonegawa (engram allocation); Baddeley/Cowan (working memory).

**The external era (§6):** Lewis 2020 (RAG); Khandelwal 2019 (kNN-LM); Borgeaud 2021 (RETRO); Wu 2022 (Memorizing Transformers); Rae 2019 (Compressive); Bulatov 2022 (RMT); Mu 2023 (gist); Mohtashami 2023 (Landmark); Packer 2023 (MemGPT); Park 2023 (Generative Agents); Gutiérrez 2024 (HippoRAG); Lample 2019 (PKM) + Berges 2024 (Memory Layers at Scale); Fountas 2024 (EM-LLM); Eyuboglu 2025 (Cartridges); DeepSeek-V3.2 2025 (DSA); Lin 2025 (sparse memory finetuning).

**The 2026 wave (details and IDs in Appendix B):** TTT-E2E; In-Place TTT; "Language Models Need Sleep"; FwPKM (Sakana); latent context compression at scale; Cartridges-at-Scale (Amazon); TTT≡linear-attention; sharp capacity thresholds & the kernelized capacity wall; Parallax; MemoryArena; MemTrace; BEAM; DeepSeek-V4; Kimi K3; Titans Revisited.

---

## Appendix A — Citation verification report

Twenty-two load-bearing claims were checked against primary sources (web verification pass, Aug 2026). **18 confirmed as stated; 4 corrected in the body.** The corrections, for the record:

- **Titans** (arXiv:2501.00663): "surprise" is the inner-loss *gradient itself* (the vector-valued write S_t = η_t S_{t−1} − θ_t ∇ℓ), not a gradient-magnitude gate; forgetting via M_t = (1−α_t)M_{t−1} + S_t. Body fixed accordingly.
- **Retrieval heads** (arXiv:2404.15574): first author Wenhao Wu; <5% of heads, universal, causal — as stated.
- **EM-LLM** (arXiv:2407.09450): renamed "Human-*inspired* Episodic Memory for Infinite Context LLMs" for ICLR 2025.
- **Memorizing Transformers** (arXiv:2203.08913): memory is non-differentiable with keys drifting as the encoder trains (mitigated by normalization + staged finetuning), not "frozen keys." Body fixed.
- **ROME** (arXiv:2202.05262): the edit is least-squares over existing associations *subject to the equality constraint* W k* = v* (Lagrangian solution, key-covariance-preconditioned) — the constrained cousin of the delta rule; the §3 identity stands.

Confirmed anchors with IDs: Titans 2501.00663 · ATLAS 2505.23735 (Omega rule, Muon inner optimizer, polynomial features) · MIRAS 2504.13173 (four axes: memory architecture, attentional bias, retention gate, memory algorithm) · Nested Learning/HOPE 2512.24695 (NeurIPS 2025; Continuum Memory System) · TTT 2407.04620 · DeltaNet parallelization 2406.06484 (WY/Householder chunkwise form) · Gated DeltaNet 2412.06464 · Memory Layers at Scale 2412.09764 (128B mem-params; beats MoE on factual tasks) · Chan et al. 2205.05055 · Anderson & Schooler 1991 (Psych. Science 2(6):396–408) · Bricken & Pehlevan 2111.05498 · Schlag/Irie/Schmidhuber 2102.11174 · Cartridges 2506.06266 (~38.6× memory reduction vs ICL) · Landmark Attention 2305.16300 (Grouped Softmax) · Qwen3-Next 3:1 GDN:full-attention · Kimi Linear 2510.26692 (KDA = channel-wise-gated GDN, 3:1 vs MLA) · Sparse Memory Finetuning 2510.15103 (TF-IDF slot selection; 11% NQ F1 drop vs 89% full-FT) · DeepSeek-V3.2 DSA 2512.02556 (lightning indexer, top-k=2048, KL-trained against full attention) · knowledge capacity 2404.05405 (~2 bit/param at ~1000 exposures, robust to int8) · Kumaran/Hassabis/McClelland 2016 (TiCS 20(7):512–534).

## Appendix B — Literature sweep, Dec 2025 → Aug 2026

*Items postdating the author-model's knowledge horizon (Jan 2026), gathered by a web sweep on 2026-08-03. Numbered for body cross-references.*

**(a) The TTT / Titans / delta-rule line**

1. **TTT-E2E** — Tandon, Dalal, …, Guestrin, Choi, Yu Sun (Stanford). Dec 2025, arXiv:2512.23675. Long context reframed as continual learning: a standard transformer with sliding-window attention compresses context into its *weights* by next-token-prediction updates at test time, meta-learned end-to-end at train time. At 3B/164B tokens matches full attention's context-length scaling where Mamba-2 and Gated DeltaNet fall off; constant inference latency (2.7× faster at 128K).
2. **Nested Learning / HOPE formalization** — arXiv:2512.24695; mechanism-level open reproduction exists at 340M–1.3B, none above ~1.3B as of Aug 2026.
3. **"Language Models Need Sleep: Learning to Self-Modify and Consolidate Memories"** — Behrouz, Hashemi, Javanmard, Mirrokni (Google). June 2026, arXiv:2606.03979. Two-stage Sleep paradigm: consolidation (replay-interleaved upward distillation of fragile fast-weight memories into stable parameters) + "dreaming" (RL-generated synthetic rehearsal curricula). The clearest architectural consolidation paper to date; direct prior art for H6.
4. **In-Place TTT** — Feng, Luo, …, Tianle Cai. Apr 2026, arXiv:2604.06169 (ICLR 2026 oral). No new modules: the pretrained LLM's own MLP down-projection serves as fast weights; reconstruction loss replaced by an NTP-aligned objective; chunkwise updates. A drop-in retrofit turning existing weights into long-term memory — §3's ROME-identity operationalized.
5. **Reproducibility status** — "Titans Revisited" (Oct 2025, arXiv:2510.09551): could not reproduce several ablations from the paper alone. SR-TTT self-correction (Mar 2026, arXiv:2603.06642): a surprisal-TTT variant scored 0% on needle retrieval after evaluation leaks were fixed. **No independent >1B validation of Titans/ATLAS/MIRAS exists.**
6. **Delta-rule ecosystem** — KL-guided layer selection for distilling pretrained transformers into hybrids (Yang & Kim, ICLR 2026); momentum-parallelized MDN (2605.05838); Erase-then-Delta (decoupled erase/write addresses, 2606.26560); Preconditioned DeltaNet (2604.21100). The delta rule is now the default linear-attention substrate.

**(b) New learnable-memory architectures**

7. **FwPKM** — Tianyu Zhao & Llion Jones (Sakana AI). Jan 2026, arXiv:2601.00671. Product-key memory whose activated slots are updated by chunk-level gradient descent on a local memory-rewrite objective at train *and* test time — the memory-layers × fast-weights merger. Trains at 4K, generalizes to 128K.
8. **Latent-context LMs** — Li, McLeish, …, Goldblum, Izmailov (UMD/Columbia/NYU/LLNL). June 2026, arXiv:2606.09659. First at-scale study of end-to-end learned context compression: 0.6B encoder → 4–16× fewer latents → 4B decoder, 350B+ tokens of continual pretraining; improves quality/speed/memory Pareto; supports selective re-expansion for agents.

**(c) Memory layers / sparse-update continual learning**

9. Follow-ups to Meta's Sparse Memory Finetuning: KL-surprise slot selection (2604.05248); head-to-head vs LoRA/full-FT for knowledge injection (2605.03229). FwPKM (item 7) is the architectural continuation.

**(d) Consolidation**

10. **Cartridges at Scale** — Amazon. June 2026, arXiv:2606.04557. Fixes scale (per-document cartridges over >1M-token collections) and composability (dynamic distractor mixing; naive mixing had collapsed to chance, +10–31 pts recovered); matches/beats RAG at 3–4× fewer prompt tokens. Related: amortized single-pass KV compaction (2606.07878); context distillation as latent memory management (2605.28889). Product echo: OpenAI shipped "Dreaming" (June 2026) — background memory curation, no architecture disclosed. Google's "Sleep" (item 3) is this thread's centerpiece.

**(e) Frontier/production releases with architectural memory content**

11. **Kimi K3** — Moonshot, July 2026. 2.8T-param sparse MoE, 1M context; Kimi Delta Attention in 3 of 4 layers + periodic full attention + cross-depth "attention residuals." First frontier-scale production model on delta-rule linear attention.
12. **Qwen3.5** (397B-A17B, Feb 2026): the 3:1 Gated-DeltaNet hybrid carries Alibaba's flagship. Same month, the field *split*: MiniMax M2.5 and Kimi K2.5 stayed on full/GQA attention; GLM-5 chose MLA + DeepSeek-style sparse attention; Ant's Ling 2.5-1T went Lightning-Attention hybrid.
13. **DeepSeek-V4 / V4-Pro** — Apr 2026, report arXiv:2606.19348. 1M context via learned KV condensation in production: Compressed Sparse Attention (learned chunk compressor + top-k sparse read over compressed entries) interleaved with Heavily Compressed Attention (old context → single dense vectors); KV ≈ 2% of vanilla; 27% of V3.2's per-token FLOPs at 1M. Closed labs (Gemini 3.x, GPT-5.5, Claude): product-level memory only; no weights-level claims found; Google's Titans/MIRAS blog not tied to any shipped Gemini.

**(f) Theory**

14. **TTT-with-KV-binding ≡ learned linear attention** — Feb 2026, arXiv:2602.21204. Deflationary unification of the Titans-adjacent family; yields fully parallel formulations and principled simplifications.
15. **Capacity results** — sharp linear-in-parameters thresholds for one-layer transformer factual recall (2605.05189); optimal-packing pSNR ladder for linear-attention state capacity, extending to temperature-scaled softmax (2607.17419). The interference wall is now quantified.
16. **Parallax** — May 2026, arXiv:2605.29157. Extends the test-time-regression frame (2501.12352): softmax attention = local *constant* estimator; local *linear* estimation is provably strictly richer. On expressivity proper, DeltaProduct (NeurIPS 2025) remains the frontier.

**(g) Benchmarks beyond needle-in-haystack**

17. **MemoryArena** — Feb 2026, arXiv:2602.16313. Interdependent multi-session *agentic* tasks (memory acquired acting in session N required in session N+k). Agents near-optimal on LoCoMo/long-context recall perform poorly — recall-in-isolation ≠ usable memory.
18. **MemTrace** — June 2026, arXiv:2606.17328. Process-level probing at knowledge-point granularity across 13 memory-system configs; failures dominated by evidence *use*, not retrieval (evidence retrievable ~10× more often than missing). **BEAM** (ICLR 2026): conversational memory at 1–10M tokens. No public benchmark implements value-weighted recall under budget — confirmed open gap (→ §8 kit).

**Cross-cutting takeaways.** (1) The TTT thread bifurcated: Sun's camp argues meta-learned weight updates on vanilla transformers beat bespoke memory modules (TTT-E2E, In-Place TTT), while theory (item 14) argues much of the module zoo reduces to linear attention anyway; Titans/HOPE still lack at-scale validation. (2) The delta rule won the production argument regardless (K3, Qwen3.5) — as an efficiency technology. (3) Consolidation moved from position papers to mechanisms (Sleep, composable cartridges, learned condensation in DeepSeek-V4) — but nowhere is the full loop (write policy × retention × consolidation, trained under long-horizon pressure) closed. The program's target remains unoccupied.

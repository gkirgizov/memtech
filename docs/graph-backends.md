# Graph and array backends for the memory index

*Survey as of 2026-10-01. Versions and release dates come from PyPI and GitHub on that day. "Tested" means we ran it on an Apple M5 Pro (macOS 26.6.1, torch 2.13.0). "Unverified" marks a claim without a primary source.*

## Summary

1. **Recommendation.** Keep every numeric structure in PyTorch tensors: node ids, parent pointers, CSR adjacency, dates, token buffers, BM25 postings, embeddings. Keep text on the host. One `device` switch moves the index between CPU and CUDA.
2. Every dense op a walk needs (range gather, scatter-add, top-k) matched between CPU and Apple MPS, up to float32 rounding in scatter-add (tested). MPS was slower than CPU at our size, so the Mac runs on CPU.
3. No GPU graph framework fits. cuGraph, cugraph-pyg and cuVS are Linux-only, none of the GPU options offers cheap appends from Python, and GraphBLAS's CUDA backend is still a draft.
4. Compute BM25 lazily from append-only postings in torch. Precomputed BM25 (bm25s) cannot absorb new documents, and no maintained GPU BM25 exists.
5. **Fallback.** The same layout over the Python array API: numpy on the Mac, CuPy on Linux. It needs shims for top-k and scatter-add.

## A. Array substrate

The question is which library runs one index on macOS CPU, Linux CPU and CUDA with only a device switch. None of them grows arrays in place, so every option needs capacity-doubling buffers, which is a few lines of code.

| Option | What it gives us | Mac | CUDA | License | Latest |
|---|---|---|---|---|---|
| PyTorch | dense tensors; gather, scatter-add, top-k, searchsorted on every device | CPU, MPS | yes | BSD-3 | 2.14.1 (2026-09-30) |
| Array API + array-api-compat, array-api-extra | one namespace over numpy, CuPy, torch, JAX, Dask | numpy | CuPy or torch | MIT | spec 2025.12; compat 1.15.0; extra 0.11.4 |
| CuPy | numpy semantics on CUDA | no wheels | yes | MIT | 14.2.0 (2026-08-20) |
| Apache Arrow (pyarrow) | columnar layout, zero-copy to numpy, Parquet and IPC files | yes | no CUDA module in pip wheels | Apache-2.0 | 25.0.1 (2026-08-10) |
| cuDF | GPU dataframes on the Arrow layout | no | Linux, WSL2; Volta+ | Apache-2.0 | 26.08.1 (2026-08-26) |
| Polars | CPU dataframes; GPU engine via cuDF, open beta, falls back to CPU | CPU | Linux, WSL2 | MIT | 1.44.2 (2026-09-09) |
| DuckDB | embedded SQL; FTS extension (see D) | CPU | no | MIT | 1.5.6 (2026-09-28) |
| JAX | jit-compiled arrays | CPU; Apple GPU experimental | yes | Apache-2.0 | 0.11.2 (2026-09-17) |
| MLX | arrays on Apple GPU and CUDA from one codebase | CPU, Metal | yes, SM ≥ 7.5 | MIT | 0.32.3 (2026-09-29) |
| DLPack | zero-copy exchange between the libraries above | — | — | Apache-2.0 | 1.3 (2026-01-26) |

- **MPS works but is slower here.** The ops we need all ran on MPS: `repeat_interleave`, `cumsum`, `isin`, stable `argsort`, `bincount`, `searchsorted`, `unique`, `topk`, `index_add_`, `scatter_reduce`. Integer outputs and top-k indices matched CPU exactly; `index_add_` differed by up to 2e-6 from float32 summation order (tested). A 64-node frontier expansion over a 10^5-edge CSR took about 60 µs on CPU and 2.7 ms on MPS, because kernel launches and a device sync dominate (tested).
- **MPS lacks sparse kernels.** `torch.sparse_csr_tensor` fails on MPS and `segment_reduce` has no MPS kernel (tested). PyTorch's tracking issue, opened 2026-09-07, also lists missing sparse SpMV and SpMM and a NaN hang in `scatter_reduce` on MPS.
- **Torch sparse and nested tensors are not needed.** The sparse API "is in beta and may change"; nested tensors "are not currently under active development". CSR works as two plain integer tensors.
- **The array API lacks top-k and scatter.** `top_k` was merged into the draft spec on 2026-07-22 and is absent from the released 2025.12; array-api-compat targets 2024.12. Scatter is an open RFC. array-api-extra's portable `at(x, idx).add(v)` drops duplicate indices on numpy: it returned `[1, 0, 1]` where `np.add.at` gives `[2, 0, 1]` (tested).
- **Arrow does not reach the GPU from pip.** Neither the macOS nor the Linux x86-64 wheel ships a compiled `pyarrow.cuda` (tested). The C Device Data Interface, which shares CUDA or Metal buffers zero-copy, is marked experimental. In practice GPU Arrow means cuDF, which is Linux-only.
- **JAX fights growth.** Under `jit`, shape is a static attribute of a trace, so a growing array recompiles unless padded. Apple GPU support (jax-metal) is experimental; its last release was 0.1.1 in October 2024.
- **MLX doubles the stack.** It spans Metal and CUDA, but the scorer will be served from torch, so MLX would add a second framework on the GPU.

PyTorch is the only option that runs on every target, hosts the scorer, and covers our ops without shims.

## B. GPU graph frameworks

Our graph is small (≤10^6 edges) and every node has at most one parent per hierarchy. The frameworks below target other problems: static analytics over huge graphs, or GNN mini-batch sampling.

| Name | What it is | Platforms | Dynamic insert | Python | License | Latest |
|---|---|---|---|---|---|---|
| cuGraph | GPU analytics over graphs built from edge lists; PropertyGraph removed in 26.02 | Linux, WSL2 | none in the changelog | yes | Apache-2.0 | 26.08.0 (2026-08-05) |
| nx-cugraph | GPU backend for NetworkX, no code change | Linux | NetworkX on CPU | yes | Apache-2.0 | 26.08.0 |
| cugraph-pyg | GPU GNN sampling; cuGraph-DGL removed in 25.08 | Linux | no | yes | Apache-2.0 | 26.08.0 |
| PyG + pyg-lib | pluggable GraphStore and FeatureStore; default sampler converts COO to CSC in memory | Mac CPU; Linux CPU, CUDA | depends on the store | yes | MIT | 2.8.0 (2026-06-05) |
| DGL | GNN library | — | — | yes | Apache-2.0 | 2.4.0 (2024-09-03); no commits since 2025-07-31 |
| Gunrock | C++/CUDA graph primitives, AMD backend | Linux | no | none | Apache-2.0 | last commit 2026-02-28 |
| SuiteSparse:GraphBLAS + python-graphblas | graphs as sparse matrices | CPU everywhere | yes: pending tuples, assembled on next use | yes | Apache-2.0 | 10.5.1 (2026-09-12); CUDA "a draft that isn't ready to use yet" |
| Hornet, faimGraph, GPMA | research dynamic GPU graph stores | CUDA | yes | none | BSD-3; none; MIT | last code 2019; 2021; 2023 |
| GraphVine, Meerkat | research dynamic GPU graph structures | CUDA | yes | no public code found (unverified) | — | papers, 2023 |
| cuCollections | GPU hash maps (`static_map`, `dynamic_map`) | CUDA | yes | none, header-only C++ | Apache-2.0 | active, 2026 |

None fits. Dense, append-ordered ids make hash maps unnecessary: the id is the row. A hand-written CSR over torch tensors covers frontier expansion on every device. GraphBLAS is the only library with real incremental updates, and it is CPU-only.

## C. ANN indexes

At ≤10^3 threads and ≤10^4 blocks, exact search on the index device is fast and never stale. It is one matrix-vector product and a top-k, about 10^7 multiply-adds for 10^4 vectors of dimension 1024. ANN pays off from roughly 10^6 vectors (rule of thumb, unverified).

| Name | CPU and GPU behind one API | Incremental insert | Platforms | License | Latest |
|---|---|---|---|---|---|
| Exact, torch | yes, device switch | trivial | all | BSD-3 | — |
| FAISS | yes: same `Index` API, `index_cpu_to_gpu` and back; takes torch tensors; GPU k ≤ 2048 | `add()` on Flat and IVF | CPU on Mac arm64; GPU on Linux x86-64 (conda; pip `faiss-gpu-cuvs`) | MIT | 1.15.1 (2026-09-16) |
| cuVS | build on GPU, search on CPU via `hnsw.from_cagra` | `cagra.extend`, `hnsw.extend`; tiered index keeps new rows in brute force until an ANN rebuild | Linux-only wheels | Apache-2.0 | 26.08.1 |
| GGNN | GPU only | README covers build and query only | CUDA, build from source | Apache-2.0 | last commit 2025-02 |
| Milvus | server; GPU_CAGRA, GPU_IVF_FLAT, GPU_IVF_PQ, GPU_BRUTE_FORCE | yes | Lite runs on Mac and Linux, FLAT only, no GPU | Apache-2.0 | 3.0 (pymilvus 3.0.2) |
| LanceDB | embedded; GPU (cuda or mps) only trains the index | `optimize()` folds new rows into indexes | all | Apache-2.0 | 0.39.0 (2026-09-17) |
| Vespa | server; GPU only for model inference, not ANN | yes | Linux | Apache-2.0 | pyvespa 1.2.7 |
| usearch, hnswlib | CPU HNSW | yes | all | Apache-2.0 | 2.26.2; 0.8.0 (2023) |

Use exact search now. If the top level ever reaches ANN scale, FAISS is the one library with the same API on the Mac and on CUDA. cuVS's tiered index is the model for growth: a small exact buffer in front of a periodically rebuilt ANN index.

## D. Lexical index

BM25 has two forms. The eager form precomputes every term-document weight into a sparse matrix, and a query sums rows. The lazy form stores raw term frequencies and document lengths and computes weights at query time. Only the lazy form survives appends, because each new document changes the document count and the average length. Both forms are a sparse matrix-vector product, which ports to a GPU as gather plus scatter-add.

| Name | Form | Incremental | CPU / GPU | License | Latest |
|---|---|---|---|---|---|
| rank-bm25 (DMM today) | lazy; scores every document | rebuild the object | CPU | Apache-2.0 | 0.2.2 (2022-02) |
| bm25s | eager, scipy sparse, numba, mmap | no: the author says new documents invalidate stored scores | CPU; CuPy backend PR closed unmerged (2026-06) | MIT | 0.3.11 (2026-08-25) |
| tantivy-py | Lucene-style BM25 in Rust | yes: commit, then reload readers | CPU | MIT | 0.26.2 (2026-09-17) |
| Pyserini | Lucene 10.5 via Anserini | Lucene segments (unverified from Python) | CPU; needs Java 21 | Apache-2.0 | 2.4.0 (2026-08-27) |
| DuckDB FTS | `match_bm25` macro | no: "will not update automatically" | CPU | MIT | 1.5.6 |
| RAFT `encode_bm25` | eager BM25 over CSR | — | CUDA; C++, no Python binding found | Apache-2.0 | since 25.06 (2025-06) |
| cuML `TfidfVectorizer` | TF-IDF, not BM25 | — | CUDA, Linux | Apache-2.0 | 26.08.0 |
| bm25_pt | torch sparse tensors, `device='cuda'` | no | CPU, CUDA | MIT | 0.0.7 (2024-03) |

No maintained Python GPU BM25 exists. Write the lazy form over torch tensors, about 100 lines. Postings are append-only `(term, doc, tf)` triples, plus document lengths and document frequencies. A query gathers the postings of its terms, computes weights with the current count and average length, scatter-adds them into a score vector, and takes top-k. These are the tested ops, so it runs on CPU, CUDA and MPS. It reads only the query terms' postings; the one linear cost is zeroing a float per document. rank-bm25 or bm25s stays as the test oracle on a frozen corpus. Tantivy is the pick if a CPU-only engine is ever preferred.

## E. Existing systems

**GPU infrastructure around LLM memory.**

- NVIDIA's knowledge-graph RAG example extracts triples with an LLM, keeps vectors in Milvus, and runs multi-hop search with cuGraph and NetworkX. Its GTC 2025 course adds ArangoDB as the persistent, dynamic store, reached through nx-arangodb and nx-cugraph. Growth lives in the database; the GPU runs graph algorithms on demand.
- NVIDIA's RAG blueprint chains NeMo Retriever extraction, embedding and reranking over a cuVS-accelerated vector database (Elasticsearch by default, Milvus as the alternative). It has no memory graph.
- Pancake (arXiv 2602.21477, February 2026) is a multi-tier agent memory for multi-agent serving. It caches indexes at several levels and splits ANN work between GPU and CPU. It is vector-based.
- Agent-memory products keep graphs in CPU databases. Graphiti runs on Neo4j, FalkorDB or Neptune; its Kuzu support is deprecated, and the Kuzu repository was archived in October 2025. Mem0 v3 removed graph stores from its open-source release. FalkorDB stores adjacency as GraphBLAS matrices and is SSPLv1, not permissive.
- We found no agent-memory system that keeps its graph in GPU memory. The search covered GitHub and arXiv; absence is unverified.

**Hierarchical walks scored by a model.**

| System | Structure | Who scores each step | Source |
|---|---|---|---|
| MemWalker (2023) | tree of summaries | LLM navigates interactively | arXiv 2310.05029 |
| Think-on-Graph (2023) | knowledge graph | LLM beam search over entities and relations | arXiv 2307.07697 |
| GraphReader (2024) | graph built from the text | LLM agent reads nodes and neighbours, coarse to fine | arXiv 2406.14550 |
| LATTICE (2025) | LLM-built semantic tree | LLM, calibrated and aggregated along the path; no embedder at search time | arXiv 2510.13217; code MIT |
| PageIndex | hierarchical tree index of a document | LLM reasoning over the tree | GitHub, MIT |
| Jev-Mem (2026) | multi-relational memory graph | System-One controller: routing, traversal, candidate scoring, stopping | arXiv 2609.23986 |
| RAPTOR, MemTree, H-MEM | summary trees; MemTree inserts online | embeddings or index routing, not an LLM | arXiv 2401.18059, 2410.14052, 2507.22925 |

LATTICE is the closest relative: it corrects noisy, slate-dependent LLM scores across branches with cross-branch reference nodes. None of them describes GPU-resident storage (from abstracts and READMEs). At this scale storage is cheap: Aeon reports a 3.09 µs tree traversal at 100K nodes on an M4 Max CPU (arXiv 2601.15311).

## F. Recommendation

**Primary: torch tensors for structure, host memory for text.** One `device` argument selects CPU or CUDA; nothing else branches.

```text
NodeStore                        torch, device = "cpu" | "cuda"; node id = row
  kind int8, date int64          capacity-doubling columns
  parent int64                   message→block→session, fact→thread
  ref int64                      fact→block it cites
  child_lo, child_hi int64       temporal children form a contiguous id range
  thread_facts: indptr, indices  CSR base + unsorted tail
  tok int32, tok_off int64       pre-tokenized items, Arrow list layout
TextStore                        host list[str]; Parquet for snapshots
Lexical                          postings (term, doc, tf): CSR base + tail; doc_len; df
TopLevel                         embeddings [n, d]; exact  emb @ q  + topk
```

- **Expand a frontier.** Gather child ranges with `repeat_interleave` and `cumsum`; find tail children with one `isin` scan. This matched a brute-force scan on CPU and MPS (tested).
- **Fetch items.** The same range gather on the token buffer, padded to `[B, L]` with a mask. The full store is read from the host only for the final context.
- **Rank.** `torch.topk` does not fix tie order, so rank with a stable descending `torch.sort`: equal scores keep the lower node id first, identically on CPU and MPS (tested).
- **Append.** Write into the capacity buffers. Temporal children extend the open range, since messages arrive in order and a block or session closes before the next opens. Facts on old threads and new postings go to a tail. When a tail passes about 10% of its base, one sort merges them; the cost is amortized over the appends.

If sessions can interleave, temporal edges use the same base-plus-tail CSR as threads.

**What the GPU port changes.** Set `device="cuda"`; the local scorer reads the padded token batch in place. Child counts are data-dependent, so each walk level costs one device-to-host sync, which is acceptable. To capture CUDA graphs, pad each level to frontier × fanout cap with a mask. Hub threads need a cap anyway, such as their latest facts, because preferential attachment makes a few threads very large. Text never moves; tokens are produced once at write time.

**Fallback: the array API.** The same layout over array-api-compat: numpy on the Mac and on Linux CPU, CuPy or torch on CUDA. Top-k comes from array-api-extra's `argpartition` until the next spec release. Scatter-add needs per-backend code (`np.add.at`, `cupyx.scatter_add`, `index_add_`), because the portable `at().add` drops duplicate indices. Choose it only if the scorer leaves torch.

**Risks.**

- MPS is not a target. It is slower than CPU at this size and lacks sparse kernels, so the Mac runs on CPU.
- Devices differ in float32 summation order: `index_add_` drifted by 2e-6 between CPU and MPS (tested). Tests compare scores with a tolerance and rank with the stable sort.
- We own about 300 lines of CSR and BM25 code. Oracles guard it: rank-bm25 on a frozen corpus and a pure-Python reference graph.
- The BM25 score vector costs one float per document per query. That is fine to about 10^7 documents; beyond it, accumulate over candidates only.
- torch joins the `dmm` dependency group; it is already in `dmm-local`.
- At ≤10^5 messages the GPU buys co-location, not speed. A token batch is hundreds of kilobytes, tens of microseconds over PCIe (estimate). The port pays off once the scorer runs locally and batches grow.

## Sources

Versions and dates: the PyPI JSON API (`https://pypi.org/pypi/<package>/json`) and the GitHub REST API, queried 2026-10-01.

- RAPIDS system requirements: https://docs.nvidia.com/datascience/install/
- Polars GPU engine: https://docs.pola.rs/user-guide/gpu-support/
- DuckDB full-text search: https://duckdb.org/docs/current/core_extensions/full_text_search.html
- Array API changelog: https://data-apis.org/array-api/latest/changelog.html
- Array API draft searching functions (`top_k`): https://data-apis.org/array-api/draft/API_specification/searching_functions.html
- Array API `top_k` PR: https://github.com/data-apis/array-api/pull/722
- Array API scatter RFC: https://github.com/data-apis/array-api/issues/979
- array-api-compat: https://data-apis.org/array-api-compat/
- array-api-extra `at`: https://data-apis.org/array-api-extra/generated/array_api_extra.at.html
- PyTorch sparse: https://docs.pytorch.org/docs/2.14/sparse.html
- PyTorch nested tensors: https://docs.pytorch.org/docs/2.14/nested.html
- PyTorch MPS sparse tracking issue: https://github.com/pytorch/pytorch/issues/196192
- Arrow C Device Data Interface: https://arrow.apache.org/docs/format/CDeviceDataInterface.html
- pyarrow wheels: https://pypi.org/project/pyarrow/25.0.1/
- CuPy wheels: https://pypi.org/project/cupy-cuda12x/
- JAX installation matrix: https://docs.jax.dev/en/latest/installation.html
- JAX jit and static shapes: https://docs.jax.dev/en/latest/jit-compilation.html
- jax-metal: https://developer.apple.com/metal/jax/
- MLX installation (CUDA backend): https://ml-explore.github.io/mlx/build/html/install.html
- DLPack Python spec: https://dmlc.github.io/dlpack/latest/python_spec.html
- cuGraph changelog: https://github.com/rapidsai/cugraph/blob/main/CHANGELOG.md
- cugraph-gnn: https://github.com/rapidsai/cugraph-gnn
- nx-cugraph: https://github.com/rapidsai/nx-cugraph
- PyG remote backends: https://pytorch-geometric.readthedocs.io/en/latest/advanced/remote.html
- PyG 2.8.0 release: https://github.com/pyg-team/pytorch_geometric/releases/tag/2.8.0
- pyg-lib wheels: https://github.com/pyg-team/pyg-lib
- DGL: https://github.com/dmlc/dgl
- Gunrock: https://github.com/gunrock/gunrock
- SuiteSparse:GraphBLAS: https://github.com/DrTimothyAldenDavis/GraphBLAS
- GraphBLAS User Guide (pending tuples): https://github.com/DrTimothyAldenDavis/GraphBLAS/raw/stable/Doc/GraphBLAS_UserGuide.pdf
- python-graphblas: https://github.com/python-graphblas/python-graphblas
- Hornet: https://github.com/hornet-gt/hornet
- faimGraph: https://github.com/GPUPeople/faimGraph
- GPMA demo: https://github.com/desert0616/gpma_demo
- GraphVine: https://arxiv.org/abs/2306.08252
- Meerkat: https://arxiv.org/abs/2305.17813
- cuCollections: https://github.com/NVIDIA/cuCollections
- FAISS install: https://github.com/facebookresearch/faiss/blob/main/INSTALL.md
- FAISS on the GPU: https://github.com/facebookresearch/faiss/wiki/Faiss-on-the-GPU
- faiss-gpu-cuvs wheel: https://pypi.org/project/faiss-gpu-cuvs/
- cuVS: https://github.com/NVIDIA/cuvs
- cuVS CAGRA Python API: https://docs.nvidia.com/cuvs/api-reference/python-api-neighbors-cagra.md
- cuVS HNSW Python API: https://docs.nvidia.com/cuvs/api-reference/python-api-neighbors-hnsw.md
- cuVS tiered index: https://docs.nvidia.com/cuvs/api-reference/python-api-neighbors-tiered-index.md
- GGNN: https://github.com/cgtuebingen/ggnn
- Milvus GPU indexes: https://milvus.io/docs/gpu_index.md
- Milvus Lite: https://milvus.io/docs/milvus_lite.md
- Lance `create_index` accelerator: https://github.com/lancedb/lance/blob/main/python/python/lance/dataset.py
- LanceDB `optimize`: https://github.com/lancedb/lancedb/blob/main/python/python/lancedb/table.py
- Vespa GPU: https://docs.vespa.ai/en/operations/self-managed/vespa-gpu-container.html
- USearch: https://github.com/unum-cloud/USearch
- hnswlib: https://github.com/nmslib/hnswlib
- bm25s: https://github.com/xhluca/bm25s
- bm25s on incremental indexing: https://github.com/xhluca/bm25s/issues/5
- bm25s CuPy backend PR: https://github.com/xhluca/bm25s/pull/188
- BM25S paper: https://arxiv.org/abs/2407.03618
- rank-bm25: https://pypi.org/project/rank-bm25/
- Tantivy: https://github.com/quickwit-oss/tantivy
- tantivy-py: https://github.com/quickwit-oss/tantivy-py
- Pyserini: https://github.com/castorini/pyserini
- RAFT BM25 encoder: https://github.com/NVIDIA/raft/blob/main/cpp/include/raft/sparse/matrix/preprocessing.cuh
- RAFT BM25 PR: https://github.com/rapidsai/raft/pull/2567
- cuML text features: https://github.com/NVIDIA/cuml/blob/main/python/cuml/cuml/feature_extraction/text.py
- bm25_pt: https://github.com/jxmorris12/bm25_pt
- NVIDIA knowledge-graph RAG: https://github.com/NVIDIA/GenerativeAIExamples/tree/main/community/knowledge_graph_rag
- nx-arangodb: https://github.com/arangodb/nx-arangodb
- NVIDIA RAG blueprint: https://github.com/NVIDIA-AI-Blueprints/rag
- Pancake: https://arxiv.org/abs/2602.21477
- Graphiti: https://github.com/getzep/graphiti
- Mem0 v2 to v3 migration: https://github.com/mem0ai/mem0/blob/main/docs/migration/oss-v2-to-v3.mdx
- FalkorDB: https://github.com/FalkorDB/FalkorDB
- Kuzu (archived): https://github.com/kuzudb/kuzu
- MemWalker: https://arxiv.org/abs/2310.05029
- Think-on-Graph: https://arxiv.org/abs/2307.07697
- GraphReader: https://arxiv.org/abs/2406.14550
- LATTICE: https://arxiv.org/abs/2510.13217
- LATTICE code: https://github.com/nilesh2797/llm-guided-hierarchical-search
- PageIndex: https://github.com/VectifyAI/PageIndex
- Jev-Mem: https://arxiv.org/abs/2609.23986
- RAPTOR: https://arxiv.org/abs/2401.18059
- MemTree: https://arxiv.org/abs/2410.14052
- H-MEM: https://arxiv.org/abs/2507.22925
- Aeon: https://arxiv.org/abs/2601.15311

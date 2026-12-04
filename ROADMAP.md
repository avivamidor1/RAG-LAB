# RAG Lab — Learning Roadmap

Goal: learn RAG the way a senior AI engineer knows it, by building one system and
improving it step by step, measuring every change.

## How we work (every phase follows the same loop)

1. **Concept** — what the technique is, why it exists, what problem it solves.
2. **Hypothesis** — "I expect hybrid search to beat dense-only on queries with exact names/IDs."
3. **Build** — you write the core logic; I scaffold boilerplate and review your code.
4. **Measure** — run it against our eval set, compare to the previous baseline.
5. **Log the decision** — write it in `LAB_NOTES.md`: what you tried, the numbers,
   when you would (and wouldn't) use it.

The rule: **no technique gets adopted without a number that justifies it.**

## Phases

| # | Phase | What you'll learn |
|---|-------|-------------------|
| 0 | Data & setup ✅ | Ingestion, parsing (HTML/PDF/JSON), cleaning, metadata, data exploration |
| 1 | Naive baseline + eval harness ✅ | Fixed-size chunks → embed → exact search → top-k → LLM answer. Golden Q&A set, retrieval metrics (hit/recall@k, MRR), generation metrics (correctness, faithfulness, citations), LLM-as-judge pitfalls and calibration |
| 2 | Hybrid search ✅ | BM25 (and how it scores), analyzers/tokenization for codes and names, dense vs lexical failure modes, fusion: RRF vs weighted score fusion |
| 3 | Chunking ✅ | Fixed vs recursive vs structure-aware (rule numbers, sections, comments), row-level tables, parent-child / small-to-big, contextual chunk headers, late chunking |
| 4 | Reranking & query transformation ✅ | Cross-encoder rerankers, query rewriting, multi-query, HyDE, query decomposition |
| 5 | Routing, metadata filtering & observability (LangGraph + Langfuse) ✅ | A typed LangGraph state machine replacing the hand-written pipeline: query router (source + edition/supplier extraction), metadata filters, conditional query rewriting, structured fetch for multi-row tables, an evidence grader with one corrective retry, and Langfuse traces per node (latency, scores, tokens, cost) |
| 6 | Production search backend (Qdrant in Docker) ✅ | Moving from in-memory NumPy/BM25 to a containerized vector + sparse store: payload indexes and filtered HNSW, sparse BM25 vectors, server vs client-side fusion, HNSW recall vs exact search, quantization, persistence and incremental updates. Switch only after retrieval parity on dev v2 |
| 7 | Production API & portfolio documentation (FastAPI + README) ✅ | A FastAPI service (`POST /ask`, `GET /health`) returning the answer, citations, applied filters and per-stage latency; model loading, concurrency and timeouts; a portfolio README with the architecture diagram, the Phase 1–7 benchmark table and the key findings |
| 8 | Production architecture, conversational agent, experiment tracking ✅ | A domain-layered package (core, ingestion, retrieval, agent, api, eval; phases frozen under experiments) with parity proven by re-runs; an idiomatic LangGraph agent (StateGraph, ChatPromptTemplates, conditional edges) with per-thread memory through a checkpointer and follow-up rewriting; Langfuse Datasets and Experiments for the eval harness |
| 9 | Generation | Prompting with citations, context ordering ("lost in the middle"), abstaining, long-context vs RAG, prompt caching, schema-constrained citations |
| 10 | Advanced architectures | Multi-step agentic RAG, GraphRAG / entity graphs, text-to-SQL for structured data (LARC edition diffs), embedding-model comparison and fine-tuning, multimodal |
| 11 | Production hardening | Evals in CI, latency & cost budgets, caching, access control, prompt injection through retrieved documents, deterministic tie-breaking in the served search |

_Renumbered 2026-12-01: evaluation was built into Phase 1, and the order now follows
the Phase 1 failure modes (largest, cheapest fix first)._

_Revised 2026-12-05 (Phase 8): a production-architecture and conversation phase was inserted; the
generation, advanced-architecture and hardening topics moved to Phases 9–11._

_Revised 2026-12-03 (after Phase 4): Phases 5–7 now turn `rag_lab` into an end-to-end
production stack (LangGraph, Langfuse, Qdrant, FastAPI). The old Phase 6–9 topics moved to
Phases 6, 8, 9 and 10. Phases 1–4 code, indexes and results stay as they are, for
reproducibility: each new phase imports from the earlier ones and never edits them._

## Production track (Phases 5–7): design decisions

**Rules that carry over.** Each phase is measured on dev v2 against the previous winner (now
R1: Phase 3 index + hybrid RRF + MiniLM rerank), using the same sign tests and the same
"all / blind / per-source" reporting. Hypotheses are written before code, free retrieval
experiments run before paid answer evals, and the held-out test set is used once per phase,
only to confirm.

**Phase 5 — LangGraph + Langfuse.** The graph is the pipeline, not a wrapper around it.
With every node switched off it must return exactly R1's top 20 for all 92 dev questions, as
Phase 4 did against Phase 3. Retrieval goes through a `SearchBackend` interface (dense search,
sparse search and fetch-by-filter, each taking a metadata filter). Phase 5 implements it over
the current NumPy/BM25 arrays with boolean masks, so Phase 6 only adds a second implementation.
Langfuse is self-hosted: traces contain questions, chunks and answers, and nothing has to leave
this machine. rag_lab reuses the Langfuse instance already running in Docker at
`http://localhost:3000` (its own `rag-lab` project) instead of running a second stack.
Tracing is off unless configured, and it never changes an output.

**Phase 6 — Qdrant, not Postgres (recommendation).**

| need | Qdrant | Postgres + pgvector + tsvector |
|---|---|---|
| BM25 parity with our Phase 2 index | Exact: our BM25 is already a sparse matrix of `idf · saturated tf` weights. Stored as sparse vectors and queried with a 0/1 vector over the query terms, the dot product *is* our BM25 score | Not available in core: `ts_rank` / `ts_rank_cd` have no IDF, so they are not BM25. It needs an extension (ParadeDB `pg_search` or similar), which adds a dependency and breaks parity |
| Dense + sparse in one query | One point holds both vectors; the Query API prefetches from each and can fuse server-side | Two indexes and a SQL CTE to fuse; possible but hand-written |
| Metadata filters (source, edition, supplier) | Payload indexes; the filter is applied inside the HNSW search, so recall does not drop for narrow filters | WHERE clauses; with HNSW the filter runs after the index scan (pgvector ≥ 0.8 iterative scans mitigate this) |
| Fetch all rows of one LARC supplier/edition | Scroll with a payload filter | A plain SELECT (Postgres is better here) |
| Tests without Docker | `qdrant-client` in-memory local mode | Needs a running server |
| Operational fit | One container, built for this workload | Better if you already run Postgres or need joins/transactions |

Qdrant fits a hybrid + filter workload over a static corpus, with exact BM25 parity. Fusion
stays in our Python RRF at first (k=60, top 50 each), so the only thing that changes is the
store. Server-side fusion is a separate, measured experiment. At 80k chunks × 384 dimensions,
exact NumPy search already takes milliseconds: the point of Phase 6 is filters, persistence,
updates and serving, not speed. Parity means the same top 20 (exact mode), and HNSW recall is
measured against it. *Measured (Q0–Q5):* dense parity is exact, but BM25 near-ties (the same
text in many editions) reorder 8/92 top-20 lists at ranks 6–19, with the top 5 and metrics
identical. Qdrant's RRF counts ranks from 0, so `k + 1` on the server. HNSW at default
settings loses recall on the near-duplicate editions, so exact search stays the default at
this size. *Adopted (C1):* exact search + server-side RRF + Qdrant's live IDF modifier. Postgres stays the better choice for the structured LARC diff questions
(text-to-SQL, Phase 9).

**Phase 7 — FastAPI + README.** The service loads the embedder and cross-encoder once and runs
the Phase 5 graph. Each response carries the answer, citations, the route and filters applied,
per-stage latency and the trace id. The README benchmark table is generated from `results/`,
not typed by hand: hit@5, MRR, grounded score, faithfulness and p50 latency per phase, on dev v2
and the held-out test set. *Done:* `/search` matches the eval top 5 on 92/92, HTTP adds 1.5 ms,
throughput is CPU-bound at ~3.8 req/s (cap 1), the failure drills return 503/504 as designed, and the
test set gives grounded 82.1% (= Phase 4).

## Decision cheat-sheet (filled in as we go)

| Problem shape | Best-fit strategy | Evidence (our numbers) |
|---------------|-------------------|------------------------|
| Queries mixing exact names/codes with natural language; one retriever misses what the other finds | Hybrid BM25 + dense, fused with RRF (k=60, top-50 each); simple analyzer | Phase 2: hit@5 57→64%, MRR@10 0.38→0.53, ranks better on 12 / worse on 1 (p=0.003); answer score 63→73% (hand). **Held-out test: hit@5 68→72%, answers 68→75% (8/5, p=0.58), Wikipedia lookups 100→75%. Blind dev (60 q): ranks 26/4 better (p<0.001), Reddit 10/0; Wikipedia flat (80%), so the test regression was likely noise.** Caveat: RRF fuses away single-retriever hits (q16, q17) → needs a reranker |
| Clever tokenizer rules (keep codes, split letter/digit) | Don't, unless the eval says so: rules change idf and length for the whole corpus | Phase 2: codes analyzer lost to simple (hit@5 61 vs 64%), "pips-out" became the rarest term |
| Weighted score fusion vs RRF on a small eval set | RRF: no weight to fit to the test set | Phase 2: no weight beat RRF; best weight changed with the metric |
| Structured documents (numbered rules, sections) chunked as fixed windows | Split at section titles, drop contents/index, header = book › chapter › section | Phase 3: with LARC rows, hit@5 64→79%, MRR 0.53→0.67, and 26% fewer tokens read; answer score 72→82% (hand 73→83%). **Held-out test: hit@5 68% (no gain over P1), MRR rulebook 0.60→0.74, tokens −21%, answers 76% (n.s.). Blind dev: P2→P3 ranks 20/13 (p=0.30); front-page slots 57→14** |
| First-stage ranking puts the right chunk at ranks 6–50 (wording mismatch, near-duplicates) | Cross-encoder rerank of the top 50 (ms-marco-MiniLM-L-6, header + chunk vs the original question); not bigger rerankers, not a 100 pool, not HyDE/multi-query/decompose | Phase 4 dev v2: hit@5 73→86%, MRR 0.58→0.69, ranks 27/11 (p=0.01), +262 ms; grounded answers 81.5→87.0% (11/5, p=0.21). bge-m3 no better (16/15) at 5.8 s; query transforms help rulebooks but hurt Reddit/LARC and HyDE invents facts on traps. **Held-out test: hit@5 68→75%, but ranks 10/11 and rulebook 1/4; grounded answers 74→82% (6/3, p=0.51)** |
| Metadata filtering / source routing on top of a cross-encoder | Don't hard-filter on an LLM's guess; measure the router's misroute cost first. A corrective retry needs its own check that the new context is better | Phase 5 dev v2: LLM router 79/92; LLM + hard filter 9/11 ranks vs R1 (Reddit −6 from misroutes), perfect routing only 8/2 (p=0.11). Grader + retry: 31/92 retries, grounded 87.0→84.8% (2/4), a false abstention created (n02). Nothing adopted; the LangGraph graph is kept (exact R1 parity, 0.7 ms) |
| Lookup tables (one fact per row) | One chunk per row, header = table + edition + group; not one chunk per group | Phase 3: LARC rows beat supplier blocks on dev (q17 rank 1 vs 12). **Not confirmed on held-out test (LARC hit@5 33%, same as baseline)** |
| Contextual chunk headers | Only with structure: a header must say something specific about its chunk | Phase 3: headers on plain windows gave hit@5 +7 but MRR −0.02, and q01/q02 left the top 5 (8 editions tie) |
| Smaller chunks to "save context" | Only if the evidence stays together; measure recall, not just tokens | Phase 3: Reddit comment / Wikipedia paragraph packing cut tokens 1,493→1,142 but split q21/q28 evidence (hit@5 79→71%) |
| A small eval set you also design and tune on | Freeze a blind held-out test set; use it once per phase to confirm, never to choose. Report grounded score + sign tests | Audit 2026-12-03: dev gains 57→79% hit@5 became 68→68% on a blind 42-question test set |
| "Correct" answers the model may know anyway | Closed-book run + grounded score (faithful answers only) | Closed-book 42% (dev) / 35% (test); q08 correct from memory with fake citations |

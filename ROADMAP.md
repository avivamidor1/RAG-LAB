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
| 2 | Hybrid search | BM25 (and how it scores), analyzers/tokenization for codes and names, dense vs lexical failure modes, fusion: RRF vs weighted score fusion |
| 3 | Chunking ✅ | Fixed vs recursive vs structure-aware (rule numbers, sections, comments), row-level tables, parent-child / small-to-big, contextual chunk headers, late chunking |
| 4 | Reranking & query transformation | Cross-encoder rerankers, query rewriting, multi-query, HyDE, query decomposition |
| 5 | Metadata & routing | Metadata filtering, self-query (extracting edition/year from the question), source routing, attribution |
| 6 | Embeddings & indexing at scale | Comparing embedding models, dimensions & cost, Matryoshka, fine-tuning; HNSW vs IVF, quantization, vector DBs in Docker (pgvector / Qdrant), incremental updates |
| 7 | Generation | Prompting with citations, context ordering ("lost in the middle"), abstaining, long-context vs RAG, prompt caching |
| 8 | Advanced architectures | Agentic RAG (retrieval as a tool in a loop), GraphRAG / entity graphs, text-to-SQL for structured data (LARC), multimodal |
| 9 | Production | Latency & cost budgets, caching, observability/tracing, evals in CI, access control, prompt injection through retrieved documents |

_Renumbered 2026-12-01: evaluation was built into Phase 1, and the order now follows
the Phase 1 failure modes (largest, cheapest fix first)._

## Decision cheat-sheet (filled in as we go)

| Problem shape | Best-fit strategy | Evidence (our numbers) |
|---------------|-------------------|------------------------|
| Queries mixing exact names/codes with natural language; one retriever misses what the other finds | Hybrid BM25 + dense, fused with RRF (k=60, top-50 each); simple analyzer | Phase 2: hit@5 57→64%, MRR@10 0.38→0.53, ranks better on 12 / worse on 1 (p=0.003); answer score 63→73% (hand). **Held-out test: hit@5 68→72%, answers 68→75% (8/5, p=0.58), Wikipedia lookups 100→75%. Blind dev (60 q): ranks 26/4 better (p<0.001), Reddit 10/0; Wikipedia flat (80%), so the test regression was likely noise.** Caveat: RRF fuses away single-retriever hits (q16, q17) → needs a reranker |
| Clever tokenizer rules (keep codes, split letter/digit) | Don't, unless the eval says so: rules change idf and length for the whole corpus | Phase 2: codes analyzer lost to simple (hit@5 61 vs 64%), "pips-out" became the rarest term |
| Weighted score fusion vs RRF on a small eval set | RRF: no weight to fit to the test set | Phase 2: no weight beat RRF; best weight changed with the metric |
| Structured documents (numbered rules, sections) chunked as fixed windows | Split at section titles, drop contents/index, header = book › chapter › section | Phase 3: with LARC rows, hit@5 64→79%, MRR 0.53→0.67, and 26% fewer tokens read; answer score 72→82% (hand 73→83%). **Held-out test: hit@5 68% (no gain over P1), MRR rulebook 0.60→0.74, tokens −21%, answers 76% (n.s.). Blind dev: P2→P3 ranks 20/13 (p=0.30); front-page slots 57→14** |
| First-stage ranking puts the right chunk at ranks 6–50 (wording mismatch, near-duplicates) | Cross-encoder rerank of the top 50 (ms-marco-MiniLM-L-6, header + chunk vs the original question); not bigger rerankers, not a 100 pool, not HyDE/multi-query/decompose | Phase 4 dev v2: hit@5 73→86%, MRR 0.58→0.69, ranks 27/11 (p=0.01), +262 ms; grounded answers 81.5→87.0% (11/5, p=0.21). bge-m3 no better (16/15) at 5.8 s; query transforms help rulebooks but hurt Reddit/LARC and HyDE invents facts on traps. **Held-out test: hit@5 68→75%, but ranks 10/11 and rulebook 1/4; grounded answers 74→82% (6/3, p=0.51)** |
| Lookup tables (one fact per row) | One chunk per row, header = table + edition + group; not one chunk per group | Phase 3: LARC rows beat supplier blocks on dev (q17 rank 1 vs 12). **Not confirmed on held-out test (LARC hit@5 33%, same as baseline)** |
| Contextual chunk headers | Only with structure: a header must say something specific about its chunk | Phase 3: headers on plain windows gave hit@5 +7 but MRR −0.02, and q01/q02 left the top 5 (8 editions tie) |
| Smaller chunks to "save context" | Only if the evidence stays together; measure recall, not just tokens | Phase 3: Reddit comment / Wikipedia paragraph packing cut tokens 1,493→1,142 but split q21/q28 evidence (hit@5 79→71%) |
| A small eval set you also design and tune on | Freeze a blind held-out test set; use it once per phase to confirm, never to choose. Report grounded score + sign tests | Audit 2026-12-03: dev gains 57→79% hit@5 became 68→68% on a blind 42-question test set |
| "Correct" answers the model may know anyway | Closed-book run + grounded score (faithful answers only) | Closed-book 42% (dev) / 35% (test); q08 correct from memory with fake citations |

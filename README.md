# rag-lab: a table tennis RAG system, built as a lab notebook

**What it is.** It answers questions about table tennis with citations. It draws on four very
different sources:
- the ITTF rulebooks (8 editions);
- the authorised-rubber list (LARC, 4 editions);
- ~2,500 Wikipedia articles;
- r/tabletennis threads.

It is served over HTTP with a web UI and multi-turn memory.

**How it was built.** One phase at a time, with a fixed method:
- hypotheses written down before the code;
- build, then measure against the served system with sign tests;
- adopt only if a pre-registered rule passes.

A blind held-out test set confirms each phase's winner once and never chooses. Every decision,
including the ones that didn't make it, is in **[LAB_NOTES.md](LAB_NOTES.md)**, which opens with an
executive summary.

**Where it ended up (v1.3):**
- dev hit@5 **87.5%** (from 51%) and MRR **0.70** (from 0.38);
- **82.1%** grounded answers on the held-out test set (measured on the Phase 7 system; v1.3 changes
  the top 5 on only 2 dev questions);
- ~0.3 s retrieval, ~3 s per answer, < $0.001 per answer.

![rag-lab web UI: chat with the Pipeline Inspector](docs/web-ui.jpg)

## Architecture

```mermaid
flowchart LR
    Q([question + optional thread_id]) --> API[FastAPI<br/>/ask · /search · /threads · /health]
    API --> G{{LangGraph agent<br/>checkpointed per thread}}
    G -->|follow-up| C[contextualize<br/>gpt-4.1-mini rewrite]
    G -->|first turn| R
    C --> R[route_filters<br/>TypeSafe Jev · off by default]
    R --> QD[(Qdrant<br/>bge-small dense + BM25<br/>server-side RRF → top 50)]
    QD --> X[MiniLM cross-encoder<br/>rerank]
    X --> D[rulebook dedupe<br/>cross-edition copies]
    D --> LLM[gpt-4.1-mini<br/>answer citing S1..S5]
    LLM --> A([answer + sources + latency + trace])
    G -. spans .-> LF[(Langfuse)]
    G <-. turns .-> CK[(SQLite)]
```

This is the path one question takes:
1. **Contextualize.** A follow-up in a thread is rewritten into a standalone question, from the
   last 3 turns.
2. **Route (optional).** Jev can add an edition filter. It's off by default; a request turns it on
   with `"route": "jev"`.
3. **Search.** Qdrant runs hybrid dense + BM25 search and returns the top 50.
4. **Rerank.** The cross-encoder rescores those 50.
5. **Dedupe.** Copies of the same law from different rulebook editions are collapsed, so the top 5
   isn't one rule five times. This is skipped when the question names an edition or a year.
6. **Generate.** gpt-4.1-mini answers with numbered citations.

| layer | choice | evidence (LAB_NOTES) |
|---|---|---|
| chunks | rulebook sections, one chunk per LARC row, windows for Reddit/Wikipedia, each with a book › chapter › section header | Phase 3: front-page crowding 57 → 14 slots, hit@5 +9 points |
| first stage | hybrid bge-small + BM25, RRF k=60 | Phase 2: 38 better / 5 worse (p < 0.001) |
| rerank | ms-marco MiniLM-L-6 over the top 50 | Phase 4: +13 points hit@5 for ~260 ms; the gain that held on the test set |
| dedupe | same section + word Jaccard ≥ 0.7 across editions | v1.3: 2 better / 0 worse, no extra latency |
| store | Qdrant (Docker), exact search, server-side RRF, live IDF | Phase 6: parity with in-memory search, updates without re-indexing |
| agent | LangGraph + per-thread SQLite checkpoints | Phase 8: follow-up hit@5 43 → 79%; single turn unchanged on 92/92 |
| serving | FastAPI, one run at a time, queue and request timeouts | Phase 7: CPU-bound, ~3.8 req/s at any concurrency; +1.5 ms API overhead |

## Results

<!-- benchmark-table:begin -->
| Phase | System | dev hit@5 | dev MRR | dev Grounded | dev Faithful | p50 retrieval | test hit@5 | test MRR | test Grounded | test Faithful |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Dense baseline: bge-small, fixed 400-token windows | 51% | 0.38 | —<sup>1</sup> | — | 10 ms | 68% | 0.60 | 66.7% | 90% |
| 2 | + BM25, hybrid RRF (k=60, top 50 each) | 59% | 0.49 | —<sup>1</sup> | — | 11 ms | 72% | 0.57 | 73.8% | 98% |
| 3 | + structure-aware chunks (rule sections, LARC rows, headers) | 73% | 0.58 | 81.5%ʰ | 98% | 11 ms | 68% | 0.58 | 73.8% | 95% |
| 4 | + MiniLM cross-encoder rerank of the top 50 (R1) | 86% | 0.69 | 87.0%ʰ | 99% | 273 ms | 75% | 0.60 | 82.1% | 98% |
| 5 | LangGraph state machine + Langfuse tracing (routing, filters, grader: measured, not adopted) | 86% | 0.69 | —<sup>2</sup> | — | 282 ms | —<sup>3</sup> | — | —<sup>3</sup> | — |
| 6 | Qdrant in Docker: exact search, server-side RRF, live IDF (C1) | 86% | 0.69 | —<sup>4</sup> | — | 291 ms | —<sup>5</sup> | — | —<sup>5</sup> | — |
| 7 | Served by FastAPI (`/ask`, `/search`, `/health`) | 86% | 0.69 | —<sup>6</sup> | — | 291 ms | 75% | 0.60 | 82.1% | 98% |
| 8 | LangGraph agent, per-thread memory; single turn = Phase 7 (G0) | 86% | 0.69 | —<sup>7</sup> | — | 289 ms | —<sup>8</sup> | — | —<sup>8</sup> | — |
| 9 | v1.3: + cross-edition rulebook dedupe (Jev routing measured, selectable, off) | 88% | 0.70 | —<sup>9</sup> | — | 297 ms | —<sup>10</sup> | — | —<sup>10</sup> | — |

Dev v2: 92 questions (88 with retrievable evidence; 60 written blind). Test: 42 held-out questions (40 with evidence), used once per phase, never for choices. hit@5 / MRR@10 use the union-coverage ruler. Grounded = answer points (correct 1, partial 0.5) only for answers the judge (gpt-4.1) found fully faithful; ʰ = two approved hand-grade corrections applied. p50 = retrieval latency per question, warm, on one laptop (Phase 1–3 re-measured 2026-12-04 with identical results). Generated by `python -m rag_lab.eval.benchmark_table` from `results/`.

<sup>1</sup> no dev v2 answer eval (optional run D1 skipped)  
<sup>2</sup> same chunks as Phase 4 on 92/92, so answers weren't re-run  
<sup>3</sup> test use skipped: retrieval identical to Phase 4  
<sup>4</sup> top 5 = Phase 4 on 91/92 (one non-gold tie), answers not re-run  
<sup>5</sup> measured as Phase 7, the served system  
<sup>6</sup> the API's /search returns this run's top 5 on 92/92 (A0)  
<sup>7</sup> single turn sends Phase 7's prompt byte for byte on 92/92 (G0), answers not re-run  
<sup>8</sup> no test use: the single-turn system is unchanged  
<sup>9</sup> top 5 changes on 2 dev questions (n01, n09; C6), answers not re-run  
<sup>10</sup> gated on the one-shot blind_v3 set instead (H9, C5); the held-out set wasn't used
<!-- benchmark-table:end -->

**What the journey shows:**
- **The fundamentals did the work:** hybrid search, structure-aware chunks, a small cross-encoder.
- **Every gate before the reranker was measured and turned down:**
  - LLM routers and hard metadata filters (Phase 5);
  - an evidence grader with retry (Phase 5);
  - HyDE and multi-query (Phase 4);
  - TypeSafe Jev routing (v1.2: hit@5 86 → 78%; v1.3: no measurable gain for +200 ms).
- **Why:** a wrong hard decision removes evidence the reranker would have found.
- **The dev gains held up:** on the held-out set, the served system scored 82% grounded answers
  (Phase 7 measurement).

## Quickstart

```bash
uv sync
cp .env.example .env                                  # add OPENAI_API_KEY (Langfuse, TypeSafe keys optional)
docker compose up -d qdrant                           # Qdrant on 127.0.0.1:6333
uv run python -m rag_lab.ingestion.index              # chunk + embed the corpus (~13 min cold)
uv run python -m rag_lab.ingestion.qdrant_indexer     # load it into Qdrant (~30 s)
uv run uvicorn rag_lab.api.app:app --port 8000        # web UI at http://localhost:8000/
```

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' \
     -d '{"question": "How high must the ball be tossed in a service?", "thread_id": "demo-1"}'
curl -s localhost:8000/search -H 'content-type: application/json' \
     -d '{"question": "Is Hexer Pips 44 pips-out in LARC 2018B?", "route": "jev"}'   # free, no LLM call
uv run pytest                                                                     # 249 tests, no network
```

**Web UI.** A multi-turn chat with a **Pipeline Inspector** for each answer:
- the LangGraph path;
- the query as asked vs as searched;
- Jev's filters and label probabilities, when routing is on;
- the dedupe decision;
- the 5 sources with reranker scores (clicking `[S2]` jumps to that source);
- per-stage latency, tokens and cost;
- a Langfuse trace link.

The UI is one static file with no build step (Tailwind and fonts come from a CDN).

<details>
<summary><b>API reference and settings</b></summary>

- **`/ask`** returns:
  - the answer;
  - the citations, resolved to chunks;
  - the 5 sources;
  - per-stage latency;
  - the LLM calls (tokens, cost);
  - `graph_path`, `route`, `dedupe`;
  - the Langfuse `trace_url`.

  `/search` returns the same without the LLM call. OpenAPI docs are at `localhost:8000/docs`.
- **`thread_id`** (`[A-Za-z0-9_-]`, ≤ 64 characters) continues a conversation, and it survives a
  restart. A follow-up is rewritten first, at ~1.1 s and ~$0.0002.
- **`route`**: `"off"` (default) or `"jev"`. `"jev"` uses prompt v2 and policy `edition`. It needs
  `TYPESAFE_API_KEY`, or `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN`. Without them the server
  returns `400 route_unavailable`.
- **Status codes:**
  - `422` bad input; `401` API key; `400` route unavailable;
  - `429` OpenAI rate limit;
  - `502` LLM failed;
  - `503` busy, Qdrant down, no LLM key, or OpenAI quota exhausted;
  - `504` timeout.

| setting (env or .env) | default | meaning |
|---|---|---|
| `RAG_LAB_MAX_CONCURRENCY` | 1 | pipeline runs at once (one run already uses every core) |
| `RAG_LAB_QUEUE_TIMEOUT_S` | 10 | wait for a slot before `503` + `Retry-After` |
| `RAG_LAB_REQUEST_TIMEOUT_S` | 30 | longest run before `504` |
| `RAG_LAB_API_KEY` | unset | if set, `X-API-Key` is required (except `/health`) |
| `RAG_LAB_SET` | unset | pipeline overrides, e.g. `dedupe=off`, `route=jev`, `trace=true` |
| `RAG_LAB_WARMUP` | 1 | one search at startup (first request 4.0 s → 0.3 s) |
| `RAG_LAB_MEMORY` | sqlite | conversation memory: `sqlite` or `memory` |

Evaluation and experiment tracking (self-hosted Langfuse on `localhost:3000`; it refuses any other
host and the held-out set):

```bash
uv run python -m rag_lab.eval.run_eval --phase production --mode retrieval     # the served agent, free
uv run python -m rag_lab.eval.run_eval --phase production --mode full          # ~$0.65 on dev v2
uv run python -m rag_lab.eval.benchmark_table                                  # README table from results/
uv run python -m rag_lab.eval.langfuse_datasets upload                         # dev v2 as a Langfuse dataset
```
</details>

## Honest limits

- **Small evaluation sets.** 92 dev, 42 test and 52 blind-gate questions. Most "no change" results
  mean "no change we can detect".
- **LLM judge.** gpt-4.1 plus deterministic rules, calibrated against hand grades. Two approved
  hand corrections are marked ʰ.
- **Generator variance.** Even at temperature 0, only ~40% of answers repeat word for word, so
  ±1–2 questions between runs is noise.
- **Latency is measured on one laptop.** CPU torch on macOS, with Qdrant in Docker.

<details>
<summary><b>Corpus, rebuild and code layout</b></summary>

| source | what | how we get it |
|---|---|---|
| `rulebook` | ITTF Handbook / Statutes, 2018, 2020–2026 | official ITTF document server, older years from a mirror |
| `larc` | List of Authorised Racket Coverings, 4 editions | PDFs republished by national federations |
| `wikipedia` | ~2,500 articles in the "Table tennis" category tree (depth 3) | PetScan + MediaWiki API |
| `reddit` | r/tabletennis posts (2011→) and comments (2022→) | Arctic Shift archive API |

```bash
uv run python -m rag_lab.ingestion.sources.download_pdfs
uv run python -m rag_lab.ingestion.sources.wikipedia --depth 3
uv run python -m rag_lab.ingestion.sources.reddit posts
uv run python -m rag_lab.ingestion.sources.reddit comments --after 2022-01-01
uv run python -m rag_lab.ingestion.sources.normalize
uv run python -m rag_lab.eval.check_gold
```

The downloaders are resumable. `data/` is git-ignored, and the unified corpus is
`data/processed/documents.jsonl`. Each line is one citable document:

```json
{"doc_id": "rulebook:2025", "source": "rulebook", "title": "...", "url": "...", "text": "...", "metadata": {"year": 2025}}
```

Chunking happens later, so chunking strategies can be compared on the same input.

```
src/rag_lab/
  core/          RAGConfig (the served settings), corpus, embeddings, LLM client, types
  ingestion/     sources/ (download + normalize), chunking/, index.py, qdrant_indexer.py
  retrieval/     bm25, dense, fusion (RRF), backends (NumPy, Qdrant), rerank, dedupe, search
  agent/         LangGraph agent: state, prompts, nodes, graph, routing (Jev), memory, tracing
  api/           FastAPI app, service, schemas, static/index.html (web UI)
  eval/          one ruler for every phase: metrics, judge, run_eval, compare, benchmark_table
  experiments/   every phase frozen as measured (phase1 … phase8_agent); production never imports it
eval/            dev sets, dialogues, held-out test set (holdout/), blind gate set (blind_v3/)
results/         every run: config, per-question results, summary
```
</details>
